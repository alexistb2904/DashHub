import os
import struct
import sys
import tempfile
from pathlib import Path

SERVER = Path(__file__).resolve().parents[2]
os.environ.setdefault("DASHHUB_DATA", tempfile.mkdtemp())
sys.path.insert(0, str(SERVER))

from dashhub.media import fonts, photos  # noqa: E402


def font(family, style, typographic=None):
    records = [(1, family), (2, style), *([(16, typographic)] if typographic else [])]
    strings = b"".join(text.encode("utf-16-be") for _, text in records)
    table = struct.pack(">HHH", 0, len(records), 6 + 12 * len(records))
    at = 0
    for name_id, text in records:
        size = len(text.encode("utf-16-be"))
        table += struct.pack(">HHHHHH", 3, 1, 0x409, name_id, size, at)
        at += size
    table += strings
    return struct.pack(">IHHHH", 0x00010000, 1, 0, 0, 0) + struct.pack(">4sIII", b"name", 0, 28, len(table)) + table


folder = Path(tempfile.mkdtemp()).resolve()
(folder / "nested").mkdir()
(folder / "arcade-regular.ttf").write_bytes(font("Arcade Sans 4321", "Regular"))
(folder / "arcade-bold.ttf").write_bytes(font("Arcade Sans 4321", "Bold"))
(folder / "nested" / "Display.otf").write_bytes(font("Display", "Light", typographic="Grand Display 8765").replace(b"\x00\x01\x00\x00", b"OTTO", 1))
(folder / "broken.ttf").write_bytes(b"not a font at all 918273")
(folder / "notes.txt").write_bytes(font("Ignored", "Regular"))
fonts.folders = lambda: [folder, folder / "missing"]

found = fonts.installed()
assert set(found) == {"Arcade Sans 4321", "Grand Display 8765"}, found
assert found["Arcade Sans 4321"].name == "arcade-regular.ttf", "the regular style stands for its family"
assert fonts.find("arcade sans 4321") == "Arcade Sans 4321" and fonts.find("Nope") is None and fonts.find(None) is None
name = fonts.store("ARCADE SANS 4321")
assert name.endswith(".ttf") and photos.find(name).read_bytes() == (folder / "arcade-regular.ttf").read_bytes()
assert fonts.store("Grand Display 8765").endswith(".otf")
try:
    fonts.store("Not Installed 5566")
    raise AssertionError("a missing font is refused")
except LookupError:
    pass
assert fonts.installed() is found, "the folders are read again only when they change"
assert fonts.names(font("Bytes Font 1122", "Regular")) == ("Bytes Font 1122", "Regular") and fonts.names(b"wOF2junk") is None
print("fonts: ok")
