import asyncio
import ctypes
import re
import sys
import uuid
from pathlib import Path

import aiohttp

from dashhub.core import i18n
from dashhub.stream_deck import keyart
from dashhub.api import Plugin, field

LOCALES = Path(__file__).parent / "locales"



class _GUID(ctypes.Structure):
    _fields_ = [("a", ctypes.c_uint32), ("b", ctypes.c_ushort), ("c", ctypes.c_ushort), ("d", ctypes.c_ubyte * 8)]


class _KEY(ctypes.Structure):
    _fields_ = [("fmtid", _GUID), ("pid", ctypes.c_uint32)]


def _key(guid, pid):
    return _KEY(_GUID.from_buffer_copy(uuid.UUID(guid).bytes_le), pid)


BATTERY = _key("104EA319-6EE2-4701-BD47-8DDBF425BBE5", 2)
CONNECTED = _key("83DA6326-97A6-4088-9453-A1923F573B29", 15)
FRIENDLY = _key("A45C254E-DF1C-4EFD-8020-67D146A850E0", 14)
NAME = _key("B725F130-47EF-101A-A5F1-02608C9EEBAC", 10)
PRESENT = 0x100
PROFILE = re.compile(r"\s+(Hands-Free.*|Avrcp.*|A2DP.*)$", re.I)


def _prop(cfg, inst, key):
    kind, size = ctypes.c_ulong(), ctypes.c_ulong(512)
    buf = ctypes.create_string_buffer(512)
    if cfg.CM_Get_DevNode_PropertyW(inst, ctypes.byref(key), ctypes.byref(kind), buf, ctypes.byref(size), 0):
        return None
    if kind.value == 3:
        return buf.raw[0]
    if kind.value == 17:
        return buf.raw[0] != 0
    return ctypes.wstring_at(buf) if kind.value == 18 else None


def bluetooth(offline=False):
    cfg = ctypes.WinDLL("cfgmgr32")
    size = ctypes.c_ulong()
    cfg.CM_Get_Device_ID_List_SizeW(ctypes.byref(size), None, PRESENT)
    buf = ctypes.create_unicode_buffer(size.value)
    cfg.CM_Get_Device_ID_ListW(None, buf, size, PRESENT)
    found = {}
    for device_id in buf[:size.value].split("\0"):
        if not device_id.upper().startswith("BTH"):
            continue
        inst = ctypes.c_ulong()
        if cfg.CM_Locate_DevNodeW(ctypes.byref(inst), device_id, 0):
            continue
        level = _prop(cfg, inst, BATTERY)
        connected = _prop(cfg, inst, CONNECTED) is not False
        if level is None or not (connected or offline):
            continue
        name = PROFILE.sub("", _prop(cfg, inst, FRIENDLY) or _prop(cfg, inst, NAME) or i18n.t("battery.bluetooth_device", LOCALES))
        entry = {"name": name, "level": level, "charging": False, "source": "Bluetooth", "offline": not connected}
        if name not in found or (found[name]["offline"] and connected):
            found[name] = entry
    return list(found.values())



class _XBattery(ctypes.Structure):
    _fields_ = [("type", ctypes.c_ubyte), ("level", ctypes.c_ubyte)]


def xbox():
    try:
        xinput = ctypes.WinDLL("xinput1_4")
    except OSError:
        return []
    out = []
    for slot in range(4):
        info = _XBattery()
        if xinput.XInputGetBatteryInformation(slot, 0, ctypes.byref(info)) or info.type in (0, 0xFF):
            continue
        wired = info.type == 1
        out.append({"name": i18n.t("battery.xbox_controller_n", LOCALES, n=slot + 1),"level": 100 if wired else (5, 33, 66, 100)[min(info.level, 3)],
                    "charging": wired, "source": "Xbox"})
    return out



SONY, DUALSENSE = 0x054C, {0x0CE6: "DualSense", 0x0DF2: "DualSense Edge"}


def dualsense():
    try:
        import hid
    except ImportError:
        return []
    out, seen = [], set()
    for info in hid.enumerate(SONY, 0):
        if info["product_id"] not in DUALSENSE or info["path"] in seen:
            continue
        seen.add(info["path"])
        device = hid.device()
        try:
            device.open_path(info["path"])
            device.get_feature_report(0x05, 41)
            data = device.read(100, 400)
            if not data:
                continue
            offset = {0x01: 53, 0x31: 54}.get(data[0])
            if offset is None or len(data) <= offset:
                continue
            level, status = data[offset] & 0x0F, data[offset] >> 4
            out.append({"name": DUALSENSE[info["product_id"]], "level": min(level * 10 + 5, 100) if status != 2 else 100,
                        "charging": status in (1, 2), "source": "PlayStation"})
        except (OSError, ValueError):
            continue
        finally:
            device.close()
    return out



UPOWER = "org.freedesktop.UPower"
UP_TYPES = {5: "mouse", 6: "keyboard", 12: "gamepad", 17: "headphones", 19: "headphones"}
UP_IGNORED = {0, 1, 2, 3, 4}


def _up_source(path):
    lower = path.lower()
    for words, source in (("bluez", "Bluetooth"), ("hidpp", "Logitech"), ("ps-controller", "PlayStation"),
                          ("xpadneo", "Xbox"), ("gip", "Xbox"), ("xbox", "Xbox"), ("steelseries", "SteelSeries")):
        if words in lower:
            return source
    return "USB"


async def upower():
    from dashhub.platform.linux import dbus

    out = []
    for path in (await dbus.call(UPOWER, "/org/freedesktop/UPower", UPOWER, "EnumerateDevices", system=True))[0]:
        try:
            dev = await dbus.get_all(UPOWER, path, UPOWER + ".Device", system=True)
        except Exception:
            continue
        if dev.get("Type") in UP_IGNORED or dev.get("PowerSupply") or not dev.get("IsPresent", True):
            continue
        name = dev.get("Model") or dev.get("Vendor") or i18n.t("battery.bluetooth_device", LOCALES)
        source = _up_source(dev.get("NativePath", ""))
        out.append({"name": name, "level": round(dev.get("Percentage") or 0), "charging": dev.get("State") in (1, 4, 5),
                    "source": source, "kind": UP_TYPES.get(dev.get("Type"))})
    return out


def headset(state):
    info = (state or {}).get("headset") or {}
    if info.get("battery") is None or info.get("online") is False:
        return []
    return [{"name": info.get("name") or "SteelSeries", "level": round(info["battery"]), "charging": bool(info.get("charging")),
             "source": "SteelSeries", "kind": "headphones"}]


def slug(name):
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") or "device"


def kind_of(name, source=""):
    lower = name.lower()
    for icon, words in (("mouse", ("mouse", "souris", "mx ", "g502", "g pro", "pop")), ("gamepad", ("manette", "dualsense", "controller", "xbox")),
                        ("headphones", ("buds", "casque", "arctis", "headset", "airpods", "wh-", "wf-")), ("keyboard", ("keyboard", "clavier", "keys"))):
        if any(w in lower for w in words):
            return icon
    return "bluetooth" if source == "Bluetooth" else "battery"


class Battery(Plugin):
    id = "battery"
    name = "battery.batteries"
    category = "windows"
    keywords = ["DualSense", "PlayStation", "Xbox", "Logitech", "SteelSeries"]
    icon = "battery"
    description = "battery.battery_level_of_wireless_mice_headsets"
    interval = 60
    reads = () if sys.platform in ("win32", "darwin") else ("sonar",)
    settings = [
        field("low", "battery.warn_below_this_level", kind="number", default=15, quick=True, help="battery.use_0_to_turn_warnings_off"),
        field("shown", "battery.devices_to_show", kind="list", default=[], source="battery.names", quick=True,
              help="battery.leave_empty_to_show_connected_devices"),
    ]
    widgets = [dict(type="battery.list", may=[], label="battery.batteries", icon="battery", w=4, h=4, fields=[])]

    stream_deck_support = {"battery.list": "simple"}

    def stream_deck(self, w, wide, high):
        listed = (self.host.state.get("battery") or {}).get("list") or []
        if len(listed) > wide * high:
            listed = sorted(listed, key=lambda d: (bool(d.get("offline")), d["level"]))[:wide * high]
        return {"faces": [{"t": "ring", "ratio": keyart.part(d["level"] / 100), "icon": "battery-charging" if d.get("charging") else d.get("icon") or "battery",
                           "foot": f"{d['level']} %", "alert": d["level"] <= 20 and not d.get("charging"), "off": bool(d.get("offline"))} for d in listed]} if listed else keyart.away("battery")

    async def start(self):
        self.warned = set()

    async def _logitech(self):
        try:
            ws = await self.http.ws_connect("ws://localhost:9010", protocols=["json"], origin="file://")
        except (aiohttp.ClientError, OSError):
            return []
        out = []
        try:
            async def ask(path):
                await ws.send_json({"msgId": path, "verb": "GET", "path": path})
                for _ in range(8):
                    reply = (await asyncio.wait_for(ws.receive(), 3)).json()
                    if reply.get("path") == path:
                        return reply.get("payload") or {}
                return {}

            for device in (await ask("/devices/list")).get("deviceInfos", []):
                if not (device.get("capabilities") or {}).get("hasBatteryStatus"):
                    continue
                state = await ask(f"/battery/{device['id']}/state")
                if "percentage" in state:
                    name = (device.get("extendedDisplayName") or device.get("displayName") or "Logitech").replace(" Wireless Gaming Mouse", "")
                    out.append({"name": name, "level": round(state["percentage"]), "charging": bool(state.get("charging")), "source": "Logitech"})
        except (asyncio.TimeoutError, TypeError, ValueError, aiohttp.ClientError):
            pass
        finally:
            await ws.close()
        return out

    async def poll(self):
        if sys.platform == "darwin":
            import psutil
            from dashhub.platform.macos import hardware as machardware
            found = await asyncio.to_thread(machardware.bluetooth)
            # Prefer the OS controller API. The existing HID path is only a fallback.
            try:
                controllers = machardware.controllers()
                found += controllers
            except Exception:
                controllers = []
            battery = await asyncio.to_thread(psutil.sensors_battery)
            if battery is not None:
                found.append({"name": "MacBook", "level": round(battery.percent),
                              "charging": bool(battery.power_plugged), "source": "macOS"})
            for source in (self._logitech,):
                try:
                    found += await source()
                except Exception:
                    pass
            if not any("dualsense" in d["name"].lower() for d in controllers):
                try:
                    found += await asyncio.to_thread(dualsense)
                except Exception:
                    pass
            return self._publish(found)
        if sys.platform != "win32":
            found = headset(self.host.state.get("sonar"))
            try:
                found += await upower()
            except Exception as e:
                if not found:
                    raise
                print(f"battery: upower: {e!r}", flush=True)
            return self._publish(found)
        found = await self._logitech()
        for source in (bluetooth, xbox, dualsense):
            try:
                args = (True,) if source is bluetooth else ()
                found += await asyncio.to_thread(source, *args)
            except Exception as e:
                print(f"battery: {source.__name__}: {e!r}", flush=True)
        return self._publish(found)

    def _publish(self, found):
        wanted = set(self.config.get("shown") or [])
        devices = {}
        for d in found:
            devices.setdefault(slug(d["name"]), {**{k: v for k, v in d.items() if k != "kind"}, "icon": d.get("kind") or kind_of(d["name"], d["source"])})
        shown = sorted((d for d in devices.values() if (d["name"] in wanted if wanted else not d.get("offline"))), key=lambda d: d["level"])
        low = float(self.config.get("low") or 0)
        for d in shown:
            if d["level"] <= low and not d["charging"] and not d.get("offline") and d["name"] not in self.warned:
                self.warned.add(d["name"])
                self.notify(self.t("battery.low_battery_name", name=d["name"]), self.t("battery.level_left", level=d["level"]))
            elif d["level"] > low + 5 or d["charging"]:
                self.warned.discard(d["name"])
        return {
            "devices": {slug(d["name"]): d for d in shown},
            "list": shown,
            "names": sorted(d["name"] for d in devices.values()),
            "lowest": shown[0]["level"] if shown else None,
        }
