import asyncio
import ipaddress
import math
import re
import secrets
import socket
import time

from aiohttp import web

from dashhub.dashboard import tiles
from dashhub.api import Plugin, action, button, control, field, slider
from dashhub.core.logic import render
from dashhub.toolkit.manager import Manager
from dashhub.core.paths import read_json, write_json
from dashhub.toolkit.surface import Surface

from . import wire

# app: (name, port it listens on, port it answers on, icon, {address: (what it is, kind)})
APPS = {
    "vrchat": ("VRChat", 9000, 9001, "globe", {
        "/input/Jump": ("osc.vr_jump", "press"), "/input/Voice": ("osc.vr_voice", "press"), "/input/MoveForward": ("osc.vr_forward", "press"),
        "/input/MoveBackward": ("osc.vr_backward", "press"), "/input/MoveLeft": ("osc.vr_left", "press"), "/input/MoveRight": ("osc.vr_right", "press"),
        "/input/ComfortLeft": ("osc.vr_turn_left", "press"), "/input/ComfortRight": ("osc.vr_turn_right", "press"), "/input/Run": ("osc.vr_run", "press"),
        "/input/Vertical": ("osc.vr_vertical", "level"), "/input/Horizontal": ("osc.vr_horizontal", "level")}),
    "resolume": ("Resolume", 7000, 7001, "layers", {
        "/composition/master": ("osc.rs_master", "level"), "/composition/video/opacity": ("osc.rs_opacity", "level"), "/composition/audio/volume": ("osc.rs_volume", "level"),
        "/composition/tempocontroller/tempotap": ("osc.rs_tap", "press"), "/composition/disconnectall": ("osc.rs_clear", "press"),
        **{f"/composition/layers/{n}/video/opacity": ("osc.rs_layer", "level") for n in range(1, 5)},
        **{f"/composition/columns/{n}/connect": ("osc.rs_column", "press") for n in range(1, 5)}}),
    "qlab": ("QLab", 53000, 53001, "play", {
        "/go": ("osc.ql_go", "press"), "/stop": ("osc.ql_stop", "press"), "/pause": ("osc.ql_pause", "press"), "/resume": ("osc.ql_resume", "press"),
        "/panic": ("osc.ql_panic", "press"), "/playhead/next": ("osc.ql_next", "press"), "/playhead/previous": ("osc.ql_previous", "press")}),
    "touchdesigner": ("TouchDesigner", 10000, 10001, "sliders", {}),
    "reaper": ("REAPER", 8000, 9000, "music", {
        "/play": ("osc.rp_play", "press"), "/stop": ("osc.rp_stop", "press"), "/record": ("osc.rp_record", "press"), "/master/volume": ("osc.rp_master", "level"),
        **{f"/track/{n}/volume": ("osc.rp_track", "level") for n in range(1, 5)}, **{f"/track/{n}/mute/toggle": ("osc.rp_mute", "press") for n in range(1, 5)}}),
    "ableton": ("Ableton Live (AbletonOSC)", 11000, 11001, "music", {
        "/live/song/start_playing": ("osc.rp_play", "press"), "/live/song/stop_playing": ("osc.rp_stop", "press"), "/live/song/tap_tempo": ("osc.rs_tap", "press")}),
    "other": ("osc.other_app", 8000, None, "signal", {}),
}
# These take a message with nothing in it: a value would mean something else to them.
BARE = {"qlab", "ableton"}
FIRST = "default"
TYPES = [["auto", "osc.type_auto"], ["float", "osc.type_float"], ["int", "osc.type_int"], ["text", "osc.type_text"], ["bool", "osc.type_bool"], ["none", "osc.type_none"]]
WHO = [["pc", "osc.who_pc"], ["network", "osc.who_network"]]
MAX_TARGETS = 32
MAX_HEARD = 400
MAX_TEXT = 200
PER_SECOND = 2000
TARGET = field("target", "osc.target", kind="remote", url="/p/osc/targets", default=FIRST)


def address_field(kind):
    return field("address", "osc.address", kind="remote", url=f"/p/osc/addresses?kind={kind}&target={{target}}", custom=True, placeholder="/example/1", help="osc.address_help")


def number(value, default=0.0):
    try:
        out = float(value)
    except (TypeError, ValueError):
        return default
    return out if math.isfinite(out) else default


def typed(text, kind="auto"):
    """What someone wrote, as the values to send: `1, 0.5, hello` is a whole number, a number and a text."""
    text = str(text)
    if kind == "none":
        return []
    if kind == "text":
        return [text]
    out = []
    for part in re.findall(r'\s*"[^"]*"\s*|[^,]+', text)[:wire.MAX_ARGS]:
        part = part.strip()
        if part.startswith('"') and part.endswith('"') and len(part) > 1:
            out.append(part[1:-1])
        elif kind == "bool":
            out.append(part.lower() in ("1", "true", "on", "yes"))
        elif kind in ("int", "float"):
            out.append(round(number(part)) if kind == "int" else number(part))
        elif re.fullmatch(r"-?\d{1,18}", part):
            out.append(int(part))
        elif re.fullmatch(r"-?\d*\.\d+", part):
            out.append(float(part))
        elif part.lower() in ("true", "false"):
            out.append(part.lower() == "true")
        elif part:
            out.append(part)
    return out


def shown(args):
    """The first value as the screens read it."""
    first = args[0] if args else None
    if isinstance(first, bool) or first is None:
        return first
    if isinstance(first, (int, float)):
        return round(first, 4) if math.isfinite(first) else None
    return "".join(c for c in first if c.isprintable())[:MAX_TEXT] if isinstance(first, str) else None


def level_of(value):
    return float(value) if isinstance(value, bool) else min(max(float(value), 0.0), 1.0) if isinstance(value, (int, float)) else None


class Port(asyncio.DatagramProtocol):
    def __init__(self, take):
        self.take, self.gone = take, asyncio.Event()

    def connection_lost(self, exc):
        self.gone.set()

    def datagram_received(self, data, addr):
        self.take(data, addr[0])

    def error_received(self, exc):
        # An app that is closed: Windows reports it on the next read of the same socket.
        pass


class Osc(Plugin):
    id = "osc"
    name = "osc.name"
    description = "osc.description"
    setup_help = "osc.setup_help"
    icon = "signal"
    keywords = ["OSC", "Open Sound Control", "VRChat", "QLab", "TouchDesigner", "Resolume", "REAPER", "Ableton", "TouchOSC", "DAW", "VJ"]
    scope = "network"
    opt_in = True
    always = True
    settings = [
        field("targets", "osc.targets", kind="manager", url="/p/osc/manage"),
        field("inputs", "osc.inputs", kind="manager", url="/p/osc/inputs", help="osc.inputs_help"),
        field("port", "osc.port", kind="number", default=9100, min=1024, max=65535, help="osc.port_help", advanced=True),
        field("who", "osc.who", kind="select", choices=WHO, default="pc", help="osc.who_help", advanced=True),
    ]
    presets = [
        button("osc.press", "target", "osc.press", target=FIRST, address=""),
        button("osc.toggle", "bolt", "osc.toggle", target=FIRST, address=""),
        slider("osc.level", "sliders", "osc.level", target=FIRST, address=""),
        button("osc.chatbox", "chat", "osc.chatbox", target=FIRST, text=""),
    ]

    surface = None

    def wanted(self):
        return bool(self.surface and self.surface.keys)

    def watching(self):
        return sorted(self.surface.keys) if self.surface else ()

    async def start(self):
        self.path = self.data_dir / "osc.targets.json"
        self.targets = [t for t in read_json(self.path, []) if isinstance(t, dict) and t.get("id") and t.get("host") and t.get("port")]
        self.values, self.ranges, self.heard = {}, {}, {}
        self.ports, self.failed, self.out, self.opening = {}, {}, None, asyncio.Lock()
        self.telling, self.window, self.trust, self.drawn = None, (0, 0), set(), None
        self.surface = Surface(self, self._echo, self._describe)
        self.manager = Manager(self, self._listing, {"add": self._flow_add, "edit": self._flow_edit, "remove": self._flow_remove})
        self.learning = Manager(self, lambda: {"items": self.surface.items(), "add": self.t("osc.add_input"), "empty": self.t("osc.no_inputs")},
                                {"add": self._flow_input, "edit": self.surface.edit, "remove": self.surface.remove})
        await self._listen()
        self.surface.start()
        self._tell()

    async def stop(self):
        self.manager.close()
        self.learning.close()
        self.surface.stop()
        if self.telling:
            self.telling.cancel()
        for transport in [*(p[0] for p in self.ports.values()), self.out]:
            if transport:
                transport.close()
        self.ports, self.out = {}, None

    async def configure(self):
        await self._listen()

    # The network

    async def _listen(self):
        """One door for what is sent to DashHub, and one per app that answers on a port of its own."""
        # An app on this computer is reached from 127.0.0.1, one elsewhere needs a door on the network.
        self.trust = {t["host"] for t in self.targets}
        everyone = self.config.get("who") == "network"
        wanted = {int(number(self.config.get("port"), 9100)): everyone}
        for t in self.targets:
            if t.get("answers"):
                wanted[int(t["answers"])] = wanted.get(int(t["answers"]), False) or not ipaddress.ip_address(t["host"]).is_loopback
        if self.out is None:
            self.out = (await self._open("0.0.0.0", 0))[0]
        self.failed = {}
        async with self.opening:
            for port, (transport, door, open_) in list(self.ports.items()):
                if wanted.get(port) != open_:
                    del self.ports[port]
                    transport.close()
                    # The number is free only once the socket is really closed.
                    await door.gone.wait()
            for port, open_ in wanted.items():
                if port in self.ports:
                    continue
                try:
                    self.ports[port] = (*await self._open("0.0.0.0" if open_ else "127.0.0.1", port), open_)
                except (OSError, OverflowError) as e:
                    self.failed[port] = str(e)

    async def _open(self, address, port):
        return await asyncio.get_running_loop().create_datagram_endpoint(lambda: Port(self._take), local_addr=(address, port), family=socket.AF_INET)

    def _allowed(self, address):
        ip = ipaddress.ip_address(address)
        return ip.is_loopback or address in self.trust or self.config.get("who") == "network" and ip.is_private

    def _take(self, data, address):
        second, n = int(time.monotonic()), self.window[1]
        self.window = (second, n + 1 if self.window[0] == second else 1)
        if self.window[1] > PER_SECOND or not self._allowed(address):
            return
        try:
            messages = wire.unpack(data)
        except ValueError:
            return
        for path, args in messages:
            value = shown(args)
            if path in self.heard or len(self.heard) < MAX_HEARD:
                self.heard[path] = value
            for t in self.targets:
                if t["host"] == address or ipaddress.ip_address(address).is_loopback and ipaddress.ip_address(t["host"]).is_loopback:
                    known = self.values.setdefault(t["id"], {})
                    if path in known or len(known) < MAX_HEARD:
                        known[path] = value
            self.surface.feed(path, level_of(value), value if isinstance(value, str) else None)
        self._later()

    def _echo(self, match, level):
        """A learned input follows DashHub: its value goes back to every app that was given."""
        for t in self.targets:
            self._send(t, match, [float(level)])
        return bool(self.targets)

    def _send(self, target, address, args):
        if not wire.valid_address(address):
            raise ValueError(self.t("osc.bad_address"))
        value = shown(args)
        if (level := level_of(value)) is not None:
            self.surface.mark(address, level)
        self.out.sendto(wire.pack(address, args), (target["host"], int(target["port"])))
        known = self.values.setdefault(target["id"], {})
        if args and (address in known or len(known) < MAX_HEARD):
            known[address] = value
        self._later()

    # What the screens read

    def _later(self):
        if self.telling is None:
            self.telling = asyncio.get_running_loop().call_later(0.05, self._tell)

    def _tell(self):
        self.telling = None
        self._read_ranges()
        values, levels, on = {}, {}, {}
        for t in self.targets:
            known = self.values.get(t["id"], {})
            values[t["id"]] = dict(known)
            on[t["id"]] = {k: True for k, v in known.items() if v is True or isinstance(v, (int, float)) and v > 0}
            scaled = levels[t["id"]] = {}
            for (id, address), spans in self.ranges.items():
                if (id == t["id"] or id == FIRST and t is self.targets[0]) and isinstance(v := known.get(address), (int, float)):
                    scaled.setdefault(address, {}).update({f"{low}_{high}": round(min(max((v - lo) / (hi - lo), 0), 1), 4) for (low, high), (lo, hi) in spans.items()})
        if self.targets:
            first = self.targets[0]["id"]
            values, levels, on = ({FIRST: x[first], **x} for x in (values, levels, on))
        self.publish({"apps": len(self.targets), "values": values, "levels": levels, "on": on})
        self.host.wake_automations()

    def _range(self, target, address, low, high):
        if (target, address) in self.ranges or len(self.ranges) < MAX_HEARD:
            self.ranges.setdefault((target, address), {})[(str(low), str(high))] = (number(low), number(high, 1.0))

    def _read_ranges(self):
        """The faders on the pages say between which values an address goes: what the app sends is shown on that scale."""
        deck = getattr(self.host, "deck", None)
        if deck is self.drawn:
            return
        self.drawn = deck
        for w in [*tiles.every(deck), *(r.get("control") or {} for r in self.surface.rows)]:
            if w.get("control") == "osc.level" and number(w.get("low")) != number(w.get("high"), 1.0):
                self._range(w.get("target") or FIRST, self._path(w.get("address")), w.get("low", 0), w.get("high", 1))

    def status(self):
        port = int(number(self.config.get("port"), 9100))
        if self.failed:
            return "warn", self.t("osc.port_taken", port=", ".join(map(str, self.failed))), "port" if port in self.failed else "targets"
        return None if self.targets or self.surface.rows else ("warn", self.t("osc.none_yet"), "targets")

    # Actions

    def _target(self, target):
        found = next((t for t in self.targets if t["id"] == target), None) if target not in (None, "", FIRST) else next(iter(self.targets), None)
        if not found:
            raise RuntimeError(self.t("osc.none_yet" if not self.targets else "osc.gone"))
        return found

    @staticmethod
    def _path(address):
        return str(address or "").strip()

    @action("send", "osc.send", icon="signal", fields=[
        TARGET, address_field("any"), field("value", "osc.value", kind="template", default="1", help="osc.value_help", when="type=auto|float|int|text|bool"),
        field("type", "osc.type", kind="select", choices=TYPES, default="auto", advanced=True)])
    async def send(self, target=FIRST, address="", value="1", type="auto"):
        self._send(self._target(target), self._path(address), typed(render(str(value), self.host.state), type))

    @action("press", "osc.press", icon="target", fields=[TARGET, address_field("press")])
    async def press(self, target=FIRST, address=""):
        found, address = self._target(target), self._path(address)
        if found.get("app") in BARE:
            return self._send(found, address, [])
        self._send(found, address, [1])
        await asyncio.sleep(0.1)
        self._send(found, address, [0])

    @action("toggle", "osc.toggle", icon="bolt", active="osc.on.{target}.{address}", fields=[
        TARGET, address_field("any"), field("on", "osc.when_on", default="1", advanced=True), field("off", "osc.when_off", default="0", advanced=True)])
    async def toggle(self, target=FIRST, address="", on="1", off="0"):
        found, address = self._target(target), self._path(address)
        now = self.values.get(found["id"], {}).get(address)
        self._send(found, address, typed(off if now is True or isinstance(now, (int, float)) and now > 0 else on))

    @action("chatbox", "osc.chatbox", icon="chat", fields=[TARGET, field("text", "osc.text", kind="template"), field("sound", "osc.chat_sound", kind="bool", default=False)])
    async def chatbox(self, target=FIRST, text="", sound=False):
        found = self._target(target) if target not in (None, "", FIRST) else next((t for t in self.targets if t.get("app") == "vrchat"), None) or self._target(FIRST)
        self._send(found, "/chatbox/input", [render(str(text), self.host.state)[:144], True, bool(sound)])

    @control("level", "osc.level", icon="sliders", value="osc.levels.{target}.{address}.{low}_{high}", fields=[
        TARGET, address_field("level"), field("low", "osc.low", kind="number", default=0, advanced=True), field("high", "osc.high", kind="number", default=1, advanced=True),
        field("whole", "osc.whole", kind="bool", default=False, advanced=True)])
    async def level(self, value, target=FIRST, address="", low=0, high=1, whole=False):
        found, address = self._target(target), self._path(address)
        lo, hi = number(low), number(high, 1.0)
        if lo == hi:
            raise ValueError(self.t("osc.same_range"))
        self._range(found["id"], address, low, high)
        out = lo + (hi - lo) * value
        self._send(found, address, [round(out) if whole else float(out)])

    # Lists for the editor

    def routes(self):
        return [("GET", "manage", self.manager.get), ("POST", "manage", self.manager.post), ("GET", "inputs", self.learning.get), ("POST", "inputs", self.learning.post),
                ("GET", "targets", self._targets_route), ("GET", "addresses", self._addresses_route), ("GET", "heard", self._heard_route)]

    def _app(self, key):
        name = APPS.get(key, APPS["other"])[0]
        return self.t(name) if name.startswith("osc.") else name

    async def _targets_route(self, _):
        first = {"value": FIRST, "label": self.t("osc.first_app"), "icon": "signal", **({"hint": self.targets[0]["name"]} if self.targets else {})}
        return web.json_response([first, *({"value": t["id"], "label": t["name"], "icon": APPS.get(t.get("app"), APPS["other"])[3], "hint": f"{t['host']}:{t['port']}"} for t in self.targets)])

    async def _addresses_route(self, req):
        kind = req.query.get("kind")
        try:
            target = self._target(req.query.get("target"))
        except RuntimeError:
            target = {}
        listed = {}
        for address, (label, what) in APPS.get(target.get("app"), APPS["other"])[4].items():
            if kind in ("any", what):
                n = re.search(r"\d+", address)
                listed[address] = self.t(label, n=n[0]) if n else self.t(label)
        # What the app itself sent is the surest list of what it understands.
        for address in sorted(self.values.get(target.get("id"), {})):
            listed.setdefault(address, address)
        return web.json_response([{"value": a, "label": label, **({"hint": a} if label != a else {})} for a, label in listed.items()])

    async def _heard_route(self, _):
        return web.json_response([{"value": a, "label": a, **({} if v is None else {"hint": str(v)})} for a, v in sorted(self.heard.items())])

    def _describe(self, match):
        return match

    # The apps in the settings

    def _listing(self):
        return {"items": [{"id": t["id"], "label": t["name"], "detail": f"{self._app(t.get('app'))} · {t['host']}:{t['port']}", "icon": APPS.get(t.get("app"), APPS["other"])[3],
                           "status": self.t("osc.port_taken", port=t["answers"]) if t.get("answers") in self.failed else "", "warn": t.get("answers") in self.failed,
                           "actions": [{"do": "edit", "label": self.t("osc.edit"), "icon": "edit"}, {"do": "remove", "label": self.t("osc.remove"), "icon": "trash", "danger": True}]}
                          for t in self.targets],
                "add": self.t("osc.add"), "empty": self.t("osc.none_yet")}

    async def _save(self):
        write_json(self.path, self.targets)
        await self._listen()
        self._tell()
        self.refresh()

    async def _details(self, flow, title, target):
        values, error = {"name": target.get("name"), "host": target.get("host") or "127.0.0.1", "port": target.get("port"), "answers": target.get("answers") or ""}, None
        while True:
            values = await flow.ask(title, [
                field("name", "osc.app_name"), field("host", "osc.host", placeholder="127.0.0.1", help="osc.host_help"),
                field("port", "osc.app_port", kind="number", min=1, max=65535, help="osc.app_port_help"),
                field("answers", "osc.answers", kind="number", min=1024, max=65535, help="osc.answers_help"),
            ], submit=self.t("osc.save"), values=values, error=error)
            try:
                found = await asyncio.get_running_loop().getaddrinfo(str(values.get("host") or "127.0.0.1").strip(), None, family=socket.AF_INET)
                host = found[0][4][0]
                port, answers = int(number(values.get("port"))), int(number(values.get("answers")))
                if not 1 <= port <= 65535 or answers and not 1024 <= answers <= 65535 or not (ip := ipaddress.ip_address(host)).is_private and not ip.is_loopback:
                    raise ValueError
            except (OSError, ValueError, UnicodeError):
                error = self.t("osc.bad_host")
                continue
            return {**target, "name": str(values.get("name") or "").strip()[:60] or self._app(target.get("app")), "host": host, "port": port, "answers": answers or None}

    async def _flow_add(self, flow, *_):
        if len(self.targets) >= MAX_TARGETS:
            raise RuntimeError(self.t("core.surface_full"))
        title = self.t("osc.add")
        picked = await flow.ask(title, [field("app", "osc.which_app", kind="variant", choices=[[k, self._app(k)] for k in APPS], default="vrchat", icons={k: a[3] for k, a in APPS.items()})],
                                submit=self.t("osc.next"))
        app = picked.get("app") if picked.get("app") in APPS else "other"
        target = await self._details(flow, title, {"id": secrets.token_hex(4), "app": app, "name": self._app(app), "port": APPS[app][1], "answers": APPS[app][2]})
        self.targets.append(target)
        await self._save()
        return self.t("osc.added", name=target["name"])

    async def _flow_edit(self, flow, row, _):
        target = self._target(row)
        fresh = await self._details(flow, self.t("osc.edit"), target)
        self.targets = [fresh if t["id"] == row else t for t in self.targets]
        await self._save()

    async def _flow_remove(self, flow, row, _):
        self.targets = [t for t in self.targets if t["id"] != row]
        self.values.pop(row, None)
        await self._save()

    async def _flow_input(self, flow, *_):
        title, error = self.t("osc.add_input"), None
        while True:
            values = await flow.ask(title, [field("how", "osc.how", kind="variant", default="learn", choices=[["learn", "osc.how_learn"], ["type", "osc.how_type"]]),
                                            field("address", "osc.address", kind="remote", url="/p/osc/heard", custom=True, placeholder="/example/1", when="how=type")],
                                    self.t("osc.input_intro", port=int(number(self.config.get("port"), 9100))), self.t("osc.next"), error=error)
            if values.get("how") != "type":
                flow.tell(title, self.t("osc.move_something"))
                address = await self.surface.heard()
                break
            address = self._path(values.get("address"))
            if wire.valid_address(address):
                break
            error = self.t("osc.bad_address")
        await self.surface.ask(flow, title, {"match": address})
