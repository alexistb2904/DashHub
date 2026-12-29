"""What each open screen says of itself (its page, its profile, whether it sleeps), published for the automations. The list of the devices is in devices.py."""
import re
import time

STALE = 600
TOTALS = ("any_asleep", "all_asleep")
DESKTOP = "desktop:"


def _slug(text):
    return re.sub(r"[^a-z0-9]+", "_", str(text or "").lower()).strip("_")[:40]


def _names(cfg, key):
    return {p["id"]: str(p.get("name") or "") for p in cfg.get(key) or [] if isinstance(p, dict) and isinstance(p.get("id"), str)}


def clean(body, cfg):
    if not isinstance(body, dict) or not isinstance(body.get("asleep"), bool):
        raise ValueError("asleep")
    page, profile = body.get("page"), body.get("profile")
    if not isinstance(page, str) or len(page) > 80 or not (profile is None or (isinstance(profile, str) and len(profile) <= 80)):
        raise ValueError("page")
    pages, profiles = _names(cfg, "pages"), _names(cfg, "profiles")
    page = page if page in pages else ""
    profile = profile if profile in profiles else ""
    return {"page": page, "page_name": pages.get(page, ""), "profile": profile, "profile_name": profiles.get(profile, ""),
            "asleep": body["asleep"], "hidden": body.get("hidden") is True}


def report(host, seen, device, name, entry, now=None):
    seen[device] = (name, entry, time.time() if now is None else now)
    publish(host, seen)


def prune(host, seen, now=None):
    now = time.time() if now is None else now
    gone = [device for device, (_, _, at) in seen.items() if now - at > STALE]
    for device in gone:
        del seen[device]
    if gone:
        publish(host, seen)


def others(data):
    """The state without what the widgets on this computer's desktop report: it is nobody else's."""
    found = data.get("screens")
    if not isinstance(found, dict):
        return data
    return {**data, "screens": {k: v for k, v in found.items() if not (isinstance(v, dict) and v.get("desktop"))}}


def publish(host, seen):
    out, taken = {}, set(TOTALS)
    for device, (name, entry, _) in sorted(seen.items()):
        base = _slug(name) or _slug(device) or "screen"
        key, n = base, 2
        while key in taken:
            key, n = f"{base}_{n}", n + 1
        taken.add(key)
        out[key] = entry
    # The widgets on the desktop never sleep: they would keep "every screen is asleep" from ever being true.
    asleep = [entry["asleep"] for device, (_, entry, _) in seen.items() if not device.startswith(DESKTOP)]
    host.set_state("screens", {**out, "any_asleep": any(asleep), "all_asleep": bool(asleep) and all(asleep)})
