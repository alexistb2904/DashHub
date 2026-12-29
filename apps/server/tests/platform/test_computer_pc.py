import json
import os
import sys
import tempfile
from pathlib import Path

SERVER = Path(__file__).resolve().parents[2]
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(SERVER))

from dashhub.core import i18n  # noqa: E402
from dashhub.platform.pc import controls, sensors  # noqa: E402

i18n.set_language("en")


def parsing():
    assert sensors.parse_commands("# comment\nDisk Free = df -h /\n\nbad line\nload=uptime\nload = again\n=x\nname=") == {
        "disk_free": "df -h /", "load": "uptime"}
    assert len(sensors.parse_commands("\n".join(f"s{i}=echo" for i in range(50)))) == sensors.MAX_COMMANDS
    assert sensors.value_of("42\n") == 42 and sensors.value_of("3.5") == 3.5 and sensors.value_of("1,5") == 1.5
    assert sensors.value_of(" hello ") == "hello" and sensors.value_of("nan") == "nan" and sensors.value_of("x" * 500) == "x" * 200

    assert sensors.exe_label("C:#Program Files#Zoom#bin#Zoom.exe") == "Zoom"
    assert sensors.package_label("Microsoft.WindowsCamera_8wekyb3d8bbwe") == "WindowsCamera"

    sources = [{"index": 1, "name": "alsa_input.usb", "monitor_of_sink": None},
               {"index": 2, "name": "alsa_output.pci.monitor", "monitor_of_sink": "alsa_output.pci"}]
    outputs = [{"source": 1, "corked": False, "properties": {"application.name": "Discord", "application.process.id": "77"}},
               {"source": 2, "corked": False, "properties": {"application.name": "Visualizer"}},
               {"source": 1, "corked": True, "properties": {"application.name": "Paused"}},
               {"source": 1, "corked": False, "properties": {"application.name": "Self", "application.process.id": str(os.getpid())}},
               {"source": 1, "properties": {"application.process.binary": "obs"}}]
    assert sensors.recording_apps(outputs, sources) == ["Discord", "obs"]

    proc = Path(tempfile.mkdtemp())
    for pid, target, comm in (("100", "/dev/video0", "zoom"), ("200", "/dev/null", "bash"), ("300", "/dev/video2", "cheese")):
        (proc / pid / "fd").mkdir(parents=True)
        (proc / pid / "comm").write_text(comm + "\n")
        os.symlink(target, proc / pid / "fd" / "3")
    (proc / "self").mkdir()
    assert sensors.camera_pids(proc) == ["cheese", "zoom"]

    rfkill = json.dumps({"rfkilldevices": [{"type": "wlan", "soft": "blocked", "hard": "unblocked"},
                                           {"type": "bluetooth", "soft": "unblocked", "hard": "unblocked"}]})
    assert controls.rfkill_blocked(rfkill, "wlan") is True and controls.rfkill_blocked(rfkill, "bluetooth") is False
    assert controls.rfkill_blocked('{"rfkilldevices": []}', "wlan") is None
    assert controls.wanted_state("toggle", True) is False and controls.wanted_state("on", True) is True
    assert controls.wanted_state("off", False) is False
    ports = "Hardware Port: Thunderbolt Bridge\nDevice: bridge0\n\nHardware Port: Wi-Fi\nDevice: en0\nEthernet Address: x\n"
    assert controls.mac_wifi_device(ports) == "en0" and controls.mac_wifi_device("") is None
    inputs = [{"index": 5, "mute": True, "corked": True, "properties": {"application.name": "Firefox", "application.process.binary": "firefox"},
               "volume": {"front-left": {"value_percent": "40%"}, "front-right": {"value_percent": "60%"}}},
              {"index": 9, "mute": False, "corked": False, "properties": {"application.name": "Firefox"}, "volume": {"mono": {"value_percent": "80%"}}},
              {"index": 7, "mute": True, "corked": True, "properties": {"application.process.binary": "spotify"}, "volume": {}},
              {"index": 8, "properties": {}}]
    assert controls.sink_inputs(inputs) == {
        "firefox": {"name": "Firefox", "volume": 50, "indexes": [9, 5], "muted": False, "playing": True, "exe": "firefox"},
        "spotify": {"name": "spotify", "volume": 0, "indexes": [7], "muted": True, "playing": False, "exe": "spotify"}}


def consent():
    """A throwaway key in the place of the one where Windows notes who uses the microphone."""
    import winreg

    root, kept, reads = rf"Software\DashHubTest{os.getpid()}", sensors.CONSENT, []
    app = rf"{root}\microphone\NonPackaged\C:#a#zoom.exe"

    def stopped(at):
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, app) as key:
            winreg.SetValueEx(key, "LastUsedTimeStart", 0, winreg.REG_QWORD, 5)
            winreg.SetValueEx(key, "LastUsedTimeStop", 0, winreg.REG_QWORD, at)

    read = sensors._read_apps
    sensors.CONSENT, sensors._read_apps = root, lambda kind: (reads.append(kind), read(kind))[1]
    try:
        stopped(7)
        assert [sensors._windows_apps("microphone") for _ in range(3)] == [[], [], []] and len(reads) == 1, "read once while nothing changes"
        stopped(0)
        assert [sensors._windows_apps("microphone") for _ in range(3)] == [["zoom"]] * 3 and len(reads) == 2
        stopped(9)
        assert sensors._windows_apps("microphone") == []
        sensors._consents["microphone"]["until"] = 0
        assert sensors._windows_apps("microphone") == [] and len(reads) == 4, "and again after a while, whatever Windows said"
    finally:
        sensors.CONSENT, sensors._read_apps = kept, read
        sensors._consents.clear()
        for path in (app, rf"{root}\microphone\NonPackaged", rf"{root}\microphone", root):
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, path)


parsing()
if sys.platform == "win32":
    consent()
print("computer pc: ok")
