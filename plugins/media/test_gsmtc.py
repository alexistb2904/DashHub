"""The media session of Windows: a song without a timeline is still read. winsdk is faked, so it runs on every system.

Run: python plugins/media/test_gsmtc.py
"""
import asyncio
import datetime as dt
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parent))
control = MagicMock()
sys.modules.update({name: MagicMock() for name in ("winsdk", "winsdk.windows", "winsdk.windows.media", "winsdk.windows.storage", "winsdk.windows.storage.streams")})
sys.modules["winsdk.windows.media.control"] = control

import gsmtc  # noqa: E402


async def read(timeline):
    async def properties():
        return SimpleNamespace(title="Song", artist="Singer")

    session = MagicMock(source_app_user_model_id="Player.exe", try_get_media_properties_async=properties)
    session.get_timeline_properties.return_value = timeline
    session.get_playback_info.return_value.playback_status = control.GlobalSystemMediaTransportControlsSessionPlaybackStatus.PLAYING
    backend = gsmtc.Backend(lambda: None)
    backend.manager = MagicMock()
    backend.manager.get_sessions.return_value = [session]
    return await backend.read("player")


found = asyncio.run(read(None))
assert found == {"title": "Song", "artist": "Singer", "playing": True, "pos": 0, "dur": 0, "app": "player.exe"}, found

started = dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=5)
found = asyncio.run(read(SimpleNamespace(position=dt.timedelta(seconds=10), end_time=dt.timedelta(seconds=200), last_updated_time=started)))
assert 15 <= found["pos"] < 60 and found["dur"] == 200, found
print("gsmtc: ok")
