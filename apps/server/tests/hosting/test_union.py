import asyncio
import json
import base64
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

from aiohttp import web

SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))

from dashhub.api import Plugin  # noqa: E402
from dashhub.hosting import permissions, relay  # noqa: E402
from dashhub.hosting.link_server import LinkHub, RemotePC, _Forward  # noqa: E402
from dashhub.hosting.offer_checks import clean_extensions  # noqa: E402

A, B = "0a1b2c3d", "11112222"
RIGHTS = {**permissions.PRESETS["recommended"], "extensions": True}


def ext(pid, **more):
    return {"id": pid, "name": pid.title(), "icon": "gamepad", "widgets": [{"type": f"{pid}.main", "label": "Main", "w": 4, "h": 2}],
            "presets": [], **more}


def make_hub(folder, extensions=None, deck=None, running=()):
    host = SimpleNamespace(plugins={}, state={}, deck=deck or {"pages": []}, private_state_ids=set(), clients=set(), actions={}, controls={},
                           publish=lambda *a, **k: None, enabled=lambda p: True)
    host.set_state = lambda key, value: host.state.__setitem__(key, value)
    for pid in running:
        host.plugins[pid] = SimpleNamespace(id=pid, builtin=False)
    hub = LinkHub({"host": host}, folder)
    for cid, exts in (extensions or {}).items():
        hub.clients[cid] = {"name": f"PC {cid[:2]}", "permissions": dict(RIGHTS), "extensions": clean_extensions(exts)}
    return hub


def test_reserved_ids():
    notes = []
    items = [ext(pid) for pid in ("system", "pc-0a1b2c3d", "server", "vars", "states", "clock", "agents", "push", "Bad", "steam", "mine", "steam")]
    kept = clean_extensions(items, {"mine"}, notes)
    assert [e["id"] for e in kept] == ["steam"], kept
    assert len(notes) == 11, notes
    assert clean_extensions(None) == [] and clean_extensions([{"id": "x" * 600_000}]) == []
    long = clean_extensions([ext("steam", name="<b>" * 100, icon="<svg>", version="v1 2")])[0]
    assert len(long["name"]) == 120 and long["icon"] is None and long["version"] is None, long


def test_presets_and_widgets():
    presets = [
        {"label": "Launch", "kind": "button", "widget": {"type": "button", "actions": [{"do": "steam.launch"}]}},
        {"label": "Sneak", "kind": "button", "widget": {"type": "button", "actions": [{"do": "windows.command", "cmd": "x"}]}},
        {"label": "Deep", "kind": "button", "widget": {"type": "button", "holdActions": [{"do": "steam.x"}, {"do": "pc-11112222.media.play"}]}},
        {"label": "Page", "kind": "widget", "widget": {"type": "steam.main", "inner": [{"type": "html", "html": "<script>"}]}},
        {"label": "Web", "kind": "widget", "widget": {"type": "web", "url": "https://x"}},
        {"label": "Other", "kind": "widget", "widget": {"type": "discord.voice"}},
        {"label": "Volume", "kind": "slider", "widget": {"type": "slider", "control": "windows.volume"}},
    ]
    widgets = [{"type": "steam.main", "may": ["steam.launch", "windows.command"], "fields": [{"key": "a", "choices": 3}, 7]},
               {"type": "discord.voice"}, {"type": "steam.<x>"}, {"type": "steam.nomay"}]
    out = clean_extensions([ext("steam", presets=presets, widgets=widgets)])[0]
    assert [p["label"] for p in out["presets"]] == ["Launch"], out["presets"]
    assert [w["type"] for w in out["widgets"]] == ["steam.main", "steam.nomay"], out["widgets"]
    assert out["widgets"][0]["may"] == ["steam.launch"] and "may" not in out["widgets"][1]
    assert out["widgets"][0]["fields"] == [{"key": "a", "choices": [], "kind": "text", "label": "a"}], out["widgets"][0]["fields"]


def test_state_namespace(folder):
    hub = make_hub(folder, {A: [ext("steam")], B: [ext("discord")]})
    hub.ext_state(A, {"steam": {"n": 1}, "steam_friends": [1], "discord": {}, "system": {}, "pc-11112222_discord": 1, "vars": {},
                      "steamy": 1, "steam.x": 1}, False)
    keys = {k for k, v in hub.host.state.items() if v is not None}
    assert keys == {f"pc-{A}_steam", f"pc-{A}_steam_friends"}, keys
    assert hub.log and hub.log[0]["result"] == "dropped"
    hub.ext_state(A, {"steam": {"n": 2}}, True)
    assert hub.host.state[f"pc-{A}_steam_friends"] is None and hub.host.state[f"pc-{A}_steam"] == {"n": 2}, "a full one clears the rest"
    hub.ext_state(A, {"steam_big": "x" * 300_000}, False)
    assert f"pc-{A}_steam_big" not in hub.host.state, "a key over 256 KB is dropped"
    hub.ext_state(A, {"steam": 3}, False)
    assert hub.host.state[f"pc-{A}_steam"] == {"n": 2}, "more than a message a second is dropped"
    hub.ext_times.clear()
    hub.prune_state(A)
    assert hub.host.state[f"pc-{A}_steam"] is None, "cleared when the PC goes offline"
    hub.ext_state(A, {"steam": 1}, False)
    hub.clients[A]["permissions"]["extensions"] = False
    hub.sync_extensions(A)
    assert hub.host.state[f"pc-{A}_steam"] is None, "cleared when the PC stops offering it"
    hub.ext_times.clear()
    hub.ext_state(A, {"steam": 1}, False)
    assert hub.host.state[f"pc-{A}_steam"] is None, "nothing taken without the right"


def test_redact_and_echo(folder):
    hub = make_hub(folder, {A: [ext("steam")]})
    pc = RemotePC(hub.host, hub, A)
    assert pc.redact(f"pc-{A}_steam", {"games": [1]}) == {"games": [1]}
    assert pc.redact(f"pc-{A}", {"online": True, "permissions": {}}) == {"online": True}

    async def run():
        sent = []
        hub.send = lambda cid, message: sent.append((cid, message))
        forward = _Forward(hub, A)
        forward.put_nowait(("state", {f"pc-{A}_steam": 1, f"pc-{B}_steam": 2, "system": 3}))
        forward.flush()
        assert sent == [(A, {"t": "readings", "data": {f"pc-{B}_steam": 2, "system": 3}})], sent

    asyncio.run(run())


def test_two_pcs_and_resolution(folder):
    hub = make_hub(folder, {A: [ext("steam")], B: [ext("steam"), ext("discord")]})
    offers = hub.offers()
    assert offers["steam"]["machines"] == [f"pc:{A}", f"pc:{B}"] and offers["discord"]["machines"] == [f"pc:{B}"], offers
    assert hub.machine_for("steam", f"pc:{B}") == f"pc:{B}" and hub.machine_for("steam", "") is None
    assert hub.machine_for("discord", "") == f"pc:{B}" and hub.machine_for("discord", "server") == f"pc:{B}", "a single offerer needs no edit"
    assert hub.machine_for("discord", f"pc:{A}") is None and hub.machine_for("nothing", "") is None
    assert hub.ext_status("steam", "") == ("no_machine", None)
    assert hub.ext_status("discord", f"pc:{A}") == ("offline", "PC 0a"), "a PC that is off may still offer it"
    hub.sockets[A] = object()
    assert hub.ext_status("discord", f"pc:{A}") == ("not_shared", "PC 0a")
    assert hub.ext_status("steam", f"pc:{A}") is None, "the server ships the bundled steam folder"
    hub.clients[A]["extensions"] = clean_extensions([ext("nocopy", version="v1")])
    assert hub.ext_status("nocopy", f"pc:{A}") == ("install", None)
    assert hub.mirror_message(A)["offers"]["discord"] == [f"pc:{B}"]
    hub.host.deck = {"pages": [], "apis": [{"id": "w", "name": "weather", "url": "https://x/?key=k3y", "headers": "Authorization: t0k"}]}
    hub.clients[A]["grants"] = {"show": True, "edit": False}
    assert "k3y" not in json.dumps(hub.mirror_message(A)) and "t0k" not in json.dumps(hub.mirror_message(A)), "a PC that only shows never gets API keys"
    hub.clients[A]["grants"] = {"show": True, "edit": True}
    assert "t0k" in json.dumps(hub.mirror_message(A)), "an editor PC needs them to edit the requests"
    hub = make_hub(folder, {A: [ext("spotify")]}, running=("spotify",))
    assert hub.offers() == {} and hub.machine_for("spotify", f"pc:{A}") == "server", "the server wins when it runs it"


def test_old_pc(folder):
    async def run():
        hub = make_hub(folder, {A: [ext("steam")]})

        async def nothing(cid):
            pass

        hub._refresh_actions = nothing
        hub._start_forward = lambda cid: None
        await hub._received(A, {"t": "hello", "name": "Old", "permissions": RIGHTS})
        assert hub.clients[A]["extensions"] == [] and hub.offers() == {}, "an old PC offers nothing"
        sent = []
        hub.send = lambda cid, message: sent.append(message)
        hub.sockets[A] = object()
        hub.sync_extensions(A)
        assert sent == [], "and is never asked for state"
        await hub._received(A, {"t": "extensions", "extensions": [ext("steam")]})
        hub.host.deck = {"pages": [{"widgets": [{"type": "steam.main"}]}]}
        hub.sync_extensions(A)
        assert sent == [{"t": "wants", "extensions": ["steam"]}], sent

    asyncio.run(run())


def test_languages(folder):
    from dashhub.core import i18n

    async def run():
        hub = make_hub(folder, {A: [ext("steam")]})

        async def nothing(cid):
            pass
        hub._refresh_actions = nothing
        hub._start_forward = lambda cid: None
        sent, seen = [], []
        hub.send = lambda cid, message: sent.append(message)

        async def handle(cid, data):
            seen.append(i18n.current())
            return {"ok": True}
        hub._handle = handle
        hub.actions_message = lambda cid: seen.append(i18n.current()) or {"t": "actions", "lang": i18n.current()}
        await hub._received(A, {"t": "hello", "name": "PC", "permissions": RIGHTS})
        await hub._answer(A, {"t": "plugins", "id": "1"})
        assert seen == [i18n.own()], "an old PC that names no language gets the server's"
        await hub._received(A, {"t": "hello", "name": "PC", "permissions": RIGHTS, "lang": "fr"})
        await hub._answer(A, {"t": "plugins", "id": "2"})
        assert seen[-1] == "fr" and i18n.current() == i18n.own(), "the PC's requests are answered in its language, and only them"
        await hub._received(A, {"t": "lang", "lang": "de"})
        assert hub.clients[A]["lang"] == "de" and sent[-1] == {"t": "actions", "lang": "de"}, "the server's actions follow the PC's language"
        await hub._received(A, {"t": "lang", "lang": "<b>"})
        assert hub.clients[A]["lang"] is None
        sent.clear()
        hub.send_lang(A)
        hub.send_lang(A)
        assert sent == [{"t": "lang", "lang": i18n.own()}], "the server names its language once"
        hub._drop_forward(A)
        hub.send_lang(A)
        assert len(sent) == 2, "and again to a PC that comes back"

    asyncio.run(run())


def test_call_route(folder):
    png = b"\x89PNG" + b"0" * 100
    file = folder / "cover.png"
    file.write_bytes(png)

    class Shop(Plugin):
        id, name = "shop", "Shop"

        def routes(self):
            async def image(req):
                return web.Response(body=png, content_type="image/png")

            async def big(req):
                return web.Response(body=b"0" * (relay.MAX_BYTES + 1), content_type="image/jpeg")

            async def svg(req):
                return web.Response(body=b"<svg/>", content_type="image/svg+xml")

            async def page(req):
                return web.Response(text="<b>", content_type="text/html")

            async def data(req):
                return web.json_response({"role": req["role"], "commands": req["commands"]})

            async def disk(req):
                return web.FileResponse(file)

            return [("GET", n, f) for n, f in (("image", image), ("big", big), ("svg", svg), ("page", page), ("data", data), ("disk", disk))]

    host = SimpleNamespace(plugins={}, enabled=lambda p: True)
    host.plugins["shop"] = Shop(host, None)

    async def run():
        call = lambda url: relay.call_route(host, None, url, "view", False)  # noqa: E731
        got = await call("/p/shop/image")
        assert got["type"] == "image/png" and base64.b64decode(got["b64"]) == png, got
        assert (await call("/p/shop/disk"))["b64"] == got["b64"]
        assert (await call("/p/shop/big")) == {"status": 413}
        assert (await call("/p/shop/svg")) == {"status": 415} and (await call("/p/shop/page")) == {"status": 415}
        assert (await call("/p/shop/data?x=1")) == {"status": 200, "type": "application/json", "data": {"role": "view", "commands": False}}
        for url in ("/p/shop/none", "/p/shop/../x", "/p/gone/image", "/api/deck"):
            assert (await call(url)) == {"status": 404}, url

    asyncio.run(run())


def test_ext_get(folder):
    hub = make_hub(folder, {A: [ext("steam")]}, deck={"pages": [{"machine": f"pc:{A}", "widgets": [{"type": "steam.main"}]}]})
    asked = []

    async def ask(cid, message, timeout):
        asked.append((cid, message["url"]))
        return {"t": "ext_got", "status": 200, "type": "application/json", "data": [1]}

    hub._ask = ask

    async def run():
        assert (await hub.ext_get("c:1", "steam", "/p/steam/cover")) == {"status": 503}, "nobody online"
        hub.sockets[A] = object()
        assert (await hub.ext_get("c:1", "steam", "/p/steam/../x")) == {"status": 404}
        assert (await hub.ext_get("c:1", "discord", "/p/discord/x")) == {"status": 404}
        assert (await hub.ext_get("c:1", "steam", "/p/steam/cover"))["data"] == [1]
        await hub.ext_get("c:1", "steam", "/p/steam/cover")
        assert asked == [(A, "/p/steam/cover")], "the second answer comes from the cache"
        for n in range(59):
            assert (await hub.ext_get("c:1", "steam", f"/p/steam/cover?n={n}"))["status"] == 200
        assert (await hub.ext_get("c:1", "steam", "/p/steam/cover?n=last")) == {"status": 429}
        assert (await hub.ext_get("c:2", "steam", "/p/steam/cover?n=last"))["status"] == 200, "the limit is per device"
        assert len(hub.ext_cache) <= 64

        async def image(cid, message, timeout):
            return {"status": 200, "type": "image/svg+xml", "b64": "PHN2Zy8+"}

        hub._ask = image
        assert (await hub.ext_get("c:3", "steam", "/p/steam/svg")) == {"status": 415}

    asyncio.run(run())


def test_scopes():
    import importlib.util
    from dashhub.builtin import SESSION_ONLY
    net = set("calendar elgato hue printers github slack trello twitch youtube jellyfin weather homeassistant mail network websites push habits reminders notes rss markets gameservers docker uptimekuma adblock proxmox grafana tailscale plex kodi sonos mqtt wled gitlab forgejo jira linear todoist torrents arr nas remotes osc bthid pet".split())
    root = SERVER.parents[1] / "plugins"
    for folder in sorted(root.iterdir()):
        file = folder / "plugin.py"
        if folder.name.startswith("_") or not file.exists():
            continue
        text = file.read_text(encoding="utf-8")
        want = "network" if folder.name in net else "local"
        has = 'scope = "network"' in text
        assert has == (want == "network"), (folder.name, want)
    assert not net & set(SESSION_ONLY), net & set(SESSION_ONLY)
    assert Plugin.scope == "local"


def main():
    test_reserved_ids()
    test_presets_and_widgets()
    test_scopes()
    with tempfile.TemporaryDirectory(prefix="dashhub-union-") as tmp:
        for test in (test_state_namespace, test_redact_and_echo, test_two_pcs_and_resolution, test_old_pc, test_languages, test_call_route, test_ext_get):
            folder = Path(tmp) / test.__name__
            folder.mkdir()
            test(folder)
    print("Extension union: all checks passed.")


if __name__ == "__main__":
    main()
