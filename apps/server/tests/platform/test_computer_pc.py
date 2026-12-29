import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
from dashhub.core import i18n
from dashhub.toolkit import mqtt  # noqa: E402
from dashhub.platform.activity_native import IdleSample  # noqa: E402
from dashhub.api import Plugin  # noqa: E402
from dashhub.platform.pc import bridge, controls, sensors  # noqa: E402
from dashhub.platform.pc.integration import PcIntegration  # noqa: E402

i18n.set_language("en")


class Pc(PcIntegration, Plugin):
    """The Computer extension's PC part alone: `base` stands for what the extension reads itself, and System's readings
    are in the host's state."""
    id = "windows"

    async def start(self):
        self.base = {"running": {}}
        await self.pc_start()

    async def poll(self):
        state = await self.pc_poll(dict(self.base))
        self.host.set_state(self.id, state)
        return state

    async def stop(self):
        await self.pc_stop()


class Host:
    def __init__(self):
        self.state, self.data, self.ran = {"system": {"cpu": 12, "cpu_temp": 51.5}}, Path(tempfile.mkdtemp()), []
        self.deck = {"pages": [], "sequences": [{"id": "s1", "name": "Movie night"}, {"id": "s2", "name": "Other"}]}

    def set_state(self, key, value):
        self.state[key] = value

    def kick(self, *_):
        pass

    def notify(self, *_, **__):
        pass

    async def run(self, actions):
        self.ran.append(actions)
        return {"client": [], "errors": []}


class Probe:
    def __init__(self):
        self.sample = IdleSample(10, False)

    async def read(self, threshold=None):
        return self.sample

    def close(self):
        pass


async def until(check, seconds=5):
    for _ in range(int(seconds * 50)):
        if check():
            return
        await asyncio.sleep(0.02)
    raise AssertionError("timed out")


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
        "firefox": {"name": "Firefox", "volume": 50, "indexes": [5, 9], "muted": False, "playing": True, "exe": "firefox"},
        "spotify": {"name": "spotify", "volume": 0, "indexes": [7], "muted": True, "playing": False, "exe": "spotify"}}


def discovery():
    assert bridge.node_id(" Alexis's PC ") == "alexis_s_pc" and bridge.node_id("") == "pc"
    state = {"system": {"cpu": 12, "drive": {"c": {"percent": 3}}}, "other": {"locked": True}}
    assert bridge.read(state, "system.cpu") == 12 and bridge.read(state, "system.drive.c.percent") == 3
    assert bridge.read(state, "system.gpu") is None and bridge.read(state, "nothing.x") is None
    assert bridge.payload("binary_sensor", True) == "ON" and bridge.payload("binary_sensor", False) == "OFF"
    assert bridge.payload("sensor", 51.5) == "51.5" and bridge.payload("sensor", 3) == "3" and bridge.payload("sensor", None) is None

    disc = bridge.Discovery("homeassistant/", "Desk PC", lambda key: key.upper())
    topic, config, state_topic = disc.sensor("cpu_temp", "sensor", "°C", "temperature")
    assert topic == "homeassistant/sensor/desk_pc/cpu_temp/config" and state_topic == "dashhub/desk_pc/cpu_temp/state"
    config = json.loads(config)
    assert config["name"] == "CPU_TEMP" and config["unique_id"] == "dashhub_desk_pc_cpu_temp"
    assert config["availability_topic"] == "dashhub/desk_pc/status" and config["device_class"] == "temperature"
    assert config["state_class"] == "measurement" and config["device"]["identifiers"] == ["dashhub_desk_pc"]
    topic, config, command = disc.button("lock", "mdi:lock")
    assert topic == "homeassistant/button/desk_pc/lock/config" and command == "dashhub/desk_pc/run/lock"
    assert json.loads(config)["payload_press"] == "PRESS"
    assert disc.pressed("dashhub/desk_pc/run/lock") == "lock" and disc.pressed("dashhub/other/run/lock") is None
    assert disc.pressed("dashhub/desk_pc/run/a/b") is None

    found = bridge.entities(disc, ["cpu", "mic", "nope"], ["lock", "format_disk"], ["load"], [("s1", "Movie night")])
    assert [e[0].split("/")[1:4] for e in found] == [["sensor", "desk_pc", "cpu"], ["binary_sensor", "desk_pc", "mic"],
                                                    ["sensor", "desk_pc", "command_load"], ["button", "desk_pc", "lock"],
                                                    ["button", "desk_pc", "sequence_s1"]]
    assert found[2][3] == ("sensor", "windows.commands.load") and found[3][3] == [{"do": "windows.lock"}]
    assert found[4][3] == [{"do": "flow.call", "sequence": "s1"}] and json.loads(found[4][1])["name"] == "Movie night"


def packets():
    plain = mqtt.connect_packet("id")
    willed = mqtt.connect_packet("id", "u", "p", will=("dashhub/pc/status", "offline", True))
    assert plain[9] == 0x02 and willed[9] == 0x80 | 0x40 | 0x20 | 0x04 | 0x02
    assert b"dashhub/pc/status" in willed and willed.index(b"offline") < willed.index(b"u\x00\x01p")
    assert mqtt.publish_packet("t", "x")[0] == 0x30 and mqtt.publish_packet("t", "x", retain=True)[0] == 0x31


class Broker:
    """Enough of a broker to watch what the plugin sends and to press its buttons."""

    def __init__(self):
        self.published, self.connects, self.writer = [], [], None

    async def serve(self):
        self.server = await asyncio.start_server(self.client, "127.0.0.1", 0)
        return self.server.sockets[0].getsockname()[1]

    async def client(self, reader, writer):
        self.writer = writer
        try:
            while True:
                kind, flags, body = await mqtt.read_packet(reader)
                if kind == mqtt.CONNECT:
                    self.connects.append(body)
                    writer.write(mqtt.packet(mqtt.CONNACK, b"\x00\x00"))
                elif kind == mqtt.SUBSCRIBE:
                    writer.write(mqtt.packet(mqtt.SUBACK, body[:2] + b"\x00"))
                elif kind == mqtt.PUBLISH:
                    topic, payload, _ = mqtt.parse_publish(flags, body)
                    self.published.append((topic, payload.decode(), bool(flags & 1)))
                elif kind == mqtt.PINGREQ:
                    writer.write(mqtt.packet(mqtt.PINGRESP))
                await writer.drain()
        except (asyncio.IncompleteReadError, ConnectionError, mqtt.MqttError):
            pass

    def press(self, topic, retain=False):
        self.writer.write(mqtt.publish_packet(topic, "PRESS", retain))

    def last(self, topic):
        values = [p for t, p, _ in self.published if t == topic]
        return values[-1] if values else None


async def plugin_flow():
    host = Host()
    plugin = Pc(host, None)
    plugin.config = {"away_after": 60, "commands": "answer = echo 42\nword = echo hello"}
    await plugin.start()
    plugin.probe = Probe()
    state = await plugin.poll()
    assert state["locked"] is False and state["idle"] == 10 and state["away"] is False and state["woke_at"] is None
    await until(lambda: host.state.get("windows", {}).get("commands") == {"answer": 42, "word": "hello"})
    assert plugin.hide_commands("windows", host.state["windows"])["commands"] == {}

    plugin.probe.sample = IdleSample(75, False, interrupted=True)
    state = await plugin.poll()
    assert state["away"] is True and state["woke_at"]
    woke = state["woke_at"]
    plugin.probe.sample = IdleSample(1, True, interrupted=True)
    state = await plugin.poll()
    assert state["away"] is True and state["locked"] is True and state["woke_at"] == woke
    plugin.power_changed("sleep")
    assert host.state["windows"]["slept_at"] and host.state["windows"]["running"] == {}
    assert not plugin.wanted() and plugin.watching() == ()

    broker = Broker()
    port = await broker.serve()
    plugin.config.update(ha=True, ha_host="127.0.0.1", ha_port=port, ha_name="Desk PC", ha_sensors=["cpu", "cpu_temp", "away", "gpu"],
                         ha_buttons=["lock"], ha_sequences=["s1"])
    await plugin.configure()
    assert plugin.wanted() and set(plugin.watching()) == {"system", "cpu", "cpu_temp", "windows", "away", "gpu"}
    await until(lambda: broker.last("dashhub/desk_pc/status") == "online")
    assert b"dashhub/desk_pc/status" in broker.connects[0]
    configs = {t: json.loads(p) for t, p, retained in broker.published if t.endswith("/config") and retained}
    assert set(configs) == {"homeassistant/sensor/desk_pc/cpu/config", "homeassistant/sensor/desk_pc/cpu_temp/config",
                            "homeassistant/binary_sensor/desk_pc/away/config", "homeassistant/sensor/desk_pc/gpu/config",
                            "homeassistant/sensor/desk_pc/command_answer/config", "homeassistant/sensor/desk_pc/command_word/config",
                            "homeassistant/button/desk_pc/lock/config", "homeassistant/button/desk_pc/sequence_s1/config"}
    assert configs["homeassistant/sensor/desk_pc/cpu/config"]["name"] == "CPU"
    assert configs["homeassistant/sensor/desk_pc/command_answer/config"]["name"] == "answer"
    await until(lambda: broker.last("dashhub/desk_pc/cpu/state") == "12")
    assert broker.last("dashhub/desk_pc/cpu_temp/state") == "51.5" and broker.last("dashhub/desk_pc/away/state") == "ON"
    assert broker.last("dashhub/desk_pc/command_answer/state") == "42" and broker.last("dashhub/desk_pc/gpu/state") is None

    count = len(broker.published)
    await plugin.poll()
    await asyncio.sleep(0.1)
    assert not [p for p in broker.published[count:] if p[0] == "dashhub/desk_pc/cpu/state"], "an unchanged value is sent once"
    host.state["system"]["cpu"] = 30
    await plugin.poll()
    await until(lambda: broker.last("dashhub/desk_pc/cpu/state") == "30")

    broker.press("dashhub/desk_pc/run/lock", retain=True)
    broker.press("dashhub/desk_pc/run/sequence_s1")
    broker.press("dashhub/desk_pc/run/format_disk")
    await until(lambda: host.ran)
    await asyncio.sleep(0.1)
    assert host.ran == [[{"do": "flow.call", "sequence": "s1"}]], "a retained or unknown press runs nothing"
    broker.press("dashhub/desk_pc/run/lock")
    await until(lambda: len(host.ran) == 2)
    assert host.ran[1] == [{"do": "windows.lock"}]

    count = len(broker.published)
    plugin.config.update(ha_sensors=["cpu"], ha_buttons=[], ha_sequences=[], commands="")
    await plugin.configure()
    assert ("dashhub/desk_pc/status", "offline", True) in broker.published[count:]
    await until(lambda: broker.published[-1][:2] == ("dashhub/desk_pc/cpu/state", "30"))
    removed = {t for t, p, retained in broker.published[count:] if p == "" and retained}
    assert removed == {"homeassistant/sensor/desk_pc/cpu_temp/config", "homeassistant/binary_sensor/desk_pc/away/config",
                       "homeassistant/sensor/desk_pc/gpu/config", "homeassistant/sensor/desk_pc/command_answer/config",
                       "homeassistant/sensor/desk_pc/command_word/config", "homeassistant/button/desk_pc/lock/config",
                       "homeassistant/button/desk_pc/sequence_s1/config"}

    plugin.config.update(ha=False)
    await plugin.configure()
    assert plugin.client is None and not plugin.wanted()
    await plugin.stop()
    broker.server.close()


async def mixer():
    found = {"spotify": {"name": "Spotify", "volume": 80, "muted": False, "playing": True, "exe": ""},
             "discord": {"name": "Discord", "volume": 40, "muted": True, "playing": True, "exe": ""},
             "steam": {"name": "steam", "volume": 100, "muted": False, "playing": False, "exe": ""}}
    sent, real = [], (controls.apps, controls.set_app_mute, controls.set_app_volume, controls.sys.platform)

    async def apps():
        return found

    async def set_mute(app, mute):
        if app not in found:
            raise RuntimeError("core.pc_app_not_playing")
        sent.append(("mute", app, mute))
        found[app]["muted"] = mute

    async def set_volume(app, level):
        sent.append(("volume", app, level))
        found[app]["volume"] = level

    controls.apps, controls.set_app_mute, controls.set_app_volume = apps, set_mute, set_volume
    host = Host()
    host.usage = type("Usage", (), {"reads": lambda self, pid, *keys, strict=False: "mixer" in keys, "changed": lambda self: None})()
    plugin = Pc(host, None)
    try:
        await plugin.start()
        plugin.probe = Probe()
        controls.sys.platform = "linux"
        state = await plugin.poll()
        assert state["mixer"] == [{"app": "discord", "name": "Discord", "volume": 0.4, "muted": True},
                                  {"app": "spotify", "name": "Spotify", "volume": 0.8, "muted": False}]
        assert state["apps"] == {"spotify": 0.8, "discord": 0.4, "steam": 1.0}
        assert state["app_muted"] == {"spotify": False, "discord": True, "steam": False}
        await plugin.app_mute("spotify")
        await plugin.app_mute("discord")
        await plugin.app_volume("spotify", 25)
        assert sent == [("mute", "spotify", True), ("mute", "discord", False), ("volume", "spotify", 25)]
        found["steam"]["playing"] = True
        state = await plugin.poll()
        assert [(c["app"], c["volume"], c["muted"]) for c in state["mixer"]] == [("discord", 0.4, False), ("spotify", 0.25, True), ("steam", 1.0, False)]
        try:
            await plugin.app_mute("nothing")
            raise AssertionError("no error")
        except RuntimeError as e:
            assert "isn't playing sound" in str(e), e
        meta = plugin.declared("control")["app_level"][0]
        assert meta["muted"] == "windows.app_muted.{app}" and meta["tap"] == "windows.app_mute"
        controls.sys.platform = "darwin"
        assert (await plugin.poll())["mixer"] is None
        await plugin.stop()
    finally:
        controls.apps, controls.set_app_mute, controls.set_app_volume, controls.sys.platform = real

    from dashhub.hosting.permissions import shared_state

    assert shared_state({"windows": {"volume": 0.5, "mixer": [], "app_muted": {}, "apps": {}}}) == {"windows": {"volume": 0.5}}
    assert next(w for w in PcIntegration.widgets if w["type"] == "windows.mixer")["may"] == ["windows.app_volume", "windows.app_mute"]


class FakeSession:
    def __init__(self, log, name, *state):
        self.log, self.name, self.state, self.pid = log, name, state, 1

    def read(self):
        return self.state

    def set(self, level=None, mute=None):
        if level is not None:
            self.state = (level, *self.state[1:])
            self.log.append(("volume", self.name, round(level * 100)))
        if mute is not None:
            self.log.append(("mute", self.name, mute))


def fake_playing(log):
    sessions = [FakeSession(log, "Spotify.exe", 0.8, False, True), FakeSession(log, "Discord.exe", 0.4, True, True),
                FakeSession(log, "Discord.exe", 0.4, True, True), FakeSession(log, "steam.exe", 1.0, False, False)]
    return lambda **_: [(s, SimpleNamespace(name=lambda s=s: s.name, exe=lambda: "")) for s in sessions]


def windows_sound():
    """The default devices are kept until Windows says that one changed, and found again when a kept one no longer answers."""
    from dashhub.platform.windows import sound

    kept, asked, real = sound.Sound(), [], sound.ask
    kept.enumerator = lambda: "devices"
    try:
        sound.ask = lambda call, *args: asked.append(args) or f"item {len(asked)}"
        speakers, before = kept.default(0)
        assert speakers.item == "item 1" and speakers.volume == speakers.volume == "item 2" and not before and kept.default(0) == (speakers, True)
        assert not kept.default(1)[1] and kept.default(0)[1] and len(asked) == 3, "the microphone is kept beside the speakers"
        assert not kept.default(0, 0)[1], "a change to the volume can ask again"
        this = sound.P(sound.c.addressof(kept.listener))
        sound.method(6, sound.w.DWORD, sound.w.DWORD, sound.P)(this, 0, 1, None)
        assert kept.changed and not kept.default(0)[1] and kept.default(0)[1], "Windows named another default device"
        out = sound.P()
        sound.method(0, sound.P, sound.P)(this, sound.NOTICES, sound.c.byref(out))
        assert out.value == this.value

        def job(device):
            jobs.append(device)
            if len(jobs) == 1:
                raise OSError("the device is gone")
            return device

        jobs = []
        assert kept.use(job) == jobs[1] != jobs[0]
        jobs, kept.changed = [], True
        try:
            kept.use(job)
            raise AssertionError("no error")
        except OSError:
            assert len(jobs) == 1, "a device that was just found is not tried twice"
    finally:
        sound.ask = real


SINK_INPUTS = [
    {"index": 1, "mute": False, "corked": False, "properties": {"application.name": "Spotify"}, "volume": {"front-left": {"value_percent": "80%"}}},
    {"index": 2, "mute": True, "corked": False, "properties": {"application.name": "Discord"}, "volume": {"front-left": {"value_percent": "40%"}}},
    {"index": 3, "mute": True, "corked": False, "properties": {"application.name": "Discord"}, "volume": {"front-left": {"value_percent": "40%"}}},
    {"index": 4, "mute": False, "corked": True, "properties": {"application.name": "steam"}, "volume": {"front-left": {"value_percent": "100%"}}},
]


async def app_groups():
    """A group or the other apps move by the same step, through the real Windows and Linux paths, and never change mute."""
    from dashhub.platform import xdg

    assert controls.spread({"a": 80, "b": 40}) == {"a": 0, "b": -40}
    assert controls.shifted({"a": 0, "b": -40}, 60) == {"a": 60, "b": 20}
    assert controls.shifted({"a": 0, "b": -40}, 100) == {"a": 100, "b": 60}
    assert controls.shifted({"a": 0, "b": -70}, 50) == {"a": 50, "b": 0}
    assert controls.shifted({"a": 0}, 140) == {"a": 100}

    real = (controls._run, controls.sys.platform, xdg.which, controls._playing)
    log = []

    async def run(*cmd, timeout=10):
        if cmd[:3] == ("pactl", "-f", "json"):
            return json.dumps(SINK_INPUTS)
        log.append(cmd[1:])
        return ""

    try:
        controls._run, xdg.which = run, lambda name: f"/usr/bin/{name}"
        for platform in ("linux", "win32"):
            log.clear()
            controls.sys.platform = platform
            if platform == "win32":
                controls._playing = fake_playing(log)
            plugin = Pc(Host(), None)
            await plugin.start()
            plugin.probe = Probe()

            await plugin.app_level(0.6, target="group", apps=["spotify", "discord", "gone_432197"])
            if platform == "linux":
                assert log == [("set-sink-input-volume", "1", "60%"), ("set-sink-input-volume", "2", "20%"),
                               ("set-sink-input-volume", "3", "20%")], log
            else:
                assert log == [("volume", "Spotify.exe", 60), ("volume", "Discord.exe", 20), ("volume", "Discord.exe", 20)], log
            assert plugin.data["apps"]["spotify"] == 0.6 and plugin.data["apps"]["discord"] == 0.2

            log.clear()
            await plugin.app_level(0.5, target="others", skip=["spotify"])
            touched = {entry[1] for entry in log}
            assert touched == ({"2", "3"} if platform == "linux" else {"Discord.exe"}), f"others: only the playing apps no slider sets: {log}"
            assert all("mute" not in entry[0] for entry in log), "moving a group never changes mute"

            log.clear()
            await plugin.app_level(0.3, app="spotify")
            assert len(log) == 1 and log[0][-1] in ("30%", 30), f"a slider for one app works as before: {log}"

            try:
                await plugin.app_level(0.5, target="others", skip=["spotify", "discord"])
                raise AssertionError("no error")
            except RuntimeError as e:
                assert "none of them is playing" in str(e), e
            await plugin.stop()
    finally:
        controls._run, controls.sys.platform, xdg.which, controls._playing = real

    mix = {"loud": {"name": "Loud", "volume": 80, "muted": False, "playing": True, "exe": ""},
           "soft": {"name": "Soft", "volume": 40, "muted": True, "playing": True, "exe": ""}}
    real = (controls.apps, controls.set_app_volume, controls.sys.platform)

    async def apps():
        return mix

    async def set_volume(app, level):
        mix[app]["volume"] = level

    try:
        controls.apps, controls.set_app_volume, controls.sys.platform = apps, set_volume, "linux"
        plugin = Pc(Host(), None)
        await plugin.start()
        group = {"target": "group", "apps": ["loud", "soft"]}
        await plugin.app_level(0.2, **group)
        assert (mix["loud"]["volume"], mix["soft"]["volume"]) == (20, 0)
        await plugin.app_level(0.8, **group)
        assert (mix["loud"]["volume"], mix["soft"]["volume"]) == (80, 40), "an app held at 0 gets its distance back"
        mix["soft"]["volume"] = 70
        await plugin.app_level(0.5, **group)
        assert (mix["loud"]["volume"], mix["soft"]["volume"]) == (50, 40), "a volume changed elsewhere sets the new mix"
        assert mix["soft"]["muted"] is True
        controls.sys.platform = "darwin"
        try:
            await plugin.app_level(0.5, **group)
            raise AssertionError("no error")
        except RuntimeError as e:
            assert "macOS" in str(e), e
        await plugin.stop()
    finally:
        controls.apps, controls.set_app_volume, controls.sys.platform = real

    from dashhub.dashboard import deck

    cfg = {"pages": [{"id": "p", "widgets": [
        {"id": "a", "type": "slider", "control": "windows.app_level", "app": "spotify"},
        {"id": "b", "type": "slider", "control": "windows.app_level", "target": "group", "apps": ["discord", "chrome"]},
        {"id": "c", "type": "slider", "control": "windows.app_level", "target": "others", "skip": ["evil_432197"]},
        {"id": "d", "type": "slider", "control": "windows.app_level", "app": "obs", "machine": "pc:other"},
        {"id": "e", "type": "stack", "children": [{"id": "f", "type": "button", "holdSlider": {"control": "windows.app_level", "app": "vlc"}}]},
        {"id": "g", "type": "slider", "control": "windows.volume"}]},
        {"id": "q", "widgets": [{"id": "h", "type": "slider", "control": "windows.app_level", "app": "teams"}]}]}
    widgets = {w["id"]: w for w in deck.tiles.every(cfg)}
    assert deck.with_others(cfg, "c", widgets["c"])["skip"] == ["chrome", "discord", "spotify", "vlc"], "same page, same PC, stacks and hold sliders included"
    assert "skip" not in deck.with_others(cfg, "a", {**widgets["a"], "skip": ["x"]}), "a saved skip is never trusted"
    assert deck.with_others(cfg, "f", {"control": "windows.app_level", "target": "others"})["skip"] == ["chrome", "discord", "spotify"]

    import types

    from dashhub.stream_deck import keyart

    meta = {"value": "windows.apps.{app}", "muted": "windows.app_muted.{app}", "pool": "windows.playing", "fields": [{"key": "target", "default": "app"}]}
    screen = types.SimpleNamespace(deck={}, mirror=types.SimpleNamespace(deck=cfg), controls={"windows.app_level": (meta, None)}, state={"windows": {
        "apps": {"spotify": 0.8, "discord": 0.4, "chrome": 0.9, "obs": 0.5}, "app_muted": {"spotify": True, "discord": True},
        "playing": ["chrome", "discord", "obs", "spotify"]}})
    level, muted, _ = keyart.level_of(screen, {"control": "windows.app_level", "target": "group", "apps": ["spotify", "discord", "gone"]})
    assert (round(level, 2), muted) == (0.8, True), "a Stream Deck slider shows the loudest of its group, muted when all are"
    level, muted, _ = keyart.level_of(screen, widgets["c"])
    assert (round(level, 2), muted) == (0.5, False), "other apps on a Stream Deck leave out what the page's other sliders set"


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
discovery()
packets()
asyncio.run(plugin_flow())
asyncio.run(mixer())
asyncio.run(app_groups())
if sys.platform == "win32":
    windows_sound()
print("computer pc: ok")
