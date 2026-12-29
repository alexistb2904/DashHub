import datetime
import os

os.environ.pop("TZ", None)

import sys
from pathlib import Path

SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))

from dashhub.automation.automations import clock_state  # noqa: E402

now = datetime.datetime(2026, 12, 16, 6, 5)
out = clock_state(now)
assert out["minute"] == 6 * 60 + 5 and out["time"] == "06:05" and out["weekday"] == 3, out
assert out["utc"].startswith("UTC") and len(out["utc"]) == 9, out
os.environ["TZ"] = "Europe/Paris"
assert clock_state(now)["zone"] == "Europe/Paris"
from dashhub.core import i18n  # noqa: E402

for language, chosen, shown in (("en", "auto", "7:05 PM"), ("fr", "auto", "19:05"), ("en", "24", "19:05"), ("fr", "12", "7:05 PM")):
    i18n.set_language(language)
    i18n.set_time_format(chosen)
    assert i18n.hour_minute(19, 5) == shown, (language, chosen, i18n.hour_minute(19, 5))
from dashhub.dashboard import deck  # noqa: E402

old = deck.clean({"pages": [{"widgets": [{"type": "clock", "hours": "12"},
                                         {"type": "stack", "children": [{"type": "worldclock", "hours": "24"}]}]}]})
kept, stack = old["pages"][0]["widgets"]
assert kept["hours"] == "12" and "hours" not in stack["children"][0], old
stack["children"][0]["hours"] = "24"
assert deck.clean(old)["pages"][0]["widgets"][1]["children"][0]["hours"] == "24", "a 24h chosen afterwards stays"
print("clock: ok")
