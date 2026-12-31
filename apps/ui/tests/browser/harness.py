"""What every browser suite shares: a real server from source in a temporary data folder, and small helpers for the page."""
import json
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
VERSION = json.loads((ROOT / "apps/desktop/src-tauri/tauri.conf.json").read_text(encoding="utf-8"))["version"]


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def start(data, port, *, companion_lan=False, desktop=False):
    every = sorted(p.name for p in (ROOT / "plugins").iterdir() if (p / "plugin.py").exists() and not p.name.startswith("_"))
    (data / "settings.json").write_text(json.dumps({"port": port, "language": "en", "onboarded": True, "autostart": False, "opted": every, "seen_version": VERSION}))
    code = """
import runpy
import sys
sys.path.insert(0, 'apps/server')
from dashhub import appearance
from dashhub.host import Host

appearance.read = lambda *_: {"os": "test"}

discover = Host.discover

async def no_accounts(*args, **kwargs):
    pass

def discover_test_plugins(host):
    discover(host)
    if agents := host.plugins.get("agents"):
        agents._refresh_hooks = lambda: None
        agents._accounts = agents._quotas = no_accounts
        agents.config["codex"] = False

Host.discover = discover_test_plugins
if '--companion-lan-fixture' in sys.argv:
    from aiohttp import web
    from dashhub import web as dashweb
    from dashhub.routes import device_names

    @web.middleware
    async def simulated_phone(req, handler):
        if req.remote == '127.0.0.1' and req.headers.get('X-Test-Companion') == 'android':
            req = req.clone(remote='192.168.10.42')
        return await handler(req)

    make_app = dashweb.make_app
    def app_with_phone(*args, **kwargs):
        app = make_app(*args, **kwargs)
        app.middlewares.insert(0, simulated_phone)
        return app
    dashweb.make_app = app_with_phone
    device_names._reverse_name = lambda ip: 'workshop.local' if ip == '192.168.10.43' else ''
if '--desktop-fixture' in sys.argv:
    from types import SimpleNamespace
    from dashhub import desktop, web as dashweb
    from dashhub.platform.linux import deps

    # The setup adds a step for the tools this computer misses.
    deps.status = lambda: {"linux": True, "missing": [], "script": ""}

    async def monitors():
        return [{"id": f"m{n}", "name": name, "primary": n == 1, "area": [n * 1920, 0, 1920, 1080], "work": [n * 1920, 0, 1920, 1032], "scale": 1,
                 "wallpaper": {"path": None, "position": "fill", "color": "#203040"}} for n, name in enumerate(("Left", "Right"))]

    desktop.system = lambda: SimpleNamespace(monitors=monitors, problem=lambda: None, FULL_SCREEN=True)
    make_plain = dashweb.make_app
    def app_with_desktop(*args, **kwargs):
        app = make_plain(*args, **kwargs)
        app["desktop"] = app["host"].desktop = desktop.Desktop(app["host"])
        return app
    dashweb.make_app = app_with_desktop
runpy.run_module('dashhub', run_name='__main__')
"""
    # A file, not a pipe: nobody reads a pipe during the test, and a full one freezes the server.
    log = tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace")
    server = subprocess.Popen([sys.executable, "-c", code, "--data", str(data), *(["--companion-lan-fixture"] if companion_lan else []), *(["--desktop-fixture"] if desktop else [])], cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    for _ in range(60):
        try:
            socket.create_connection(("127.0.0.1", port), timeout=1).close()
            return server
        except OSError:
            if server.poll() is not None:
                sys.exit(f"the server stopped:\n{log.seek(0) or log.read()}")
            time.sleep(1)
    server.kill()
    sys.exit(f"the server never listened on {port}:\n{log.seek(0) or log.read()}")


def open_loaded(page, url):
    # WebKit logs an extension import cut short by the next navigation as an error.
    page.goto(url)
    page.wait_for_function("window.DashHub?.plugins.value.length > 0")
    # The page is drawn under the opening screen, which takes the clicks.
    page.wait_for_selector(".boot", state="detached")


# WebKit on Windows fires no contextmenu for a right click, so the event is sent as the browser would.
MENU_AT = """(el, [dx, dy]) => { const r = el.getBoundingClientRect();
  el.dispatchEvent(new MouseEvent("contextmenu", { clientX: r.left + dx, clientY: r.top + dy, bubbles: true, cancelable: true, button: 2 })); }"""
