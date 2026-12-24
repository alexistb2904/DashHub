import glob
import math
import os
import re
import select
import threading
import time

VENDOR = 0x1038
OFF = {"off", "offline"}


def pct(low, high):
    return ("pct", low, high)


def mapping(values):
    return ("map", values)


POWER_23 = mapping({2: "off", 3: "on"})
CHARGING = mapping({1: "on", 2: "plugged", 3: "off"})
MIX = {"media_mix": (4, pct(0, 100)), "chat_mix": (5, pct(0, 100))}
NOVA_B0 = {"power": (1, POWER_23), "battery": (2, pct(0, 100)), "charging": (3, CHARGING), **MIX}
NOVA_B0_DISCRETE = {**NOVA_B0, "battery": (2, pct(0, 4))}
NOVA_5_B0 = {"power": (1, POWER_23), "battery": (3, pct(0, 100)), "charging": (4, CHARGING)}
CHATMIX_45 = (bytes([0x45]), {"media_mix": (1, pct(0, 100)), "chat_mix": (2, pct(0, 100))})

FAMILIES = [
    {"pids": {0x12CB, 0x12CD, 0x12FA}, "iface": 4, "request": [0x06, 0x20], "pad": 16, "replies": [
        (bytes([0x07, 0x25]), {"station_volume": (2, pct(56, 0))}),
        (bytes([0x06, 0x20]), {"station_volume": (3, pct(56, 0))}),
        (bytes([0x07, 0x45]), {"media_mix": (2, pct(0, 100)), "chat_mix": (3, pct(0, 100))}),
    ]},
    {"pids": {0x12E0, 0x12E5, 0x225D}, "iface": 4, "request": [0x06, 0xB0], "pad": 64, "replies": [
        (bytes([0x06, 0xB0]), {"battery": (6, pct(0, 8)), "power": (15, mapping({1: "offline", 2: "cable_charging", 8: "online"}))}),
        (bytes([0x07, 0xB7]), {"battery": (2, pct(0, 8)), "power": (4, mapping({1: "offline", 2: "cable_charging", 8: "online"}))}),
        (bytes([0x07, 0x25]), {"station_volume": (2, pct(56, 0))}),
        (bytes([0x07, 0x45]), {"media_mix": (2, pct(0, 100)), "chat_mix": (3, pct(0, 100))}),
    ]},
    {"pids": {0x22A1, 0x227E, 0x2258, 0x229E, 0x22A9, 0x22A5, 0x22AD, 0x22AB, 0x22A7, 0x2298}, "iface": 3, "request": [0x00, 0xB0],
     "pad": 64, "replies": [(bytes([0xB0]), NOVA_B0), CHATMIX_45]},
    {"pids": {0x2202, 0x2206, 0x223A, 0x227A, 0x22A4, 0x220A, 0x12F2, 0x12F6}, "iface": 3, "request": [0x00, 0xB0], "pad": 64,
     "replies": [(bytes([0xB0]), NOVA_B0_DISCRETE), CHATMIX_45]},
    {"pids": {0x2232, 0x2253, 0x2255, 0x2264}, "iface": 3, "request": [0x00, 0xB0], "pad": 64, "replies": [
        (bytes([0xB0]), NOVA_5_B0), (bytes([0xB7]), {"battery": (1, pct(0, 100))}), CHATMIX_45,
    ]},
    {"pids": {0x2269, 0x226D}, "iface": 3, "request": [0x00, 0xB0], "pad": 64, "replies": [
        (bytes([0xB0]), NOVA_5_B0), (bytes([0xB7]), {"battery": (2, pct(0, 100))}), CHATMIX_45,
    ]},
    {"pids": {0x220E, 0x2212, 0x2216, 0x2236, 0x220C}, "iface": 3, "iface_for": {0x220C: 0}, "request": [0x00, 0xB0], "pad": 64, "replies": [
        (bytes([0xB0]), {**NOVA_B0_DISCRETE, "power": (1, mapping({1: "off", 0: "on", 2: "on", 3: "on"}))}),
        CHATMIX_45,
    ]},
    {"pids": {0x1260, 0x12AD}, "iface": 5, "request": [0x06, 0x18], "pad": 31, "replies": [
        (bytes([0x06, 0x18]), {"battery": (2, pct(0, 100))}),
    ]},
    {"pids": {0x12B3, 0x12B6, 0x12D7, 0x12D5}, "iface": 3, "request": [0x06, 0x12], "pad": 31, "replies": [
        (bytes([0x06, 0x12]), {"power": (2, mapping({1: "off", 0: "on"})), "battery": (3, pct(0, 100))}),
    ]},
]


def _decode(raw, kind):
    if kind[0] == "pct":
        low, high = kind[1], kind[2]
        if high == low:
            return None
        return round(min(max((raw - low) / (high - low), 0), 1) * 100)
    return kind[1].get(raw, "unknown")


def parse(family, report, into):
    matched = False
    for prefix, fields in family["replies"]:
        if not report.startswith(prefix):
            continue
        matched = True
        for key, (offset, kind) in fields.items():
            if offset < len(report):
                into[key] = _decode(report[offset], kind)
    return matched


def usb_names():
    names = {}
    for folder in glob.glob("/sys/bus/usb/devices/*"):
        try:
            if int(open(os.path.join(folder, "idVendor")).read(), 16) != VENDOR:
                continue
            pid = int(open(os.path.join(folder, "idProduct")).read(), 16)
            names[pid] = open(os.path.join(folder, "product")).read().strip()
        except (OSError, ValueError):
            continue
    return names


_name = (-math.inf, "")


def headset_name():
    global _name
    if time.monotonic() - _name[0] < 30:
        return _name[1]
    names = usb_names()
    known = next((n for pid, n in names.items() if any(pid in f["pids"] for f in FAMILIES)), None)
    _name = (time.monotonic(), known or next((n for n in names.values() if "arctis" in n.lower() or "nova" in n.lower()), "SteelSeries"))
    return _name[1]


def find():
    for node in sorted(glob.glob("/sys/class/hidraw/hidraw*")):
        try:
            uevent = open(os.path.join(node, "device", "uevent")).read()
        except OSError:
            continue
        m = re.search(r"HID_ID=\w+:0*([0-9A-Fa-f]+):0*([0-9A-Fa-f]+)", uevent)
        if not m or int(m.group(1), 16) != VENDOR:
            continue
        pid = int(m.group(2), 16)
        family = next((f for f in FAMILIES if pid in f["pids"]), None)
        if family is None:
            continue
        iface = (family.get("iface_for") or {}).get(pid, family["iface"])
        found = re.search(r":\d+\.(\d+)/[^/]+$", os.path.realpath(os.path.join(node, "device")))
        if found and int(found.group(1)) == iface:
            return pid, family, "/dev/" + os.path.basename(node)
    return None


class Direct:
    def __init__(self):
        self.fd = None
        self.device = None
        self.values = {}
        self.lock = threading.Lock()
        self.error = None

    def close(self):
        if self.fd is not None:
            try:
                os.close(self.fd)
            except OSError:
                pass
        self.fd = None

    def _open(self):
        found = find()
        if found is None:
            self.device = None
            return False
        pid, family, path = found
        try:
            self.fd = os.open(path, os.O_RDWR | os.O_NONBLOCK)
        except PermissionError:
            self.error = "permission"
            self.device = None
            return False
        self.error = None
        self.device = (pid, family, usb_names().get(pid) or "SteelSeries")
        self.values = {}
        return True

    def _drain(self, family, wait):
        deadline = time.monotonic() + wait
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                return
            ready, _, _ = select.select([self.fd], [], [], left)
            if not ready:
                return
            try:
                report = os.read(self.fd, 1024)
            except BlockingIOError:
                continue
            parse(family, report, self.values)

    def read(self):
        with self.lock:
            try:
                if self.fd is None and not self._open():
                    return None
                pid, family, name = self.device
                self._drain(family, 0)
                request = bytes(family["request"])
                os.write(self.fd, request + bytes(max(family["pad"] - len(request) + (1 if request[0] == 0 else 0), 0)))
                self._drain(family, 0.25)
            except OSError:
                self.close()
                return None
            return info(name, self.values)


def info(name, values):
    power = values.get("power")
    out = {"name": name}
    if power is not None:
        out["online"] = str(power) not in OFF
    if values.get("battery") is not None:
        out["battery"] = values["battery"]
    out["charging"] = values.get("charging") == "on" or power == "cable_charging"
    for key in ("chat_mix", "media_mix", "station_volume"):
        if values.get(key) is not None:
            out[key] = values[key]
    return out
