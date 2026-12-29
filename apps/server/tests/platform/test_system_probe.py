import os
import sys
import tempfile
from pathlib import Path
from unittest import mock

SERVER = Path(__file__).resolve().parents[2]
os.environ.setdefault("DASHHUB_DATA", tempfile.mkdtemp())
sys.path.insert(0, str(SERVER))

import psutil  # noqa: E402

from dashhub.platform import interfaces  # noqa: E402
from dashhub.builtin import system  # noqa: E402

ours, theirs = system.nic_counters(), psutil.net_io_counters(pernic=True)
assert set(system.up_nics()) & set(theirs) <= set(ours) <= set(theirs), (set(ours), set(theirs))
for name, (received, sent) in ours.items():
    assert abs(received - theirs[name].bytes_recv) < 50_000_000 and abs(sent - theirs[name].bytes_sent) < 50_000_000, name

total, cards = system.rates({"lan": (3_000_000, 500_000), "vpn": (10, 20), "new": (9_000_000, 0)}, {"lan": (1_000_000, 0), "vpn": (10, 20), "gone": (1, 1)}, 2)
assert total == (8.0, 2.0) and cards == {}, "an adapter that just came has no speed yet, and only those that are up are listed"
with mock.patch.object(system, "up_nics", lambda: {"lan": None, "vpn": None}):
    assert system.rates({"lan": (3_000_000, 500_000)}, {"lan": (1_000_000, 0)}, 2)[1] == {"lan": (8.0, 2.0)}

if sys.platform == "win32":
    import time

    from dashhub.platform.windows import load

    assert None not in system.up_nics().values(), "every adapter is known by its number"
    with mock.patch.object(system, "up_nics", lambda: {"gone": None}):
        assert set(system.nic_counters()) == set(theirs), "falls back to psutil when an adapter is unknown"
    with mock.patch.object(interfaces.psutil, "net_if_stats", side_effect=AssertionError("listed again")):
        assert interfaces.adapters() is interfaces.adapters(), "listed once while no address moves"
    listed = interfaces.adapters()
    with mock.patch.object(interfaces, "_signature", lambda: ["another address"]):
        assert interfaces.adapters() is not listed

    memory, (total, free) = psutil.virtual_memory(), load.memory()
    assert total == memory.total and abs(free - memory.available) < memory.total * 0.05
    assert abs(load.page_file() - psutil.swap_memory().percent) < 2
    cpu, busy = load.CpuLoad(), time.perf_counter() + 0.5
    while time.perf_counter() < busy:
        pass
    assert 100 / psutil.cpu_count() * 0.8 <= cpu.read() <= 100, "one core is busy"
    cards = load.Gpus()
    cards.read()
    time.sleep(0.05)
    assert all(0 <= share <= 200 and used >= 0 for share, used in cards.read().values())
print("system probe: ok")
