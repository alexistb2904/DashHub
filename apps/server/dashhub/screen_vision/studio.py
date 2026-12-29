import asyncio
import hashlib
import json
import math
import re
from types import SimpleNamespace

from ..dashboard import deck
from ..core.paths import read_json, write_json
from .service import validate_regions
from .aspect import aspect_key, aspect_matches

MAX_RULES = 8
RULE_KINDS = {"color", "gauge", "ocr", "digits", "template"}
REFERENCE = re.compile(r"[a-f0-9]{64}\.png")
MAX_CONDITIONS = 8


def lookup_monitor(monitor):
    if type(monitor) is not int or not 1 <= monitor <= 32:
        raise ValueError("invalid_monitor")
    return monitor


def format_aspect(w, h):
    divisor = math.gcd(w, h)
    return f"{w//divisor}:{h//divisor}"


def _comparison(kind, condition):
    if kind in ("color", "template"):
        if condition is not None and (not isinstance(condition, dict) or condition.get("op") != "=="
                                      or type(condition.get("value")) is not bool):
            raise ValueError("invalid_condition")
        return {"op": "==", "value": condition["value"] if condition is not None else True}
    if not isinstance(condition, dict):
        raise ValueError("invalid_condition")
    op, value = condition.get("op"), condition.get("value")
    if kind == "ocr":
        if op not in ("==", "contains") or not isinstance(value, str) or not value.strip() or len(value) > 120:
            raise ValueError("invalid_condition")
        value = value.strip()
    elif op not in ("==", ">=", "<=") or type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("invalid_condition")
    elif not 0 <= value <= (100 if kind == "gauge" else 999_999_999):
        raise ValueError("invalid_condition")
    return {"op": op, "value": value}


def choice(value, comparison):
    if value is None:
        return None
    op, target = comparison["op"], comparison["value"]
    if isinstance(target, str):
        if not isinstance(value, str):
            return None
        a, b = value.strip().casefold(), target.casefold()
        return b in a if op == "contains" else a == b
    if type(target) is bool:
        return value is target if type(value) is bool else None
    if type(value) not in (int, float):
        return None
    return value >= target if op == ">=" else value <= target if op == "<=" else value == target


def source(raw, folder=None):
    spec = raw.get("spec")
    if not isinstance(spec, dict) or spec.get("kind") not in RULE_KINDS:
        raise ValueError("invalid_vision_source")
    monitor = lookup_monitor(raw.get("monitor", 1))
    hz = raw.get("hz", 2)
    if type(hz) not in (int, float) or not 1 <= hz <= 5:
        raise ValueError("invalid_rate")
    aspect = aspect_key(raw.get("aspect"))
    if aspect is None:
        # Without the screen ratio, a resized or letterboxed game can silently
        # produce an unrelated match. Test a real display before creating a rule.
        raise ValueError("preview_required")
    if spec["kind"] == "template":
        image = spec.get("image")
        if not isinstance(image, str) or not REFERENCE.fullmatch(image):
            raise ValueError("invalid_reference")
    normalized = validate_regions({"source": {**spec, "expected_aspect": aspect}}, folder)["source"]
    if spec["kind"] == "template":
        # Persist only an opaque local asset name, never a filesystem path.
        normalized["image"] = spec["image"]
    return {"kind": "vision", "monitor": monitor, "spec": normalized, "hz": hz,
            "aspect": aspect, "comparison": _comparison(spec["kind"], raw.get("comparison"))}


def fingerprint(source):
    raw = json.dumps({k: source[k] for k in ("monitor", "spec", "aspect", "hz")},
                     sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def reference_folder(host):
    return host.data / "vision" / "references"


def grants_for(host):
    grants = read_json(host.data / "vision-automation-grants.json", {})
    return grants if isinstance(grants, dict) else {}


def granted(grants, aid, probe):
    recorded = grants.get(aid)
    key = fingerprint(probe)
    return recorded == key or isinstance(recorded, list) and key in recorded


def grant_source(host, body):
    """Authorize a bounded screen read for an existing rule; never enable or run it."""
    if not isinstance(body, dict) or body.get("confirmed") is not True:
        raise ValueError("confirmation_required")
    aid = body.get("id")
    autos = host.deck.get("automations", [])
    auto = next((a for a in autos if a["id"] == aid), None)
    if auto is None or body.get("role") not in ("trigger", "condition"):
        raise ValueError("invalid_automation")
    probe = source(body, reference_folder(host))
    if (body["role"] == "trigger" and auto["trigger"].get("kind") != "vision"
            and sum(a["trigger"].get("kind") == "vision" for a in autos) >= MAX_RULES):
        raise ValueError("too_many_rules")
    # Keep grants in local settings, not in the portable deck. Bound history and
    # retain every still-used grant when an owner configures another condition.
    keep = {a["id"] for a in autos}
    grants = {k: v for k, v in grants_for(host).items() if k in keep}
    recorded = grants.get(aid, [])
    recorded = [recorded] if isinstance(recorded, str) else recorded if isinstance(recorded, list) else []
    live = []
    for raw in [auto["trigger"], *(c["vision"] for c in (auto.get("only") or {}).get("conds", [])
                                  if isinstance(c, dict) and isinstance(c.get("vision"), dict))]:
        if raw.get("kind") == "vision":
            try:
                live.append(fingerprint(source(raw, reference_folder(host))))
            except (KeyError, OSError, TypeError, ValueError):
                continue
    key = fingerprint(probe)
    grants[aid] = list(dict.fromkeys([v for v in recorded if v in live] + [key]))
    write_json(host.data / "vision-automation-grants.json", grants)
    return probe


def create_automation(host, body):
    if not isinstance(body, dict) or body.get("confirmed") is not True:
        raise ValueError("confirmation_required")
    name, action = body.get("name"), body.get("action")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80 or not isinstance(action, dict):
        raise ValueError("invalid_automation")
    action_id = action.get("do")
    if (not isinstance(action_id, str)
            or (action_id not in host.actions and action_id != "flow.call")):
        raise ValueError("invalid_action")
    if action_id == "flow.call" and not any(s.get("id") == action.get("sequence")
                                            for s in host.deck.get("sequences", [])):
        raise ValueError("invalid_action")
    trigger = source(body)
    saved = host.deck.get("automations", [])
    if sum(a.get("trigger", {}).get("kind") == "vision" for a in saved) >= MAX_RULES:
        raise ValueError("too_many_rules")
    auto = {"id": deck.new_id(), "name": name.strip(), "enabled": False, "trigger": trigger,
            "actions": [action], "cooldown": 3}
    grant_path = host.data / "vision-automation-grants.json"
    grants = grants_for(host)
    keep = {a["id"] for a in saved}
    grants = {k: v for k, v in grants.items() if k in keep}
    grants[auto["id"]] = fingerprint(trigger)
    write_json(grant_path, grants)
    host.set_deck({**host.deck, "automations": [*saved, auto]})
    return auto["id"]


def synthetic_plugin(host, name, folder=None):
    return SimpleNamespace(id=name, opt_in=True, folder=folder,
                           host=SimpleNamespace(data=host.data, enabled=lambda _: True),
                           config={"vision_capture": True})


def monitor_context(monitor):
    from .service import check_capture_backend
    check_capture_backend()
    import mss
    with mss.MSS() as cap:
        if monitor >= len(cap.monitors):
            raise ValueError("monitor_unavailable")
        display = dict(cap.monitors[monitor])
    return display, format_aspect(display["width"], display["height"])


class VisionAutomationLoop:
    def __init__(self, host, automations):
        self.host = host
        self.automations = automations
        self.jobs = {}
        self._geometry = {}
        self._geometry_lock = asyncio.Lock()

    async def run(self):
        try:
            while True:
                active = {}
                deck = self.host.deck.get("automations", [])
                candidates = [auto for auto in deck if auto.get("enabled") is True
                              and auto.get("trigger", {}).get("kind") == "vision"][:MAX_RULES]
                if candidates:
                    grants = await asyncio.to_thread(grants_for, self.host)
                    for a in candidates:
                        try:
                            trigger = source(a["trigger"], reference_folder(self.host))
                            if granted(grants, a["id"], trigger):
                                active[a["id"]] = (a["trigger"], trigger)
                        except (OSError, ValueError, KeyError, TypeError):
                            continue
                stopped = []
                for aid, (old, task) in list(self.jobs.items()):
                    if aid not in active or old != active[aid][0] or task.done():
                        task.cancel()
                        stopped.append(task)
                        self.jobs.pop(aid)
                if stopped:
                    await asyncio.gather(*stopped, return_exceptions=True)
                for aid, (raw, trigger) in active.items():
                    if aid not in self.jobs:
                        self.jobs[aid] = (raw, asyncio.create_task(self._watch(aid, raw, trigger)))
                await asyncio.sleep(.5)
        finally:
            for _, task in self.jobs.values():
                task.cancel()
            await asyncio.gather(*(task for _, task in self.jobs.values()), return_exceptions=True)
            self.jobs.clear()

    def _active(self, aid, raw):
        auto = self.automations.find(aid)
        return auto if auto and auto.get("enabled") is True and auto.get("trigger") == raw else None

    async def _monitor(self, monitor, clock):
        async with self._geometry_lock:
            cached = self._geometry.get(monitor, (-1, None))
            if clock.time() >= cached[0]:
                result = await asyncio.to_thread(monitor_context, monitor)
                cached = (clock.time() + 1, result)
                self._geometry[monitor] = cached
            return cached[1]

    async def _watch(self, aid, raw, trigger):
        stub = synthetic_plugin(self.host, "__vision_rule_" + aid, reference_folder(self.host))
        previous = None
        clock = asyncio.get_running_loop()
        next_context = 0
        old_geometry = None
        pending = False
        while self._active(aid, raw):
            try:
                if clock.time() >= next_context:
                    display, _ = await self._monitor(trigger["monitor"], clock)
                    next_context = clock.time() + 1
                    if not aspect_matches(display["width"], display["height"], trigger["aspect"]):
                        raise ValueError("vision_recalibration_required")
                    geometry = tuple(display[k] for k in ("top", "left", "width", "height"))
                    if old_geometry is not None and old_geometry != geometry:
                        previous, pending = None, False
                    old_geometry = geometry
                results = await self.host.vision.read(stub, {"source": trigger["spec"]},
                                                      monitor=trigger["monitor"], hz=trigger["hz"])
                matched = choice(results["source"]["value"], trigger["comparison"])
                if matched is None:
                    # An OCR miss does not become an edge or rearm a match.
                    pending = False
                    await asyncio.sleep(.1)
                    continue
                auto = self._active(aid, raw)
                if auto and previous is False and matched is True:
                    if not pending:
                        pending = True
                        continue
                    self.automations.launch(auto)
                previous, pending = matched, False
            except (OSError, RuntimeError, TimeoutError, ValueError):
                previous, pending = None, False
                next_context = 0
                await asyncio.sleep(2)
