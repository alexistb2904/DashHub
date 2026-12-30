import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path

SERVER = Path(__file__).resolve().parents[2]
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(SERVER))

from _pc import Host, Pc, Probe, until  # noqa: E402
from dashhub.core import i18n  # noqa: E402
from dashhub.platform.activity_native import IdleSample  # noqa: E402
from dashhub.platform.pc import bridge  # noqa: E402
from dashhub.toolkit import mqtt  # noqa: E402

i18n.set_language("en")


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
    plugin.config["ha_sensors"], sensors = ["cpu"], plugin.config["ha_sensors"]
    assert set(plugin.watching()) == {"windows", "system", "cpu"}, "this extension sends the values, so it keeps running for those of another"
    plugin.config["ha_sensors"] = sensors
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


discovery()
packets()
asyncio.run(plugin_flow())
print("computer mqtt: ok")
