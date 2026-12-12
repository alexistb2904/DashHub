"""Optional Android Platform Tools and a non-admin dashboard transport."""
import asyncio
import hmac
import ipaddress
import os
import re
import secrets
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urlencode

import aiohttp
from aiohttp import web

SCREEN_PREFIX = "android-usb:"
COOKIE = "dashhub_usb"
PACKAGE = "com.dashhub.companion"
ACTIVITY = f"{PACKAGE}/.MainActivity"
RELEASE = "https://api.github.com/repos/alexistb2904/DashHub/releases/latest"
DOWNLOADS = "https://github.com/alexistb2904/DashHub/releases/download/"
APK_LIMIT = 80 * 1024 * 1024
LAN = tuple(map(ipaddress.ip_network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))
SERIAL = re.compile(r"[A-Za-z0-9._:\[\]-]{1,150}", re.ASCII)


class AdbError(Exception):
    pass


def private_endpoint(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9.-]{1,253}:[0-9]{1,5}", value):
        raise AdbError("address")
    address, port = value.split(":")
    try:
        ip = ipaddress.IPv4Address(socket.gethostbyname(address))
    except (OSError, ValueError):
        raise AdbError("address") from None
    if not any(ip in network for network in LAN) or not 1024 <= int(port) <= 65535:
        raise AdbError("address")
    return f"{ip}:{int(port)}"


def parse_devices(output):
    devices = []
    for line in output.splitlines():
        p = line.split()
        if len(p) < 2 or not SERIAL.fullmatch(p[0]) or p[1] not in ("device", "offline", "unauthorized"):
            continue
        model = next((field[6:].replace("_", " ") for field in p[2:] if field.startswith("model:")), "")
        devices.append({"serial": p[0], "state": p[1], "model": model[:80], "wireless": ":" in p[0] or p[0].endswith("._adb-tls-connect._tcp")})
    return devices[:64]


def _verify_adb(output, error, code):
    if code or re.search(r"(?:^|\n)(?:failed|error|unable|cannot)", output + "\n" + error, re.I):
        raise AdbError("command")
    return output


class AndroidBridge:
    def __init__(self):
        self.lock = asyncio.Lock()
        self.runner = self.site = None
        self.port = None
        self.ports = set()
        self.mapped = False
        self.serial = None
        self.bootstrap = self.session = self.screen = ""
        self.expires = 0.0
        self.install = None
        self.installer = None

    @staticmethod
    def adb_path():
        found = shutil.which("adb")
        if found:
            return found
        roots = [Path(p) for key in ("ANDROID_HOME", "ANDROID_SDK_ROOT") if (p := os.environ.get(key))]
        home = Path.home()
        if sys.platform == "win32":
            local = os.environ.get("LOCALAPPDATA")
            if local:
                roots.append(Path(local) / "Android" / "Sdk")
        elif sys.platform == "darwin":
            roots.append(home / "Library" / "Android" / "sdk")
            for path in ("/opt/homebrew/bin/adb", "/usr/local/bin/adb"):
                if shutil.which(path):
                    return path
        else:
            roots.append(home / "Android" / "Sdk")
        name = "adb.exe" if sys.platform == "win32" else "adb"
        return next((found for root in roots if (found := shutil.which(str(root / "platform-tools" / name)))), None)

    async def adb(self, *args, input_text=None, timeout=10):
        path = self.adb_path()
        if not path:
            raise AdbError("missing")
        try:
            result = await asyncio.to_thread(subprocess.run, [path, *args], input=input_text,
                                             capture_output=True, encoding="utf-8", errors="replace", timeout=timeout,
                                             creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0)
        except (OSError, subprocess.TimeoutExpired):
            raise AdbError("command") from None
        return _verify_adb(result.stdout, result.stderr, result.returncode)

    async def devices(self):
        found = parse_devices(await self.adb("devices", "-l"))
        for device in found:
            if device["state"] == "device":
                try:
                    listed = await self.adb("-s", device["serial"], "shell", "pm", "list", "packages", PACKAGE)
                    device["installed"] = f"package:{PACKAGE}" in listed.split()
                except AdbError:
                    device["installed"] = None
        return found

    def begin_install(self, serial):
        if not isinstance(serial, str) or not SERIAL.fullmatch(serial):
            raise AdbError("device")
        if self.install and self.install["phase"] in ("download", "install"):
            return
        self.install = {"serial": serial, "phase": "download", "progress": 0.0}
        self.installer = asyncio.create_task(self._install(serial, self.install))

    async def _install(self, serial, state):
        """Fetch the companion APK from the latest GitHub release and push it with adb install."""
        path = None
        try:
            timeout = aiohttp.ClientTimeout(total=600, connect=15, sock_read=30)
            async with aiohttp.ClientSession(trust_env=True, timeout=timeout) as http:
                async with http.get(RELEASE, headers={"Accept": "application/vnd.github+json"}) as res:
                    if res.status != 200:
                        raise AdbError("download")
                    release = await res.json()
                asset = next((a for a in release.get("assets", []) if str(a.get("name", "")).lower().endswith(".apk")), None)
                if not asset:
                    raise AdbError("no_apk")
                url, size = str(asset.get("browser_download_url", "")), int(asset.get("size") or 0)
                if not url.startswith(DOWNLOADS) or size > APK_LIMIT:
                    raise AdbError("download")
                fd, path = tempfile.mkstemp(suffix=".apk")
                with os.fdopen(fd, "wb") as out:
                    async with http.get(url) as res:
                        if res.status != 200:
                            raise AdbError("download")
                        total, got = size or res.content_length or 0, 0
                        async for chunk in res.content.iter_chunked(256 * 1024):
                            got += len(chunk)
                            if got > APK_LIMIT:
                                raise AdbError("download")
                            out.write(chunk)
                            state["progress"] = round(got / total, 3) if total else 0.0
            state.update(phase="install", progress=1.0)
            try:
                await self.adb("-s", serial, "install", "-r", path, timeout=240)
            except AdbError:
                raise AdbError("install") from None
            state["phase"] = "done"
        except AdbError as error:
            state.update(phase="error", error=str(error))
        except (aiohttp.ClientError, TimeoutError, OSError, ValueError, TypeError, AttributeError):
            state.update(phase="error", error="download")
        finally:
            if path:
                try:
                    os.unlink(path)
                except OSError:
                    pass

    def is_request(self, req):
        addr = req.transport.get_extra_info("sockname") if req.transport else None
        return bool(addr and addr[0] == "127.0.0.1" and addr[1] in self.ports)

    def verify_request(self, req):
        host = f"127.0.0.1:{self.port}"
        if req.host != host or req.headers.get("Origin", f"http://{host}") != f"http://{host}":
            raise web.HTTPForbidden()
        if self.port is None or req.transport.get_extra_info("sockname") != ("127.0.0.1", self.port):
            raise web.HTTPForbidden()
        if req.headers.get("Sec-Fetch-Site") not in (None, "none", "same-origin"):
            raise web.HTTPForbidden()

    def request(self, req):
        self.verify_request(req)
        if "usb" in req.query:
            token = req.query["usb"]
            if (req.method != "GET" or req.path != "/" or not self.bootstrap or time.monotonic() >= self.expires
                    or not hmac.compare_digest(token.encode(), self.bootstrap.encode())):
                raise web.HTTPForbidden()
            self.bootstrap = ""
            # Query strings never reach the dashboard, Referer, or app settings.
            profile = req.query.get("profile", "")[:128]
            location = "/?" + urlencode({"companion": "1", **({"profile": profile} if profile else {})})
            resp = web.HTTPSeeOther(location, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})
            resp.set_cookie(COOKIE, self.session, httponly=True, samesite="Strict", path="/")
            raise resp
        if not self.session or not hmac.compare_digest(req.cookies.get(COOKIE, "").encode(), self.session.encode()):
            raise web.HTTPForbidden()
        return req.clone(remote=self.screen)

    async def stop(self, settings):
        # Revoke existing SSE listeners before touching adb.
        settings.pop("_android_usb", None)
        self.bootstrap = self.session = self.screen = ""
        if self.site:
            await self.site.stop()
        old_serial, old_port, mapped = self.serial, self.port, self.mapped
        self.site = self.serial = self.port = None
        self.mapped = False
        if mapped and old_serial and old_port:
            try:
                await self.adb("-s", old_serial, "reverse", "--remove", f"tcp:{old_port}")
            except AdbError:
                pass

    async def start(self, settings, serial, profile, issue=None):
        if not self.runner:
            raise AdbError("unavailable")
        if not isinstance(serial, str) or not SERIAL.fullmatch(serial):
            raise AdbError("device")
        device = next((d for d in await self.devices() if d["serial"] == serial and d["state"] == "device"), None)
        if not device:
            raise AdbError("device")
        await self.stop(settings)
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            listener.bind(("127.0.0.1", 0))
            listener.listen()
            self.port = listener.getsockname()[1]
            # Keep closed ports classified until runner shutdown: accepted keep-alive sockets may outlive the listener.
            self.ports.add(self.port)
            self.site = web.SockSite(self.runner, listener)
            await self.site.start()
            self.serial = serial
            self.bootstrap, self.session = secrets.token_urlsafe(24), secrets.token_urlsafe(32)
            self.expires = time.monotonic() + 120
            self.screen = SCREEN_PREFIX + secrets.token_hex(8)
            settings["_android_usb"] = self.screen
            port = f"tcp:{self.port}"
            # Don't overwrite an unrelated reverse already using this port on Android.
            await self.adb("-s", serial, "reverse", "--no-rebind", port, port)
            self.mapped = True
            params = {"usb": self.bootstrap, **({"profile": profile} if profile else {})}
            url = f"http://127.0.0.1:{self.port}/?{urlencode(params)}"
            extra = ()
            if issue:
                ticket = issue(link=self.screen, serial=serial, transport="adb-wifi" if device["wireless"] else "usb")
                extra = ("--es", "dashhub_companion_ticket", ticket["ticket"])
            result = await self.adb("-s", serial, "shell", "am", "start", "-W", "-n", ACTIVITY,
                                    "--es", "dashhub_url", shlex.quote(url), *extra)
            if "Error type" in result or "does not exist" in result:
                raise AdbError("app")
        except BaseException as error:
            await self.stop(settings)
            listener.close()
            if isinstance(error, OSError):
                raise AdbError("unavailable") from None
            raise
