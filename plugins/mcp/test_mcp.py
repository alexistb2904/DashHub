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
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
os.environ.setdefault("DASHHUB_DATA", tempfile.mkdtemp())
from dashhub.ai import deck_tools
from dashhub.displays import devices  # noqa: E402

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

    def pinned_of(self, widget, device):
        return widget.get("machine") or ""

    def auto_of(self, device):
        return "pc"

    def advance(self, widget):
        self.advanced.append(widget["id"])

    async def run(self, actions):
        self.ran.append(actions)
        self.aim = devices.aim.get(), devices.pinned.get()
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
    assert len(names) == len(mcp.TOOLS) == 28 and all(hasattr(plugin, f"tool_{name}") for name in names)

    plugin.config["access"] = "read"
    assert len((await rpc("tools/list"))["result"]["tools"]) == 11 and (await call("press_button", id="a1"))[1] and not host.ran
    plugin.config["access"] = "use"
    assert len((await rpc("tools/list"))["result"]["tools"]) == 15 and await fails("remove_widget", id="a1") and await fails("run_actions", actions=[{"do": "obs.scene"}])
    plugin.config["access"] = "full"

    seen = (await call("get_deck"))[0]
    worn = {"accent": "#0a84ff", "mode": "light", "look": {"name": "Minimaliste", "radius": 22, "css": "a{}", "author": "x"}}
    assert deck_tools.theme_of({"theme": worn}) == {"name": "Minimaliste", "mode": "light", "accent": "#0a84ff", "radius": 22}
    assert seen["theme"]["name"] == deck_tools.theme_of({"theme": {"look": "x"}})["name"] == "DashHub"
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
    assert (await call("list_extensions"))[0] == {"on": {"obs": "OBS Studio", "windows": "Windows"}, "off": {"twitch": "Twitch"}} and (await call("get_extension", id="obs"))[0]["values"] == {"port": 4455}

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
    stored = deck_tools.where(host.deck, added[0]["id"])[1]
    assert stored["requires"] == "obs" and "requires" not in deck_tools.where(host.deck, added[2]["id"])[1] and start == DECK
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

    host.deck = {**copy.deepcopy(DECK), "sequences": [], "automations": [], "profiles": []}
    redone = (await call("add_widgets", page="Main", replace=True, widgets=[{"type": "clock", "id": "a1"}, {"type": "clock", "id": "a1"}, {"type": "clock", "id": "zz"}]))[0]
    assert len(host.deck["pages"][0]["widgets"]) == 3 and redone[0]["id"] == "a1" and len({w["id"] for w in redone} | {"zz"}) == 4
    assert await fails("add_widgets", page="Main", replace=True, widgets=[{"type": "nope"}])

    hot = {"conds": [{"path": "media.title", "op": "contains", "value": "x"}]}
    kids = [{"type": "obs.scenes", "showWhen": {"path": "media.title"}, "looks": [{**hot, "style": {"bg": "#2a1618"}}]}, {"type": "button", "actions": [{"do": "obs.scene"}]}]
    living = {"type": "stack", "mode": "first", "x": 0, "y": 6, "w": 4, "h": 4, "children": kids}
    made = (await call("add_widgets", page="Main", widgets=[living]))[0][0]
    first, second = deck_tools.where(host.deck, made["id"])[1]["children"]
    assert first["requires"] == second["requires"] == "obs" and first["id"] != second["id"]
    for bad in ({**living, "children": []}, {**living, "children": [living]}, {**living, "children": [{"type": "hologram"}]},
                {**living, "children": [{"type": "button", "actions": [{"do": "windows.run"}]}]}, {"type": "button", "holdSlider": {"control": "nope"}}):
        assert await fails("add_widgets", page="Main", widgets=[{**bad, "x": 8, "y": 6, "w": 2, "h": 2}])
    for bad in ({"showWhen": {"path": "media.title", "op": "is"}}, {"showWhen": {"path": "media.pos", "op": ">"}}, {"showWhen": {"conds": []}}, {"showWhen": "media.title"}, {"giveTo": "up"},
                {"looks": [{**hot, "bg": "#fff"}]}, {"looks": [{"path": "media.title", "style": {"bg": "#fff"}}]}, {"looks": [{**hot, "style": {"bg": "url(//x)"}}]}, {"bg": "url(//x)"},
                {"rules": [{"label": "On"}]}, {"rules": {"path": "media.title"}}):
        assert await fails("update_widget", id=second["id"], changes=bad), bad
    assert (await call("update_widget", id=second["id"], changes={"label": "Go", "showWhen": {"conds": [hot, hot["conds"][0]], "join": "or"}}))[0]["check"][0].startswith("The last child")
    assert deck_tools.where(host.deck, second["id"])[1]["label"] == "Go" and await fails("update_widget", id=second["id"], changes={"x": 1})
    assert not (await call("remove_widget", id=first["id"]))[1] and len(deck_tools.where(host.deck, made["id"])[1]["children"]) == 1
    noted = (await call("update_widget", id=made["id"], changes={"children": [{"type": "text", "text": "{media.nope} {media.title} {obs.live} {vars.x}"}], "showWhen": {"path": "nope.x"}}))[0]["check"]
    assert "media.nope, nope.x right now" in noted[0] and "hole" in noted[1] and len(noted) == 2

    # The code an AI writes reaches no address: only the owner lifts that, and only for the code they saw.
    page = (await call("add_widgets", page="Main", replace=True, widgets=[{"type": "html", "html": "<b>1</b>", "shared": False, "allow": ["https://x.example"]}]))[0][0]
    code = lambda: deck_tools.where(host.deck, page["id"])[1]  # noqa: E731
    assert code()["shared"] is True and "allow" not in code()
    code().update(allow=["https://ok.example"], denied=["media.title"])
    await call("update_widget", id=page["id"], changes={"w": 6, "allow": ["https://x.example"]})
    assert code()["allow"] == ["https://ok.example"] and code()["w"] == 6
    await call("update_widget", id=page["id"], changes={"html": "<b>2</b>"})
    assert "allow" not in code() and code()["denied"] == ["media.title"] and code()["shared"] is True

    # A detail costs a detail: passages are replaced, and the long code is never read back.
    guide = (await call("get_html_guide"))[0]
    assert "dashhub.on(" in guide and len(guide) < 9000, "read at each step that follows, so it stays short"
    await call("update_widget", id=page["id"], edits=[{"find": "2", "replace": "3"}, {"find": "<b>3", "replace": "<b class=x>3"}])
    assert code()["html"] == "<b class=x>3</b>" and code()["denied"] == ["media.title"]
    for bad in ([{"find": "b", "replace": "i"}], [{"find": "3", "replace": "4"}, {"find": "nope", "replace": ""}], [{"find": "", "replace": "i"}], [{"find": "3"}], "3"):
        assert await fails("update_widget", id=page["id"], edits=bad), bad
    assert await fails("update_widget", id=page["id"]) and await fails("update_widget", id=page["id"], changes={"html": "<i>"}, edits=[{"find": "3", "replace": "4"}])
    assert code()["html"] == "<b class=x>3</b>"
    fine = "<svg xmlns='http://www.w3.org/2000/svg'></svg><script>dashhub.on(s => s['media.title'] + s['media.cover']);dashhub.press(1)</script><script type='application/json' id='dashhub'>{\"settings\": []}</script>"
    assert "check" not in (await call("update_widget", id=page["id"], changes={"html": fine, "actions": [{"do": "obs.scene"}]}))[0]
    wrong = "x" * 2000 + "<script>dashhub.on(s => s['media.nope']);dashhub.press(2);localStorage.a = 1;fetch('https://x.example/a')</script><script type='application/json' id='dashhub'>{oops</script>"
    told = (await call("update_widget", id=page["id"], changes={"html": wrong}))[0]
    assert told["html"] == deck_tools.FOLDED and code()["html"] == wrong
    for said, note in zip(("media.nope", "press(2)", "settings block", "dashhub.save", "https://x.example/a"), told["check"], strict=True):
        assert said in note, told["check"]

    assert (await call("list_extensions", search="chat"))[0] == {"on": {}, "off": {"twitch": "Twitch: Chat."}} and await fails("list_extensions", search="nope")
    # A widget whose extension is off now: what does not change is not checked again.
    main = host.deck["pages"][0]
    main["widgets"] = [{"id": "o1", "type": "button", "x": 0, "y": 0, "w": 2, "h": 2, "label": "Old", "machine": "pc:1", "actions": [{"do": "gone.x"}], "holdActions": [], "confirm": "pin"},
                       {"id": "o2", "type": "gone.view", "x": 2, "y": 0, "w": 2, "h": 2}, {"id": "o3", "type": "html", "x": 4, "y": 0, "w": 4, "h": 4, "html": "<p>" + "x" * 5000},
                       {"id": "o4", "type": "dial", "x": 8, "y": 9, "w": 2, "h": 1, "mode": "control", "control": "windows.volume"}]
    main["layouts"] = {"pad": {"cols": 4, "rows": 3, "at": {}}}
    assert (await call("update_widget", id="o1", changes={"label": "New"}))[0]["label"] == "New" and await fails("update_widget", id="o1", changes={"actions": [{"do": "gone.y"}]})
    assert "own arrangement" in (await call("update_widget", id="o2", changes={"x": 14, "y": 0}))[0]["check"][0] and (await call("update_widget", id="o4", changes={"mode": "follow"}))[0]["mode"] == "follow"
    assert await fails("press_button", id="o1"), "a key behind a PIN is the owner's"
    await call("update_widget", id="o1", changes={"confirm": None})
    assert (await call("press_button", id="o1", gesture="hold"))[0] == "Pressed New." and host.ran[-1] == [{"do": "gone.x"}] and host.aim == ("pc:1", "pc:1") and devices.aim.get() is None
    page = (await call("get_page", page="Main"))[0]
    code_widget = next(w for w in page["widgets"] if w["id"] == "o3")
    assert "layouts" not in page and code_widget["html"] == deck_tools.FOLDED and len((await call("get_page", page="Main", widget="o3"))[0]["html"]) == 5003
    assert await fails("add_widgets", page="Main", replace=True, widgets=[{"type": "html", "html": deck_tools.FOLDED}])
    redone = (await call("add_widgets", page="Main", replace=True, widgets=[{"type": "dial", "x": 8, "y": 9}, code_widget]))[0]
    assert "tell the owner" in redone["check"][-1] and "layouts" not in host.deck["pages"][0]
    assert [(w["id"], w.get("control"), len(w.get("html", ""))) for w in host.deck["pages"][0]["widgets"]] == [("o4", "windows.volume", 0), ("o3", None, 5003)], "the dials and the long code stay"

    seq = (await call("save_sequence", name="Go live", actions=[{"do": "obs.scene"}]))[0]
    assert (await call("save_sequence", id=seq["id"], name="Live"))[0] == {**seq, "name": "Live"} and len(host.deck["sequences"]) == 1
    assert await fails("save_sequence", name="Empty") and await fails("save_sequence", id="zz", name="x") and await fails("save_sequence", name="x", actions=[{"do": "nope"}])
    auto = (await call("save_automation", name="Evening", trigger={"kind": "time", "at": "18:00"}, actions=[{"do": "obs.scene"}], only={"conds": [{"path": "system.cpu", "op": "<", "value": "5"}]}))[0]
    assert (await call("save_automation", id=auto["id"], enabled=False))[0]["enabled"] is False
    assert "only" in auto and "only" not in (await call("save_automation", id=auto["id"], only={}))[0]
    assert await fails("save_automation", id=auto["id"], trigger={"kind": "time", "at": "18:00", "days": "1"})
    for trigger in ({"kind": "time", "at": "25:00"}, {"kind": "interval", "every": 0}, {"kind": "when", "conds": []}, {"kind": "when", "conds": [{"path": "a", "op": "~"}]},
                    {"kind": "change"}, {"kind": "keys", "keys": " "}, {"kind": "vision"}, "time"):
        assert await fails("save_automation", name="Bad", trigger=trigger, actions=[{"do": "obs.scene"}])
    assert await fails("save_automation", name="Bad", trigger={"kind": "start"}, actions=[{"do": "obs.scene"}], only={"conds": "x"})
    profile = (await call("save_profile", name="Stream", pages=["main"], trigger="hours", **{"from": "18:00", "to": "20:00"}))[0]
    assert profile["pages"] == ["p1"] and (await call("save_profile", id=profile["id"], icon="video"))[0]["trigger"] == "hours"
    for bad in ({"pages": ["Nope"]}, {"pages": ["Main"], "nope": 1}, {"pages": ["Main"], "trigger": "magic"}, {}):
        assert await fails("save_profile", name="Bad", **bad)
    logic = (await call("get_logic"))[0]
    assert [len(logic[k]) for k in ("sequences", "automations", "profiles")] == [1, 1, 1] and (await call("get_deck"))[0]["profiles"][0]["name"] == "Stream"
    assert (await call("remove_saved", kind="automation", id=auto["id"]))[0] == "Removed Evening." and not host.deck["automations"]
    assert await fails("remove_saved", kind="automation", id=auto["id"]) and await fails("remove_saved", kind="pages", id="p1")

    assert await call("get_options", of="obs.scene", field="scene", search="liv") == ([{"value": "Live", "label": "Live"}], False)
    assert await call("get_options", of="obs.scene", field="scene", search="nothing") == ([], False)
    plugin.max_options = 0
    assert "1 others" in (await call("get_options", of="obs.scene", field="scene"))[0]["more"]

    assert (await call("configure_extension", id="mcp", enabled=False))[1] and not host.toggled
    assert (await call("configure_extension", id="obs", settings={"nope": 1}))[1] and (await call("configure_extension", id="nope"))[1] and not host.toggled
    assert await call("configure_extension", id="twitch", enabled=True, settings={"port": 1}) == ({"on": False, "status": None}, False)
    assert host.toggled == [("twitch", True)] and host.configured == [("twitch", {"port": 1})]
    print("mcp ok")


asyncio.run(main())
