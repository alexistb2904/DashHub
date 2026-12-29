"""Deezer has no program or service to control it from outside. Its desktop app is a web page in a window, and started with a port it answers
the tools of web developers there: this is how DashHub asks its page to play, and reads what it plays. The port only answers this computer."""
import asyncio
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit

import aiohttp

from dashhub.toolkit.musicapp import AppError, processes

PORT = 47631
FLAGS = [f"--remote-debugging-port={PORT}"]
SCRIPT = Path(__file__).with_name("page.js").read_text("utf-8").strip().removesuffix(";")
FLATPAK = "dev.aunetx.deezer"


class Unlinked(Exception):
    pass


class Page:
    def __init__(self, http, port=PORT, host="deezer.com"):
        self.http, self.port, self.host = http, port, host
        self.ws, self.sent, self.lock = None, 0, asyncio.Lock()

    async def close(self):
        ws, self.ws = self.ws, None
        if ws:
            await ws.close()

    async def _open(self):
        if self.ws is None or self.ws.closed:
            async with self.http.get(f"http://127.0.0.1:{self.port}/json/list", timeout=aiohttp.ClientTimeout(total=2)) as r:
                targets = await r.json(content_type=None)
            # Another program could hold this port: only a page of Deezer is ever given a script.
            page = next((t for t in targets if self._ours(t)), None)
            if page is None:
                raise AppError("starting")
            self.ws = await self.http.ws_connect(page["webSocketDebuggerUrl"], max_msg_size=32 << 20, timeout=aiohttp.ClientWSTimeout(ws_close=1))
        return self.ws

    def _ours(self, target):
        name = urlsplit(str(target.get("url"))).hostname or ""
        socket = urlsplit(str(target.get("webSocketDebuggerUrl") or ""))
        return (name == self.host or name.endswith("." + self.host)) and socket.hostname in ("127.0.0.1", "localhost") and socket.port == self.port

    async def run(self, op, **args):
        async with self.lock:
            try:
                async with asyncio.timeout(12):
                    ws = await self._open()
                    self.sent += 1
                    await ws.send_json({"id": self.sent, "method": "Runtime.evaluate", "params": {
                        "expression": f"({SCRIPT.partition(chr(10))[2]})({json.dumps(op)}, {json.dumps(args)})", "awaitPromise": True, "returnByValue": True}})
                    while True:
                        msg = await ws.receive()
                        if msg.type != aiohttp.WSMsgType.TEXT:
                            raise AppError("starting")
                        answer = json.loads(msg.data)
                        if answer.get("id") == self.sent:
                            break
            except AppError:
                await self.close()
                raise
            except (aiohttp.ClientError, OSError, TimeoutError, ValueError) as e:
                linked = self.ws is not None
                await self.close()
                raise (AppError("not_answering") if linked else Unlinked()) from e
            except asyncio.CancelledError:
                await self.close()
                raise
        result = answer.get("result") or {}
        value = (result.get("result") or {}).get("value")
        if "exceptionDetails" in result or not isinstance(value, dict):
            raise AppError("not_answering")
        if value.get("problem"):
            raise AppError(value["problem"])
        return value["result"]


def running():
    return processes("deezer", "deezer-desktop")


def _quit(found):
    if sys.platform == "win32":
        # Closing its windows lets Deezer save what it has. It may answer by hiding in the tray, so what is left is then ended.
        subprocess.run(["taskkill", "/IM", "Deezer.exe"], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW, timeout=10)
    else:
        for p in found:
            _end(p.terminate)
    until = time.monotonic() + 3
    while time.monotonic() < until and running():
        time.sleep(0.2)
    for p in running():
        _end(p.kill)
    time.sleep(0.5)


def _end(call):
    import psutil

    try:
        call()
    except psutil.Error:
        pass


def _store_id():
    packages = Path(os.environ.get("LOCALAPPDATA", "")) / "Packages"
    if not any(packages.glob("Deezer.*")):
        return None
    from dashhub.platform.windows.windowing import _store_apps

    return next((path for _, path in _store_apps() if path.lower().startswith("deezer.") and "!" in path), None)


def _activate(app_id):
    """Opens an app of the Microsoft Store with arguments, which a shortcut to it can't carry."""
    from ctypes import HRESULT, POINTER, c_wchar_p
    from ctypes.wintypes import DWORD

    import comtypes
    from comtypes.client import CreateObject

    class Manager(comtypes.IUnknown):
        _iid_ = comtypes.GUID("{2e941141-7f97-4756-ba1d-9decde894a3d}")
        _methods_ = [comtypes.COMMETHOD([], HRESULT, "ActivateApplication", (["in"], c_wchar_p, "app"), (["in"], c_wchar_p, "arguments"),
                                        (["in"], DWORD, "options"), (["out"], POINTER(DWORD), "process"))]

    comtypes.CoInitialize()
    try:
        CreateObject(comtypes.GUID("{45BA127D-10A8-46EA-8AB7-56EA9078943C}"), interface=Manager).ActivateApplication(app_id, " ".join(FLAGS), 0)
    except (comtypes.COMError, OSError) as e:
        raise AppError("missing") from e
    finally:
        comtypes.CoUninitialize()


def restart():
    """Starts Deezer with the port, after closing the one that runs without it."""
    found = running()
    exe = next((p.info["exe"] for p in found if p.info["exe"]), None)
    if sys.platform == "win32":
        at_home = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/deezer-desktop/Deezer.exe"
        exe = None if exe and "windowsapps" in exe.lower() else exe or (str(at_home) if at_home.is_file() else None)
        store = None if exe else _store_id()
        if not exe and not store:
            raise AppError("missing")
        command = [exe] if exe else None
    elif sys.platform == "darwin":
        if not any((Path(root) / "Deezer.app").is_dir() for root in ("/Applications", Path.home() / "Applications")):
            raise AppError("missing")
        command = ["open", "-a", "Deezer", "--args"]
    else:
        from shutil import which

        installed = which("deezer-desktop") or which("deezer")
        sandboxed = which("flatpak") and subprocess.run(["flatpak", "info", FLATPAK], capture_output=True, timeout=10).returncode == 0
        if not installed and not sandboxed:
            raise AppError("missing")
        command = [installed] if installed else ["flatpak", "run", FLATPAK]
    if found:
        _quit(found)
    if command is None:
        # A thread of its own: a shared one may already use COM in another mode.
        with ThreadPoolExecutor(1) as pool:
            return pool.submit(_activate, store).result()
    detached = {"creationflags": subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP} if sys.platform == "win32" else {"start_new_session": True}
    subprocess.Popen([*command, *FLAGS], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     cwd=Path(command[0]).parent if sys.platform == "win32" else None, **detached)
