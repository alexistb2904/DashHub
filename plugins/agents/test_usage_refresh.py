import asyncio
import os
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "server"), str(HERE.parent)]


async def main():
    with tempfile.TemporaryDirectory() as data:
        os.environ["DASHHUB_DATA"] = data
        from agents import plugin as agents

        calls = []

        def claude(_):
            calls.append("claude")
            return {"five_hour": {"pct": 68, "resets_at": int(time.time()) + 3600}}

        def limited(_):
            calls.append("limited")
            raise agents.accounts.Later(900)

        def backed_off(_):
            raise AssertionError("manual refresh bypassed backoff")

        state = {}
        host = SimpleNamespace(data=Path(data), settings={"port": 1}, set_state=state.__setitem__, kick=lambda *_: None)
        p = agents.Agents(host, HERE)
        with patch.object(p, "_refresh_hooks"), patch.object(agents, "ACCOUNTS", {"claude": 1800, "codex": 1800}), \
                patch.object(agents.accounts, "claude", claude), patch.object(agents.accounts, "codex", backed_off), \
                patch.object(agents.quotas, "READERS", {"limited": limited}), patch.object(agents.quotas, "codexbar_path", return_value=None):
            await p.start()
            try:
                # Claude's regular check is scheduled for later. Codex previously hit a provider limit.
                p.account_next.update(claude=time.time() + 1200, codex=time.time() + 900)
                p.usage_backoff.add("codex")
                await asyncio.gather(p.refresh_usage(), p.refresh_usage())
                assert sorted(calls) == ["claude", "limited"], calls
                assert state["agents"]["claude"]["five_hour"]["pct"] == 68
                assert "agents.refresh_usage" in next(w for w in p.widgets if w["type"] == "agents.usage")["may"]
                try:
                    await p.refresh_usage()
                except ValueError:
                    pass
                else:
                    raise AssertionError("a second manual refresh ignored the cooldown")
                p.usage_refresh_at -= 61
                p.usage_read_at["claude"] -= 61
                await p.refresh_usage()
                assert calls.count("claude") == 2 and calls.count("limited") == 1, calls
                p.config.update(account_usage=False, codex=False)
                p.usage_refresh_at -= 61
                await p.refresh_usage()
                assert len(calls) == 3, calls
            finally:
                await p.stop()


asyncio.run(main())
print("agent usage refresh: ok")
