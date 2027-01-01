import json
import os
import sys
import tempfile
from pathlib import Path

SERVER = Path(__file__).resolve().parents[2]
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(SERVER))

from dashhub.core.updates import Updates, newest_server  # noqa: E402
from dashhub.extensions.market import app_version  # noqa: E402

assert newest_server([{"tag_name": "v9.0.0"}, {"tag_name": "server-v1.9.0", "body": "a"}, {"tag_name": "server-v1.10.0", "body": "b"},
                      {"tag_name": "server-v2.0.0", "prerelease": True}, {"tag_name": "server-v3.0.0", "draft": True}]) == ("1.10.0", "b"), \
    "the newest published server release, by number, ignoring the desktop's"
assert newest_server([{"tag_name": "v1.0.0"}]) is None
assert app_version({"server": True, "current": "1.0.0"}) != "1.0.0", "extensions are matched against the engine, not the server's own number"

told, asked, sent = [], [], []
updates = Updates(True, told.append, lambda state: asked.append(state["latest"]), sent.append)
for status, latest in (("checking", None), ("error", None), ("available", "1.1.0"), ("downloading", "1.1.0")):
    updates.receive(json.dumps({"status": status, "latest": latest}))
assert not asked, "nothing to ask while the download runs, or when the check itself failed"
updates.receive(json.dumps({"status": "error", "latest": "1.1.0"}))
updates.receive(json.dumps({"status": "ready", "latest": "1.1.0"}))
assert asked == ["1.1.0"] and told == ["1.1.0"], "asked once for a version, a failed download included"
updates.receive(json.dumps({"status": "ready", "latest": "1.2.0"}))
assert asked == ["1.1.0", "1.2.0"]
assert updates.request("install") and '"install"' in sent[-1]

print("updates: ok")
