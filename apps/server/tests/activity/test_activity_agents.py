import sys
import unittest
from dataclasses import asdict
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

SERVER = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(SERVER), str(SERVER.parents[1] / "plugins")]

from activity.agents import AgentActivity  # noqa: E402
from agents import edits  # noqa: E402
from agents.plugin import Agents  # noqa: E402


def row(agent="claude", sid="private-user-prompt", status="working", stamp=100, **kw):
    return {"agent": agent, "id": sid, "project": "D:/private/Example", "status": status, "seen": stamp,
            "since": stamp, "log": [{"text": "PRIVATE PROMPT"}], "detail": "PRIVATE COMMAND",
            "cwd": "C:/users/secret", "tokens": {"used": 12345}, "cost": 123.45, **kw}


def snapshot(*sessions):
    return {"sessions": sessions}


def time_rows(rows):
    return [s for s in rows if s.kind == "agent"]


class AgentActivityTests(unittest.TestCase):
    def test_checkpoints_do_not_change_id_and_live_overlap_is_independent(self):
        reducer = AgentActivity()
        reducer.observe(snapshot(row(stamp=99)), 100)
        one, = reducer.drain(105)
        reducer.observe(snapshot(row(stamp=99), row("codex", "other", stamp=106)), 106)
        records = {s.agent: s for s in reducer.drain(109)}
        self.assertEqual((one.start, one.end, records["claude"].end), (100, 105, 109))
        self.assertEqual(one.id, records["claude"].id)
        self.assertEqual(records["codex"].start, 106)
        self.assertNotEqual(one.logical_id, records["codex"].logical_id)
        text = str([asdict(s) for s in records.values()])
        for needle in ("private", "users", "PROMPT", "COMMAND", "12345", "123.45", "other"):
            self.assertNotIn(needle, text)
        self.assertEqual(one.project, "Example")

    def test_approval_and_child_events_account_for_only_one_parent(self):
        reducer = AgentActivity()
        child = {"child-secret": {"status": "working", "since": 101, "prompt": "secret", "detail": "secret"}}
        reducer.observe(snapshot(row(stamp=100, subagents=child)), 101)
        # A stale working flag on an unattended child does not bridge an approval.
        reducer.observe(snapshot(row(status="approval", stamp=105, subagents=child)), 105)
        reducer.observe(snapshot(row(status="waiting", stamp=107, subagents=child)), 107)
        a, = time_rows(reducer.drain(110))
        self.assertEqual((a.start, a.end), (101, 105))
        child["child-secret"]["since"] = 111
        reducer.observe(snapshot(row(status="waiting", stamp=107, subagents=child)), 111)
        reducer.observe(snapshot(row(stamp=115, subagents=child)), 115)
        reducer.observe(snapshot(row(status="done", stamp=120, subagents={})), 120)
        b, = time_rows(reducer.close(125))
        self.assertEqual((b.start, b.end), (111, 120))
        self.assertEqual(a.logical_id, b.logical_id)
        self.assertNotEqual(a.id, b.id)

    def test_interruption_stale_and_disable_never_fill_gaps(self):
        reducer = AgentActivity()
        reducer.observe(snapshot(row(stamp=1)), 1000)
        self.assertEqual(reducer.drain(1005), [])
        reducer.observe(snapshot(row(stamp=1010)), 1010)
        reducer.drain(1015)
        reducer.interrupt(1200)
        closed, = time_rows(reducer.drain(1200))
        self.assertEqual(closed.end, 1015)
        reducer.observe(snapshot(row(stamp=1200)), 1200)
        reducer.observe(None, 1206)
        closed, = time_rows(reducer.drain(1208))
        self.assertEqual((closed.start, closed.end), (1200, 1206))
        self.assertFalse(reducer.available)

    def test_session_keeps_running_across_an_ordinary_checkpoint(self):
        reducer = AgentActivity()
        reducer.observe(snapshot(row(stamp=100)), 100)
        one, = reducer.drain(131)
        two, = reducer.drain(163)
        self.assertEqual((one.id, one.start, one.end, two.id, two.start, two.end),
                         (one.id, 100, 131, one.id, 100, 163))

    def test_long_sampling_gap_is_not_added_and_silence_expires(self):
        reducer = AgentActivity()
        reducer.observe(snapshot(row()), 100)
        reducer.drain(110)
        reducer.observe(snapshot(row(stamp=500)), 500)
        rows = time_rows(reducer.drain(510))
        self.assertEqual([(r.start, r.end) for r in rows], [(100, 110), (500, 510)])
        self.assertEqual(rows[0].logical_id, rows[1].logical_id)
        for t in (530, 550, 570, 590, 610):
            reducer.drain(t)
        one, = time_rows(reducer.drain(630))
        self.assertEqual(one.end, 620)

    def test_a_long_silent_command_is_work_when_the_turn_goes_on(self):
        reducer = AgentActivity()
        reducer.observe(snapshot(row(stamp=100)), 100)
        for now in range(130, 500, 30):
            reducer.observe(snapshot(row(stamp=100)), now)
        self.assertEqual(time_rows(reducer.drain(500))[0].end, 220)
        reducer.observe(snapshot(row(stamp=505)), 505)
        self.assertEqual([(r.start, r.end) for r in time_rows(reducer.drain(510))], [(100, 510)])
        # The turn ends after a long answer: the wait for it was work too.
        for now in range(540, 800, 30):
            reducer.observe(snapshot(row(stamp=505)), now)
        reducer.observe(snapshot(row(status="done", stamp=800)), 805)
        self.assertEqual([(r.start, r.end) for r in time_rows(reducer.drain(806))], [(100, 800)])

    def test_an_edit_read_late_from_a_log_survives_a_pause_in_sampling(self):
        reducer = AgentActivity()
        reducer.observe(snapshot(), 100)
        reducer.interrupt(200)
        reducer.mark("edit", "codex", "s", "demo", "late", 198, edits=1, added=3)
        reducer.mark("unmeasured", "codex", "s", "demo", "late", 198, edits=1)
        late, unmeasured = reducer.drain(201)
        self.assertEqual((late.added, late.category, unmeasured.category), (3, "", "unmeasured"))
        reducer.begin(300)
        reducer.mark("edit", "codex", "s", "demo", "before", 299, edits=1)
        self.assertEqual(reducer.drain(301), [])

    def test_markers_are_filtered_bounded_and_deduplicated(self):
        reducer = AgentActivity(lambda agent, sid, label, **where: None if label == "hidden" else label)
        reducer.observe(snapshot(), 100)
        args = ("task", "claude", "my private session", "/work/Example", "my private prompt id", 110)
        reducer.mark(*args)
        reducer.mark(*args)
        reducer.mark("task", "claude", "id", "/home/hidden", "outside", 112)
        reducer.mark("task", "claude", "id", "example", "history", 99)
        reducer.mark("edit", "claude", "my private session", "/work/Example", "edit-id", 111,
                     edits=2, added=4, removed=1)
        task, edit = reducer.drain(115)
        self.assertEqual((task.kind, task.tasks, task.start, task.end), ("agent_event", 1, 110, 110))
        self.assertEqual((task.project, task.logical_id), ("Example", edit.logical_id))
        self.assertEqual((edit.edits, edit.added, edit.removed), (2, 4, 1))
        self.assertNotIn("private", str(asdict(task)))
        reducer.mark(*args)
        self.assertEqual(reducer.drain(116), [])


    def test_burst_of_parallel_sessions_and_markers_stays_bounded(self):
        reducer = AgentActivity()
        active = snapshot(*(row("codex", str(i), stamp=100) for i in range(600)))
        reducer.observe(active, 100)
        one = reducer.drain(105)
        self.assertEqual(len(one), 256)
        self.assertEqual(len({s.logical_id for s in one}), 256)
        for i in range(5_000):
            reducer.mark("task", "codex", "sid", "demo", "turn-" + str(i), 106)
        records = reducer.drain(108)
        self.assertEqual(sum(s.tasks for s in records), 4096)
        self.assertEqual(len({s.id for s in records}), len(records))
        self.assertEqual(len(reducer._seen), 4096)


class AgentBridgeTests(unittest.TestCase):
    def test_codex_only_counts_confirmed_patch_changes(self):
        changes = {
            "/private/add-file": {"type": "add", "content": "one\ntwo\n"},
            "/private/delete-file": {"type": "delete", "content": "one\n"},
            "/private/update-file": {"type": "update", "unified_diff": "--- a/file\n+++ b/file\n@@ -1 +1 @@\n-old\n+new\n"},
        }
        self.assertEqual([(c.added, c.removed) for c in edits.from_codex(changes)], [(2, 0), (0, 1), (1, 1)])

    def test_marker_bridge_noops_when_disabled_and_keeps_source_failures_isolated(self):
        reducer = AgentActivity()
        agent = Agents(SimpleNamespace(), None)
        session = row()
        with patch("agents.plugin.time.time", return_value=106):
            agent._activity_marker("task", session, "unobserved")
            reducer.observe(snapshot(), 104)
            agent.host.activity_agent_marker = reducer.mark
            agent._activity_marker("task", session, "stale", at=103)
            agent._activity_marker("task", session, "future", at=110)
            agent._activity_marker("task", session, "real")
            agent._activity_marker("task", session, "real")
        record, = reducer.drain(108)
        self.assertEqual((record.tasks, record.start), (1, 106))
        self.assertNotIn("real", record.id)


if __name__ == "__main__":
    unittest.main()
