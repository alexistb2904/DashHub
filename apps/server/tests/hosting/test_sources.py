import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

SERVER = Path(__file__).resolve().parents[2]
os.environ.setdefault("DASHHUB_DATA", tempfile.mkdtemp())
sys.path.insert(0, str(SERVER))

from dashhub.displays import devices  # noqa: E402
from dashhub.hosting import link_client, permissions  # noqa: E402
from dashhub.hosting.link_client import LinkClient  # noqa: E402
from dashhub.hosting.link_server import LinkHub  # noqa: E402

A, B = "0a1b2c3d", "11112222"
TABLET, TV = "b:192.168.1.20", "c:192.168.1.30"
PAGES = {"deck": {"pages": [{"id": "p1", "name": "Desk", "widgets": [{"id": "w1", "type": "button", "x": 0, "y": 0, "w": 2, "h": 2}]}]},
         "plugins": [{"id": "windows", "name": "Windows", "builtin": True, "enabled": True, "controls": [{"id": "windows.volume", "value": "windows.volume"}, "x"],
                      "actions": [{"id": "windows.mute", "active": "windows.muted"}]},
                     {"id": "ghost", "name": "Ghost", "enabled": True, "script": "https://evil.example/x.js", "style": True, "widgets": [{"type": "ghost.main"}, 4]},
                     {"id": "Bad id"}, {"id": "windows"}],
         "bound": ["windows", "media", "../x"]}


def make_hub(folder, pcs=(A, B)):
    events = []
    host = SimpleNamespace(plugins={}, state={}, deck={"pages": [{"id": "s1"}]}, private_state_ids=set(), clients=set(), actions={}, controls={},
                           publish=lambda event, data, ips=None: events.append((event, data)), enabled=lambda p: True)
    host.set_state = lambda key, value: host.state.__setitem__(key, value)
    hub = LinkHub({"host": host, "settings": {"clients": [{"ip": TABLET[2:], "can": "control"}]}}, folder)
    hub.events, hub.sent = events, []
    hub.send = lambda cid, message: hub.sent.append((cid, message))
    for cid in pcs:
        hub.clients[cid] = {"name": f"PC {cid[:2]}", "permissions": permissions.clean({"control": True, "pages": True})}
    devices.listed = lambda app: [{"id": TABLET, "kind": "browser", "name": "Tablet"}, {"id": TV, "kind": "cast", "name": "TV"},
                                  {"id": "s:DECK1", "kind": "streamdeck", "name": "Deck"}]
    return hub


def refuses(call, *args):
    try:
        call(*args)
    except ValueError:
        return True
    return False


def test_right():
    assert "pages" in permissions.RIGHTS and "pages" not in permissions.SENSITIVE_RIGHTS
    assert not permissions.PRESETS["recommended"]["pages"] and permissions.PRESETS["all"]["pages"]
    assert not permissions.clean({"control": True, "status": True, "extensions": True})["pages"], "a PC linked before this shares no page"


def test_store(folder):
    path = folder / "screen_pages.json"
    sources = devices.Sources(path)
    assert sources.get(TABLET) == ["server"] and sources.get(None) == ["server"] and not path.exists(), "nothing set: the server's pages"
    sources.set(TABLET, [A, B, A, "server", B])
    assert sources.get(TABLET) == [A, B, "server"], "each PC once, and nothing after the server"
    sources.set(TV, [B])
    assert sources.get(TV) == [B, "server"], "the server always ends the list"
    assert devices.Sources(path).map == {TABLET: [A, B, "server"], TV: [B, "server"]}, "kept across a restart"
    for bad in ([A, "nope"], [A, 5], ["pc:" + A], "server"):
        assert refuses(sources.set, TABLET, bad), bad
    assert refuses(sources.set, "s:DECK1", [A]) and refuses(sources.set, f"{A}/b:1.2.3.4", [B]), "only a screen paired to the server"
    assert sources.get(TABLET) == [A, B, "server"], "a refused list changes nothing"
    assert sources.uses(A) and sources.uses(B)
    sources.forget_pc(B)
    assert sources.map == {TABLET: [A, "server"]} and not sources.uses(B), "a PC removed leaves every list"
    sources.set(TABLET, ["server"])
    assert sources.map == {} and json.loads(path.read_text()) == {}
    path.write_text(json.dumps({TABLET: [A, "server"], TV: ["zz"], "s:X": [A], "b:1.1.1.1": "x"}))
    assert devices.Sources(path).map == {TABLET: [A, "server"]}, "a damaged entry is skipped, the others stay"


def test_resolution(folder):
    hub = make_hub(folder)
    assert hub.source_of(TABLET) is None and hub.overview()["server"]["devices"][0]["sources"] == ["server"], "unchanged by default"
    hub.sockets[A] = hub.sockets[B] = object()
    hub.take_pages(A, PAGES)
    assert hub.shown == {} and hub.source_of(TABLET) is None, "no screen asked for this PC's pages: they are not kept"

    hub.set_sources(TABLET, [A, B, "server"])
    assert [(cid, m) for cid, m in hub.sent if m["t"] == "pages"] == [(A, {"t": "pages", "want": True}), (B, {"t": "pages", "want": True})]
    assert hub.source_of(TABLET) is None, "nobody shares its pages yet: the server's"
    hub.events.clear()
    hub.take_pages(B, json.loads(json.dumps(PAGES)))
    assert hub.source_of(TABLET) == B and hub.source_of(TV) is None and hub.source_of(None) is None, "the first of the list that answers"
    assert [e for e, _ in hub.events] == ["deck", "manifest"], "the screens are told at once"
    hub.take_pages(A, json.loads(json.dumps(PAGES)))
    assert hub.source_of(TABLET) == A, "the preferred PC wins as soon as it is there"
    shown = {d["id"]: d for d in hub.overview()["server"]["devices"]}
    assert shown[TABLET]["showing"] == A and shown[TV]["showing"] == "server" and "sources" not in shown["s:DECK1"]
    assert all(pc["shares_pages"] for pc in hub.overview()["pcs"])

    hub.events.clear()
    hub._drop_pages(A)
    assert hub.source_of(TABLET) == B and [e for e, _ in hub.events] == ["deck", "manifest"], "it left: the next one"
    hub._drop_pages(B)
    assert hub.source_of(TABLET) is None, "every PC is off: the server"
    hub.take_pages(A, json.loads(json.dumps(PAGES)))
    assert hub.source_of(TABLET) == A, "and back when the PC returns"

    clients, hub.app["settings"]["clients"] = hub.app["settings"]["clients"], []
    assert hub.source_of(TABLET) is None, "an address taken off the server's screens gets the server's pages, whatever list it had"
    hub.app["settings"]["clients"] = clients
    assert hub.source_of(TABLET) == A

    hub.take_pages(A, {"deck": None})
    assert hub.source_of(TABLET) is None, "a PC that stops sharing its pages is not shown"
    hub.take_pages(A, {"deck": {"pages": []}})
    hub.take_pages(A, {"deck": {"pages": [{"widgets": [3]}]}})
    assert A not in hub.shown, "pages that cannot be drawn are refused"

    hub.take_pages(A, json.loads(json.dumps(PAGES)))
    hub.set_sources(TABLET, ["server"])
    assert hub.shown == {} and hub.sent[-2:] == [(A, {"t": "pages", "want": False}), (B, {"t": "pages", "want": False})], "no longer asked for"
    for device, sources in ((TABLET, [A, "ffffffff"]), ("b:9.9.9.9", [A]), ("s:DECK1", [A]), (TABLET, "x"), (TABLET, [{}])):
        assert refuses(hub.set_sources, device, sources), (device, sources)
    hub.set_sources(TV, [B])
    assert LinkHub(hub.app, folder).sources.get(TV) == [B, "server"], "kept across a restart"
    assert hub._manage(A, permissions.clean_grants({"manage_devices": True}), {"op": "sources", "device": TABLET, "sources": [A]}) == {"ok": True}
    assert hub.sources.get(TABLET) == [A, "server"]
    try:
        hub._manage(A, permissions.clean_grants({}), {"op": "sources", "device": TABLET, "sources": []})
        raise AssertionError("a PC changed a screen of the server without the right to")
    except PermissionError:
        pass


def test_what_a_pc_sends(folder):
    hub = make_hub(folder)
    hub.sockets[A] = object()
    hub.set_sources(TABLET, [A])
    hub.take_pages(A, json.loads(json.dumps(PAGES)))
    shown = hub.shown[A]
    assert shown["machine"] == {"me": f"pc:{A}", "auto": f"pc:{A}", "bound": ["windows", "media"]}
    assert shown["deck"]["pages"][0]["widgets"][0]["id"] == "w1" and "automations" in shown["deck"]
    plugins = {p["id"]: p for p in hub.page_plugins(A)}
    assert list(plugins) == ["windows", "ghost"], "an id that is no extension's is dropped, and each comes once"
    assert plugins["windows"]["controls"] == [{"id": "windows.volume", "value": "windows.volume"}] and plugins["windows"]["script"] is None
    ghost = plugins["ghost"]
    assert ghost["script"] is None and ghost["style"] is None, "never a file the PC names: the server's own copy or nothing"
    assert ghost["needs_install"] == "install" and ghost["relayed"] and ghost["widgets"] == [{"type": "ghost.main"}] and ghost["strings"] == {}
    assert hub.page_folder("ghost") is None and hub.page_folder("windows") is None

    hub.events.clear()
    hub.page_state(A, {"data": {"media": {"title": "Song"}, "notes": {"text": "private"}, "gone": None}, "view": {"notes": None}, "full": True})
    assert hub.page_readings(A, False) == {"media": {"title": "Song"}, "notes": {"text": "private"}}
    assert hub.page_readings(A, True) == {"media": {"title": "Song"}, "notes": None}, "a screen that only looks gets what the PC redacted"
    event, (cid, full, looks) = hub.events[-1]
    assert event == "shown" and cid == A and full["notes"] == {"text": "private"} and looks["notes"] is None
    hub.page_state(A, {"data": {"notes": {"text": "public"}, "media": None}})
    assert hub.page_readings(A, True) == {"notes": {"text": "public"}}, "a reading sent again without a redacted copy shows as it is"
    hub.page_state(A, {"data": {f"k{n}": n for n in range(1000)}})
    assert len(hub.readings[A]["full"]) == 400, "a PC cannot fill the server's memory"
    hub.page_state(A, {"data": {"notes": "x" * 600_000}})
    assert hub.page_readings(A, False)["notes"] == {"text": "public"} and hub.log[0]["result"] == "dropped", "nor with one huge reading"
    hub.page_state(A, {"data": {"only": 1}, "full": True})
    assert hub.page_readings(A, False) == {"only": 1}
    hub.page_state(A, {"data": {"k" * 5000: 1}})
    assert hub.page_readings(A, False) == {"only": 1}, "nor with the names of its readings, which no size counted"
    hub.page_state(B, {"data": {"x": 1}})
    assert B not in hub.readings, "readings of a PC no screen shows are dropped"
    hub._drop_pages(A)
    assert A not in hub.readings


def test_screen_asks(folder):
    async def run():
        hub = make_hub(folder)
        asked, devices_seen = [], []

        async def ask(cid, message, timeout, device=None):
            asked.append(message)
            devices_seen.append(device)
            if message["op"] == "fetch":
                return {"status": 200, "type": "image/svg+xml", "b64": "PHN2Zy8+"}
            return {"client": [], "errors": []}

        hub._ask = ask
        assert (await hub.screen(A, TABLET, {"op": "press", "wid": "w1"})) == {"client": [], "errors": []}
        assert asked == [{"t": "screen", "op": "press", "wid": "w1"}] and devices_seen == [TABLET], "the request remembers which screen pressed"
        assert (await hub.screen(A, TABLET, {"op": "fetch", "url": "/p/x/y"})) == {"status": 415}, "what a PC answers is checked like any relayed data"
        hub.rules.set(TABLET, A, False)
        assert (await hub.screen(A, TABLET, {"op": "press", "wid": "w1"})) == {"refused": True}, "a screen that may not control this PC"
        assert (await hub.screen(A, TV, {"op": "press", "wid": "w1"})) == {"client": [], "errors": []}

        async def gone(cid, message, timeout, device=None):
            raise ConnectionError

        hub._ask = gone
        assert (await hub.screen(A, TV, {"op": "press", "wid": "w1"})) is None and hub.ext_busy[A] == 0

        # What the pressed button sends on to the server or to another PC runs as the screen that pressed, under its rules.
        ran = []

        async def run(actions):
            ran.append((devices.acting.get(), actions))
            return {"client": [], "errors": []}

        hub.host.run = run
        hub.pending["r1"] = SimpleNamespace(cid=A, device=TABLET)
        press = {"t": "press", "device": devices.SERVER_SCREEN, "actions": [{"do": f"pc-{B}.media.next"}]}
        assert (await hub._handle(A, {**press, "via": "r1"}))["ok"] and ran[-1][0] == TABLET, "not as the PC whose pages it shows"
        for cid, via in ((A, None), (A, "nope"), (B, "r1")):
            assert (await hub._handle(cid, {**press, "via": via})) == {"refused": True}, (cid, via)
        assert len(ran) == 1, "with no request of a screen behind it, nothing runs"
        assert (await hub._handle(A, {**press, "device": "b:10.0.0.9"}))["ok"] and ran[-1][0] == f"{A}/b:10.0.0.9", "a screen of the PC stays the PC's"

    asyncio.run(run())


class Sent(list):
    closed = False

    async def send_json(self, message):
        self.append(message)


class Linked(LinkClient):
    linked = True


def make_client(rights):
    ran = []
    deck = {"pages": [{"id": "p1", "widgets": [{"id": "w1", "type": "button", "actions": [{"do": "x.y"}]},
                                               {"id": "w2", "type": "slider", "control": "windows.volume"},
                                               {"id": "w3", "type": "notes.list", "label": "Mine"},
                                               {"id": "w4", "type": "slider", "control": "mouse.speed"}]}],
            "apis": [{"id": "a1", "name": "api", "url": "https://secret", "headers": {"Authorization": "k"}, "every": 60}],
            "automations": [{"id": "auto"}], "theme": {"accent": "#111111"}}
    notes = SimpleNamespace(id="notes", builtin=False, private_state=False,
                            redact=lambda key, value: None, hide_commands=lambda key, value: value)
    diary = SimpleNamespace(id="diary", builtin=False, private_state=True)

    async def press(widget, gesture, only, pin=None, value=None):
        ran.append(("press", widget["id"], gesture, only, devices.acting.get(), *(x for x in (pin, value) if x is not None)))
        client.guarded = (devices.guard.get(), devices.asked.get())
        return {"client": [{"do": "flow.page", "page": "p2"}], "errors": []}

    async def run(actions):
        ran.append(("run", actions))
        return {"client": [], "errors": []}

    async def set_control(widget, value):
        ran.append(("control", widget["id"], value))
        if value > 1:
            raise OSError("too loud")

    host = SimpleNamespace(deck=deck, plugins={"notes": notes, "diary": diary}, state={"notes": {"text": "t"}, "media": {"title": "Song"}, "diary_x": 1},
                           private_state_ids={"diary"}, clients=set(), controls={"windows.volume": ({"tap": "windows.mute"}, None)},
                           press=press, run=run, set_control=set_control, enabled=lambda p: True, bound=lambda: {"windows", "media"},
                           manifest=lambda admin: {"plugins": [{"id": "notes", "name": "Notes", "enabled": True, "script": "/ext/notes/widget.js", "style": None,
                                                                "strings": {"a": "b"}, "settings": [1], "widgets": [{"type": "notes.list"}]}]},
                           widget_may=lambda widget, do: do == "notes.add", pinned_of=lambda widget, device: "", auto_of=lambda device, by: by or "pc:me",
                           aimed=lambda name: None, kick=lambda: None)

    def visible(data, role, commands):
        return {k: (None if k == "notes" else v) for k, v in data.items()}

    host.visible = visible
    client = Linked.__new__(Linked)
    client.host, client.settings, client.app = host, {}, None
    client.config = {"permissions": permissions.clean(rights), "commands": [], "pages": "server", "screens": {}}
    client.server_lang, client.ws, client.listener, client.watched, client.unsubscribe = None, Sent(), None, True, []
    client.wanted, client.sent_extensions, client.recent = set(), [], []
    client.ran = ran
    return client


async def test_pc_shares():
    link_client.PAGE_EVERY = 0.02
    off = make_client({"control": True})
    off._received({"t": "pages", "want": True})
    await asyncio.sleep(0.08)
    assert [m for m in off.ws if m["t"] in ("pages", "page_state")] == [], "nothing leaves a PC whose owner did not allow it"
    assert (await off.screen({"op": "press", "wid": "w1"})) == {"refused": True} and off.ran == []
    assert (await off.screen({"op": "fetch", "url": "/p/notes/list"})) == {"refused": True}

    unasked = make_client({"pages": True})
    unasked._pages_changed()
    await asyncio.sleep(0.08)
    assert unasked.ws == [], "nor before a screen of the server is set to show them"

    pc = make_client({"pages": True, "control": True})
    pc._received({"t": "pages", "want": True})
    await asyncio.sleep(0.08)
    sent = next(m for m in pc.ws if m["t"] == "pages")
    assert sent["deck"]["apis"] == [{"id": "a1", "name": "api", "every": 60}], "an API request leaves without its URL and headers"
    assert "automations" not in sent["deck"] and sent["deck"]["theme"] == {"accent": "#111111"} and sent["bound"] == ["media", "windows"]
    assert sent["plugins"] == [{"id": "notes", "name": "Notes", "enabled": True, "widgets": [{"type": "notes.list"}], "script": True, "style": False}]
    state = next(m for m in pc.ws if m["t"] == "page_state")
    assert state["full"] and state["data"] == {"notes": {"text": "t"}, "media": {"title": "Song"}}, "never a private reading"
    assert state["view"] == {"notes": None}, "with what a screen that only looks gets instead"
    assert pc.listener in pc.host.clients, "it counts as a screen, so the readings keep coming"
    pc.ws.clear()
    pc.listener.put_nowait(("state", {"media": {"title": "Next"}}))
    pc.listener.put_nowait(("state", {"media": {"title": "Last"}}))
    await asyncio.sleep(0.08)
    assert pc.ws == [{"t": "page_state", "data": {"media": {"title": "Last"}}, "full": False, "view": {}}], pc.ws
    pc.ws.clear()
    pc.listener.put_nowait(("deck", {}))
    await asyncio.sleep(0.08)
    assert pc.ws == [], "pages that did not change are not sent again"
    pc.host.deck = {**pc.host.deck, "theme": {"accent": "#222222"}}
    pc.listener.put_nowait(("deck", {}))
    await asyncio.sleep(0.08)
    assert [m["t"] for m in pc.ws] == ["pages", "page_state"] and pc.ws[0]["deck"]["theme"] == {"accent": "#222222"}
    pc.ws.clear()
    pc.config["permissions"]["pages"] = False
    pc._pages_changed()
    await asyncio.sleep(0.08)
    assert pc.ws == [{"t": "pages", "deck": None}], "turned off: the server is told, and nothing follows"
    look = make_client({"pages": True})
    look._received({"t": "pages", "want": True})
    await asyncio.sleep(0.08)
    state = next(m for m in look.ws if m["t"] == "page_state")
    assert state["data"] == {"notes": None, "media": {"title": "Song"}} and state["view"] == {}, "a PC that lets nobody control it sends only what a screen that looks may see"

    pc.config["permissions"]["pages"] = True
    pc._received({"t": "pages", "want": False})
    await asyncio.sleep(0.08)
    assert pc.listener is None and not [m for m in pc.ws if m["t"] == "page_state"], "no screen wants them any more"


async def test_pc_answers():
    look = make_client({"pages": True})
    assert (await look.screen({"op": "press", "wid": "w1"})) == {"refused": True} and look.ran == [], "pressing takes the right to control too"

    pc = make_client({"pages": True, "control": True})
    out = await pc.screen({"op": "press", "wid": "w1", "gesture": "hold", "only": 0})
    assert out == {"client": [{"do": "flow.page", "page": "p2"}], "errors": []}
    assert pc.ran == [("press", "w1", "hold", 0, devices.SERVER_SCREEN)], "run here, as for a screen kept on this PC's pages"
    assert pc.pages_of(devices.SERVER_SCREEN) == "pc" and pc.pages_of("b:1.2.3.4") == "server"
    await pc.screen({"op": "press", "wid": "w1", "gesture": "tap", "only": 0, "pin": "0420"})
    assert pc.ran[-1][-1] == "0420", "a server screen's PIN code reaches the PC that checks it"
    await pc.screen({"op": "press", "wid": "w1", "gesture": "tap", "only": 2, "value": -6})
    assert pc.ran[-1] == ("press", "w1", "tap", 2, devices.SERVER_SCREEN, -6), "so does the value a page sends with its press"
    assert (await pc.screen({"op": "press", "wid": "nope"})) == {"missing": True}
    assert (await pc.screen({"op": "control", "wid": "w2", "body": {"value": 0.4}})) == {"errors": []}
    assert (await pc.screen({"op": "control", "wid": "w2", "body": {"value": 7}})) == {"errors": ["too loud"]}
    assert (await pc.screen({"op": "tap", "wid": "w2"})) == {"client": [], "errors": []}
    assert pc.ran[-1][1][0]["do"] == "windows.mute"
    assert (await pc.screen({"op": "tap", "wid": "w1"})) == {"missing": True}
    assert (await pc.screen({"op": "do", "wid": "w3", "body": {"do": "notes.add", "text": "x"}})) == {"client": [], "errors": []}
    assert (await pc.screen({"op": "do", "wid": "w3", "body": {"do": "windows.command", "cmd": "x"}})) == {"refused": True}, "only what the widget may run"
    assert (await pc.screen({"op": "nope", "wid": "w1"})) == {"missing": True}
    assert (await pc.screen({"op": "control", "wid": "w4", "body": {"value": 0.4}})) == {"refused": True}, "a level of the mouse takes the right to it"
    await pc.screen({"op": "press", "wid": "w1", "id": "r7"})
    assert pc.guarded == (pc.refusal, "r7"), "each action of the press is checked, and what it forwards names the request"

    calls = []

    async def call_route(host, app, url, role, commands):
        calls.append((url, role, commands))
        return {"status": 200, "type": "application/json", "data": {}}

    from dashhub.hosting import relay
    real, relay.call_route = relay.call_route, call_route
    try:
        assert (await pc.screen({"op": "fetch", "url": "/p/notes/list?x=1"}))["status"] == 200
        assert calls == [("/p/notes/list?x=1", "view", False)], "as a screen that only looks"
        for url in ("/p/diary/all", "/p/agents/log", "/p/notes/../x", "/api/admin/deck", "http://x/p/notes/list", "/p/nope/x"):
            assert (await pc.screen({"op": "fetch", "url": url})) == {"status": 404}, url
        assert len(calls) == 1
    finally:
        relay.call_route = real


async def test_guarded_rights():
    """A button the owner wrote runs for a screen of the server only as far as the rights go: shutting down, a command line and
    typing each keep their own right, also inside a sequence or a condition."""
    from dashhub.extensions.host import Host

    assert [permissions.page_right(do, params) for do, params in (
        ("windows.power", {}), ("windows.power", {"what": "restart"}), ("windows.power", {"what": "hibernate"}), ("windows.power", {"what": "signout"}),
        ("windows.sleep", None), ("windows.command", None), ("keyboard.hotkey", None), ("windows.lock", None), ("homeassistant.toggle", None),
        ("media.next", None), ("flow.if", None))] == ["shutdown", "restart", "sleep", "shutdown", "sleep", "commands", "advanced", "advanced",
                                                       "advanced", "control", "control"]
    ran = []

    def action(name, keys=()):
        return {"label": name, "fields": [{"key": k} for k in keys]}, lambda **params: ran.append((name, params))

    host = SimpleNamespace(aimed=lambda do: None, mirror=None, hub=None, plugins={}, usage=SimpleNamespace(touch=lambda pid: None), kick=lambda: None)

    async def nested(then=None):
        return await Host.run(host, then)

    host.actions = {"windows.power": action("windows.power", ["what"]), "windows.command": action("windows.command", ["cmd"]),
                    "keyboard.hotkey": action("keyboard.hotkey"), "media.next": action("media.next"),
                    "flow.if": ({"label": "if", "fields": [{"key": "then"}]}, nested)}
    button = [{"do": "media.next"}, {"do": "windows.power", "what": "restart"},
              {"do": "flow.if", "then": [{"do": "windows.command", "cmd": "calc"}, {"do": "keyboard.hotkey"}]}]

    pc = make_client({"pages": True, "control": True, "shutdown": True})
    pc.config["name"] = "Desk"
    assert (await Host.run(host, button))["errors"] == [] and len(ran) == 4, "the PC's own screens run it all"
    ran.clear()
    devices.guard.set(pc.refusal)
    out = await Host.run(host, button)
    assert ran == [("media.next", {})], ran
    assert len(out["errors"]) == 3 and all(e.startswith("Desk") for e in out["errors"]), out
    assert [r["do"] for r in pc.recent] == ["keyboard.hotkey", "windows.command", "windows.power"] and pc.recent[0]["result"] == "refused"
    ran.clear()
    pc.config["permissions"].update(restart=True, commands=True, advanced=True)
    assert (await Host.run(host, button))["errors"] == [] and len(ran) == 4, "and all of it once the owner gives the rights"
    pc.config["permissions"]["control"] = False
    ran.clear()
    assert len((await Host.run(host, [{"do": "media.next"}]))["errors"]) == 1 and ran == [], "a right taken back stops the next action"


async def test_actions_inside_an_action_of_the_server():
    """An action that runs others, such as a recording and what goes with it, gives the server no right it lacks."""
    from dashhub.extensions.host import Host

    ran, host = [], SimpleNamespace(aimed=lambda do: None, mirror=None, hub=None, plugins={}, usage=SimpleNamespace(touch=lambda pid: None), kick=lambda: None)

    async def record(then=None):
        ran.append("obs.record")
        return await host.run(then)

    host.run = lambda actions: Host.run(host, actions)
    host.actions = {"obs.record": ({"label": "record", "fields": [{"key": "then"}]}, record),
                    **{do: ({"label": do, "fields": []}, lambda do=do: ran.append(do)) for do in ("media.next", "windows.command", "keyboard.hotkey")}}
    pc = make_client({"control": True})
    pc.host = host
    then = [{"do": "media.next"}, {"do": "windows.command"}, {"do": "obs.record", "then": [{"do": "keyboard.hotkey"}]}]
    out = await pc.handle("obs.record", {"then": then})
    assert ran == ["obs.record", "media.next", "obs.record"] and len(out["errors"]) == 2, (ran, out)


def test_all_keeps_all(folder):
    old_all = {k: True for k in permissions.RIGHTS if k != "pages"}
    for rights, preset in ((old_all, "all"), ({**old_all, "commands": False}, "custom"), ({**old_all, "pages": False}, "custom")):
        (folder / "link.json").write_text(json.dumps({"permissions": rights}))
        with mock.patch.object(link_client, "CONFIG", folder / "link.json"):
            assert permissions.preset_of(link_client.LinkClient(SimpleNamespace(), {}).config["permissions"]) == preset, rights


def test_a_pc_stays_listened_to_for_an_automation(folder):
    hub = make_hub(folder)
    hub.host.usage = SimpleNamespace(kept=frozenset())
    hub.sockets, hub.looking = {A: None, B: None}, {}

    def told(a, b, kept=()):
        hub.looking, hub.host.usage.kept = {A: a, B: b}, frozenset(kept)
        hub.sent.clear()
        hub.tell_watched()
        return {cid: message["on"] for cid, message in hub.sent}

    off = (False, set())
    assert told(off, off) == {A: False, B: False}, "nobody looks"
    assert told(off, off, {f"pc-{A}"}) == {A: True}, "only the PC the server's automation reads"
    assert told((False, {B}), off) == {A: False, B: True}, "only the PC another one's automation reads"
    assert told((True, set()), off) == {A: True}, "a screen of a linked PC wakes them all"


async def test_what_a_watching_pc_says(folder):
    hub = make_hub(folder)
    hub.host.usage, hub.host.kick = SimpleNamespace(kept=frozenset()), lambda: None
    hub.sockets = {A: None, B: None}
    for message, looking in (({"on": True}, (True, set())), ({"on": False}, (False, set())), ({"on": True, "screen": False, "reads": [B, 4]}, (False, {B})),
                             ({"on": True, "screen": False, "reads": "x"}, (False, set()))):
        await hub._received(A, {"t": "watching", **message})
        assert hub.looking[A] == looking and hub.watching[A] is message["on"], "an older PC only says on"


async def test_a_pc_keeps_listening_for_its_automations():
    client = LinkClient.__new__(LinkClient)
    mirror = SimpleNamespace(on=True, enabled={"homeassistant", "media", f"pc-{B}"}, owned=lambda p: p == "media")
    host = SimpleNamespace(clients=set(), usage=SimpleNamespace(kept=frozenset()), mirror=mirror)
    client.host, client.ws, client.viewing, sent = host, object(), None, []

    async def send(message):
        sent.append((message["on"], message["screen"], message["reads"]))

    client._send = send
    for kept in ((), ("media", "vars", "screens"), ("homeassistant",), (f"pc-{B}",), ()):
        host.usage.kept = frozenset(kept)
        client.viewers_changed()
        await asyncio.sleep(0)
    assert sent == [(False, False, []), (True, False, []), (True, False, [B]), (False, False, [])], "only for a value the server sends"


def main():
    test_right()
    with tempfile.TemporaryDirectory(prefix="dashhub-sources-") as tmp:
        for test in (test_store, test_resolution, test_what_a_pc_sends, test_screen_asks, test_all_keeps_all, test_a_pc_stays_listened_to_for_an_automation):
            folder = Path(tmp) / test.__name__
            folder.mkdir()
            test(folder)
    asyncio.run(test_pc_shares())
    asyncio.run(test_a_pc_keeps_listening_for_its_automations())
    with tempfile.TemporaryDirectory(prefix="dashhub-watching-") as tmp:
        asyncio.run(test_what_a_watching_pc_says(Path(tmp)))
    asyncio.run(test_pc_answers())
    asyncio.run(test_guarded_rights())
    print("Page sources: all checks passed.")


if __name__ == "__main__":
    main()
