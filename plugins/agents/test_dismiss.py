import asyncio
import json
import os
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "apps" / "server"), str(HERE.parent)]
SID = "01a25271-b94a-7933-86f1-8f0f9ddd547e"


def line(at, kind, **payload):
    return json.dumps({"timestamp": at, "type": "event_msg", "payload": {"type": kind, **payload}}) + "\n"


async def main():
    with tempfile.TemporaryDirectory() as data:
        os.environ["DASHHUB_DATA"] = data
        from agents import plugin as agents

        home = Path(data) / "codex"
        rollout = home / "sessions" / "2026" / "12" / "07" / f"rollout-2026-12-07T22-38-34-{SID}.jsonl"
        rollout.parent.mkdir(parents=True)
        rollout.write_text(line("2026-12-07T22:00:00Z", "task_started") + line(
            "2026-12-07T22:12:37Z", "task_complete", error={"message": "limit", "codex_error_info": "usage_limit_exceeded"}), "utf-8")
        notes = []
        host = SimpleNamespace(data=Path(data), settings={"port": 1}, set_state=lambda *_: None, kick=lambda *_: None,
                               notify=lambda *a, **k: notes.append(a))

        async def started():
            p = agents.Agents(host, HERE)
            with patch.object(p, "_refresh_hooks"):
                await p.start()
            return p

        def scan(p):
            p._codex(str(home), *p._codex_scan(str(home)))
            return p.sessions.get(("codex", SID))

        p = await started()
        s = scan(p)
        assert s and s["status"] == "done" and s["detail"] == p.t("agents.usage_limit_reached") != "agents.usage_limit_reached", s
        assert not notes, notes
        req = SimpleNamespace(headers={}, host="x", json=lambda: asyncio.sleep(0, {"agent": "codex", "id": SID}))
        await p.dismiss(req)
        await p.stop()

        # A restart rereads the rollout, and Codex appends settings when the thread is reopened: neither brings it back.
        with open(rollout, "a", encoding="utf-8") as f:
            f.write(line("2099-01-01T00:00:00Z", "thread_settings_applied"))
        p = await started()
        assert scan(p) is None
        with open(rollout, "a", encoding="utf-8") as f:
            f.write(line("2099-01-01T00:00:01Z", "task_started"))
        assert scan(p)["status"] == "working"

        # An account without limits is no reason to list every folder and read the last rollouts again at each poll.
        old = home / "sessions" / "2020" / "01" / "02" / "rollout-2020-01-02T00-00-00-01a25271-b94a-7933-86f1-8f0f9ddd5470.jsonl"
        old.parent.mkdir(parents=True)
        limits = {"plan_type": "plus", "primary": {"used_percent": 12, "window_minutes": 300, "resets_at": 4070908800}}
        old.write_text("\n" + line("2020-01-02T00:00:00Z", "token_count", rate_limits=limits), "utf-8")
        os.utime(old, (1577923200, 1577923200))
        scan(p)
        assert p.codex_usage[1] is None and str(old) not in p._codex_scan(str(home))[0]
        with open(rollout, "a", encoding="utf-8") as f:
            f.write(line("2099-01-01T00:00:02Z", "token_count", rate_limits={**limits, "primary": {**limits["primary"], "used_percent": 34}}))
        scan(p)
        assert p.codex_usage[1]["five_hour"]["pct"] == 34, "limits written by a live session are read at once"
        p.codex_usage, p.codex_swept = (0, None), 0
        rollout.unlink()
        scan(p)
        assert p.codex_usage[1]["five_hour"]["pct"] == 12, "a sweep still reads the limits of the last rollouts"

        transcript = Path(data) / "t.jsonl"
        transcript.write_text("{}\n", "utf-8")
        live = p._session("claude", "quiet")
        p._set(live, "working")
        p.transcripts[("claude", "quiet")] = str(transcript)
        p._quiet_sessions()
        assert live["status"] == "working"
        live["since"] = live["seen"] = 0
        os.utime(transcript, (1, 1))
        p._quiet_sessions()
        assert live["status"] == "idle", live

        def fill(key):
            p._session(*key)
            p.transcripts[key] = str(transcript)
            p.scans[str(transcript)] = p.flow_caches[str(transcript)] = {}
            p.sub_files[(*key, "sub")] = "sub.jsonl"
            for store in (p.briefs, p.launches, p.resumed, p.flow_agents, p.gemini_chats):
                store[key] = ()

        def kept(key):
            return any(key in store for store in (p.sessions, p.transcripts, p.briefs, p.launches, p.resumed, p.flow_agents, p.gemini_chats, p.gone)) \
                or bool(p.scans or p.flow_caches) or any(k[:2] == key for k in p.sub_files)

        quiet, at_work = ("claude", "quiet"), ("claude", "at-work")
        fill(quiet)
        live["since"] = live["seen"] = 0
        p._emit()
        assert not kept(quiet), "nothing stays of a session silent for 12 hours"
        fill(at_work)
        await p.dismiss(SimpleNamespace(headers={}, host="x", json=lambda: asyncio.sleep(0, {"agent": "claude", "id": "at-work"})))
        assert at_work not in p.sessions and str(transcript) in p.scans, "a dismissed session that comes back does not read its transcript again from the start"
        later = time.time() + agents.KEEP + 60
        with patch.object(agents.time, "time", return_value=later):
            p._emit()
        assert not kept(at_work), "nothing stays of a session dismissed 12 hours ago"
        await p.stop()


asyncio.run(main())
print("agent dismiss: ok")
