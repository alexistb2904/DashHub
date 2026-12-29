import asyncio
import os
import sys
import tempfile
from pathlib import Path
from unittest import mock

os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()

SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))

from aiohttp import web  # noqa: E402
from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

from dashhub import __main__ as main  # noqa: E402
from dashhub.core.paths import LOG  # noqa: E402
from dashhub.routes.preferences import clear_logs, get_logs  # noqa: E402


async def test_clear():
    app = web.Application()
    app.add_routes([web.get("/logs", get_logs), web.delete("/logs", clear_logs)])
    async with TestClient(TestServer(app)) as client:
        async def seen():
            return (await (await client.get("/logs")).json())["content"]

        LOG.unlink(missing_ok=True)
        assert (await client.delete("/logs")).status == 200, "nothing to clear is fine"
        LOG.parent.mkdir(parents=True, exist_ok=True)
        with open(LOG, "a", encoding="utf-8", newline="\n", buffering=1) as running:
            running.write("before 640192\n")
            assert await seen() == "before 640192\n"
            assert (await client.delete("/logs")).status == 200
            assert await seen() == ""
            running.write("after 640192\n")
            assert await seen() == "after 640192\n", "the log goes on from the start of the file"


def test_cleared_log_keeps_the_older_one():
    folder = Path(tempfile.mkdtemp())
    live, old = folder / "live.log", folder / "old.log"
    old.write_text("history 640192", "utf-8")
    with open(live, "a", encoding="utf-8", buffering=1) as file:
        log = main.Stamped(file, old)
        log.write("x" * (main.LIMIT - 1000) + "\n")
        os.truncate(live, 0)
        for _ in range(100):
            log.write("y" * 50 + "\n")
        assert old.read_text("utf-8") == "history 640192", "a log emptied by hand is not full"
        log.write("z" * main.LIMIT + "\n")
        assert "history" not in old.read_text("utf-8") and live.stat().st_size == 0


log_path = Path(tempfile.mkdtemp()) / "dashhub.log"
old_path = log_path.with_suffix(".old.log")
with mock.patch.object(main, "LIMIT", 200), open(log_path, "a", encoding="utf-8", buffering=1) as stream:
    log = main.Stamped(stream, old_path)
    log.write("first " + "x" * 200 + "\n")
    log.write("last\n")
assert "first" in old_path.read_text(encoding="utf-8")
assert log_path.read_text(encoding="utf-8").endswith(" last\n") and "first" not in log_path.read_text(encoding="utf-8")

if __name__ == "__main__":
    asyncio.run(test_clear())
    test_cleared_log_keeps_the_older_one()
    print("ok")
