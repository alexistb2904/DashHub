import asyncio
import sys
import tempfile
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

from aiohttp import web
from aiohttp.test_utils import make_mocked_request

SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))

from dashhub.displays import cast, devices
from dashhub.mobile import beacon
from dashhub.mobile.companion import Companions, digest
from dashhub.routes import base, preferences

FOLDER = Path(tempfile.mkdtemp())
NAME = "dashhub_screen_4000"


def make_app(name, clients=(), casts=(), others="none"):
    settings = {"port": 4000, "pc_ip": "192.168.1.10", "clients": list(clients), "casts": list(casts), "others": others,
                "hub_ip": casts[0]["ip"] if casts else "", "hub_url": "http://192.168.1.10:4000/"}
    host = SimpleNamespace(clients=[], state={}, deck={}, publish=lambda *a: None, plugins={})
    return {"settings": settings, "refused": {}, "host": host, "shown": {}, "viewers": {}, "casts": {}, "claims": {}, "managed": False,
            "known": devices.Known(FOLDER / f"{name}.json")}


def client(ip, can="control"):
    return {"ip": ip, "can": can, "name": "", "show": "", "commands": True}


async def visit(app, ip, token=None, host="192.168.1.10:4000", path="/"):
    middleware = base.guard(app["settings"])
    headers = {"Host": host, **({"Cookie": f"{NAME}={token}"} if token else {})}
    req = make_mocked_request("GET", path, headers=headers, app=app).clone(remote=ip)

    async def page(req):
        return web.Response(text=req["role"])
    try:
        resp = await middleware(req, page)
    except web.HTTPForbidden:
        return "refused", None
    given = resp.cookies.get(NAME)
    return resp.text, given.value if given else None


async def test_browser():
    saved = lambda patch: patch
    with patch("dashhub.core.paths.save_settings", saved), patch.object(base, "_notify_pc", lambda *a: None):
        app = make_app("browser", [client("192.168.1.20"), client("192.168.1.30", "view")])
        role, token = await visit(app, "192.168.1.20")
        assert role == "control" and token
        assert token not in (FOLDER / "browser.json").read_text(), "only the digest is stored"
        second = (await visit(app, "192.168.1.20"))[1]
        assert second and second != token, "each browser of the device has its own secret"
        assert await visit(app, "192.168.1.99") == ("refused", None)
        assert await visit(app, "192.168.1.99", "x" * 43) == ("refused", None)
        assert await visit(app, "192.168.1.99", token, host="evil.example:4000") == ("refused", None)
        assert await visit(app, "8.8.8.8", token) == ("refused", None)

        assert await visit(app, "192.168.1.30", token) == ("view", None), "an address with its own entry keeps its rights"
        assert [c["ip"] for c in app["settings"]["clients"]] == ["192.168.1.20", "192.168.1.30"]

        other = SimpleNamespace(ip="192.168.1.20", token=token)
        app["host"].clients.append(other)
        assert await visit(app, "192.168.1.21", token) == ("control", token)
        assert (await visit(app, "192.168.1.21", second))[0] == "control", "the other browser follows too"
        assert (await visit(app, "192.168.1.21"))[0] == "control", "cleared cookies change nothing at the new address"
        listed = {c["ip"] for c in app["settings"]["clients"]}
        again = devices.Known(FOLDER / "browser.json")
        assert again.address("192.168.1.20", listed) == "192.168.1.21" and again.address("192.168.1.30", listed) == "192.168.1.30"
        assert again.address("192.168.1.77", listed) == "192.168.1.77"
        assert [c["ip"] for c in app["settings"]["clients"]] == ["192.168.1.21", "192.168.1.30"]
        assert await visit(app, "192.168.1.20") == ("refused", None), "the old address loses its access"

        old = [client("192.168.1.20"), client("192.168.1.30")]
        known = {c["ip"] for c in app["settings"]["clients"]}
        assert [c["ip"] for c in app["known"].current("clients", old, known)] == ["192.168.1.21", "192.168.1.30"]
        both = [*old, client("192.168.1.21")]
        assert app["known"].current("clients", both, known) == both, "the old address can be allowed again for another device"

        app["settings"]["clients"] = [client("192.168.1.30")]
        app["known"].prune(set(), {"192.168.1.30"})
        assert await visit(app, "192.168.1.22", token) == ("refused", None), "a removed device does not come back"

        # Opened to the whole network as view only, the device still gets back its own rights.
        app = make_app("others", [client("192.168.1.20")], others="view")
        token = (await visit(app, "192.168.1.20"))[1]
        assert (await visit(app, "192.168.1.40"))[1] is None, "a device that is not in the list gets no secret"
        assert (await visit(app, "192.168.1.41", token))[0] == "control"


async def test_same_device():
    asked = []
    with patch("dashhub.core.paths.save_settings", lambda patch: patch), patch.object(base, "_notify_pc", lambda *a: asked.append(a)):
        app = make_app("same", [{**client("192.168.1.20"), "name": "Tablet"}])
        app["host"].managed, app["host"].usage = True, SimpleNamespace(editing=lambda: False)
        first, second = [(await visit(app, "192.168.1.20"))[1] for _ in range(2)]
        app["host"].clients.append(SimpleNamespace(ip="192.168.1.20", token=second))
        for _ in range(2):
            assert await visit(app, "192.168.1.21", first) == ("refused", None), "the old address is in use: the owner decides"
        assert len(asked) == 1 and "Tablet" in asked[0][0] and len(asked[0][2]) == 2, "asked once"
        assert not app["refused"] and base.claim_of(app, "192.168.1.21")["from"] == "192.168.1.20"
        page = base.refused_page("192.168.1.21", moved=True).text
        assert base.i18n.t("core.refused_moved_title").replace("'", "&#x27;") in page and "<code>" not in page

        asked[0][3](1)
        assert app["known"].holder(first) is None and not base.settle_claim(app, "192.168.1.21", True), "after No, a late Yes does nothing"
        assert await visit(app, "192.168.1.21", first) == ("refused", None)
        assert "192.168.1.21" in app["refused"] and len(asked) == 1, "then it can be allowed like any device"

        third = (await visit(app, "192.168.1.20"))[1]
        await visit(app, "192.168.1.22", third)
        asked[1][3](0)
        assert (await visit(app, "192.168.1.22", third))[0] == "control"
        assert await visit(app, "192.168.1.20", second) == ("refused", None)
        assert app["known"].holder(second) is None, "only the confirmed browser moves"


def test_secrets():
    now = [1000.0]
    known = devices.Known(FOLDER / "age.json", clock=lambda: now[0])
    first = known.issue("10.0.0.2")
    assert not known.refresh(first)
    now[0] += known.REFRESH + 1
    assert known.refresh(first) and devices.Known(FOLDER / "age.json").holder(first)
    for _ in range(known.BROWSERS):
        now[0] += 1
        last = known.issue("10.0.0.2")
    assert known.holder(first) is None and known.holder(last) and len(known.browsers) == known.BROWSERS


def test_rules():
    rules = devices.Rules(FOLDER / "rules.json")
    rules.set("0123abcd/b:192.168.1.20", "89abcdef", False)
    rules.rename("0123abcd/b:192.168.1.20", "0123abcd/b:192.168.1.21")
    assert not devices.Rules(FOLDER / "rules.json").allowed("0123abcd/b:192.168.1.21", "89abcdef")
    assert rules.allowed("0123abcd/b:192.168.1.20", "89abcdef")


async def test_rename_reaches_the_server():
    from dashhub.hosting.link_client import LinkClient

    sent = []

    async def send(message):
        sent.append(message)
    pc = SimpleNamespace(config={"screens": {"b:192.168.1.20": "server"}}, linked=True, save=lambda: None, devices=lambda: [], _send=send,
                         host=SimpleNamespace(mirror=None))
    LinkClient.renamed(pc, "b:192.168.1.20", "b:192.168.1.21")
    LinkClient.renamed(pc, "b:192.168.1.21", "b:192.168.1.22")
    await asyncio.sleep(0)
    assert len(sent) == 2 and pc.config["screens"] == {"b:192.168.1.22": "server"} and len(pc.config["moved"]) == 2
    LinkClient._received(pc, {"t": "moved", "moved": [["b:192.168.1.20", "b:192.168.1.21"]]})
    assert pc.config["moved"] == [["b:192.168.1.21", "b:192.168.1.22"]], "only what the server confirmed is dropped"


class Device:
    def __init__(self, fail=None):
        self.fail, self.closed = fail, 0
        self.socket_client = SimpleNamespace(is_connected=True)
        self.status = SimpleNamespace(app_id=None, display_name="")

    def wait(self, timeout):
        if self.fail == "wait":
            raise TimeoutError

    def register_handler(self, handler):
        if self.fail == "load":
            raise RuntimeError("launch refused")
        handler.load_url = lambda *a, **k: None

    def disconnect(self, timeout):
        self.closed += 1


def test_cast_without_requests():
    cast.chromecast()
    import pychromecast.config
    import pychromecast.controllers.dashcast
    import pychromecast.dial
    import pychromecast.discovery

    assert "requests" not in sys.modules and "urllib3" not in sys.modules
    import requests.exceptions

    assert type(requests) is ModuleType and requests.exceptions is sys.modules["requests.exceptions"]
    assert pychromecast.config.requests.get is requests.get
    assert pychromecast.config.requests.Timeout is requests.exceptions.Timeout, "nothing is loaded twice"


def test_cast():
    import pychromecast

    made = []

    def connect(fail):
        return lambda *a, **k: made.append(Device(fail)) or made[-1]
    with patch.object(cast, "reachable", lambda *a, **k: True), patch.object(cast.traceback, "format_exc", lambda: ""):
        for fail in ("wait", "load"):
            made.clear()
            keeper = cast.CastKeeper("192.168.1.50", "http://pc/")
            with patch.object(pychromecast, "get_chromecast_from_host", connect(fail)):
                assert not any(keeper.cast() for _ in range(3))
            assert [d.closed for d in made] == [1, 1, 1], f"{fail}: a failed cast closes its connection"

        learned, moved, where = [], [], [None]
        with patch.object(pychromecast, "get_chromecast_from_host", connect(None)):
            with patch.object(cast, "identity", lambda ip: "nest"):
                keeper = cast.CastKeeper("192.168.1.50", "http://pc/", identified=learned.append)
                assert keeper.cast() and learned == ["nest"]
            made.clear()
            with patch.object(cast, "identity", lambda ip: "television"):
                keeper = cast.CastKeeper("192.168.1.50", "http://pc/", uuid="nest", identified=learned.append,
                                         find=lambda uuid: where[0], moved=moved.append)
                assert not keeper.cast() and not made, "the page never lands on another device"
                assert keeper.reason == "unreachable"
                where[0] = "192.168.1.51"
                assert keeper.recast() and moved == ["192.168.1.51"] and not made
                where[0] = None
                assert keeper.recast() and learned[-1] == "television", "a replaced device is taken when the owner asks"


async def test_cast_moves():
    app = make_app("cast", casts=[{"ip": "192.168.1.50", "show": "", "name": "Nest"}, {"ip": "192.168.1.60", "show": "", "name": "TV"}])
    app["loop"] = asyncio.get_running_loop()
    app["known"].learn("192.168.1.50", "nest")
    with patch("dashhub.core.paths.save_settings", lambda patch: patch), patch.object(cast.CastKeeper, "start", lambda *a, **k: None), \
            patch.object(preferences, "hub_url", lambda *a: "http://pc/"), patch.object(preferences, "_retire", lambda k: (_ for _ in ()).throw(AssertionError)):
        app["casts"] = preferences._keepers(app)
        old = app["casts"]["192.168.1.50"]
        old.moved("192.168.1.60")
        await asyncio.sleep(0.01)
        assert not old.stopped, "an address already in the list is never taken"
        old.moved("192.168.1.51")
        await asyncio.sleep(0.01)
    assert old.stopped and list(app["casts"]) == ["192.168.1.51", "192.168.1.60"]
    assert app["casts"]["192.168.1.51"].uuid == "nest" and app["settings"]["hub_ip"] == "192.168.1.51"


async def test_cast_changes_pages():
    app = make_app("pages", casts=[{"ip": "192.168.1.50", "show": "", "name": "Nest"}, {"ip": "192.168.1.60", "show": "", "name": "TV"}])
    started = []
    with patch.object(cast.CastKeeper, "start", lambda k, **_: started.append(k.hub_ip)), patch.object(preferences, "hub_url", lambda *a: "http://pc/"):
        app["casts"] = preferences._keepers(app)
        nest = app["casts"]["192.168.1.50"]
        app["shown"] = {"192.168.1.50": ""}
        app["settings"]["casts"] = [{**c, "show": "profile:p1"} for c in app["settings"]["casts"]]
        preferences._sync_casts(app)
        assert app["casts"]["192.168.1.50"] is nest and started == ["192.168.1.60"], "a connected page changes by itself, the cast starts again only without one"
        assert nest.show == app["shown"]["192.168.1.50"] == "profile:p1" and nest.hub_url == "http://pc/?profile=p1"


async def test_cast_stops_one():
    app = make_app("stop", casts=[{"ip": "192.168.1.50", "show": "profile:p1", "name": "Nest"}, {"ip": "192.168.1.60", "show": "", "name": "TV"}])
    app["loop"], app["managed"] = asyncio.get_running_loop(), True
    saved, said, calls = [], [], []
    with patch.object(preferences, "save_settings", lambda patch: saved.append(patch) or patch), patch.object(base, "raw_settings", lambda: {"autostart": False}), \
            patch.object(cast.CastKeeper, "start", lambda *a, **k: None), patch.object(preferences, "hub_url", lambda *a: "http://pc/"), \
            patch.object(cast.CastKeeper, "recast", lambda k: calls.append(("recast", k.hub_ip)) or True), \
            patch.object(cast.CastKeeper, "uncast", lambda k: calls.append(("uncast", k.hub_ip)) or True), \
            patch.object(base, "_managed_event", lambda event, **line: said.append(line)):
        app["casts"] = preferences._keepers(app)
        nest, tv = app["casts"].values()
        waiting = preferences.set_casting(app, False, "192.168.1.50")
        assert not nest.auto and tv.auto, "decided at once, before the device answers"
        assert await asyncio.gather(*waiting) == [True] and calls == [("uncast", "192.168.1.50")]
        assert saved[-1]["casts"] == [{"ip": "192.168.1.50", "show": "profile:p1", "name": "Nest", "paused": True}, {"ip": "192.168.1.60", "show": "", "name": "TV"}]
        assert said[-1]["casts"] == [{"ip": "192.168.1.50", "name": "Nest", "on": False}, {"ip": "192.168.1.60", "name": "TV", "on": True}]
        assert [d["paused"] for d in devices.clean_list(devices.listed(app))] == [True, False], "DashHub Server is told too"
        again = preferences._keepers(app)
        assert not again["192.168.1.50"].auto and again["192.168.1.60"].auto, "a restart keeps the choice"
        nest.moved("192.168.1.51")
        await asyncio.sleep(0.01)
        assert not app["casts"]["192.168.1.51"].auto and app["settings"]["casts"][0]["paused"], "so does a new address"
        assert preferences.set_casting(app, False, "192.168.1.99") == [], "an unknown address does nothing"
        await asyncio.gather(*preferences.set_casting(app, True))
        assert all(k.auto for k in app["casts"].values()) and not any("paused" in c for c in app["settings"]["casts"])
        assert app["settings"]["casts"][0]["show"] == "profile:p1"


def test_proof():
    phones = Companions(FOLDER / "phones.json")
    phones.devices = {"a" * 24: {"hash": digest("t" * 43), "transport": "wifi", "binding": ""}, "b" * 24: {"hash": "x", "binding": "usb", "transport": "usb"}}
    nonce = "0123456789abcdef" * 2 + "01234567"
    # The same values are checked against the phone's code in PcFinderTest.kt.
    assert phones.prove("a" * 24, nonce, "192.168.1.9:47615") == "91cc3e6fcd4410b71615885e6d26cbdd1e12ddbd770f11f0973bd65c764304ae"
    assert phones.prove("b" * 24, nonce, "h") is phones.prove("c" * 24, nonce, "h") is phones.prove("a" * 24, "short", "h") is phones.prove(["x"], nonce, "h") is None
    assert phones.on_wifi()


async def test_beacon():
    calls = []

    class Fake:
        def __init__(self, **_):
            calls.append("open")

        async def async_register_service(self, info, **_):
            calls.append(info.properties[b"ip"])

        async def async_unregister_all_services(self):
            calls.append("bye")

        async def async_close(self):
            calls.append("close")
    settings = {"pc_ip": "192.168.1.10", "_addresses": [], "_local": ["10.0.0.5", "192.168.1.10"], "port": 4000}
    with patch("zeroconf.asyncio.AsyncZeroconf", Fake):
        light = beacon.Beacon()
        await light.update(settings, False)
        assert not calls, "silent without a phone paired over Wi-Fi"
        await light.update(settings, True)
        await light.update(settings, True)
        assert calls == ["open", b"192.168.1.10,10.0.0.5"]
        await light.update({**settings, "pc_ip": "192.168.1.11", "_addresses": ["192.168.1.11"]}, True)
        assert calls[2:] == ["bye", "close", "open", b"192.168.1.11"]
        await light.update(settings, False)
        assert calls[-2:] == ["bye", "close"]


test_cast_without_requests()
asyncio.run(test_browser())
asyncio.run(test_same_device())
test_secrets()
test_rules()
asyncio.run(test_rename_reaches_the_server())
test_cast()
asyncio.run(test_cast_moves())
asyncio.run(test_cast_stops_one())
test_proof()
asyncio.run(test_beacon())
print("known devices: ok")
