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

from ..core.paths import read_json, write_json

# The device whose press is being run, so that an action meant for a linked PC can check that this device may control it.
acting = contextvars.ContextVar("dashhub_acting_device", default=None)
# True inside an automation: what its actions ask of a screen reaches all of them, even when one screen started it.
unattended = contextvars.ContextVar("dashhub_unattended", default=False)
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
# The widgets on this computer's own desktop. They come from its own address, yet always show this PC's pages.
DESKTOP = "b:_desktop"
MAX = 120
SIDES = ("p", "l")
MAX_SOURCES = 8


def for_ip(app, ip):
    settings = app.get("settings") or {}
    if not ip or ip in ("127.0.0.1", "::1"):
        return None
    if any(c.get("ip") == ip for c in settings.get("casts") or []):
        return f"c:{ip}"
    companion = app.get("companion")
    uid = companion.uid_at(ip) if companion else None
    if uid:
        return f"a:{uid}"
    return f"b:{ip}"


def clean_size(size):
    """The room a screen draws in, in CSS pixels, and its pixel density."""
    if not isinstance(size, list) or len(size) != 3 or any(isinstance(n, bool) or not isinstance(n, (int, float)) for n in size):
        return None
    w, h, density = size
    return [round(w), round(h), round(density, 3)] if 100 <= w <= 16000 and 100 <= h <= 16000 and 0.1 <= density <= 10 else None


def clean_sizes(sizes):
    known = {side: size for side in SIDES if (size := clean_size(sizes.get(side)))} if isinstance(sizes, dict) else {}
    return {**known, "now": sizes["now"] if sizes.get("now") in known else next(iter(known))} if known else {}


class Sizes:
    """The size each screen last reported, held upright and on its side, kept so a screen that is off can still be edited for."""

    def __init__(self, path):
        self.path = path
        stored = read_json(path, {})
        self.map = {k: v for k, s in (stored if isinstance(stored, dict) else {}).items() if (v := clean_sizes(s))}

    def get(self, device):
        return self.map.get(device) or {}

    def learn(self, device, size):
        size = clean_size(size)
        if size is None:
            return
        side = "p" if size[1] >= size[0] else "l"
        known = self.get(device)
        if known.get(side) == size and known.get("now") == side:
            return
        self.map[device] = {**self.map.pop(device, {}), side: size, "now": side}
        for old in list(self.map)[:-MAX]:
            del self.map[old]
        write_json(self.path, self.map)

    def rename(self, old, new):
        if old in self.map:
            self.map[new] = self.map.pop(old)
            write_json(self.path, self.map)


def layout_name(app, ip):
    """What a screen is called in the layouts of this machine's pages. A phone is itself over USB too."""
    companion = app.get("companion")
    usb = next((uid for uid, live in companion.live.items() if live.get("link") and live["link"] == ip), None) if companion else None
    return f"a:{usb}" if usb else for_ip(app, ip) or "pc"


def canvases(app, theirs=False):
    """The screens that can show the pages being edited, each with the name its layouts are kept by in those pages.
    `theirs` is the server's pages, edited from a linked PC."""
    from ..routes.base import screen_of

    settings, sizes, hub, client = app["settings"], app["sizes"], app.get("link_hub"), app.get("link_client")
    linked = client is not None and client.linked
    cid = client.config.get("id") if linked else None
    mirror = getattr(app["host"], "mirror", None)
    out = []

    def here(device):
        return bool(mirror and mirror.serves(device)) == theirs

    def add(d, prefix="", owner=""):
        if SCREEN.fullmatch(d["id"]):
            out.append({"id": prefix + d["id"], "name": d["name"], "kind": d["kind"], "owner": owner, "sizes": d.get("sizes") or {},
                        **({"rail": rail} if not owner and (rail := {k: s[k] for k in ("side", "size", "bar") if (s := screen_of(settings, d.get("ip")) or {}).get(k)}) else {})})

    if sizes.get("pc") and here(None):
        out.append({"id": f"{cid}/pc" if theirs else "pc", "name": "", "kind": "pc", "owner": "", "sizes": sizes.get("pc")})
    for d in listed(app):
        if here(d["id"]):
            add(d, f"{cid}/" if theirs else "")
    view = hub.overview() if hub else (client.overview or {}) if linked else {}
    if hub or theirs:
        for pc in view.get("pcs") or []:
            for d in pc.get("devices") or [] if pc["id"] != cid else []:
                if d.get("pages") == "server":
                    add(d, f"{pc['id']}/", pc.get("name") or "PC")
    if linked:
        server = view.get("server") or {}
        for d in server.get("devices") or []:
            if theirs or cid in (d.get("sources") or []):
                add(d, "" if theirs else "server/", server.get("name") or "DashHub Server")
    return out


def listed(app):
    from ..routes.device_names import known_names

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
                        "online": getattr(keeper, "phase", None) == "showing" if keeper else None, "paused": cast.get("paused") is True})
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
    sizes = app.get("sizes")
    return [{**d, "sizes": known} if sizes and (known := sizes.get(d["id"])) else d for d in out[:MAX]]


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
                    **({"paused": d["paused"]} if isinstance(d.get("paused"), bool) else {}),
                    **({"pages": d["pages"]} if d.get("pages") in ("server", "pc") else {}),
                    **({"sizes": sizes} if (sizes := clean_sizes(d.get("sizes"))) else {})})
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
    from ..dashboard import deck
    from ..core.paths import save_settings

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
    if "sizes" in app:
        app["sizes"].rename(before, after)
    # shortcut: a linked PC is not told when a screen of the server moves, so the places its pages keep for it stay under the old address.
    if moved := deck.move_layouts(app["host"].deck, before, after):
        app["host"].set_deck(moved)
    if "link_hub" in app:
        hub = app["link_hub"]
        for store in (hub.rules, hub.partners, hub.sources):
            store.rename(before, after)
    if "link_client" in app:
        app["link_client"].renamed(before, after)
    host = app["host"]
    for plugin in host.plugins.values():
        plugin.screen_moved(before, after)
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
    from ..mobile.companion import clean_text
    from ..core.paths import save_settings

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
    from ..core.paths import save_settings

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
