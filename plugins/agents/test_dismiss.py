import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "server"), str(HERE.parent)]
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

        # A Claude session whose hooks went quiet (Stop lost, hooks sent to another Hub) stops showing as working.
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
        await p.stop()


asyncio.run(main())
print("agent dismiss: ok")
