"""A small MQTT 3.1.1 client on asyncio streams, enough to read a Bambu Lab printer's reports or to feed Home Assistant.

It connects, subscribes, receives and sends QoS 0 messages, retained or not, can leave a will, keeps the connection
alive with PINGREQ and reconnects with a growing wait after a failure. It does not do QoS 1 or 2 publishing or
persistent sessions.
"""

import asyncio
import socket
import ssl as _ssl
import struct
import time

CONNECT, CONNACK, PUBLISH, PUBACK, SUBSCRIBE, SUBACK, UNSUBSCRIBE, UNSUBACK, PINGREQ, PINGRESP, DISCONNECT = 1, 2, 3, 4, 8, 9, 10, 11, 12, 13, 14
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


def connect_packet(client_id, username=None, password=None, keepalive=30, clean=True, will=None):
    flags = (0x80 if username is not None else 0) | (0x40 if password is not None else 0) | (0x02 if clean else 0)
    if will:
        flags |= 0x04 | (0x20 if will[2] else 0)
    body = _string("MQTT") + bytes([4, flags]) + struct.pack("!H", keepalive) + _string(client_id)
    if will:
        body += _string(will[0]) + _string(will[1])
    if username is not None:
        body += _string(username)
    if password is not None:
        body += _string(password)
    return packet(CONNECT, body)


def subscribe_packet(packet_id, topics):
    return packet(SUBSCRIBE, struct.pack("!H", packet_id) + b"".join(_string(t) + bytes([0]) for t in topics), flags=0x2)


def unsubscribe_packet(packet_id, topics):
    return packet(UNSUBSCRIBE, struct.pack("!H", packet_id) + b"".join(_string(t) for t in topics), flags=0x2)


def publish_packet(topic, payload, retain=False):
    return packet(PUBLISH, _string(topic) + (payload.encode() if isinstance(payload, str) else bytes(payload)), flags=0x1 if retain else 0)


async def read_packet(reader, skip_large=False):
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
        if size > MAX_PACKET and skip_large and first[0] >> 4 == PUBLISH:
            while size:
                size -= len(await reader.readexactly(min(size, 65536)))
            return PINGRESP, 0, b""  # read and thrown away, the loop ignores it
        if size > MAX_PACKET:
            raise MqttError("protocol", "packet too large")
        body = await reader.readexactly(size) if size else b""
    except (asyncio.IncompleteReadError, ConnectionError) as e:
        raise MqttError("closed", "connection closed") from e
    return first[0] >> 4, first[0] & 0x0F, body


def parse_publish(flags, body):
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

    `will` is `(topic, payload, retain)`, what the broker publishes when the connection drops. With `skip_retained`,
    a message the broker kept from before the subscription is not passed on: a command must not run again at each connection.
    `on_message(topic, payload)` gets every message received, `on_connect()` runs after each successful subscription
    (the place to ask for a full state), and `on_state(connected, kind)` after each change of the connection.
    Run `run()` as a task; cancel it to close the connection.
    """

    def __init__(self, host, port, *, client_id, username=None, password=None, ssl=None, keepalive=30, topics=(),
                 on_message=None, on_connect=None, on_state=None, first_wait=5.0, max_wait=60.0, stable_after=60.0,
                 timeout=10.0, server_hostname=None, will=None, skip_retained=False, skip_large=False,
                 keep_refused=False):
        self.host, self.port, self.client_id = host, port, client_id
        self.username, self.password, self.ssl = username, password, ssl
        self.keepalive, self.topics = keepalive, list(topics)
        self.on_message, self.on_connect, self.on_state = on_message, on_connect, on_state
        self.first_wait, self.max_wait, self.stable_after, self.timeout = first_wait, max_wait, stable_after, timeout
        self.server_hostname = server_hostname
        self.will, self.skip_retained, self.skip_large = will, skip_retained, skip_large
        # With keep_refused, a refused filter is listed in `refused` and the rest of the connection goes on.
        self.keep_refused, self.refused, self._pending = keep_refused, set(), {}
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

    async def publish(self, topic, payload, retain=False):
        if not self._writer or not self.connected:
            raise MqttError("closed", "not connected")
        self._writer.write(publish_packet(topic, payload, retain))
        await self._writer.drain()

    def subscribe(self, topics):
        """Adds topic filters, now when connected and again at each reconnection."""
        known = set(self.topics)
        new = [t for t in dict.fromkeys(topics) if t not in known]
        self.topics += new
        if new and self._writer and self.connected:
            self._writer.write(subscribe_packet(self._remember(new), new))

    def unsubscribe(self, topics):
        gone = set(topics) & set(self.topics)
        self.topics = [t for t in self.topics if t not in gone]
        self.refused -= gone
        if gone and self._writer and self.connected:
            self._writer.write(unsubscribe_packet(self._next_id(), sorted(gone)))

    def _remember(self, topics):
        packet_id = self._next_id()
        self._pending[packet_id] = list(topics)
        return packet_id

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
            writer.write(connect_packet(self.client_id, self.username, self.password, self.keepalive, will=self.will))
            await writer.drain()
            kind, _, body = await asyncio.wait_for(read_packet(reader), self.timeout)
            if kind != CONNACK or len(body) < 2:
                raise MqttError("protocol", "no CONNACK")
            if body[1] in (4, 5):
                raise MqttError("auth", "login refused")
            if body[1]:
                raise MqttError("refused", f"CONNACK {body[1]}")
            self.refused.clear()
            self._pending.clear()
            if self.topics:
                writer.write(subscribe_packet(self._remember(self.topics), self.topics))
                await writer.drain()
            self._up_since = time.monotonic()
            self._set(True, None)
            pinger = asyncio.create_task(self._ping(writer))
            subscribed = not self.topics
            if subscribed and self.on_connect:
                await self.on_connect()
            while True:
                # The pinger sends a PINGREQ every keepalive * 0.75 s, so a live broker always answers well within this.
                async with asyncio.timeout(self.keepalive * 1.5):
                    kind, flags, body = await read_packet(reader, self.skip_large)
                await asyncio.sleep(0)  # what is already received would be read in one go, and hold everything else
                if kind == PUBLISH:
                    topic, payload, packet_id = parse_publish(flags, body)
                    if packet_id is not None and (flags >> 1) & 0x3 == 1:
                        writer.write(packet(PUBACK, struct.pack("!H", packet_id)))
                    if self.on_message and not (self.skip_retained and flags & 0x1):
                        try:
                            self.on_message(topic, payload)
                        except Exception as e:  # noqa: BLE001 - a bad message must not drop the connection
                            print(f"mqtt: a message could not be read ({type(e).__name__})", flush=True)
                elif kind == SUBACK:
                    asked = self._pending.pop(struct.unpack("!H", body[:2])[0], ()) if len(body) >= 2 else ()
                    if self.keep_refused:
                        self.refused.update(t for t, code in zip(asked, body[2:]) if code >= 0x80)
                    elif not subscribed and any(code >= 0x80 for code in body[2:]):
                        raise MqttError("subscribe", "subscription refused")
                    if not subscribed:
                        subscribed = True
                        if self.on_connect:
                            await self.on_connect()
                elif kind not in (PINGRESP, PUBACK, UNSUBACK):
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
