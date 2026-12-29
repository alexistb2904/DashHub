import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()

SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))

from aiohttp import web  # noqa: E402
from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

from dashhub.dashboard import deck  # noqa: E402
from dashhub.displays import devices  # noqa: E402
from dashhub.hosting.link_server import LinkHub  # noqa: E402

AT = {"a": [0, 0, 4, 4], "b": [4, 0, 2, 2]}


def config(layouts, target=None):
    widgets = [{"id": "a", "type": "clock", "x": 0, "y": 0, "w": 4, "h": 4}, {"id": "b", "type": "clock", "x": 6, "y": 0, "w": 2, "h": 2}]
    pages = [{"id": "p1", "cols": 8, "rows": 5, "widgets": widgets, "layouts": layouts, **({"target": target} if target else {})}]
    return {"pages": [*pages, {"id": "p2", "widgets": []}], "layout_key": "pc"}


def layout(at=AT, **more):
    return {"cols": 5, "rows": 8, "at": dict(at), **more}


def test_clean():
    cfg = deck.clean(config({
        "b:192.168.1.20@p": layout(), "c:192.168.1.21@l": layout({**AT, "gone": [0, 6, 2, 2]}), "a:phone@p": layout({"a": [0, 90, 4, 4]}, scroll=True, rows=60),
        "1280x800": layout({"a": [8, 0, 4, 4], "b": [0, 0, 0, 2]}), "0a1b2c3d/pc@l": layout(), "s:deck@p": layout(), "../x@p": layout(), "b:1@x": layout(), "a:bad@l": {"at": 3}}))
    assert "layout_key" not in cfg
    kept = cfg["pages"][0]["layouts"]
    assert sorted(kept) == ["0a1b2c3d/pc@l", "1280x800", "a:phone@p", "b:192.168.1.20@p", "c:192.168.1.21@l"]
    assert kept["b:192.168.1.20@p"] == {"cols": 5, "rows": 8, "at": AT}
    assert kept["c:192.168.1.21@l"]["at"] == AT, "a deleted widget leaves the layouts too"
    assert kept["1280x800"]["at"] == {}, "a place outside the grid is no place"
    assert kept["a:phone@p"]["scroll"] is True and kept["a:phone@p"]["at"] == {"a": [0, 90, 4, 4]}
    assert deck.clean(cfg)["pages"][0]["layouts"] == kept
    del kept["a:phone@p"]["scroll"]
    assert deck.clean(cfg)["pages"][0]["layouts"]["a:phone@p"]["at"] == {"a": [0, 90, 4, 4]}, "a page that no longer scrolls keeps its widgets"
    assert "layouts" not in deck.clean(config("no"))["pages"][0]
    assert "layouts" not in deck.clean(config({"1280x800": layout()}, "streamdeck"))["pages"][0]


def test_only_its_own():
    page = {"id": "p1", "layouts": {"b:1.1.1.1@p": 1, "b:1.1.1.1@l": 2, "b:1.1.1.10@p": 3, "800x480": 4}}
    seen = deck.only_layouts(page, lambda key: key.rpartition("@")[0] == "b:1.1.1.1")
    assert seen["layouts"] == {"b:1.1.1.1@p": 1, "b:1.1.1.1@l": 2, "800x480": 4}
    assert "layouts" not in deck.only_layouts({"layouts": {"b:2@p": 1}}, lambda key: False)


def test_move():
    cfg = {"pages": [{"id": "p1", "layouts": {"b:1.1.1.1@p": 1, "800x480": 2, "b:1.1.1.10@l": 3}}, {"id": "p2"}]}
    moved = deck.move_layouts(cfg, "b:1.1.1.1", "b:2.2.2.2")
    assert moved["pages"][0]["layouts"] == {"b:2.2.2.2@p": 1, "800x480": 2, "b:1.1.1.10@l": 3}
    taken = {"pages": [{"id": "p1", "layouts": {"b:1.1.1.1@p": "mine", "b:2.2.2.2@p": "left over", "b:2.2.2.2@l": "left over"}}]}
    assert deck.move_layouts(taken, "b:1.1.1.1", "b:2.2.2.2")["pages"][0]["layouts"] == {"b:2.2.2.2@p": "mine"}
    assert deck.move_layouts(cfg, "b:9.9.9.9", "b:2.2.2.2") is None and deck.move_layouts({}, "a", "b") is None


def test_sizes():
    path = Path(tempfile.mkdtemp()) / "sizes.json"
    sizes = devices.Sizes(path)
    sizes.learn("b:1.1.1.1", [360, 800, 3.00004])
    sizes.learn("b:1.1.1.1", [800, 360, 3])
    for bad in (None, [1, 2], ["360", 800, 3], [360, 800, float("nan")], [True, 800, 1], [5, 5, 1], [float("inf"), 800, 1]):
        sizes.learn("b:1.1.1.1", bad)
    sizes.rename("b:1.1.1.1", "b:2.2.2.2")
    assert devices.Sizes(path).get("b:2.2.2.2") == {"p": [360, 800, 3], "l": [800, 360, 3], "now": "l"}


def test_linked_pc():
    layouts = {"c:1.1.1.1@l": 1, "0a1b2c3d/b:2.2.2.2@p": 2, "800x480": 3}
    kept = {"id": "p1", "layouts": layouts}
    hub = SimpleNamespace(host=SimpleNamespace(deck={"pages": [kept, {"id": "p2"}]}), clients={"0a1b2c3d": {"grants": {"show": True, "edit": True, "see_devices": False}}})
    hub._seen_by = lambda cid, cfg: LinkHub._seen_by(hub, cid, cfg)
    seen = hub._seen_by("0a1b2c3d", hub.host.deck)
    assert seen["pages"][0]["layouts"] == {"0a1b2c3d/b:2.2.2.2@p": 2, "800x480": 3}, "no address of a screen this PC may not see"
    saved = LinkHub._unseen_kept(hub, "0a1b2c3d", {"pages": [{"id": "p1", "layouts": {"800x480": 4}}, {"id": "new"}]})
    assert saved["pages"] == [{"id": "p1", "layouts": {"800x480": 4, "c:1.1.1.1@l": 1}}, {"id": "new"}], "its save keeps what it was not shown, and can still remove its own"
    hub.clients["0a1b2c3d"]["grants"]["see_devices"] = True
    assert hub._seen_by("0a1b2c3d", hub.host.deck) is hub.host.deck


def test_usb_name():
    companion = SimpleNamespace(live={"phone": {"link": "android-usb:1f"}, "other": {"link": ""}}, uid_at={"1.1.1.5": "other"}.get)
    app = {"settings": {}, "companion": companion}
    assert [devices.layout_name(app, ip) for ip in ("android-usb:1f", "1.1.1.5", "1.1.1.6", "127.0.0.1")] == ["a:phone", "a:other", "b:1.1.1.6", "pc"]


def test_canvases():
    sizes = devices.Sizes(Path(tempfile.mkdtemp()) / "sizes.json")
    sizes.learn("c:1.1.1.1", [1024, 600, 1])
    sizes.learn("pc", [1920, 1080, 1])
    settings = {"casts": [{"ip": "1.1.1.1", "name": "Hub", "side": "right"}], "clients": [{"ip": "1.1.1.2", "name": "Tablet"}]}
    app = {"settings": settings, "sizes": sizes, "host": SimpleNamespace(mirror=None)}
    devices_listed = devices.listed
    devices.listed = lambda _: [{"id": "c:1.1.1.1", "kind": "cast", "name": "Hub", "ip": "1.1.1.1", "sizes": sizes.get("c:1.1.1.1")},
                                {"id": "b:1.1.1.2", "kind": "browser", "name": "Tablet", "ip": "1.1.1.2"}, {"id": "s:9", "kind": "streamdeck", "name": "Keys"}]
    try:
        alone = devices.canvases(app)
        assert [c["id"] for c in alone] == ["pc", "c:1.1.1.1", "b:1.1.1.2"]
        assert alone[1]["rail"] == {"side": "right"} and alone[1]["sizes"] == {"l": [1024, 600, 1], "now": "l"} and alone[2]["sizes"] == {}
        overview = {"server": {"name": "Home", "devices": [{"id": "c:5.5.5.5", "kind": "cast", "name": "Kitchen", "sources": ["0a1b2c3d", "server"]},
                                                          {"id": "c:6.6.6.6", "kind": "cast", "name": "Hall", "sources": ["server"]}]},
                    "pcs": [{"id": "0a1b2c3d", "devices": [{"id": "c:1.1.1.1", "kind": "cast", "name": "Hub", "pages": "server"}]},
                            {"id": "11111111", "name": "Laptop", "devices": [{"id": "b:7.7.7.7", "kind": "browser", "name": "Phone", "pages": "server"}]}]}
        app["link_client"] = SimpleNamespace(linked=True, config={"id": "0a1b2c3d"}, overview=overview)
        app["host"].mirror = SimpleNamespace(serves=lambda d: d == "c:1.1.1.1")
        assert [c["id"] for c in devices.canvases(app)] == ["pc", "b:1.1.1.2", "server/c:5.5.5.5"]
        assert [c["id"] for c in devices.canvases(app, True)] == ["0a1b2c3d/c:1.1.1.1", "11111111/b:7.7.7.7", "c:5.5.5.5", "c:6.6.6.6"]
    finally:
        devices.listed = devices_listed


async def deck_seen(client, ip, kind="deck"):
    async with client.get("/api/events", headers={"X-Test-Ip": ip}) as stream:
        assert stream.status == 200, stream.status
        async for line in stream.content:
            if line.decode().strip() == f"event: {kind}":
                return (await stream.content.readline()).decode().removeprefix("data: ")


async def test_over_http():
    from dashhub.core.paths import load_settings
    from dashhub.web import make_app

    control, view, stranger = "192.168.77.20", "192.168.77.21", "192.168.77.99"
    settings = {**load_settings(), "port": 47999, "pc_ip": "127.0.0.1",
                "clients": [{"ip": control, "can": "control", "name": "Tablet"}, {"ip": view, "can": "view", "name": "Wall"}]}
    app = make_app(settings)
    # Nothing of the real computer starts: no extension, no search for devices, only the routes.
    for hooks in (app.on_startup, app.on_cleanup, app.cleanup_ctx):
        hooks.clear()

    @web.middleware
    async def from_address(req, handler):
        return await handler(req.clone(remote=req.headers.get("X-Test-Ip", "127.0.0.1"), headers={**req.headers, "Host": "127.0.0.1:47999"}))
    app.middlewares.insert(0, from_address)
    host = app["host"]
    mine, wall = f"b:{control}@l", f"b:{view}@p"
    host.set_deck({k: v for k, v in config({mine: layout(), wall: layout(), "c:10.9.9.9@l": layout(), "1280x800": layout()}).items()})
    async with TestClient(TestServer(app)) as client:
        for ip, own in ((control, mine), (view, wall)):
            raw = await deck_seen(client, ip)
            got = json.loads(raw)
            assert set(got["pages"][0]["layouts"]) == {own, "1280x800"} and got["layout_key"] == own[:-2]
            assert not [x for x in (control, view, "10.9.9.9") if x != ip and x in raw], "no other screen's address"
        lead = host.state["media_lead"] = {"all": 0.5, "screens": {f"b:{control}": 3, f"b:{view}": -1, "c:10.9.9.9": 2}}
        for ip, own in ((control, 3), (view, -1)):
            assert json.loads(await deck_seen(client, ip, "state"))["media_lead"] == {"all": 0.5, "screens": {f"b:{ip}": own}}, "a screen only gets its own timing"
        assert json.loads(await deck_seen(client, "127.0.0.1", "state"))["media_lead"] == lead
        assert set(json.loads(await deck_seen(client, "127.0.0.1"))["pages"][0]["layouts"]) == {mine, wall, "c:10.9.9.9@l", "1280x800"}, "the editor has them all"

        asks = lambda ip, method, path, **kw: client.request(method, path, headers={"X-Test-Ip": ip}, **kw)  # noqa: E731
        assert (await asks(stranger, "GET", "/api/events")).status == 403
        assert (await asks("127.0.0.1", "GET", "/api/admin/canvases")).status == 200
        for ip in (control, view, stranger):
            assert (await asks(ip, "GET", "/api/admin/canvases")).status == 403, "the list of screens is the owner's"
            assert (await asks(ip, "PUT", "/api/admin/deck", json=host.deck)).status == 403

        assert (await asks(view, "POST", "/api/audio", json={"tab": "none", "on": True})).status == 200, "a screen that only looks shows lyrics too"
        assert (await asks(stranger, "POST", "/api/audio", json={"tab": "none", "on": True})).status == 403
        said = {"page": "p1", "profile": None, "asleep": False}
        assert (await asks(view, "POST", "/api/screen", json={**said, "size": [600, 960, 2]})).status == 200
        path, good = app["sizes"].path, {"p": [600, 960, 2], "now": "p"}
        bad = ["x", {}, [], [1], [600, 960], [600, 960, 2, 9], ["600", 960, 2], [None] * 3, [[1], 2, 3], [-600, 960, 2], [0, 0, 0], [1e308] * 3, [10 ** 400, 960, 2], [600, 960, 1e-9], {"p": good}]
        for size in bad:
            assert (await asks(view, "POST", "/api/screen", json={**said, "size": size})).status == 200, size
        for size in ("NaN", "Infinity"):
            body = json.dumps({**said, "size": 0}).replace('"size": 0', f'"size": [{size}, 960, 2]')
            assert (await asks(view, "POST", "/api/screen", data=body)).status == 200
        assert json.loads(path.read_text()) == {f"b:{view}": good}, "a false size changes nothing"
        assert (await asks(stranger, "POST", "/api/screen", json={**said, "size": [600, 960, 2]})).status == 403
        for n in range(200):
            await asks(view, "POST", "/api/screen", json={**said, "size": [600 + n, 960, 2], "device": "b:1.2.3.4", "layout_key": "pc"})
        assert list(json.loads(path.read_text())) == [f"b:{view}"], "a screen only ever writes its own size"

        host.set_deck({**host.deck, "layout_key": "x"})
        assert "layout_key" not in json.loads(deck.FILE.read_text("utf-8"))


def test_hostile_layouts():
    odd = [None, 3, "x", [], {}, {"at": []}, {"at": {"a": "x"}}, {"at": {"a": [1, 2, 3]}}, {"at": {"a": [0, 0, 1e9, 1]}}, {"at": {"a": [True, 0, 2, 2]}},
           {"at": {"a": [-1, 0, 2, 2]}}, {"cols": "9" * 400, "rows": None, "at": {"a": [0, 0, 2, 2]}}, {"cols": float("inf"), "rows": float("nan"), "at": {}}]
    for lay in odd:
        page = deck.clean(config({"1280x800": lay, "__proto__": lay, "constructor": lay}))["pages"][0]
        for key, kept in page.get("layouts", {}).items():
            assert key == "1280x800" and 2 <= kept["cols"] <= 12 and 1 <= kept["rows"] <= 12
            assert all(0 <= x and 0 <= y and x + w <= kept["cols"] * 2 and y + h <= kept["rows"] * 2 for x, y, w, h in kept["at"].values()), lay
    flood = {f"b:10.0.{n // 250}.{n % 250}@p": layout() for n in range(5000)}
    assert len(deck.clean(config(flood))["pages"][0]["layouts"]) == deck.MAX_LAYOUTS


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            asyncio.run(test()) if asyncio.iscoroutinefunction(test) else test()
    print("ok")
