import io
import json
import sys
import tempfile
import zipfile
from pathlib import Path


SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))

from dashhub.extensions import market  # noqa: E402


def archive(files):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        for name, content in files.items():
            z.writestr(name, content)
    return buffer.getvalue()


def refused(data, slug="counter"):
    try:
        market.unpack(data, slug)
    except market.Refused as e:
        return str(e)
    return None


good = {"counter-v1.0.0/plugin.py": "x = 1", "counter-v1.0.0/dashhub.json": json.dumps({"id": "counter", "dashhub": "0.2.3"}),
        "counter-v1.0.0/locales/en.json": "{}"}
files = market.unpack(archive(good), "counter")
assert set(files) == {"plugin.py", "dashhub.json", "locales/en.json"}

assert refused(archive(good), "other") == "wrong_id"
assert refused(b"not a zip") == "bad_archive"
assert refused(archive({**good, "../evil.py": "x"})) == "bad_archive"
assert refused(archive({**good, "counter-v1.0.0/../../evil.py": "x"})) == "bad_archive"
assert refused(archive({**good, "/abs.py": "x"})) == "bad_archive"
assert refused(archive({**good, "C:/win.py": "x"})) == "bad_archive"
assert refused(archive({**good, "second/plugin.py": "x"})) == "bad_archive"
assert refused(archive({"top/plugin.py": "x"})) == "not_an_extension"
assert refused(archive({"top/plugin.py": "x", "top/dashhub.json": "oops"})) == "not_an_extension"

assert market.SLUG.match("my_plugin") and not market.SLUG.match("1abc") and not market.SLUG.match("a") and not market.SLUG.match("../x")
for name in ("weather", "My", "a-b"):
    try:
        market.check_slug(name)
        raise AssertionError(name)
    except market.Refused:
        pass

with tempfile.TemporaryDirectory() as root:
    root = Path(root)
    market.install(files, "counter", root)
    (root / "counter" / "stale.txt").write_text("old")
    market.install(files, "counter", root)
    assert sorted(p.name for p in root.iterdir()) == ["counter"]
    assert not (root / "counter" / "stale.txt").exists() and (root / "counter" / "plugin.py").read_text() == "x = 1"
    assert market.installed_tags(root) == {}
    market.install(files, "counter", root, tag="v1.2.0")
    (root / "manual").mkdir()
    (root / "manual" / market.RELEASE).write_text("[]")
    assert market.installed_tags(root) == {"counter": "v1.2.0"}

print("market ok")

files = market.unpack(archive(good))
assert "plugin.py" in files
assert refused(archive({"x/plugin.py": "x", "x/dashhub.json": json.dumps({"id": "Bad-Name"})}), None) == "bad_name"
assert refused(archive({"x/plugin.py": "x", "x/dashhub.json": "[]"}), None) == "not_an_extension"
