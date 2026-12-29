import asyncio
import datetime as dt
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))

from dashhub.core.storage import Storage

module_path = SERVER.parents[1] / "plugins/activity/store.py"
spec = importlib.util.spec_from_file_location("test_activity_store_module", module_path)
store_module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = store_module
spec.loader.exec_module(store_module)
ActivityStore, Session = store_module.ActivityStore, store_module.Session


def epoch(day, hour=0):
    return dt.datetime(2025, 1, day, hour, tzinfo=dt.timezone.utc).timestamp()


class ActivityStoreTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.storage = Storage(Path(self.tmp.name) / "activity.db", None)
        self.store = ActivityStore(self.storage, tz=dt.timezone.utc)
        self.clock = epoch(6, 12)
        await self.store.start()

    async def asyncTearDown(self):
        await self.storage.close()

    async def test_checkpoint_duplicate_and_reopen(self):
        first = Session("run", self.clock - 160, self.clock - 60, app="code", category="development", project="demo")
        final = Session("run", first.start, self.clock, app="code", category="development", project="demo")
        await self.store.record([first, final, first], now=self.clock)
        reopened = ActivityStore(self.storage, tz=dt.timezone.utc)
        await reopened.start()
        report = await reopened.metrics(now=self.clock)
        self.assertEqual((report["screen"], report["coding"], report["sessions"]), (160, 160, 1))
        self.assertEqual(report["projects"], [{"label": "demo", "value": 160}])

    async def test_periods_and_midnight(self):
        start = epoch(6) - 30
        await self.store.record([Session("run", start, start + 90, app="firefox")], now=self.clock)
        report = await self.store.metrics(now=self.clock)
        self.assertEqual((report["screen"], report["previous"]["screen"]), (60, 30))
        self.assertEqual(report["hours"][:2], [{"label": "00:00", "value": 60}, {"label": "01:00", "value": 0}])
        self.assertEqual((await self.store.metrics(period="month", now=self.clock))["sessions"], 1)

    async def test_a_view_nobody_asks_for_is_released(self):
        await self.store.record([Session("run", self.clock - 60, self.clock, app="code", category="development")], now=self.clock)
        await self.store.metrics(now=self.clock)
        await self.store.metrics(app="code", now=self.clock)
        shown = self.store._past[(dt.date(2025, 1, 6),)]
        for _ in range(store_module.QUIET_SAVES):
            self.assertEqual(len(self.store._past), 2)
            await self.store.record([], now=self.clock)
            await self.store.metrics(now=self.clock)
        self.assertEqual(list(self.store._past), [(dt.date(2025, 1, 6),)])
        self.assertIs(self.store._past[(dt.date(2025, 1, 6),)], shown)
        self.assertEqual((await self.store.metrics(app="code", now=self.clock))["screen"], 60)

    async def test_agent_overlap_and_separate_human_clock(self):
        start = self.clock - 120
        await self.store.record([
            Session("run", start, start + 59, app="editor", category="development", project="demo"),
            Session("game", start + 59, self.clock, app="game", category="gaming", game="Game"),
            Session("one", start + 9, start + 89, agent="Codex", kind="agent", edits=2, added=10, removed=4, tasks=1),
            Session("two", start + 39, self.clock, agent="Claude", kind="agent", edits=1, added=3, tasks=1),
        ], now=self.clock)
        report = await self.store.metrics(now=self.clock)
        self.assertEqual((report["ai_real"], report["ai_cumulative"], report["ai_overlap"]), (111, 161, 50))
        self.assertEqual((report["ai_edits"], report["ai_added"], report["ai_removed"], report["ai_tasks"]), (3, 13, 4, 2))
        self.assertEqual(report["ai_assistance"], round(5000 / 59, 2))
        self.assertEqual((report["screen"], report["gaming"]), (120, 61))

    async def test_privacy_export_and_selective_delete_aggregate(self):
        start = epoch(1)
        await self.store.record([
            Session("old", start, start + 40, app="code", project="/secret/path/demo", file="/private/main.py", category="development"),
            Session("other", start + 40, start + 60, app="firefox"),
        ], retention_days=1, now=self.clock)
        payload = json.loads(await self.store.export())
        self.assertNotIn("/secret", str(payload))
        self.assertNotIn("/private", str(payload))
        self.assertNotIn("main.py", str(payload))
        self.assertTrue(payload["daily"])
        self.assertEqual(payload["sessions"], [])
        self.assertEqual((await self.store.metrics(period="month", now=self.clock))["screen"], 60)
        await self.store.delete(project="demo")
        self.assertEqual((await self.store.metrics(period="month", now=self.clock))["screen"], 20)
        await self.store.delete()
        self.assertEqual((await self.store.metrics(period="month", now=self.clock))["screen"], 0)

    async def test_local_day_dst_fall_back_uses_real_duration(self):
        try:
            tz = ZoneInfo("America/New_York")
        except ZoneInfoNotFoundError:
            self.skipTest("IANA zone data unavailable")
        self.store = ActivityStore(self.storage, tz=tz)
        start = dt.datetime(2025, 11, 2, tzinfo=tz).timestamp()
        end = dt.datetime(2025, 11, 3, tzinfo=tz).timestamp()
        await self.store.record([Session("run", start, end, app="test")], now=end)
        report = await self.store.metrics(now=end)
        self.assertEqual(report["previous"]["screen"], 25 * 3600)


    async def test_same_agent_overlap_counts_once_even_after_retention(self):
        start = epoch(3)
        samples = [
            Session("one", start, start + 120, agent="Codex", kind="agent", project="demo", logical_id="project-codex"),
            Session("two", start + 60, start + 180, agent="Codex", kind="agent", project="demo", logical_id="project-codex"),
            Session("three", start + 90, start + 210, agent="Claude", kind="agent", project="demo"),
            Session("marker", start + 210, start + 210, agent="Codex", kind="agent_event", project="demo", edits=1, tasks=1),
            Session("code", start, start + 110, app="code", category="development", project="demo"),
        ]
        await self.store.record(samples, now=start + 240)
        current = await self.store.metrics(period="month", now=start + 240)
        self.assertEqual((current["ai_cumulative"], current["ai_real"], current["ai_sessions"], current["ai_tasks"]), (300, 210, 2, 1))
        await self.store.record(samples, retention_days=1, now=self.clock)
        archived = await self.store.metrics(period="month", project="demo", now=self.clock)
        self.assertEqual((archived["ai_cumulative"], archived["ai_real"], archived["ai_overlap"]), (300, 210, 110))
        self.assertEqual(archived["agents"], [{"label": "Codex", "value": 180}, {"label": "Claude", "value": 120}])

    async def test_stress_checkpoints_history_and_capacity(self):
        start = dt.datetime(2020, 1, 1, tzinfo=dt.timezone.utc).timestamp()
        history = [Session(f"old-{i}", start + i * 39000, start + i * 39000 + 10, app="firefox") for i in range(4_000)]
        recent = [Session(f"hot-{i}", self.clock - 20_000 + i * 3, self.clock - 19_997 + i * 3,
                          app=f"app-{i % 233}", category="development", project=f"project-{i % 241}") for i in range(5_000)]
        await self.store.record([*history, *recent], now=self.clock)
        archive = await self.storage.sql("SELECT count(*) AS n FROM activity_archive WHERE length(day)=7")
        self.assertGreaterEqual(archive[0]["n"], 45)
        report = await self.store.metrics(now=self.clock)
        self.assertEqual((report["screen"], report["sessions"]), (15_000, 1))
        self.assertLessEqual(len(report["timeline"]), 120)
        self.assertLessEqual(self.storage.path.stat().st_size, 10 * 1024 * 1024)
        self.assertLessEqual(len(report["applications"]), 10)

    async def test_deleting_one_agent_keeps_the_time_of_the_others(self):
        start = epoch(6, 10) - 200 * 86400
        await self.store.record([Session("c", start, start + 600, agent="claude", kind="agent"),
                                 Session("x", start, start + 60, agent="codex", kind="agent")], now=start + 700)
        await self.store.record([], now=self.clock)
        await self.store.delete(agent="codex")
        left = await self.storage.sql("SELECT DISTINCT agent FROM activity_ai_coverage")
        self.assertEqual([row["agent"] for row in left], ["claude"])

    async def test_erasing_an_app_leaves_the_ai_totals_of_its_day(self):
        start = epoch(6, 10) - 200 * 86400
        await self.store.record([Session("c", start, start + 600, agent="claude", kind="agent", project="demo"),
                                 Session("e", start, start + 300, app="code", category="development", project="demo"),
                                 Session("d", start + 300, start + 600, app="Discord", category="communication")], now=start + 700)
        await self.store.record([], now=self.clock)
        self.assertTrue(await self.storage.sql("SELECT * FROM activity_archive"))
        before = await self.store.metrics(period="month", now=start + 86400)
        await self.store.delete(app="discord")
        after = await self.store.metrics(period="month", now=start + 86400)
        self.assertEqual([after[k] for k in ("ai_real", "ai_overlap", "ai_cumulative")], [600, 300, 600])
        self.assertEqual((before["screen"], after["screen"]), (600, 300))

    async def test_erasing_ignores_the_case_of_accented_letters(self):
        await self.store.record([Session(str(i), self.clock - 60 * i - 60, self.clock - 60 * i, app=name)
                                 for i, name in enumerate(("\u00c9TUDE", "\u00c9tude", "\u00e9tude", "Etude"))], now=self.clock)
        await self.store.delete(app="\u00e9tude")
        self.assertEqual(await self.store.labels("app"), ["Etude"])

    async def test_csv_quotes_formula_prefix(self):
        record = Session("run", self.clock - 20, self.clock, app="+SUM(x)")
        await self.store.record([record], now=self.clock)
        self.assertIn("'+SUM(x)", await self.store.export("csv"))


    async def test_manual_focus_does_not_inflate_screen_time(self):
        start = self.clock - 120
        await self.store.record([
            Session("focus", start, start + 90, kind="manual"),
            Session("code", start, start + 60, app="code", category="development"),
            Session("game", start + 60, self.clock, app="Game", category="gaming"),
            Session("agents", start + 30, start + 90, agent="Codex", kind="agent"),
        ], now=self.clock)
        report = await self.store.metrics(now=self.clock)
        self.assertEqual((report["screen"], report["sessions"], report["focus_seconds"], report["focus_sessions"]),
                         (120, 1, 90, 1))
        totals = await self.store.automation_totals(self.clock, weekly=True, apps=["Code", "game"])
        self.assertEqual(totals, {"screen": 120, "coding": 60, "gaming": 60, "ai_real": 60,
                                  "weekly": 120, "apps": {"Code": 60, "game": 60}})


    async def test_selective_delete_compacts_sqlite_and_truncates_wal(self):
        marker = "ACTIVITY_TEST_PRIVATE_GAME_EC4B6772"
        rows = [Session("first", self.clock - 120, self.clock - 60, app=marker, category="gaming"),
                Session("second", self.clock - 60, self.clock, app="browser")]
        await self.store.record(rows, now=self.clock)
        wal = self.storage.path.with_suffix(".db-wal")
        self.assertIn(marker.encode(), self.storage.path.read_bytes() + (wal.read_bytes() if wal.exists() else b""))
        await self.store.delete(app=marker)
        self.assertNotIn(marker.encode(), self.storage.path.read_bytes() + (wal.read_bytes() if wal.exists() else b""))
        self.assertFalse(wal.exists() and wal.stat().st_size)
        self.assertEqual((await self.store.metrics(now=self.clock))["screen"], 60)


    async def test_quota_pressure_preserves_totals_and_keeps_writing(self):
        from unittest.mock import patch

        path = self.storage.path.with_stem("small")
        storage = Storage(path, None)
        store = ActivityStore(storage, tz=dt.timezone.utc)
        try:
            with patch("dashhub.core.storage.LIMIT", 768 * 1024):
                await store.start()
            for group in range(12):
                samples = []
                for i in range(group * 128, (group + 1) * 128):
                    label = f"{i:04d}" + "x" * 85
                    start = self.clock - 4000 + i
                    samples.append(Session(str(i), start, start + 1, app=label, category="development",
                                           project=label, language=label, editor=label, branch=label, game=label))
                await store.record(samples, now=self.clock)
            report = await store.metrics(now=self.clock)
            self.assertEqual(report["screen"], 1536)
            self.assertLessEqual(path.stat().st_size, 768 * 1024)
            self.assertTrue(await storage.sql("SELECT * FROM activity_archive"))
            await store.record([Session("next", self.clock - 20, self.clock, app="browser")], now=self.clock)
            self.assertEqual((await store.metrics(now=self.clock))["screen"], 1556)
        finally:
            await storage.close()


if __name__ == "__main__":
    unittest.main()
