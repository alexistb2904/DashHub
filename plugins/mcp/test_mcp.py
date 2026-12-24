import asyncio
import copy
import importlib.util
import json
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

from aiohttp import web

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "server"))
os.environ.setdefault("DASHHUB_DATA", tempfile.mkdtemp())
spec = importlib.util.spec_from_file_location("mcp_plugin", HERE / "plugin.py")
mcp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mcp)

DECK = {"pages": [{"id": "p1", "name": "Main", "icon": "home", "cols": 8, "rows": 5, "widgets": [
    {"id": "a1", "type": "button", "x": 0, "y": 0, "w": 2, "h": 2, "label": "Mute", "actions": [{"do": "discord.mute"}], "holdActions": [{"do": "obs.scene"}]},
    {"id": "a2", "type": "button", "x": 2, "y": 0, "w": 2, "h": 2, "label": "Scene", "cycle": True, "actions": [{"do": "flow.if", "then": [{"do": "obs.scene"}]}]},
    {"id": "a3", "type": "button", "x": 4, "y": 0, "w": 2, "h": 2, "label": "Broken", "actions": [{"do": "nope.fail"}]},
    {"id": "a4", "type": "button", "x": 6, "y": 0, "w": 2, "h": 2, "label": "Imported", "review": True, "actions": [{"do": "obs.scene"}]},
    {"id": "a5", "type": "slider", "x": 8, "y": 0, "w": 2, "h": 6, "control": "windows.volume"},
]}]}
SCENE = {"key": "scene", "label": "Scene", "kind": "remote", "url": "/p/obs/scenes?of={collection}"}
PLUGINS = [
    {"id": "obs", "name": "OBS Studio", "description": "Scenes.", "enabled": True, "status": None, "builtin": False,
     "actions": [{"id": "obs.scene", "label": "Switch scene", "fields": [SCENE, {"key": "mode", "label": "Mode", "kind": "select", "choices": [["cut", "Cut"]]}]},
                 {"id": "obs.secret", "label": "Hidden", "hidden": True, "fields": []}],
     "controls": [], "widgets": [{"type": "obs.scenes", "label": "Scenes", "w": 8, "h": 4, "fields": []}],
     "presets": [{"label": "Rec", "widget": {"type": "button", "w": 2, "h": 2, "actions": [{"do": "obs.record"}]}}],
     "settings": [{"key": "port", "label": "Port", "kind": "number"}], "config": {"port": 4455}, "secrets_set": []},
    {"id": "windows", "name": "Windows", "description": "The PC.", "enabled": True, "status": None, "builtin": True, "actions": [],
     "controls": [{"id": "windows.volume", "label": "PC volume", "fields": []}], "widgets": [], "presets": [], "settings": [], "config": {}},
    {"id": "twitch", "name": "Twitch", "description": "Chat.", "enabled": False, "status": None, "builtin": False,
     "actions": [], "controls": [], "widgets": [], "presets": [], "settings": [], "config": {}},
]


class Other:
    def __init__(self, pid, builtin=False):
        self.id, self.builtin, self.settings = pid, builtin, [{"key": "port"}]

    def status(self):
        return None


class Answer:
    status = 200

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        pass

    async def json(self):
        return [{"value": "Live", "label": "Live"}]


class Http:
    def get(self, url):
        self.asked = url
        return Answer()


class Host:
    def __init__(self):
        self.deck, self.settings, self.data = copy.deepcopy(DECK), {"port": 4321}, Path(tempfile.mkdtemp())
        self.ran, self.advanced, self.banners, self.slid, self.toggled, self.configured, self.http = [], [], [], [], [], [], Http()
        self.manifests = 0
        self.state = {"media": {"title": "Song", "queue": ["x", "y"]}, "secret_token": "hidden", "vars": {}}
        self.actions = dict.fromkeys(("discord.mute", "obs.scene", "flow.if", "nope.fail"))
        self.controls = {"windows.volume": None}
        self.plugins = {"obs": Other("obs"), "windows": Other("windows", True), "twitch": Other("twitch")}

    def manifest(self, admin):
        self.manifests += 1
        return {"plugins": PLUGINS}

    def visible(self, data, role, commands=True):
        assert role == "view"
        return {k: v for k, v in data.items() if not k.startswith("secret")}

    def enabled(self, plugin):
        return plugin.id != "twitch"

    def advance(self, widget):
        self.advanced.append(widget["id"])

    async def run(self, actions):
        self.ran.append(actions)
        return {"client": [{"do": "flow.page"}] if actions[0]["do"] == "flow.if" else [], "errors": ["Not available"] if actions[0]["do"] == "nope.fail" else []}

    async def set_control(self, widget, value):
        self.slid.append((widget["id"], value))

    def set_var(self, name, value):
        self.state["vars"] = {**self.state["vars"], name: value}

    def notify(self, app, title, body="", sticky=False, **more):
        self.banners.append((title, body, sticky, more.get("page")))

    def set_deck(self, cfg):
        if not cfg["pages"]:
            raise ValueError("You need at least one page")
        self.deck = cfg

    async def set_enabled(self, pid, on):
        self.toggled.append((pid, on))

    async def set_config(self, pid, values):
        self.configured.append((pid, values))


class Req:
    method = "POST"

    def __init__(self, body, remote="127.0.0.1", headers=None, key=None):
        self.body, self.remote, self.headers, self.query = body, remote, headers or {}, {"key": key} if key else {}

    async def json(self):
        if self.body is None:
            raise ValueError()
        return self.body


async def main():
    host = Host()
    plugin = mcp.Mcp(host, HERE)
    host.plugins["mcp"] = plugin
    await plugin.start()
    key = plugin.key
    assert len(key) >= 30 and f"http://127.0.0.1:4321/p/mcp/rpc?key={key} " in plugin.status()
    again = mcp.Mcp(host, HERE)
    await again.start()
    assert again.key == key

    async def rpc(method, params=None):
        return json.loads((await plugin._rpc(Req({"jsonrpc": "2.0", "id": 7, "method": method, "params": params}, key=key))).text)

    async def call(_tool, **arguments):
        result = (await rpc("tools/call", {"name": _tool, "arguments": arguments}))["result"]
        text = result["content"][0]["text"]
        try:
            text = json.loads(text)
        except ValueError:
            pass
        return text, result.get("isError", False)

    async def fails(_tool, **arguments):
        before = copy.deepcopy(host.deck)
        failed = (await call(_tool, **arguments))[1]
        return failed and host.deck == before

    ping = {"jsonrpc": "2.0", "id": 1, "method": "ping"}
    for req in (Req(ping), Req(ping, key="wrong"), Req(ping, remote="192.168.1.20", key=key), Req(ping, headers={"Origin": "http://127.0.0.1:4321"}, key=key)):
        try:
            await plugin._rpc(req)
            raise AssertionError("no key, another device or a web page must be refused")
        except web.HTTPForbidden:
            pass
    assert (await plugin._rpc(Req(ping, headers={"Authorization": f"Bearer {key}"}))).status == 200

    started = await rpc("initialize", {"protocolVersion": "2025-06-18"})
    assert started["id"] == 7 and started["result"]["protocolVersion"] == "2025-06-18" and "contains" in started["result"]["instructions"]
    assert (await rpc("initialize", {"protocolVersion": "1999-01-01"}))["result"]["protocolVersion"] == mcp.VERSIONS[0]
    assert (await plugin._rpc(Req({"jsonrpc": "2.0", "method": "notifications/initialized"}, key=key))).status == 202
    assert (await plugin._rpc(Req(None, key=key))).status == 400
    assert (await rpc("ping"))["result"] == {} and (await rpc("resources/list"))["error"]["code"] == -32601
    names = [t["name"] for t in (await rpc("tools/list"))["result"]["tools"]]
    assert len(names) == len(mcp.TOOLS) == 21 and all(hasattr(plugin, f"tool_{name}") for name in names)

    plugin.config["access"] = "read"
    assert len((await rpc("tools/list"))["result"]["tools"]) == 8 and (await call("press_button", id="a1"))[1] and not host.ran
    plugin.config["access"] = "use"
    assert len((await rpc("tools/list"))["result"]["tools"]) == 12 and await fails("remove_widget", id="a1") and await fails("run_actions", actions=[{"do": "obs.scene"}])
    plugin.config["access"] = "full"

    seen = (await call("get_deck"))[0]
    assert seen["pages"][0]["size"] == [16, 10] and seen["pages"][0]["widgets"][1] == {"id": "a2", "type": "button", "at": [2, 0, 2, 2], "label": "Scene", "runs": ["flow.if", "obs.scene"]}
    assert (await call("get_page", page="main"))[0]["widgets"][4]["control"] == "windows.volume" and (await call("get_page", page="nope"))[1]
    assert (await call("get_state"))[0] == ["media", "vars"] and await call("get_state", path="media.queue.1") == ("y", False)
    for path in ("secret_token", "media.nope", "media.queue.9", "media.title.x"):
        assert (await call("get_state", path=path))[1]

    host = plugin.host
    touched = []
    host.usage = SimpleNamespace(wants=lambda p: p.id != "twitch", touch=lambda pid: (touched.append(pid), host.state.update(twitch={"live": True})))
    assert await call("get_state", path="twitch.live") == (True, False) and touched == ["twitch"]
    assert await call("get_state", path="media.title") == ("Song", False) and touched == ["twitch"]

    assert (await call("list_actions"))[0] == {"obs": ["obs.scene: Switch scene"], "windows": ["windows.volume: PC volume (slider control)"]}
    found = (await call("list_actions", search="scene obs"))[0]["obs"][0]
    assert found["params"] == [{"key": "scene", "label": "Scene", "kind": "remote", "options": "get_options"}, {"key": "mode", "label": "Mode", "kind": "select", "choices": ["cut"]}]
    assert (await call("list_actions", search="nothing like it"))[1]
    types = (await call("list_widget_types"))[0]
    assert types["core"]["button"]["size"] == [2, 2] and types["extensions"] == {"obs": ["obs.scenes: Scenes"]}
    assert (await call("list_widget_types", extension="obs"))[0]["ready_made"][0]["actions"] == [{"do": "obs.record"}]
    assert await call("get_options", of="obs.scene", field="scene", values={"collection": "A b"}) == ([{"value": "Live", "label": "Live"}], False)
    assert host.http.asked == "http://127.0.0.1:4321/p/obs/scenes?of=A%20b"
    assert await call("get_options", of="obs.scene", field="mode") == ([{"value": "cut", "label": "Cut"}], False)
    assert (await call("get_options", of="obs", field="port"))[1] and (await call("get_options", of="obs.scene", field="nope"))[1]
    assert [e["on"] for e in (await call("list_extensions"))[0]] == [True, True, False] and (await call("get_extension", id="obs"))[0]["values"] == {"port": 4455}

    assert await call("press_button", id="a1") == ("Pressed Mute.", False) and host.ran[-1] == [{"do": "discord.mute"}]
    await call("press_button", id="a1", gesture="hold")
    assert host.ran[-1] == [{"do": "obs.scene"}] and not host.advanced
    assert "skipped" in (await call("press_button", id="a2"))[0] and host.advanced == ["a2"]
    assert await call("press_button", id="a3") == ("Not available", True)
    for wid in ("a4", "a5", "zz", None):
        assert (await call("press_button", id=wid))[1] and len(host.ran) == 4
    assert not (await call("set_slider", id="a5", percent=40))[1] and host.slid == [("a5", 0.4)] and (await call("set_slider", id="a1", percent=40))[1]
    assert not (await call("set_variable", name="scene", value="live"))[1] and host.state["vars"] == {"scene": "live"}
    assert (await call("set_variable", name="a b", value=1))[1] and (await call("set_variable", name="x", value=[1]))[1]
    assert not (await call("show_message", title="Build done", body="All green", page="Main"))[1] and host.banners == [("Build done", "All green", False, "p1")]
    assert (await call("show_message", title=" "))[1] and (await call("delete_everything"))[1]
    assert await call("run_actions", actions=[{"do": "obs.scene", "scene": "Live"}]) == ("Done.", False)
    assert (await call("run_actions", actions=[{"do": "windows.run"}]))[1] and (await call("run_actions", actions="obs.scene"))[1] and len(host.ran) == 5

    start, host.manifests = host.deck, 0
    added = (await call("add_widgets", page="Main", widgets=[
        {"type": "button", "id": "a1", "label": "Live", "actions": [{"do": "obs.scene", "scene": "Live"}]}, {"type": "obs.scenes"}, {"type": "clock", "x": 12, "y": 8}]))[0]
    assert [(w["x"], w["y"], w["w"], w["h"]) for w in added] == [(10, 0, 2, 2), (0, 2, 8, 4), (12, 8, 4, 2)] and added[0]["id"] != "a1"
    stored = mcp.where(host.deck, added[0]["id"])[1]
    assert stored["requires"] == "obs" and "requires" not in mcp.where(host.deck, added[2]["id"])[1] and start == DECK
    assert host.manifests == 1, "the slow list of every extension is built once for all the widgets"
    assert await fails("add_widgets", page="Main", widgets=[{"type": "clock"}, {"type": "button", "actions": [{"do": "windows.run"}]}])
    for bad in ({"type": "hologram"}, {"type": "slider", "control": "nope"}, {"type": "clock", "x": 1, "y": 1}, {"type": "clock", "x": 14, "y": 0},
                {"type": "web", "w": 16, "h": 10}, {"type": "button", "holdActions": "obs.scene"}, {"type": "clock", "w": "wide"}, "clock"):
        assert await fails("add_widgets", page="Main", widgets=[bad])
    assert await fails("add_widgets", page="Nope", widgets=[{"type": "clock"}]) and await fails("add_widgets", page="Main", widgets=[])

    moved = (await call("update_widget", id=added[0]["id"], changes={"x": 14, "y": 6, "label": None, "icon": "video"}))[0]
    assert (moved["x"], moved["y"], moved["icon"], moved["id"]) == (14, 6, "video", added[0]["id"]) and "label" not in moved
    assert await fails("update_widget", id=added[0]["id"], changes={"w": 4}) and await fails("update_widget", id=added[0]["id"], changes={"type": "clock"})
    assert await fails("update_widget", id=added[0]["id"], changes={"actions": [{"do": "windows.run"}]}) and await fails("update_widget", id="zz", changes={})
    page = (await call("add_page", name="Stream", icon="video"))[0]
    sent = (await call("update_widget", id=added[0]["id"], changes={}, page="Stream"))[0]
    assert (sent["x"], sent["y"]) == (0, 0) and [w["id"] for w in host.deck["pages"][1]["widgets"]] == [added[0]["id"]]
    assert (await call("update_page", page=page["id"], name="Live", position=1))[0] == [f"Live ({page['id']})", "Main (p1)"]
    assert (await call("remove_widget", id="a3"))[0] == "Removed from Main." and (await call("remove_page", page="Live"))[0] == "Removed Live and its 1 widgets."
    assert await fails("remove_page", page="Main")

    assert len(plugin.undone) == 7 and not any(isinstance(step, dict) for step in plugin.undone), "an undo step is not a live deck"
    steps = 0
    while not (await call("undo"))[1]:
        steps += 1
    assert steps == 7 and host.deck == DECK
    await call("add_page", name="Mine")
    host.deck = copy.deepcopy(host.deck)
    assert (await call("undo"))[1] and len(host.deck["pages"]) == 2

    assert (await call("configure_extension", id="mcp", enabled=False))[1] and not host.toggled
    assert (await call("configure_extension", id="obs", settings={"nope": 1}))[1] and (await call("configure_extension", id="nope"))[1] and not host.toggled
    assert await call("configure_extension", id="twitch", enabled=True, settings={"port": 1}) == ({"on": False, "status": None}, False)
    assert host.toggled == [("twitch", True)] and host.configured == [("twitch", {"port": 1})]
    print("mcp ok")


asyncio.run(main())
