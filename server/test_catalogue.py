"""The template catalogue: every page builds, fits the grid, uses real widgets, and the routes apply it."""
import asyncio
import contextlib
import io
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(HERE))

from aiohttp import web  # noqa: E402
from aiohttp.test_utils import make_mocked_request  # noqa: E402

from dashhub import catalogue, deck  # noqa: E402
from dashhub.host import Host  # noqa: E402
from dashhub.routes import onboarding  # noqa: E402

ROOT = HERE.parent
registry = (ROOT / "web/src/core/registry.ts").read_text("utf-8")
core = registry[registry.index("export const CORE_WIDGETS"):registry.index("const translateField")]
CORE = set(re.findall(r'^    type: "([\w.]+)"', core, re.M))
CORE |= set(re.findall(r'registerWidget\("([\w.]+)"', (ROOT / "web/src/widgets/core.tsx").read_text("utf-8")))
assert {"button", "slider", "clock", "rings", "pomodoro", "worldclock"} <= CORE, CORE

with contextlib.redirect_stdout(io.StringIO()):
    host = Host({"disabled": [], "opted": []})
    host.discover()
WIDGETS = {w["type"] for p in host.plugins.values() for w in p.widgets}
en = json.loads((HERE / "dashhub/locales/en.json").read_text("utf-8"))
fr = json.loads((HERE / "dashhub/locales/fr.json").read_text("utf-8"))
KEY = re.compile(r"[a-z]+\.[a-z0-9_]+")


def check_page(page, template):
    seen = set()
    for w in page["widgets"]:
        where = (template, w["type"], w["x"], w["y"])
        assert w["type"] in CORE or w["type"] in WIDGETS, ("unknown widget", where)
        assert 0 <= w["x"] and 0 <= w["y"] and w["w"] > 0 and w["h"] > 0, where
        assert w["x"] + w["w"] <= catalogue.COLS and w["y"] + w["h"] <= catalogue.ROWS, ("outside the page", where)
        cells = {(x, y) for x in range(w["x"], w["x"] + w["w"]) for y in range(w["y"], w["y"] + w["h"])}
        assert not cells & seen, ("overlap", where)
        seen |= cells
        if w.get("control"):
            pid, _, name = w["control"].partition(".")
            assert name in host.plugins[pid].declared("control"), ("unknown control", where, w["control"])
        for action in deck.walk(w.get("actions")):
            pid, _, name = action["do"].partition(".")
            assert name in host.plugins[pid].declared("action"), ("unknown action", where, action["do"])
        for text in (w.get("label"), *(r.get("name") for r in w.get("rules", ())), *(r.get("label") for r in w.get("rules", ()))):
            assert not (isinstance(text, str) and KEY.fullmatch(text)), ("untranslated label", where, text)
        if w["type"].startswith("activity."):
            assert w.get("chart") and w.get("reportPeriod"), ("activity report without its preset", where, w.get("report"))
    assert len(seen) == catalogue.COLS * catalogue.ROWS, ("the page has holes", template, catalogue.COLS * catalogue.ROWS - len(seen))


# Every template, with every shipped extension installed.
ctx = catalogue.Context(host, [{"name": "Steam", "path": "Steam.lnk", "process": "steam.exe"}])
out = catalogue.catalogue(ctx, {"steam", "obs64"})
ids = [t["id"] for t in out["templates"]]
missing = {t.id for t in catalogue.TEMPLATES} - set(ids)
assert len(ids) == len(set(ids)), "every template is offered once"
assert all(not ctx.installed(catalogue.BY_ID[m].primary) for m in missing), ("offered only without its extension", missing)
assert 45 <= len(ids) <= 65, len(ids)
for item in out["templates"]:
    template = catalogue.BY_ID[item["id"]]
    assert item["name"] and item["description"] and item["tags"], item["id"]
    for k in (template.name, template.hint):
        assert k in en and k in fr, ("missing locale key", k)
    check_page(item["page"], item["id"])
    assert item["page"]["name"] == en[template.name] or item["page"]["name"] == fr[template.name]
    assert all(n["installed"] for n in item["needs"]), item["id"]
    assert all(n["id"] not in catalogue.BUILTIN for n in item["needs"]), item["id"]
    assert len({w["id"] for w in item["page"]["widgets"]}) == len(item["page"]["widgets"])
assert out["templates"][0]["page"]["widgets"][0]["id"] != catalogue.catalogue(ctx)["templates"][0]["page"]["widgets"][0]["id"], "fresh IDs"

pages = {t["id"]: t["page"] for t in out["templates"]}
assert pages["screen_time"].get("requires") == "activity" and pages["obs_live"].get("requires") == "obs"
assert "requires" not in pages["focus"], "a page that mixes extensions stays when one of them is turned off"
# Once Spotify is set up, the music slots get its player, which still shows the PC's media while Spotify is idle.
assert "media.player" in {w["type"] for w in pages["focus"]["widgets"]}
tuned = catalogue.Context(host, [])
tuned.ready = tuned.ready | {"spotify"}
spotted = {t["id"]: t["page"] for t in catalogue.catalogue(tuned)["templates"]}
for tid in ("focus", "lyrics", "study", "workbench", "game_hud", "music"):
    check_page(spotted[tid], tid)
    assert "media.player" not in {w["type"] for w in spotted[tid]["widgets"]}, tid
assert [w["type"] for w in spotted["game_hud"]["widgets"]].count("spotify.player") == 2, "the Discord slot falls back to Spotify too"
assert {"spotify.player", "spotify.queue"} <= {w["type"] for w in spotted["music"]["widgets"]}
assert spotted["spotify_library"].get("requires") == "spotify"
home = pages["home"]
assert any(a.get("path") == "Steam.lnk" for w in home["widgets"] for a in w.get("actions", [])), "the home page launches a found app"

for pack in catalogue.PACKS:
    assert pack.name in en and pack.hint in en and pack.name in fr and pack.hint in fr, pack.id
    assert 2 <= len(pack.pages) <= 4, pack.id
    assert len(set(pack.pages) | set(pack.more)) >= 4, pack.id
    assert not set(pack.pages) & set(pack.more), pack.id
    assert all(t in catalogue.BY_ID for t in pack.pages + pack.more), pack.id
assert len(catalogue.PACKS) == 14
assert all(catalogue.tags(t.id) for t in catalogue.TEMPLATES), "every template belongs to a profile"
profiles = {p["id"]: p for p in out["profiles"]}
assert profiles["gamer"]["match"] > 0 and profiles["streamer"]["match"] > 0 and profiles["office"]["match"] == 0

# Without some extensions: a widget whose extension is missing becomes a core widget, the needs say so.
gone = {"calendar", "obs", "discord", "activity"}
partial = catalogue.Context(host, [])
partial.host = type("Partial", (), {"plugins": {k: v for k, v in host.plugins.items() if k not in gone},
                                     "enabled": host.enabled, "state": host.state})()
partial.ready -= gone
lean = catalogue.catalogue(partial)
lean_ids = {t["id"] for t in lean["templates"]}
assert "obs_live" not in lean_ids and "discord_voice" not in lean_ids, "a page built around a missing extension is not offered"
assert all(set(p["pages"]) | set(p["more"]) <= lean_ids for p in lean["profiles"])
for item in lean["templates"]:
    check_page(item["page"], item["id"])
    assert not {w["type"].split(".")[0] for w in item["page"]["widgets"]} & gone, item["id"]
agenda = next(t for t in lean["templates"] if t["id"] == "agenda")
assert {"id": "calendar", "installed": False} == {k: v for k, v in next(n for n in agenda["needs"] if n["id"] == "calendar").items() if k in ("id", "installed")}
assert [w["type"] for w in agenda["page"]["widgets"]][:2] == ["clock", "rings"]
hud = next(t for t in lean["templates"] if t["id"] == "game_hud")
assert {a["do"] for w in hud["page"]["widgets"] for a in w.get("actions", [])} >= {"windows.mic_mute", "windows.mute"}, "the PC keys stand in for Discord"


async def routes():
    app = web.Application()
    app["host"] = host
    app["apps"] = []
    calls = []

    async def turn_on(pid, on):
        calls.append(pid)
        host.opted.add(pid)
        host.disabled.discard(pid)

    def request(body):
        return make_mocked_request("POST", "/api/admin/catalogue/apply", app=app), mock.patch("aiohttp.web_request.BaseRequest.json",
                                                                                            mock.AsyncMock(return_value=body))

    host.set_deck(deck.empty())
    with mock.patch.object(host, "set_enabled", turn_on), mock.patch.object(host, "publish"), mock.patch.object(onboarding.focus, "running_names", return_value=set()):
        listed = json.loads((await onboarding.get_catalogue(make_mocked_request("GET", "/api/admin/catalogue", app=app))).text)
        assert {"profiles", "templates"} <= set(listed) and listed["templates"][0]["needs"] is not None
        before = len(host.deck["pages"])
        req, patch = request({"templates": ["agenda", "focus"], "mode": "add"})
        with patch:
            res = json.loads((await onboarding.apply_catalogue(req)).text)
        assert len(host.deck["pages"]) == before + 2 and res["profile"] is None
        assert calls == ["calendar"] + (["media"] if host.plugins["media"].opt_in else []), calls  # the PC player is opt-in on macOS
        assert host.enabled(host.plugins["calendar"])
        req, patch = request({"templates": ["obs_live", "stream_chat"], "profile": {"pack": "streamer"}, "mode": "build"})
        with patch:
            res = json.loads((await onboarding.apply_catalogue(req)).text)
        assert len(host.deck["pages"]) == before + 2, "build leaves the deck alone"
        assert res["profile"]["name"] == en["core.pack_streamer"] and res["profile"]["pages"] == [p["id"] for p in res["pages"]]
        assert "obs64.exe" in res["profile"]["apps"] and {"obs", "twitch"} <= set(calls)
        req, patch = request({"templates": ["nightstand", "big_clock"], "profile": {"name": "Night", "icon": "moon", "pack": "minimal"}, "mode": "replace"})
        with patch:
            res = json.loads((await onboarding.apply_catalogue(req)).text)
        assert [p["name"] for p in host.deck["pages"]] == [en["core.tpl_nightstand"], en["core.tpl_big_clock"]]
        assert host.deck["defaultProfile"] == host.deck["profiles"][0]["id"] and host.deck["profiles"][0]["name"] == "Night"
        assert host.deck["profiles"][0]["trigger"] == "manual"
        assert (deck.FILE.with_name("deck.backup.json")).exists()
        for bad in ({"templates": []}, {"templates": ["nope"]}, {"templates": ["focus"], "mode": "wipe"}, {"templates": ["focus"], "profile": "x"}):
            req, patch = request(bad)
            with patch:
                try:
                    await onboarding.apply_catalogue(req)
                    raise AssertionError(bad)
                except web.HTTPBadRequest:
                    pass
        # The first catalogue's IDs still work for a fresh start.
        req = make_mocked_request("POST", "/api/admin/starter", app=app)
        with mock.patch("aiohttp.web_request.BaseRequest.json", mock.AsyncMock(return_value={"kind": "template", "template": "code"})):
            res = json.loads((await onboarding.use_starter(req)).text)
        assert len(res["deck"]["pages"]) == 1 and res["deck"]["pages"][0]["name"] == en["core.tpl_github"]
        assert res["deck"]["profiles"][0]["pages"] == [res["deck"]["pages"][0]["id"]]


asyncio.run(routes())
print(f"catalogue: ok ({len(catalogue.TEMPLATES)} templates, {len(catalogue.PACKS)} profiles)")
