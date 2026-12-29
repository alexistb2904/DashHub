"""DashHub over Bluetooth, for a phone that cannot reach this PC through the network."""
import asyncio
import contextlib
import hmac
import json
import re
import socket
import subprocess
import sys
import tempfile
import threading
import uuid
from pathlib import Path

from aiohttp import web

from .companion import BLUETOOTH
from .tunnel import TICKET, Link, SocketChannel

SERVICE = "d45b0001-6f0e-4c1b-9a53-1c7f0a9e2d10"
COOKIE = "dashhub_bluetooth"
MAX_LINKS = 8
ADDRESS = re.compile(r"[0-9A-F]{2}(:[0-9A-F]{2}){5}")
SMALLER = (".js", ".css", ".svg", ".json", ".html")


class RadioError(Exception):
    """missing: no Bluetooth here. off: it is switched off. failed: the system refused."""


class SocketRadio:
    """What the systems share: a listening socket whose connections are phones."""

    def __init__(self):
        self.listener, self.alive = None, False

    def listen(self, on_channel):
        self.alive = True
        threading.Thread(target=self._accept, args=(self.listener, on_channel), name="bluetooth", daemon=True).start()

    def _accept(self, listener, on_channel):
        try:
            while True:
                on_channel(SocketChannel(listener.accept()[0]))
        except OSError:
            pass
        finally:
            self.alive = False

    async def close(self):
        self.alive = False
        if self.listener:
            self.listener.close()


# Windows

def _windows_service(channel):
    """The announcement of the service, which Windows keeps for as long as its socket is open."""
    import ctypes
    from ctypes import wintypes as w

    class Guid(ctypes.Structure):
        _fields_ = [("bytes", ctypes.c_ubyte * 16)]

    class Address(ctypes.Structure):
        _pack_ = 1
        _fields_ = [("family", ctypes.c_ushort), ("radio", ctypes.c_ulonglong), ("service", Guid), ("port", ctypes.c_ulong)]

    class SocketAddress(ctypes.Structure):
        _fields_ = [("address", ctypes.c_void_p), ("size", ctypes.c_int)]

    class Endpoint(ctypes.Structure):
        _fields_ = [("local", SocketAddress), ("remote", SocketAddress), ("type", ctypes.c_int), ("protocol", ctypes.c_int)]

    class Query(ctypes.Structure):
        _fields_ = [("size", w.DWORD), ("name", w.LPWSTR), ("service", ctypes.POINTER(Guid)), ("version", ctypes.c_void_p), ("comment", w.LPWSTR),
                    ("space", w.DWORD), ("provider", ctypes.c_void_p), ("context", w.LPWSTR), ("protocols", w.DWORD), ("protocol", ctypes.c_void_p),
                    ("query", w.LPWSTR), ("endpoints", w.DWORD), ("endpoint", ctypes.POINTER(Endpoint)), ("flags", w.DWORD), ("blob", ctypes.c_void_p)]

    af_bth, ns_bth, stream, rfcomm = 32, 16, 1, 3
    address = Address(af_bth, 0, Guid(), channel)
    at = SocketAddress(ctypes.addressof(address), ctypes.sizeof(address))
    endpoint = Endpoint(at, at, stream, rfcomm)
    service = Guid((ctypes.c_ubyte * 16)(*uuid.UUID(SERVICE).bytes_le))
    query = Query(size=ctypes.sizeof(Query), name="DashHub", service=ctypes.pointer(service), comment="DashHub", space=ns_bth, endpoints=1, endpoint=ctypes.pointer(endpoint))
    winsock = ctypes.WinDLL("ws2_32", use_last_error=True)
    if winsock.WSASetServiceW(ctypes.byref(query), 0, 0):
        raise OSError(ctypes.get_last_error(), "WSASetService")


class WindowsRadio(SocketRadio):
    async def open(self, on_channel):
        from winsdk.windows.devices.radios import RadioState

        state = await self.state()
        if state != RadioState.ON:
            raise RadioError("missing" if state is None else "off")
        return await asyncio.to_thread(self._open, on_channel)

    def _open(self, on_channel):
        self.listener = socket.socket(socket.AF_BLUETOOTH, socket.SOCK_STREAM, socket.BTPROTO_RFCOMM)
        self.listener.bind(("00:00:00:00:00:00", -1))
        self.listener.listen(4)
        address, channel = self.listener.getsockname()
        _windows_service(channel)
        self.listen(on_channel)
        return address.upper()

    @staticmethod
    async def state():
        from winsdk.windows.devices.radios import Radio, RadioKind

        return next((r.state for r in await Radio.get_radios_async() if r.kind == RadioKind.BLUETOOTH), None)

    async def lost(self):
        from winsdk.windows.devices.radios import RadioState

        return not self.alive or await self.state() != RadioState.ON


# Linux

RECORD = """<?xml version="1.0" encoding="UTF-8"?><record>
<attribute id="0x0001"><sequence><uuid value="{service}"/></sequence></attribute>
<attribute id="0x0004"><sequence><sequence><uuid value="0x0100"/></sequence><sequence><uuid value="0x0003"/><uint8 value="0x{channel:02x}"/></sequence></sequence></attribute>
<attribute id="0x0005"><sequence><uuid value="0x1002"/></sequence></attribute>
<attribute id="0x0100"><text value="DashHub"/></attribute></record>"""
CHANNELS = (22, 24, 26, 28)


def adapter_of(objects):
    """The address of the Bluetooth adapter to use, from BlueZ's own list."""
    found = [a for o in objects.values() if (a := o.get("org.bluez.Adapter1"))]
    if not found:
        raise RadioError("missing")
    on = next((a for a in found if a.get("Powered")), None)
    if not on:
        raise RadioError("off")
    return on["Address"].upper()


class LinuxRadio:
    PATH = "/com/dashhub/bluetooth"

    def __init__(self):
        self.bus, self.address = None, ""

    async def _adapter(self):
        from ..platform.linux import dbus

        try:
            return adapter_of((await dbus.call("org.bluez", "/", "org.freedesktop.DBus.ObjectManager", "GetManagedObjects", system=True))[0])
        except RadioError:
            raise
        except Exception:
            raise RadioError("missing") from None

    async def open(self, on_channel):
        from dbus_fast import BusType, Message, MessageType, Variant
        from dbus_fast.aio import MessageBus
        from dbus_fast.service import ServiceInterface, method

        class Profile(ServiceInterface):
            @method()
            def Release(self):  # noqa: N802
                pass

            @method()
            def NewConnection(self, device: "o", fd: "h", properties: "a{sv}"):  # noqa: F821, F722, N802
                on_channel(SocketChannel(socket.socket(fileno=fd)))

            @method()
            def RequestDisconnection(self, device: "o"):  # noqa: F821, N802
                pass

        self.address = await self._adapter()
        self.bus = await MessageBus(bus_type=BusType.SYSTEM, negotiate_unix_fd=True).connect()
        self.bus.export(self.PATH, Profile("org.bluez.Profile1"))
        for channel in CHANNELS:
            options = {"Name": Variant("s", "DashHub"), "Role": Variant("s", "server"), "Channel": Variant("q", channel),
                       "RequireAuthentication": Variant("b", False), "RequireAuthorization": Variant("b", False),
                       "ServiceRecord": Variant("s", RECORD.format(service=SERVICE, channel=channel))}
            reply = await self.bus.call(Message(destination="org.bluez", path="/org/bluez", interface="org.bluez.ProfileManager1",
                                                member="RegisterProfile", signature="osa{sv}", body=[self.PATH, SERVICE, options]))
            if reply.message_type != MessageType.ERROR:
                return self.address
        raise OSError(f"{reply.error_name}")

    async def lost(self):
        if not self.bus or not self.bus.connected:
            return True
        try:
            return await self._adapter() != self.address
        except RadioError:
            return True

    async def close(self):
        if self.bus:
            self.bus.disconnect()


# macOS

class MacRadio(SocketRadio):
    """IOBluetooth only works on the main thread of a program, so a helper holds it and hands each phone over a local socket."""

    async def open(self, on_channel):
        from ..core.paths import FROZEN

        self.folder = tempfile.TemporaryDirectory(prefix="dashhub-bt-")
        path = str(Path(self.folder.name) / "s")
        self.listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.listener.bind(path)
        self.listener.listen(4)
        command = [sys.executable] if FROZEN else [sys.executable, "-m", "dashhub"]
        self.helper = await asyncio.create_subprocess_exec(*command, "--bluetooth-worker", path, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                                           cwd=None if FROZEN else str(Path(__file__).resolve().parents[2]))
        try:
            said = json.loads(await asyncio.wait_for(self.helper.stdout.readline(), 20) or b"{}")
        except (TimeoutError, ValueError):
            said = {}
        if not ADDRESS.fullmatch(said.get("address", "")):
            raise RadioError(said.get("error", "failed"))
        self.listen(on_channel)
        return said["address"]

    async def lost(self):
        return not self.alive or self.helper.returncode is not None

    async def close(self):
        await super().close()
        helper = getattr(self, "helper", None)
        if helper and helper.returncode is None:
            helper.stdin.close()
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(helper.wait(), 3)
            if helper.returncode is None:
                helper.kill()
        if getattr(self, "folder", None):
            self.folder.cleanup()


def radio_here():
    if sys.platform == "win32":
        return WindowsRadio()
    return MacRadio() if sys.platform == "darwin" else LinuxRadio()


class Bluetooth:
    def __init__(self, settings, companions, radio=radio_here):
        self.settings, self.companions, self.new_radio = settings, companions, radio
        self.runner = self.site = self.radio = self.loop = None
        self.port, self.ports = None, set()
        self.address = self.why = ""
        self.links, self.peers = set(), {}
        self.lock = asyncio.Lock()

    def status(self):
        return {"on": bool(self.address), "wanted": bool(self.settings.get("bluetooth")), "why": self.why,
                "linked": sorted({link.uid for link in self.links if link.uid and link.authority})}

    async def start(self):
        async with self.lock:
            if self.address or not self.runner or not self.settings.get("bluetooth"):
                return
            self.loop = asyncio.get_running_loop()
            if not self.site:
                listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                listener.bind(("127.0.0.1", 0))
                listener.listen()
                self.port = listener.getsockname()[1]
                self.ports.add(self.port)
                self.site = web.SockSite(self.runner, listener)
                await self.site.start()
            radio = self.new_radio()
            before = self.why
            try:
                self.address = await radio.open(self._knock)
                self.radio, self.why = radio, ""
                print("Bluetooth: waiting for phones.", flush=True)
            except Exception as error:
                await radio.close()
                self.why = str(error) if isinstance(error, RadioError) else "failed"
                # It is tried again every few seconds: the same failure is written once.
                if self.why != before:
                    print(f"Bluetooth unavailable: {error!r}", flush=True)

    async def stop(self):
        async with self.lock:
            await self._close_radio()
            self.why = ""
            if self.site:
                await self.site.stop()
                self.site = self.port = None

    async def _close_radio(self):
        for link in list(self.links):
            link.close()
        radio, self.radio, self.address = self.radio, None, ""
        if radio:
            await radio.close()

    async def keep(self):
        while True:
            await self.tend()
            # A Mac or a Linux PC without Bluetooth is asked less often: each try costs a program or a bus call.
            await asyncio.sleep(3 if self.address or sys.platform == "win32" else 10)

    async def tend(self):
        """Bluetooth switched off, then on again, or a PC that slept: the service has to be announced again."""
        if not self.settings.get("bluetooth"):
            return
        try:
            if self.radio and await self.radio.lost():
                async with self.lock:
                    await self._close_radio()
            await self.start()
        except Exception as error:
            print(f"Bluetooth: {error!r}", flush=True)

    def _knock(self, channel):
        def meet():
            if len(self.links) >= MAX_LINKS or not self.address:
                return channel.close()
            self.links.add(Link(channel, self))

        self.loop.call_soon_threadsafe(meet)

    # What a Link asks for

    def key_of(self, kind, who):
        if kind == TICKET:
            ticket = self.companions.current()
            return ticket["ticket"].encode() if ticket and not who else None
        device = self.companions.devices.get(who)
        return device["hash"].encode() if device and not device.get("binding") else None

    def refused(self):
        self.companions.rejected("not_paired", "", "bluetooth")

    def arrived(self, link):
        if not link.uid:
            return
        for old in [o for o in self.links if o is not link and o.uid == link.uid]:
            old.close()
        self.companions.arrive(link.uid, BLUETOOTH + link.uid)

    def left(self, link):
        self.links.discard(link)

    def drop(self, uid):
        for link in [link for link in self.links if link.uid == uid]:
            link.close()

    async def dial(self, link):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        # The port says whose connection it is: known before the first byte is sent.
        self.peers[port] = link
        try:
            sock.setblocking(False)
            await asyncio.get_running_loop().sock_connect(sock, ("127.0.0.1", self.port))
            return port, *await asyncio.open_connection(sock=sock)
        except BaseException:
            sock.close()
            self.hang_up(port)
            raise

    def hang_up(self, port):
        self.peers.pop(port, None)

    # What the guard asks for

    def is_request(self, req):
        at = req.transport.get_extra_info("sockname") if req.transport else None
        return bool(at and at[0] == "127.0.0.1" and at[1] in self.ports)

    def request(self, req, native):
        peer = req.transport.get_extra_info("peername")
        link = self.peers.get(peer[1]) if peer else None
        if link is None or req.host != link.authority or req.headers.get("Origin", f"http://{req.host}") != f"http://{req.host}":
            raise web.HTTPForbidden()
        if req.headers.get("Sec-Fetch-Site") not in (None, "none", "same-origin"):
            raise web.HTTPForbidden()
        # Before it is paired, a phone can do one thing here: pair.
        if link.uid is None and req.path != "/api/companion/pair":
            raise web.HTTPForbidden()
        # Any app of the phone can reach the port Companion opens there: only its own page has the secret.
        if not native and not hmac.compare_digest(req.cookies.get(COOKIE, "").encode(), link.secret.encode()):
            raise web.HTTPForbidden()
        return req.clone(remote=BLUETOOTH + (link.uid or "new"))

    @staticmethod
    def shrink(req, resp):
        # aiohttp would put a compressed, empty body in a 304, which breaks the connection for what follows.
        if any(name in req.headers for name in ("If-None-Match", "If-Modified-Since", "Range")):
            return
        if not resp.prepared and (req.path == "/" or req.path.startswith("/api/") or req.path.endswith(SMALLER)):
            resp.enable_compression()
