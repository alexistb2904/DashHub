"""A whole day played on the real Activity extension with an invented clock: every total is compared to the written plan."""
import asyncio
import datetime as dt
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

SERVER = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(SERVER), str(SERVER.parents[1] / "plugins")]

from aiohttp import web  # noqa: E402

from activity import context, plugin as activity, sessions, store  # noqa: E402
from dashhub.platform.activity_native import IdleSample  # noqa: E402
from dashhub.platform.focus import Window  # noqa: E402

FOLDER = SERVER.parents[1] / "plugins" / "activity"
MIDNIGHT = dt.datetime(2025, 11, 19).timestamp()
EDITOR, WEB, SHELL = (Window("code.exe", title="main.py - sample-site - Visual Studio Code", window_id="1"),
                      Window("chrome.exe", title="News - Google Chrome", window_id="2"), Window("explorer.exe", window_id="3"))
GAME = Window("cs2.exe", window_id="4")
SECRET = Window("secretapp.exe", title="Very private", window_id="5")
STEP = 10


class Clock:
    def __init__(self, now):
        self.now = now

    def time(self):
        return self.now

    def monotonic(self):
        return self.now


class Desk:
    """The PC: what is in front, the last key press, and the parts of DashHub that Activity talks to."""

    def __init__(self, folder, now, config=None):
        self.clock, self.pressed, self.pad, self.locked, self.film = Clock(now), now, None, False, False
        self.focus = None
        self.sessions = {}
        self.config = config or {}
        self.states = {}
        system = SimpleNamespace(focus_wake=True, subscribe_focus=self._subscribe)
        agents = SimpleNamespace(NAMES={"claude": "Claude"}, sessions=self.sessions, error=None)
        self.host = SimpleNamespace(data=Path(folder), plugins={"system": system, "agents": agents}, state=self.states, deck={},
                                    settings={}, observe_state=lambda *_: lambda: None, enabled=lambda _: True,
                                    set_state=lambda key, value: self.states.__setitem__(key, value), kick=lambda *_: None)
        self.window = None
        self.extension = None
        self.blind = False
        self.during_read = None

    def _subscribe(self, listener, details=False):
        self.focus, self.details = listener, details
        listener(self.window, self.clock.now)
        return lambda: setattr(self, "focus", None)

    async def read(self, threshold=None):
        if self.during_read:
            self.during_read()
        if self.blind:
            return IdleSample()
        return IdleSample(self.clock.now - self.pressed, self.locked, False, None if self.pad is None else self.clock.now - self.pad, self.film)

    async def start(self):
        self.extension = activity.Activity(self.host, FOLDER)
        self.extension.config = self.config
        with patch.object(activity, "IdleProbe", lambda: SimpleNamespace(read=self.read, close=lambda: None)):
            await self.extension.start()

    async def stop(self):
        if self.extension:
            await self.extension.stop()
        self.extension = None

    def show(self, window):
        self.window = window
        if self.focus:
            self.focus(window, self.clock.now)

    async def until(self, end, *, typing=False, pad=False):
        while self.clock.now < end:
            self.clock.now = min(end, self.clock.now + STEP)
            if typing:
                self.pressed = self.clock.now
            if pad:
                self.pad = self.clock.now
            if self.extension:
                await self.extension.poll()

    async def report(self, **query):
        await self.extension._save(self.clock.now)
        return await self.extension.store.metrics(**query)


def at(hour, minute=0):
    return MIDNIGHT + hour * 3600 + minute * 60


class DayTests(unittest.IsolatedAsyncioTestCase):
    async def desk(self, now, **config):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        desk = Desk(folder.name, now, config)
        for module in (activity, store):
            patcher = patch.object(module, "time", desk.clock)
            patcher.start()
            self.addCleanup(patcher.stop)
        saves = patch.object(activity, "CHECKPOINT", 600)
        saves.start()
        self.addCleanup(saves.stop)
        await desk.start()
        self.addAsyncCleanup(desk.stop)
        return desk

    def near(self, found, expected, what):
        self.assertAlmostEqual(found, expected, delta=4 * STEP, msg=what)

    async def test_every_number_of_a_day(self):
        desk = await self.desk(at(-1), exclude=["app:secretapp"])
        desk.show(EDITOR)
        await desk.until(at(0, 20), typing=True)
        desk.extension.power_changed("sleep")
        await desk.extension.poll()
        desk.clock.now = desk.pressed = at(8, 30)
        desk.extension.power_changed("resume")
        await desk.extension.poll()
        await desk.until(at(9), typing=True)
        desk.show(WEB)
        await desk.until(at(9, 30), typing=True)
        desk.show(EDITOR)
        await desk.until(at(10), typing=True)
        await desk.until(at(10, 30))
        await desk.until(at(12), typing=True)
        desk.locked = True
        await desk.until(at(13))
        desk.locked = False
        desk.show(GAME)
        await desk.until(at(14), pad=True)
        desk.show(WEB)
        desk.film = True
        await desk.until(at(16))
        desk.film = False
        desk.show(SECRET)
        await desk.until(at(16, 30), typing=True)
        await desk.stop()
        desk.clock.now = at(17)
        desk.pressed = desk.clock.now
        await desk.start()
        desk.show(SHELL)
        await desk.until(at(18), typing=True)
        desk.clock.now = desk.pressed = at(19)
        await desk.until(at(19, 10), typing=True)
        await desk.until(at(20))
        day = await desk.report()

        hour = 3600
        for name, expected in {"screen": 8 * hour, "coding": .3334 * hour + 2.5 * hour, "gaming": hour, "idle": 4800, "locked": hour,
                               "asleep": 8 * hour + 600 + hour, "unknown": 1800, "away": 4800 + hour + 9 * hour + 600}.items():
            self.near(day[name], expected, name)
        self.near(day["screen"] + day["away"] + day["unknown"], 20 * hour, "the day adds up")
        self.near(sum(row["value"] for row in day["presence"]), 20 * hour, "the pie adds up")
        self.near(next(r["value"] for r in day["applications"] if r["label"] == "Google Chrome"), 2.5 * hour, "the film counts")
        bounds = day["day_bounds"]
        self.near(bounds["arrival"], at(8, 30), "arrival")
        self.near(bounds["departure"], at(19, 10), "departure")
        self.assertEqual(bounds["breaks"], 3)
        self.near(bounds["break_seconds"], 2.5 * hour, "breaks")
        # Alt-tab does not start a session, a break does: until 0:20, 8:30, 10:30, 13:00, 17:00 and 19:00.
        self.assertEqual(day["sessions"], 6)
        text = str(day) + await desk.extension.store.export() + str(desk.states)
        self.assertNotIn("ecret", text)
        self.assertNotIn("private", text)

    async def test_film_without_the_setting_is_time_away(self):
        desk = await self.desk(at(14), media=False)
        desk.show(WEB)
        desk.film = True
        await desk.until(at(15))
        day = await desk.report()
        self.near(day["idle"], 3600, "idle")
        self.assertLess(day["screen"], 30)

    async def test_nothing_is_recorded_for_an_excluded_app_when_asked(self):
        desk = await self.desk(at(14), exclude=[{"value": "app:secretapp", "label": "Secret"}], excluded_time="skip")
        desk.show(EDITOR)
        await desk.until(at(14, 10), typing=True)
        desk.show(SECRET)
        await desk.until(at(14, 30), typing=True)
        day = await desk.report()
        self.near(day["screen"], 600, "screen")
        self.near(day["unknown"], 1200, "unknown")

    async def test_pause_records_nothing_and_resumes(self):
        desk = await self.desk(at(14))
        desk.show(EDITOR)
        await desk.until(at(14, 10), typing=True)
        await desk.extension.pause(30)
        desk.extension._mark("edit", "claude", "s", "demo", "during", desk.clock.now, edits=1, added=5)
        await desk.until(at(14, 40), typing=True)
        self.assertEqual(desk.states["activity"]["status"], "active")
        await desk.until(at(15), typing=True)
        desk.extension._mark("edit", "claude", "s", "demo", "paused", at(14, 20), edits=1, added=7)
        desk.extension._mark("edit", "claude", "s", "demo", "after", at(14, 50), edits=1, added=9)
        day = await desk.report()
        self.near(day["screen"], 1800, "screen")
        self.assertEqual(day["ai_added"], 9)

    async def test_old_lists_and_kinds_still_exclude(self):
        desk = await self.desk(at(14), exclude_projects=["Work-*"], exclude_apps=["chrome"], exclude=["kind:lines", "agent:codex"])
        self.assertEqual([e["value"] for e in desk.config["exclude"]], ["kind:lines", "agent:codex", "app:chrome", "project:Work-*"])
        desk.show(Window("code.exe", title="a.py - Work-secret - Visual Studio Code"))
        await desk.until(at(14, 5), typing=True)
        desk.show(WEB)
        await desk.until(at(14, 10), typing=True)
        for agent, project in (("claude", "demo"), ("codex", "demo"), ("claude", "Work-secret")):
            desk.extension._mark("edit", agent, "s", project, agent + project, desk.clock.now, edits=1, added=9)
        day = await desk.report()
        self.near(day["screen"], 600, "screen")
        self.assertEqual((day["applications"], day["projects"], day["ai_edits"], day["ai_added"]), ([], [], 1, 0))
        self.assertNotIn("Work-secret", await desk.extension.store.export())

    async def test_a_title_that_changes_while_the_keyboard_is_read_loses_nothing(self):
        desk = await self.desk(at(14))
        desk.show(WEB)

        def title_changes():
            desk.clock.now += .5
            desk.show(Window("chrome.exe", title=f"{desk.clock.now} - Google Chrome", window_id="2"))
        desk.during_read = title_changes
        await desk.until(at(14, 4))
        desk.during_read, desk.pressed = None, desk.clock.now
        await desk.until(at(14, 5), typing=True)
        self.near((await desk.report())["screen"], 300, "screen")

    async def test_a_cut_keeps_the_minutes_spent_reading(self):
        desk = await self.desk(at(14))
        desk.show(EDITOR)
        await desk.until(at(14, 10), typing=True)
        await desk.until(at(14, 14))
        await desk.extension.configure()
        await desk.until(at(14, 20), typing=True)
        day = await desk.report()
        self.near(day["screen"], 1200, "screen")
        self.near(day["unknown"], 0, "unknown")

    async def test_an_excluded_game_or_film_is_time_at_the_pc_or_nothing(self):
        for value, window, film in (("app:cs2", GAME, False), ("app:vlc", Window("vlc.exe", window_id="6"), True)):
            for mode, screen, unknown in (("unnamed", 4800, 0), ("skip", 1200, 3600)):
                with self.subTest(value=value, mode=mode):
                    desk = await self.desk(at(14), exclude=[value], excluded_time=mode)
                    desk.show(EDITOR)
                    await desk.until(at(14, 10), typing=True)
                    desk.show(window)
                    desk.film = film
                    await desk.until(at(14, 40), pad=not film)
                    if not film:
                        desk.show(Window("gameoverlayui.exe", window_id="7"))
                    await desk.until(at(15, 10), pad=not film)
                    desk.film = False
                    desk.show(EDITOR)
                    await desk.until(at(15, 20), typing=True)
                    day = await desk.report()
                    self.near(day["screen"], screen, "screen")
                    self.near(day["unknown"], unknown, "unknown")
                    self.assertEqual(([r["label"] for r in day["applications"]], day["away"]), (["Visual Studio Code"], 0))

    async def test_an_hour_away_in_front_of_an_excluded_app_is_still_away(self):
        desk = await self.desk(at(14), exclude=["app:secretapp"], excluded_time="skip")
        desk.show(SECRET)
        await desk.until(at(15))
        self.near((await desk.report())["idle"], 3600, "idle")

    async def test_a_system_that_says_nothing_records_nothing(self):
        desk = await self.desk(at(14))
        desk.blind = True
        await desk.until(at(15))
        day = await desk.report()
        self.assertEqual((day["screen"], day["away"]), (0, 0))

    async def test_a_gap_between_two_films_is_not_a_return(self):
        desk = await self.desk(at(14))
        desk.show(WEB)
        for end in (25, 50):
            desk.film = True
            await desk.until(at(14, end))
            desk.film = False
            await desk.until(at(14, end) + 20)
        desk.film = True
        await desk.until(at(15, 10))
        desk.film = False
        await desk.until(at(15, 30))
        day = await desk.report()
        self.near(day["screen"], 4200, "screen")
        self.near(day["idle"], 1200, "idle")
        self.assertEqual(desk.states["activity"]["idle_return"], 0)

    async def test_a_film_ends_at_its_limit_even_if_the_clock_was_set_back(self):
        desk = await self.desk(at(14))
        desk.show(WEB)
        desk.film = True
        with patch.object(activity, "WATCH_LIMIT", 1800):
            await desk.until(at(14, 20))
            desk.clock.now = desk.pressed = at(10)
            await desk.until(at(11))
        self.near((await desk.report())["screen"], 1800, "no more than the limit since the new time")

    async def test_a_locked_night_is_quiet_and_still_complete(self):
        desk = await self.desk(at(20))
        desk.show(EDITOR)
        await desk.until(at(20, 10), typing=True)
        desk.locked = True
        saved, published = [], []
        record, tell = desk.extension.store.record, desk.host.set_state
        desk.extension.store.record = lambda rows, **kw: saved.append(len(rows)) or record(rows, **kw)
        desk.host.set_state = lambda key, value: published.append(value["session_seconds"]) or tell(key, value)
        with patch.object(activity, "CHECKPOINT", 30):
            await desk.until(at(22, 10))
        self.assertLessEqual(sum(saved), 7200 / sessions.LOCKED_SAVE + 2)
        self.assertEqual(set(published), {0})
        desk.locked = False
        await desk.until(at(22, 20), typing=True)
        self.near((await desk.report())["locked"], 7200, "locked")

    async def test_an_agent_cannot_name_a_home_or_write_in_an_excluded_project(self):
        desk = await self.desk(at(14), exclude=["project:Secret"])
        repos = Path(desk.host.data) / "repos"
        for name in ("Open", "Secret"):
            (repos / name / ".git").mkdir(parents=True)
        for cwd in (repos, repos / "Open"):
            for files in (["Secret/a.py"], ["Open/a.py", "Secret/b.py"]):
                desk.extension._mark("edit", "claude", "s", "x", f"{cwd}{files}", desk.clock.now, edits=1, added=7, cwd=str(cwd),
                                     files=[str(repos / f) for f in files])
        desk.extension._mark("edit", "claude", "s", "x", "kept", desk.clock.now, edits=1, added=5, cwd=str(repos / "Open"), files=["a.py"])
        desk.sessions[("claude", "far")] = {"remote": True, "cwd": r"C:\Users\bob.martin", "project": "bob.martin"}
        desk.extension._mark("edit", "claude", "far", "bob.martin", "far", desk.clock.now, edits=1, added=1, cwd="")
        day = await desk.report()
        self.assertEqual(day["ai_added"], 6)
        text = await desk.extension.store.export()
        self.assertNotIn("Secret", text)
        self.assertNotIn("bob.martin", text)

    async def test_the_list_offers_what_is_recorded_and_refuses_what_it_cannot_keep(self):
        desk = await self.desk(at(14))
        listed = [{"name": "Anaconda Prompt", "process": "cmd.exe"}, {"name": "Mail page", "process": "chrome.exe"},
                  {"name": "Blender 5.1", "process": "blender-launcher.exe"}, {"name": "Discord", "process": "Update.exe"}]
        desk.host.set_config = AsyncMock()
        request = SimpleNamespace(app={})
        with patch.object(desk.extension, "screen_access", lambda req: "admin"), patch("dashhub.platform.apps.running_apps", lambda: []), \
                patch("dashhub.routes.base._installed", AsyncMock(return_value=listed)):
            import json
            options = {o["value"]: o["label"] for o in json.loads((await desk.extension._exclusions(request)).text)}
            for value, label in {"app:Command Prompt": "Command Prompt", "app:Google Chrome": "Google Chrome",
                                 "app:Blender": "Blender", "app:Update": "Discord"}.items():
                self.assertEqual(options.get(value), label)
            resolver = context.ContextResolver()
            chosen = {"exclude": [{"value": v, "label": options[v]} for v in ("app:Command Prompt", "app:Blender", "app:Update")]}
            for app in ("cmd.exe", "blender.exe", "Discord.exe"):
                self.assertIsNone(resolver.resolve(Window(app), chosen), app)

            desk.config["exclude"] = [f"app:{i}" for i in range(activity.RULE_LIMIT)]
            request.json = lambda: asyncio.sleep(0, {"value": "app:one more"})
            with self.assertRaises(web.HTTPBadRequest):
                await desk.extension._exclude(request)
            for wrong in ({"before": "2099-01-01", "app": ["Discord"]}, {"before": "2099-01-01", "language": "Python"}, {"all": True, "project": ""}):
                request.json = lambda wrong=wrong: asyncio.sleep(0, wrong)
                with self.assertRaises(web.HTTPBadRequest, msg=str(wrong)):
                    await desk.extension._delete(request)


if __name__ == "__main__":
    unittest.main()
