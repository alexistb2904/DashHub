import asyncio
import os
import secrets
import time

from aiohttp import web

from dashhub.stream_deck import keyart
from dashhub.api import Plugin, action, button, control, field, preset, slider
from dashhub.platform.interfaces import networks, refresh_allowed
from dashhub.toolkit.manager import Manager
from dashhub.core.paths import read_json, write_json

from . import androidtv, appletv, cec, denon, discover, infrared, musiccast, roku, tizen, webos
from .base import KEYS, slug

KINDS = {
    "androidtv": (androidtv.AndroidTV, androidtv.pair, "Android TV, Google TV", "android"),
    "webos": (webos.WebOS, webos.pair, "LG (webOS)", "tv"),
    "tizen": (tizen.Tizen, tizen.pair, "Samsung (Tizen)", "tv"),
    "appletv": (appletv.AppleTV, appletv.pair, "Apple TV", "apple"),
    "roku": (roku.Roku, roku.pair, "Roku", "tv"),
    "denon": (denon.Denon, denon.pair, "Denon, Marantz", "speaker"),
    "musiccast": (musiccast.MusicCast, musiccast.pair, "Yamaha MusicCast", "speaker"),
    "cec": (cec.Cec, cec.pair, "remotes.kind_cec", "tv"),
    "ir": (infrared.Infrared, None, "remotes.kind_ir", "remote"),
}
ADDRESSED = [k for k in KINDS if k not in ("cec", "ir")]
MAIN = "default"
MAX_DEVICES = 40
MAX_CODES = 200
SWEPT_KEPT = 60
MAX_TEXT = 500
DEVICE = field("device", "remotes.device", kind="remote", url="/p/remotes/devices", default=MAIN)
KEY = field("key", "remotes.button", kind="remote", url="/p/remotes/keys?device={device}", default="ok")
MODES = [["toggle", "remotes.toggle"], ["on", "remotes.turn_on"], ["off", "remotes.turn_off"]]
GROUPS = [["volume", "remotes.group_volume"], ["playback", "remotes.group_playback"], ["numbers", "remotes.group_numbers"],
          ["channels", "remotes.group_channels"], ["colors", "remotes.group_colors"]]
DOES = ("remotes.key", "remotes.power", "remotes.mute")
AT = "remotes.devices.{device}"
DECK_GROUPS = {"volume": ("volume_up", "mute", "volume_down"), "channels": ("channel_up", "channel_down"),
               "playback": ("previous", "rewind", "play_pause", "play", "pause", "stop", "forward", "next", "record"),
               "colors": ("red", "green", "yellow", "blue"), "numbers": ("1", "2", "3", "4", "5", "6", "7", "8", "9", "delete", "0", "enter")}
INKS = {"red": keyart.ALERT, "green": "#2e7d4f", "yellow": "#a87b00", "blue": "#2563a8"}
CROSS = {"up": (1, 0), "left": (0, 1), "ok": (1, 1), "right": (2, 1), "down": (1, 2), "back": (0, 2)}
FLAT_CROSS = {"back": (0, 0), "up": (1, 0), "ok": (2, 0), "left": (0, 1), "down": (1, 1), "right": (2, 1)}


class Remotes(Plugin):
    id = "remotes"
    name = "remotes.name"
    description = "remotes.description"
    setup_help = "remotes.setup_help"
    icon = "remote"
    keywords = ["Android TV", "Google TV", "Nvidia Shield", "Freebox", "LG", "webOS", "Samsung", "Tizen", "Apple TV", "Roku", "Denon", "Marantz", "HEOS", "Yamaha",
                "MusicCast", "HDMI-CEC", "Broadlink", "infrared", "remote control", "TV"]
    scope = "network"
    opt_in = True
    on_demand = True
    interval = 3
    settings = [field("devices", "remotes.devices", kind="manager", url="/p/remotes/manage")]
    widgets = [
        dict(type="remotes.remote", label="remotes.widget_remote", icon="remote", w=5, h=12, may=[*DOES, "remotes.open_app", "remotes.source", "remotes.text"], fields=[
            DEVICE,
            field("sound", "remotes.sound_from", kind="remote", url="/p/remotes/devices?same=1&can=volume", help="remotes.sound_from_help"),
            field("power", "remotes.power_with", kind="remote", url="/p/remotes/devices?same=1", help="remotes.power_with_help"),
            field("apps", "remotes.show_apps", kind="bool", default=True)]),
        dict(type="remotes.pad", label="remotes.widget_pad", icon="target", w=4, h=4, may=["remotes.key"], fields=[
            DEVICE, field("design", "remotes.design", kind="variant", default="buttons", choices=[["buttons", "remotes.design_buttons"], ["touch", "remotes.design_touch"]])]),
        dict(type="remotes.keys", label="remotes.widget_keys", icon="grid", w=4, h=2, may=DOES, fields=[
            DEVICE, field("group", "remotes.group", kind="variant", default="playback", choices=GROUPS)]),
        dict(type="remotes.launch", label="remotes.widget_launch", icon="app", w=4, h=4, may=["remotes.open_app", "remotes.source"], fields=[
            DEVICE, field("show", "remotes.show", kind="variant", default="apps", choices=[["apps", "remotes.apps"], ["sources", "remotes.sources"]])]),
    ]
    presets = [
        button("remotes.power", "power", "remotes.power", device=MAIN, mode="toggle"),
        button("remotes.mute", "volume-off", "remotes.mute", device=MAIN),
        slider("remotes.volume", "volume", "remotes.volume", device=MAIN),
        preset("remotes.group_volume", "volume", "remotes.keys", w=2, h=4, group="volume"),
        preset("remotes.group_numbers", "dial", "remotes.keys", w=4, h=6, group="numbers"),
        preset("remotes.group_channels", "arrow-up", "remotes.keys", w=2, h=4, group="channels"),
        preset("remotes.group_colors", "palette", "remotes.keys", w=4, h=2, group="colors"),
        preset("remotes.sources", "swap", "remotes.launch", w=4, h=4, show="sources"),
        preset("remotes.design_touch", "target", "remotes.pad", w=6, h=6, design="touch"),
    ]

    stream_deck_support = {f"remotes.{kind}": "keys" for kind in ("remote", "pad", "keys", "launch")}

    def stream_deck(self, w, wide, high):
        kind, keys, id = str(w.get("type")).partition(".")[2], wide * high, w.get("device") or MAIN
        devices = (self.host.state.get(self.id) or {}).get("devices") or {}
        d = devices.get(id)
        if not d:
            return keyart.away("remote")
        has = d.get("keys") or []
        if kind == "launch":
            show = "sources" if w.get("show") == "sources" else "apps"
            rows = self._deck_rows(d, id, show)
            return {"faces": rows, "more": True} if rows else keyart.away("swap" if show == "sources" else "app")
        if kind == "keys":
            return self._deck_group(w, d, id, keys)
        if kind == "pad":
            if "ok" not in has:
                return keyart.away("target")
            if wide >= 3 and high >= 2:
                spots = CROSS if high >= 3 else FLAT_CROSS
                return {"faces": [{**self._deck_key(d, id, k), "at": list(at)} for k, at in spots.items() if k in has]}
            if keys == 4:
                ok = self._deck_key(d, id, "ok")["do"]
                return {"faces": [{**self._deck_key(d, id, k), "hold": ok} for k in ("up", "down", "left", "right") if k in has]}
            order = ("left", "up", "ok", "down", "right") if keys > 4 else ("ok", "up", "down", "left", "right")
            return {"faces": [self._deck_key(d, id, k) for k in order if k in has], "more": True}
        return self._deck_remote(w, devices, id, wide, high) if kind == "remote" else None

    def _deck_key(self, d, id, name):
        if name == "ok" or name.isdigit():
            face = keyart.big(name.upper())
        else:
            face = {"t": "icon", "icon": "pause" if name == "play_pause" and d.get("playing") else KEYS[name]}
        fill = INKS.get(name) or (keyart.ALERT if name == "mute" and d.get("muted") else None)
        return {**face, "fill": fill, "off": not d.get("online"), "do": [{"do": "remotes.key", "device": id, "key": name}]}

    def _deck_rows(self, d, id, show):
        rows = ((self.host.state.get(f"{self.id}_lists") or {}).get(id) or {}).get(show) or []
        one, does = ("app", "remotes.open_app") if show == "apps" else ("source", "remotes.source")
        return [{"t": "words", "text": r["name"], "fill": "on" if d.get(one) == r["id"] else None, "do": [{"do": does, "device": id, one: r["id"]}]} for r in rows]

    def _deck_group(self, w, d, id, keys):
        has, group = d.get("keys") or [], w.get("group") if w.get("group") in DECK_GROUPS else "playback"
        names = [k for k in DECK_GROUPS[group] if k in has and not (k in ("play", "pause") and "play_pause" in has)]
        if not names:
            return keyart.away("remote")
        if group == "playback" and keys < len(names):
            names.sort(key=lambda k: ("play_pause", "next", "previous").index(k) if k in ("play_pause", "next", "previous") else 3)
        if group == "volume" and keys == 2 and {"volume_up", "volume_down", "mute"} <= set(names):
            return {"faces": [self._deck_key(d, id, "volume_up"), {**self._deck_key(d, id, "volume_down"), "hold": self._deck_key(d, id, "mute")["do"]}]}
        return {"faces": [self._deck_key(d, id, k) for k in names], "more": True}

    def _deck_remote(self, w, devices, id, wide, high):
        d, sound_id = devices[id], w.get("sound") if w.get("sound") in devices else id
        sound, has, faces = devices[sound_id], d.get("keys") or [], {}
        if "power" in has or {"on", "off"} & set(d.get("can") or ()):
            mode = "toggle" if d.get("power") is None or not d.get("online") else "off" if d["power"] else "on"
            both = [id, *([w["power"]] if w.get("power") not in (None, "", id) else [])]
            faces["power"] = {"t": "icon", "icon": "power", "fill": "on" if d.get("power") else None,
                              "do": [{"do": "remotes.power", "device": x, "mode": mode} for x in both]}
        faces.update({k: self._deck_key(sound, sound_id, k) for k in ("volume_up", "volume_down", "mute") if k in (sound.get("keys") or [])})
        if "mute" in faces and sound.get("volume") is not None:
            faces["mute"]["foot"] = str(round(sound["volume"] * 100))
        faces.update({k: self._deck_key(d, id, k) for k in ("ok", "up", "down", "left", "right", "back", "home", "menu", "play_pause") if k in has})
        sources = self._deck_rows(d, id, "sources")
        more = sources or ([self._deck_key(d, id, "input")] if "input" in has else [])
        if w.get("apps") is not False:
            more = more + self._deck_rows(d, id, "apps")
        if wide < 3 or high < 3:
            return {"faces": [*faces.values(), *more], "more": True}
        spots = {"power": (0, 0), "volume_up": (2, 0), "volume_down": (2, 2), **CROSS}
        placed = [{**face, "at": list(spots[k])} for k, face in faces.items() if k in spots]
        taken = {tuple(face["at"]) for face in placed}
        free = [(c, r) for r in range(high) for c in range(wide) if (c, r) not in taken]
        rest = [face for k, face in faces.items() if k not in spots] + more
        return {"faces": placed + [{**face, "at": list(at)} for at, face in zip(free, rest)]}

    async def start(self):
        self.path = self.data_dir / "remotes.devices.json"
        self.saved = [d for d in read_json(self.path, []) if isinstance(d, dict) and d.get("kind") in KINDS]
        self.adapters, self.tasks, self.boxes = {}, {}, {}
        self.found, self.scanning, self.scanned = [], None, False
        self.telling, self.swept, self.stopping = None, (0, None), False
        self.manager = Manager(self, self.listing, {"add": self.flow_add, "pair": self.flow_found, "repair": self.flow_repair, "edit": self.flow_edit,
                                                    "learn": self.flow_learn, "codes": self.flow_codes, "drop": self.flow_drop, "remove": self.flow_remove})
        for device in self.saved:
            self._open(device)
        self._tell()

    async def stop(self):
        self.stopping = True
        self.manager.close()
        for task in (self.scanning, self.swept[1]):
            if task:
                task.cancel()
        for task in self.tasks.values():
            task.cancel()
        await asyncio.gather(*self.tasks.values(), return_exceptions=True)

    def _open(self, device):
        adapter = self.adapters[device["id"]] = KINDS[device["kind"]][0](device, self)
        self.tasks[device["id"]] = asyncio.create_task(adapter.run())
        return adapter

    async def _close(self, id):
        self.adapters.pop(id, None)
        if task := self.tasks.pop(id, None):
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    async def poll(self):
        await asyncio.gather(*(a.poll() for a in list(self.adapters.values()) if a.polled), return_exceptions=True)

    def save(self):
        write_json(self.path, self.saved)
        # It holds what lets DashHub into the TVs.
        if os.name == "posix":
            os.chmod(self.path, 0o600)

    def changed(self):
        # Several readings come together: they go out as one.
        if self.telling is None:
            self.telling = asyncio.get_running_loop().call_later(0.05, self._tell)

    def _tell(self):
        self.telling = None
        devices, lists = {}, {}
        for id, a in self._listed():
            devices[id] = {"name": a.device["name"], "kind": a.kind, "icon": a.icon, "problem": a.problem, **a.state, "keys": list(a.keys), "can": list(a.can),
                           "on": {x: True for x in (a.state["source"], a.state["app"]) if x}}
            lists[id] = {"sources": [{"id": s["id"], "name": s["name"]} for s in a.sources], "apps": [{"id": s["id"], "name": s["name"]} for s in a.apps]}
        if (first := self._first()) in devices:
            devices, lists = {MAIN: devices[first], **devices}, {MAIN: lists[first], **lists}
        self.publish({"count": len(self.adapters), "devices": devices})
        self.publish(lists, "lists")

    def _first(self):
        return self.saved[0]["id"] if self.saved else None

    def _listed(self):
        """In the order they were added: pairing one again opens it last."""
        return [(d["id"], self.adapters[d["id"]]) for d in self.saved if d["id"] in self.adapters]

    def status(self):
        if not self.adapters:
            return "warn", self.t("remotes.none_yet"), "devices"
        lost = [a.device["name"] for a in self.adapters.values() if a.problem == "pair"]
        return ("warn", self.t("remotes.pair_again_names", names=", ".join(lost)), "devices") if lost else None

    # What the adapters ask of this extension

    def code_field(self):
        return field("code", "remotes.code", placeholder="1234")

    def box(self, emitter):
        key = (emitter["mac"], emitter["address"])
        if key not in self.boxes:
            self.boxes[key] = infrared.Box(emitter)
        return self.boxes[key]

    def _phones(self):
        bridge = getattr(self.host, "phones", None)
        return {uid: p for uid, p in bridge.all().items() if p.get("ir")} if bridge else {}

    async def phone_ir(self, uid, freq, pulses):
        if uid not in self._phones():
            raise ConnectionError(self.t("remotes.phone_away"))
        await self.host.phones.ask(uid, {"do": "ir", "freq": freq, "pulses": pulses})

    async def emitter_there(self, emitter):
        if emitter["kind"] == "phone":
            return emitter["id"] in self._phones()
        try:
            await self.box(emitter).call("get_fwversion")
            return True
        except Exception:
            return False

    # What people run

    def _adapter(self, device):
        id = self._first() if device in (None, "", MAIN) else device
        if id not in self.adapters:
            raise RuntimeError(self.t("remotes.none_yet" if not self.saved else "remotes.gone"))
        return self.adapters[id]

    async def _awake(self, device):
        a = self._adapter(device)
        if a.polled and not a.state["online"]:
            await a.poll()
        return a

    async def _press(self, device, key):
        a = await self._awake(device)
        if key not in a.keys:
            raise RuntimeError(self.t("remotes.no_such_button", name=a.device["name"], button=self._key_name(key)))
        try:
            await a.press(key)
        except TimeoutError:
            raise ConnectionError(self.t("remotes.not_answering", name=a.device["name"])) from None

    @action("key", "remotes.press_button", icon="remote", fields=[DEVICE, KEY], section="remotes.section_buttons")
    async def key(self, device=MAIN, key="ok"):
        await self._press(device, str(key))

    @action("power", "remotes.power", icon="power", fields=[DEVICE, field("mode", "remotes.mode", kind="select", choices=MODES, default="toggle")],
            active=f"{AT}.power", guess=False)
    async def power(self, device=MAIN, mode="toggle"):
        a = await self._awake(device)
        if mode in ("on", "off"):
            return await a.turn(mode == "on")
        if a.state["power"] is None and "power" in a.keys:
            return await a.press("power")
        # A TV in standby often leaves the network: not answering then means it is off.
        return await a.turn(not a.state["power"] if a.state["power"] is not None or not a.state["online"] else False)

    @action("mute", "remotes.mute", icon="volume-off", fields=[DEVICE], active=f"{AT}.muted")
    async def mute(self, device=MAIN):
        await self._press(device, "mute")

    @control("volume", "remotes.volume", icon="volume", value=f"{AT}.volume", muted=f"{AT}.muted", tap="remotes.mute", fields=[
        field("device", "remotes.device", kind="remote", url="/p/remotes/devices?can=volume", default=MAIN)])
    async def volume(self, value, device=MAIN):
        await (await self._awake(device)).set_volume(value)

    @action("source", "remotes.choose_source", icon="swap", active=AT + ".on.{source}", select=True, fields=[
        DEVICE, field("source", "remotes.source", kind="remote", url="/p/remotes/sources?device={device}", custom=True)])
    async def source(self, device=MAIN, source=""):
        await (await self._awake(device)).set_source(str(source))

    @action("open_app", "remotes.open_app", icon="app", active=AT + ".on.{app}", select=True, guess=False, fields=[
        DEVICE, field("app", "remotes.app", kind="remote", url="/p/remotes/apps?device={device}", custom=True)])
    async def open_app(self, device=MAIN, app=""):
        if app := str(app).strip()[:300]:
            await (await self._awake(device)).open_app(app)

    @action("text", "remotes.type_text", icon="type", fields=[DEVICE, field("text", "remotes.text", kind="template")])
    async def text(self, device=MAIN, text=""):
        from dashhub.core.logic import render

        if text := "".join(c for c in render(str(text), self.host.state) if c.isprintable())[:MAX_TEXT]:
            await self._adapter(device).type(text)

    # Lists for the editor

    def routes(self):
        return [("GET", "manage", self.manage_get), ("POST", "manage", self.manager.post), ("GET", "devices", self.devices_route),
                ("GET", "keys", self.keys_route), ("GET", "sources", self.sources_route), ("GET", "apps", self.apps_route), ("GET", "addresses", self.addresses_route)]

    async def devices_route(self, req):
        can = req.query.get("can")
        rows = [{"value": id, "label": a.device["name"], "icon": a.icon, "hint": self._kind(a.kind)} for id, a in self._listed()
                if not can or not a.state["online"] or can in a.can]
        if req.query.get("same"):
            first = {"value": "", "label": self.t("remotes.same_device"), "icon": "remote"}
        else:
            name = self.saved[0]["name"] if self.saved else None
            first = {"value": MAIN, "label": self.t("remotes.first_device"), "icon": "remote", **({"hint": name} if name else {})}
        return web.json_response([first, *rows])

    def _key_name(self, key):
        return self.t(f"remotes.key_{key}") if key in KEYS and not key.isdigit() else str(key)

    def _of(self, req):
        try:
            return self._adapter(req.query.get("device"))
        except RuntimeError:
            return None

    async def keys_route(self, req):
        a = self._of(req)
        own = [k for k in (a.keys if a else ()) if k not in KEYS]
        listed = [k for k in KEYS if not a or k in a.keys]
        return web.json_response([{"value": k, "label": self._key_name(k), "icon": KEYS.get(k, "remote")} for k in [*own, *listed]])

    async def sources_route(self, req):
        a = self._of(req)
        return web.json_response([{"value": s["id"], "label": s["name"]} for s in (a.sources if a else ())])

    async def apps_route(self, req):
        a = self._of(req)
        return web.json_response([{"value": s["id"], "label": s["name"], "hint": s["id"]} for s in (a.apps if a else ())])

    async def _sweep(self):
        # What announces itself is known by name: wait for that search when it runs.
        if not self.scanned or self.scanning:
            await asyncio.shield(self._seek())
        return await discover.sweep(self, [f for f in self.found if f["kind"] in ADDRESSED])

    async def addresses_route(self, req):
        if req.get("role") != "admin":
            return web.json_response([])
        at, task = self.swept
        if not task or task.done() and (req.query.get("again") or time.monotonic() - at > SWEPT_KEPT):
            task = asyncio.create_task(self._sweep())
            self.swept = time.monotonic(), task
        # The dialog can be closed while the search goes on for the next one who asks.
        there = await asyncio.shield(task)
        have = {d.get("address") for d in self.saved}
        rows = [{"value": d["address"], "label": d["name"] or self._kind(d["kind"]), "sub": f"{self._kind(d['kind'])}, {d['address']}", "icon": KINDS[d["kind"]][3],
                 "group": self.t("remotes.recognized"), "sets": {"kind": d["kind"], "name": d["name"][:60]}} for d in there if d["kind"] and d["address"] not in have]
        rows += [{"value": d["address"], "label": d["name"] or d["address"], **({"sub": d["address"]} if d["name"] else {}), "icon": "devices", "group": self.t("remotes.others")}
                 for d in there if not d["kind"] and d["address"] not in have]
        return web.json_response(rows)

    # The list of devices in the settings

    def _kind(self, kind):
        name = KINDS[kind][2]
        return self.t(name) if name.startswith("remotes.") else name

    def _problem(self, a):
        said = {"pair": "remotes.pair_again", "limited": "remotes.roku_limited", "connecting": "remotes.connecting", "emitter": "remotes.emitter_silent",
                "off": "remotes.off_or_away"}.get(a.problem)
        return self.t(said) if said else ""

    async def listing(self):
        items = []
        for id, a in self._listed():
            does = [{"do": "edit", "label": self.t("remotes.edit"), "icon": "edit"}]
            if a.kind == "ir":
                does[:0] = [{"do": "learn", "label": self.t("remotes.learn"), "icon": "plus"}] if a.emitter["kind"] == "broadlink" else []
                does += [{"do": "codes", "label": self.t("remotes.paste_codes"), "icon": "copy"},
                         *([{"do": "drop", "label": self.t("remotes.forget_button"), "icon": "minus"}] if a.keys else [])]
            elif a.kind in ("androidtv", "webos", "tizen", "appletv"):
                does.insert(0, {"do": "repair", "label": self.t("remotes.pair_again_do"), "icon": "lock", "main": a.problem == "pair"})
            detail = f"{self._kind(a.kind)}, {self.t('remotes.n_buttons', n=len(a.keys))}" if a.kind == "ir" else self._kind(a.kind)
            items.append({"id": id, "label": a.device["name"], "detail": detail, "icon": a.icon, "online": a.state["online"], "status": self._problem(a),
                          "warn": a.problem in ("pair", "limited"),
                          "actions": [*does, {"do": "remove", "label": self.t("remotes.remove"), "icon": "trash", "danger": True}]})
        have = {(d["kind"], d.get("address")) for d in self.saved}
        found = [{"id": f"{f['kind']}|{f['address']}", "label": f["name"] or self._kind(f["kind"]), "icon": KINDS[f["kind"]][3], "do": "pair",
                  "detail": ", ".join(x for x in (self._kind(f["kind"]), f["detail"], f["address"]) if x)}
                 for f in self.found if f["kind"] in KINDS and (f["kind"], f["address"]) not in have]
        return {"items": items, "found": sorted(found, key=lambda f: f["label"].lower()), "add": self.t("remotes.add"), "empty": self.t("remotes.empty"),
                "scanning": bool(self.scanning), "scanned": self.scanned}

    async def _scan(self):
        try:
            self.found = await discover.scan(self.http, await asyncio.to_thread(networks))
            self._moved()
        except Exception as e:
            print(f"remotes: the search failed: {e!r}", flush=True)
        finally:
            self.scanning, self.scanned = None, True

    def _moved(self):
        """A box that got another address from the router is known by its MAC address."""
        now = {f["mac"]: f["address"] for f in self.found if f["kind"] == "broadlink"}
        moved = [e for d in self.saved if (e := d.get("emitter") or {}).get("kind") == "broadlink" and now.get(e["mac"], e["address"]) != e["address"]]
        for emitter in moved:
            emitter["address"] = now[emitter["mac"]]
        if moved:
            self.save()

    def _seek(self):
        if not self.scanning:
            self.scanning = asyncio.create_task(self._scan())
        return self.scanning

    async def manage_get(self, req):
        if req.get("role") == "admin" and not req.query.get("step") and (not self.scanned or req.query.get("refresh") and refresh_allowed(self, req)):
            self._seek()
        return await self.manager.get(req)

    def _keep(self, device):
        if len(self.saved) >= MAX_DEVICES:
            raise RuntimeError(self.t("remotes.too_many"))
        device["id"] = f"{slug(device['name']).lower()[:20]}_{secrets.token_hex(3)}"
        self.saved.append(device)
        self.save()
        self._open(device)
        self.changed()
        self.refresh()
        return self.t("remotes.added", name=device["name"])

    async def _pair(self, flow, device):
        pair = KINDS[device["kind"]][1]
        try:
            await pair(self, flow, device)
        except ImportError as e:
            print(f"remotes: {e!r}", flush=True)
            raise RuntimeError(self.t("remotes.library_missing")) from None

    async def flow_found(self, flow, row, _):
        kind, _, address = row.partition("|")
        seen = next((f for f in self.found if f["kind"] == kind and f["address"] == address), None)
        if not seen or kind not in ADDRESSED:
            raise LookupError(self.t("remotes.gone"))
        device = {"kind": kind, "address": address, "name": (seen["name"] or self._kind(kind))[:60]}
        await self._pair(flow, device)
        return self._keep(device)

    @staticmethod
    async def _resolved(address):
        try:
            return str((await asyncio.get_running_loop().getaddrinfo(address, None, family=2))[0][4][0]) if address else ""
        except (OSError, UnicodeError):
            return ""

    async def flow_add(self, flow, *_):
        choices = [[k, self._kind(k)] for k in KINDS if k != "cec" or cec.program()]
        fields = [field("address", "remotes.address", kind="remote", url="/p/remotes/addresses", custom=True, rescan=True, placeholder=self.t("remotes.pick_address"),
                        help="remotes.address_help", when=f"kind={'|'.join(ADDRESSED)}"),
                  field("kind", "remotes.what", kind="variant", choices=choices, default="androidtv", icons={k: KINDS[k][3] for k in KINDS}),
                  field("name", "remotes.device_name", placeholder=self.t("remotes.device_name_example"))]
        error, values = None, {}
        while True:
            values = await flow.ask(self.t("remotes.add"), fields, submit=self.t("remotes.next"), values=values, error=error)
            kind, address = values.get("kind") or "androidtv", str(values.get("address") or "").strip()
            name = str(values.get("name") or "").strip()[:60]
            if kind not in KINDS:
                raise ValueError(self.t("remotes.gone"))
            if kind == "ir":
                return await self._add_infrared(flow, name)
            if kind == "cec":
                break
            if address := await self._resolved(address):
                break
            error = self.t("remotes.bad_address")
        device = {"kind": kind, "address": address, "name": name or self._kind(kind)}
        await self._pair(flow, device)
        return self._keep(device)

    async def _add_infrared(self, flow, name):
        title = self.t("remotes.add_ir")
        flow.tell(title, self.t("remotes.looking_emitters"))
        await self._seek()
        emitters = {f"broadlink|{f['id']}": {"kind": "broadlink", **{k: f[k] for k in ("id", "address", "mac", "type", "radio")}, "name": f["name"]}
                    for f in self.found if f["kind"] == "broadlink" and not f["locked"]}
        emitters |= {f"phone|{uid}": {"kind": "phone", "id": uid, "name": p["name"]} for uid, p in self._phones().items()}
        if not emitters:
            raise RuntimeError(self.t("remotes.no_emitter"))
        values = await flow.ask(title, [
            field("emitter", "remotes.emitter", kind="select", choices=[[k, e["name"]] for k, e in emitters.items()], default=next(iter(emitters))),
            field("brand", "remotes.start_with", kind="select", default="", help="remotes.start_with_help",
                  choices=[["", self.t("remotes.no_codes_yet")], *([k, self.t("remotes.brand_tv", brand=b[0])] for k, b in infrared.BRANDS.items())]),
        ], submit=self.t("remotes.add"))
        emitter = emitters.get(values.get("emitter") or next(iter(emitters)))
        brand = infrared.BRANDS.get(values.get("brand") or "")
        if not emitter:
            raise LookupError(self.t("remotes.gone"))
        return self._keep({"kind": "ir", "name": name or (self.t("remotes.brand_tv", brand=brand[0]) if brand else self.t("remotes.kind_ir")),
                           "address": "", "emitter": emitter, "codes": brand[1]() if brand else {}})

    def _saved(self, row):
        if row not in self.adapters:
            raise LookupError(self.t("remotes.gone"))
        return self.adapters[row].device

    async def flow_repair(self, flow, row, _):
        device = self._saved(row)
        await self._close(row)
        fresh = dict(device)
        try:
            await self._pair(flow, fresh)
            device.update(fresh)
            self.save()
        finally:
            if row not in self.adapters and not self.stopping:
                self._open(device)
                self.changed()
        return self.t("remotes.added", name=device["name"])

    async def flow_edit(self, flow, row, _):
        device = self._saved(row)
        fields = [field("name", "remotes.device_name")]
        if device["kind"] in ADDRESSED:
            fields.append(field("address", "remotes.address", help="remotes.address_help"))
        values, error = {k: device.get(k) for k in ("name", "address")}, None
        while True:
            values = await flow.ask(self.t("remotes.edit"), fields, submit=self.t("remotes.save"), values=values, error=error)
            address = await self._resolved(str(values.get("address") or "").strip())
            if address or device["kind"] not in ADDRESSED:
                break
            error = self.t("remotes.bad_address")
        device["name"] = str(values.get("name") or "").strip()[:60] or device["name"]
        if device["kind"] in ADDRESSED and address != device["address"]:
            device["address"] = address
            await self._close(row)
            self._open(device)
        self.save()
        self.changed()

    async def flow_remove(self, flow, row, _):
        device = self._saved(row)
        await self._close(row)
        self.saved.remove(device)
        self.save()
        self.changed()

    def _learned(self, device, key, code):
        codes = device.setdefault("codes", {})
        if key not in codes and len(codes) >= MAX_CODES:
            raise RuntimeError(self.t("remotes.too_many"))
        codes[key] = code
        self.save()
        self.changed()

    def _which_button(self):
        return [field("key", "remotes.button", kind="select", custom=True, default="power", choices=[[k, self._key_name(k)] for k in KEYS], help="remotes.button_help")]

    @staticmethod
    def _typed_key(values):
        return "".join(c for c in str(values.get("key") or "power") if c.isprintable() and c not in ".{}").strip()[:40] or "power"

    async def flow_learn(self, flow, row, _):
        device = self._saved(row)
        title, said, values = self.t("remotes.learn"), "", {}
        fields = self._which_button()
        if device["emitter"].get("radio"):
            fields.append(field("radio", "remotes.is_radio", kind="bool", default=False, help="remotes.is_radio_help"))
        error = None
        # One button after another, until the window is closed.
        while True:
            values = await flow.ask(title, fields, said or self.t("remotes.learn_intro"), self.t("remotes.learn_start"), values=values, error=error)
            key, error = self._typed_key(values), None
            try:
                code = await infrared.learn(self, device["emitter"], flow, self._key_name(key), bool(values.get("radio")) and bool(device["emitter"].get("radio")))
                self._learned(device, key, code)
                said = self.t("remotes.learned", button=self._key_name(key))
            except (RuntimeError, ConnectionError) as e:
                error, said = str(e), ""

    async def flow_codes(self, flow, row, _):
        device, error, values = self._saved(row), None, {}
        while True:
            values = await flow.ask(self.t("remotes.paste_codes"), [field("text", "remotes.codes_text", kind="textarea", help="remotes.codes_help"), *self._which_button()],
                                    submit=self.t("remotes.save"), values=values, error=error)
            try:
                found = infrared.read_codes(str(values.get("text") or ""))
                break
            except ValueError:
                error = self.t("remotes.codes_unreadable")
        for key, code in found.items():
            self._learned(device, self._typed_key({"key": key} if key else values), code)
        return self.t("remotes.n_buttons", n=len(device["codes"]))

    async def flow_drop(self, flow, row, _):
        device = self._saved(row)
        codes = device.get("codes") or {}
        values = await flow.ask(self.t("remotes.forget_button"), [
            field("key", "remotes.button", kind="select", choices=[[k, self._key_name(k)] for k in codes], default=next(iter(codes), ""))], submit=self.t("remotes.forget_button"))
        codes.pop(values.get("key") or next(iter(codes), ""), None)
        self.save()
        self.changed()
