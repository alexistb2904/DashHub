import asyncio
import importlib.util
import os
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()

spec = importlib.util.spec_from_file_location("presentation_plugin", HERE / "plugin.py")
pr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pr)

sent = []
pr.press = sent.append


class Host:
    def __init__(self):
        self.state, self.notes, self.kicks = {}, [], 0

    def set_state(self, key, value):
        self.state[key] = value

    def notify(self, app, title, body="", sticky=False, **extra):
        self.notes.append((title, body, sticky, extra.get("kind")))

    def kick(self, *_):
        self.kicks += 1


async def fails(call, word):
    try:
        await call
    except RuntimeError as e:
        assert word in str(e), e
        return
    raise AssertionError("no error")


async def main():
    host = Host()
    plugin = pr.Presentation(host, HERE)
    await plugin.start()
    s = lambda: host.state["presentation"]  # noqa: E731

    await plugin.next()
    await plugin.previous()
    await plugin.black_screen()
    assert sent == ["pagedown", "pageup", "b"] and s()["black"] is True and s()["can_black"]
    await plugin.next()
    assert plugin.black is False

    plugin.config = {"app": "google"}
    sent.clear()
    await plugin.next()
    await plugin.previous()
    await plugin.black_screen()
    await plugin.black_screen()
    assert sent == ["right", "left", "b", "b"] and plugin.black is False

    plugin.config = {"app": "pdf"}
    sent.clear()
    await plugin.next()
    await plugin.previous()
    await fails(plugin.black_screen(), "black screen")
    assert sent == ["pagedown", "pageup"] and not (await plugin.poll())["can_black"]

    plugin.config = {"app": "keynote"}
    sent.clear()
    await plugin.next()
    await plugin.previous()
    await plugin.black_screen()
    assert sent == ["right", "left", "b"] and plugin.black is True
    await plugin.black_screen()

    plugin.config = {"app": "nonsense"}
    sent.clear()
    await plugin.next()
    assert sent == ["pagedown"]

    state = await plugin.poll()
    if sys.platform != "win32":
        assert state["slide"] is None and state["slides"] is None and state["notes"] is None

    plugin.show = {"slide": 3, "slides": 12, "notes": "Thank the team", "black": False}
    assert plugin._state()["slide"] == 3 and plugin.redact("presentation", plugin._state())["notes"] is None
    assert plugin.redact("presentation", plugin._state())["slides"] == 12
    plugin.show = None

    await plugin.timer(minutes=1)
    t = s()["timer"]
    assert t["ends"] and t["total"] == 60 and not t["over"]
    plugin.ends = time.time() + 0.05
    plugin._arm()
    await asyncio.sleep(0.2)
    t = s()["timer"]
    assert t["over"] and t["ends"] is None and host.notes == [("Time's up", "The talk reached its time.", True, "attention")]

    await plugin.timer(minutes=1)
    assert 55 < (s()["timer"]["ends"] / 1000 - time.time()) <= 60.01
    await plugin.timer(minutes=1)
    t = s()["timer"]
    assert t["ends"] is None and 58 <= t["left"] <= 60 and plugin.alarm is None
    await plugin.timer(minutes=5)
    assert s()["timer"]["ends"] and s()["timer"]["total"] == 60 and plugin.alarm
    await plugin.stop_timer()
    assert s()["timer"] == {"ends": None, "left": None, "total": None, "over": False} and plugin.alarm is None
    await plugin.timer(minutes=5000)
    assert s()["timer"]["total"] == 600 * 60
    await plugin.stop()
    assert len(host.notes) == 1

    deck = lambda wide: plugin.stream_deck({"type": "presentation.remote", "minutes": 5}, wide, 1)["faces"]  # noqa: E731
    plugin.config, plugin.total, plugin.ends, plugin.left = {}, None, None, None
    plugin.publish(plugin._state())
    one = deck(1)[0]
    assert [one[k][0]["do"] for k in ("do", "double", "hold")] == ["presentation.next", "presentation.previous", "presentation.black"]
    back, ahead, black, clock = deck(4)
    assert back["icon"] == "prev" and "hold" not in ahead and black["do"] == [{"do": "presentation.black"}]
    assert clock["do"] == [{"do": "presentation.timer", "minutes": 5}] and clock["text"] == "05:00"

    assert set(plugin.declared("action")) == {"next", "previous", "black", "timer", "stop_timer"}
    assert set(pr.Presentation.widgets[0]["may"]) == {f"presentation.{a}" for a in plugin.declared("action")}


class ComError(Exception):
    pass


def fake_com(app):
    def active(name):
        assert name == "PowerPoint.Application"
        if app is None:
            raise ComError()
        return app

    calls = []
    sys.modules["pythoncom"] = SimpleNamespace(com_error=ComError, CoInitialize=lambda: calls.append("in"), CoUninitialize=lambda: calls.append("out"))
    sys.modules["win32com.client"] = client = SimpleNamespace(GetActiveObject=active)
    sys.modules["win32com"] = SimpleNamespace(client=client)
    return calls


class Shows:
    def __init__(self, count):
        self.Count = count

    def __call__(self, index):
        assert index == 1
        slide = SimpleNamespace(SlideIndex=4, NotesPage=SimpleNamespace(Shapes=SimpleNamespace(Placeholders=Notes.placeholders)))
        return SimpleNamespace(View=SimpleNamespace(Slide=slide, State=3), Presentation=SimpleNamespace(Slides=SimpleNamespace(Count=9)))


class Notes:
    fail = False

    @staticmethod
    def placeholders(index):
        if Notes.fail:
            raise ComError()
        return SimpleNamespace(TextFrame=SimpleNamespace(TextRange=SimpleNamespace(Text="Say hi\rThen demo")))


calls = fake_com(None)
assert pr.powerpoint() is None and calls == ["in", "out"]
fake_com(SimpleNamespace(SlideShowWindows=Shows(0)))
assert pr.powerpoint() is None
calls = fake_com(SimpleNamespace(SlideShowWindows=Shows(1)))
assert pr.powerpoint() == {"slide": 4, "slides": 9, "notes": "Say hi\nThen demo", "black": True} and calls == ["in", "out"]
Notes.fail = True
assert pr.powerpoint()["notes"] == ""
for name in ("pythoncom", "win32com", "win32com.client"):
    del sys.modules[name]

assert pr.parse_show("3\t12\tFirst line\rSecond") == {"slide": 3, "slides": 12, "notes": "First line\nSecond", "black": None}
assert pr.parse_show("") is None and pr.parse_show("x\t2\t") is None and pr.parse_show("1\t4") == {"slide": 1, "slides": 4, "notes": "", "black": None}
if sys.platform == "darwin":
    shows = pr.MacShows()
    assert asyncio.run(shows.read("keynote")) is None and asyncio.run(shows.read("powerpoint")) is None
    assert asyncio.run(shows.read("pdf")) is None

asyncio.run(main())
print("presentation: ok")
