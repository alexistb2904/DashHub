import asyncio
import hashlib
import json
import os
import re
import tempfile
import time
from pathlib import Path

from .vision import MAX_REGIONS, normalize_region, validate_regions
from .vision_aspect import aspect_key, aspect_difference, TOLERANCE
from .vision_display import REFRESH_SECONDS, _new_capture, monitor_metadata

VERSION = 1
MAX_PROFILES = 8
PLUGIN_ID = re.compile(r"[A-Za-z0-9_-]{1,120}\Z")
SLOT_ID = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,63}\Z")
OPTIONS = {
    "ocr": ("threshold", "detect"),
    "digits": ("threshold", "detect"),
    "template": ("image", "threshold", "exit_threshold", "hold_ms"),
    "color": ("rgb", "tolerance", "threshold", "exit_threshold", "hold_ms"),
    "gauge": ("rgb", "tolerance", "direction", "coverage", "threshold"),
    "sample": (),
}


class VisionCalibrationRequired(ValueError):
    pass


def declarations(plugin, *, check_recognition=True):
    if not getattr(plugin, "opt_in", False):
        raise ValueError("Named Vision zones require an opt-in extension")
    if not isinstance(plugin.id, str) or not PLUGIN_ID.fullmatch(plugin.id):
        raise ValueError("Invalid Vision extension id")
    zones = getattr(plugin, "vision_zones", None)
    if not isinstance(zones, dict) or not 1 <= len(zones) <= MAX_REGIONS:
        raise ValueError("Declare between one and eight named Vision zones")
    names, specs = [], {}
    for key, slot in zones.items():
        if not isinstance(key, str) or not SLOT_ID.fullmatch(key) or not isinstance(slot, dict):
            raise ValueError("Invalid named Vision zone")
        mode, label, required = slot.get("kind"), slot.get("label"), slot.get("required", True)
        if not isinstance(mode, str) or mode not in OPTIONS or type(required) is not bool:
            raise ValueError("Invalid Vision zone mode or required flag")
        if not isinstance(label, str) or not label.strip() or len(label) > 100:
            raise ValueError("Named Vision zones require a valid label")
        if set(slot) - {"kind", "label", "required", *OPTIONS[mode]}:
            raise ValueError("Unknown named Vision zone option")
        names.append({"id": key, "kind": mode, "label": label.strip(), "required": required})
        specs[key] = {"kind": mode, **{option: slot[option] for option in OPTIONS[mode] if option in slot}}
    if check_recognition:
        validate_regions({key: {**spec, "region": (0, 0, 1, 1)} for key, spec in specs.items()}, plugin.folder)
    return names, specs


def _calibration(monitor, zones, allowed=None):
    if type(monitor) is not int or not 1 <= monitor <= 32:
        raise ValueError("Vision monitor must be an integer from 1 to 32")
    if not isinstance(zones, dict) or len(zones) > MAX_REGIONS:
        raise ValueError("Provide up to eight named Vision rectangles")
    normalized = {}
    for key, coords in zones.items():
        if not isinstance(key, str) or not SLOT_ID.fullmatch(key) or (allowed is not None and key not in allowed):
            raise ValueError("Unknown named Vision zone")
        if not isinstance(coords, (list, tuple)) or any(type(v) not in (int, float) for v in coords):
            raise ValueError("Vision rectangles must contain four numbers")
        x, y, w, h = normalize_region(coords)
        if x >= 1 or y >= 1:
            raise ValueError("Vision rectangle must be entirely inside the monitor")
        # Normalize floating-point roundoff for rectangles touching the right/bottom edge.
        normalized[key] = [x, y, min(w, 1 - x), min(h, 1 - y)]
    return {"monitor": monitor, "zones": normalized}


def slot_spec(plugin, slot, region):
    _, specs = declarations(plugin, check_recognition=False)
    zone = _calibration(1, {slot: region}, specs)["zones"][slot]
    return {**specs[slot], "region": zone}


def _compatible_keys(saved, aspect, monitor=None):
    if aspect is None:
        return ["default"] if "default" in saved else []
    width, height = map(int, aspect.split(":"))
    matches = [(aspect_difference(width, height, key), key) for key, profile in saved.items()
               if key != "default" and (monitor is None or profile["monitor"] == monitor)]
    return [key for distance, key in sorted(matches) if distance <= TOLERANCE]


def probe_monitors():
    """Enumerate display geometry without ever grabbing pixels."""
    with _new_capture() as capture:
        return monitor_metadata(capture.monitors)


class VisionProfiles:
    def __init__(self, data):
        self.root = Path(data) / "vision" / "profiles"
        self._data = {}
        self._writes = asyncio.Lock()
        self._topology = ()
        self._topology_until = 0.0
        self._topology_task = None

    def _path(self, plugin_id):
        if not isinstance(plugin_id, str) or not PLUGIN_ID.fullmatch(plugin_id):
            raise ValueError("Invalid Vision extension id")
        # Case-insensitive filesystems may alias two otherwise distinct IDs.
        return self.root / (hashlib.sha256(plugin_id.encode("ascii")).hexdigest() + ".json")

    def _read(self, plugin_id):
        path = self._path(plugin_id)
        try:
            if path.stat().st_size > 64 * 1024:
                return {}
            document = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(document, dict) or type(document.get("version")) is not int or document["version"] != VERSION:
                return {}
            profiles = document.get("profiles")
            if not isinstance(profiles, dict) or len(profiles) > MAX_PROFILES:
                return {}
            return {key: _calibration(profile["monitor"], profile["zones"])
                    for key, profile in profiles.items() if key == "default" or aspect_key(key) == key}
        except (OSError, ValueError, TypeError, KeyError, OverflowError):
            return {}

    async def _get(self, plugin_id):
        if plugin_id not in self._data:
            # Cache setdefault avoids replacing a profile saved while this read ran.
            read = await asyncio.to_thread(self._read, plugin_id)
            return self._data.setdefault(plugin_id, read)
        return self._data[plugin_id]

    def _write(self, plugin_id, profiles):
        path = self._path(plugin_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                             prefix=".", suffix=".tmp", delete=False) as handle:
                tmp = Path(handle.name)
                json.dump({"version": VERSION, "profiles": profiles}, handle, allow_nan=False)
            os.replace(tmp, path)
        finally:
            if tmp is not None:
                tmp.unlink(missing_ok=True)

    @staticmethod
    def _active(saved, aspect, allowed):
        matches = _compatible_keys(saved, aspect)
        if matches:
            key = matches[0]
            profile = saved[key]
            return {"aspect": key if aspect else None, "monitor": profile["monitor"],
                    "zones": {name: list(region) for name, region in profile["zones"].items() if name in allowed}}
        return None

    @staticmethod
    def _description(plugin, aspect, names, active, saved):
        if active is None:
            warning = "aspect_not_calibrated" if aspect is not None else "not_calibrated"
        elif any(zone["required"] and zone["id"] not in active["zones"] for zone in names):
            warning = "missing_required_zones"
        elif not active["zones"]:
            warning = "not_calibrated"
        else:
            warning = None
        return {"version": VERSION, "plugin": plugin.id, "aspect": aspect,
                "available_aspects": [None if key == "default" else key for key in sorted(saved)],
                "zones": names, "profile": active, "warning": warning}

    async def describe(self, plugin, aspect=None):
        names, specs = declarations(plugin)
        aspect = aspect_key(aspect)
        saved = await self._get(plugin.id)
        return self._description(plugin, aspect, names, self._active(saved, aspect, specs), saved)

    async def save(self, plugin, monitor, zones, aspect=None):
        names, specs = declarations(plugin)
        aspect = aspect_key(aspect)
        profile = _calibration(monitor, zones, specs)
        async with self._writes:
            saved = dict(await self._get(plugin.id))
            compatible = _compatible_keys(saved, aspect, monitor)
            key = compatible[0] if compatible else aspect or "default"
            saved[key] = profile
            if len(saved) > MAX_PROFILES:
                raise ValueError("At most eight Vision calibrations may be saved per extension")
            write = asyncio.create_task(asyncio.to_thread(self._write, plugin.id, saved))
            try:
                await asyncio.shield(write)
            except asyncio.CancelledError:
                # A disconnected editor must not release the write lock while the
                # thread is still committing the old revision.
                await write
                self._data[plugin.id] = saved
                raise
            self._data[plugin.id] = saved
        return self._description(plugin, aspect, names, self._active(saved, aspect, specs), saved)

    async def _refresh_topology(self):
        try:
            self._topology = await asyncio.to_thread(probe_monitors)
        except Exception as exc:
            self._topology = str(exc) or "Vision monitor information unavailable"
        self._topology_until = time.monotonic() + REFRESH_SECONDS

    async def _auto_aspect(self, saved):
        specific = [(key, profile["monitor"]) for key, profile in saved.items() if key != "default"]
        if not specific:
            return None
        if time.monotonic() >= self._topology_until:
            if self._topology_task is None or self._topology_task.done():
                self._topology_task = asyncio.create_task(self._refresh_topology())
            try:
                await asyncio.wait_for(asyncio.shield(self._topology_task), 2)
            except TimeoutError:
                raise RuntimeError("Vision monitor enumeration timed out") from None
        if isinstance(self._topology, str):
            raise RuntimeError(self._topology)
        actual = {row["monitor"]: (row["width"], row["height"])
                  for row in self._topology if row["width"] > 0 and row["height"] > 0}
        preferred = saved.get("default", {}).get("monitor")
        ranked = sorted((monitor != preferred, monitor, aspect_difference(*actual[monitor], key), key)
                        for key, monitor in specific if monitor in actual)
        for _, _, distance, key in ranked:
            if distance <= TOLERANCE:
                return key
        detail = ", ".join(f"{monitor}: {aspect_key(f'{w}:{h}')}" for monitor, (w, h) in sorted(actual.items()))
        raise VisionCalibrationRequired(f"No Vision calibration for the current monitor aspect ({detail or 'no display'})")

    async def resolve(self, plugin, aspect=None, *, automatic=False):
        # The normal read pipeline checks the recognition options (and assets)
        # before dispatch. Avoid duplicating filesystem checks on each frame.
        names, specs = declarations(plugin, check_recognition=False)
        aspect = aspect_key(aspect)
        saved = await self._get(plugin.id)
        if automatic and aspect is None:
            aspect = await self._auto_aspect(saved)
        active = self._active(saved, aspect, specs)
        if active is None:
            suffix = f" for aspect {aspect}" if aspect else ""
            raise VisionCalibrationRequired(f"No Vision calibration{suffix}")
        missing = [zone["id"] for zone in names if zone["required"] and zone["id"] not in active["zones"]]
        if missing:
            raise VisionCalibrationRequired("Missing required Vision zones: " + ", ".join(missing))
        if not active["zones"]:
            raise VisionCalibrationRequired("Calibrate at least one Vision zone")
        guard = {"expected_aspect": active["aspect"]} if active["aspect"] else {}
        return active["monitor"], {key: {**specs[key], "region": coords, **guard}
                                   for key, coords in active["zones"].items()}


def profiles_for(host):
    profiles = getattr(host, "_vision_profiles", None)
    if profiles is None:
        profiles = host._vision_profiles = VisionProfiles(host.data)
    return profiles
