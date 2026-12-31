import asyncio
import contextlib
import datetime as dt

from winsdk.windows.media.control import (
    GlobalSystemMediaTransportControlsSessionManager as MediaManager,
    GlobalSystemMediaTransportControlsSessionPlaybackStatus as Status,
)
from winsdk.windows.storage.streams import Buffer, InputStreamOptions


EVENTS = ("media_properties_changed", "playback_info_changed", "timeline_properties_changed")


class Backend:
    def __init__(self, changed):
        self.manager = self.app = None
        self.changed = changed
        self.loop = asyncio.get_running_loop()
        self.watched = []

    def reset(self):
        self._unwatch()
        self.manager = None

    def _listen(self, source, event, callback):
        # Windows calls back from a thread of its own.
        return source, event, getattr(source, f"add_{event}")(lambda *_: self.loop.call_soon_threadsafe(callback))

    def _unwatch(self):
        for source, event, token in self.watched:
            with contextlib.suppress(OSError):
                getattr(source, f"remove_{event}")(token)
        self.watched, self.app = [], None

    def _sessions_changed(self):
        self._unwatch()
        self.changed()

    def _watch(self, session):
        app = session and session.source_app_user_model_id
        if app == self.app and self.watched:
            return
        self._unwatch()
        self.app = app
        self.watched = [self._listen(self.manager, event, self._sessions_changed) for event in ("sessions_changed", "current_session_changed")]
        if session:
            self.watched += [self._listen(session, event, self.changed) for event in EVENTS]

    async def _session(self, prefer):
        if self.manager is None:
            self.manager = await MediaManager.request_async()
        prefer = (prefer or "").lower()
        sessions = list(self.manager.get_sessions())
        chosen = [s for s in sessions if prefer and prefer in s.source_app_user_model_id.lower()]
        return chosen[0] if chosen else self.manager.get_current_session()

    async def read(self, prefer):
        s = await self._session(prefer)
        self._watch(s)
        if s is None:
            return None
        p = await s.try_get_media_properties_async()
        t = s.get_timeline_properties()
        playing = s.get_playback_info().playback_status == Status.PLAYING
        # Windows gives no timeline at times, for example while the player changes song.
        pos, dur = (t.position.total_seconds(), t.end_time.total_seconds()) if t else (0, 0)
        if t and playing:
            pos += (dt.datetime.now(dt.timezone.utc) - t.last_updated_time).total_seconds()
        return {"title": p.title, "artist": p.artist, "playing": playing, "pos": pos, "dur": dur,
                "app": s.source_app_user_model_id.lower()}

    async def art(self, prefer):
        s = await self._session(prefer)
        p = s and await s.try_get_media_properties_async()
        if not p or p.thumbnail is None:
            return None
        stream = await p.thumbnail.open_read_async()
        buf = Buffer(stream.size)
        await stream.read_async(buf, buf.capacity, InputStreamOptions.READ_AHEAD)
        return bytes(memoryview(buf)), "image/png"

    async def toggle(self, prefer):
        s = await self._session(prefer)
        if s:
            await s.try_toggle_play_pause_async()

    async def next(self, prefer):
        s = await self._session(prefer)
        if s:
            await s.try_skip_next_async()

    async def prev(self, prefer):
        s = await self._session(prefer)
        if s:
            await s.try_skip_previous_async()

    async def seek(self, prefer, pos):
        s = await self._session(prefer)
        if s:
            await s.try_change_playback_position_async(int(max(float(pos), 0) * 10_000_000))
