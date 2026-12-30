import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "apps" / "server"), str(Path(__file__).parent)]

from plugin import class_kind, kind_of  # noqa: E402

for value, kind in ((0x280704, "watch"), (0x2508, "gamepad"), (0x244404, "headphones"), (0x2580, "mouse"), (0x2540, "keyboard"), (0x240414, "speaker"),
                    (0x5A020C, "smartphone"), (0, None)):
    assert class_kind(value) == kind, hex(value)

for name, known, kind in (("Buds3 Pro", "headphones", "earbuds"), ("AirPods Max", None, "headphones"), ("Galaxy Watch7", None, "watch"), ("Pixel Buds", None, "earbuds"),
                          ("MX Keys", None, "keyboard"), ("Logi POP Mouse", None, "mouse"), ("Mouse", "keyboard", "keyboard"), ("Thing", None, None)):
    assert kind_of(name, known) == kind, name
print("battery: ok")
