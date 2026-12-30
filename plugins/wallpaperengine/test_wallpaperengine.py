import asyncio
import importlib.util
import io
import json
import os
import sys
import tempfile
import threading
import time
import types
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
BASE = Path(tempfile.mkdtemp()).resolve()
os.environ.setdefault("DASHHUB_DATA", str(BASE))

if sys.platform == "darwin":
    print("Skipped: Wallpaper Engine does not run on macOS")
    sys.exit()

spec = importlib.util.spec_from_file_location("wallpaperengine_plugin", HERE / "plugin.py", submodule_search_locations=[str(HERE)])
wpe = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = wpe
spec.loader.exec_module(wpe)

ROOT = BASE / "431960"


def wallpaper(id, title, **project):
    (ROOT / id).mkdir(parents=True)
    Image.new("RGB", (400, 300), "navy").save(ROOT / id / "preview.jpg")
    (ROOT / id / "project.json").write_text("\ufeff" + json.dumps({"title": title, "file": "scene.json", "preview": "preview.jpg", **project}), "utf-8")
    return ROOT / id


FOREST, CITY = wallpaper("1111", "Forest"), wallpaper("2222", "City", preview="../1111/preview.jpg")
wallpaper("3333", "A preset", file=None, dependency="1111")
(ROOT / "4444").mkdir()
(ROOT / "5555").mkdir()
(ROOT / "5555/project.json").write_text("[" * 200000, "utf-8")


class Engine:
    official, restarts = True, False

    def __init__(self):
        self.shown, self.told, self.drawn, self.on, self.quiet, self.black = {"left": FOREST, "right": CITY}, [], [], True, False, False

    def problem(self):
        return None

    def token(self):
        return self.on and tuple(self.shown.values())

    def roots(self):
        return [ROOT, ROOT / "missing"]

    async def screens(self):
        return [{"id": id, "name": id.title(), "primary": id == "left", "place": id, "folder": folder, "size": (3840, 2160), "span": False, "props": {}}
                for id, folder in self.shown.items()] if self.on else []

    def show(self, picks):
        self.shown.update({screen["id"]: folder for screen, folder in picks})

    def playlists(self):
        return ["Evening"]

    def playlist(self, name, screens):
        self.told.append((name, [s["id"] for s in screens]))

    def profiles(self):
        return ["Work", "Movie night"]

    def profile(self, name):
        if not self.on:
            raise RuntimeError("closed")
        self.told.append(("profile", name))

    def pause(self, on):
        self.told.append(("pause", on))

    def busy(self):
        return self.quiet

    def draw(self, screen, size):
        self.drawn.append(size)
        return None if self.black else Image.new("RGB", tuple(size), "red")


async def refused(what):
    try:
        await what
    except (RuntimeError, ValueError) as e:
        return str(e)
    raise AssertionError("it should have been refused")


async def check_plugin():
    wpe.Engine = Engine
    told = []
    desktop = types.SimpleNamespace(options={"on": True}, tell_editor=lambda: told.append(1))
    host = types.SimpleNamespace(data=BASE, state={}, desktop=desktop, deck={})
    plugin = wpe.WallpaperEngine(host, HERE)
    plugin.publish = lambda state, part=None: host.state.update(wallpaperengine=state)
    await plugin.start()
    engine = plugin.engine

    state = await plugin.poll()
    assert state["running"] and state["title"] == "Forest" and state["on"] == {"1111": True, "2222": True}
    assert await plugin.poll() is None, "nothing is read again while nothing changes"
    assert list(await plugin._library()) == ["3333", "2222", "1111"], "by title, with the presets and without the empty folders"
    assert plugin.library["2222"]["preview"] == CITY / "preview.jpg", "a preview never leaves its folder"
    assert Image.open(io.BytesIO(wpe.thumbnail(FOREST / "preview.jpg"))).size == (300, 300)

    await plugin.set("city", "left")
    assert engine.shown["left"] == CITY and engine.shown["right"] == CITY, "found by its title too"
    assert (await plugin.poll())["title"] == "City" and told, "the preview of the desktop hears about it"
    await plugin.set("1111")
    assert set(engine.shown.values()) == {FOREST}, "every monitor"
    await refused(plugin.set("../1111"))
    await refused(plugin.set("1111", "unplugged"))
    for _ in range(8):
        before = engine.shown["left"]
        await plugin.random([{"value": "1111"}, {"value": "2222"}])
        assert engine.shown["left"] != before, "never the one that is there"
    await plugin.playlist("Evening", "right")
    assert engine.told[-1] == ("Evening", ["right"])
    await refused(plugin.playlist("Morning"))
    await plugin.profile("Movie night")
    assert engine.told[-1] == ("profile", "Movie night")
    assert await refused(plugin.profile("Gone")) == plugin.t("wallpaperengine.profile_not_found") and engine.told[-1] == ("profile", "Movie night")
    for action, names in ((plugin.playlist, ["Evening"]), (plugin.profile, ["Work", "Movie night"])):
        listed = action._dh["fields"][0]["url"].rsplit("/", 1)[-1]
        choices = next(handler for _, path, handler in plugin.routes() if path == listed)
        assert json.loads((await choices(None)).body) == [{"value": n, "label": n} for n in names], "the editor lists them"
    engine.official = False
    assert await refused(plugin.profile("Work")) == plugin.t("wallpaperengine.problem_profiles")
    engine.official = True
    await plugin.pause()
    await plugin.pause()
    assert engine.told[-2:] == [("pause", True), ("pause", False)]

    host.settings = {"port": 1}
    keys = plugin.stream_deck({"type": "wallpaperengine.library", "monitor": "left"}, 3, 2)
    assert [f["do"][0]["wallpaper"] for f in keys["faces"]] == ["3333", "2222", "1111"] and keys["more"] and keys["faces"][0]["do"][0]["monitor"] == "left"
    current = plugin.stream_deck({"type": "wallpaperengine.current", "tap": "random"}, 1, 1)["faces"]
    assert current[0]["do"] == [{"do": "wallpaperengine.random", "monitor": ""}]

    await plugin.set("1111")
    await plugin.poll()
    engine.quiet = True
    assert await plugin._picture(plugin.screens[0]) == FOREST / "preview.jpg" and not engine.drawn, "a game is never disturbed"
    engine.quiet, engine.black = False, True
    for _ in range(3):
        assert await plugin._picture(plugin.screens[0]) == FOREST / "preview.jpg"
    assert len(engine.drawn) == 1, "a wallpaper that cannot be drawn is not tried again and again"
    engine.black = False
    plugin.failed.clear()
    first = await plugin.wallpapers([])
    assert first["left"] == {"path": FOREST / "preview.jpg", "position": "fill"}, "the editor never waits"
    await plugin.drawing
    after = await plugin.wallpapers([])
    assert after["left"]["path"].parent == plugin.pictures and Image.open(after["left"]["path"]).size == (1920, 1080)
    assert len(engine.drawn) == 2, "the same wallpaper on two monitors is drawn once"
    plugin.drawing and await plugin.drawing

    (FOREST / "x.html").write_text("<script>1</script>", "utf-8")
    trap = await plugin._send_preview(FOREST / "preview.jpg", wpe.LARGE, "no-store")
    assert trap.content_type == "image/jpeg" and trap.body[:2] == b"\xff\xd8"
    try:
        await plugin._send_preview(FOREST / "x.html", wpe.LARGE, "no-store")
        raise AssertionError("only pictures are sent")
    except wpe.web.HTTPNotFound:
        pass

    engine.on = False
    assert not (await plugin.poll())["running"]
    assert await refused(plugin.set("1111")) == plugin.t("wallpaperengine.problem_closed")
    assert await refused(plugin.profile("Work")) == plugin.t("wallpaperengine.problem_closed")
    await plugin.stop()


def check_windows():
    from wallpaperengine_plugin import engine_windows

    left, right = r"\\?\DISPLAY#AAA#1#{x}", r"\\?\DISPLAY#BBB#2#{x}"
    engine_windows._monitors = lambda: [{"id": left, "name": "Left", "primary": False, "area": (-1920, 0, 1920, 1080)},
                                        {"id": right, "name": "Right", "primary": True, "area": (0, 0, 2560, 1440)}]
    home = BASE / "steamapps/common/wallpaper_engine"
    home.mkdir(parents=True)
    file = (FOREST / "scene.pkg").as_posix()
    general = {"user": {"monitormap": {left.replace("\\", "/"): {"location": 1}, right.replace("\\", "/"): {"location": 0}}},
               "playlists": [{"name": "Evening", "items": []}],
               "profiles": [{"name": "Work", "layout": 0, "selectedwallpapers": {}}, {"name": "Movie night"}, {"layout": 0}],
               "wallpaperconfig": {"layout": 0, "selectedwallpapers": {"Monitor0": {"file": file}, "Monitor1": {"file": (CITY / "city.mp4").as_posix()}}}}
    engine = engine_windows.Engine()
    engine.exe, engine.running = home / "wallpaper32.exe", lambda: True

    def screens(layout):
        general["wallpaperconfig"]["layout"] = layout
        (home / "config.json").write_text(json.dumps({"?installdirectory": "C:/", "WsiAccount": {"general": {}}, "someone": {
            "general": general, "wproperties": {file: {"Monitor0": {"car": "4"}}}}}), "utf-8")
        engine.stamp = None
        return asyncio.run(engine.screens())

    own = screens(0)
    assert [(s["place"], s["folder"].name, s["props"]) for s in own] == [("Monitor1", "2222", {}), ("Monitor0", "1111", {"car": "4"})]
    assert [s["folder"].name for s in screens(engine_windows.CLONE)] == ["1111", "1111"]
    assert all(s["span"] and s["size"] == (4480, 1440) for s in screens(engine_windows.SPAN))
    assert engine.playlists() == ["Evening"] and engine.roots()[0] == BASE / "steamapps/workshop/content/431960"

    (home / "config.json").write_text('{"someone": {"gen', "utf-8")
    engine.stamp = None
    assert engine.profiles() == ["Work", "Movie night"], "still known while the file is half written"

    (home / "config.json").write_text(json.dumps({"WsiAccount": {"general": {"user": {}}}}), "utf-8")
    engine.stamp = None
    assert engine.profiles() == [], "no profile was ever saved"
    assert [s["folder"] for s in asyncio.run(engine.screens())] == [None, None], "no wallpaper was ever chosen"

    lines = []
    engine_windows.subprocess = types.SimpleNamespace(list2cmdline=engine_windows.subprocess.list2cmdline, DEVNULL=-3, run=lambda line, **_: lines.append(line))
    engine.show([(s, CITY) for s in screens(engine_windows.CLONE)])
    assert len(lines) == 1 and lines[0].endswith("-location Monitor0"), "cloned monitors are told once"
    engine.profile("Movie night")
    assert lines[-1].endswith(' -control openProfile -profile "Movie night"'), "one order for every monitor"
    engine._tell("applyProperties", raw=' -properties RAW~({"car":"4"})~END')
    assert lines[-1].endswith('RAW~({"car":"4"})~END'), "its quotes are not escaped"


def check_linux():
    from wallpaperengine_plugin import engine_linux

    read = engine_linux.read_args
    assert read(["--fps", "20", "--screen-root", "DP-1", "--bg", "1111", "--scaling", "fill", "-r", "HDMI-1", "--bg", "2222", "--silent"]) == (
        {"DP-1": {"--bg": "1111", "--scaling": "fill"}, "HDMI-1": {"--bg": "2222"}}, ["--fps", "20", "--silent"])
    assert read(["-r", "DP-1", "-r", "HDMI-1", "--set-property", "car=4", "1111"]) == ({"DP-1": {"--bg": "1111"}, "HDMI-1": {"--bg": "1111"}}, [])
    assert read(["--screen-span", "DP-1,HDMI-1", "--bg", "1111"])[0] == {"DP-1": {"--bg": "1111"}, "HDMI-1": {"--bg": "1111"}}

    assert read(["--scaling", "stretch", "-r", "DP-1", "--bg", "1111"]) == ({"DP-1": {"--bg": "1111"}}, ["--scaling", "stretch"])

    program = BASE / "bin" / engine_linux.NAME
    program.parent.mkdir()
    program.write_text("#!/bin/sh\nwhile :; do sleep 0.2; done\n")
    program.chmod(0o755)
    os.environ["PATH"] = f"{program.parent}{os.pathsep}{os.environ['PATH']}"

    async def snapshot():
        return [{"id": "DP-1", "name": "Left", "primary": True, "area": (0, 0, 1920, 1080)}, {"id": "HDMI-1", "name": "Right", "area": (1920, 0, 1920, 1080)}], []

    engine_linux.windowing = types.SimpleNamespace(snapshot=snapshot)
    engine = engine_linux.Engine()
    status = lambda pid: Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0]
    try:
        assert engine.problem() is None and not engine.running()
        engine.show([(s, FOREST) for s in asyncio.run(engine.screens())])
        first = engine.pid
        engine.show([(asyncio.run(engine.screens())[1], CITY)])
        assert engine.pid != first and [s["folder"] for s in asyncio.run(engine.screens())] == [FOREST, CITY], "the other monitor keeps its own"
        until = time.time() + 5
        while Path(f"/proc/{first}").exists() and status(first) != "Z" and time.time() < until:
            time.sleep(0.05)
        assert not Path(f"/proc/{first}").exists() or status(first) == "Z", "the one before is gone"
        engine.mute(True)
        assert "--silent" in engine_linux.read_args(engine._args(engine.pid))[1]
        engine.pause(True)
        until = time.time() + 5
        while status(engine.pid) != "T" and time.time() < until:
            time.sleep(0.05)
        assert status(engine.pid) == "T", "paused, it uses no processor at all"
        engine.pause(False)
        both = [threading.Thread(target=engine.show, args=([(screens[0], folder)],)) for screens in [asyncio.run(engine.screens())] for folder in (CITY, FOREST)]
        [t.start() for t in both] and [t.join() for t in both]
        alive = [p.name for p in Path("/proc").glob("[0-9]*") if engine._args(p.name) and status(p.name) != "Z"]
        assert alive == [str(engine.pid)], "two quick changes leave one program"
        os.kill(engine.pid, 9)
        os.waitpid(engine.pid, 0)
        assert not engine.running()
        engine.show([(asyncio.run(engine.screens())[0], FOREST)])
        assert [s["folder"] for s in asyncio.run(engine.screens())] == [FOREST, CITY], "after a crash the other monitor comes back too"
        assert engine_linux.Engine().token()[0] == engine.pid, "found again after DashHub restarts"
    finally:
        if engine.pid:
            os.kill(engine.pid, 9)


asyncio.run(check_plugin())
check_windows() if sys.platform == "win32" else check_linux()
print("Wallpaper Engine: all good")
