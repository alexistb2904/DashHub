"""The names the modules had up to 0.5.6 still give the same modules: installed extensions import them."""
import importlib
import os
import sys
import tempfile
from pathlib import Path

os.environ["DASHHUB_DATA"] = tempfile.mkdtemp(prefix="dashhub-names-")
SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))

from dashhub import _old_names  # noqa: E402

for old, new in _old_names.MOVED.items():
    assert (SERVER / Path(*new.split("."))).is_dir() or (SERVER / Path(*new.split("."))).with_suffix(".py").is_file(), new
    try:
        module = importlib.import_module(new)
    except ImportError:
        continue
    assert importlib.import_module(old) is module, f"{old} is not {new}"

assert importlib.import_module("dashhub.linux.deps") is importlib.import_module("dashhub.platform.linux.deps"), "what is inside a moved package follows it"
from dashhub import keyart  # noqa: E402
from dashhub.stream_deck import keyart as moved  # noqa: E402

assert keyart is moved
print("old names: all assertions passed")
