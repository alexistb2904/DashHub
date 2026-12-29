import os
import sys
import tempfile
from pathlib import Path

SERVER = Path(__file__).resolve().parents[2]
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(SERVER))

from dashhub.core.updates import newest_server  # noqa: E402
from dashhub.extensions.market import app_version  # noqa: E402

assert newest_server([{"tag_name": "v9.0.0"}, {"tag_name": "server-v1.9.0", "body": "a"}, {"tag_name": "server-v1.10.0", "body": "b"},
                      {"tag_name": "server-v2.0.0", "prerelease": True}, {"tag_name": "server-v3.0.0", "draft": True}]) == ("1.10.0", "b"), \
    "the newest published server release, by number, ignoring the desktop's"
assert newest_server([{"tag_name": "v1.0.0"}]) is None
assert app_version({"server": True, "current": "1.0.0"}) != "1.0.0", "extensions are matched against the engine, not the server's own number"

print("updates: ok")
