"""One Bluetooth link to a paired phone, carrying every connection its dashboard opens.

The phone and the PC first prove to each other that they know the same secret: the one of the pairing code, then the one
kept at pairing. Every record after that is encrypted, because anyone nearby can open a Bluetooth link. Companion's
BluetoothTunnel.kt speaks the other side of this protocol."""
import asyncio
import hashlib
import hmac
import json
import secrets
import socket
import struct
import threading
from concurrent.futures import ThreadPoolExecutor

MAGIC = b"DHB1"
DEVICE, TICKET = b"D", b"T"
HELLO, OPEN, DATA, CLOSE, CREDIT, PING, PONG = range(7)
HEAD = struct.Struct(">BH")
CHUNK, WINDOW, MAX_STREAMS = 4096, 65536, 128
MAX_RECORD = HEAD.size + CHUNK + 16
GREETING, SILENCE = 10, 40


class SocketChannel:
    def __init__(self, sock):
        sock.settimeout(None)
        self.sock = sock

    def read(self, size):
        out = b""
        while len(out) < size:
            part = self.sock.recv(size - len(out))
            if not part:
                raise EOFError
            out += part
        return out

    def write(self, data):
        self.sock.sendall(data)

    def close(self):
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.sock.close()


class Sealer:
    def __init__(self, key):
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        self.box, self.count = AESGCM(key), 0

    def _nonce(self):
        self.count += 1
        return struct.pack(">IQ", 0, self.count)

    def seal(self, frame):
        record = self.box.encrypt(self._nonce(), frame, None)
        return struct.pack(">H", len(record)) + record

    def open(self, record):
        return self.box.decrypt(self._nonce(), record, None)


def derive(key, label, transcript):
    return hmac.new(key, label + transcript, hashlib.sha256).digest()


def greet(channel, key_of):
    """Who is at the other end, and the two ciphers of this link. PermissionError when it does not know the secret."""
    head = channel.read(6)
    who = channel.read(head[5])
    nonce = channel.read(16)
    key = key_of(head[4:5], who.decode("ascii", "replace")) if head[:4] == MAGIC else None
    if key is None:
        channel.write(b"\0")
        raise PermissionError
    mine = secrets.token_bytes(16)
    transcript = head + who + nonce + mine
    channel.write(b"\1" + mine + derive(key, b"pc", transcript))
    if not hmac.compare_digest(channel.read(32), derive(key, b"phone", transcript)):
        raise PermissionError
    uid = who.decode() if head[4:5] == DEVICE else None
    return uid, Sealer(derive(key, b"key pc", transcript)), Sealer(derive(key, b"key phone", transcript))


class Stream:
    def __init__(self, link, sid):
        self.link, self.sid = link, sid
        self.inbox, self.held = asyncio.Queue(), 0
        self.room, self.more = WINDOW, asyncio.Event()
        self.task = asyncio.create_task(self._run())

    def feed(self, data):
        self.held += len(data)
        if self.held > WINDOW:
            raise ValueError("window")
        self.inbox.put_nowait(data)

    def grant(self, size):
        self.room += size
        self.more.set()

    async def _to_server(self, writer):
        while (data := await self.inbox.get()) is not None:
            writer.write(data)
            await writer.drain()
            self.held -= len(data)
            await self.link.send(CREDIT, self.sid, struct.pack(">I", len(data)))

    async def _to_phone(self, reader):
        while True:
            while self.room <= 0:
                self.more.clear()
                await self.more.wait()
            data = await reader.read(min(CHUNK, self.room))
            if not data:
                return
            self.room -= len(data)
            await self.link.send(DATA, self.sid, data)

    async def _run(self):
        ways, port, writer = (), None, None
        try:
            port, reader, writer = await self.link.owner.dial(self.link)
            ways = [asyncio.create_task(self._to_server(writer)), asyncio.create_task(self._to_phone(reader))]
            await asyncio.wait(ways, return_when=asyncio.FIRST_COMPLETED)
        except OSError:
            pass
        finally:
            for way in ways:
                way.cancel()
            await asyncio.gather(*ways, return_exceptions=True)
            if writer:
                writer.close()
            self.link.owner.hang_up(port)
            if self.link.streams.get(self.sid) is self:
                del self.link.streams[self.sid]
                await self.link.send(CLOSE, self.sid)


class Link:
    """`owner` gives the secret of each phone, opens the connections to DashHub and hears when the link is up and gone."""

    def __init__(self, channel, owner):
        self.channel, self.owner = channel, owner
        self.loop = asyncio.get_running_loop()
        self.uid = self.sealer = None
        self.authority = self.secret = ""
        self.streams = {}
        self.closed = False
        self.turn, self.writer = asyncio.Lock(), ThreadPoolExecutor(1, "bluetooth-write")
        self.heard = self.loop.time()
        self.watch = self.loop.call_later(GREETING, self._check)
        threading.Thread(target=self._read, name="bluetooth-read", daemon=True).start()

    def _post(self, call, *args):
        try:
            self.loop.call_soon_threadsafe(call, *args)
        except RuntimeError:
            pass

    def _read(self):
        from cryptography.exceptions import InvalidTag

        try:
            uid, sealer, opener = greet(self.channel, self.owner.key_of)
            self._post(self._greeted, uid, sealer)
            while True:
                size, = struct.unpack(">H", self.channel.read(2))
                if size > MAX_RECORD:
                    break
                self._post(self._take, opener.open(self.channel.read(size)))
        except PermissionError:
            self._post(self.owner.refused)
        except (OSError, EOFError, InvalidTag):
            pass
        finally:
            self._post(self.close)

    def _greeted(self, uid, sealer):
        self.uid, self.sealer = uid, sealer

    def _check(self):
        quiet = self.loop.time() - self.heard
        if not self.authority or quiet >= SILENCE:
            return self.close()
        self.watch = self.loop.call_later(SILENCE - quiet, self._check)

    def _take(self, frame):
        if self.closed:
            return
        self.heard = self.loop.time()
        try:
            self._handle(*HEAD.unpack_from(frame), frame[HEAD.size:])
        except (ValueError, TypeError, AttributeError, KeyError, struct.error):
            self.close()

    def _handle(self, kind, sid, body):
        stream = self.streams.get(sid)
        if kind == HELLO and not self.authority:
            hello = json.loads(body)
            self.authority, self.secret = str(hello["authority"])[:64], str(hello["secret"])[:128]
            if len(self.secret) < 32:
                raise ValueError("secret")
            self.owner.arrived(self)
        elif not self.authority:
            raise ValueError("hello")
        elif kind == OPEN and stream is None and len(self.streams) < MAX_STREAMS:
            self.streams[sid] = Stream(self, sid)
        elif kind == OPEN:
            raise ValueError("stream")
        elif kind == PING:
            self.loop.create_task(self.send(PONG))
        elif stream is None:
            return
        elif kind == DATA:
            stream.feed(body)
        elif kind == CREDIT:
            stream.grant(*struct.unpack(">I", body))
        elif kind == CLOSE:
            stream.inbox.put_nowait(None)

    async def send(self, kind, sid=0, body=b""):
        async with self.turn:
            if self.closed or self.sealer is None:
                return
            # One thread writes: a record handed over stays in order even when what waits for it is cancelled.
            job = self.loop.run_in_executor(self.writer, self.channel.write, self.sealer.seal(HEAD.pack(kind, sid) + body))
            try:
                await asyncio.shield(job)
            except OSError:
                self.close()

    def close(self):
        if self.closed:
            return
        self.closed = True
        self.watch.cancel()
        self.channel.close()
        for stream in self.streams.values():
            stream.task.cancel()
        self.streams.clear()
        self.writer.shutdown(wait=False)
        self.owner.left(self)
