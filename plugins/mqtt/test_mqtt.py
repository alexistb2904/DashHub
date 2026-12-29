import asyncio
import importlib.util
import json
import os
import struct
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
spec = importlib.util.spec_from_file_location("mqtt_plugin", HERE / "plugin.py")
mq = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mq)

from dashhub.toolkit import mqtt  # noqa: E402

PASSWORD = "broker-password"


class Broker:
    """Just enough of a broker: login, retained messages, wildcard subscriptions, one refused name."""

    def __init__(self):
        self.retained, self.published, self.clients = {}, [], {}
        self.refuse = "forbidden"

    async def start(self):
        self.server = await asyncio.start_server(self.serve, "127.0.0.1", 0)
        return self.server.sockets[0].getsockname()[1]

    async def serve(self, reader, writer):
        try:
            kind, _, body = await mqtt.read_packet(reader)
            assert kind == mqtt.CONNECT
            ok = PASSWORD.encode() in body
            writer.write(mqtt.packet(mqtt.CONNACK, bytes([0, 0 if ok else 4])))
            if not ok:
                return
            self.clients[writer] = []
            while True:
                kind, flags, body = await mqtt.read_packet(reader)
                if kind in (mqtt.SUBSCRIBE, 10):  # 10 is UNSUBSCRIBE
                    ident, rest, filters = body[:2], body[2:], []
                    while rest:
                        n = struct.unpack("!H", rest[:2])[0]
                        filters.append(rest[2:2 + n].decode())
                        rest = rest[2 + n + (kind == mqtt.SUBSCRIBE):]
                    if kind == 10:
                        self.clients[writer] = [f for f in self.clients[writer] if f not in filters]
                        writer.write(mqtt.packet(11, ident))
                        continue
                    codes = bytes(0x80 if self.refuse in f else 0 for f in filters)
                    filters = [f for f in filters if self.refuse not in f]
                    self.clients[writer] += filters
                    writer.write(mqtt.packet(mqtt.SUBACK, ident + codes))
                    for topic, payload in list(self.retained.items()):
                        if any(mq.matches(f, topic) for f in filters):
                            writer.write(mqtt.publish_packet(topic, payload, True))
                elif kind == mqtt.PUBLISH:
                    topic, payload, _ = mqtt.parse_publish(flags, body)
                    self.published.append((topic, payload.decode(), bool(flags & 1)))
                    self.send(topic, payload, bool(flags & 1))
                elif kind == mqtt.PINGREQ:
                    writer.write(mqtt.packet(mqtt.PINGRESP))
        except mqtt.MqttError:
            pass
        finally:
            self.clients.pop(writer, None)
            writer.close()

    def send(self, topic, payload, retain=False):
        payload = payload.encode() if isinstance(payload, str) else payload
        if retain:
            self.retained[topic] = payload
            if not payload:
                del self.retained[topic]
        for writer, filters in self.clients.items():
            if any(mq.matches(f, topic) for f in filters):
                writer.write(mqtt.publish_packet(topic, payload))

    def config(self, path, **cfg):
        self.send(f"homeassistant/{path}/config", json.dumps(cfg), True)


class Host:
    def __init__(self, deck):
        self.state, self.deck = {}, deck

    def set_state(self, key, value):
        self.state[key] = value


async def until(check, what):
    for _ in range(400):
        if check():
            return
        await asyncio.sleep(0.02)
    raise AssertionError(what() if callable(what) else what)


def pure():
    assert mq.matches("a/+/c", "a/b/c") and mq.matches("a/#", "a") and not mq.matches("#", "$SYS/x") and not mq.matches("a/+", "a/b/c")
    assert mq.valid_filter("a/+/#") and not mq.valid_filter("a/#/b") and not mq.valid_filter("a+/b") and not mq.valid_topic("a/+")
    assert mq.template("{{ value }}", "7") == "7"
    assert mq.template("{{ value_json.a.b }}", '{"a":{"b":3}}') == 3
    assert mq.template("{{ value_json['a'][0] | float | round(1) }}", '{"a":[2.345]}') == 2.3
    assert mq.template("{{ value_json.a }}", "not json") is None
    # Anything else is never run, the raw payload stands.
    assert mq.template("{{ value_json.a * 2 }}", '{"a":1}') == '{"a":1}'
    assert mq.template("{% if value %}x{% endif %}", "raw") == "raw"
    assert mq.command("", 4) == "4" and mq.command('{"v": {{ value }}}', 4) == '{"v": 4}' and mq.command("{{ value | int }}", 4.6) == "4"
    assert mq.command("{{ value | round(1) }}", 2.36) == "2.4" and mq.command("go", 4) == "go"
    assert mq.command("{{ value + 1 }}", 4) is None and mq.command("{% if 1 %}x{% endif %}", 4) is None
    assert mq.decode(b"\xff\xfe") is None and mq.decode(b"x" * (mq.MAX_PAYLOAD + 1)) is None
    assert mq.clean("12.50") == 12.5 and mq.clean("NaN") == "NaN" and mq.clean(float("nan")) is None
    assert mq.expand({"~": "base", "stat_t": "~/state", "avty": [{"t": "~/av"}]})["availability"][0]["topic"] == "base/av"


def offline(deck=None, **config):
    plugin = mq.Mqtt(Host(deck or {"pages": []}), HERE)
    plugin.config = {f["key"]: f.get("default") for f in plugin.settings}
    plugin.config.update(config)
    plugin.client = plugin.timer = plugin.settle = plugin.wake = None
    plugin._reset()
    plugin._later = lambda: None
    # Never connected: it only keeps the list of filters, and what the plugin sends is recorded.
    plugin.client = mqtt.MqttClient("127.0.0.1", 1, client_id="t")
    plugin.sent_out = []

    async def publish(topic, payload, retain=False):
        plugin.sent_out.append((topic, payload))

    plugin.client.publish, plugin.client.connected = publish, True
    plugin._track()
    return plugin


def say(plugin, topic, payload):
    plugin._message(topic, payload.encode())


def announce(plugin, path, **cfg):
    say(plugin, f"homeassistant/{path}/config", json.dumps(cfg))


def shown(*ids):
    return {"pages": [{"widgets": [{"type": "mqtt.device", "device": eid} for eid in ids]}]}


async def refused(call):
    try:
        await call
    except ValueError:
        return True
    return False


def test_command_templates():
    plugin = offline()
    announce(plugin, "cover/c", uniq_id="c", set_pos_t="c/pos", set_pos_tpl='{ "position": {{ position }} }')
    announce(plugin, "light/l", uniq_id="l", cmd_t="l/set", bri_cmd_t="l/bri", bri_cmd_tpl='{"b": {{ value | int }}}', bri_scl=100)
    announce(plugin, "number/n", uniq_id="n", cmd_t="n/set", cmd_tpl="{{ value * 2 }}")
    plugin._flush()

    async def run():
        await plugin._level("c", 0.4)
        await plugin._level("l", 0.5)
        assert await refused(plugin._level("n", 0.5))

    asyncio.run(run())
    assert plugin.sent_out == [("c/pos", '{ "position": 40 }'), ("l/bri", '{"b": 50}'), ("l/set", "ON")], plugin.sent_out


def test_many_entities():
    plugin = offline(shown("p59_5"))
    for device in range(60):
        for n in range(6):
            announce(plugin, f"switch/p{device}_{n}", uniq_id=f"p{device}_{n}", stat_t=f"p/{device}/{n}", cmd_t="c")
    plugin._flush()
    say(plugin, "p/59/5", "ON")
    plugin._flush()
    assert len(plugin.entities) == 360
    records = plugin.host.state["mqtt_entities"][0]
    assert list(records) == ["p59_5"] and plugin.host.state["mqtt"]["on"] == {"p59_5": True}, len(records)
    assert len(asyncio.run(plugin._list_devices({}))) == 360
    plugin.host.usage = SimpleNamespace(editing=lambda: True, whole=lambda pid: True)
    plugin._flush()
    assert len(plugin.host.state["mqtt_entities"][0]) == 360, "the editor's variables offer every device"
    whole = offline({"pages": [{"widgets": [{"type": "mqtt.devices"}]}]})
    announce(whole, "switch/a", uniq_id="a", cmd_t="c")
    whole._flush()
    assert list(whole.host.state["mqtt_entities"][0]) == ["a"]
    limit, mq.MAX_DEVICES = mq.MAX_DEVICES, 3
    try:
        small = offline()
        for n in range(5):
            announce(small, f"switch/s{n}", uniq_id=f"s{n}", cmd_t="c")
        small._flush()
        small.problem = "ready"
        assert len(small.entities) == 3 and small.status()[0] == "warn" and "3" in small.status()[1], small.status()
    finally:
        mq.MAX_DEVICES = limit


def test_non_string_topics():
    plugin = offline()
    announce(plugin, "sensor/bad", uniq_id="bad", stat_t=["x"], avty=[{"t": {"a": 1}}])
    announce(plugin, "sensor/good", uniq_id="good", stat_t="g")
    plugin._flush()
    assert "good" in plugin.entities and "state_topic" not in plugin.entities["bad"]


def test_memory():
    plugin = offline({"pages": [{"widgets": [{"type": "mqtt.value", "source": "#"}]}]})
    assert "#" in plugin.client.topics
    plugin.host.deck = shown("a")
    plugin._track()
    assert "#" not in plugin.client.topics, plugin.client.topics
    plugin.host.mirror = type("Mirror", (), {"server_deck": {"pages": [{"widgets": [{"type": "mqtt.value", "source": "theirs/#"}]}]}})()
    asyncio.run(plugin.poll())
    assert "theirs/#" in plugin.client.topics, "the pages of the linked server change on their own"
    plugin.host.mirror = None
    asyncio.run(plugin.poll())
    assert "theirs/#" not in plugin.client.topics, plugin.client.topics
    announce(plugin, "sensor/a", uniq_id="a", stat_t="a/s", junk="x" * 5000, dev={"name": "D", "junk": "y"})
    plugin._flush()
    say(plugin, "a/s", "1")
    assert "junk" not in plugin.entities["a"] and "junk" not in plugin.entities["a"]["device"]
    say(plugin, "homeassistant/sensor/a/config", "")
    plugin._flush()
    assert "a/s" not in plugin.client.topics and not plugin.last_payload, (plugin.client.topics, plugin.last_payload)
    announce(plugin, "device/big", junk="z" * 5000, cmps={str(n): {"p": "sensor", "uniq_id": f"b{n}"} for n in range(500)})
    plugin._flush()
    assert len(plugin.entities) == mq.MAX_COMPONENTS and all("junk" not in c for c in plugin.entities.values())


def test_custom_on_off():
    action = {"do": "mqtt.switch", "topic": "ac/set", "payload_on": "cool", "payload_off": "idle", "state": "ac"}
    plugin = offline({"pages": [{"widgets": [{"type": "button", "actions": [action]}]}]}, topic1="ac", name1="AC")
    say(plugin, "ac", "cool")
    plugin._flush()
    assert plugin.host.state["mqtt"]["on"]["ac"] is True
    asyncio.run(plugin.switch("ac/set", "toggle", "cool", "idle", "ac"))
    assert plugin.sent_out == [("ac/set", "idle")], plugin.sent_out
    say(plugin, "ac", "idle")
    plugin._flush()
    assert plugin.host.state["mqtt"]["on"]["ac"] is False


def test_null_payloads():
    plugin = offline()
    announce(plugin, "cover/c", uniq_id="c", cmd_t="c/set", pl_stop=None, pl_open=None, pl_cls=None)
    announce(plugin, "button/b", uniq_id="b", cmd_t="b/set", pl_prs=None)
    announce(plugin, "switch/s", uniq_id="s", cmd_t="s/set", pl_on=None)
    plugin._flush()

    async def run():
        for call in (plugin.command("c", "stop"), plugin.command("c", "open"), plugin.device("c", "off"), plugin.device("b"),
                     plugin.device("s", "on")):
            assert await refused(call)

    asyncio.run(run())
    assert not plugin.sent_out, plugin.sent_out


def test_hold_slider():
    held = {"control": "mqtt.topic_level", "state": "v", "min": 0, "max": 200}
    widgets = [{"type": "button", "holdSlider": held}, {"type": "slider", "control": "mqtt.topic_level", "state": ["x"]}]
    plugin = offline({"pages": [{"widgets": widgets}]}, topic1="v", name1="V")
    say(plugin, "v", "50")
    plugin._flush()
    assert plugin.host.state["mqtt"]["ratio"] == {"v": 0.25}, plugin.host.state["mqtt"]["ratio"]


def test_fine_step():
    plugin = offline()
    announce(plugin, "number/n", uniq_id="n", cmd_t="n/set", min=0, max=0.001, step=0.0001)
    plugin._flush()
    asyncio.run(plugin._level("n", 0.5))
    assert plugin.sent_out == [("n/set", "0.0005")], plugin.sent_out


def test_on_off_cards():
    widgets = [{"type": "mqtt.value", "source": "device:s"}, {"type": "mqtt.value", "source": "device:m"}]
    plugin = offline({"pages": [{"widgets": widgets}]})
    announce(plugin, "switch/s", uniq_id="s", cmd_t="c", stat_t="s")
    announce(plugin, "binary_sensor/m", uniq_id="m", stat_t="m", dev_cla="door")
    plugin._flush()
    say(plugin, "s", "ON")
    say(plugin, "m", "OFF")
    plugin._flush()
    cards = plugin.host.state["mqtt_cards"][0]
    assert cards["device:s"]["at"] and cards["device:m"]["at"], cards
    faces = [plugin.stream_deck(w, 1, 1)["faces"][0] for w in widgets]
    assert "True" not in str(faces) and "False" not in str(faces) and "On" in str(faces[0]) and "Closed" in str(faces[1]), faces


def test_template_lights_left_out():
    plugin = offline()
    announce(plugin, "light/t", uniq_id="t", schema="template", cmd_t="t/set")
    plugin._flush()
    assert "t" not in plugin.entities


def test_expiry():
    plugin = offline(shown("e", "o"))
    announce(plugin, "sensor/e", uniq_id="e", stat_t="e", expire_after=0.05)
    announce(plugin, "binary_sensor/o", uniq_id="o", stat_t="o", off_delay=0.05)
    plugin._flush()

    async def run():
        say(plugin, "e", "3")
        say(plugin, "o", "ON")
        plugin._flush()
        assert plugin.host.state["mqtt"]["on"]["o"] is True
        await asyncio.sleep(0.4)
        # Nothing else arrived: the plugin woke up on its own.
        records = plugin.host.state["mqtt_entities"][0]
        assert records["o"]["on"] is False and records["e"]["online"] is False, records

    asyncio.run(run())


def test_only_what_moved():
    plugin = offline({"pages": [{"widgets": [{"type": "mqtt.devices", "group": "Plug"}, {"type": "mqtt.value", "source": "device:watts"}]}]})
    plug = {"stat_t": "plug", "avty": [{"t": "plug/link"}], "dev": {"name": "Plug"}}
    announce(plugin, "sensor/w", uniq_id="watts", val_tpl="{{ value_json.w }}", **plug)
    announce(plugin, "switch/s", uniq_id="socket", cmd_t="c", val_tpl="{{ value_json.s }}", **plug)
    announce(plugin, "switch/g", uniq_id="guessed", cmd_t="c", dev={"name": "Plug"})
    announce(plugin, "sensor/x", uniq_id="hidden", stat_t="elsewhere", dev={"name": "Other"})
    plugin._flush()
    assert plugin.entities["watts"]["availability"] is plugin.entities["socket"]["availability"], "equal values are kept once"
    record, built, woken = plugin._record, [], []
    plugin._record = lambda eid, cfg: built.append(eid) or record(eid, cfg)
    plugin._later = lambda: woken.append(1)

    def flushed(*moved):
        plugin._flush()
        assert built == list(moved), built
        built.clear()
        assert plugin.host.state["mqtt_entities"][0] == {eid: record(eid, plugin.entities[eid]) for eid in ("watts", "socket", "guessed")}
        return {key for key in plugin.host.state["mqtt_cards"][0]}

    say(plugin, "elsewhere", "5")
    assert not woken, "no page shows that device"
    say(plugin, "plug", '{"w": 3, "s": "ON"}')
    assert woken and flushed("watts", "socket") == {"device:watts"}, "a card only for the tile that reads it"
    say(plugin, "plug/link", "offline")
    flushed("watts", "socket")
    asyncio.run(plugin.device("guessed", "on"))
    built.clear()
    flushed("guessed")
    assert plugin.host.state["mqtt"]["on"] == {"socket": True, "guessed": True}
    for whole, cards in (True, {"device:watts", "device:socket"}), (False, {"device:watts"}):
        plugin.host.usage = SimpleNamespace(editing=lambda: False, whole=lambda pid: whole)
        asyncio.run(plugin.poll())
        assert flushed() == cards, "an AI agent, a linked machine or another extension may read them all"


async def connected(deck=None, **config):
    broker = Broker()
    plugin = mq.Mqtt(Host(deck or {"pages": []}), HERE)
    plugin.config = {f["key"]: f.get("default") for f in plugin.settings}
    plugin.config.update(host="127.0.0.1", port=await broker.start(), username="u", password=PASSWORD, **config)
    return broker, plugin


async def test_stopped_stays_quiet():
    broker, plugin = await connected()
    await plugin.start()
    await until(lambda: plugin.host.state.get("mqtt", {}).get("connected"), "connect")
    await plugin.stop()
    plugin.host.state.clear()
    await asyncio.sleep(1)
    broker.server.close()
    assert not plugin.host.state, plugin.host.state


async def test_later_refusal():
    broker, plugin = await connected()
    await plugin.start()
    try:
        await until(lambda: plugin.problem == "ready", "connect")
        plugin.host.deck = {"pages": [{"widgets": [{"type": "mqtt.value", "source": "forbidden/x"}]}]}
        plugin._track()
        await until(lambda: plugin.status()[0] != "ok", plugin.status)
        assert plugin.client.connected
        # The next connection asks for it again and still keeps everything else.
        for writer in list(broker.clients):
            writer.close()
        await until(lambda: plugin.problem != "ready", "drop")
        await until(lambda: plugin.problem == "ready" and plugin.status()[0] != "ok", plugin.status)
    finally:
        await plugin.stop()
        broker.server.close()


async def live():
    broker = Broker()
    port = await broker.start()
    broker.send("home/office", json.dumps({"temp": 21.5}), True)
    broker.send("raw/door", "open", True)
    broker.config("sensor/plug/power", uniq_id="plug_power", name="Power", stat_t="z2m/plug", val_tpl="{{ value_json.power }}",
                  unit_of_meas="W", dev={"ids": ["p"], "name": "Plug", "sa": "Office"}, avty=[{"t": "z2m/bridge", "value_template": "{{ value_json.state }}"}])
    broker.config("switch/plug", uniq_id="plug", cmd_t="z2m/plug/set", stat_t="z2m/plug", val_tpl="{{ value_json.state }}", dev={"name": "Plug"})
    broker.config("light/lamp", uniq_id="lamp", schema="json", cmd_t="z2m/lamp/set", stat_t="z2m/lamp", brightness=True, name="Lamp")
    broker.config("light/tas", uniq_id="tas", **{"~": "tas"}, cmd_t="~/cmnd", stat_t="~/stat", bri_cmd_t="~/dim", bri_stat_t="~/dimstat", bri_scl=100)
    broker.config("cover/blind", uniq_id="blind", cmd_t="blind/set", pos_t="blind/pos", set_pos_t="blind/setpos")
    broker.config("number/offset", uniq_id="offset", cmd_t="n/set", stat_t="n", min=0, max=10, step=0.5)
    broker.config("select/mode", uniq_id="mode", cmd_t="s/set", stat_t="s", ops=["a", "b"])
    broker.config("binary_sensor/motion", uniq_id="motion", stat_t="z2m/motion", val_tpl="{{ value_json.occupancy }}", pl_on=True, pl_off=False)
    broker.config("button/restart", uniq_id="restart", cmd_t="esp/restart")
    broker.config("device/multi", dev={"ids": "m", "name": "Multi"}, cmps={"a": {"p": "sensor", "uniq_id": "multi_a", "stat_t": "multi"}})
    broker.send("homeassistant/sensor/broken/config", "{not json", True)
    broker.send("homeassistant/sensor/odd/config", json.dumps({"stat_t": 5, "availability": "x", "dev": 3, "name": {"a": 1}}), True)
    broker.send("z2m/bridge", '{"state":"online"}', True)
    broker.send("z2m/plug", '{"power": 12, "state": "OFF"}', True)
    broker.send("z2m/lamp", '{"state":"ON","brightness":128}', True)
    broker.send("z2m/motion", '{"occupancy": true}', True)
    broker.send("blind/pos", "40", True)
    broker.send("n", "5", True)
    broker.send("s", "a", True)

    widgets = [{"type": "mqtt.value", "source": "raw/door"}, {"type": "slider", "control": "mqtt.topic_level", "state": "office", "min": 0, "max": 43},
               {"type": "mqtt.devices"}]
    host = Host({"pages": [{"widgets": widgets}]})
    plugin = mq.Mqtt(host, HERE)
    plugin.config = {f["key"]: f.get("default") for f in plugin.settings}
    plugin.config.update(host="127.0.0.1", port=port, username="u", password=PASSWORD,
                         topic1="home/office", name1="Office", path1="temp", unit1="°C", topic2="sensors/+/t", name2="Any")
    await plugin.start()

    def state():
        return host.state.get("mqtt") or {}

    def records():
        return (host.state.get("mqtt_entities") or [{}])[0]

    def cards():
        return (host.state.get("mqtt_cards") or [{}])[0]

    try:
        await until(lambda: state().get("state", {}).get("plug_power") == 12 and state().get("values", {}).get("office") == 21.5, state)
        assert state()["connected"] and plugin.status()[0] == "ok"
        assert state()["ratio"]["office"] == 0.5 and cards()["value:office"]["unit"] == "°C"
        assert cards()["raw/door|"]["value"] == "open"
        await until(lambda: records().get("motion", {}).get("on") is True and records().get("lamp", {}).get("level"), records)
        assert records()["plug_power"]["name"] == "Plug Power" and records()["plug_power"]["area"] == "Office"
        assert records()["plug"]["on"] is False and records()["lamp"]["dim"] and state()["level"]["blind"] == 0.4
        assert "multi_a" in records() and records()["offset"]["level"] == 0.5 and records()["mode"]["options"] == ["a", "b"]
        assert not any("broken" in eid for eid in records())

        # Commands, in the shapes each kind of device expects.
        await plugin.device("plug", "toggle")
        await plugin.device("lamp", "off")
        await plugin._level("lamp", 0.5)
        await plugin._level("tas", 0.5)
        await plugin._level("offset", 0.33)
        await plugin._level("blind", 1)
        await plugin.command("blind", "stop")
        await plugin.option("mode", "b")
        await plugin.device("restart")
        await plugin.publish_message("out/t", "temp is {mqtt.values.office}", True)
        await plugin.switch("out/s", "toggle")
        await plugin.switch("out/s", "toggle")
        await plugin.topic_level(0.5, "out/l", 0, 200, '{"level": {value}}')
        await until(lambda: len(broker.published) >= 14, lambda: broker.published)
        sent = broker.published
        for expected in [("z2m/plug/set", "ON", False), ("z2m/lamp/set", '{"state": "OFF"}', False),
                         ("z2m/lamp/set", '{"state": "ON", "brightness": 128}', False), ("tas/dim", "50", False), ("tas/cmnd", "ON", False),
                         ("n/set", "3.5", False), ("blind/setpos", "100", False), ("blind/set", "STOP", False), ("s/set", "b", False),
                         ("esp/restart", "PRESS", False), ("out/t", "temp is 21.5", True), ("out/s", "ON", False), ("out/s", "OFF", False),
                         ("out/l", '{"level": 100}', False)]:
            assert expected in sent, (expected, sent)
        for bad in (("a/#", "x"), ("", "x")):
            assert await refused(plugin.publish_message(*bad)), bad
        assert await refused(plugin.option("mode", "nope"))

        # Ugly payloads: binary, huge, over the client's packet limit, unavailable, then removed.
        broker.send("home/office", b"\xff\x00")
        broker.send("home/office", "x" * (mq.MAX_PAYLOAD + 1))
        broker.send("home/office", "y" * (mqtt.MAX_PACKET + 10))
        broker.send("home/office", "{broken")
        for i in range(500):
            broker.send("sensors/kitchen/t", str(i))
        broker.send("z2m/bridge", '{"state":"offline"}')
        await until(lambda: state()["values"].get("any") == 499 and records()["plug_power"]["online"] is False, state)
        assert state()["values"]["office"] == 21.5 and plugin.client.connected and plugin.client.attempts == 1
        assert len(cards()["value:any"]["history"]) == mq.HISTORY
        broker.send("homeassistant/switch/plug/config", "", True)
        await until(lambda: "plug" not in records(), records)

        # A filter no page wants any more leaves the broker.
        assert any("raw/door" in filters for filters in broker.clients.values())
        host.deck = {"pages": [{"widgets": widgets[1:]}]}
        plugin._track()
        await until(lambda: not any("raw/door" in filters for filters in broker.clients.values()), lambda: broker.clients)

        # The editor's lists.
        topics = [o["value"] for o in await plugin._list_topics({})]
        assert "raw/door" in topics and "home/office" in topics
        assert {"value": "temp", "label": "temp (21.5)"} in await plugin._list_paths({"topic": "home/office"})
        assert {"value": "Plug", "label": "Plug"} in await plugin._list_groups({})
        assert {o["value"] for o in await plugin._list_sources({})} >= {"value:office", "device:lamp", "raw/door"}
        assert plugin.stream_deck({"type": "mqtt.value", "source": "value:office"}, 1, 1)["faces"]
        assert plugin.stream_deck({"type": "mqtt.device", "device": "lamp"}, 1, 1)["faces"][0]["do"]

        # A broker restart: the client comes back by itself, reads what was kept and forgets what is gone.
        del broker.retained["homeassistant/button/restart/config"]
        for writer in list(broker.clients):
            writer.close()
        await until(lambda: not state()["connected"], "drop")
        broker.retained["n"] = b"8"
        await until(lambda: state()["connected"] and state()["state"].get("offset") == 8, state)
        await until(lambda: "restart" not in records(), records)
        assert "plug" not in records() and "lamp" in records()

        plugin.config["password"] = "wrong"
        await plugin.configure()
        await until(lambda: plugin.problem == "auth", lambda: plugin.problem)
        level, text, key = plugin.status()
        assert level == "error" and key == "password" and "127.0.0.1" not in text
    finally:
        await plugin.stop()
        broker.server.close()

    idle = mq.Mqtt(Host({"pages": []}), HERE)
    idle.config = {}
    await idle.start()
    assert idle.status()[0] == "warn" and idle.task is None
    await idle.stop()


async def main():
    await live()
    await test_stopped_stays_quiet()
    await test_later_refusal()


pure()
for test in (test_command_templates, test_many_entities, test_non_string_topics, test_memory, test_custom_on_off, test_null_payloads,
             test_hold_slider, test_fine_step, test_on_off_cards, test_template_lights_left_out, test_expiry, test_only_what_moved):
    test()
mq.SETTLE = 0.3
asyncio.run(main())
print("mqtt: ok")
