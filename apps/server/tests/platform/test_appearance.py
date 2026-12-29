import asyncio
import os
import sys
from pathlib import Path
from unittest.mock import AsyncMock, patch

SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))

from dashhub.platform import appearance
from dashhub.platform.linux import dbus

assert appearance.hex_color(76, 74, 72) == "#4c4a48"

assert appearance.mac_accent("4\n") == "#007aff"
assert appearance.mac_accent("-1\n") == "#8e8e93"
assert appearance.mac_accent(None) == "#007aff", "no AppleAccentColor is the default blue"
assert appearance.mac_accent("9") == "#007aff"

assert appearance.portal_accent("(<(0.20784313725490197, 0.51764705882352946, 0.89411764705882357)>,)\n") == "#3584e4"
assert appearance.portal_accent("(<<(0.2, 0.5, 1.0)>>,)\n") == "#3380ff", "the older Read wraps the value once more"
assert appearance.portal_accent("(<(-1.0, -1.0, -1.0)>,)\n") is None, "out of range means no accent"
assert appearance.portal_accent("(<(1e-05, 0.5, 1.0)>,)\n") == "#0080ff"
assert appearance.portal_accent(None) is None

assert appearance.portal_scheme("(<uint32 1>,)\n") is False
assert appearance.portal_scheme("(<<uint32 2>>,)\n") is True
assert appearance.portal_scheme("(<uint32 0>,)\n") is None
assert appearance.portal_scheme(None) is None

assert appearance.kde_accent("[General]\nAccentColor=61,174,233\n\n[KDE]\nLookAndFeelPackage=x\n") == "#3daee9"
assert appearance.kde_accent("[General]\nColorScheme=BreezeDark\n") is None
assert appearance.kde_accent("not ini") is None



async def portal(known):
    """The answers of a portal that has these methods and settings, and what it was asked."""
    asked = []

    async def call(dest, path, interface, method, signature, body):
        asked.append((method, body[1]))
        if (answer := known.get(method, {}).get(body[1])) is None:
            raise RuntimeError("UnknownMethod")
        return [answer]

    appearance._methods[:] = ["ReadOne", "Read"]
    with patch.object(sys, "platform", "linux"), patch.dict(os.environ, DBUS_SESSION_BUS_ADDRESS="unix:path=/x"), \
         patch.object(dbus, "bus", AsyncMock()), patch.object(dbus, "call", call):
        return await appearance.from_portal(), asked


A, S = "accent-color", "color-scheme"
assert asyncio.run(portal({"ReadOne": {A: (0.2, 0.5, 1.0), S: 1}})) == (("#3380ff", False), [("ReadOne", A), ("ReadOne", S)])
assert asyncio.run(portal({"Read": {A: (0.2, 0.5, 1.0), S: 2}})) == (("#3380ff", True), [("ReadOne", A), ("Read", A), ("Read", S)])
assert asyncio.run(portal({"ReadOne": {A: (-1.0, -1.0, -1.0), S: 0}}))[0] == (None, None)
assert asyncio.run(portal({"ReadOne": {A: "red", S: "dark"}}))[0] == (None, None)
assert asyncio.run(portal({}))[0] == (None, None), "a portal without them is not asked again with gdbus"
with patch.object(sys, "platform", "linux"), patch.dict(os.environ, DBUS_SESSION_BUS_ADDRESS="unix:path=/x"), \
     patch.object(dbus, "bus", AsyncMock(side_effect=OSError)):
    assert asyncio.run(appearance.from_portal()) is None, "without the session bus, gdbus is asked as before"
with patch.object(appearance, "_run", side_effect=AssertionError("no program is started")):
    out = appearance._linux(("#3380ff", False))
assert out == {"os": "Linux", "accent": "#3380ff", "light": False}

now = appearance.read()
assert now["os"] in ("Windows", "macOS", "Linux")
if sys.platform == "win32":
    assert now.get("accent", "#000000").startswith("#") and len(now.get("accent", "#000000")) == 7

print("appearance: ok", now)
