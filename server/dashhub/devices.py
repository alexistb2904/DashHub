"""The screens of one DashHub, in one list: Cast displays, browsers, Android phones and the Stream Deck.

A server and each PC linked to it keep their own screens. The server gathers every list so that the server's editor
and, when the server allows it, each linked PC can show which device is paired where and which PCs it may control.

A device is named by its kind and its address on the DashHub it is paired to: `c:<ip>` for a Cast display,
`a:<id>` for an Android phone, `b:<ip>` for a browser, `s:<serial>` for a Stream Deck. On the server a device of a
linked PC becomes `<pc id>/<device>`.
"""

import contextvars
import hashlib
import re
import secrets
import time

from .paths import read_json, write_json

# The device whose press is being run, so that an action meant for a linked PC can check that this device may control it.
acting = contextvars.ContextVar("dashhub_acting_device", default=None)
# The machine a press is meant for, from its widget or its page: "server", "pc:<id>", or None to run as usual.
aim = contextvars.ContextVar("dashhub_aimed_machine", default=None)
# The machine the pressed tile or its page names, "" when it follows Auto. Unset, the aimed machine counts as named.
pinned = contextvars.ContextVar("dashhub_pinned_machine", default=None)
# For a press that comes with fewer rights than this machine's own screens: given an action, the refusal to show, or None to run it.
guard = contextvars.ContextVar("dashhub_press_guard", default=None)
# The request of the server a press answers, sent back with what the press forwards so the server knows which of its screens pressed.
asked = contextvars.ContextVar("dashhub_asked_request", default=None)
MACHINE = re.compile(r"server|pc:[0-9a-f]{8}")
# A page or a widget may also aim at "profile": the machine whose app chose the screen's profile.
TARGET = re.compile(r"server|profile|pc:[0-9a-f]{8}")

KINDS = ("cast", "android", "browser", "streamdeck")
DEVICE = re.compile(r"[cabs]:[\w.:%-]{1,80}")
KEY = re.compile(r"(?:[0-9a-f]{8}/)?[cabs]:[\w.:%-]{1,80}")
# A screen that draws its pages in a browser. The Stream Deck is painted by the machine it is plugged into.
SCREEN = re.compile(r"[cab]:[\w.:%-]{1,80}")
# What acts on a linked PC for a screen of the server that shows this PC's pages: it counts as a screen kept on them.
# No address or name of a real screen holds an underscore, so none can pass for it.
SERVER_SCREEN = "b:_server"
MAX = 120
MAX_SOURCES = 8


def for_ip(app, ip):
    settings = app.get("settings") or {}
    if not ip or ip in ("127.0.0.1", "::1"):
        return None
    if any(c.get("ip") == ip for c in settings.get("casts") or []):
        return f"c:{ip}"
    companion = app.get("companion")
    uid = companion.wifi_devices().get(ip) if companion else None
    if uid:
        return f"a:{uid}"
    return f"b:{ip}"


def listed(app):
    from .routes.device_names import known_names

    settings = app["settings"]
    out = []
    companion = app.get("companion")
    # A phone and a browser are one device only while the phone checks in from that address.
    wifi = companion.wifi_devices() if companion else {}
    names = known_names(app, [c["ip"] for c in (*(settings.get("casts") or []), *(settings.get("clients") or [])) if isinstance(c, dict) and c.get("ip")], wifi)
    for cast in settings.get("casts") or []:
        if isinstance(cast, dict) and cast.get("ip"):
            keeper = (app.get("casts") or {}).get(cast["ip"])
            out.append({"id": f"c:{cast['ip']}", "kind": "cast", "name": cast.get("name") or names.get(cast["ip"]) or cast["ip"], "ip": cast["ip"],
                        "can": "control" if cast.get("commands") is not False else "view",
                        "online": getattr(keeper, "phase", None) == "showing" if keeper else None})
    if companion:
        for uid in list(companion.devices):
            try:
                view = companion.view(uid, clients=settings.get("clients") or [])
            except (KeyError, TypeError):
                continue
            client = companion.browser_client(uid, settings.get("clients") or [])
            out.append({"id": f"a:{uid}", "kind": "android", "name": (client or {}).get("name") or view.get("name") or view.get("model") or "Android",
                        "can": view["screen"].get("can", "view"), "online": bool(view.get("online")), "ip": view.get("address")})
    for client in settings.get("clients") or []:
        if isinstance(client, dict) and client.get("ip") and client["ip"] not in wifi:
            out.append({"id": f"b:{client['ip']}", "kind": "browser", "name": client.get("name") or names.get(client["ip"]) or client["ip"],
                        "can": client.get("can") or "view", "online": None, "ip": client["ip"]})
    decks = app.get("streamdeck")
    info = getattr(decks, "info", None) if decks else None
    if isinstance(info, dict) and info.get("serial"):
        out.append({"id": f"s:{info['serial']}", "kind": "streamdeck", "name": info.get("name") or "Stream Deck",
                    "can": "control", "online": True})
    return out[:MAX]


def clean_list(devices):
    out = []
    for d in devices if isinstance(devices, list) else []:
        if not isinstance(d, dict) or not DEVICE.fullmatch(str(d.get("id") or "")):
            continue
        kind = d.get("kind") if d.get("kind") in KINDS else "browser"
        out.append({"id": d["id"], "kind": kind, "name": str(d.get("name") or d["id"])[:80],
                    **({"ip": str(d["ip"])[:80]} if isinstance(d.get("ip"), str) and d["ip"] else {}),
                    "can": d.get("can") if d.get("can") in ("view", "control") else "view",
                    "online": d["online"] if isinstance(d.get("online"), bool) else None,
                    **({"pages": d["pages"]} if d.get("pages") in ("server", "pc") else {})})
        if len(out) >= MAX:
            break
    return out


class Rules:
    """Which linked PCs each device may control. A device may control every PC unless a rule says it may not."""

    def __init__(self, path):
        self.path = path
        stored = read_json(path, {})
        self.rules = {k: {c: False for c, v in v.items() if v is False}
                      for k, v in (stored if isinstance(stored, dict) else {}).items() if isinstance(v, dict) and KEY.fullmatch(k)}

    def allowed(self, device, cid):
        return device is None or self.rules.get(device, {}).get(cid) is not False

    def set(self, device, cid, allow):
        if not KEY.fullmatch(str(device or "")) or not re.fullmatch(r"[0-9a-f]{8}", str(cid or "")):
            raise ValueError("device")
        denied = self.rules.setdefault(device, {})
        if allow:
            denied.pop(cid, None)
        else:
            denied[cid] = False
        if not denied:
            self.rules.pop(device, None)
        write_json(self.path, self.rules)

    def forget_pc(self, cid):
        changed = False
        for device in list(self.rules):
            if device.startswith(cid + "/"):
                del self.rules[device]
                changed = True
            elif cid in self.rules[device]:
                del self.rules[device][cid]
                changed = True
                if not self.rules[device]:
                    del self.rules[device]
        if changed:
            write_json(self.path, self.rules)

    def rename(self, old, new):
        if old in self.rules and KEY.fullmatch(new):
            self.rules[new] = {**self.rules.get(new, {}), **self.rules.pop(old)}
            write_json(self.path, self.rules)

    def denied(self):
        return {device: sorted(pcs) for device, pcs in self.rules.items()}


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


class Known:
    """What names a device other than its address, so its place follows it to a new one: the identifier of a Cast device,
    and a secret cookie kept by each browser of an allowed address."""

    BROWSERS = 8
    REFRESH = 86400

    def __init__(self, path, *, clock=time.time):
        self.path, self.clock = path, clock
        stored = read_json(path, {})
        stored = stored if isinstance(stored, dict) else {}
        casts, browsers = stored.get("casts"), stored.get("browsers")
        self.casts = {k: v for k, v in casts.items() if isinstance(v, str)} if isinstance(casts, dict) else {}
        self.browsers = {k: v for k, v in browsers.items() if isinstance(v, dict) and isinstance(v.get("ip"), str)
                         and isinstance(v.get("seen"), (int, float))} if isinstance(browsers, dict) else {}
        trail = stored.get("trail") if isinstance(stored.get("trail"), dict) else {}
        self.trail = {field: {k: v for k, v in (trail.get(field) if isinstance(trail.get(field), dict) else {}).items() if isinstance(v, str)}
                      for field in ("casts", "clients")}

    def save(self):
        write_json(self.path, {"casts": self.casts, "browsers": self.browsers, "trail": self.trail})

    def learn(self, ip, uuid):
        if self.casts.get(ip) != uuid:
            self.casts[ip] = uuid
            self.save()

    def holder(self, token):
        return self.browsers.get(digest(token)) if token else None

    def issue(self, ip):
        """A secret for a browser at this allowed address. A browser that keeps no cookie asks for one at each visit, so the
        oldest go first."""
        held = sorted((k for k, v in self.browsers.items() if v["ip"] == ip), key=lambda k: self.browsers[k]["seen"])
        for key in held[:max(0, len(held) - self.BROWSERS + 1)]:
            del self.browsers[key]
        token = secrets.token_urlsafe(32)
        self.browsers[digest(token)] = {"ip": ip, "seen": self.clock()}
        self.save()
        return token

    def drop(self, key):
        if self.browsers.pop(key, None):
            self.save()

    def refresh(self, token):
        entry = self.holder(token)
        if entry is None or self.clock() - entry["seen"] < self.REFRESH:
            return False
        entry["seen"] = self.clock()
        self.save()
        return True

    def moved(self, field, old, new, only=None):
        if field == "casts":
            if old in self.casts:
                self.casts[new] = self.casts.pop(old)
        else:
            self.browsers = {k: {**v, "ip": new} if v["ip"] == old else v for k, v in self.browsers.items()
                             if v["ip"] != new and (v["ip"] != old or only in (None, k))}
        trail = self.trail[field]
        trail.pop(new, None)
        for key in trail:
            if trail[key] == old:
                trail[key] = new
        trail[old] = new
        self.save()

    def address(self, ip, listed):
        """Where a screen named by an address it had before is now: a key can still aim its sound at the old one."""
        if ip in listed:
            return ip
        return next((t[ip] for t in self.trail.values() if t.get(ip) in listed), ip)

    def current(self, field, rows, known):
        """Rows from an editor opened before a device moved name its old address: they are given the new one."""
        given = {r.get("ip") for r in rows if isinstance(r, dict)} if isinstance(rows, list) else set()
        trail = self.trail[field]
        return [{**r, "ip": trail[r["ip"]]} if isinstance(r, dict) and isinstance(r.get("ip"), str) and r["ip"] in trail
                and trail[r["ip"]] in known and trail[r["ip"]] not in given else r for r in rows] if given else rows

    def prune(self, casts, clients):
        kept = {k: v for k, v in self.casts.items() if k in casts}, {k: v for k, v in self.browsers.items() if v["ip"] in clients}
        if kept != (self.casts, self.browsers):
            self.casts, self.browsers = kept
            self.save()


def screen_cookie(settings):
    # Cookies ignore the port, and two DashHubs can share an address.
    return f"dashhub_screen_{settings['port']}"


def move(app, field, old, new, only=None):
    """Gives a device of the list its new address, with its rights and everything else kept under the old one. `only` names
    the one browser that moves, when others still use the old address."""
    from .paths import save_settings

    settings = app["settings"]
    rows = settings.get(field) or []
    if not any(r.get("ip") == old for r in rows) or any(r.get("ip") == new for f in ("casts", "clients") for r in settings.get(f) or []):
        return False
    patch = {field: [{**r, "ip": new} if r.get("ip") == old else r for r in rows]}
    if field == "casts":
        patch["hub_ip"] = patch["casts"][0]["ip"]
    saved = save_settings(patch)
    settings.update({key: saved[key] for key in patch})
    app["known"].moved(field, old, new, only)
    app["refused"].pop(new, None)
    kind = "c" if field == "casts" else "b"
    before, after = f"{kind}:{old}", f"{kind}:{new}"
    if "link_hub" in app:
        hub = app["link_hub"]
        for store in (hub.rules, hub.partners, hub.sources):
            store.rename(before, after)
    if "link_client" in app:
        app["link_client"].renamed(before, after)
    host = app["host"]
    host.publish("state", dict(host.state))
    host.publish("deck", host.deck)
    host.publish("manifest", {})
    print(f"Screen {old} is now at {new}", flush=True)
    return True


class Partners:
    """The machine each screen of the server pilots: a linked PC's id, or "server". What "Auto" means on its pages."""

    def __init__(self, path):
        self.path = path
        stored = read_json(path, {})
        self.map = {k: v for k, v in (stored if isinstance(stored, dict) else {}).items()
                    if DEVICE.fullmatch(k) and isinstance(v, str) and re.fullmatch(r"server|[0-9a-f]{8}", v)}

    def get(self, device):
        return self.map.get(device) if device else None

    def set(self, device, cid):
        if not DEVICE.fullmatch(str(device or "")) or (cid and not re.fullmatch(r"server|[0-9a-f]{8}", str(cid))):
            raise ValueError("device")
        if cid:
            self.map[device] = cid
        else:
            self.map.pop(device, None)
        write_json(self.path, self.map)

    def rename(self, old, new):
        if old in self.map:
            self.map[new] = self.map.pop(old)
            write_json(self.path, self.map)

    def forget_pc(self, cid):
        if cid in self.map.values():
            self.map = {k: v for k, v in self.map.items() if v != cid}
            write_json(self.path, self.map)


class Sources:
    """Whose pages each screen of the server shows, in order of preference: the linked PCs to try first, then "server",
    which always answers and so always ends the list. A screen with no list shows the server's pages."""

    def __init__(self, path):
        self.path = path
        stored = read_json(path, {})
        self.map = {}
        for device, sources in (stored if isinstance(stored, dict) else {}).items():
            try:
                self.set(device, sources, write=False)
            except ValueError:
                continue

    @staticmethod
    def clean(sources):
        pcs = []
        for source in sources:
            if source == "server":
                break
            if not isinstance(source, str) or not re.fullmatch(r"[0-9a-f]{8}", source):
                raise ValueError("sources")
            if source not in pcs:
                pcs.append(source)
        return [*pcs[:MAX_SOURCES], "server"]

    def get(self, device):
        return self.map.get(device) or ["server"]

    def set(self, device, sources, write=True):
        if not SCREEN.fullmatch(str(device or "")) or not isinstance(sources, list):
            raise ValueError("device")
        sources = self.clean(sources)
        if len(sources) > 1:
            self.map[device] = sources
        else:
            self.map.pop(device, None)
        if write:
            write_json(self.path, self.map)

    def rename(self, old, new):
        if old in self.map:
            self.map[new] = self.map.pop(old)
            write_json(self.path, self.map)

    def forget_pc(self, cid):
        if any(cid in v for v in self.map.values()):
            self.map = {k: kept for k, v in self.map.items() if len(kept := [s for s in v if s != cid]) > 1}
            write_json(self.path, self.map)

    def uses(self, cid):
        return any(cid in v for v in self.map.values())


def set_name(app, device, name):
    from .companion import clean_text
    from .paths import save_settings

    if name is not None and not isinstance(name, str):
        raise ValueError("name")
    name = clean_text(name or "")
    settings = app["settings"]
    kind, _, key = str(device or "").partition(":")
    companion = app.get("companion")
    ip = None
    if kind == "a" and companion and key in companion.devices:
        companion.devices[key]["name"] = name or companion.devices[key].get("model") or "Android"
        companion.save()
        # The browser entry of the same phone, while it checks in from that address, goes by the same name.
        ip = (companion.browser_client(key, settings.get("clients") or []) or {}).get("ip")
        kind = "b" if ip else kind
    elif kind in ("c", "b"):
        ip = key
    else:
        return False
    if kind in ("c", "b"):
        field = "casts" if kind == "c" else "clients"
        if not any(c.get("ip") == ip for c in settings.get(field) or []):
            return False
        rows = [{**c, "name": name} if c.get("ip") == ip else c for c in settings[field]]
        settings[field] = save_settings({field: rows})[field]
    host = app.get("host")
    if host:
        host.publish("manifest", {})
    return True


def set_can(app, device, can):
    if can not in ("view", "control"):
        raise ValueError("can")
    from .paths import save_settings

    settings = app["settings"]
    kind, _, key = str(device or "").partition(":")
    ip = None
    if kind == "c" and any(c.get("ip") == key for c in settings.get("casts") or []):
        casts = [{**c, "commands": can == "control"} if c.get("ip") == key else c for c in settings["casts"]]
        settings["casts"] = save_settings({"casts": casts})["casts"]
        ip = key
    elif kind == "b" and any(c.get("ip") == key for c in settings.get("clients") or []):
        clients = [{**c, "can": can} if c.get("ip") == key else c for c in settings["clients"]]
        settings["clients"] = save_settings({"clients": clients})["clients"]
        ip = key
    elif kind == "a" and app.get("companion") and key in app["companion"].devices:
        companion = app["companion"]
        client = companion.browser_client(key, settings.get("clients") or [])
        if client is not None:
            clients = [{**c, "can": can} if c is client else c for c in settings["clients"]]
            settings["clients"] = save_settings({"clients": clients})["clients"]
        else:
            companion.patch(key, None, {"can": can})
        ip = companion.view(key, clients=settings.get("clients") or []).get("address")
    else:
        return False
    host = app.get("host")
    if host and ip:
        host.publish("state", dict(host.state), {ip})
        host.publish("deck", host.deck, {ip})
        host.publish("manifest", {}, {ip})
    return True
