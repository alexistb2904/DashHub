"""A small MQTT 3.1.1 client on asyncio streams, enough to read a Bambu Lab printer's reports.

It connects, subscribes, receives and sends QoS 0 messages, keeps the connection alive with PINGREQ and reconnects
with a growing wait after a failure. It does not do QoS 1 or 2 publishing, retained messages, wills or persistent
sessions: a printer's report topic needs none of them.
"""

import asyncio
import socket
import ssl as _ssl
import struct
import time

CONNECT, CONNACK, PUBLISH, PUBACK, SUBSCRIBE, SUBACK, PINGREQ, PINGRESP, DISCONNECT = 1, 2, 3, 4, 8, 9, 12, 13, 14
MAX_PACKET = 4 * 1024 * 1024  # a printer's full report is a few dozen kB; anything far larger is not one


class MqttError(Exception):
    """A failed connection. `kind` says what went wrong without naming the address: auth, refused, timeout, tls, dns,
    protocol or closed."""

    def __init__(self, kind, detail=""):
        super().__init__(detail or kind)
        self.kind = kind


def _string(text):
    data = text.encode() if isinstance(text, str) else bytes(text)
    return struct.pack("!H", len(data)) + data


def _length(n):
    out = bytearray()
    while True:
        byte, n = n % 128, n // 128
        out.append(byte | (0x80 if n else 0))
        if not n:
            return bytes(out)


def packet(kind, body=b"", flags=0):
    return bytes([kind << 4 | flags]) + _length(len(body)) + body


def connect_packet(client_id, username=None, password=None, keepalive=30, clean=True):
    flags = (0x80 if username is not None else 0) | (0x40 if password is not None else 0) | (0x02 if clean else 0)
    body = _string("MQTT") + bytes([4, flags]) + struct.pack("!H", keepalive) + _string(client_id)
    if username is not None:
        body += _string(username)
    if password is not None:
        body += _string(password)
    return packet(CONNECT, body)


def subscribe_packet(packet_id, topics):
    return packet(SUBSCRIBE, struct.pack("!H", packet_id) + b"".join(_string(t) + bytes([0]) for t in topics), flags=0x2)


def publish_packet(topic, payload):
    return packet(PUBLISH, _string(topic) + (payload.encode() if isinstance(payload, str) else bytes(payload)))


async def read_packet(reader):
    """One packet as (type, flags, body). Raises MqttError("closed") at the end of the stream."""
    try:
        first = await reader.readexactly(1)
        size, shift = 0, 0
        for _ in range(4):
            byte = (await reader.readexactly(1))[0]
            size |= (byte & 0x7F) << shift
            shift += 7
            if not byte & 0x80:
                break
        else:
            raise MqttError("protocol", "bad remaining length")
        if size > MAX_PACKET:
            raise MqttError("protocol", "packet too large")
        body = await reader.readexactly(size) if size else b""
    except (asyncio.IncompleteReadError, ConnectionError) as e:
        raise MqttError("closed", "connection closed") from e
    return first[0] >> 4, first[0] & 0x0F, body


def parse_publish(flags, body):
    """(topic, payload, packet id or None) of a PUBLISH body."""
    if len(body) < 2:
        raise MqttError("protocol", "short publish")
    n = struct.unpack("!H", body[:2])[0]
    topic = body[2:2 + n].decode("utf-8", "replace")
    rest = body[2 + n:]
    packet_id = None
    if (flags >> 1) & 0x3:
        packet_id, rest = struct.unpack("!H", rest[:2])[0], rest[2:]
    return topic, rest, packet_id


def kind_of(error):
    """The kind of a connection failure, never its text (which can name the address)."""
    if isinstance(error, MqttError):
        return error.kind
    if isinstance(error, (asyncio.TimeoutError, TimeoutError)):
        return "timeout"
    if isinstance(error, _ssl.SSLError):
        return "tls"
    if isinstance(error, socket.gaierror):
        return "dns"
    if isinstance(error, ConnectionRefusedError):
        return "refused"
    if isinstance(error, OSError):
        return "unreachable"
    return "other"


class MqttClient:
    """Holds one connection to a broker, reconnecting until it is cancelled.

    `on_message(topic, payload)` gets every message received, `on_connect()` runs after each successful subscription
    (the place to ask for a full state), and `on_state(connected, kind)` after each change of the connection.
    Run `run()` as a task; cancel it to close the connection.
    """

    def __init__(self, host, port, *, client_id, username=None, password=None, ssl=None, keepalive=30, topics=(),
                 on_message=None, on_connect=None, on_state=None, first_wait=5.0, max_wait=60.0, stable_after=60.0,
                 timeout=10.0, server_hostname=None):
        self.host, self.port, self.client_id = host, port, client_id
        self.username, self.password, self.ssl = username, password, ssl
        self.keepalive, self.topics = keepalive, list(topics)
        self.on_message, self.on_connect, self.on_state = on_message, on_connect, on_state
        self.first_wait, self.max_wait, self.stable_after, self.timeout = first_wait, max_wait, stable_after, timeout
        self.server_hostname = server_hostname
        self.connected = False
        self.error = None
        self.attempts = 0
        self._writer = None
        self._ids = 0
        self._up_since = None

    def _set(self, connected, error=None):
        changed = connected != self.connected or error != self.error
        self.connected, self.error = connected, error
        if changed and self.on_state:
            self.on_state(connected, error)

    def _next_id(self):
        self._ids = self._ids % 0xFFFF + 1
        return self._ids

    async def publish(self, topic, payload):
        """Sends a QoS 0 message. Raises MqttError("closed") while not connected."""
        if not self._writer or not self.connected:
            raise MqttError("closed", "not connected")
        self._writer.write(publish_packet(topic, payload))
        await self._writer.drain()

    async def run(self):
        wait = self.first_wait
        try:
            while True:
                self.attempts += 1
                self._up_since = None
                try:
                    await self._session()
                except asyncio.CancelledError:
                    raise
                except Exception as e:  # noqa: BLE001 - every failure means "wait and try again"
                    self._set(False, kind_of(e))
                # A connection that stayed up for a while starts the waits over; one dropped at once waits longer each time.
                if self._up_since is not None and time.monotonic() - self._up_since >= self.stable_after:
                    wait = self.first_wait
                await asyncio.sleep(wait)
                wait = min(wait * 2, self.max_wait)
        finally:
            self._set(False, self.error)

    async def _session(self):
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(self.host, self.port, ssl=self.ssl,
                                    server_hostname=(self.server_hostname or self.host) if self.ssl else None),
            self.timeout)
        self._writer = writer
        pinger = None
        try:
            writer.write(connect_packet(self.client_id, self.username, self.password, self.keepalive))
            await writer.drain()
            kind, _, body = await asyncio.wait_for(read_packet(reader), self.timeout)
            if kind != CONNACK or len(body) < 2:
                raise MqttError("protocol", "no CONNACK")
            if body[1] in (4, 5):
                raise MqttError("auth", "login refused")
            if body[1]:
                raise MqttError("refused", f"CONNACK {body[1]}")
            if self.topics:
                sub_id = self._next_id()
                writer.write(subscribe_packet(sub_id, self.topics))
                await writer.drain()
            self._up_since = time.monotonic()
            self._set(True, None)
            pinger = asyncio.create_task(self._ping(writer))
            subscribed = not self.topics
            if subscribed and self.on_connect:
                await self.on_connect()
            while True:
                # The pinger sends a PINGREQ every keepalive * 0.75 s, so a live broker always answers well within this.
                kind, flags, body = await asyncio.wait_for(read_packet(reader), self.keepalive * 1.5)
                if kind == PUBLISH:
                    topic, payload, packet_id = parse_publish(flags, body)
                    if packet_id is not None and (flags >> 1) & 0x3 == 1:
                        writer.write(packet(PUBACK, struct.pack("!H", packet_id)))
                    if self.on_message:
                        try:
                            self.on_message(topic, payload)
                        except Exception as e:  # noqa: BLE001 - a bad message must not drop the connection
                            print(f"printers: a message could not be read ({type(e).__name__})", flush=True)
                elif kind == SUBACK and not subscribed:
                    if any(code >= 0x80 for code in body[2:]):
                        raise MqttError("subscribe", "subscription refused")
                    subscribed = True
                    if self.on_connect:
                        await self.on_connect()
                elif kind not in (PINGRESP, SUBACK, PUBACK):
                    raise MqttError("protocol", f"unexpected packet {kind}")
        finally:
            if pinger:
                pinger.cancel()
            self._writer = None
            await self._close(writer)

    async def _ping(self, writer):
        while True:
            await asyncio.sleep(self.keepalive * 0.75)
            writer.write(packet(PINGREQ))
            await writer.drain()

    @staticmethod
    async def _close(writer):
        try:
            if not writer.is_closing():
                writer.write(packet(DISCONNECT))
            writer.close()
            await asyncio.wait_for(writer.wait_closed(), 2)
        except Exception:  # noqa: BLE001 - the peer is gone already
            pass
