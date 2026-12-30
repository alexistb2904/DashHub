import sys

from ..core.paths import SERVER
from .brightness import Brightness
from .feeds import Feeds
from .flow import Flow
from .history import History
from .sound import Sound
from .system import System
from .timers import Timers

BUILTIN = [Flow, Sound, System, Timers, History, Feeds, Brightness]
if sys.platform == "win32":
    from .inputs import Keyboard, Mouse
    from ..platform.windows.builtin import Windows

    BUILTIN[1:1] = [Windows, Keyboard, Mouse]
elif sys.platform.startswith("linux"):
    from .inputs import Keyboard, Mouse
    from ..platform.linux.builtin import Linux

    BUILTIN[1:1] = [Linux, Keyboard, Mouse]

elif sys.platform == "darwin":
    from .inputs import Keyboard, Mouse
    from ..platform.macos.builtin import MacOS

    BUILTIN[1:1] = [MacOS, Keyboard, Mouse]

# A DashHub server runs without a desktop session: what needs one stays on the PCs linked to it.
SESSION_ONLY = {"media", "notifications", "clipboard", "battery", "discord", "voicemeeter", "sonar", "soundboard", "agents",
                "activity", "clips", "game_launcher", "mcp", "hwinfo", "sensors", "simracing", "wallpaperengine"}
if SERVER:
    BUILTIN = [Flow, Sound, System, Timers, History, Feeds]
