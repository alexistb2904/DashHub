"""Explicitly paired Android screens and revisioned, bounded native preferences."""
import hashlib
import hmac
import re
import secrets
import time

from .paths import read_json, write_json

TICKET_TTL = 120
ONLINE_TTL = 45
MAX_DEVICES = 24
TOKEN = re.compile(r"[A-Za-z0-9_-]{32,64}", re.ASCII)


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def clean_text(value):
    return "".join(c for c in value if c.isprintable())[:80].strip() if isinstance(value, str) else ""


def integer(value, low, high):
    return type(value) is int and low <= value <= high


RINGERS = ("normal", "vibrate", "silent", None)
MODES = ("wifi", "mobile", "ethernet", "vpn", "offline", "other", None)

FLAGS = ("fullScreen", "dimOffline", "pinScreen", "oled", "batteryProtection")
LIMITS = {"idleMinutes": (0, 60), "activeBrightness": (5, 100), "idleBrightness": (1, 20)}
CHOICES = {"awake": ("system", "charging", "always"), "idleStyle": ("black", "clock"), "ringer": RINGERS}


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


def clean_state(body):
    body = body if isinstance(body, dict) else {}
    return {
        "battery": body["battery"] if integer(body.get("battery"), 0, 100) else None,
        "charging": body.get("charging") if type(body.get("charging")) is bool else None,
        "network": body.get("network") if body.get("network") in MODES else None,
        "internet": body.get("internet") if type(body.get("internet")) is bool else None,
        "ringer": body.get("ringer") if body.get("ringer") in RINGERS else None,
        "mediaVolume": body["mediaVolume"] if integer(body.get("mediaVolume"), 0, 100) else None,
    }


class Companions:
    def __init__(self, path, *, clock=time.time):
        self.path, self.clock = path, clock
        data = read_json(path, {})
        self.devices = data if isinstance(data, dict) else {}
        self.live = {}
        self.tickets = {}

    def save(self):
        write_json(self.path, self.devices)

    def issue(self, *, link="", serial="", transport="wifi"):
        now = self.clock()
        self.tickets = {k: v for k, v in self.tickets.items() if v["expires"] > now}
        ticket = secrets.token_urlsafe(24)
        self.tickets[link] = {"ticket": ticket, "expires": now + TICKET_TTL,
                              "binding": digest(serial) if serial else "", "transport": transport}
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

    def pair(self, key, name, model, link, ip):
        entry = self.tickets.get(link)
        if not isinstance(key, str) or not TOKEN.fullmatch(key) or not entry or entry["expires"] <= self.clock() or not hmac.compare_digest(key, entry["ticket"]):
            raise PermissionError
        binding = entry["binding"]
        uid = next((uid for uid, d in self.devices.items() if binding and d.get("binding") == binding), None)
        if uid is None and len(self.devices) >= MAX_DEVICES:
            raise OverflowError
        uid = uid or secrets.token_hex(12)
        token = secrets.token_urlsafe(32)
        old = self.devices.get(uid, {})
        self.devices[uid] = {"name": clean_text(name) or "Android", "model": clean_text(model),
                             "transport": entry["transport"], "binding": binding, "hash": digest(token),
                             "revision": old.get("revision", 0), "settings": old.get("settings", {}),
                             "pendingAudio": old.get("pendingAudio", [])}
        self.tickets.pop(link)
        self.live[uid] = {"lastSeen": self.clock(), "state": {}, "ack": -1, "ip": ip, "link": link}
        self.save()
        return {"id": uid, "token": token}

    def dashboard_access(self, ip):
        now = self.clock()
        return any(not record.get("link") and record.get("ip") == ip and now - record["lastSeen"] <= ONLINE_TTL
                   for record in self.live.values())

    def sync(self, uid, body, link, ip):
        device = self.devices[uid]
        current = device.get("revision", 0)
        ack = body.get("ack")
        ack = ack if integer(ack, 0, current) else -1
        self.live[uid] = {"lastSeen": self.clock(), "state": clean_state(body.get("state")),
                          "ack": ack, "ip": ip, "link": link}
        changed = False
        if (ack == current or current == 0) and isinstance(body.get("settings"), dict):
            # Display preferences are persistent; ringer and media changes are one-shot.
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
        return {"revision": current, "settings": outgoing}

    def view(self, uid, *, link=None):
        d, live = self.devices[uid], self.live.get(uid, {})
        seen = live.get("lastSeen")
        online = bool(seen and self.clock() - seen <= ONLINE_TTL)
        if live.get("link") and live["link"] != link:
            online = False
        return {"id": uid, "name": d["name"], "model": d["model"], "transport": d["transport"],
                "settings": d["settings"], "revision": d["revision"], "lastSeen": seen,
                "online": online, "address": live.get("ip") if not live.get("link") else None,
                "state": clean_state(live.get("state")), "ack": live.get("ack", -1)}

    def patch(self, uid, patch):
        if not patch:
            raise ValueError("settings")
        device = self.devices[uid]
        device["settings"] = {**device["settings"], **patch}
        device["revision"] += 1
        device["pendingAudio"] = sorted(set(device.get("pendingAudio", ())) | (patch.keys() & {"ringer", "mediaVolume"}))
        self.save()

    def forget(self, uid):
        del self.devices[uid]
        self.live.pop(uid, None)
        self.save()
