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

from .companion import digest
from ..platform.xdg import clean_env

SCREEN_PREFIX = "android-usb:"
COOKIE = "dashhub_usb"
PACKAGE = "com.dashhub.companion"
ACTIVITY = f"{PACKAGE}/.MainActivity"
WAKE_ACTIVITY = f"{PACKAGE}/.UsbWake"
RELEASE = "https://api.github.com/repos/alexistb2904/DashHub/releases/latest"
DOWNLOADS = "https://github.com/alexistb2904/DashHub/releases/download/"
APK_LIMIT = 80 * 1024 * 1024
LAN = tuple(map(ipaddress.ip_network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))
SERIAL = re.compile(r"[A-Za-z0-9._:\[\]-]{1,150}", re.ASCII)
STATES = {"device": "device", "offline": "offline", "connecting": "offline", "unauthorized": "unauthorized", "authorizing": "unauthorized",
          "recovery": "recovery", "sideload": "recovery", "rescue": "recovery", "bootloader": "recovery"}
BROKEN = re.compile(r"error while loading shared libraries|symbol lookup error|version `[^']*' not found"
                    r"|failed to start daemon|cannot connect to daemon|failed to check server version", re.I)
NOT_READY = re.compile(r"device (?:'[^']*' not found|offline|unauthorized|still authorizing)|no devices/emulators found|insufficient permissions for device", re.I)
PRIVATE = re.compile(r"https?://\S+|\b\d{1,3}(?:\.\d{1,3}){3}(?::\d+)?\b")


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
        if len(p) < 2:
            continue
        # Without access to the USB device, ADB may not even read its serial number and prints question marks.
        state = "no_permissions" if p[1:3] == ["no", "permissions"] else STATES.get(p[1])
        if not state or not SERIAL.fullmatch(p[0].replace("?", "0")):
            continue
        model = next((field[6:].replace("_", " ") for field in p[2:] if field.startswith("model:")), "")
        devices.append({"serial": p[0], "state": state, "model": model[:80], "wireless": ":" in p[0] or p[0].endswith("._adb-tls-connect._tcp")})
    return devices[:64]


def _verify_adb(output, error, code):
    if code or re.search(r"(?:^|\n)(?:failed|error|unable|cannot)", output + "\n" + error, re.I):
        text = output + "\n" + error
        raise AdbError("broken" if BROKEN.search(text) else "device" if NOT_READY.search(text) else "command")
    return output


def _redact(text, args, input_text):
    text = " | ".join(line.strip() for line in text.splitlines() if line.strip())
    for secret in (*(arg for flag, arg in zip(args, args[1:]) if flag in ("-s", "dashhub_companion_ticket")), (input_text or "").strip()):
        if secret:
            text = text.replace(secret, "***")
    return PRIVATE.sub("***", text).replace(str(Path.home()), "~")[:600]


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
        self.failures = {}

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
                roots += (Path(local) / "Microsoft/WinGet/Packages").glob("Google.PlatformTools_*")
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
        words = args[2:] if args[0] == "-s" else args
        name = " ".join(words[:2] if words[0] == "shell" else words[:1])
        text = ""
        try:
            result = await asyncio.to_thread(subprocess.run, [path, *args], input=input_text, env=clean_env(),
                                             capture_output=True, encoding="utf-8", errors="replace", timeout=timeout,
                                             creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0)
            text = f"exit {result.returncode}\n{result.stderr}\n{result.stdout}"
            output = _verify_adb(result.stdout, result.stderr, result.returncode)
        except subprocess.TimeoutExpired:
            error, text = AdbError("timeout"), f"no answer after {timeout} s"
        except OSError as failed:
            error, text = AdbError("broken"), failed.strerror or type(failed).__name__
        except AdbError as failed:
            error = failed
        else:
            self.failures.pop(name, None)
            return output
        detail = _redact(text, args, input_text)
        # The settings page scans every few seconds: the same failure is written once.
        if self.failures.get(name) != detail:
            self.failures[name] = detail
            print(f"Companion ADB {name}: {detail}", flush=True)
        raise error

    async def devices(self):
        found = parse_devices(await self.adb("devices", "-l"))
        for device in found:
            if device["state"] == "device":
                try:
                    listed = await self.adb("-s", device["serial"], "shell", "pm", "list", "packages", "--user", "0", PACKAGE)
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
            except AdbError as error:
                raise AdbError("install" if str(error) == "command" else str(error)) from None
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

    async def start(self, settings, serial, profile, issue=None, wake=False):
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
                ticket = issue(link=self.screen, serial=serial, transport="adb-wifi" if device["wireless"] else "usb", profile=profile)
                extra = ("--es", "dashhub_companion_ticket", ticket["ticket"])
            extra = ("--es", "dashhub_url", shlex.quote(url), *extra)
            result = None
            if wake:
                # Lights the screen only: Android's lock screen stays in place.
                await self.adb("-s", serial, "shell", "input", "keyevent", "KEYCODE_WAKEUP")
                try:
                    result = await self.adb("-s", serial, "shell", "am", "start", "-n", WAKE_ACTIVITY, *extra)
                except AdbError:
                    pass
            if result is None:
                result = await self.adb("-s", serial, "shell", "am", "start", "-W", "-n", ACTIVITY, *extra)
            if "Error type" in result or "does not exist" in result:
                raise AdbError("app")
        except BaseException as error:
            await self.stop(settings)
            listener.close()
            if isinstance(error, OSError):
                raise AdbError("unavailable") from None
            raise

    async def wake_usb(self, settings, companions, tries=18, pause=10):
        """At start, reopens the first opted-in USB tablet that is plugged in and still trusts this PC."""
        for attempt in range(tries):
            if attempt:
                await asyncio.sleep(pause)
            wanted = companions.usb_wakes()
            if not wanted or self.serial:
                return
            async with self.lock:
                if self.serial:
                    return
                try:
                    found = [d for d in parse_devices(await self.adb("devices", "-l")) if d["state"] == "device" and not d["wireless"]]
                except AdbError as error:
                    if str(error) == "missing":
                        return
                    continue
                for uid, binding, profile in wanted:
                    serial = next((d["serial"] for d in found if hmac.compare_digest(digest(d["serial"]), binding)), None)
                    if serial:
                        try:
                            await self.start(settings, serial, profile, companions.issue, wake=True)
                        except AdbError as error:
                            companions.log("USB wake failed", uid, reason=str(error))
                            break
                        companions.log("USB wake succeeded", uid)
                        return
