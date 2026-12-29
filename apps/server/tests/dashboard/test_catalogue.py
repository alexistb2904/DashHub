import asyncio
import contextlib
import importlib
import io
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from unittest import mock

SERVER = Path(__file__).resolve().parents[2]
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(SERVER))

from aiohttp import web  # noqa: E402
from aiohttp.test_utils import make_mocked_request  # noqa: E402

from dashhub.ai import deck_tools  # noqa: E402
from dashhub.core import i18n  # noqa: E402
from dashhub.dashboard import catalogue, deck, starters, tiles  # noqa: E402
from dashhub.extensions.host import Host  # noqa: E402
from dashhub.routes import onboarding  # noqa: E402

ROOT = SERVER.parents[1]
definitions = (ROOT / "apps/ui/src/widgets/definitions.ts").read_text("utf-8")
core = definitions[definitions.index("export const CORE_WIDGETS"):definitions.index("const translateField")]
CORE = set(re.findall(r'^\t\ttype: "([\w.]+)"', core, re.M))
for name in ("core.tsx", "CustomHtml.tsx"):
    CORE |= set(re.findall(r'registerWidget\("([\w.]+)"', (ROOT / "apps/ui/src/widgets" / name).read_text("utf-8")))
assert {"button", "slider", "clock", "rings", "pomodoro", "worldclock", "stack", "stat"} <= CORE, CORE
ICONS = set(re.findall(r'^\t"?([a-z][a-z0-9-]*)"?:', (ROOT / "apps/ui/src/core/remix.ts").read_text("utf-8"), re.M))

with contextlib.redirect_stdout(io.StringIO()):
    host = Host({"disabled": [], "opted": []})
    host.discover()
WIDGETS = {w["type"]: {f["key"]: f for f in w.get("fields") or ()} for p in host.plugins.values() for w in p.widgets}
# What any tile can carry, whatever its type.
ANY = {"id", "type", "x", "y", "w", "h", "requires", "looks", "showWhen", "giveTo", "bg", "textSize", "textColor", "label", "icon"}
FILLED = {"games.programs": {"apps"}}  # the apps of a dock, until its page is added
en, fr = ({k: v for file in (SERVER / f"dashhub/locales/{lang}.json", *ROOT.glob(f"plugins/*/locales/{lang}.json")) for k, v in json.loads(file.read_text("utf-8")).items()}
          for lang in ("en", "fr"))
assert [d in json.dumps(catalogue.on_air_row()[1]) for d in ("obs.save_replay", "streamlabs.save_replay", "clips.save")] == [True, True, False]
KEY = re.compile(r"[a-z]+\.[a-z0-9_]+")
said = lambda text: KEY.fullmatch(text) is None or (text in en and text in fr)  # a product name is written as it is


def untranslated(node, key=None):
    if isinstance(node, dict):
        return [bad for k, v in node.items() for bad in untranslated(v, k)]
    if isinstance(node, list):
        return [bad for v in node for bad in untranslated(v)]
    return [node] if key in catalogue.SAID and isinstance(node, str) and KEY.fullmatch(node) else []


def check_command(kind, do, args, where):
    pid, _, name = do.partition(".")
    known = host.plugins[pid].declared(kind)
    assert name in known, ("unknown " + kind, where, do)
    meta = known[name][0]
    for path in (meta.get("value"), meta.get("muted"), meta.get("active")) if args is not None else ():
        missing = set(re.findall(r"\{(\w+)", path or "")) - set(args)
        assert not missing, ("state path placeholder not saved on the widget", where, path, missing)


def paths(node):
    for cond in node.get("conds") or [node]:
        yield from paths(cond) if cond.get("conds") else [cond["path"]]


def check_look(w, where):
    """The second jobs, the faces that change with the state and the words of a tile."""
    for icon in (w.get("icon"), *(r.get("icon") for r in w.get("rules") or ())):
        assert not icon or icon in ICONS, ("unknown icon", where, icon)
    for shown in (*(w.get("rules") or ()), *(w.get("looks") or ()), *([w["showWhen"]] if w.get("showWhen") else ())):
        assert not any(path.startswith("activity") for path in paths(shown)), ("that state only reaches this PC", where)
    if fields := WIDGETS.get(w["type"]):
        # An activity report takes its settings from its preset.
        assert w["type"].startswith("activity.") or set(w) <= ANY | set(fields) | FILLED.get(w["type"], set()), ("unknown setting", where, set(w) - ANY - set(fields))
        for name, value in w.items():
            choices = [c[0] if isinstance(c, (list, tuple)) else c for c in fields.get(name, {}).get("choices") or ()]
            assert not choices or isinstance(value, list) or value in choices, ("unknown choice", where, name, value)
    if w["type"] != "button":
        return
    assert not w.get("doubleActions"), ("a double tap delays every single tap", where)
    for action in deck.walk(w.get("actions")):
        assert action["do"].split(".")[-1] not in ("record", "stream") or action.get("mode") == "start", ("only a long press stops a recording or a stream", where)
    if w.get("h") and len(w.get("labels") or ()) > 1:
        assert w["h"] > 2, ("no room for a second line", where)


def check_page(page, template):
    seen = set()
    for w in page["widgets"]:
        where = (template, w["type"], w["x"], w["y"])
        assert 0 <= w["x"] and 0 <= w["y"] and w["w"] > 0 and w["h"] > 0, where
        assert w["x"] + w["w"] <= catalogue.COLS and w["y"] + w["h"] <= catalogue.ROWS, ("outside the page", where)
        cells = {(x, y) for x in range(w["x"], w["x"] + w["w"]) for y in range(w["y"], w["y"] + w["h"])}
        assert not cells & seen, ("overlap", where)
        seen |= cells
    for w in tiles.of(page):
        where = (template, w["type"], w.get("x"), w.get("y"))
        assert w["type"] in CORE or w["type"] in WIDGETS, ("unknown widget", where)
        assert not (bad := untranslated(w)), ("untranslated text", where, bad)
        check_look(w, where)
        slider = deck.hold_slider(w)
        if w.get("control"):
            check_command("control", w["control"], w, where)
        if slider:
            # The widget of a player gives the level itself, so no path is needed there.
            check_command("control", slider["control"], slider if w["type"] == "button" else None, where)
        for gesture in catalogue.GESTURES:
            for action in w.get(gesture) or ():
                check_command("action", action["do"], action, where)
            for action in deck.walk(w.get(gesture)):
                check_command("action", action["do"], None, where)
        if w["type"].startswith("activity."):
            assert w.get("chart") and w.get("reportPeriod"), ("activity report without its preset", where, w.get("report"))
    assert len(seen) == catalogue.COLS * catalogue.ROWS, ("the page has holes", template, catalogue.COLS * catalogue.ROWS - len(seen))


host.state["elgato"] = {"names": {"off": "Old", "key": "Key Light"}, "brightness": {"off": None, "key": 0.4}, "on": {"off": False, "key": True}}
ctx = catalogue.Context(host, [{"name": "Steam", "path": "Steam.lnk", "process": "steam.exe"}])
out = catalogue.catalogue(ctx, {"steam", "obs64"})
ids = [t["id"] for t in out["templates"]]
missing = {t.id for t in catalogue.TEMPLATES} - set(ids)
assert len(ids) == len(set(ids)), "every template is offered once"
assert all(m == "mixer" or not ctx.installed(catalogue.BY_ID[m].primary) for m in missing), ("offered only without its extension", missing)
assert "mixer" in missing, "no Sonar, no page of Sonar faders"
# macOS has no Sonar extension at all.
host.state["sonar"] = {"monitoring": {"master": {"vol": 0.5}}}
assert ("mixer" in {t["id"] for t in catalogue.catalogue(ctx)["templates"]}) == ("sonar" in host.plugins)
del host.state["sonar"]
assert len(catalogue.TEMPLATES) == 130 and len(ids) == 130 - len(missing), len(ids)
for item in out["templates"]:
    template = catalogue.BY_ID[item["id"]]
    assert item["name"] and item["description"] and item["tags"], item["id"]
    for k in (template.name, template.hint):
        assert said(k), ("missing locale key", k)
    check_page(item["page"], item["id"])
    assert item["page"]["name"] in (en.get(template.name, template.name), fr.get(template.name, template.name))
    assert all(n["installed"] for n in item["needs"]), item["id"]
    assert all(n["id"] not in catalogue.BUILTIN for n in item["needs"]), item["id"]
    assert len({w["id"] for w in item["page"]["widgets"]}) == len(item["page"]["widgets"])
assert out["templates"][0]["page"]["widgets"][0]["id"] != catalogue.catalogue(ctx)["templates"][0]["page"]["widgets"][0]["id"], "fresh IDs"

pages = {t["id"]: t["page"] for t in out["templates"]}
assert pages["screen_time"].get("requires") == "activity" and pages["obs_live"].get("requires") == "obs"
assert "requires" not in pages["focus"], "a page that mixes extensions stays when one of them is turned off"
assert "media.player" in {w["type"] for w in pages["focus"]["widgets"]}
assert [w.get("control") for w in pages["lights"]["widgets"][:2]] == ["brightness.level", "windows.volume"], "no lamp: the screens, and never the same slider twice"
lit = catalogue.Context(host, [])
lit.ready = lit.ready | {"elgato"}
elgato = [w for w in catalogue.build(catalogue.BY_ID["lights"], lit)[0]["widgets"] if (w.get("control") or w.get("actions", [{}])[0].get("do", "")).startswith("elgato.")]
assert len(elgato) == 3 and all((w.get("light") or w["actions"][0].get("light")) == "key" for w in elgato), "aimed at the light that answers"
assert "light" not in catalogue.BY_ID["lights"].slots[3][1][5]["actions"][0], "the template itself stays untouched"
tuned = catalogue.Context(host, [])
tuned.ready = tuned.ready | {"spotify"}
spotted = {t["id"]: t["page"] for t in catalogue.catalogue(tuned)["templates"]}
for tid in ("focus", "lyrics", "study", "workbench", "racing", "music"):
    check_page(spotted[tid], tid)
    kinds = {w["type"] for w in tiles.of(spotted[tid])}
    assert "media.player" not in kinds and "spotify.player" in kinds, tid
assert {"spotify.player", "spotify.queue"} <= {w["type"] for w in spotted["music"]["widgets"]}
assert spotted["spotify_library"].get("requires") == "spotify"
home = pages["home"]
assert any(a.get("path") == "Steam.lnk" for w in home["widgets"] for a in w.get("actions", [])), "the home page launches a found app"

PC = [{"name": n, "path": f"{n}.lnk", "process": f"{n}.exe"} for n in ("Zed", "charmap", "Notion", "Steam", "Steam (safe mode)", "Slack")]
PC.append({"name": "Zap", "path": "zap.lnk", "process": "Zed.exe"})
PC[4]["process"] = "Steam.exe"
offer = starters.programs(PC, {"slack"})
assert [p["name"] for p in offer] == ["Slack", "Steam", "Notion", "Zed", "charmap"], "known programs first, those that run before the others, each one once"
assert [p["known"] for p in offer] == [True] * 4 + [False] and offer[0]["plugin"] == "slack"
for count in range(6):
    mine = catalogue.Context(host, PC, [p["path"] for p in offer[:count]] or ["gone.lnk"])
    for tid in ("my_apps", "calm_home", "calm_focus"):
        check_page(catalogue.build(catalogue.BY_ID[tid], mine)[0], (tid, count))
opened = [a["path"] for w in catalogue.build(catalogue.BY_ID["my_apps"], catalogue.Context(host, PC, ["charmap.lnk", "Zed.lnk"]))[0]["widgets"] for a in w.get("actions", [])]
assert opened == ["charmap.lnk", "Zed.lnk"], "only what was picked, in that order"
mac = [{"name": n, "path": f"/Applications/{n}.app", "process": p, "exe": f"/Applications/{n}.app"}
       for n, p in (("Automator", "com.apple.automator"), ("Spotify", "com.spotify.client"), ("Discord", "com.hnc.discord"), ("Google Chrome", "com.google.chrome"))]
assert [(a["name"], a["known"]) for a in starters.programs(mac)] == [("Spotify", True), ("Discord", True), ("Google Chrome", True), ("Automator", False)]
assert any(w["type"] == "games.programs" for w in catalogue.build(catalogue.BY_ID["calm_home"], catalogue.Context(host, mac, []))[0]["widgets"]), "the dock of a Mac"
docks = [w for w in catalogue.build(catalogue.BY_ID["calm_home"], catalogue.Context(host, PC, ["charmap.lnk", "Zed.lnk", "Slack.lnk"]))[0]["widgets"] if w["type"] == "games.programs"]
assert [[a["path"] for a in w["apps"]] for w in docks] == [["charmap.lnk", "Zed.lnk", "Slack.lnk"]] and docks[0]["layout"] == "dock"
many = [{"name": f"App {n}", "path": f"{n}.lnk", "process": f"app{n}.exe"} for n in range(14)]
for count in (1, 4, 5, 8, 9, 11, 12, 14):
    check_page(catalogue.build(catalogue.BY_ID["my_apps"], catalogue.Context(host, many, [a["path"] for a in many[:count]]))[0], ("my_apps", count))
assert "my_apps" not in catalogue.first_pages(catalogue.PACK_BY_ID["calm"], mine), "the simple profile has its own page of apps"
assert catalogue.first_pages(catalogue.PACK_BY_ID["gamer"], mine)[-1] == "my_apps" and "my_apps" not in catalogue.first_pages(catalogue.PACK_BY_ID["figma"], mine)
for pack in catalogue.PACKS:
    if pack.minimal:
        assert all(len(pages[t]["widgets"]) <= 7 for t in pack.pages if t in pages), (pack.id, "a simple profile stays simple")
    assert said(pack.name) and said(pack.hint), pack.id
    assert 2 <= len(pack.pages) <= 6, pack.id
    assert len(set(pack.pages) | set(pack.more)) >= 4, pack.id
    assert not set(pack.pages) & set(pack.more), pack.id
    assert all(t in catalogue.BY_ID for t in pack.pages + pack.more), pack.id
templates_ts = (ROOT / "apps/ui/src/editor/automations/templates.ts").read_text("utf-8")
known = set(re.findall(r'\b(?:automation|sequence)\("(\w+)"', templates_ts))
assert all(set(p.autos) <= known for p in catalogue.PACKS), [set(p.autos) - known for p in catalogue.PACKS if set(p.autos) - known]
programs = {p.id: p for p in catalogue.PACKS if p.program}
assert len(catalogue.PACKS) == 41 and len(programs) == 16
assert len({app for p in programs.values() for app in p.apps}) == sum(len(p.apps) for p in programs.values()), "a program belongs to one profile"
for pack in programs.values():
    assert pack.switch and 0 < len(pack.apps) <= 20, ("deck.py keeps 20 programs per profile", pack.id)
    assert all(app == app.lower() for app in pack.apps), pack.id
assert all(catalogue.tags(t.id) for t in catalogue.TEMPLATES), "every template belongs to a profile"
profiles = {p["id"]: p for p in out["profiles"]}
assert profiles["gamer"]["match"] > 0 and profiles["streamer"]["match"] > 0 and profiles["office"]["match"] == 0

assert profiles["figma"]["description"] == en["core.tpl_figma_hint"] and profiles["figma"]["program"]
assert profiles["figma"]["opens"] == {"text": en["core.pack_program_hint"], "names": ["Figma"]} and profiles["streamer"]["opens"]["names"] == ["OBS", "Streamlabs"]
assert profiles["gamer"]["opens"] == {"text": en["core.pack_gamer_opens"], "names": []}
assert all(bool(p.opens) == (p.switch or bool(p.extra)) and said(p.opens or p.hint) for p in catalogue.PACKS), "a profile that switches by itself says so"
ranked = {p["id"]: p["match"] for p in catalogue.catalogue(ctx, {"steam"})["profiles"]}
assert ranked["gamer"] >= max(ranked.values()), "a program found on the PC puts its profile first"
assert "program" not in profiles["gamer"]
assert {p["id"] for p in catalogue.catalogue(ctx, {"code", "photoshop"})["profiles"] if p["match"] and p.get("program")} == {"vscode", "photoshop"}

# input.py of Windows only knows these keys. A digit is out too: it moves with the keyboard layout, a letter follows it.
SENDABLE = {"ctrl", "alt", "shift", "space", "enter", "esc", "insert", "delete", "tab", "up", "down", "left", "right", "home", "end", "pageup", "pagedown",
            *"abcdefghijklmnopqrstuvwxyz", *(f"f{n}" for n in range(1, 13)), *(f"numpad{n}" for n in range(10))}
MAKES = {"win32": {"win"}, "darwin": {"cmd"}, "linux": set()}


def drawn(slot):
    if slot[0] == "opt":
        yield from (*drawn(slot[1]), *drawn(slot[2]))
    else:
        yield slot
        for child in slot[5].get("children", ()):
            yield from drawn(child)


def sent(actions):
    return [a["keys"] for a in actions if a["do"] == "keyboard.hotkey"]


for system in ("win32", "linux", "darwin"):
    with mock.patch.object(sys, "platform", system):
        fresh = importlib.reload(catalogue)
        combos = [(t.id, keys) for t in fresh.TEMPLATES for top in t.slots for s in drawn(top) for held in ("actions", "holdActions") for keys in sent(deck.walk(s[5].get(held)))]
        assert len(combos) > 200, (system, len(combos))
        for tid, combo in combos:
            assert set(combo.split("+")) <= SENDABLE | MAKES[system], (system, tid, combo)
        for t in fresh.TEMPLATES:
            used = [keys for s in t.slots if s[0] == "button" for held in ("actions", "holdActions") for keys in sent(s[5].get(held) or ())]
            assert len(used) == len(set(used)), ("two keys of a page send the same shortcut", system, t.id)
        strange = fresh.Context(host, [])
        strange.ready = strange.ready | set(host.plugins)
        for t in fresh.TEMPLATES:
            if not t.primary or strange.installed(t.primary):
                check_page(fresh.build(t, strange)[0], (system, t.id))
importlib.reload(catalogue)
render = next(s for s in catalogue.BY_ID["blender"].slots if s[5].get("label") == "core.sc_hold_to_render")
assert render[5]["holdActions"] and not render[5]["actions"], "a render only starts on a long press"

asked = []
once = catalogue.Context(host, [])
with mock.patch.object(type(host.plugins["github"]), "missing_settings", lambda self: asked.append(self.id) or []):
    catalogue.catalogue(once)
assert asked == ["github"], "an extension is asked for its settings once, not once per page"

c = catalogue


def made(*slots, ready=(), name="simracing.session_hotlap"):
    fresh = c.Context(host, [])
    fresh.ready = fresh.ready | set(ready)
    page, needs = c.build(c.Template("made", name, "", "grid", slots), fresh)
    return page, [n["id"] for n in needs]


page, needs = made(
    c.discord_mic(0, 0, 4, 4), c.discord_deafen(4, 0, 4, 4), c.rec_key(8, 0, 4, 4), c.live_key(12, 0, 4, 4),
    c.held(c.press(0, 4, 4, 3, "core.sc_deselect", "undo", "ctrl+z"), c.hot("ctrl+y"), hint="core.hold_to_stop"), c.clip_key(4, 4, 4, 3), c.screenshot(8, 4, 4, 3),
    c.tile("simracing.fuel", 12, 4, 4, 3, looks=[c.look("simracing.fuel", c.when("simracing_fuel.laps", "<", 2), bg=c.RED)]),
    c.tile("notes.list", 0, 7, 8, 3, list="core.sc_deselect"), c.app_mixer(8, 7, 8, 3), ready=("discord", "obs"))
check_page(page, "made")
assert page["name"] == en["simracing.session_hotlap"], "a page can wear the words of an extension"
mics, deafens, rec, live, undo, clip, shot, fuel, notes, _ = page["widgets"]
(mic, pc_mic), (deafen, pc_sound) = mics["children"], deafens["children"]
assert mic["showWhen"] == {"path": "discord.status", "op": "==", "value": "ready"} and "showWhen" not in pc_mic, "the key of the PC takes over while Discord is closed"
assert pc_mic["actions"][0]["do"] == "windows.mic_mute" and pc_sound["actions"][0]["do"] == "windows.mute" and pc_mic["textSize"] == "l"
assert mic["holdSlider"]["control"] == "discord.input" and [r["name"] for r in mic["rules"]] == ["Deafened", "Mic muted"] and mic["requires"] == "discord"
assert rec["actions"][0]["branches"][0]["then"] == [] and rec["actions"][0]["else"][0]["mode"] == "start", "a tap while it runs does nothing"
assert live["confirm"] == "tap" and live["rules"][0]["confirm"] == "none"
assert rec["holdActions"][0]["mode"] == "stop", "only a long press stops a recording"
assert rec["rules"][0]["label"] == en["core.hold_to_stop"] and rec["rules"][0]["label2"] == "{obs_time.record}"
assert deafen["textSize"] == "l" and "textSize" not in undo, "larger words on a large key, unless a second line needs the room"
assert [x["text"] for x in undo["labels"]] == [undo["label"], en["core.hold_to_stop"]] and undo["holdActions"][0]["keys"].endswith("+y")
assert clip["requires"] == "obs" and "obs" in needs and "discord" not in needs, "actions inside a condition count too"
assert fuel["looks"][0]["name"] == en["simracing.fuel"] and notes["list"] == undo["label"]
spare = made(c.discord_mic(0, 0, 4, 4), c.discord_deafen(4, 0, 4, 4), c.clip_key(8, 0, 4, 4))[0]["widgets"]
assert [[k["actions"][0]["do"] for k in w["children"]] for w in spare[:2]] == [["discord.mute", "windows.mic_mute"], ["discord.deafen", "windows.mute"]]
assert "requires" not in spare[2], "Discord turned on later still gets its keys"

kids = c.stack(0, 0, 8, 5, c.kid("github.prs", c.when("github.to_review")), c.kid("nope.gone"), c.kid("weather.days", looks=[c.look("core.sc_deselect", bg=c.RED)]))
page, needs = made(kids, c.stack(8, 0, 8, 5, c.kid("nope.gone")))
pile, stand_in = page["widgets"]
assert [w["type"] for w in pile["children"]] == ["github.prs", "weather.days"] and stand_in["type"] == "clock", "a stack nothing can draw is replaced"
assert len({w["id"] for w in tiles.of(page)}) == 4 and pile["children"][0]["requires"] == "github" and pile["children"][0]["showWhen"]["path"] == "github.to_review"
assert needs == ["weather"], "the other widgets of a stack wait for their extension"
assert not untranslated(page) and kids[5]["children"][2][5]["looks"][0]["name"] == "core.sc_deselect", "the template itself stays untouched"
assert made(c.stack(0, 0, 8, 5, c.kid("simracing.map"), c.kid("simracing.laps")))[0]["requires"] == "simracing"

home, spot = host.plugins["homeassistant"], lambda kind, x, **p: c.opt(c.tile(kind, x, 0, 4, 4, **p), c.tile("clock", x, 0, 4, 4))
rooms = [spot("homeassistant.room", x) for x in (0, 4, 8)]
assert [w["type"] for w in made(*rooms, ready=("homeassistant",))[0]["widgets"]] == ["clock"] * 3, "no room known, no empty card"
thing = lambda state="on", **more: {"state": state, "attributes": more}
home.raw = {"camera.off": thing("unavailable"), "image.map": thing(), "camera.door": thing(), "media_player.speaker": thing(), "media_player.tv": thing(device_class="tv"),
            "climate.hidden": thing()}
home.registry = {"climate.hidden": {"hb": True}}
home.by_area = {"hall": ["light.a"], "lounge": ["light.b", "media_player.tv"]}
host.state["habits"] = {"list": [{"id": "walk"}]}
host.state["hue"] = {"names": {"lamp": "Lamp"}, "on": {"lamp": True}, "brightness": {"lamp": 0.5}}
aimed = lambda *slots: made(*slots, ready=("homeassistant", "habits", "hue"))[0]["widgets"]
assert [w.get("area") for w in aimed(*rooms)] == ["lounge", "hall", None], "a different room each, the fullest first"
assert [w.get("habit") for w in aimed(spot("habits.habit", 0), spot("habits.habit", 4))] == ["walk", None]
assert [w.get("entity") for w in aimed(spot("homeassistant.camera", 0), spot("homeassistant.remote", 4), spot("homeassistant.player", 8), spot("homeassistant.thermostat", 12))] == [
    "camera.door", "media_player.tv", "media_player.tv", None], "never a hidden device"
assert aimed(spot("homeassistant.camera", 0, entity="image.map"))[0]["entity"] == "image.map"
lamp = aimed(c.held(c.screenshot(0, 0, 4, 4), {"do": "hue.light"}), c.stack(4, 0, 4, 4, c.kid("homeassistant.room")))
assert lamp[0]["holdActions"][0]["light"] == "lamp" and lamp[1]["children"][0]["area"] == "lounge", "holds and stacks are aimed too"
white = aimed(c.slider(0, 0, 4, 4, "hue.brightness", "hue.brightness", "sun"), c.button(4, 0, 4, 4, "core.sc_deselect", "sun", {"do": "hue.white", "kelvin": 3000}))
assert white[1]["actions"][0] == {"do": "hue.white", "kelvin": 3000, "light": "lamp"}, "an action that lists no light takes the one of the page"
assert [w["type"] for w in made(c.opt(c.tile("stat", 0, 0, 4, 3, path="twitch.viewers"), c.tile("clock", 0, 0, 4, 3)))[0]["widgets"]] == ["clock"], "a number belongs to an extension too"
dark = c.opt(c.key(0, 0, 4, 4, "hue.light", "core.brightness", "sun"), c.pc_mute(0, 0, 4, 4))
assert aimed(dark)[0]["actions"][0]["light"] == "lamp"
host.state["hue"] = {}
assert aimed(dark)[0]["actions"][0]["do"] == "windows.mute", "no light known, the other key"
del host.state["habits"], host.state["hue"], home.raw, home.registry, home.by_area

kuma = host.plugins["uptimekuma"]
host.opted.add("uptimekuma")
assert host.enabled(kuma) and "uptimekuma" not in starters.available(host), "an extension without its required settings is not ready"
slot = c.opt(c.tile("uptimekuma.status", 0, 0, 4, 4), c.tile("clock", 0, 0, 4, 4))
assert made(slot)[0]["widgets"][0]["type"] == "clock"
kuma.config = {"url": "http://status", "slug": "home"}
assert "uptimekuma" in starters.available(host) and made(slot)[0]["widgets"][0]["type"] == "uptimekuma.status"
kuma.config = {}
host.opted.discard("uptimekuma")

assert all(c.current(old) in c.BY_ID for old in c.ALIASES) and c.current("home") == "home" and c.current("code") == "github"
MERGED = {"call": "discord_voice", "week": "agenda", "pc_health": "performance", "alerts": "stream_stats", "record_standby": "capture", "github_inbox": "github", "low_light": "wind_down"}
assert {old: c.current(old) for old in MERGED} == MERGED and not set(MERGED) & set(c.BY_ID), "a page merged into another one keeps its id"
assert c.offered(c.Template("x", "x", "", "x", primary="obs"), ctx) and not c.offered(c.Template("x", "x", "", "x", primary="nope"), ctx)

while_playing = {"trigger": "state", "when": {"join": "and", "conds": [c.when("games.playing")]}, "hold": 30}
for extra, keeps in ((while_playing, while_playing), ({"trigger": "hours", "from": "21:00", "to": "07:00"}, {"trigger": "hours", "from": "21:00", "to": "07:00"})):
    pack = c.Pack("x", "x", "x", "x", (), (), extra=extra)
    own = c.profile("Night", None, ["p"], pack)
    cfg = {**deck.empty(), "pages": [{**deck.page("x", "x"), "id": "p"}], "profiles": [own]}
    deck.clean(cfg)
    assert keeps.items() <= cfg["profiles"][0].items(), cfg["profiles"][0]
    assert own.get("when") is not extra.get("when") or "when" not in extra, "two profiles never share their conditions"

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
assert {a["do"] for w in tiles.of(hud["page"]) for a in w.get("actions", [])} >= {"windows.mic_mute", "windows.capture"}, "the PC keys stand in for Discord"
for item in (*out["templates"], *lean["templates"]):
    # What a screen shows with nothing connected.
    keys = [w["label"] for top in item["page"]["widgets"] for w in (top.get("children") or [top])[-1:] if w["type"] == "button"]
    assert len(keys) == len(set(keys)), ("two keys do the same thing", item["id"], keys)

homes = catalogue.Context(host, [])
smart = catalogue.PACK_BY_ID["smart_home"]
assert catalogue.first_pages(smart, homes) == list(smart.pages)
homes.ready = homes.ready | {"googlehome", "wled"}
assert catalogue.first_pages(smart, homes) == ["google_home", "lights", "led_strips"], "a smart home starts with the pages of what is connected"
assert catalogue.watched(catalogue.PACK_BY_ID["calls"]) == ["meetings"] and catalogue.watched(catalogue.PACK_BY_ID["gamer"]) == ["games"]
mention = next(w for w in pages["mod_desk"]["widgets"] if w["type"] == "button")["actions"]
assert [a["do"] for a in mention] == ["windows.window_focus"] and mention[0]["then"][0]["do"] == "keyboard.hotkey", "a key for Discord never reaches another window"
with i18n.using("de"):
    assert "design" not in catalogue.build(catalogue.BY_ID["wind_down"], ctx)[0]["widgets"][0], "no hour in words in German"
with i18n.using("fr"):
    assert catalogue.build(catalogue.BY_ID["wind_down"], ctx)[0]["widgets"][0]["design"] == "words"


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
        req, patch = request({"templates": ["github", "focus"], "mode": "add"})
        with patch:
            res = json.loads((await onboarding.apply_catalogue(req)).text)
        assert len(host.deck["pages"]) == before + 2 and res["profile"] is None
        assert calls == ["github"] + (["media"] if host.plugins["media"].opt_in else []), calls  # the PC player is opt-in on macOS
        assert host.enabled(host.plugins["github"])
        req, patch = request({"templates": ["obs_live", "stream_chat"], "profile": {"pack": "streamer"}, "mode": "build"})
        with patch:
            res = json.loads((await onboarding.apply_catalogue(req)).text)
        assert len(host.deck["pages"]) == before + 2, "build leaves the deck alone"
        req, patch = request({"templates": ["code", "github"], "mode": "build"})
        with patch:
            merged = json.loads((await onboarding.apply_catalogue(req)).text)
        assert [p["name"] for p in merged["pages"]] == [en["core.tpl_github"]], "an old id is the page it became, once"
        assert res["profile"]["name"] == en["core.pack_streamer"] and res["profile"]["pages"] == [p["id"] for p in res["pages"]]
        assert "obs64.exe" in res["profile"]["apps"] and {"obs", "twitch"} <= set(calls)
        req, patch = request({"templates": ["nightstand", "big_clock"], "profile": {"name": "Night", "icon": "moon", "pack": "minimal"}, "mode": "replace"})
        with patch:
            res = json.loads((await onboarding.apply_catalogue(req)).text)
        assert [p["name"] for p in host.deck["pages"]] == [en["core.tpl_nightstand"], en["core.tpl_big_clock"]]
        assert host.deck["defaultProfile"] == host.deck["profiles"][0]["id"] and host.deck["profiles"][0]["name"] == "Night"
        assert [host.deck["profiles"][0][k] for k in ("trigger", "from", "to")] == ["hours", "21:00", "07:00"]
        assert (deck.FILE.with_name("deck.backup.json")).exists()
        owner = deck.saved_backup()
        # What the setup adds after the pages: an automation, its profile and the theme.
        added = json.loads(json.dumps(host.deck))
        added["automations"] = [{"id": "low", "name": "Low", "trigger": {"kind": "start"}, "actions": []}]
        added["profiles"][0]["automations"] = ["low"]
        added["theme"] = {"accent": "#0a84ff"}
        host.set_deck(added)
        for templates, kept in ((["big_clock"], True), (["nightstand"], False)):
            req, patch = request({"templates": templates, "profile": {"name": "Again"}, "mode": "replace"})
            with patch:
                res = json.loads((await onboarding.apply_catalogue(req)).text)
            assert res["rev"] == deck.revision(host.deck)
            assert (deck.saved_backup() == owner) is kept, "a second build keeps the owner's copy, an edited page is a new copy"
            host.deck["pages"][0]["name"] = "Mine"
        for bar, theme in (("swipe", {}), (None, {"bar": "show"})):
            host.set_deck({**deck.empty(), "theme": {"accent": "#86393f", **theme}})
            req, patch = request({"templates": [], "packs": ["calm", "gamer"], "mode": "replace"})
            with patch:
                await onboarding.apply_catalogue(req)
            made = {g["name"]: g.get("bar") for g in host.deck["profiles"]}
            assert made == {en["core.pack_calm"]: bar, en["core.pack_gamer"]: None}, "a simple profile hides the bar, unless the owner chose"
        for bad in ({"templates": []}, {"templates": ["nope"]}, {"templates": ["focus"], "mode": "wipe"}, {"templates": ["focus"], "profile": "x"}):
            req, patch = request(bad)
            with patch:
                try:
                    await onboarding.apply_catalogue(req)
                    raise AssertionError(bad)
                except web.HTTPBadRequest:
                    pass
        req = make_mocked_request("POST", "/api/admin/starter", app=app)
        with mock.patch("aiohttp.web_request.BaseRequest.json", mock.AsyncMock(return_value={"kind": "template", "template": "code"})):
            res = json.loads((await onboarding.use_starter(req)).text)
        assert len(res["deck"]["pages"]) == 1 and res["deck"]["pages"][0]["name"] == en["core.tpl_github"]
        assert res["deck"]["profiles"][0]["pages"] == [res["deck"]["pages"][0]["id"]]


async def examples():
    """The pages an AI learns from: what it reads there, it can send back as it is."""
    assert set(deck_tools.CORE) == CORE - {"dial", "system.stats"}, set(deck_tools.CORE) ^ CORE
    host.set_deck(deck.empty())
    tools = deck_tools.DeckTools()
    tools.host, tools.undone, tools.saved, tools.notify, tools._level = host, [], None, mock.AsyncMock(), lambda: 2
    listed = await tools.tool_get_examples()
    assert len(listed) > 100 and "mixer" not in listed and listed["focus"] == en["core.tpl_focus"]
    found = await tools.tool_get_examples(search="lyrics zzz")
    assert found["lyrics"].startswith(en["core.tpl_lyrics"] + ": ") and len(found) < 20 and await tools.tool_get_examples(search="zzz") == listed
    host.actions, host.controls = ({f"{p.id}.{name}": meta for p in host.plugins.values() for name, meta in p.declared(kind).items()} for kind in ("action", "control"))
    ready = catalogue.Context(host, [])
    ready.ready = ready.ready | set(host.plugins)
    for template in catalogue.TEMPLATES:
        if template.primary and template.primary not in host.plugins:
            continue  # SteelSeries Sonar does not load on a Mac
        page = catalogue.build(template, ready)[0]
        for widget in page["widgets"]:
            tools._checked({k: v for k, v in widget.items() if k != "id"}, {w["type"]: (1, 1) for w in tiles.of(page)}, {})
    for tid in listed:
        page = await tools.tool_get_examples(id=tid)
        assert page["widgets"] and not any({"id", "requires", "apps"} & set(w) for w in tiles.of(page)), tid
        host.set_deck({**deck.empty(), "pages": [{"id": "p", "name": "P", "icon": "grid", "cols": catalogue.COLS // 2, "rows": catalogue.ROWS // 2, "widgets": []}]})
        if not page["extensions_to_turn_on"]:
            await tools.tool_add_widgets("P", page["widgets"])
    try:
        await tools.tool_get_examples(id="nope")
        raise AssertionError("an unknown example")
    except LookupError:
        pass


asyncio.run(routes())
asyncio.run(examples())
print(f"catalogue: ok ({len(catalogue.TEMPLATES)} templates, {len(catalogue.PACKS)} profiles)")
