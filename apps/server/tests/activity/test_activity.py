import importlib.util
import re
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace


SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))

folder = SERVER.parents[1] / "plugins" / "activity"
spec = importlib.util.spec_from_file_location("test_activity_pkg", folder / "plugin.py",
                                             submodule_search_locations=[str(folder)])
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)
from test_activity_pkg.sessions import Timeline  # noqa: E402


class Sessions(unittest.TestCase):
    def setUp(self):
        self.timeline = Timeline()
        self.editor = {"app": "VS Code", "category": "development", "editor": "VS Code", "language": "Python"}
        self.game = {"app": "Fixture", "category": "gaming", "game": "Fixture"}

    def test_checkpoints_extend_same_row_and_focus_change_opens_another(self):
        t = self.timeline
        t.observe(100, self.editor)
        t.observe(105, self.editor)
        first = t.pending()[0]
        self.assertEqual((first.start, first.end), (100, 105))
        t.ack()
        t.observe(120, self.game)
        self.assertEqual([(r.id, r.end) for r in t.pending()], [(first.id, 120)])
        self.assertEqual([(r.app, n) for r, n in t.unsaved()], [("VS Code", 15)])
        t.ack()
        t.observe(125, self.game)
        self.assertNotEqual(t.pending()[0].id, first.id)

    def test_a_restart_leaves_a_gap(self):
        t = self.timeline
        t.observe(100, self.editor)
        t.observe(105, self.editor)
        t.stop()
        t.observe(1000, self.editor)
        t.observe(1005, self.editor)
        self.assertEqual([(r.start, r.end) for r in t.pending()], [(100, 105), (1000, 1005)])

    def test_away_goes_back_to_the_last_input_across_apps_and_saves(self):
        t = self.timeline
        t.observe(100, self.editor)
        t.observe(200, self.editor, confirmed=200)
        t.observe(300, self.game, confirmed=250)
        self.assertEqual([(r.app, r.start, r.end) for r in t.pending()], [("VS Code", 100, 250)])
        t.ack()
        t.observe(550, self.game, confirmed=250)
        self.assertEqual(t.pending(), [])
        t.observe(560, self.game, confirmed=250, away="")
        t.observe(600, self.game, confirmed=250, away="locked")
        t.observe(700, self.game, confirmed=699)
        t.observe(710, self.game, confirmed=710)
        self.assertEqual([(r.kind, r.start, r.end, r.app, r.category) for r in t.pending()],
                         [("idle", 250, 560, "", ""), ("idle", 560, 700, "", "locked"), ("active", 700, 710, "Fixture", "gaming")])

    def test_reading_without_input_is_kept_once_the_person_moves_again(self):
        t = self.timeline
        t.observe(100, self.editor)
        t.observe(300, self.editor, confirmed=110)
        t.ack()
        t.observe(302, self.editor, confirmed=301)
        self.assertEqual([(r.start, r.end) for r in t.pending()], [(100, 301)])

    def test_exclusion_and_pause_leave_no_identifying_sessions(self):
        t = self.timeline
        t.observe(100, self.editor)
        t.observe(105, None)
        t.observe(700, None)
        t.observe(702, self.game)
        t.stop()
        self.assertEqual([(r.app, r.end) for r in t.pending()], [("VS Code", 105)])

    def test_unknown_capability_does_not_create_idle(self):
        t = self.timeline
        t.observe(100, None)
        t.observe(105, None)
        self.assertEqual(t.pending(), [])

    def test_clock_reversal_does_not_create_negative_rows(self):
        t = self.timeline
        t.observe(100, self.editor)
        t.observe(104, self.editor)
        t.observe(90, self.editor)
        t.observe(92, self.editor)
        self.assertEqual([(r.start, r.end) for r in t.pending()], [(100, 104), (90, 92)])


class Privacy(unittest.TestCase):
    def test_opt_in_and_no_storage_open_on_construction(self):
        extension = module.Activity(SimpleNamespace(), folder)
        self.assertTrue(extension.opt_in)
        self.assertTrue(extension.private_storage)
        self.assertNotIn("storage", vars(extension))

    def test_anonymous_summary_does_not_return_labels_timeline_or_filters(self):
        inp = {"screen": 123, "gaming": 15, "current": {"app": "private", "project": "private"},
               "applications": [{"label": "private", "value": 123}], "timeline": [{"app": "private"}],
               "previous": {"screen": 30, "private": "private"}, "history": [{"label": "private"}]}
        out = module.anonymous_metrics(inp)
        self.assertEqual(out["screen"], 123)
        self.assertEqual(out["gaming"], 15)
        self.assertNotIn("private", str(out))

    def test_paired_screens_see_widgets_by_default_and_strangers_never(self):
        app = {"settings": {"casts": [], "clients": []}}
        hub = _Req("192.168.1.21", app, "control")
        self.assertIsNone(module.screen_access(hub, "screens"))
        app["settings"]["casts"] = [{"ip": hub.remote}]
        self.assertEqual(module.screen_access(hub, "screens"), "full")
        self.assertEqual(module.screen_access(hub, "summary"), "summary")
        self.assertIsNone(module.screen_access(hub, "local"))
        self.assertIsNone(module.screen_access(hub, "unknown"))
        self.assertEqual(module.screen_access(_Req("127.0.0.1", app, "admin"), "local"), "admin")
        default = next(f["default"] for f in module.Activity.settings if f["key"] == "visibility")
        self.assertEqual(default, "screens")

    def test_deck_keeps_widget_filters_only_for_shared_screens(self):
        from dashhub.dashboard.profiles import activity_share

        widget = {"type": "activity.summary", "report": "app_time", "app": "Firefox", "label": "Web"}
        self.assertEqual(activity_share(widget, shared=True), widget)
        hidden = activity_share(widget)
        self.assertTrue(hidden["activityPrivate"])
        self.assertNotIn("app", hidden)
        self.assertNotIn("app", activity_share(widget, export=True, shared=True))


class Catalog(unittest.TestCase):
    def test_library_shows_a_short_list_and_every_report_stays_reachable(self):
        from test_activity_pkg.catalog import PRESETS, REPORTS, WIDGETS

        shown = [p["widget"]["report"] for p in PRESETS if not p.get("hidden")]
        self.assertLessEqual(len(shown) + len(WIDGETS), 12)
        self.assertFalse(any("collection" in p for p in PRESETS))
        reports = {key for group in REPORTS.values() for key, _, _ in group}
        self.assertEqual({p["widget"]["report"] for p in PRESETS}, reports)
        choices = [c for w in WIDGETS for f in w["fields"] if f["key"] == "report" for c in f["choices"]]
        self.assertEqual({c[0] for c in choices}, reports - {"timeline"})
        self.assertTrue(all(c[2].startswith("activity.group_") for c in choices))

    def test_goal_widgets_read_goals_the_report_sends(self):
        script = (folder / "widget.js").read_text("utf-8")
        used = re.search(r"const goalKey = \{(.+?)\}", script)[1]
        self.assertLessEqual(set(re.findall(r': "(\w+)"', used)), module.SUMMARY)


class _Req(SimpleNamespace):
    def __init__(self, remote, app, role):
        super().__init__(remote=remote, app=app, role=role)

    def __getitem__(self, key):
        return getattr(self, key)


if __name__ == "__main__":
    unittest.main()
