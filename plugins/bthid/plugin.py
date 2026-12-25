from aiohttp import web

from dashhub import devices
from dashhub.api import Plugin, action, button, field, preset

AUTO = "auto"
PHONE = field("phone", "bthid.phone", kind="remote", url="/p/bthid/phones", default=AUTO)
MEDIA = [["play_pause", "bthid.play_pause"], ["next", "bthid.next"], ["previous", "bthid.previous"], ["stop", "bthid.stop"], ["mute", "bthid.mute"],
         ["volume_up", "bthid.volume_up"], ["volume_down", "bthid.volume_down"], ["home", "bthid.home"], ["back", "bthid.back"], ["search", "bthid.search"],
         ["brightness_up", "bthid.brightness_up"], ["brightness_down", "bthid.brightness_down"]]
BUTTONS = [["left", "bthid.left"], ["right", "bthid.right"], ["middle", "bthid.middle"]]
MAX_TEXT = 1000
FAR = 2000


def whole(value, limit=FAR):
    return max(-limit, min(limit, round(float(value))))


class BluetoothInput(Plugin):
    id = "bthid"
    name = "bthid.name"
    description = "bthid.description"
    setup_help = "bthid.setup_help"
    icon = "bluetooth"
    keywords = ["Bluetooth", "HID", "trackpad", "touchpad", "keyboard", "mouse", "Companion", "Android"]
    scope = "network"
    opt_in = True
    settings = [field("phones", "bthid.phones", kind="manager", url="/p/bthid/detected", help="bthid.phones_help")]
    widgets = [
        dict(type="bthid.trackpad", label="bthid.trackpad", icon="mouse", w=8, h=6, may=["bthid.move", "bthid.click", "bthid.scroll"], fields=[
            PHONE, field("speed", "bthid.speed", kind="range", min=0.5, max=4, step=0.5, default=1.5),
            field("buttons", "bthid.show_buttons", kind="bool", default=True)]),
        dict(type="bthid.keyboard", label="bthid.keyboard", icon="keyboard", w=8, h=4, may=["bthid.keys", "bthid.text", "bthid.media"], fields=[
            PHONE, field("media", "bthid.show_media", kind="bool", default=True)]),
    ]
    presets = [
        button("bthid.copy", "copy", "bthid.keys", keys="ctrl+c", phone=AUTO),
        button("bthid.paste", "layers", "bthid.keys", keys="ctrl+v", phone=AUTO),
        button("bthid.play_pause", "play", "bthid.media", key="play_pause", phone=AUTO),
        button("bthid.volume_up", "plus", "bthid.media", key="volume_up", phone=AUTO),
        button("bthid.volume_down", "minus", "bthid.media", key="volume_down", phone=AUTO),
        preset("bthid.trackpad", "mouse", "bthid.trackpad", w=8, h=8),
    ]

    @property
    def phones(self):
        return self.host.phones.all() if self.host.phones else {}

    async def start(self):
        if self.host.phones:
            self.host.phones.watchers.add(self._tell)
        self._tell()

    async def stop(self):
        if self.host.phones:
            self.host.phones.watchers.discard(self._tell)

    def _tell(self):
        out = {}
        for uid, p in self.phones.items():
            hid = p["hid"]
            out[uid] = {"name": p["name"], "ready": hid["ready"], "why": hid["why"], "connected": bool(hid["host"]),
                        "host": next((h["name"] for h in hid["hosts"] if h["address"] == hid["host"]), None), "on": {hid["host"]: True} if hid["host"] else {}}
        best = next((p for p in out.values() if p["connected"]), next(iter(out.values()), None))
        self.publish({"count": len(out), "phones": {**({AUTO: best} if best else {}), **out}})

    def status(self):
        phones = self.phones
        if not phones:
            return "warn", self.t("bthid.no_phone")
        return None if any(p["hid"]["host"] for p in phones.values()) else ("warn", self.t("bthid.no_host"))

    def _phone(self, phone):
        phones = self.phones
        if phone in (None, "", AUTO):
            # The phone that shows the button, when it is a keyboard itself, else the one that is connected to something.
            mine = str(devices.acting.get() or "").removeprefix("a:")
            linked = [uid for uid, p in phones.items() if p["hid"]["host"]]
            phone = mine if mine in linked else next(iter(linked), next(iter(phones), None))
        if phone not in phones:
            raise RuntimeError(self.t("bthid.no_phone"))
        return phone, phones[phone]

    def _send(self, phone, **command):
        uid, about = self._phone(phone)
        if not about["hid"]["host"]:
            raise RuntimeError(self.t("bthid.no_host"))
        try:
            self.host.phones.push(uid, command)
        except ConnectionError:
            raise RuntimeError(self.t("bthid.phone_silent", name=about["name"])) from None

    @action("keys", "bthid.send_keys", icon="keyboard", fields=[field("keys", "bthid.shortcut", kind="keys"), PHONE])
    async def keys(self, keys="", phone=AUTO):
        if keys := str(keys).strip().lower()[:80]:
            self._send(phone, do="keys", keys=keys)

    @action("text", "bthid.type_text", icon="type", fields=[field("text", "bthid.text", kind="template"), PHONE])
    async def text(self, text="", phone=AUTO):
        from dashhub.logic import render

        if text := render(str(text), self.host.state)[:MAX_TEXT]:
            self._send(phone, do="text", text=text)

    @action("media", "bthid.media_key", icon="play", fields=[field("key", "bthid.button", kind="select", choices=MEDIA, default="play_pause"), PHONE])
    async def media(self, key="play_pause", phone=AUTO):
        if key not in {k for k, _ in MEDIA}:
            raise ValueError(key)
        self._send(phone, do="media", key=key)

    @action("click", "bthid.click", icon="mouse", fields=[field("button", "bthid.button", kind="select", choices=BUTTONS, default="left"),
                                                          field("hold", "bthid.hold", kind="select", default="click", advanced=True, choices=[
                                                              ["click", "bthid.hold_click"], ["down", "bthid.hold_down"], ["up", "bthid.hold_up"]]), PHONE])
    async def click(self, button="left", hold="click", phone=AUTO):
        if button not in {b for b, _ in BUTTONS} or hold not in ("click", "down", "up"):
            raise ValueError(button)
        self._send(phone, do="click", button=button, hold=hold)

    @action("scroll", "bthid.scroll", icon="mouse", fields=[field("y", "bthid.notches", kind="number", default=-3), field("x", "bthid.sideways", kind="number", default=0, advanced=True), PHONE])
    async def scroll(self, y=-3, x=0, phone=AUTO):
        self._send(phone, do="scroll", x=whole(x or 0, 100), y=whole(y or 0, 100))

    @action("move", "bthid.move", icon="mouse", fields=[field("x", "bthid.x", kind="number", default=0), field("y", "bthid.y", kind="number", default=0), PHONE])
    async def move(self, x=0, y=0, phone=AUTO):
        self._send(phone, do="move", x=whole(x or 0), y=whole(y or 0))

    @action("connect", "bthid.connect", icon="bluetooth", active="bthid.phones.{phone}.on.{host}", select=True, guess=False, fields=[
        PHONE, field("host", "bthid.host", kind="remote", url="/p/bthid/hosts?phone={phone}", help="bthid.host_help")])
    async def connect(self, phone=AUTO, host=""):
        uid, about = self._phone(phone)
        if host not in {h["address"] for h in about["hid"]["hosts"]}:
            raise RuntimeError(self.t("bthid.host_unknown"))
        self.host.phones.push(uid, {"do": "connect", "host": host})

    def routes(self):
        return [("GET", "phones", self.phones_route), ("GET", "hosts", self.hosts_route), ("GET", "detected", self.detected_route)]

    async def phones_route(self, _):
        return web.json_response([{"value": AUTO, "label": self.t("bthid.auto"), "icon": "smartphone"},
                                  *({"value": uid, "label": p["name"], "icon": "smartphone"} for uid, p in self.phones.items())])

    async def hosts_route(self, req):
        try:
            _, about = self._phone(req.query.get("phone"))
        except RuntimeError:
            return web.json_response([])
        return web.json_response([{"value": h["address"], "label": h["name"], "icon": "bluetooth"} for h in about["hid"]["hosts"]])

    def _said(self, hid):
        if hid["host"]:
            return self.t("bthid.connected_to", name=next((h["name"] for h in hid["hosts"] if h["address"] == hid["host"]), hid["host"]))
        return self.t({"old_android": "bthid.why_old", "no_bluetooth": "bthid.why_none", "off": "bthid.why_off", "permission": "bthid.why_permission",
                       "unsupported": "bthid.why_unsupported", "taken": "bthid.why_taken", "stopped": "bthid.why_stopped"}.get(hid["why"], "bthid.no_host"))

    async def detected_route(self, _):
        return web.json_response({"empty": self.t("bthid.no_phone_yet"), "items": [
            {"id": uid, "label": p["name"], "icon": "smartphone", "detail": self._said(p["hid"]), "online": bool(p["hid"]["host"])} for uid, p in self.phones.items()]})
