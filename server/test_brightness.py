import asyncio
from types import SimpleNamespace
from unittest.mock import patch

from dashhub.builtin import brightness


async def test_controls():
    actual = {"panel": 30, "external": 70, "unsupported": None}

    def displays(target=None, value=0, relative=False):
        chosen = actual.keys() if target in (None, "all") else (target,) if target in actual else ()
        out = {}
        for key in chosen:
            if target and actual[key] is not None:
                actual[key] = brightness.percentage(actual[key] + value if relative else value)
            out[key] = (key, actual[key], "core.brightness_unsupported")
        return out

    state = {}
    host = SimpleNamespace(set_state=state.__setitem__, kick=lambda *_: None)
    plugin = brightness.Brightness(host, None)
    with patch.object(brightness, "displays", displays):
        await plugin.start()
        assert (await plugin.poll())["levels"]["all"] == 0.5
        await plugin.level(0.9, "external")
        assert actual == {"panel": 30, "external": 90, "unsupported": None}
        await plugin.up()
        assert actual["panel"] == 40 and actual["external"] == 100
        await plugin.set_level("panel", -5)
        assert state["brightness"]["levels"]["panel"] == 0
        try:
            await plugin.down("unknown")
        except ValueError:
            pass
        else:
            raise AssertionError("an unknown display was accepted")


def test_mac_panel():
    class Panel:
        def __init__(self):
            self.levels = {1: 0.25, 2: None}

        def DisplayServicesCanChangeBrightness(self, display):
            return display in self.levels

        def DisplayServicesGetBrightness(self, display, out):
            if self.levels.get(display) is None:
                return 1000
            out._obj.value = self.levels[display]
            return 0

        def DisplayServicesSetBrightness(self, display, value):
            self.levels[display] = value
            return 0

    panel = Panel()
    assert brightness.panel_level(panel, 1) == 25
    assert brightness.panel_level(panel, 2) is None and brightness.panel_level(panel, 3) is None


test_mac_panel()
asyncio.run(test_controls())
print("brightness: ok")
