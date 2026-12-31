import asyncio
import os
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

SERVER = Path(__file__).resolve().parents[2]
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(SERVER))

from dashhub.automation.automations import Automations  # noqa: E402
from dashhub.core.paths import PLUGINS  # noqa: E402
from dashhub.extensions import usage as usage_module  # noqa: E402
from dashhub.extensions.usage import Usage  # noqa: E402


def plugin(pid, on_demand=True, reads=None, wanted=False, folder=PLUGINS):
    return SimpleNamespace(id=pid, on_demand=on_demand, reads=reads, builtin=folder is None, folder=folder / pid if folder else None,
                           wanted=lambda: wanted)


def widget(kind, **props):
    return {"id": kind, "type": kind, **props}


def host_with(cfg, *plugins):
    kicked = []
    host = SimpleNamespace(deck=cfg, plugins={p.id: p for p in plugins}, clients=set(), enabled=lambda p: True,
                           kick=lambda pid=None: kicked.append(pid))
    host.kicked = kicked
    return host


def deck(*widgets, automations=(), sequences=(), profiles=()):
    return {"pages": [{"widgets": list(widgets)}], "automations": list(automations), "sequences": list(sequences), "profiles": list(profiles)}


def used_by(cfg, *extra):
    host = host_with(cfg, plugin("system"), plugin("media"), plugin("sonar"), plugin("spotify"), plugin("obs", on_demand=False), *extra)
    watcher = Usage(host)
    watcher.refresh()
    return watcher, host


watcher, _ = used_by(deck(widget("media.player"), widget("text", text="{spotify.title} now")))
assert watcher.used == {"media", "spotify"} and not watcher.everything
assert watcher.words >= {"media", "spotify", "title"}

watcher, _ = used_by(deck(widget("gauge", path="system.cpu")))
assert watcher.used == {"system"}

watcher, _ = used_by(deck(automations=[{"id": "a", "trigger": {"kind": "when", "conds": [{"path": "media.playing", "op": "true"}]}, "actions": []}]))
assert watcher.used == {"media"}

watcher, _ = used_by(deck(automations=[{"id": "a", "trigger": {"kind": "time"}, "actions": [{"do": "flow.if", "path": "system.cpu", "op": ">", "value": 9,
                                                                                              "then": [{"do": "sonar.mute"}], "else": []}]}]))
assert watcher.used == {"system", "sonar"}

watcher, _ = used_by(deck(sequences=[{"id": "s", "name": "S", "actions": [{"do": "flow.repeat", "actions": [{"do": "spotify.next"}]}]}]))
assert watcher.used == {"spotify"}

watcher, _ = used_by(deck(widget("button", rules=[{"conds": [{"path": "media.title", "op": "contains", "value": "x"}]}])))
assert watcher.used == {"media"}

watcher, _ = used_by(deck(widget("button", actions=[{"do": "flow.set"}]), profiles=[{"id": "p", "apps": ["game.exe"]}]))
assert watcher.used == {"system"}, "profiles follow the foreground window, which the system extension reports"

watcher, _ = used_by(deck(widget("rings")))
assert watcher.used >= {"system"} and watcher.reads("system", "gpu_temp") and not watcher.reads("sonar", "volume")

watcher, _ = used_by(deck(widget("button", actions=[{"do": "flow.set"}])))
assert watcher.used == set() and not watcher.reads("system", "gpu_temp") and not watcher.reads("system", "gpu_temp", strict=True)
host = host_with(deck(widget("gauge", path="system.gpu_temp")), plugin("system"))
watcher = Usage(host)
watcher.refresh()
assert watcher.reads("system", "gpu_temp", strict=True)
assert Usage(host).reads("system", "gpu_temp", strict=True), "nothing is known before the first refresh, so everything is read"
bridge = plugin("bridge", reads=("system",), wanted=True)
bridge.watching = lambda: ["system", "gpu_temp"]
watcher, _ = used_by(deck(), bridge)
assert watcher.used == {"bridge", "system"} and watcher.reads("system", "gpu_temp", strict=True), "what an extension sends elsewhere stays computed"
idle = plugin("bridge", reads=("system",))
idle.watching = lambda: ["system", "gpu_temp"]
watcher, _ = used_by(deck(), idle)
assert watcher.used == set() and not watcher.reads("system", "gpu_temp", strict=True)

battery = plugin("battery", on_demand=False, reads=("sonar",))
watcher, _ = used_by(deck(), battery)
assert watcher.used == {"sonar"}, "an extension that keeps polling keeps the extensions it reads"
listener = plugin("listener", on_demand=True, reads=("media",))
watcher, _ = used_by(deck(widget("listener.card")), listener)
assert watcher.used == {"listener", "media"}
watcher, _ = used_by(deck(), listener)
assert watcher.used == set(), "an extension nobody uses does not keep the ones it reads"

ambient = plugin("ambient", wanted=True)
watcher, _ = used_by(deck(), ambient)
assert watcher.used == {"ambient"}

installed = plugin("custom", on_demand=False, folder=Path(tempfile.gettempdir()) / "extensions")
watcher, host = used_by(deck(), installed)
assert watcher.everything and all(watcher.wants(p) for p in host.plugins.values()), "an installed extension may read any state"
declared = plugin("custom", on_demand=False, reads=(), folder=Path(tempfile.gettempdir()) / "extensions")
watcher, _ = used_by(deck(), declared)
assert not watcher.everything
watcher, _ = used_by(deck(widget("custom.card")), plugin("custom", on_demand=False, reads=(), folder=Path(tempfile.gettempdir()) / "extensions"))
assert watcher.everything, "a widget from an installed extension may read any state"
watcher, _ = used_by(deck(), plugin("mcp", on_demand=False, reads=("*",)))
assert watcher.everything

API = "const { html, state, run, registerWidget } = window.DashHub;\n"
ALONE = ["", "const s = state.value.custom;", "state.value?.custom_live", 'state.value["custom"]', "state.peek().custom ?? {}", "row.state === 'on'",
         "// state.value of system, in a comment\n", "({ state: 1 })", 'run(w, "custom.go")', "window.DashHub.numpad({})", 'load("system_font.css")',
         "// DashHub's own number pad"]
OTHERS = ["state.value.system.cpu", "const { system } = state.value;", "state.value[id]", "const all = state.value;", "lookup(state.value, path)",
          "state.peek()", "{ ...state.value }", 'text("{media.title}")', "const D = window.DashHub;", "const D = window['DashHub'];", "window.DashHub.state.value.system",
          "const { widgetFor } = window.DashHub;", "const { state: s } = window.DashHub;", "const { live } = window.DashHub;", "window.DashHub.live.value.system", "const { live: state } = window.DashHub; state.value.system", "const { ...api } = window.DashHub;",
          'new EventSource("/api/events")', "effect(() => draw(state))"]
SERVER_ALONE = ["", 'self.host.state["custom"]', 'self.host.state.get("custom_feed")', 'self.host.state.get(f"{self.id}_feed")', "self.host.http",
                'getattr(self.host, "deck", {})', "url = f'http://{host}:{port}'", "state = {}", "return self.state",
                "class Tv:\n    def __init__(self, host, port):\n        self.address = host",
                "def __init__(self, host, folder):\n        super().__init__(host, folder)\n        host.notify('x', 'y')"]
SERVER_OTHERS = ['self.host.state["system"]', "self.host.state", "self.host.state.get(name)", 'self.host.state.get(f"{pid}_x")', "Helper(self.host)",
                 'self.host.plugins["system"]', 'getattr(self.host, "state")["system"]', "self.host.clients.add(queue)",
                 "def __init__(self, host, folder):\n        super().__init__(host, folder)\n        self.h = host",
                 "def __init__(self, h, folder):\n        super().__init__(h, folder)", "def __init__(self, *a):\n        super().__init__(*a)", 'resolve("system.cpu")']
folder = Path(tempfile.mkdtemp()) / "custom"
(folder / "scripts").mkdir(parents=True)
(folder / "scripts" / "build.py").write_text('self.host.plugins["system"]')
mine = plugin("custom", on_demand=False, folder=folder.parent)


def alone(page="", server=""):
    (folder / "widget.js").write_text(API + page)
    (folder / "plugin.py").write_text("class Custom(Plugin):\n    " + server)
    watcher, host = used_by(deck(widget("custom.card")), mine)
    assert watcher.everything == all(watcher.wants(p) for p in host.plugins.values())
    return not watcher.everything


assert [c for c in ALONE if not alone(c)] == [] and [c for c in OTHERS if alone(c)] == [], "a page that reads only its own state wakes nobody"
assert [c for c in SERVER_ALONE if not alone(server=c)] == [] and [c for c in SERVER_OTHERS if alone(server=c)] == []
assert not alone(server="from .scripts import build"), "a folder the code names is part of it"
(folder / "scripts" / "build.py").write_text("")
watcher, _ = used_by(deck(widget("custom.card")), mine)
assert not watcher.everything
(folder / "scripts" / "build.py").write_text('self.host.plugins["system"]  # edited')
os.utime(folder / "scripts" / "build.py", (1, 1))
watcher.refresh()
assert watcher.everything, "a file changed in a folder is read again"
(folder / "scripts" / "build.py").unlink()
watcher.refresh()
assert not watcher.everything, "a file that is gone counts no more"

watcher, host = used_by(deck(widget("media.player")))
media, sonar = host.plugins["media"], host.plugins["sonar"]
assert watcher.wants(media) and not watcher.wants(sonar) and watcher.wants(host.plugins["obs"])
host.clients.add(asyncio.Queue())
next(iter(host.clients)).editing = True
assert watcher.wants(sonar), "the editor lists every state key"
host.clients.clear()
assert not watcher.wants(sonar)
host.kicked.clear()
watcher.touch("sonar")
assert watcher.wants(sonar) and host.kicked == ["sonar"], "an action from outside the deck wakes the extension at once"
watcher.touch("sonar")
assert host.kicked == ["sonar"]
watcher.holds["sonar"] = time.monotonic() - 1
assert not watcher.wants(sonar)
watcher.touch("obs")
assert "obs" not in watcher.holds


def hidden_page(cfg, *extra):
    pc = plugin("windows", on_demand=False)
    pc.shown_only = True
    host = host_with(cfg, pc, plugin("media"), *extra)
    host.seen = lambda: False
    watcher = Usage(host)
    watcher.refresh()
    return watcher, pc


SHOWN = deck(widget("gauge", path="windows.volume"))
watcher, pc = hidden_page(SHOWN)
assert watcher.waits(pc) and watcher.needs(pc) and not watcher.wants(pc), "a page nobody looks at does not keep the PC reading"
assert watcher.wants(watcher.host.plugins["media"]) is False and not watcher.waits(watcher.host.plugins["media"])
watcher.touch("windows")
assert watcher.wants(pc) and watcher.host.kicked[-1] == "windows", "asked from elsewhere, it answers with fresh values"
watcher, pc = hidden_page(deck(automations=[{"id": "a", "trigger": {"kind": "time"}, "actions": [{"do": "windows.lock"}]}]))
assert watcher.waits(pc), "an action needs no reading"
for cfg in (deck(automations=[{"id": "a", "trigger": {"kind": "when", "conds": [{"path": "windows.locked", "op": "true"}]}, "actions": []}]),
            deck(sequences=[{"id": "s", "actions": [{"do": "flow.if", "path": "windows.volume", "op": ">", "value": 0.5, "then": [], "else": []}]}])):
    watcher, pc = hidden_page(cfg)
    assert not watcher.waits(pc), "a condition is read with no screen"
watcher, pc = hidden_page(SHOWN, plugin("listener", on_demand=False, reads=("windows",)))
assert not watcher.waits(pc)
sender = plugin("bridge", wanted=True)
sender.watching = lambda: ["windows", "locked"]
watcher, pc = hidden_page(SHOWN, sender)
assert not watcher.waits(pc)
watcher, pc = hidden_page(SHOWN, installed)
assert watcher.everything and not watcher.waits(pc)
watcher, pc = hidden_page({**SHOWN, "apis": [{"id": "x", "url": "http://nas/{windows.volume}"}]})
assert not watcher.waits(pc), "an API request sends fresh values with every page hidden"
watcher, _ = hidden_page(deck(widget("button"), profiles=[{"id": "p", "trigger": "launch", "apps": ["game.exe"]}]))
assert "system" in watcher.unseen, "a launch is noted when it happens"
watcher.host.seen = lambda: True
assert not watcher.waits(pc)


def kept_by(cfg, *extra):
    watcher, host = used_by(cfg, *extra)
    return watcher.kept & set(host.plugins)


def when(path, **more):
    return {"id": "a", "trigger": {"kind": "when", "conds": [{"path": path, "op": "true"}]}, "actions": [], **more}


assert kept_by(deck(widget("gauge", path="system.cpu"))) == set(), "with no screen, nobody reads a tile"
assert kept_by(deck(automations=[when("media.playing")])) == {"media"}
assert kept_by(deck(automations=[{"id": "a", "trigger": {"kind": "change", "path": "spotify_queue"}, "actions": []}])) == {"spotify"}
assert kept_by(deck(automations=[when("media.playing", enabled=False)])) == set(), "an automation that is off reads nothing"
assert kept_by(deck(automations=[when("vars.spotify", name="Pause spotify", actions=[{"do": "sonar.mute"}])])) == set(), "a name, a variable and an action read nothing"
assert kept_by(deck(automations=[when("vars.x", actions=[{"do": "windows.app", "path": "C:/apps/spotify.exe", "message": "Time for media, not system"}])])) == set(), "nor does a program or a text"
assert "pc-0a1b2c3d" in used_by(deck(automations=[when("pc-0a1b2c3d_media.playing")]))[0].kept, "a linked PC, whose id has a hyphen"
assert kept_by(deck(automations=[when("vars.x", actions=[{"do": "flow.notify", "title": "{media.title}"}])])) == {"media"}
STEPS = [{"id": "s1", "actions": [{"do": "flow.call", "sequence": "s2"}]}, {"id": "s2", "actions": [{"do": "flow.if", "path": "sonar.on", "op": "true"}]}]
assert kept_by(deck(sequences=STEPS)) == set()
assert kept_by(deck(sequences=STEPS, automations=[when("vars.x", actions=[{"do": "flow.call", "sequence": "s1"}])])) == {"sonar"}, "a called sequence reads its conditions"
assert kept_by(deck(automations=[when("pet.happy")]), plugin("pet", reads=("media",))) == {"pet", "media"}
FEED = {"apis": [{"id": "x", "name": "nas", "url": "http://nas/{system.cpu}"}]}
assert kept_by({**deck(), **FEED}, plugin("api")) == set()
assert kept_by({**deck(automations=[when("api.nas.ok")]), **FEED}, plugin("api")) == {"api", "system"}
bridge = plugin("bridge", wanted=True)
bridge.watching = lambda: ["bridge", "system", "cpu"]
assert kept_by(deck(), bridge) == {"bridge", "system"}, "what is sent elsewhere stays read"


async def check_no_screen():
    from dashhub.api import Plugin
    from dashhub.extensions.host import Host

    class Demo(Plugin):
        id, interval, on_demand, reads, polls = "demo", 0.01, True, (), 0

        async def poll(self):
            self.polls += 1
            return {"on": self.polls}

    host = Host({})
    told = []
    host.hub = SimpleNamespace(offers=dict, tell_watched=lambda: told.append(host.usage.kept))
    demo = host.plugins["demo"] = Demo(host, None)
    demo.builtin = True
    try:
        for automations, read in (([], False), ([when("demo.on")], True), ([], False)):
            host.deck = {**deck(widget("gauge", path="demo.on"), automations=automations)}
            host.usage.refresh()
            assert ("demo" in told[-1]) is read, "the linked PCs hear of it at once"
            if "demo" not in host.tasks:
                await host._start(demo)
            await asyncio.sleep(0.05)
            demo.polls = 0
            await asyncio.sleep(0.2)
            assert bool(demo.polls) is read
    finally:
        await host._stop(demo)


asyncio.run(check_no_screen())


async def check_asleep():
    """An extension that is on but used nowhere stays on for the user, and no screen loads its code."""
    from dashhub.api import Plugin
    from dashhub.extensions.host import Host

    host, told = Host({}), []
    host.publish = lambda event, data: told.append(event)
    for pid, folder, on_demand in (("zzgames", PLUGINS / "game_launcher", True), ("zzsteam", PLUGINS / "game_launcher", True), ("zzmusic", PLUGINS / "media", False),
                                   ("zzstore", Path("elsewhere") / "zzstore", False)):
        cls = type(pid, (Plugin,), {"id": pid, "reads": (), "on_demand": on_demand, "builtin": False})
        host.plugins[pid] = cls(host, folder)

    def asleep():
        return {p["id"] for p in host.manifest(False)["plugins"] if p.get("asleep")} & {"zzgames", "zzsteam", "zzmusic", "zzstore"}

    def show(cfg):
        told.clear()
        host.deck = cfg
        host.usage.refresh()

    show(deck())
    assert host.asleep() >= {"zzgames", "zzsteam", "zzmusic"}
    assert asleep() == {"zzgames", "zzmusic"}, "one entry holds the code of a folder, and one from the store may act by itself"
    assert all(p["enabled"] for p in host.manifest(False)["plugins"] if p["id"] in ("zzgames", "zzmusic"))
    show(deck(widget("zzsteam.friends")))
    assert asleep() == {"zzmusic"} and "manifest" in told, "the first tile wakes the whole folder, and the screens hear of it"
    show(deck(widget("zzsteam.friends")))
    assert "manifest" not in told
    show(deck(automations=[when("vars.x", actions=[{"do": "zzmusic.play"}])]))
    assert asleep() == {"zzgames"}
    host.mirror = SimpleNamespace(on=True, server_deck=None, shows=lambda p: False)
    assert host.asleep() == frozenset(), "the pages of a server may use any of them"


asyncio.run(check_asleep())


async def check_debounce():
    cfg = deck(widget("media.player"))
    host = host_with(cfg, plugin("system"), plugin("media"), plugin("sonar"))
    watcher = Usage(host)
    watcher.refresh()
    refreshed = []
    original = watcher.refresh
    watcher.refresh = lambda: (refreshed.append(1), original())[1]
    host.kicked.clear()
    began = time.monotonic()
    for n in range(6):
        host.deck = deck(widget("media.player"), *[widget("sonar.mixer") for _ in range(n % 2 + 1)], widget("gauge", path="system.cpu"))
        watcher.changed()
        await asyncio.sleep(0.005)
    assert not refreshed, "a burst of edits waits"
    while not refreshed and time.monotonic() - began < 2:
        await asyncio.sleep(0.01)
    assert len(refreshed) == 1 and time.monotonic() - began < 1, "one recompute, and quickly"
    assert sorted(host.kicked) == ["sonar", "system"] and watcher.used == {"media", "sonar", "system"}
    await asyncio.sleep(usage_module.DEBOUNCE + 0.1)
    assert len(refreshed) == 1, "nothing recomputes without an edit"
    host.deck = deck()
    watcher.changed()
    await asyncio.sleep(usage_module.DEBOUNCE + 0.1)
    assert len(refreshed) == 2 and watcher.used == set()


async def check_automations_idle():
    host = SimpleNamespace(deck={"automations": [{"id": "a", "enabled": False, "trigger": {"kind": "when"}}]}, state={})
    runner = Automations(host)
    runner.armed["a"] = runner.seen["a"] = True
    now = __import__("datetime").datetime.now()
    waiting = asyncio.create_task(runner._rest(now))
    await asyncio.sleep(0.4)
    assert not waiting.done(), "nothing enabled needs a tick, so the loop sleeps until the deck changes"
    assert not runner.armed and not runner.seen
    runner.wake.set()
    await asyncio.wait_for(waiting, 1)

    host.deck = {"automations": [{"id": "t", "enabled": True, "trigger": {"kind": "time", "at": "08:00"}}]}
    stamp = now.replace(second=30, microsecond=0)
    began = time.monotonic()
    waiting = asyncio.create_task(runner._rest(stamp))
    await asyncio.sleep(0.2)
    assert not waiting.done()
    runner.wake.set()
    await asyncio.wait_for(waiting, 1)
    assert time.monotonic() - began < 1

    host.deck = {"automations": [{"id": "w", "enabled": True, "trigger": {"kind": "when"}}], "checks": "fast"}
    began = time.monotonic()
    await asyncio.wait_for(runner._rest(now), 2)
    assert 0.2 < time.monotonic() - began < 0.5, "a condition keeps its fast check"


async def check_network_on_call():
    from dashhub.extensions import host as host_module
    from dashhub.api import Plugin, action
    from dashhub.extensions.host import Host

    class Net(Plugin):
        id, name, scope, opt_in = "zznet", "Net", "network", True
        settings = [{"key": "city", "kind": "text", "label": "City"}]
        starts = 0

        async def start(self):
            Net.starts += 1

        @action("ping", "Ping")
        def ping(self):
            return {"client": [{"type": "toast", "text": "pong"}]}

    class Always(Net):
        id, always = "zzalways", True

    class Local(Net):
        id, scope = "zzlocal", "local"

    host = Host({"disabled": [], "opted": ["zzalways", "zzlocal"]})
    offers = {}
    host.hub = SimpleNamespace(offers=lambda: offers, tell_watched=lambda: None)
    for cls in (Net, Always, Local):
        p = cls(host, PLUGINS / cls.id)
        p.builtin, p.config = False, {}
        host.plugins[cls.id] = p
    host.deck = {"pages": [{"widgets": []}]}
    host.usage.refresh()
    for p in host.plugins.values():
        if host.enabled(p) and not host.on_call(p):
            await host._start(p)
    await host.sync_running()
    assert host.running == {"zzalways", "zzlocal"}, "dormant until used, opt-in left off"

    host.deck = {"pages": [{"widgets": [{"id": "w", "type": "zznet.thing"}]}]}
    host.usage.refresh()
    await asyncio.sleep(0.05)
    assert "zznet" in host.opted and "zznet" in host.running, "the first use turns it on and starts it"
    entry = next(e for e in host.manifest(True)["plugins"] if e["id"] == "zznet")
    assert entry["on_call"] and entry["running"] and entry["used"] == {"tiles": 1, "automations": 0, "sequences": 0}, entry
    assert not any("on_call" in e for e in host.manifest(False)["plugins"]), "for the editor only"

    host.deck = {"pages": [{"widgets": []}]}
    host.usage.refresh()
    await asyncio.sleep(0.05)
    assert "zznet" not in host.running and "zznet" in host.opted, "unused: stopped, still allowed"
    assert host.recheck is None

    answer = await host.run([{"do": "zznet.ping"}])
    assert answer["client"] == [{"type": "toast", "text": "pong"}] and "zznet" in host.running, "an action wakes it"
    assert host.recheck is not None, "and it is looked at again once its hold ends"
    host.usage.holds["zznet"] = 0
    await host.sync_running()
    assert "zznet" not in host.running

    await host.set_config("zznet", {"city": "Lyon"})
    assert "zznet" in host.running and host.plugins["zznet"].config["city"] == "Lyon", "its settings wake it"
    host.usage.holds["zznet"] = 0
    await host.set_enabled("zznet", False)
    assert "zznet" in host.disabled and "zznet" not in host.opted and "zznet" not in host.running
    host.deck = {"pages": [{"widgets": [{"id": "w", "type": "zznet.thing"}]}]}
    host.usage.refresh()
    await asyncio.sleep(0.05)
    assert "zznet" not in host.running and not await host.wake("zznet"), "an admin's off stays off"
    await host.set_enabled("zznet", True)
    await asyncio.sleep(usage_module.DEBOUNCE + 0.1)
    assert "zznet" in host.running and "zznet" not in host.disabled

    await host.set_enabled("zznet", False)
    host.disabled.discard("zznet")
    offers["zznet"] = {"machines": ["pc:0000000b"]}
    await host.sync_running()
    assert "zznet" not in host.opted, "a PC already serves it to these pages: the server doesn't take it over"
    if host.recheck:
        host.recheck.cancel()
    assert host_module.HOLD > 0


asyncio.run(check_debounce())
asyncio.run(check_automations_idle())
asyncio.run(check_network_on_call())
print("usage: ok")

host = host_with(deck(widget("sensors.reading"), widget("sensors.reading", sensor="gpu"),
                      widget("sensors.reading", sensor="linux_storage1")), plugin("system"), plugin("sensors", reads=("system",)))
watcher = Usage(host)
watcher.refresh()
assert watcher.sensor_defaults == {"cpu", "gpu"}
assert watcher.used >= {"system", "sensors"}
