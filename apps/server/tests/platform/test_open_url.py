import os
import sys
from pathlib import Path
from unittest.mock import patch

SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))

from dashhub.platform import xdg  # noqa: E402

URL = "https://example.com/a?b=1&c=2"
for system, expected in (("linux", ["xdg-open", URL]), ("darwin", ["open", URL]), ("win32", URL)):
    opened = []
    with patch.object(sys, "platform", system), patch.object(xdg, "spawn", opened.append), patch.object(os, "startfile", opened.append, create=True):
        xdg.open_url(URL)
    assert opened == [expected], (system, opened)
print("ok")
