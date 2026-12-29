import asyncio
import base64
import contextlib
import html
import itertools
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import aiohttp
import psutil
from aiohttp import web

from ..core import i18n
from ..platform.xdg import clean_env, die_with_parent

COOKIE = "dashhub_old_tablet"
MARK = "DashHubOldTablet"
AGENT = f"Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36 {MARK}"
APK = Path(__file__).resolve().parents[1] / "assets" / "old-tablet.apk"
BOUNDARY = "dashhubframe"
FPS = 12
QUALITY = 65
KEEPALIVE = 5
LINGER = 20
MAX_VIEWS = 6
TOUCHES = {"down": "touchStart", "move": "touchMove", "up": "touchEnd", "cancel": "touchCancel"}
WINDOWS = (("Google Chrome", "chrome.exe", r"Google\Chrome\Application"), ("Microsoft Edge", "msedge.exe", r"Microsoft\Edge\Application"),
           ("Brave", "brave.exe", r"BraveSoftware\Brave-Browser\Application"))
MACOS = (("Google Chrome", "Google Chrome"), ("Microsoft Edge", "Microsoft Edge"), ("Brave", "Brave Browser"), ("Chromium", "Chromium"))
LINUX = (("Google Chrome", "google-chrome-stable"), ("Google Chrome", "google-chrome"), ("Chromium", "chromium"), ("Chromium", "chromium-browser"),
         ("Microsoft Edge", "microsoft-edge-stable"), ("Microsoft Edge", "microsoft-edge"), ("Brave", "brave-browser"))


class BrowserError(Exception):
    pass


def _registered(exe):
    import winreg

    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        with contextlib.suppress(OSError):
            yield winreg.QueryValue(root, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe}").strip('"')


def find_browser():
    """The first installed browser that can draw pages without a window, as (name, path)."""
    if sys.platform == "win32":
        roots = [os.environ.get(key, "") for key in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")]
        for name, exe, folder in WINDOWS:
            for path in (*_registered(exe), *(os.path.join(root, folder, exe) for root in roots if root)):
                if os.path.isfile(path):
                    return name, path
    elif sys.platform == "darwin":
        for name, app in MACOS:
            for root in (Path("/Applications"), Path.home() / "Applications"):
                path = root / f"{app}.app/Contents/MacOS/{app}"
                if path.is_file():
                    return name, str(path)
    else:
        for name, command in LINUX:
            path = shutil.which(command)
            # A snap cannot use a profile in DashHub's folder. Ubuntu's chromium-browser is a script that opens the snap.
            if path and not path.startswith("/snap/") and not (command == "chromium-browser" and os.path.exists("/snap/bin/chromium")):
                return name, path
    return None


def _end_with_us(process):
    """Windows closes the browser with DashHub, even when DashHub is killed. Linux does it through die_with_parent."""
    import win32job

    job = win32job.CreateJobObject(None, "")
    info = win32job.QueryInformationJobObject(job, win32job.JobObjectExtendedLimitInformation)
    info["BasicLimitInformation"]["LimitFlags"] = win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    win32job.SetInformationJobObject(job, win32job.JobObjectExtendedLimitInformation, info)
    win32job.AssignProcessToJobObject(job, int(process._handle))
    return job


def _clear(parent):
    """Ends the browser a killed DashHub left behind (macOS has no way to tie it to us) and removes the old profiles."""
    for old in parent.iterdir():
        with contextlib.suppress(OSError, ValueError, psutil.Error):
            left = psutil.Process(int((old / "browser.pid").read_text("ascii")))
            if any(str(old) in part for part in left.cmdline()):
                left.kill()
                left.wait(5)
        shutil.rmtree(old, True)


class Browser:
    """One browser without a window, driven over its DevTools socket."""

    def __init__(self):
        self.process = self.job = self.http = self.ws = self.reader = self.folder = None
        self.ids, self.calls, self.listeners = itertools.count(1), {}, {}
        self.on_close = lambda: None

    async def start(self, path, parent):
        parent.mkdir(parents=True, exist_ok=True)
        await asyncio.to_thread(_clear, parent)
        self.folder = tempfile.mkdtemp(dir=parent)
        flags = ["--headless=new", "--remote-debugging-port=0", f"--user-data-dir={self.folder}", f"--user-agent={AGENT}", "--no-first-run",
                 "--no-default-browser-check", "--disable-extensions", "--disable-sync", "--disable-background-networking", "--mute-audio",
                 "--hide-scrollbars", "--autoplay-policy=no-user-gesture-required", "--disable-background-timer-throttling",
                 "--disable-renderer-backgrounding", "--disable-backgrounding-occluded-windows", "about:blank"]
        extra = {"preexec_fn": die_with_parent} if sys.platform.startswith("linux") else {}
        self.process = subprocess.Popen([path, *flags], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                        env=clean_env(), **extra)
        if sys.platform == "win32":
            self.job = _end_with_us(self.process)
        (Path(self.folder) / "browser.pid").write_text(str(self.process.pid), "ascii")
        port = Path(self.folder) / "DevToolsActivePort"
        for _ in range(150):
            with contextlib.suppress(OSError):
                lines = port.read_text("ascii").split()
                if len(lines) == 2:
                    break
            if self.process.poll() is not None:
                raise BrowserError(f"the browser stopped with code {self.process.returncode}")
            await asyncio.sleep(0.1)
        else:
            raise BrowserError("the browser did not start in time")
        self.http = aiohttp.ClientSession()
        self.ws = await self.http.ws_connect(f"ws://127.0.0.1:{lines[0]}{lines[1]}", max_msg_size=0)
        self.reader = asyncio.create_task(self._read())

    async def _read(self):
        try:
            async for message in self.ws:
                if message.type is not aiohttp.WSMsgType.TEXT:
                    break
                data = json.loads(message.data)
                if "id" in data:
                    call = self.calls.pop(data["id"], None)
                    if call and not call.done():
                        if "error" in data:
                            call.set_exception(BrowserError(data["error"].get("message", "error")))
                        else:
                            call.set_result(data["result"])
                elif listener := self.listeners.get(data.get("sessionId")):
                    listener(data["method"], data["params"])
        finally:
            for call in self.calls.values():
                if not call.done():
                    call.set_exception(BrowserError("the browser closed"))
            self.calls.clear()
            self.on_close()

    async def tell(self, method, session=None, **params):
        if self.reader.done():
            raise BrowserError("the browser closed")
        try:
            await self.ws.send_json({"id": next(self.ids), "method": method, "params": params, **({"sessionId": session} if session else {})})
        except (ConnectionError, RuntimeError, aiohttp.ClientError):
            raise BrowserError("the browser closed") from None

    async def call(self, method, session=None, **params):
        if self.reader.done():
            raise BrowserError("the browser closed")
        number = next(self.ids)
        self.calls[number] = answer = asyncio.get_running_loop().create_future()
        try:
            await self.ws.send_json({"id": number, "method": method, "params": params, **({"sessionId": session} if session else {})})
            return await asyncio.wait_for(answer, 15)
        except TimeoutError:
            raise BrowserError(f"{method} took too long") from None
        except (ConnectionError, RuntimeError, aiohttp.ClientError):
            raise BrowserError("the browser closed") from None
        finally:
            self.calls.pop(number, None)

    def end(self):
        if self.process and self.process.poll() is None:
            self.process.terminate()

    async def stop(self):
        self.on_close = lambda: None
        if self.ws and not self.ws.closed:
            with contextlib.suppress(BrowserError):
                await self.tell("Browser.close")
        if self.process:
            try:
                await asyncio.to_thread(self.process.wait, 5)
            except subprocess.TimeoutExpired:
                self.process.kill()
                await asyncio.to_thread(self.process.wait)
        if self.job:
            self.job.Close()
        if self.reader:
            self.reader.cancel()
        if self.http:
            await self.http.close()
        if self.folder:
            await asyncio.to_thread(shutil.rmtree, self.folder, True)


class View:
    """The dashboard as one tablet sees it: a private tab, with the tablet's size and rights."""

    def __init__(self, screen, size):
        self.id, self.token = secrets.token_urlsafe(16), secrets.token_urlsafe(32)
        self.screen, self.size = screen, size
        self.context = self.session = self.frame = None
        self.seq = self.viewers = 0
        self.left = self.touched = 0.0
        self.waiting, self.closed, self.fresh, self.loaded = [], False, asyncio.Event(), asyncio.Event()

    def event(self, method, params):
        if method == "Page.screencastFrame":
            self.waiting.append(params["sessionId"])
            self.frame = base64.b64decode(params["data"])
            self.seq += 1
            self._wake()
        elif method == "Page.domContentEventFired":
            self.loaded.set()
        elif method == "Inspector.targetCrashed":
            self.close()

    def close(self):
        self.closed = True
        self.loaded.set()
        self._wake()

    def _wake(self):
        self.fresh.set()
        self.fresh = asyncio.Event()


def clean_size(query):
    try:
        width, height, density = int(query["w"]), int(query["h"]), float(query.get("density", 1))
    except (KeyError, ValueError):
        raise web.HTTPBadRequest() from None
    if not (240 <= width <= 2560 and 240 <= height <= 2560 and 0.5 <= density <= 4):
        raise web.HTTPBadRequest()
    return width, height, density


def clean_touches(body):
    events = body.get("events") if isinstance(body, dict) else None
    if not isinstance(events, list) or len(events) > 200:
        raise web.HTTPBadRequest()
    out = []
    for event in events:
        if not (isinstance(event, list) and len(event) == 3 and event[0] in TOUCHES
                and all(isinstance(n, (int, float)) and not isinstance(n, bool) and 0 <= n <= 1 for n in event[1:])):
            raise web.HTTPBadRequest()
        out.append(event)
    return out


class OldTablets:
    """Shows the dashboard on tablets whose own browser is too old for it: a browser on this PC draws the page and the
    tablet gets pictures of it. Off until the owner turns it on, and the browser only runs while a tablet is watching."""

    def __init__(self, settings, folder, access):
        self.settings, self.folder, self.access = settings, folder / "old-tablets", access
        self.runner = self.port = self.browser = None
        self.views, self.lock, self.tasks, self.over = {}, asyncio.Lock(), set(), False

    @property
    def on(self):
        return bool(self.settings.get("old_tablets")) and not self.settings.get("_server") and not self.over

    def status(self):
        found = find_browser()
        return {"on": self.on, "browser": found[0] if found else None, "tablets": sum(v.viewers for v in list(self.views.values())),
                "address": f"{self.settings['hub_url']}old-tablet"}

    def is_request(self, req):
        return self.port is not None and req.transport is not None and req.transport.get_extra_info("sockname") == ("127.0.0.1", self.port)

    def request(self, req):
        """A page drawn for a tablet has that tablet's rights, never those of this PC."""
        host = f"127.0.0.1:{self.port}"
        if (req.host != host or req.headers.get("Origin", f"http://{host}") != f"http://{host}"
                or req.headers.get("Sec-Fetch-Site") not in (None, "none", "same-origin")):
            raise web.HTTPForbidden()
        token = req.cookies.get(COOKIE, "").encode()
        view = next((v for v in self.views.values() if secrets.compare_digest(v.token.encode(), token)), None)
        if view is None or not self.on:
            raise web.HTTPForbidden()
        return req.clone(remote=view.screen)

    async def _listen(self):
        # Kept open until DashHub stops: a request on this port must never be taken for one of this PC.
        if self.port is None:
            listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            listener.bind(("127.0.0.1", 0))
            listener.listen()
            self.port = listener.getsockname()[1]
            await web.SockSite(self.runner, listener).start()

    async def _launch(self):
        found = await asyncio.to_thread(find_browser)
        if not found:
            raise BrowserError("no_browser")
        browser = self.browser = Browser()

        def closed():
            if self.browser is browser:
                self._later(self.stop())

        try:
            await browser.start(found[1], self.folder)
            if not self.on:
                raise BrowserError("turned off")
        except BaseException:
            self.browser = None
            await browser.stop()
            raise
        browser.on_close = closed
        print(f"Old tablets: {found[0]} started.", flush=True)

    async def _open(self, screen, size):
        view, browser = View(screen, size), self.browser
        width, height, density = size
        self.views[screen, size] = view
        try:
            view.context = (await browser.call("Target.createBrowserContext"))["browserContextId"]
            target = (await browser.call("Target.createTarget", url="about:blank", browserContextId=view.context))["targetId"]
            view.session = (await browser.call("Target.attachToTarget", targetId=target, flatten=True))["sessionId"]
            browser.listeners[view.session] = view.event
            url = f"http://127.0.0.1:{self.port}/"
            await browser.call("Storage.setCookies", browserContextId=view.context,
                               cookies=[{"name": COOKIE, "value": view.token, "url": url, "httpOnly": True, "sameSite": "Strict"}])
            await browser.call("Browser.setDownloadBehavior", browserContextId=view.context, behavior="deny")
            await browser.call("Page.enable", view.session)
            await browser.call("Emulation.setDeviceMetricsOverride", view.session, width=round(width / density), height=round(height / density),
                               deviceScaleFactor=density, mobile=True)
            await browser.call("Emulation.setTouchEmulationEnabled", view.session, enabled=True)
            await browser.call("Emulation.setFocusEmulationEnabled", view.session, enabled=True)
            await browser.call("Page.navigate", view.session, url=url)
            # The browser refuses to send pictures while it still swaps the empty page for this one.
            await asyncio.wait_for(view.loaded.wait(), 15)
            await browser.call("Page.startScreencast", view.session, format="jpeg", quality=QUALITY, maxWidth=width, maxHeight=height)
        except BaseException:
            await self._drop(view)
            raise
        return view

    async def _drop(self, view):
        if self.views.get((view.screen, view.size)) is view:
            del self.views[view.screen, view.size]
        view.close()
        if self.browser:
            self.browser.listeners.pop(view.session, None)
            if view.context:
                with contextlib.suppress(BrowserError):
                    await self.browser.call("Target.disposeBrowserContext", browserContextId=view.context)

    async def _join(self, screen, size):
        async with self.lock:
            if not self.on:
                raise BrowserError("turned off")
            await self._listen()
            view = self.views.get((screen, size))
            if view and view.closed:
                await self._drop(view)
                view = None
            if not view:
                if len(self.views) >= MAX_VIEWS:
                    unwatched = next((v for v in self.views.values() if not v.viewers), None)
                    if unwatched is None:
                        raise web.HTTPTooManyRequests()
                    await self._drop(unwatched)
                try:
                    if not self.browser:
                        await self._launch()
                    view = await self._open(screen, size)
                except BaseException:
                    self._later(self._tidy())
                    raise
            view.viewers += 1
            return view

    def _later(self, work):
        task = asyncio.create_task(work)
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    def _leave(self, view):
        view.viewers -= 1
        view.left = time.monotonic()
        if not view.viewers:
            self._later(self._let_go(view))
            self._later(self._tidy())

    async def _let_go(self, view):
        # The connection may have dropped with a finger down: nothing stays held in the page.
        with contextlib.suppress(BrowserError):
            await self.browser_of(view).tell("Input.dispatchTouchEvent", view.session, type="touchCancel", touchPoints=[])

    async def _tidy(self):
        await asyncio.sleep(LINGER + 0.1)
        async with self.lock:
            for view in [v for v in self.views.values() if not v.viewers and time.monotonic() - v.left >= LINGER]:
                await self._drop(view)
            if not self.views:
                await self._quit()

    async def _quit(self):
        browser, self.browser = self.browser, None
        if browser:
            await browser.stop()
            print("Old tablets: browser closed.", flush=True)

    async def stop(self, over=False):
        self.over = self.over or over
        # Ends the browser first: a tablet that is connecting holds the lock until then.
        if self.browser:
            self.browser.end()
        for view in self.views.values():
            view.close()
        async with self.lock:
            for view in self.views.values():
                view.close()
            self.views.clear()
            await self._quit()

    async def stream(self, req):
        # Only a tablet gets a page: one drawn for this PC would have its rights, and a website could ask for it.
        if req["role"] == "admin" or req.headers.get("Sec-Fetch-Site") not in (None, "none", "same-origin"):
            raise web.HTTPForbidden()
        if not self.on:
            return web.json_response({"error": "off"}, status=409)
        size = clean_size(req.query)
        try:
            view = await self._join(req.remote, size)
        except (BrowserError, OSError, TimeoutError, aiohttp.ClientError) as error:
            print(f"Old tablets: {error or 'the page did not load in time'}", flush=True)
            return web.json_response({"error": "no_browser" if str(error) == "no_browser" else "browser"}, status=503)
        resp = web.StreamResponse(headers={"Content-Type": f"multipart/x-mixed-replace; boundary={BOUNDARY}", "Cache-Control": "no-store",
                                           "X-DashHub-View": view.id})
        try:
            await resp.prepare(req)
            await self._send(req, resp, view)
        except (ConnectionError, BrowserError):
            pass
        except TimeoutError:
            # The tablet left without a word. Its connection would hold the pictures it never read.
            if req.transport:
                req.transport.abort()
        finally:
            self._leave(view)
        return resp

    async def _send(self, req, resp, view):
        sent = 0
        while True:
            if view.seq == sent:
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(view.fresh.wait(), KEEPALIVE)
            if view.closed or not self.on or self.access(self.settings, req.remote) == "none":
                return
            part = b"\r\n"
            if view.frame:
                part = f"--{BOUNDARY}\r\nContent-Type: image/jpeg\r\nContent-Length: {len(view.frame)}\r\n\r\n".encode() + view.frame + b"\r\n"
            sent = view.seq
            await asyncio.wait_for(resp.write(part), 20)
            # The browser draws its next picture only once this one is acknowledged, so the tablet sets the pace.
            await asyncio.sleep(1 / 30 if time.monotonic() - view.touched < 1 else 1 / FPS)
            waiting, view.waiting = view.waiting, []
            for number in waiting:
                await self.browser_of(view).tell("Page.screencastFrameAck", view.session, sessionId=number)

    def browser_of(self, view):
        if view.closed or not self.browser:
            raise BrowserError("the browser closed")
        return self.browser

    async def touch(self, req):
        view = next((v for v in self.views.values() if v.id == req.query.get("view") and v.screen == req.remote), None)
        if view is None:
            raise web.HTTPNotFound()
        try:
            events = clean_touches(await req.json())
        except ValueError:
            raise web.HTTPBadRequest() from None
        width, height, density = view.size
        view.touched = time.monotonic()
        try:
            for kind, x, y in events:
                points = [{"x": x * width / density, "y": y * height / density}] if kind in ("down", "move") else []
                await self.browser_of(view).tell("Input.dispatchTouchEvent", view.session, type=TOUCHES[kind], touchPoints=points)
        except BrowserError:
            raise web.HTTPServiceUnavailable() from None
        return web.json_response({"ok": True})


PAGE = """<!doctype html>
<html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">{refresh}<title>DashHub</title>
<style>body{{margin:0;background:#08070d;color:#d8d0cd;font:17px/1.45 sans-serif}}div{{max-width:460px;margin:32px auto;padding:24px;border-radius:14px;background:#1a191f}}
h1{{margin:0 0 12px;font-size:22px;font-weight:normal}}p{{margin:0 0 16px}}a{{display:block;margin:0 0 20px;padding:14px;border-radius:10px;background:#d12939;color:#fff;text-align:center;text-decoration:none}}</style></head>
<body><div><h1>{title}</h1>{body}</div></body></html>"""


def install_page(tablets, host):
    def text(key):
        return html.escape(i18n.t(key))

    server = tablets.settings.get("_server")
    refresh = "" if tablets.on or server else '<meta http-equiv="refresh" content="5">'
    if tablets.on:
        name = html.escape(host, quote=True) if re.fullmatch(r"[A-Za-z0-9.-]+(:\d+)?", host) else ""
        body = (f'<p>{text("core.old_tablet_step_install")}</p><a href="/old-tablet.apk">{text("core.old_tablet_download")}</a>'
                f'<p>{text("core.old_tablet_step_open")}</p><a href="dashhub-old://{name}/">{text("core.old_tablet_open")}</a>')
    else:
        body = f'<p>{text("core.old_tablet_server" if server else "core.old_tablet_off")}</p>'
    return PAGE.format(lang=html.escape(i18n.current()), refresh=refresh, title=text("core.old_tablet_title"), body=body)
