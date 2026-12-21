"""One display and picker for read-only native and third-party hardware sensors."""
import asyncio
import hashlib
import math
from pathlib import Path
import re
import sys
import threading
import time

from aiohttp import web
from dashhub.api import Plugin, field
from dashhub.builtin import power
from dashhub.builtin.system import readable_hwinfo

MAX_ROWS = 512
LINUX_INPUT = re.compile(r"(temp|fan)([1-9][0-9]*)_input")
UNITS = {"Temperature": "°C", "Fan": "rpm"}


def row_id(source, address):
    return source + "_" + hashlib.sha256(address.encode("utf-8", "replace")).digest()[:12].hex()


def reading(name, value, unit, source):
    if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value):
        return None
    if not (-100 <= value < 150 if unit == "°C" else 0 <= value < 100_000):
        return None
    return {"name": str(name).strip()[:180], "value": round(value, 1) if unit == "°C" else round(value), "unit": unit, "source": source}


def linux_text(file):
    try:
        with file.open(encoding="utf-8", errors="replace") as stream:
            return stream.read(256).strip()
    except OSError:
        return ""


def linux_rows(root=Path("/sys/class/hwmon"), thermal_root=Path("/sys/class/thermal")):
    out = {}
    for chip in sorted(root.glob("hwmon*")):
        name = linux_text(chip / "name") or chip.name
        try:
            target = chip.resolve(strict=True)
        except (OSError, RuntimeError):
            continue
        identity = target.parent.parent if target.parent.name == "hwmon" else target
        for file in sorted(chip.glob("*_input")):
            match = LINUX_INPUT.fullmatch(file.name)
            if not match:
                continue
            kind, number = match.groups()
            try:
                amount = int(linux_text(file))
            except ValueError:
                continue
            unit = "°C" if kind == "temp" else "rpm"
            name_of_sensor = linux_text(chip / f"{kind}{number}_label") or f"{kind}{number}"
            value = amount / 1000 if kind == "temp" else amount
            if row := reading(f"{name} · {name_of_sensor}", value, unit, "Linux hwmon"):
                out[row_id("linux", f"{identity}|{name}|{file.name}")] = row
                if len(out) >= MAX_ROWS:
                    return out
    if not any(row["unit"] == "°C" for row in out.values()):
        for zone in sorted(thermal_root.glob("thermal_zone*")):
            name = linux_text(zone / "type") or zone.name
            try:
                value = int(linux_text(zone / "temp")) / 1000
            except ValueError:
                continue
            if row := reading(name, value, "°C", "Linux thermal"):
                out[row_id("thermal", f"{zone.name}|{name}")] = row
                if len(out) >= MAX_ROWS:
                    break
    return out


def wmi_rows(source, rows):
    out = {}
    for address, name, kind, value in rows:
        unit = UNITS.get(kind)
        if unit and (row := reading(f"{str(address).split('/temperature/')[0].split('/fan/')[0].strip('/')} · {name}", value, unit, source)):
            out[row_id("wmi", f"{source}:{address}")] = row
    return out


def mac_rows(details):
    labels = {"cpu": "CPU", "gpu": "GPU", "fan": "Fan"}
    out = {}
    for key, (kind, value) in details.items():
        if row := reading(f"{labels[kind]} · {key}", value, "rpm" if kind == "fan" else "°C", "Apple SMC"):
            out[row_id("smc", key)] = row
    return out


def hwinfo_rows(snapshot):
    out = {}
    for key, item in snapshot.get("temperatures", {}).items():
        if row := reading(f"{item['sensor']} · {item['name']}", item["value"], "°C", "HWiNFO"):
            out[f"hwinfo_{key}"] = row
    return out


def aida_rows(snapshot):
    from dashhub.windows.sensor_exports import parse_aida
    out = {}
    for ident, title, value, unit in parse_aida(snapshot):
        if row := reading(title, value, unit, "AIDA64"):
            out[row_id("aida64", ident)] = row
    return out


class Sensors(Plugin):
    id = "sensors"
    name = "sensors.name"
    description = "sensors.description"
    setup_help = "sensors.setup"
    category = "windows"
    icon = "thermometer"
    on_demand = True
    interval = 3
    reads = ("system",)
    widgets = [dict(type="sensors.reading", label="sensors.widget", icon="thermometer", w=4, h=2,
                    keywords=["temperature", "CPU", "GPU", "fan", "AIDA64", "HWiNFO", "LibreHardwareMonitor"],
                    fields=[field("sensor", "sensors.choose", kind="remote",
                                  url="/p/sensors/choices", default="cpu")])]

    def __init__(self, host, folder):
        super().__init__(host, folder)
        self.lock, self.checked, self.native = threading.Lock(), float("-inf"), {}

    def _local(self):
        with self.lock:
            now = time.monotonic()
            if now - self.checked < 2:
                return self.native
            self.checked = now
            out = {}
            if sys.platform.startswith("linux"):
                out = linux_rows()
            elif sys.platform == "darwin":
                from dashhub.macos.hardware import sensors
                out = mac_rows(sensors().sample()[1])
            elif sys.platform == "win32":
                from dashhub.windows.sensor_exports import aida_snapshot
                try:
                    out = wmi_rows(*power.hardware_monitor().sample())
                except Exception:
                    # WMI may be unavailable even while another user's sensor feed works.
                    pass
                try:
                    out.update(aida_rows(aida_snapshot()))
                except (AttributeError, OSError):
                    pass
            self.native = out
            return out

    async def poll(self):
        rows = dict(await asyncio.to_thread(self._local))
        if sys.platform == "win32" and (hwinfo := readable_hwinfo(self.host)):
            rows.update(hwinfo_rows(await asyncio.to_thread(hwinfo.sample)))
        return {"items": dict(list(rows.items())[:MAX_ROWS])}

    def routes(self):
        return [("GET", "choices", self.choices)]

    async def choices(self, req):
        if req.get("role") != "admin":
            raise web.HTTPForbidden()
        rows = (await self.poll())["items"]
        options = [{"value": key, "label": self.t(f"sensors.{key}")} for key in ("cpu", "gpu", "fan")]
        for key, item in sorted(rows.items(), key=lambda pair: (pair[1]["source"], pair[1]["name"].casefold())):
            options.append({"value": key, "label": f"{item['name']} ({item['source']})"})
        return web.json_response(options, headers={"Cache-Control": "no-store"})
