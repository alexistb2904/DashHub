import json
import os
import sys
import tempfile
from pathlib import Path

SERVER = Path(__file__).resolve().parents[2]
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(SERVER))

from dashhub.core.paths import write_json  # noqa: E402
from dashhub.platform.focus import app_name  # noqa: E402
from dashhub.routes import base  # noqa: E402

assert base._sse("state", {"\udcd1": ["Привет\udcd1"]}) == 'event: state\ndata: {"?": ["Привет?"]}\n\n'.encode(), "a broken name must not cut the stream"
with tempfile.TemporaryDirectory() as broken:
    write_json(Path(broken) / "deck.json", {"app": "Привет\udcd1"})
    assert json.loads((Path(broken) / "deck.json").read_text("utf-8")) == {"app": "Привет?"}, "nor stop a save"
assert app_name("Телегра\udcd1") == "телегра" and app_name("Телеграм.app") == "телеграм"

print("text safety: ok")
