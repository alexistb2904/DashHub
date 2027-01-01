"""The media session of Windows: a song without a timeline is still read, and a listener is never removed. winsdk is faked, so it runs on every system.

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


async def two_readers():
    async def properties():
        return SimpleNamespace(title="Song", artist="Singer")

    def player(app):
        return MagicMock(source_app_user_model_id=app, try_get_media_properties_async=properties)

    told = []
    backend = gsmtc.Backend(lambda: told.append(1))
    spotify, browser = player("Spotify.exe"), player("Browser.exe")
    manager = MagicMock()
    manager.get_sessions.return_value = [spotify, browser]
    manager.get_current_session.return_value = browser

    async def request():
        return manager

    control.GlobalSystemMediaTransportControlsSessionManager.request_async = request
    for _ in range(3):
        assert (await backend.read("spotify"))["app"] == "spotify.exe"
        assert (await backend.read("applemusic"))["app"] == "browser.exe"
    for source in (manager.add_sessions_changed, spotify.add_playback_info_changed, browser.add_playback_info_changed):
        source.assert_called_once()
    removed = [name for source in (manager, spotify, browser) for name, *_ in source.method_calls if name.startswith("remove_")]
    assert not removed, f"removing a listener can freeze the whole server: {removed}"

    manager.get_sessions.return_value = [browser]
    await backend.read("spotify")
    again = player("Spotify.exe")
    manager.get_sessions.return_value = [again, browser]
    await backend.read("spotify")
    again.add_playback_info_changed.assert_called_once()

    callback = again.add_playback_info_changed.call_args.args[0]
    callback()
    await asyncio.sleep(0)
    assert told == [1]
    backend.reset()
    callback()
    await asyncio.sleep(0)
    assert told == [1], "nothing is told once it is closed"
    assert manager in gsmtc.MANAGERS, "freeing it can freeze the whole server"


asyncio.run(two_readers())
print("gsmtc: ok")
