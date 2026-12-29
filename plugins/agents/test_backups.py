import itertools
import json
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "apps" / "server"), str(HERE.parent)]

home = tempfile.mkdtemp()
os.environ.update(HOME=home, USERPROFILE=home, DASHHUB_DATA=tempfile.mkdtemp())
for name in ("CLAUDE_CONFIG_DIR", "CODEX_HOME"):
    os.environ.pop(name, None)

from agents import install  # noqa: E402

path = install.config_path("claude")
assert path.is_relative_to(home), path
path.parent.mkdir(parents=True)
original = '{"model": "mine"}'
path.write_text(original, "utf-8")
others = [path.with_name(name) for name in (
    "settings.json.avant-dashhub-20261202-005812", "settings.json.avant-dashhub-1.txt", "settings.json.avant-dashhub-",
    "xsettings.json.avant-dashhub-1", "settings-json.avant-dashhub-1", "hooks.json.avant-dashhub-1", "settings.json.bak")]
for file in others:
    file.write_text("keep", "utf-8")


def backups():
    return sorted((f for f in path.parent.glob("settings.json.avant-dashhub-*") if f not in others),
                  key=lambda f: int(f.name.rsplit("-", 1)[1]))


# 98 upwards, so sorting the names as text would keep the wrong files.
with patch.object(install.time, "time_ns", side_effect=itertools.count(98)):
    for port in range(8000, 8020):
        assert not install.change_hooks(["claude"], port)
        assert len(backups()) <= install.RECENT_BACKUPS + 1
kept = backups()
assert [int(f.name.rsplit("-", 1)[1]) for f in kept] == [98, *range(113, 118)], kept
assert kept[0].read_text("utf-8") == original
assert all(file.read_text("utf-8") == "keep" for file in others)

with patch.object(install, "NamedTemporaryFile", side_effect=AssertionError("wrote an unchanged file")):
    install.save(path, json.loads(path.read_text("utf-8")))
    install.write(path, path.read_text("utf-8"))
    assert not install.change_hooks(["claude"], 8019)
assert backups() == kept

assert not install.change_hooks(["claude"], 8019, remove=True)
assert json.loads(path.read_text("utf-8")) == json.loads(original)
assert len(backups()) == install.RECENT_BACKUPS + 1

print("ok")
