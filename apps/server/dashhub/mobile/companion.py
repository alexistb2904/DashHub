"""The Android phones paired with the Companion app: their keys, their settings and what they report."""
import asyncio
import hashlib
import hmac
import re
import secrets
import time

from ..displays.cast import SHOW
from ..dashboard.deck import BARS, SAVERS, SIDES
from ..displays.display_failover import origin
from ..core.paths import read_json, write_json
from ..displays.screens import _slug

TICKET_TTL = 120
ONLINE_TTL = 45
ACTION_TTL = 20
AUDIO_TTL = 600
BLUETOOTH = "bluetooth:"
ACTIONS = ("open_companion_settings", "open_android_settings")
MAX_DEVICES = 24
MAX_LUX = 200_000
TOKEN = re.compile(r"[A-Za-z0-9_-]{32,64}", re.ASCII)
SCREEN_DEFAULTS = {"can": "view", "commands": True, "show": ""}
SCREEN_KEYS = (*SCREEN_DEFAULTS, "side", "size", "bar", "saver", "hide_profiles", "display_failover")


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def clean_text(value):
    return "".join(c for c in value if c.isprintable())[:80].strip() if isinstance(value, str) else ""


def integer(value, low, high):
    return type(value) is int and low <= value <= high


RINGERS = ("normal", "vibrate", "silent", None)
MODES = ("wifi", "mobile", "ethernet", "vpn", "offline", "other", None)

FLAGS = ("fullScreen", "dimOffline", "pinScreen", "oled", "batteryProtection", "thermalProtection", "sleepOffline", "sleepIdle")
LIMITS = {"idleMinutes": (0, 60), "activeBrightness": (5, 100), "idleBrightness": (1, 20), "batteryFloor": (5, 95)}
WAIT_LIMIT = 25
CHOICES = {"awake": ("system", "charging", "always"), "idleStyle": ("black", "clock", "page"), "ringer": RINGERS}


def clean_settings(body, *, strict=False):
    if not isinstance(body, dict):
        raise ValueError("settings")
    out = {}
    for key, value in body.items():
        valid = (type(value) is bool if key in FLAGS else
                 integer(value, *LIMITS[key]) if key in LIMITS else
                 value in CHOICES[key] if key in CHOICES else
                 (value is None or integer(value, 0, 100)) if key == "mediaVolume" else False)
        if valid:
            out[key] = value
        elif strict:
            raise ValueError(key)
    return out


def clean_screen(body):
    if not isinstance(body, dict):
        raise ValueError("screen")
    out = {}
    for key, value in body.items():
        if key == "display_failover":
            value = origin(value)
        valid = (value in ("view", "control") if key == "can" else
                 type(value) is bool if key in ("commands", "hide_profiles") else
                 value == "" or (isinstance(value, str) and SHOW.fullmatch(value)) if key == "show" else
                 value in SIDES if key == "side" else
                 integer(value, 40, 120) if key == "size" else
                 value in ("", *BARS) if key == "bar" else
                 value in ("", *SAVERS) if key == "saver" else
                 value is not None if key == "display_failover" else False)
        if not valid:
            raise ValueError(key)
        out[key] = value
    return out


def with_screen(kept, patch):
    out = {**kept, **patch}
    if not out.get("bar"):
        out.pop("bar", None)
    return out


def clean_diagnostics(body):
    body = body if isinstance(body, dict) else {}
    return {
        "android": clean_text(body.get("android"))[:24] or None,
        "appVersion": clean_text(body.get("appVersion"))[:24] or None,
        "sdk": body["sdk"] if integer(body.get("sdk"), 1, 200) else None,
        "uptimeSeconds": body["uptimeSeconds"] if integer(body.get("uptimeSeconds"), 0, 315_576_000) else None,
    }


def clean_battery_health(body):
    if not isinstance(body, dict):
        return None

    def numbers(data, limits):
        return {key: data[key] if integer(data.get(key), *bounds) else None
                for key, bounds in limits.items()}

    result = numbers(body, {
        "status": (2, 5), "temperatureDeciC": (-400, 1000), "voltageMv": (1, 20000),
        "currentUa": (-50_000_000, 50_000_000), "averageCurrentUa": (-50_000_000, 50_000_000),
        "chargeCounterUah": (0, 100_000_000), "health": (2, 20),
        "cycleCount": (1, 100_000), "thermalStatus": (0, 6), "thermalLevel": (0, 3),
    })
    for key in ("present", "plugged", "actuallyCharging"):
        result[key] = body.get(key) if type(body.get(key)) is bool else None
    control = body.get("externalControl")
    if isinstance(control, dict) and control.get("mode") == "shelly":
        low, high = control.get("low"), control.get("high")
        result["externalControl"] = {"mode": "shelly", "low": low, "high": high,
            "status": control.get("status") if control.get("status") in ("waiting", "charging", "holding", "failsafe", "unavailable") else "waiting"} if integer(low, 35, 60) and integer(high, 60, 85) and high - low >= 15 else None
    elif isinstance(control, dict) and control.get("mode") == "monitor":
        result["externalControl"] = {"mode": "monitor"}
    else:
        result["externalControl"] = None
    history = body.get("history")
    if isinstance(history, dict):
        counts = numbers(history, {key: (0, 288) for key in (
            "levelSamples", "above80Samples", "above90Samples", "above95Samples", "temperatureSamples", "hotSamples")})
        counts.update(numbers(history, {"maxTemperatureDeciC": (-400, 1000)}))
        hourly = history.get("hourlyMaxDeciC")
        counts["hourlyMaxDeciC"] = ([v if integer(v, -400, 1000) else None for v in hourly]
                                    if isinstance(hourly, list) and len(hourly) == 24 else None)
        result["history"] = counts
    else:
        result["history"] = None
    return result


def clean_state(body):
    body = body if isinstance(body, dict) else {}
    return {
        "battery": body["battery"] if integer(body.get("battery"), 0, 100) else None,
        "batteryHealth": clean_battery_health(body.get("batteryHealth")),
        "charging": body.get("charging") if type(body.get("charging")) is bool else None,
        "network": body.get("network") if body.get("network") in MODES else None,
        "internet": body.get("internet") if type(body.get("internet")) is bool else None,
        "ringer": body.get("ringer") if body.get("ringer") in RINGERS else None,
        "mediaVolume": body["mediaVolume"] if integer(body.get("mediaVolume"), 0, 100) else None,
        "diagnostics": clean_diagnostics(body.get("diagnostics")),
    }


def clean_sensors(body):
    if not isinstance(body, dict):
        raise ValueError("sensors")
    for key, value in body.items():
        if not (integer(value, 0, MAX_LUX) if key == "light" else type(value) is bool if key in ("near", "moving") else False):
            raise ValueError(key)
    return dict(body)


class Companions:
    def __init__(self, path, *, clock=time.time):
        self.path, self.clock = path, clock
        data = read_json(path, {})
        self.devices = data if isinstance(data, dict) else {}
        self.live = {}
        self.tickets = {}
        self.actions = {}
        self.last_warning = {}
        self.waiters = {}
        self.sensors = {}

    def log(self, event, uid=None, *, transport=None, reason=None):
        # Use the existing DashHub log, and never write ADB serials, URLs, credentials or user labels.
        device = self.devices.get(uid, {})
        safe = device.get("transport", transport)
        fields = [f"device={uid[:8]}"] if uid else []
        if safe in ("wifi", "bluetooth", "usb", "adb-wifi"):
            fields.append(f"transport={safe}")
        if reason:
            fields.append(f"reason={reason}")
        suffix = " " + " ".join(fields) if fields else ""
        print(f"Companion {event}{suffix}", flush=True)

    def rejected(self, reason, link, mode=""):
        mode = mode or ("usb" if link else "wifi")
        key, now = (reason, mode), self.clock()
        if now - self.last_warning.get(key, -1e20) >= 30:
            self.last_warning[key] = now
            self.log("request rejected", transport=mode, reason=reason)

    def save(self):
        write_json(self.path, self.devices)

    def issue(self, *, link="", serial="", transport="wifi", profile=""):
        now = self.clock()
        self.tickets = {k: v for k, v in self.tickets.items() if v["expires"] > now}
        ticket = secrets.token_urlsafe(24)
        self.tickets[link] = {"ticket": ticket, "expires": now + TICKET_TTL,
                              "binding": digest(serial) if serial else "", "transport": transport, "profile": profile}
        self.log("pairing code created", transport=transport)
        return self.tickets[link]

    def current(self):
        ticket = self.tickets.get("")
        return ticket if ticket and ticket["expires"] > self.clock() else None

    def authenticate(self, token, link):
        if not isinstance(token, str) or not TOKEN.fullmatch(token):
            return None
        fingerprint = digest(token)
        return next((uid for uid, device in self.devices.items()
                     if bool(link) == bool(device.get("binding"))
                     and hmac.compare_digest(fingerprint, device.get("hash", ""))
                     and (not link or self.live.get(uid, {}).get("link") == link)), None)

    def prove(self, uid, nonce, host):
        device = self.devices.get(uid) if isinstance(uid, str) else None
        if not device or device.get("binding") or not isinstance(nonce, str) or not TOKEN.fullmatch(nonce):
            return None
        return hmac.new(device["hash"].encode(), f"dashhub-find|{nonce}|{host}".encode(), hashlib.sha256).hexdigest()

    def pair(self, key, name, model, link, ip, previous=""):
        entry = self.tickets.get(link)
        if not isinstance(key, str) or not TOKEN.fullmatch(key) or not entry or entry["expires"] <= self.clock() or not hmac.compare_digest(key, entry["ticket"]):
            raise PermissionError
        binding = entry["binding"]
        # A phone that pairs again stays the same device, with its rights and settings, instead of adding a twin.
        uid = next((uid for uid, d in self.devices.items() if binding and d.get("binding") == binding), None) or self.authenticate(previous, link)
        if uid is None and len(self.devices) >= MAX_DEVICES:
            raise OverflowError
        uid = uid or secrets.token_hex(12)
        token = secrets.token_urlsafe(32)
        old = self.devices.get(uid, {})
        self.devices[uid] = {"name": clean_text(name) or "Android", "model": clean_text(model),
                             "transport": entry["transport"], "binding": binding, "hash": digest(token),
                             "revision": old.get("revision", 0), "settings": old.get("settings", {}),
                             "pendingAudio": old.get("pendingAudio", []), "audioAt": old.get("audioAt", 0),
                             "screen": old.get("screen", {"can": "control"}), "lan": old.get("lan", ""), "usbWake": old.get("usbWake", False),
                             "profile": entry.get("profile", "")}
        self.tickets.pop(link)
        self.actions.pop(uid, None)
        now = self.clock()
        self.live[uid] = {"lastSeen": now, "connectedSince": now, "online": True, "state": {}, "ack": -1, "ip": ip, "link": link}
        self.save()
        self.log("paired", uid)
        return {"id": uid, "token": token}

    def wifi_devices(self):
        """Only authenticated, current Wi-Fi addresses can link an IP policy to a device."""
        now = self.clock()
        devices = {}
        # Newest check-in first: an address that moved to another phone belongs to that phone.
        for uid, record in sorted(self.live.items(), key=lambda item: -item[1]["lastSeen"]):
            if uid in self.devices and not record.get("link") and record.get("ip") and now - record["lastSeen"] <= ONLINE_TTL:
                devices.setdefault(record["ip"], uid)
        return devices

    def arrive(self, uid, ip):
        """A phone whose link already proved who it is: known before its first check-in, which its page may precede."""
        now, live = self.clock(), self.live.get(uid, {})
        self.live[uid] = {"state": {}, "ack": -1, **live, "lastSeen": now, "connectedSince": now, "online": True, "ip": ip, "link": ""}
        self.log("connected", uid)

    def on_wifi(self):
        return any(d.get("transport") in ("wifi", "bluetooth") for d in self.devices.values())

    def browser_client(self, uid, clients):
        ip, wifi = self.live.get(uid, {}).get("ip"), self.wifi_devices()
        if ip and ip.startswith(BLUETOOTH):
            # Over Bluetooth it keeps the rights given to its network address, unless another phone has that address now.
            ip = self.devices[uid].get("lan")
            wifi = {ip: uid, **wifi}
        if wifi.get(ip) == uid:
            return next((c for c in clients if isinstance(c, dict) and c.get("ip") == ip), None)
        return None

    def uid_at(self, ip):
        # A Bluetooth link names its phone for as long as it is open, checked in lately or not.
        uid = ip[len(BLUETOOTH):] if ip.startswith(BLUETOOTH) else self.wifi_devices().get(ip)
        return uid if uid in self.devices else None

    def screen_for(self, ip, clients=()):
        uid = self.uid_at(ip)
        return self.screen(uid, clients) if uid else None

    def screen(self, uid, clients=()):
        client = self.browser_client(uid, clients) if clients else None
        values = client if client is not None else self.devices[uid].get("screen", {})
        return {**SCREEN_DEFAULTS, **{key: values[key] for key in SCREEN_KEYS if key in values}}

    def notify(self, uid=None):
        for key in [uid] if uid else list(self.waiters):
            for future in self.waiters.pop(key, ()):
                if not future.done():
                    future.set_result(None)

    async def wait(self, uid, seconds):
        future = asyncio.get_running_loop().create_future()
        self.waiters.setdefault(uid, set()).add(future)
        try:
            await asyncio.wait_for(future, min(seconds, WAIT_LIMIT))
        except TimeoutError:
            pass
        finally:
            self.waiters.get(uid, set()).discard(future)

    def expire_action(self, uid):
        action = self.actions.get(uid)
        if action and action["status"] == "pending" and action["expires"] <= self.clock():
            action["status"] = "expired"
            self.log("settings shortcut expired", uid)

    def sweep(self, link):
        now = self.clock()
        for uid, live in self.live.items():
            closed = live.get("link") and live["link"] != link
            expired = now - live["lastSeen"] > ONLINE_TTL
            if live["online"] and (closed or expired):
                live["online"] = False
                self.sensors.pop(uid, None)
                self.log("disconnected", uid, reason="tunnel_closed" if closed else "no_heartbeat")
            self.expire_action(uid)

    def queue_action(self, uid, kind, link):
        if kind not in ACTIONS:
            raise ValueError("action")
        self.sweep(link)
        if not self.view(uid, link=link)["online"]:
            raise ConnectionError
        pending = self.actions.get(uid)
        if pending and pending["status"] == "pending":
            if pending["kind"] == kind:
                return dict(pending)
            raise BlockingIOError
        command = {"id": secrets.token_hex(12), "kind": kind, "status": "pending", "expires": self.clock() + ACTION_TTL}
        self.actions[uid] = command
        self.notify(uid)
        self.log("settings shortcut queued", uid, reason=kind)
        return dict(command)

    def sync(self, uid, body, link, ip):
        device = self.devices[uid]
        current = device.get("revision", 0)
        ack = body.get("ack")
        ack = ack if integer(ack, 0, current) else -1
        now, previous = self.clock(), self.live.get(uid)
        continuous = bool(previous and previous["online"] and now - previous["lastSeen"] <= ONLINE_TTL)
        if not continuous:
            self.log("connected", uid)
        self.live[uid] = {"lastSeen": now, "connectedSince": previous["connectedSince"] if continuous else now,
                          "online": True, "state": clean_state(body.get("state")), "ack": ack, "ip": ip, "link": link}
        self.expire_action(uid)
        action = self.actions.get(uid)
        action_ack = body.get("actionAck")
        if (action and action["status"] in ("pending", "expired") and isinstance(action_ack, dict)
                and action_ack.get("id") == action["id"] and action_ack.get("result") in ("opened", "blocked")):
            action["status"] = action_ack["result"]
            self.log("settings shortcut handled", uid, reason=action["status"])
        changed = False
        if not link and not ip.startswith(BLUETOOTH) and device.get("lan") != ip:
            device["lan"] = ip
            changed = True
        # A ringer or volume change is for now: a phone that comes back later keeps its own.
        if device.get("pendingAudio") and now - device.get("audioAt", now) > AUDIO_TTL:
            device["pendingAudio"] = []
            changed = True
        if (ack == current or current == 0) and isinstance(body.get("settings"), dict):
            reported = clean_settings(body["settings"])
            new = {**device["settings"], **{k: v for k, v in reported.items() if k not in ("ringer", "mediaVolume")}}
            if new != device["settings"]:
                device["settings"] = new
                changed = True
        if ack == current and device.get("pendingAudio"):
            device["pendingAudio"] = []
            changed = True
        if changed:
            self.save()
        pending = set(device.get("pendingAudio", ()))
        outgoing = {k: v for k, v in device["settings"].items() if k not in ("ringer", "mediaVolume") or k in pending}
        return {"revision": current, "settings": outgoing,
                **({"action": dict(action)} if action and action["status"] == "pending" else {})}

    def sense(self, uid, body):
        self.sensors[uid] = clean_sensors(body)

    def phones(self, link=None):
        now, out = self.clock(), {}
        for uid, values in sorted(self.sensors.items()):
            live = self.live.get(uid, {})
            offline = now - live.get("lastSeen", -1e20) > ONLINE_TTL or (live.get("link") and live["link"] != link)
            if uid not in self.devices or not values or offline:
                continue
            base = _slug(self.devices[uid]["name"]) or "phone"
            key, n = base, 2
            while key in out:
                key, n = f"{base}_{n}", n + 1
            out[key] = values
        return out

    def view(self, uid, *, link=None, clients=()):
        d, live = self.devices[uid], self.live.get(uid, {})
        seen = live.get("lastSeen")
        online = bool(seen and self.clock() - seen <= ONLINE_TTL)
        if live.get("link") and live["link"] != link:
            online = False
        self.expire_action(uid)
        address = live.get("ip") if not live.get("link") else None
        wireless = bool(address and address.startswith(BLUETOOTH))
        transport = "bluetooth" if wireless else "wifi" if address and d["transport"] == "bluetooth" else d["transport"]
        return {"id": uid, "name": d["name"], "model": d["model"], "transport": transport,
                "settings": d["settings"], "revision": d["revision"], "lastSeen": seen,
                "online": online, "address": address,
                "state": clean_state(live.get("state")), "ack": live.get("ack", -1),
                "connectedSince": live.get("connectedSince") if online else None, "action": self.actions.get(uid),
                "screen": self.screen(uid, clients), "usbWake": d.get("usbWake", False)}

    def patch(self, uid, patch, screen=None):
        if not patch and not screen:
            raise ValueError("settings")
        device = self.devices[uid]
        if screen:
            device["screen"] = with_screen(device.get("screen", {}), screen)
        if patch:
            device["settings"] = {**device["settings"], **patch}
            device["revision"] += 1
            device["pendingAudio"] = sorted(set(device.get("pendingAudio", ())) | (patch.keys() & {"ringer", "mediaVolume"}))
            if patch.keys() & {"ringer", "mediaVolume"}:
                device["audioAt"] = self.clock()
        self.save()
        self.notify(uid)

    def set_usb_wake(self, uid, on):
        if type(on) is not bool or (on and self.devices[uid].get("transport") != "usb"):
            raise ValueError("usbWake")
        self.devices[uid]["usbWake"] = on
        self.save()

    def usb_wakes(self):
        return [(uid, d["binding"], d.get("profile", "")) for uid, d in self.devices.items()
                if d.get("usbWake") and d.get("transport") == "usb" and d.get("binding")]

    def forget(self, uid):
        self.log("forgotten", uid)
        self.actions.pop(uid, None)
        del self.devices[uid]
        self.live.pop(uid, None)
        self.sensors.pop(uid, None)
        self.save()
        self.notify(uid)
