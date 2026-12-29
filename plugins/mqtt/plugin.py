"""MQTT: follow any topic of the user's broker, publish to it, and use the devices announced on it in the
Home Assistant discovery format. Everything received from the broker is untrusted."""

import asyncio
import json
import math
import re
import secrets
import ssl
import time
from collections import deque

from aiohttp import web

from dashhub.stream_deck import keyart
from dashhub.core import logic
from dashhub.dashboard import tiles
from dashhub.api import Plugin, action, button, control, field, slider
from dashhub.toolkit.mqtt import MqttClient, kind_of

SLOTS = 16
MAX_PAYLOAD = 64 * 1024
MAX_TEXT = 256
MAX_DEVICES = 2000  # entities, one device often has several
MAX_COMPONENTS = 100  # entities one discovery message may declare
SETTLE = 5  # seconds after a connection for the broker to resend its configs, then the others are forgotten
MAX_TOPICS = 2000
SAMPLE = 8 * 1024
HISTORY = 40
GAP = 0.5  # seconds between two updates of the screens, however fast the topics are
BROWSE = 60  # seconds the list of topics stays fed after the editor last asked
KINDS = ("sensor", "binary_sensor", "switch", "light", "button", "number", "select", "cover")
ICONS = {"sensor": "chart", "binary_sensor": "pulse", "switch": "plug", "light": "lightbulb", "button": "bolt", "number": "sliders",
         "select": "list", "cover": "window"}
ON_WORDS = ("on", "true", "1", "open", "online", "yes")
MODES = [["toggle", "mqtt.toggle"], ["on", "mqtt.turn_on"], ["off", "mqtt.turn_off"]]
# The short names of Home Assistant's discovery format, for the settings read here.
SHORT = {"avty": "availability", "avty_mode": "availability_mode", "avty_t": "availability_topic", "avty_tpl": "availability_template",
         "bri_cmd_t": "brightness_command_topic", "bri_cmd_tpl": "brightness_command_template", "bri_scl": "brightness_scale", "bri_stat_t": "brightness_state_topic",
         "bri_val_tpl": "brightness_value_template", "cmd_t": "command_topic", "cmd_tpl": "command_template",
         "dev": "device", "dev_cla": "device_class", "ops": "options", "on_cmd_type": "on_command_type",
         "pl_avail": "payload_available", "pl_cls": "payload_close", "pl_not_avail": "payload_not_available",
         "pl_off": "payload_off", "pl_on": "payload_on", "pl_open": "payload_open", "pl_prs": "payload_press",
         "pl_stop": "payload_stop", "pos_clsd": "position_closed", "pos_open": "position_open", "pos_t": "position_topic",
         "pos_tpl": "position_template", "ret": "retain", "set_pos_t": "set_position_topic", "set_pos_tpl": "set_position_template",
         "stat_off": "state_off", "stat_on": "state_on", "stat_open": "state_open", "stat_clsd": "state_closed",
         "stat_t": "state_topic", "stat_val_tpl": "state_value_template", "sup_clrm": "supported_color_modes", "t": "topic",
         "uniq_id": "unique_id", "unit_of_meas": "unit_of_measurement", "val_tpl": "value_template", "bri": "brightness",
         "exp_aft": "expire_after", "off_dly": "off_delay", "cmps": "components", "p": "platform", "ids": "identifiers", "sa": "suggested_area"}
STEP = r"""(?:\.[A-Za-z_]\w*|\[\s*(?:'[^']*'|"[^"]*"|\d+)\s*\])"""
TEMPLATE = re.compile(r"\{\{\s*(value_json" + STEP + r"*|value)\s*((?:\|\s*(?:float|int|is_defined|round\(\s*\d\s*\)|default\([^()|]*\))\s*)*)\}\}")
SLOT = re.compile(r"\{\{\s*(?:value|position)\s*((?:\|\s*(?:int|float|is_defined|round\(\s*\d\s*\))\s*)*)\}\}")
WORD = re.compile(r"\w+")
CARD = re.compile(r"device:(\w+)")
# What is read in a discovery config. The rest of it is not kept.
KEEP = frozenset((
    "availability", "availability_mode", "availability_template", "availability_topic", "brightness", "brightness_command_template",
    "brightness_command_topic", "brightness_scale", "brightness_state_topic", "brightness_value_template", "command_template",
    "command_topic", "device", "device_class", "expire_after", "max", "min", "name", "off_delay", "on_command_type", "options",
    "payload_available", "payload_close", "payload_not_available", "payload_off", "payload_on", "payload_open", "payload_press",
    "payload_stop", "platform", "position_closed", "position_open", "position_template", "position_topic", "retain", "schema",
    "set_position_template", "set_position_topic", "state_closed", "state_off", "state_on", "state_topic", "state_value_template",
    "step", "supported_color_modes", "unique_id", "unit_of_measurement", "value_template"))
TOPIC_KEYS = ("state_topic", "brightness_state_topic", "position_topic", "availability_topic")
# The words of a binary sensor on and off, as the widget says them.
OPENS, SENSES = ("mqtt.is_open", "mqtt.is_closed"), ("mqtt.detected", "mqtt.clear")
BINARY = {**dict.fromkeys(("door", "window", "opening", "garage_door"), OPENS),
          **dict.fromkeys(("motion", "occupancy", "presence", "smoke", "gas", "carbon_monoxide", "moisture", "vibration", "problem", "tamper"), SENSES)}


def slug(text):
    return re.sub(r"\W+", "_", str(text)).strip("_").lower()[:80]


def valid_filter(topic):
    if not topic or "\0" in topic or len(topic) > 1024:
        return False
    parts = topic.split("/")
    return all(("#" not in p and "+" not in p) or p == "+" or (p == "#" and i == len(parts) - 1) for i, p in enumerate(parts))


def valid_topic(topic):
    return isinstance(topic, str) and valid_filter(topic) and "+" not in topic and "#" not in topic


def matches(pattern, topic):
    want, got = pattern.split("/"), topic.split("/")
    if topic.startswith("$") and want[0] in ("#", "+"):
        return False
    for i, part in enumerate(want):
        if part == "#":
            return True
        if i >= len(got) or part not in ("+", got[i]):
            return False
    return len(want) == len(got)


def decode(payload):
    """The text of a payload, or None for one too large or binary to show."""
    if len(payload) > MAX_PAYLOAD:
        return None
    try:
        text = payload.decode("utf-8")
    except UnicodeDecodeError:
        return None
    return None if "\0" in text else text


def parsed(text):
    try:
        return json.loads(text)
    except (ValueError, RecursionError):
        return None


def clean(value):
    """A payload, or a part of one, as a value for the screens. None for nothing to show."""
    if isinstance(value, str):
        value = logic.convert(value[:MAX_TEXT])
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, (bool, int, float)):
        return value if isinstance(value, bool) or abs(value) < 1e15 else None
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))[:MAX_TEXT]
    return value


def number(value):
    if isinstance(value, bool):
        return None
    try:
        n = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return n if math.isfinite(n) and abs(n) < 1e15 else None


def tidy(n):
    n = round(n, 3)
    return int(n) if n == int(n) else n


def word(value):
    return str(value).lower() if isinstance(value, bool) else str(value)


def template(tpl, text):
    """What a value_template reads in a payload. Only the plain forms: anything else gives the raw payload."""
    if text is None:
        return None
    found = TEMPLATE.fullmatch(str(tpl or "").strip())
    if not found:
        return text
    source, filters = found.groups()
    if source == "value":
        out = text
    else:
        out = parsed(text)
        for key in re.findall(STEP, source[len("value_json"):]):
            key = key[1:] if key[0] == "." else key[1:-1].strip().strip("'\"")
            if isinstance(out, dict):
                out = out.get(key)
            else:
                out = out[int(key)] if isinstance(out, list) and key.isdigit() and int(key) < len(out) else None
    digits = re.search(r"round\(\s*(\d)", filters)
    if digits and (n := number(out)) is not None:
        out = round(n, int(digits.group(1)))
    return out


def command(tpl, value):
    """What a command template sends for a value, or None when it asks for more than the plain forms."""
    tpl = str(tpl or "")
    if not tpl:
        return word(value)

    def fill(found):
        out = value
        for name in re.findall(r"int|float|round\(\s*\d", found.group(1)):
            n = number(out)
            if n is None:
                return found.group(0)
            out = int(n) if name == "int" else n if name == "float" else round(n, int(name[-1]))
        return word(out)

    filled = SLOT.sub(fill, tpl)
    return None if "{{" in filled or "{%" in filled or "{#" in filled else filled


def plain_number(n):
    return int(n) if n == int(n) else n


def expand(raw, base=None):
    """A discovery config with its short names spelled out and `~` replaced by the base topic."""
    if not isinstance(raw, dict):
        return {}
    base = raw.get("~", base)
    out = {}
    for key, value in raw.items():
        key = SHORT.get(key, key)
        if key.endswith("topic") and not isinstance(value, str):
            continue
        if key == "availability":
            value = [expand(v, base) for v in (value if isinstance(value, list) else [value])][:8]
        elif key == "device":
            value = expand(value)
        elif isinstance(value, str) and isinstance(base, str) and key.endswith("topic"):
            value = base + value[1:] if value.startswith("~") else value[:-1] + base if value.endswith("~") else value
        out[key] = value
    return out


def slim(cfg):
    out = {k: v[:2048] if isinstance(v, str) else v for k, v in cfg.items() if k in KEEP}
    if "device" in out:
        out["device"] = {k: str(v)[:80] for k, v in out["device"].items() if k in ("name", "suggested_area") and v}
    if "availability" in out:
        out["availability"] = [{k: v for k, v in rule.items() if k in ("topic", "value_template", "payload_available", "payload_not_available")}
                               for rule in out["availability"]]
    if isinstance(out.get("options"), list):
        out["options"] = [str(o)[:80] for o in out["options"][:60]]
    return out


def insecure_tls():
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


def slot_fields(n):
    previous = {} if n == 1 else {"when": f"topic{n - 1}"}
    return [
        field(f"topic{n}", f"mqtt.topic_{n}", kind="remote", url="/p/mqtt/topics", custom=True, **previous,
              **({"help": "mqtt.topic_help"} if n == 1 else {})),
        field(f"name{n}", "mqtt.value_name", when=f"topic{n}"),
        field(f"path{n}", "mqtt.json_path", kind="remote", url=f"/p/mqtt/paths?topic={{topic{n}}}", custom=True, when=f"topic{n}"),
        field(f"unit{n}", "mqtt.unit", when=f"topic{n}"),
    ]


def device_field(**extra):
    return field("device", "mqtt.device", kind="remote", url="/p/mqtt/devices", **extra)


def value_field():
    return field("state", "mqtt.state_value", kind="remote", url="/p/mqtt/values", help="mqtt.state_value_help")


class Mqtt(Plugin):
    id = "mqtt"
    name = "mqtt.name"
    description = "mqtt.description"
    icon = "broadcast"
    scope = "network"
    opt_in = True
    interval = 5
    settings = [
        field("host", "mqtt.host", required=True, help="mqtt.host_help"),
        field("tls", "mqtt.tls", kind="bool", default=False),
        field("insecure", "mqtt.insecure", kind="bool", default=False, help="mqtt.insecure_help", when="tls"),
        field("port", "mqtt.port", kind="number", help="mqtt.port_help"),
        field("username", "mqtt.username", setup=True),
        field("password", "mqtt.password", kind="secret", setup=True),
        field("discovery", "mqtt.discovery", kind="bool", default=True, help="mqtt.discovery_help"),
        field("prefix", "mqtt.prefix", default="homeassistant", when="discovery", advanced=True),
        *[f for n in range(1, SLOTS + 1) for f in slot_fields(n)],
    ]
    widgets = [
        dict(type="mqtt.value", may=[], label="mqtt.value_card", icon="chart", w=4, h=4, needs=["host"], fields=[
            field("source", "mqtt.source", kind="remote", url="/p/mqtt/sources", custom=True, help="mqtt.source_help"),
            field("path", "mqtt.json_path", kind="remote", url="/p/mqtt/paths?topic={source}", custom=True),
            field("unit", "mqtt.unit"),
            field("name", "mqtt.value_name"),
            field("graph", "mqtt.graph", kind="bool", default=True),
        ]),
        dict(type="mqtt.devices", may=["mqtt.device", "mqtt.set_level", "mqtt.command", "mqtt.option"], label="mqtt.device_list",
             icon="list", w=6, h=6, needs=["host"], fields=[
                 field("group", "mqtt.group", kind="remote", url="/p/mqtt/groups"),
                 field("devices", "mqtt.only_these", kind="remote", url="/p/mqtt/devices", multi=True),
                 field("name", "mqtt.value_name"),
             ]),
        dict(type="mqtt.device", may=["mqtt.device", "mqtt.set_level", "mqtt.command", "mqtt.option"], label="mqtt.device_tile",
             icon="plug", w=2, h=2, needs=["host"], fields=[device_field(), field("name", "mqtt.value_name")]),
    ]
    presets = [
        button("mqtt.toggle_device", "plug", "mqtt.device", mode="toggle"),
        button("mqtt.publish", "send", "mqtt.publish"),
        slider("mqtt.device_level", "sliders", "mqtt.level"),
    ]
    stream_deck_support = {"mqtt.value": "simple", "mqtt.device": "simple"}

    async def start(self):
        self.client = self.task = self.browser = self.timer = self.settle = self.wake = None
        self._reset()
        self._connect()

    async def stop(self):
        await self._drop()

    async def configure(self):
        await self._drop()
        self._reset()
        self._connect()

    async def poll(self):
        if self._outdated():
            self._flush()

    def _outdated(self):
        return self._moved() or self._readers() != self.readers

    def _pages(self):
        """The pages of this PC, and those of the DashHub server it is linked to."""
        return getattr(self.host, "deck", None), getattr(getattr(self.host, "mirror", None), "server_deck", None)

    def _moved(self):
        return any(now is not seen for now, seen in zip(self._pages(), self.seen_pages))

    def _reset(self):
        self.problem = "setup" if not str(self.config.get("host") or "").strip() else "connecting"
        self.found = {}  # discovery topic -> {part: config}
        self.entities = {}  # device id -> config
        self.entity_topics = {}  # state topic -> ids of the devices that read it
        self.last_payload = {}  # state topic of a device -> text
        self.stamps = {}  # state topic -> (time, monotonic) of its last message
        self.stale = set()  # discovery topics not announced again since the last connection
        self.dirty = self.full = False
        self.readers = False, False
        self.words, self.carded, self.listed, self.switches = set(), set(), [], {}
        self.kept, self.moved = {}, set()  # the records on the screens, and the ones heard from since
        self.pool = {}  # the configs being read share their equal values
        self.tracked = {}  # card key -> (filter, path, unit, name)
        self.seen = {}  # card key -> {"value", "at", "history"}
        self.assumed = {}
        self.sent = {}
        self.ranges = {}
        self.seen_pages = None, None
        self.flushed = 0.0

    async def _drop(self):
        for task in (self.task, self.browser and self.browser["task"]):
            if task:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
        # After the tasks: a connection that closes schedules one last update.
        for timer in (self.timer, self.settle, self.wake):
            if timer:
                timer.cancel()
        self.client = self.task = self.browser = self.timer = self.settle = self.wake = None

    def _options(self):
        cfg = self.config
        secure = bool(cfg.get("tls"))
        port = number(cfg.get("port"))
        user = str(cfg.get("username") or "") or None
        return str(cfg.get("host") or "").strip(), int(port) if port and 0 < port < 65536 else 8883 if secure else 1883, dict(
            username=user, password=(str(cfg.get("password") or "") or None) if user else None,
            ssl=(insecure_tls() if cfg.get("insecure") else ssl.create_default_context()) if secure else None,
            skip_large=True, keep_refused=True, first_wait=2.0)

    def _connect(self):
        host, port, options = self._options()
        if not host:
            self._flush()
            return
        self.client = MqttClient(host, port, client_id=f"dashhub-{secrets.token_hex(6)}", on_message=self._message,
                                 on_state=self._link, **options)
        self._track()
        self.task = asyncio.create_task(self.client.run())
        self._flush()

    def _link(self, up, kind):
        if self.settle:
            self.settle.cancel()
            self.settle = None
        if up:
            self.stale, self.full = set(self.found), False
            self.settle = asyncio.get_running_loop().call_later(SETTLE, self._forget)
        self.problem = "ready" if up else kind or "connecting"
        self._later()

    def _forget(self):
        """Drops the configs the broker did not resend: removed while we were away."""
        for topic in self.stale:
            self.found.pop(topic, None)
        self.dirty, self.stale = bool(self.stale) or self.dirty, set()
        self._later()

    def _prefix(self):
        prefix = str(self.config.get("prefix") or "").strip().strip("/") or "homeassistant"
        return prefix if valid_topic(prefix) else "homeassistant"

    def _readers(self):
        # The editor offers every device, and a reader outside the pages may want the card of any device they show.
        usage = getattr(self.host, "usage", None)
        return bool(usage and usage.editing()), bool(usage and usage.whole(self.id))

    def _track(self):
        """What to follow and publish: the named values of the settings, what the widgets ask for, and discovery."""
        self.seen_pages = deck, theirs = self._pages()
        text = json.dumps([deck, theirs], ensure_ascii=False)
        self.words, self.carded = set(WORD.findall(text)), set(CARD.findall(text))
        tracked, self.ranges, self.listed, self.switches = {}, {}, [], {}
        for n in range(1, SLOTS + 1):
            topic = str(self.config.get(f"topic{n}") or "").strip()
            if valid_filter(topic):
                name = str(self.config.get(f"name{n}") or "").strip() or topic
                key = slug(name) or f"value_{n}"
                key = f"{key}_{n}" if f"value:{key}" in tracked else key
                tracked[f"value:{key}"] = (topic, str(self.config.get(f"path{n}") or "").strip(),
                                           str(self.config.get(f"unit{n}") or "").strip()[:16], name[:80])
        for w in [*tiles.every(deck), *tiles.every(theirs)]:
            if w.get("type") == "mqtt.value":
                source, path = str(w.get("source") or "").strip(), str(w.get("path") or "").strip()
                if not source.startswith(("value:", "device:")) and valid_filter(source):
                    tracked[f"{source}|{path}"] = (source, path, "", source)
            elif w.get("type") == "mqtt.devices" and not w.get("devices"):
                self.listed.append(str(w.get("group") or ""))
            for slider_of in (w, w.get("holdSlider")):
                if isinstance(slider_of, dict) and slider_of.get("control") == "mqtt.topic_level" and isinstance(slider_of.get("state"), str):
                    low, high = number(slider_of.get("min")), number(slider_of.get("max"))
                    self.ranges.setdefault(slider_of["state"], (0 if low is None else low, 100 if high is None else high))
        self._switches([deck, theirs])
        fresh = {v[0] for k, v in tracked.items() if self.tracked.get(k) != v}
        self.tracked = tracked
        self.seen = {k: v for k, v in self.seen.items() if k in tracked or k.startswith("device:")}
        self._topics(fresh)

    def _switches(self, node):
        """The messages that mean on and off for the named values the Switch a topic keys follow."""
        if isinstance(node, dict):
            if node.get("do") == "mqtt.switch" and isinstance(node.get("state"), str):
                on, off = self.switches.setdefault(node["state"], (set(), set()))
                on.add(str(node.get("payload_on", "ON")))
                off.add(str(node.get("payload_off", "OFF")))
            node = list(node.values())
        if isinstance(node, list):
            for child in node:
                self._switches(child)

    def _lit(self, value, on, off):
        said = word(value).lower()
        for payloads, lit in ((on, True), (off, False)):
            if said in {word(clean(logic.render(p, self.host.state))).lower() for p in payloads}:
                return lit
        return said in ON_WORDS

    def _topics(self, fresh=()):
        """Keeps the subscriptions to what is wanted now. `fresh` filters are asked again even when followed already:
        only then does the broker resend what it kept."""
        if not self.client:
            return
        wanted = [v[0] for v in self.tracked.values()]
        if self.config.get("discovery", True):
            wanted.append(f"{self._prefix()}/#")
        wanted = dict.fromkeys([*wanted, *sorted(self.entity_topics)])
        self.client.unsubscribe([t for t in self.client.topics if t not in wanted])
        self.client.topics = [t for t in self.client.topics if t not in fresh]
        self.client.subscribe(wanted)

    # --- Messages from the broker

    def _message(self, topic, payload):
        text = decode(payload)
        prefix = self._prefix()
        if self.config.get("discovery", True) and topic.startswith(prefix + "/") and topic.endswith("/config"):
            self._discover(topic, topic[len(prefix) + 1:].split("/")[:-1], text)
        now = time.time()
        for key, (pattern, path, _, _) in self.tracked.items():
            if not matches(pattern, topic):
                continue
            if payload == b"":
                self.seen.pop(key, None)
            elif text is not None:
                value = clean(logic.resolve(parsed(text), path) if path else text)
                if value is None:
                    continue
                self._keep(key, value, now)
            self._later()
        if topic in self.entity_topics:
            if text is None:
                return
            self.last_payload[topic] = text
            self.stamps[topic] = (now, time.monotonic())
            shown = self.kept.keys() & self.entity_topics[topic]
            self.moved |= shown
            if shown or self.switches or self._outdated():
                self._later()

    def _keep(self, key, value, now):
        entry = self.seen.setdefault(key, {"history": deque(maxlen=HISTORY)})
        entry.update(value=value, at=now)
        if (n := number(value)) is not None:
            entry["history"].append(tidy(n))

    def _discover(self, topic, parts, text):
        if len(parts) < 2 or parts[0] not in (*KINDS, "device"):
            return
        config = expand(parsed(text)) if text else {}
        out = {}
        if parts[0] == "device":
            components = config.get("components")
            root = slim(config)
            for key, raw in list(components.items() if isinstance(components, dict) else ())[:MAX_COMPONENTS]:
                own = expand(raw, config.get("~"))
                if own.get("platform") in KINDS:
                    out[str(key)[:80]] = {**root, **slim(own)}
        elif config:
            out[""] = {**slim(config), "platform": parts[0]}
        # A template light takes commands written as templates, which cannot be run.
        out = {k: c for k, c in out.items() if c["platform"] != "light" or c.get("schema") in (None, "basic", "default", "json")}
        self.stale.discard(topic)
        old = self.found.get(topic)
        room = MAX_DEVICES - sum(len(v) for v in self.found.values()) + len(old or ())
        if len(out) > room:
            self.full, out = True, dict(list(out.items())[:max(0, room)])
        if out == (old or {}):
            return
        if out:
            same = self.pool.setdefault
            self.found[topic] = {part: {same(k, k): same(repr(v), v) for k, v in cfg.items()} for part, cfg in out.items()}
        else:
            del self.found[topic]
        self.dirty = True
        self._later()

    def _rebuild(self):
        self.dirty = False
        entities = {}
        for topic, parts in self.found.items():
            for part, cfg in parts.items():
                eid = slug(cfg.get("unique_id") or f"{topic[:-len('/config')].partition('/')[2]}_{part}")
                if eid:
                    entities[eid] = cfg
        self.entities, self.kept, self.pool = entities, {}, {}
        topics = {}
        for eid, cfg in entities.items():
            for topic in {*(cfg.get(k) for k in TOPIC_KEYS), *(a.get("topic") for a in cfg.get("availability") or [])}:
                topics.setdefault(topic, []).append(eid)
        topics = {t: ids for t, ids in topics.items() if valid_topic(t)}
        fresh, self.entity_topics = topics.keys() - self.entity_topics, topics
        self.last_payload = {t: v for t, v in self.last_payload.items() if t in topics}
        self.stamps = {t: v for t, v in self.stamps.items() if t in topics}
        self.seen = {k: v for k, v in self.seen.items() if not k.startswith("device:") or k[7:] in entities}
        self._topics(fresh)

    # --- State

    def _read(self, cfg, topic_key, template_key="value_template"):
        topic = cfg.get(topic_key)
        return template(cfg.get(template_key), self.last_payload.get(topic)) if isinstance(topic, str) else None

    def _online(self, cfg):
        rules = cfg.get("availability") or ([{"topic": cfg.get("availability_topic"), "value_template": cfg.get("availability_template")}]
                                            if cfg.get("availability_topic") else [])
        said = []
        for rule in rules:
            topic = rule.get("topic")
            value = template(rule.get("value_template"), self.last_payload.get(topic)) if isinstance(topic, str) else None
            if value is not None:
                said.append(word(value) != word(rule.get("payload_not_available", cfg.get("payload_not_available", "offline"))))
        if not said:
            return True
        return all(said) if cfg.get("availability_mode") == "all" else any(said)

    def _switch(self, value, cfg):
        if value is None:
            return None
        if word(value) == word(cfg.get("state_on", cfg.get("payload_on", "ON"))):
            return True
        return False if word(value) == word(cfg.get("state_off", cfg.get("payload_off", "OFF"))) else None

    def _record(self, eid, cfg):
        kind = cfg.get("platform")
        device = cfg.get("device") or {}
        group = str(device.get("name") or "")[:80]
        name = str(cfg.get("name") or "")[:80]
        out = {"kind": kind, "name": f"{group} {name}".strip() if group and not name.startswith(group) else name or group or eid,
               "group": group, "area": str(device.get("suggested_area") or "")[:80], "online": self._online(cfg),
               "icon": ICONS.get(kind, "plug"), "cls": str(cfg.get("device_class") or "")[:40],
               "unit": str(cfg.get("unit_of_measurement") or "")[:16]}
        assumed = kind in ("switch", "light") and not cfg.get("state_topic")
        age = time.monotonic() - self.stamps[cfg["state_topic"]][1] if cfg.get("state_topic") in self.stamps else None
        if kind in ("sensor", "number", "select"):
            out["state"] = clean(self._read(cfg, "state_topic"))
        if kind in ("binary_sensor", "switch"):
            out["on"] = self._switch(self._read(cfg, "state_topic"), cfg)
        if kind == "light":
            scale = number(cfg.get("brightness_scale")) or 255
            if cfg.get("schema") == "json":
                data = parsed(self.last_payload.get(cfg.get("state_topic")) or "")
                data = data if isinstance(data, dict) else {}
                out["on"] = self._switch(data.get("state"), {})
                modes = cfg.get("supported_color_modes")
                out["dim"] = bool(cfg.get("brightness") or (isinstance(modes, list) and modes != ["onoff"]))
                level = number(data.get("brightness"))
            else:
                out["on"] = self._switch(self._read(cfg, "state_topic", "state_value_template"), cfg)
                out["dim"] = bool(cfg.get("brightness_command_topic"))
                level = number(self._read(cfg, "brightness_state_topic", "brightness_value_template"))
            if out["dim"]:
                out["level"] = 0 if out["on"] is False else None if level is None else max(0, min(1, level / scale))
        if kind == "number":
            low, high = number(cfg.get("min")), number(cfg.get("max"))
            low, high = 1 if low is None else low, 100 if high is None else high
            step = number(cfg.get("step"))
            out.update(min=plain_number(low), max=plain_number(high), step=plain_number(step) if step and step > 0 else 1)
            if (n := number(out.get("state"))) is not None and high > low:
                out["level"] = max(0, min(1, (n - low) / (high - low)))
        if kind == "select":
            options = cfg.get("options")
            out["options"] = [str(o)[:80] for o in options[:60]] if isinstance(options, list) else []
        if kind == "cover":
            state = self._read(cfg, "state_topic")
            if state is not None:
                out["state"] = clean(state)
                out["on"] = word(state) != word(cfg.get("state_closed", "closed"))
            shut, full = number(cfg.get("position_closed")), number(cfg.get("position_open"))
            shut, full = 0 if shut is None else shut, 100 if full is None else full
            position = number(self._read(cfg, "position_topic", "position_template"))
            if position is not None and full != shut:
                out["level"] = max(0, min(1, (position - shut) / (full - shut)))
                out["on"] = out["level"] > 0
            out["move"] = valid_topic(cfg.get("set_position_topic"))
            out["stop"] = cfg.get("payload_stop", "STOP") is not None
        if assumed:
            out.update(assumed=True, on=self.assumed.get(eid))
        if age is not None and kind in ("sensor", "binary_sensor"):
            expiry, delay = number(cfg.get("expire_after")), number(cfg.get("off_delay"))
            if expiry and age >= expiry > 0:
                out.update(online=False, state=None, on=None)
            elif kind == "binary_sensor" and delay and out.get("on") and age >= delay > 0:
                out["on"] = False
        return {k: v for k, v in out.items() if v is not None and v != ""}

    def _later(self):
        if self.timer is None:
            self.timer = asyncio.get_running_loop().call_later(max(0.0, GAP - (time.monotonic() - self.flushed)), self._flush)

    def _flush(self):
        if self.timer:
            self.timer.cancel()
        self.timer = None
        self.flushed = now = time.monotonic()
        if self._moved():
            self._track()
        if self.dirty:
            self._rebuild()
        records, due = {}, []
        kept, moved, self.moved = self.kept, self.moved, set()
        self.readers = self._readers()
        editing, every = self.readers
        for eid, cfg in self.entities.items():
            # Only what the pages use goes to the screens. The editor's variables offer everything while it is open.
            if not (editing or eid in self.words):
                device = cfg.get("device") or {}
                if not any(not g or g in (device.get("name"), device.get("suggested_area")) for g in self.listed):
                    continue
            if eid in kept and eid not in moved and not cfg.get("expire_after") and not cfg.get("off_delay"):
                records[eid] = kept[eid]
                continue
            record = records[eid] = self._record(eid, cfg)
            stamp = self.stamps.get(cfg.get("state_topic"))
            if stamp:
                due += [stamp[1] + wait - now for wait in (number(cfg.get("expire_after")), number(cfg.get("off_delay"))) if wait]
            value = record.get("state", record.get("on"))
            at = max((self.stamps[cfg[k]][0] for k in TOPIC_KEYS[:3] if cfg.get(k) in self.stamps), default=None)
            entry = self.seen.get(f"device:{eid}")
            if value is not None and at and (not entry or at > entry["at"]):
                self._keep(f"device:{eid}", value, at)
        self.kept = records
        if self.wake:
            self.wake.cancel()
            self.wake = None
        if due := [d for d in due if d > 0]:
            self.wake = asyncio.get_running_loop().call_later(min(due) + 0.01, self._flush)
        values, cards = {}, {}
        for key, (_, _, unit, name) in self.tracked.items():
            entry = self.seen.get(key)
            card = {"name": name, "unit": unit}
            if entry:
                card.update(value=entry["value"], at=entry["at"], history=list(entry["history"]))
                if key.startswith("value:"):
                    values[key[6:]] = entry["value"]
            cards[key] = card
        every = every or "mqtt_cards" in self.words
        for eid in records:
            if (every or eid in self.carded) and (entry := self.seen.get(f"device:{eid}")):
                cards[f"device:{eid}"] = {"at": entry["at"], "history": list(entry["history"])}
        on = {eid: r["on"] for eid, r in records.items() if "on" in r}
        on.update({key: self._lit(v, *self.switches.get(key, ((), ()))) for key, v in values.items()})
        ratio = {}
        for key, (low, high) in self.ranges.items():
            if (n := number(values.get(key))) is not None and high > low:
                ratio[key] = max(0, min(1, (n - low) / (high - low)))
        self.publish({"connected": self.problem == "ready", "values": values, "on": on, "ratio": ratio,
                      "state": {eid: r["state"] for eid, r in records.items() if "state" in r},
                      "level": {eid: r["level"] for eid, r in records.items() if "level" in r}})
        # In a list so the editor's variable picker skips the details of each record.
        self.publish([records], part="entities")
        self.publish([cards], part="cards")

    def status(self):
        if self.problem == "ready" and self.client and self.client.refused:
            return "error", self.t("mqtt.subscription_refused"), "host"
        if self.problem == "ready" and self.full:
            return "warn", self.t("mqtt.too_many", n=MAX_DEVICES)
        if self.problem == "ready":
            return "ok", self.t("mqtt.connected", n=len(self.entities))
        key = {"setup": "mqtt.enter_the_address", "connecting": "mqtt.connecting", "auth": "mqtt.bad_login", "tls": "mqtt.bad_certificate",
               "dns": "mqtt.unknown_host", "subscribe": "mqtt.subscription_refused", "closed": "mqtt.closed", "protocol": "mqtt.closed",
               "other": "mqtt.closed"}.get(self.problem, "mqtt.unreachable")
        level = "warn" if self.problem in ("setup", "connecting") else "error"
        return level, self.t(key), {"mqtt.bad_login": "password", "mqtt.bad_certificate": "tls"}.get(key, "host")

    # --- Publishing

    async def _send(self, topic, payload, retain=False):
        if not valid_topic(topic):
            raise ValueError(self.t("mqtt.bad_topic"))
        if not self.client or not self.client.connected:
            raise RuntimeError(self.t("mqtt.not_connected"))
        await self.client.publish(topic, payload, bool(retain))

    def _device(self, device, kinds=KINDS):
        cfg = self.entities.get(device)
        if cfg is None:
            raise ValueError(self.t("mqtt.pick_a_device"))
        if cfg.get("platform") not in kinds:
            raise ValueError(self.t("mqtt.cant_do_that"))
        return cfg

    def _guess(self, device, on):
        if not self.entities[device].get("state_topic"):
            self.assumed[device] = on
            self.moved.add(device)
            self._later()

    def _filled(self, cfg, value, template_key="command_template"):
        out = command(cfg.get(template_key), value)
        if value is None or out is None:
            raise ValueError(self.t("mqtt.cant_do_that"))
        return out

    async def _command(self, cfg, value, topic_key="command_topic", template_key="command_template"):
        await self._send(cfg.get(topic_key), self._filled(cfg, value, template_key), cfg.get("retain"))

    @action("publish", "mqtt.publish", icon="send", fields=[
        field("topic", "mqtt.topic", kind="remote", url="/p/mqtt/topics", custom=True),
        field("payload", "mqtt.payload", kind="textarea", help="mqtt.payload_help"),
        field("retain", "mqtt.retain", kind="bool", default=False, help="mqtt.retain_help"),
    ])
    async def publish_message(self, topic="", payload="", retain=False):
        await self._send(str(topic).strip(), logic.render(payload, self.host.state), retain)

    @action("switch", "mqtt.switch_a_topic", icon="power", active="mqtt.on.{state}", fields=[
        field("topic", "mqtt.command_topic", kind="remote", url="/p/mqtt/topics", custom=True),
        field("mode", "mqtt.what_to_do", kind="select", default="toggle", choices=MODES),
        field("payload_on", "mqtt.payload_on", default="ON"),
        field("payload_off", "mqtt.payload_off", default="OFF"),
        value_field(),
        field("retain", "mqtt.retain", kind="bool", default=False, help="mqtt.retain_help"),
    ])
    async def switch(self, topic="", mode="toggle", payload_on="ON", payload_off="OFF", state="", retain=False):
        topic = str(topic).strip()
        if state:
            value = self.host.state.get("mqtt", {}).get("values", {}).get(state)
            current = value is not None and self._lit(value, [str(payload_on)], [str(payload_off)])
        else:
            current = self.sent.get(topic)
        on = mode == "on" or (mode == "toggle" and not current)
        await self._send(topic, logic.render(payload_on if on else payload_off, self.host.state), retain)
        self.sent[topic] = on

    @action("device", "mqtt.control_a_device", icon="plug", active="mqtt.on.{device}", fields=[
        device_field(), field("mode", "mqtt.what_to_do", kind="select", default="toggle", choices=MODES),
    ])
    async def device(self, device="", mode="toggle"):
        cfg = self._device(device, ("switch", "light", "button", "cover"))
        kind = cfg["platform"]
        if kind == "button":
            return await self._command(cfg, cfg.get("payload_press", "PRESS"))
        on = mode == "on" or (mode == "toggle" and not self._record(device, cfg).get("on"))
        if kind == "cover":
            return await self._command(cfg, cfg.get("payload_open", "OPEN") if on else cfg.get("payload_close", "CLOSE"))
        if kind == "light" and cfg.get("schema") == "json":
            await self._send(cfg.get("command_topic"), json.dumps({"state": "ON" if on else "OFF"}), cfg.get("retain"))
        else:
            await self._command(cfg, cfg.get("payload_on", "ON") if on else cfg.get("payload_off", "OFF"))
        self._guess(device, on)

    async def _level(self, device, ratio):
        cfg = self._device(device, ("light", "number", "cover"))
        ratio = max(0.0, min(1.0, ratio))
        kind, record = cfg["platform"], self._record(device, cfg)
        if kind == "number":
            from decimal import Decimal

            low, step = record["min"], record["step"]
            digits = min(12, max(0, *(-Decimal(repr(float(x))).as_tuple().exponent for x in (low, step))))
            text = f"{min(low + round(ratio * (record['max'] - low) / step) * step, record['max']):.{digits}f}"
            return await self._command(cfg, text.rstrip("0").rstrip(".") if "." in text else text)
        if kind == "cover":
            if not record.get("move"):
                raise ValueError(self.t("mqtt.cant_do_that"))
            shut, full = number(cfg.get("position_closed")), number(cfg.get("position_open"))
            shut, full = 0 if shut is None else shut, 100 if full is None else full
            return await self._command(cfg, round(shut + ratio * (full - shut)), "set_position_topic", "set_position_template")
        if not record.get("dim"):
            raise ValueError(self.t("mqtt.cant_do_that"))
        if not ratio:
            return await self.device(device, "off")
        level = max(1, round(ratio * (number(cfg.get("brightness_scale")) or 255)))
        if cfg.get("schema") == "json":
            await self._send(cfg.get("command_topic"), json.dumps({"state": "ON", "brightness": level}), cfg.get("retain"))
        else:
            order = cfg.get("on_command_type")
            # Both are written before either is sent, so a light never gets half of it.
            bright = self._filled(cfg, level, "brightness_command_template")
            turn_on = None if order == "brightness" else self._filled(cfg, cfg.get("payload_on", "ON"))
            steps = [(cfg.get("brightness_command_topic"), bright)]
            if turn_on is not None:
                steps.insert(0 if order == "first" else 1, (cfg.get("command_topic"), turn_on))
            for topic, payload in steps:
                await self._send(topic, payload, cfg.get("retain"))
        self._guess(device, True)

    @control("level", "mqtt.device_level", icon="sliders", value="mqtt.level.{device}", tap="mqtt.device", fields=[device_field()])
    async def level(self, value=0, device=""):
        await self._level(device, float(value))

    @action("set_level", "mqtt.set_a_level", icon="sliders", fields=[
        device_field(), field("percent", "mqtt.level", kind="range", default=50, min=0, max=100, step=5, plus="mqtt.percent"),
    ])
    async def set_level(self, device="", percent=50):
        await self._level(device, float(percent) / 100)

    @control("topic_level", "mqtt.topic_slider", icon="sliders", value="mqtt.ratio.{state}", fields=[
        field("topic", "mqtt.command_topic", kind="remote", url="/p/mqtt/topics", custom=True),
        field("min", "mqtt.minimum", kind="number", default=0),
        field("max", "mqtt.maximum", kind="number", default=100),
        field("payload", "mqtt.payload", default="{value}", help="mqtt.slider_payload_help"),
        value_field(),
        field("retain", "mqtt.retain", kind="bool", default=False, help="mqtt.retain_help"),
    ])
    async def topic_level(self, value=0, topic="", min=0, max=100, payload="{value}", state="", retain=False):
        low, high = number(min), number(max)
        low, high = 0 if low is None else low, 100 if high is None else high
        level = low + float(value) * (high - low)
        level = round(level) if high - low >= 10 else tidy(level)
        text = str(payload or "{value}").replace("{value}", str(level))
        await self._send(str(topic).strip(), logic.render(text, self.host.state), retain)

    @action("command", "mqtt.move_a_cover", icon="window", fields=[
        device_field(),
        field("command", "mqtt.what_to_do", kind="select", default="open",
              choices=[["open", "mqtt.open"], ["stop", "mqtt.stop"], ["close", "mqtt.close"]]),
    ])
    async def command(self, device="", command="open"):
        cfg = self._device(device, ("cover",))
        key, default = {"open": ("payload_open", "OPEN"), "stop": ("payload_stop", "STOP"), "close": ("payload_close", "CLOSE")}[command]
        await self._command(cfg, cfg.get(key, default))

    @action("option", "mqtt.pick_an_option", icon="list", fields=[
        device_field(), field("option", "mqtt.option", kind="remote", url="/p/mqtt/options?device={device}"),
    ])
    async def option(self, device="", option=""):
        cfg = self._device(device, ("select",))
        if option not in self._record(device, cfg)["options"]:
            raise ValueError(self.t("mqtt.pick_an_option"))
        await self._command(cfg, option)

    # --- Lists for the editor

    def routes(self):
        return [("GET", name, self._route(getattr(self, f"_list_{name}")))
                for name in ("topics", "paths", "values", "devices", "groups", "options", "sources")]

    def _route(self, lister):
        async def handler(req):
            if req["role"] == "view":
                raise web.HTTPForbidden()
            return web.json_response(await lister(req.query))
        return handler

    async def _browse(self):
        """The topics of the broker, from a second connection that only lives while the editor asks."""
        if not str(self.config.get("host") or "").strip():
            return {}
        if not self.browser:
            host, port, options = self._options()
            topics = {}

            def seen(topic, payload):
                if topic in topics or len(topics) < MAX_TOPICS:
                    text = decode(payload) if len(payload) <= SAMPLE else None
                    topics[topic] = text

            client = MqttClient(host, port, client_id=f"dashhub-{secrets.token_hex(6)}", topics=["#"], on_message=seen, **options)
            # What the broker kept arrives right after the subscription: everyone who asks meanwhile waits for it.
            self.browser = browser = {"topics": topics, "until": time.monotonic() + BROWSE, "ready": time.monotonic() + 1.5}

            async def run():
                task = asyncio.create_task(client.run())
                try:
                    while time.monotonic() < browser["until"]:
                        await asyncio.sleep(1)
                finally:
                    task.cancel()
                    await asyncio.gather(task, return_exceptions=True)
                    if self.browser is browser:
                        self.browser = None

            browser["task"] = asyncio.create_task(run())
        browser = self.browser
        await asyncio.sleep(max(0.0, browser["ready"] - time.monotonic()))
        browser["until"] = time.monotonic() + BROWSE
        return browser["topics"]

    async def _list_topics(self, query):
        configs = self._prefix() + "/"
        return [{"value": t, "label": t} for t in sorted(await self._browse()) if not (t.startswith(configs) and t.endswith("/config"))]

    async def _list_paths(self, query):
        topic = query.get("topic", "")
        if not valid_filter(topic) or topic.startswith(("value:", "device:")):
            return []
        out = {}

        def walk(node, path, depth):
            if len(out) >= 100:
                return
            if isinstance(node, (dict, list)) and depth < 6:
                for key, child in node.items() if isinstance(node, dict) else enumerate(node[:20]):
                    walk(child, f"{path}.{key}" if path else str(key), depth + 1)
            elif path:
                out[path] = f"{path} ({str(node)[:40]})"

        for name, text in (await self._browse()).items():
            if text and matches(topic, name):
                walk(parsed(text), "", 0)
        return [{"value": k, "label": v} for k, v in out.items()]

    async def _list_values(self, query):
        return [{"value": key[6:], "label": v[3]} for key, v in self.tracked.items() if key.startswith("value:")]

    async def _list_devices(self, query):
        found = [(eid, self._record(eid, cfg)) for eid, cfg in self.entities.items()]
        return sorted(({"value": eid, "label": r["name"]} for eid, r in found), key=lambda o: o["label"].lower())

    async def _list_groups(self, query):
        names = set()
        for cfg in self.entities.values():
            device = cfg.get("device") or {}
            names.update(str(n)[:80] for n in (device.get("suggested_area"), device.get("name")) if n)
        return [{"value": "", "label": self.t("mqtt.all_devices")}, *({"value": n, "label": n} for n in sorted(names))]

    async def _list_options(self, query):
        cfg = self.entities.get(query.get("device"))
        return [{"value": o, "label": o} for o in self._record(query["device"], cfg).get("options", [])] if cfg else []

    async def _list_sources(self, query):
        out = [{**o, "value": f"value:{o['value']}", "group": self.t("mqtt.named_values")} for o in await self._list_values(query)]
        out += [{**o, "value": f"device:{o['value']}", "group": self.t("mqtt.devices")} for o in await self._list_devices(query)]
        return out + [{**o, "group": self.t("mqtt.topics")} for o in await self._list_topics(query)]

    def stream_deck(self, w, wide, high):
        if w.get("type") == "mqtt.value":
            source = str(w.get("source") or "")
            key = source if source.startswith(("value:", "device:")) else f"{source}|{str(w.get('path') or '').strip()}"
            card = ((self.host.state.get("mqtt_cards") or [{}])[0]).get(key) or {}
            record = ((self.host.state.get("mqtt_entities") or [{}])[0]).get(source[7:]) if source.startswith("device:") else None
            record = record or card
            value = record.get("value", record.get("state", record.get("on")))
            if isinstance(value, bool):
                words = BINARY.get(record.get("cls"), ("mqtt.on", "mqtt.off")) if record.get("kind") == "binary_sensor" else ("mqtt.on", "mqtt.off")
                text = self.t(words[0 if value else 1])
            else:
                text = "…" if value is None else f"{value} {w.get('unit') or record.get('unit') or ''}".strip()
            return {"faces": [keyart.big(text, str(w.get("name") or record.get("name") or ""))]}
        if w.get("type") == "mqtt.device":
            record = ((self.host.state.get("mqtt_entities") or [{}])[0]).get(w.get("device"))
            if not record:
                return None
            press = record["kind"] in ("switch", "light", "button", "cover")
            return {"faces": [{"t": "icon", "icon": record["icon"], "foot": str(w.get("name") or record["name"]),
                               **({"fill": "on"} if record.get("on") else {}), **({"off": True} if not record["online"] else {}),
                               **({"do": [{"do": "mqtt.device", "device": w["device"]}]} if press else {})}]}
        return None
