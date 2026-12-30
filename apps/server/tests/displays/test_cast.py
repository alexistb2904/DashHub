import os
import sys
import tempfile
import time
from pathlib import Path
from unittest import mock

SERVER = Path(__file__).resolve().parents[2]
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(SERVER))

from dashhub.displays.cast import APP_BACKDROP, DASHCAST_ID, CastKeeper, Unreachable, cast_url, shown  # noqa: E402
from dashhub.routes import preferences  # noqa: E402

assert shown({"profile": "p1"}) == "profile:p1" and shown({"pages": "a,b"}) == "pages:a,b" and shown({}) == ""


def keeper_on(app, page=None, show="", patient=False):
    dev = mock.Mock()
    dev.status = mock.Mock(app_id=app, display_name="Spotify")
    k = CastKeeper("192.168.1.20", "http://pc/", show, patient, lambda ip: page)
    k.loaded_at = 0
    k._device = lambda: dev
    k._load = mock.Mock()
    return k


k = keeper_on("SPOTIFY")
assert k.cast() and k._load.called and k.phase == "showing", "by default DashHub takes the screen back"
k = keeper_on("SPOTIFY", patient=True)
assert k.cast() and not k._load.called and k.phase == "waiting" and k.busy == "Spotify" and k.reason == "busy"
assert k.cast(force=True) and k._load.call_args.kwargs == {"quit_first": False}, "Cast again always switches"
k = keeper_on(APP_BACKDROP, patient=True)
assert k.cast() and k._load.called, "a free Hub gets the page even when patient"
k = keeper_on(DASHCAST_ID, page="profile:p1", show="profile:p1")
assert k.cast(force=True) and not k._load.called and k.reason is None, "a working DashHub page is left alone"
with mock.patch("dashhub.displays.cast.time.time") as clock:
    clock.return_value = 1000
    k = keeper_on(DASHCAST_ID)
    assert k.cast() and not k._load.called and k.reason == "loading", "after a night, the page has time to find the PC again"
    clock.return_value = 1050
    assert k.cast() and k._load.call_args.kwargs == {"quit_first": True}, "a dead page hears nothing: DashCast starts again"
    k.loaded_at = 1050
    clock.return_value = 1100
    assert k.cast() and k._load.call_count == 1, "it waits longer the second time"
    for clock.return_value in range(1140, 9000, 60):
        assert k.cast()
    assert k._load.call_count == 3 and k.reason == "missing", "a page nobody can see, such as behind Docker, is not restarted for ever"
    k.page = lambda ip: ""
    assert k.cast() and k.reason is None and k.relaunches == 0
    k.page = lambda ip: None
    assert k.cast() and k._load.call_count == 3
    clock.return_value += 50
    assert k.cast() and k._load.call_count == 4, "a page that was back can be started again"
k = keeper_on(DASHCAST_ID, page=None)
k.loaded_at = time.time()
assert k.cast() and not k._load.called and k.reason == "loading", "a page just loaded gets time to connect"
k = keeper_on(DASHCAST_ID)
k._device = mock.Mock(side_effect=Unreachable("x"))
assert not k.cast() and k.reason == "unreachable" and k.phase == "failed"
k = keeper_on(DASHCAST_ID)
assert not k.lost(False), "a screen just started gets time to connect"
k.sure_at = time.time() - 80
assert k.lost(False), "a screen nobody confirmed for over a minute counts as not connected"
assert not k.lost(True) and not k.lost(False), "a confirmed page resets the doubt"
k.sure_at = 0
assert k.recast() and not k.lost(False), "taking the screen back starts a new wait"

k = keeper_on(DASHCAST_ID, page="")
k.auto = False
dev = k._device()
assert k.uncast() and dev.quit_app.called and k.phase == "idle" and not k.leaving
assert k.cast() and k.cast(force=True) and not k._load.called and k.phase == "idle", "a check that was already waiting never relights a stopped screen"
k.auto = True
dev.quit_app.reset_mock()
assert k.uncast() and not dev.quit_app.called, "started again before the stop had its turn"
k = keeper_on("SPOTIFY")
k.auto = False
assert k.uncast() and not k._device().quit_app.called, "another app on the screen is left alone"
k = keeper_on(DASHCAST_ID)
k.auto, there = False, k._device
k._device = mock.Mock(side_effect=Unreachable("x"))
assert not k.uncast() and k.leaving and k.phase == "idle" and k.last_error is None, "off or out of reach: stopped all the same"
k._device, k.wake = there, mock.Mock(wait=lambda _: setattr(k, "stopped", True))
with mock.patch("dashhub.displays.cast.time.sleep"):
    k._loop()
assert there().quit_app.called and not k.leaving and not k._load.called, "the page left behind goes when the device is back"
k = CastKeeper("192.168.1.20", "http://pc/", paused=True)
k._device, k.wake = mock.Mock(), mock.Mock(wait=lambda _: setattr(k, "stopped", True))
with mock.patch("dashhub.displays.cast.time.sleep"):
    k.force_first = True
    k._loop()
assert not k._device.called and not k.snapshot()["auto"], "a stopped screen stays stopped after a restart, even when the address of DashHub changed"

assert cast_url("http://pc:4000/", "") == "http://pc:4000/"
assert cast_url("http://pc:4000/", "pages:ab12,cd34") == "http://pc:4000/?pages=ab12,cd34"
assert cast_url("http://pc:4000/", "profile:p1") == "http://pc:4000/?profile=p1"
assert cast_url("http://pc:4000/", "other:x") == "http://pc:4000/"
errors = []
casts = preferences._casts([{"ip": "192.168.1.20", "show": "profile:p1"}, {"ip": "192.168.1.20", "name": "Hub", "show": "<script>"},
                        {"ip": "192.168.1.21", "show": "pages:a,b"}, {"ip": "no pe"}], errors)
assert casts == [{"ip": "192.168.1.20", "name": "Hub", "show": "", "patient": False, "commands": True},
                 {"ip": "192.168.1.21", "name": "", "show": "pages:a,b", "patient": False, "commands": True}]
assert len(errors) == 1

print("cast: ok")
