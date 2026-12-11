import sys

from .brightness import Brightness
from .feeds import Feeds
from .flow import Flow
from .sound import Sound
from .system import System
from .timers import Timers

BUILTIN = [Flow, Sound, System, Timers, Feeds, Brightness]
if sys.platform == "win32":
    from .inputs import Keyboard, Mouse
    from ..windows.builtin import Windows

    BUILTIN[1:1] = [Windows, Keyboard, Mouse]
elif sys.platform.startswith("linux"):
    from .inputs import Keyboard, Mouse
    from ..linux.builtin import Linux

    BUILTIN[1:1] = [Linux, Keyboard, Mouse]

elif sys.platform == "darwin":
    from .inputs import Keyboard, Mouse
    from ..macos.builtin import MacOS

    BUILTIN[1:1] = [MacOS, Keyboard, Mouse]
