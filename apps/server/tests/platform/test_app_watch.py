"""Flatpak is only asked for the programs it can name."""
import asyncio
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

SERVER = Path(__file__).resolve().parents[2]
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(SERVER))

if sys.platform == "win32":
    sys.modules["fcntl"] = mock.MagicMock()

from dashhub.platform.linux import builtin  # noqa: E402


async def main():
    linux = builtin.Linux.__new__(builtin.Linux)
    linux.host, linux.pc_start = SimpleNamespace(deck={}), mock.AsyncMock()
    with mock.patch.object(builtin.elevate, "watch"):
        await linux.start()
    with mock.patch.object(builtin, "_app_list", lambda: [{"flatpak": "org.mozilla.firefox"}]), \
         mock.patch.object(builtin.focus, "programs", lambda: {1: "firefox"}), \
         mock.patch.object(builtin, "flatpaks_running", return_value={"org.mozilla.firefox"}) as asked:
        async def lit(name):
            asked.reset_mock()
            page = {"id": "p", "widgets": [{"id": "w", "type": "button", "actions": [{"do": "windows.app", "process": name}]}]}
            return await linux.apps.state({"pages": [page]}), asked.call_count

        assert await lit("firefox") == ({"firefox": True}, 0)
        assert await lit("org.mozilla.firefox") == ({"org.mozilla.firefox": True}, 1)
        asked.reset_mock()
        assert builtin.running_processes() == {"firefox", "org.mozilla.firefox"} and asked.call_count == 1

asyncio.run(main())
print("app watch: ok")
