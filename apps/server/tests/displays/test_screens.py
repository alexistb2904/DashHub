import asyncio
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

SERVER = Path(__file__).resolve().parents[2]
os.environ.setdefault("DASHHUB_DATA", tempfile.mkdtemp())
sys.path.insert(0, str(SERVER))

from aiohttp import web  # noqa: E402

from dashhub.builtin.flow import Flow  # noqa: E402
from dashhub.displays import devices, screens  # noqa: E402
from dashhub.extensions.host import Host as RealHost  # noqa: E402
from dashhub.routes.screen import screen_report  # noqa: E402

flow = Flow.__new__(Flow)
assert flow.next_page() == {"client": [{"do": "flow.page", "page": "next"}]}
assert flow.prev_page() == {"client": [{"do": "flow.page", "page": "prev"}]}
assert flow.profile_on("game") == {"client": [{"do": "flow.profile", "profile": "game", "on": True}]}
assert flow.profile_off("game") == {"client": [{"do": "flow.profile", "profile": "game", "on": False}]}



def check_orders():
    def screen(name, locked=False, **more):
        got = []
        return SimpleNamespace(screen=name, locked=locked, put_nowait=got.append, got=got, **more)

    kitchen, desk, held, editor, keys = screen("10.0.0.5"), screen("pc"), screen("10.0.0.7", locked=True), screen(None), screen("streamdeck")
    everyone = [kitchen, desk, held, editor, keys]
    flow.host = SimpleNamespace(clients=everyone, known=SimpleNamespace(address=lambda ip, _: {"10.0.0.4": "10.0.0.5"}.get(ip, ip)), settings={"clients": [], "casts": []})
    flow.host.screens_open = lambda: RealHost.screens_open(flow.host)
    flow.host.order = lambda *a: RealHost.order(flow.host, *a)

    def sent(call, *args, **more):
        for s in everyone:
            s.got.clear()
        try:
            answer = call(*args, **more)
        except RuntimeError:
            answer = "refused"
        return answer, [s.screen for s in everyone if s.got]

    assert sent(flow.page, "p1") == ({"client": [{"do": "flow.page", "page": "p1"}]}, []), "a press answers the screen that made it"
    assert sent(flow.page, "p1", [{"value": "10.0.0.5", "label": "Kitchen"}]) == (None, ["10.0.0.5"])
    assert kitchen.got == [("client", [{"do": "flow.page", "page": "p1"}])]
    assert sent(flow.next_page, ["10.0.0.4"]) == (None, ["10.0.0.5"]), "a screen whose address changed is still found"
    assert sent(flow.prev_page, [{"value": "all"}]) == (None, ["10.0.0.5", "pc", "10.0.0.7", "streamdeck"]), "an open editor is no screen"
    assert sent(flow.profile_on, "game", ["all"]) == (None, ["10.0.0.5", "pc", "10.0.0.7"]), "a Stream Deck has no profile"
    assert sent(flow.page, "p1", ["10.0.0.9"]) == ("refused", []), "a screen that is off says so"
    assert sent(flow.profile_off, "game", ["10.0.0.7"]) == ("refused", ["10.0.0.7"]), "so does one that keeps its profile"
    assert sent(flow.page, "p1", ["10.0.0.7"])[0] is None
    token = devices.unattended.set(True)
    try:
        assert sent(flow.profile_on, "game") == (None, ["10.0.0.5", "pc", "10.0.0.7"]), "an automation reaches every screen"
    finally:
        devices.unattended.reset(token)


check_orders()

from dashhub.dashboard import themes  # noqa: E402

assert len(themes.BUILTIN) >= 4 and all(t["dashhub_theme"] == 1 and t["dark"] and t["light"] for t in themes.BUILTIN)
mine = {"dashhub_theme": 1, "id": "arcade-night-432197", "name": "Arcade", "accent": "#ff3366"}
published = []
flow.host = SimpleNamespace(deck={"themes": [mine, {"id": "dashhub-ocean", "name": "Fake ocean"}, "junk"]}, set_state=lambda k, v: published.append((k, v)))
flow.theme("arcade-night-432197")
flow.theme("dashhub-ocean")
flow.theme("usual")
assert published == [("flow_theme", mine), ("flow_theme", themes.find({}, "dashhub-ocean")), ("flow_theme", None)], published
assert published[1][1]["name"] == "Ocean", "a saved theme never shadows a built-in one"
assert themes.find({}, "ink")["name"] == "Ink" and "ink" not in {t["id"] for t in themes.every({})}, "a removed theme still works in an automation"
try:
    flow.theme("gone-theme-918273")
    raise AssertionError("a missing theme is refused")
except ValueError:
    pass

DECK = {"pages": [{"id": "p1", "name": "Home"}, {"id": "p2", "name": "Music"}], "profiles": [{"id": "game", "name": "Gaming"}]}
assert screens.clean({"page": "p2", "profile": "game", "asleep": False}, DECK) == {
    "page": "p2", "page_name": "Music", "profile": "game", "profile_name": "Gaming", "asleep": False, "hidden": False}
assert screens.clean({"page": "gone", "profile": "gone", "asleep": True}, DECK) == {
    "page": "", "page_name": "", "profile": "", "profile_name": "", "asleep": True, "hidden": False}, "unknown ids read as none"
assert screens.clean({"page": "p1", "profile": None, "asleep": False, "hidden": True}, DECK)["hidden"] is True
assert screens.clean({"page": "p1", "profile": None, "asleep": False}, DECK)["profile"] == ""
for bad in (None, [], {"page": "p1", "profile": None}, {"page": "p1", "profile": None, "asleep": "yes"}, {"page": 3, "profile": None, "asleep": False},
            {"page": "p1", "profile": 4, "asleep": False}, {"page": "x" * 81, "profile": None, "asleep": False}):
    try:
        screens.clean(bad, DECK)
    except ValueError:
        continue
    raise AssertionError(f"accepted {bad!r}")


class Host:
    page_hidden, seen = RealHost.page_hidden, RealHost.seen

    def __init__(self):
        self.state, self.deck, self.hub = {}, DECK, None
        self.woken = []
        self.kick = lambda: self.woken.append(1)
        self.plugins = {"system": SimpleNamespace(focus_wake=asyncio.Event())}
        self.clients = []

    def set_state(self, key, value):
        self.state[key] = value

    def deck_for(self, _device):
        return self.deck


host, seen = Host(), {}
awake = screens.clean({"page": "p1", "profile": None, "asleep": False}, DECK)
asleep = screens.clean({"page": "p2", "profile": "game", "asleep": True}, DECK)
screens.report(host, seen, "b:10.0.0.5", "Kitchen tablet", awake, now=1000)
assert host.state["screens"] == {"kitchen_tablet": awake, "any_asleep": False, "all_asleep": False}
screens.report(host, seen, "b:10.0.0.6", "Kitchen tablet", asleep, now=1100)
screens.report(host, seen, "c:10.0.0.7", "Any asleep", asleep, now=1100)
got = host.state["screens"]
assert got["kitchen_tablet"] == awake and got["kitchen_tablet_2"] == asleep, "same names get their own keys"
assert got["any_asleep_2"] == asleep, "a screen never hides the totals"
assert got["any_asleep"] is True and got["all_asleep"] is False
screens.prune(host, seen, now=1000 + screens.STALE + 1)
assert set(host.state["screens"]) == {"kitchen_tablet", "any_asleep_2", "any_asleep", "all_asleep"}, "a screen silent for 10 minutes is dropped"
assert host.state["screens"]["kitchen_tablet"] == asleep and host.state["screens"]["all_asleep"] is True
screens.prune(host, seen, now=1100 + screens.STALE + 1)
assert host.state["screens"] == {"any_asleep": False, "all_asleep": False}


def request(remote, body):
    async def json():
        if body is ValueError:
            raise ValueError("not json")
        return body
    app = {"host": Host(), "screens_seen": {}, "sizes": devices.Sizes(Path(tempfile.mkdtemp()) / "sizes.json"), "settings": {"casts": [], "clients": [{"ip": "10.0.0.5", "name": "Desk", "can": "view"}]}}
    return SimpleNamespace(app=app, remote=remote, headers={}, json=json)


async def check_route():
    req = request("10.0.0.5", {"page": "p2", "profile": "game", "asleep": False})
    await screen_report(req)
    assert req.app["host"].state["screens"]["desk"]["page_name"] == "Music"
    req = request("10.0.0.9", {"page": "p1", "profile": None, "asleep": True})
    await screen_report(req)
    assert req.app["host"].state["screens"]["b_10_0_0_9"]["asleep"] is True, "an unnamed screen goes by its address"
    req = request("127.0.0.1", {"page": "p1", "profile": None, "asleep": False})
    await screen_report(req)
    assert "this_pc" in req.app["host"].state["screens"]
    for body in (ValueError, {"page": "p1"}, {"page": ["p1"], "profile": None, "asleep": False}):
        req = request("10.0.0.5", body)
        try:
            await screen_report(req)
        except web.HTTPBadRequest:
            assert "screens" not in req.app["host"].state
            continue
        raise AssertionError(f"accepted {body!r}")


async def check_hidden():
    req = request("10.0.0.5", None)
    host = req.app["host"]
    mine, other = (SimpleNamespace(ip="10.0.0.5", tab=tab, hidden=False) for tab in ("a1", "b2"))
    host.clients = [mine, other]

    async def report(unseen, tab="a1", ip="10.0.0.5"):
        req.json = lambda: asyncio.sleep(0, {"page": "p1", "profile": None, "asleep": False, "hidden": unseen, "unseen": unseen, "tab": tab})
        req.remote = ip
        await screen_report(req)

    await report(True)
    assert mine.hidden and not other.hidden and host.seen() and not host.woken, "only the page that said so"
    assert mine.locked is False and not hasattr(other, "locked")
    await report(True, tab="b2", ip="10.0.0.9")
    assert host.seen(), "a page speaks for itself, not for another device"
    await report(True, tab="b2")
    assert not host.seen()
    await report(False)
    assert host.seen() and host.woken == [1] and host.plugins["system"].focus_wake.is_set(), "a page shown again gets fresh values at once"
    await report(False)
    assert host.woken == [1]


asyncio.run(check_route())
asyncio.run(check_hidden())
print("screens: ok")
