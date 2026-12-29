import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

SERVER = Path(__file__).resolve().parents[2]
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(SERVER))

from dashhub.extensions.host import Host  # noqa: E402


def status_of(value):
    def status():
        if isinstance(value, Exception):
            raise value
        return value
    return Host._status(SimpleNamespace(enabled=lambda _: True, running={"x"}), SimpleNamespace(id="x", status=status))


no_status = {"status": None, "status_level": None, "status_field": None}
assert status_of("Ready") == {**no_status, "status": "Ready"}
assert status_of(("error", "Wrong password", "password")) == {"status": "Wrong password", "status_level": "error", "status_field": "password"}
assert status_of(["warn", "Connecting"]) == {**no_status, "status": "Connecting", "status_level": "warn"}
assert status_of(("<b>", "text", {"x": 1})) == {**no_status, "status": "text"}, "an unknown level or setting is dropped"
for bad in ((), ("warn",), ("warn", None), ("error", {"html": "<img>"}), {"a": 1}, 7, None):
    assert status_of(bad) == no_status, bad
assert status_of(RuntimeError("boom")) == {**no_status, "status": "boom", "status_level": "error"}, "a status that raises is that extension's error"
asleep = SimpleNamespace(id="x", status=lambda: (_ for _ in ()).throw(AttributeError("problems")))
assert Host._status(SimpleNamespace(enabled=lambda _: True, running=set()), asleep) == no_status, "an asleep extension that never started shows no error"

print("extension status: ok")
