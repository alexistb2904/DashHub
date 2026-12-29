"""Loads every example the way a user would: installed as an extension, imported as a profile, pasted as a widget, sent as a webhook."""
import asyncio
import contextlib
import copy
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
SERVER = Path(__file__).resolve().parents[2]
EXAMPLES = SERVER.parents[1] / "examples"
sys.path.insert(0, str(SERVER))
import aiohttp  # noqa: E402
from aiohttp import web  # noqa: E402
from aiohttp.test_utils import TestServer  # noqa: E402

from dashhub.builtin import BUILTIN  # noqa: E402
from dashhub.core.paths import PLUGINS, USER_PLUGINS  # noqa: E402
from dashhub.dashboard import deck, profiles, widget_code  # noqa: E402
from dashhub.extensions import market  # noqa: E402
from dashhub.extensions.host import Host  # noqa: E402
from dashhub.routes import push as push_routes  # noqa: E402

FILES = {"README.md", "extensions", "webhooks", "custom-html", "themes", "profiles", "mcp"}


def archive(folder):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        for file in sorted(folder.rglob("*")):
            if file.is_file() and "__pycache__" not in file.parts:
                z.write(file, f"{folder.name}-1.0.0/{file.relative_to(folder).as_posix()}")
    return buffer.getvalue()


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def check_actions(actions, host, where):
    for a in deck.walk(actions):
        assert a["do"] in declared(host), f"{where}: no action {a['do']}"
        unknown = set(a) - {"do", "note"} - {f["key"] for f in declared(host)[a["do"]]["fields"]}
        assert not unknown, f"{where}: {a['do']} has no field {unknown}"


def declared(host):
    return {f"{p.id}.{key}": meta for p in host.plugins.values() for key, (meta, _) in p.declared("action").items()}


def install(host, folder):
    pid = folder.name
    assert market.SLUG.fullmatch(pid), f"{pid}: the marketplace refuses this folder name"
    files = market.unpack(archive(folder), pid)
    market.install(files, pid, USER_PLUGINS)
    host._load(USER_PLUGINS / pid)
    assert pid not in host.extension_errors, f"{pid}: {host.extension_errors[pid]}"
    plugin = host.plugins[pid]

    texts = json.loads((folder / "locales" / "en.json").read_text("utf-8"))
    code = "".join(f.read_text("utf-8") for f in sorted(folder.glob("*.py")) + sorted(folder.glob("*.js")))
    actions = {f"{pid}.{key}" for key in plugin.declared("action")}
    types = {w["type"] for w in plugin.widgets}
    lit = {meta["active"] for meta, _ in plugin.declared("action").values() if meta["active"]}
    used = set(re.findall(rf"[\"']({pid}\.[a-z_]+)[\"']", code)) - actions - types - lit
    assert used <= set(texts), f"{pid}: texts missing from en.json: {used - set(texts)}"
    assert not {k for k in texts if f'"{k}"' not in code}, f"{pid}: texts nobody uses"
    for w in plugin.widgets:
        assert w["type"].startswith(f"{pid}.") and set(w["may"]) <= actions
        assert f'"{w["type"]}"' in (folder / "widget.js").read_text("utf-8")
    return plugin


async def extensions(host):
    folders = sorted(p for p in (EXAMPLES / "extensions").iterdir() if p.is_dir())
    plugins = {p.id: p for p in (install(host, f) for f in folders)}

    counter = plugins["hello_counter"]
    await counter.start()
    counter.add()
    assert host.state["hello_counter"] == {"count": 1}

    watch = plugins["live_widget"]
    await watch.start()
    watch.toggle()
    assert await watch.poll() == {"seconds": 1, "running": True, "target": 60}

    music = plugins["simple_player"]
    await music.start()
    music.prev()
    music.toggle()
    music.seek(500)
    state = host.state["simple_player"]
    assert state["title"] == "Third time" and state["playing"] and state["pos"] == state["dur"]

    async def stars(req):
        return web.json_response({"stargazers_count": 42})

    app = web.Application()
    app.router.add_get("/repos/{owner}/{name}", stars)
    async with TestServer(app) as server:
        class Http:
            def get(self, url):
                return session.get(url.replace("https://api.github.com", str(server.make_url("")).rstrip("/")))

        session, host.http = host.http, Http()
        try:
            poll = plugins["web_poll"]
            assert await poll.poll() == {"stars": 42} and poll.status() is None
            poll.config["repo"] = "nope"
            assert await poll.poll() == {"stars": None} and poll.status()[0] == "warn"
        finally:
            host.http = session

    hud = plugins["vision_hud"]
    assert not host.enabled(hud), "a vision example is off until its owner turns it on"
    assert (await hud.poll())["status"] == "capture_off"
    hud.config["vision_capture"] = True
    assert (await hud.poll())["status"] in ("calibrate", "install_ocr", "capture_unavailable")


def imported(host):
    for file in sorted((EXAMPLES / "profiles").glob("*.json")):
        data = json.loads(file.read_text("utf-8"))
        seen = profiles.preview(data, host)
        assert not seen["legacy"] and not seen["missing"], f"{file.name}: {seen}"
        assert not any(a["sensitive"] for a in seen["automations"]), f"{file.name}: an automation would wait for approval"
        cfg = deck.empty()
        profiles.apply(cfg, json.loads(json.dumps(data)), host, automations=True)
        before = copy.deepcopy(cfg)
        deck.clean(cfg)
        for part in ("profiles", "pages", "sequences", "automations", "apis"):
            assert cfg[part] == before[part], f"{file.name}: DashHub changes its {part} when it loads"
        for page in data["pages"]:
            for w in page["widgets"]:
                check_actions(w.get("actions"), host, file.name)
        for chain in [*data.get("sequences", []), *data.get("automations", [])]:
            check_actions(chain["actions"], host, file.name)
        assert len(cfg["automations"]) == len(data.get("automations", []))


def widgets(host):
    for file in sorted((EXAMPLES / "custom-html").glob("*.html")):
        widget = {"type": "html", "w": 4, "h": 4, "html": file.read_text("utf-8")}
        manifest = profiles._html_manifest(widget)
        assert manifest.get("summary"), f"{file.name}: its manifest is missing or is not JSON"
        check_actions(manifest.get("actions"), host, file.name)
        out = widget_code.check(widget_code.export(widget, host, file.stem), host)
        assert not out["missing"] and not out["addresses"], f"{file.name}: {out['missing']} {out['addresses']}"


async def webhooks(host):
    folder = EXAMPLES / "webhooks"
    await host.plugins["push"].start()
    app = web.Application()
    app["host"] = host
    app.add_routes(push_routes.routes)
    async with TestServer(app) as server:
        address = str(server.make_url("")).rstrip("/")
        script = load("push_example", folder / "push.py")
        with contextlib.redirect_stdout(io.StringIO()):
            await asyncio.to_thread(script.main, address)
        values = host.plugins["push"].listing()
        assert values["cpu"]["value"] == 41 and values["ram"]["unit"] == "%" and values["visitors"]["value"] == 1
        if os.name != "nt" and shutil.which("curl"):
            done = await asyncio.to_thread(subprocess.run, ["sh", str(folder / "push.sh"), address], capture_output=True, text=True, timeout=30)
            assert done.returncode == 0, done.stderr
            assert {"temperature", "build", "door"} <= set(host.plugins["push"].listing())
    assert "/api/push/" in (folder / "home-assistant.yaml").read_text("utf-8")


async def assistant(host):
    mcp = host.plugins["mcp"]
    await mcp.start()
    app = web.Application()
    for method, name, handler in mcp.routes():
        app.router.add_route(method, f"/p/mcp/{name}", handler)
    client = load("mcp_example", EXAMPLES / "mcp" / "client.py")
    json.loads((EXAMPLES / "mcp" / "mcp.json").read_text("utf-8"))
    async with TestServer(app) as server:
        address = f"{server.make_url('/p/mcp/rpc')}?key={mcp.key}"
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            await asyncio.to_thread(client.main, address)
            await asyncio.to_thread(client.main, address, "get_deck")
        assert "get_deck: " in out.getvalue() and '"pages"' in out.getvalue()


async def main():
    assert {p.name for p in EXAMPLES.iterdir()} == FILES, "a new kind of example needs its own check here"
    host = Host({"port": 4321, "opted": ["media", "push", "mcp"]})
    async with aiohttp.ClientSession() as host.http:
        for cls in BUILTIN:
            host._add(cls, None)
        for pid in ("media", "push", "mcp"):
            host._load(PLUGINS / pid)
        await extensions(host)
        imported(host)
        widgets(host)
        await webhooks(host)
        await assistant(host)


asyncio.run(main())
print("examples: ok")
