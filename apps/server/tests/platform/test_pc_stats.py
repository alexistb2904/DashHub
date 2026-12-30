import asyncio
import ctypes
import os
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace as NS

SERVER = Path(__file__).resolve().parents[2]
os.environ.setdefault("DASHHUB_DATA", tempfile.mkdtemp())
sys.path.insert(0, str(SERVER))

from dashhub.builtin import power, processes, system  # noqa: E402
from dashhub.builtin.processes import ProcessEntry, Processes, parse_stat, parse_windows  # noqa: E402
from dashhub.extensions.usage import Usage  # noqa: E402

line = b"1234 (Web Content (x)) S 1 1234 1234 0 -1 4194560 2000 0 0 0 250 150 0 0 20 0 30 0 100 900000 5000 18446744073709551615"
assert parse_stat(line, 100, 4096) == ("Web Content (x)", 4.0, 5000 * 4096), "the name may hold spaces and brackets"
kernel = b"7 (kworker/0:1) I 2 0 0 0 -1 69238880 0 0 0 0 9 3 0 0 20 0 1 0 50 0 0 18446744073709551615"
assert parse_stat(kernel, 100, 4096) is None, "kernel threads are left out"

if ctypes.sizeof(ctypes.c_void_p) == 8:
    assert ProcessEntry.image.offset == 56 and ProcessEntry.pid.offset == 80 and ProcessEntry.working_set.offset == 144, \
        "the layout matches SYSTEM_PROCESS_INFORMATION on 64-bit Windows"


def windows_buffer(entries):
    size = ctypes.sizeof(ProcessEntry)
    stride = size + 64
    buffer = ctypes.create_string_buffer(stride * len(entries))
    for i, (pid, name, seconds, memory) in enumerate(entries):
        entry = ProcessEntry.from_buffer(buffer, i * stride)
        text = name.encode("utf-16-le")
        ctypes.memmove(ctypes.addressof(buffer) + i * stride + size, text, len(text))
        entry.pid, entry.user, entry.kernel, entry.private_working_set = pid, int(seconds * 1e7) - 10, 10, memory
        entry.image.length, entry.image.buffer = len(text), ctypes.addressof(buffer) + i * stride + size
        entry.next = stride if i < len(entries) - 1 else 0
    return buffer


rows = list(parse_windows(windows_buffer([(0, "", 99, 0), (4, "System", 2.5, 1 << 20), (812, "chrome.exe", 3, 300 << 20)])))
assert rows == [(4, "System", 2.5, 1 << 20), (812, "chrome.exe", 3.0, 300 << 20)], rows

samples = iter([
    [(1, "chrome", 10.0, 100 << 20), (2, "chrome", 5.0, 200 << 20), (3, "obs", 1.0, 50 << 20), (4, "zombie", 0.0, 0)],
    [(1, "chrome", 11.0, 100 << 20), (2, "chrome", 5.5, 200 << 20), (3, "obs", 3.0, 60 << 20), (4, "reused", 9.0, 1 << 20)],
])
table = Processes(lambda: next(samples))
table.cores = 2
ready, by_cpu, by_ram = table.read(2)
assert not ready and all(e["cpu"] == 0 for e in by_cpu), "the first look only remembers the times"
table.at -= 1.0
ready, by_cpu, by_ram = table.read(2)
assert ready
assert by_cpu[0]["name"] == "obs" and 95 <= by_cpu[0]["cpu"] <= 100, "a share of the whole machine, never above 100"
assert by_cpu[1]["name"] == "chrome" and by_cpu[1]["count"] == 2 and 70 <= by_cpu[1]["cpu"] <= 75, by_cpu
assert by_ram[0] == {**by_ram[0], "name": "chrome", "ram_mb": 300}
assert all(e["name"] != "reused" or e["cpu"] == 0 for e in by_cpu + by_ram), "a pid taken by another program starts again"

real = Processes()
real.read(5)
time.sleep(0.3)
ready, by_cpu, by_ram = real.read(5)
assert ready and by_ram and by_ram[0]["ram_mb"] > 0, by_ram
own = {e["name"] for e in real.read(500)[2]}
assert any(name.lower().startswith("python") for name in own), "this test is listed"
if sys.platform == "win32":
    import psutil

    names = {(p.info["name"] or "").lower() for p in psutil.process_iter(["name"])}
    assert isinstance(real.table, processes.WindowsTable), "Windows reads every process in one call"
    assert len({name.lower() for name in own} & names) >= len(own) * 0.8, (own, names)

root = Path(tempfile.mkdtemp())
for zone, name, energy in (("zone0", "package-0", 1_000_000), ("zone0-0", "core", 5), ("zone1", "dram", 7)):
    (root / zone).mkdir()
    (root / zone / "name").write_text(name)
    (root / zone / "energy_uj").write_text(str(energy))
    (root / zone / "max_energy_range_uj").write_text("10000000")
rapl = power.RaplPower(str(root / "zone*"))
assert len(rapl.zones) == 1 and rapl.read() is None
rapl.last = (rapl.last[0] - 2, [9_000_000])
(root / "zone0" / "energy_uj").write_text("1000000")
assert rapl.read() == 1.0, "the counter wraps at its range: 2 J over 2 s"
assert power.RaplPower(str(root / "missing*")).read() is None

assert power.monitor_values([("/amdcpu/0/temperature/2", "Core (Tctl/Tdie)", "Temperature", 64.6), ("/amdcpu/0/power/0", "Package", "Power", 41.234),
                             ("/gpu-nvidia/0/temperature/0", "GPU Core", "Temperature", 70), ("/amdcpu/0/temperature/3", "CCD1", "Temperature", 0)]) \
    == {"cpu_temp": 65, "cpu_watts": 41.2}
assert power.monitor_values([("/intelcpu/0/temperature/0", "CPU Core #1", "Temperature", 55.0), ("/intelcpu/0/temperature/1", "CPU Core #2", "Temperature", 60.0)]) \
    == {"cpu_temp": 60}
assert power.monitor_values([]) == {}

card = Path(tempfile.mkdtemp())
(card / "hwmon" / "hwmon3").mkdir(parents=True)
for name, value in (("power1_average", "87500000"), ("power1_cap", "220000000"), ("freq1_input", "2450000000")):
    (card / "hwmon" / "hwmon3" / name).write_text(value)
assert power.amd_power(str(card)) == {"gpu_watts": 87.5, "gpu_watts_max": 220, "gpu_mhz": 2450}

state = power.battery()
assert state == {} or (0 <= state["pc_battery"] <= 100 and isinstance(state["on_battery"], bool)), state

assert [system.slug(n) for n in ("C:", "/", "/mnt/data", "Wi-Fi", "Connexion réseau 2", "vEthernet (WSL)")] == \
    ["c", "root", "mnt_data", "wi_fi", "connexion_r_seau_2", "vethernet_wsl"]

real_psutil = system.psutil
system.psutil = NS(sensors_temperatures=lambda: {"acpitz": [NS(current=27.8)], "k10temp": [NS(current=61.4), NS(current=58.0)]},
                   sensors_fans=lambda: {"nct6798": [NS(current=0), NS(current=1180)]})
assert system.board_sensors() == {"cpu_temp": 61, "fan_rpm": 1180}
system.psutil = NS()
assert system.board_sensors() == {}
system.psutil = real_psutil


def fake_host(deck, editing=False):
    host = NS(deck=deck, plugins={}, clients=set(), enabled=lambda p: True, kick=lambda pid=None: None)
    host.usage = Usage(host)
    host.usage.refresh()
    host.usage.editing = lambda: editing
    return host


async def extras(deck, editing=False, passes=1):
    probe = system.System.__new__(system.System)
    probe.host = fake_host(deck, editing)
    probe.processes = probe.clock = probe.monitor = probe.linux_gpu = probe.reader = None
    probe.rapl = power.RaplPower(str(root / "zone*"))
    probe.disk_activity = power.DiskActivity()
    probe.top, probe.top_at, probe.monitored, probe.monitor_at = {}, 0.0, {}, -system.PROCESS_EVERY
    out = {}
    for i in range(passes):
        out = {}
        await probe._extras(out)
        probe.top_at = 0.0
        await asyncio.sleep(0.25)
    return probe, out


page = lambda *widgets: {"pages": [{"widgets": list(widgets)}], "automations": []}
probe, out = asyncio.run(extras(page({"type": "system.stats", "metrics": ["cpu", "ram"]})))
assert not {"cores_load", "top_cpu", "top_ram", "cpu_mhz", "disk_read", "pc_battery"} & set(out), "nothing extra is read unless shown"
assert probe.processes is None and "system" not in probe.host.usage.kept

probe, out = asyncio.run(extras(page({"type": "system.top"}, {"type": "system.cores"}), passes=2))
assert out["top_cpu"] and out["top_ram"] and len(out["top_cpu"]) <= system.TOP
assert len(out["cores_load"]) == len(system.psutil.cpu_percent(percpu=True)) and out["core_max"] == max(out["cores_load"])
assert "disk_read" not in out

probe, out = asyncio.run(extras(page({"type": "system.stats", "metrics": ["disk_io", "cpu_mhz"]}), passes=2))
assert "disk_read" in out and "disk_write" in out and "top_cpu" not in out

probe, out = asyncio.run(extras({"pages": [], "automations": [
    {"id": "a", "enabled": True, "trigger": {"kind": "when", "conds": [{"path": "system.on_battery", "op": "true"}]}}]}))
assert "system" in probe.host.usage.kept, "an automation keeps the readings going without a screen"
assert "top_cpu" not in out
probe, out = asyncio.run(extras({"pages": [], "automations": [
    {"id": "a", "enabled": False, "trigger": {"kind": "when", "conds": [{"path": "system.cpu", "op": ">", "value": "9"}]}}]}))
assert "system" not in probe.host.usage.kept, "an automation that is off does not"

probe, out = asyncio.run(extras(page(), editing=True, passes=2))
assert "top_cpu" in out and "cores_load" in out, "the editor sees every variable it can pick"

print("pc stats: ok")
