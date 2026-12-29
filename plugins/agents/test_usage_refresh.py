import asyncio
import os
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "apps" / "server"), str(HERE.parent)]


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

        async def codex_app_read():
            calls.append("codex_app")

        def backed_off(_):
            raise AssertionError("manual refresh bypassed backoff")

        state = {}
        host = SimpleNamespace(data=Path(data), settings={"port": 1}, set_state=state.__setitem__, kick=lambda *_: None)
        p = agents.Agents(host, HERE)
        with patch.object(p, "_refresh_hooks"), patch.object(agents, "ACCOUNTS", {"claude": 1800, "codex": 1800}), \
                patch.object(agents.accounts, "claude", claude), patch.object(agents.accounts, "codex", backed_off), \
                patch.object(agents.quotas, "READERS", {"limited": limited}), patch.object(agents.quotas, "codexbar_path", return_value=None), \
                patch.object(p, "_codex_refresh", codex_app_read), patch.object(agents.codex_app, "executable", return_value="codex"):
            await p.start()
            try:
                p.account_next.update(claude=time.time() + 1200, codex=time.time() + 900)
                p.usage_backoff.add("codex")
                await asyncio.gather(p.refresh_usage(), p.refresh_usage())
                assert sorted(calls) == ["claude", "codex_app", "limited"], calls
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
                assert calls.count("claude") == 2 and calls.count("limited") == 1 and calls.count("codex_app") == 2, calls
                p.config.update(account_usage=False, codex=False)
                p.usage_refresh_at -= 61
                await p.refresh_usage()
                assert len(calls) == 5, calls

                looked, codex_home = [], Path(data) / "codex-home"
                p.config.update(codex=True)
                p.codex_read_at = 0
                with patch.dict(os.environ, CODEX_HOME=str(codex_home), CLAUDE_CONFIG_DIR=data), \
                        patch.object(agents.codex_app, "executable", lambda: looked.append(1)):
                    await p.poll()
                    assert not looked, "Codex was never opened here, there is no program to look for"
                    codex_home.mkdir()
                    for _ in range(3):
                        await p.poll()
                    assert len(looked) == 1, "a missing Codex program is searched again at every poll"

                p.config.update(account_usage=True)
                p.providers = {"grok": {"name": "Grok", "windows": {"week": {"pct": 40, "resets_at": int(time.time()) + 200000}}}}
                minute, shown = time.time() // 60 * 60 + 60, []
                for second in (1, 6, 61):
                    with patch.object(agents.time, "time", return_value=minute + second):
                        p._emit()
                    shown.append(state["agents"])
                assert shown[0]["claude"]["five_hour"]["pace"] and shown[0]["providers"]["grok"]["windows"]["week"]["pace"]
                assert shown[0] == shown[1] != shown[2], "an idle state is sent again only when the minute changes"

                reading = {"five_hour": {"pct": 70, "resets_at": 4070908800}}
                p._claude_limits(reading)
                p.store.unlink()
                p._claude_limits(reading)
                assert not p.store.exists() and p.claude_usage["at"], "the same reading is written once"
                p._claude_limits({"five_hour": {"pct": 71, "resets_at": 4070908800}})
                assert agents.read_json(p.store, {})["five_hour"]["pct"] == 71
                p.store.unlink()
                p.usage_saved -= 61
                p._claude_limits({})
                assert p.store.exists(), "its time is kept to the minute"
            finally:
                await p.stop()


asyncio.run(main())
print("agent usage refresh: ok")
