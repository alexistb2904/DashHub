import sys

from pathlib import Path

SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))

from dashhub.platform import appearance

assert appearance.hex_color(76, 74, 72) == "#4c4a48"

assert appearance.mac_accent("4\n") == "#007aff"
assert appearance.mac_accent("-1\n") == "#8e8e93"
assert appearance.mac_accent(None) == "#007aff", "no AppleAccentColor is the default blue"
assert appearance.mac_accent("9") == "#007aff"

assert appearance.portal_accent("(<(0.20784313725490197, 0.51764705882352946, 0.89411764705882357)>,)\n") == "#3584e4"
assert appearance.portal_accent("(<<(0.2, 0.5, 1.0)>>,)\n") == "#3380ff", "the older Read wraps the value once more"
assert appearance.portal_accent("(<(-1.0, -1.0, -1.0)>,)\n") is None, "out of range means no accent"
assert appearance.portal_accent("(<(1e-05, 0.5, 1.0)>,)\n") == "#0080ff"
assert appearance.portal_accent(None) is None

assert appearance.portal_scheme("(<uint32 1>,)\n") is False
assert appearance.portal_scheme("(<<uint32 2>>,)\n") is True
assert appearance.portal_scheme("(<uint32 0>,)\n") is None
assert appearance.portal_scheme(None) is None

assert appearance.kde_accent("[General]\nAccentColor=61,174,233\n\n[KDE]\nLookAndFeelPackage=x\n") == "#3daee9"
assert appearance.kde_accent("[General]\nColorScheme=BreezeDark\n") is None
assert appearance.kde_accent("not ini") is None

now = appearance.read()
assert now["os"] in ("Windows", "macOS", "Linux")
if sys.platform == "win32":
    assert now.get("accent", "#000000").startswith("#") and len(now.get("accent", "#000000")) == 7

print("appearance: ok", now)
