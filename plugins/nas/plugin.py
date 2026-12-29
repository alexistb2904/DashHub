import asyncio
import math
import time

from aiohttp import web

from dashhub.stream_deck import keyart
from dashhub.api import Plugin, action, button, field, preset

from . import common, synology, truenas, unraid

LABELS = {1: "nas.nas_1", 2: "nas.nas_2", 3: "nas.nas_3", 4: "nas.nas_4"}
SLOTS = tuple(LABELS)
BRANDS = {"synology": synology.Synology, "truenas": truenas.TrueNAS, "unraid": unraid.Unraid}
NAMES = {"synology": "Synology", "truenas": "TrueNAS", "unraid": "Unraid"}
TYPES = [["", "nas.none"], ["synology", "Synology"], ["truenas", "TrueNAS"], ["unraid", "Unraid"]]
SLOW, UNSEEN = 60, 1800  # seconds between two looks at the disks: while a screen shows them, and while nothing does
IDLE = 120  # without a look for this long, the session is closed and the NAS is left alone
FIRST_WAIT, LAST_WAIT, REFUSED_WAIT = 20, 300, 1800
# Trying a refused password again and again gets this computer blocked by the NAS.
REFUSED = ("auth", "otp", "denied", "blocked", "expired", "rights", "old")
GOING = 600
MDNS = True
SERVICES = ("_http._tcp.local.", "_smb._tcp.local.")
UNIT = field("unit", "nas.nas", kind="remote", url="/p/nas/units?all=1", custom=True, default="")
DETAILS = field("expand", "nas.open_details_on_tap", kind="bool", default=True)


def ask_first(item):
    item["widget"]["confirm"] = "tap"
    return item


async def browse(kind):
    # Synology signs its web page over Bonjour. The other brands do not, so any machine that shares files is offered.
    from zeroconf import IPVersion
    from zeroconf.asyncio import AsyncServiceBrowser, AsyncServiceInfo, AsyncZeroconf

    names, zc = set(), AsyncZeroconf(ip_version=IPVersion.V4Only)
    try:
        browser = AsyncServiceBrowser(zc.zeroconf, list(SERVICES), handlers=[lambda zeroconf, service_type, name, state_change: names.add((service_type, name))])
        await asyncio.sleep(1.5)
        await browser.async_cancel()
        infos = [AsyncServiceInfo(*n) for n in sorted(names)[:60]]
        answered = await asyncio.gather(*(i.async_request(zc.zeroconf, 1000) for i in infos))
        found, others = {}, {}
        for info, ok in zip(infos, answered):
            for address in info.parsed_addresses(IPVersion.V4Only)[:1] if ok else ():
                vendor = ((info.properties or {}).get(b"vendor") or b"").decode("utf-8", "replace").lower()
                name = common.text(info.name.partition("._")[0])
                if vendor.startswith("synology"):
                    found[address] = name
                elif info.type == SERVICES[1]:
                    others[address] = name
        return found if kind == "synology" else {a: n for a, n in others.items() if a not in found}
    finally:
        await zc.async_close()


class Unit:
    def __init__(self, slot, kind, config, http):
        self.slot, self.kind = slot, kind
        self.signature = signature(slot, config)
        self.name = common.text(config.get(f"n{slot}_name"))
        secret = config.get(f"n{slot}_{'password' if kind == 'synology' else 'key'}")
        self.client = BRANDS[kind](http, *(str(v or "").strip() for v in (config.get(f"n{slot}_host"), config.get(f"n{slot}_user"))), str(secret or "").strip(),
                                   bool(config.get(f"n{slot}_insecure")))
        self.problem = self.client.missing()
        self.setup = self.problem is not None
        self.online = False
        self.fast, self.slow, self.alerts = {}, None, []
        self.retry_at = self.slow_at = 0
        self.wait = self.misses = 0
        self.boot = None
        self.going = None

    @property
    def label(self):
        return self.name or (self.slow or {}).get("host") or (self.slow or {}).get("model") or NAMES[self.kind]


def signature(slot, config):
    return tuple(str(config.get(f"n{slot}_{k}") or "") for k in ("type", "host", "user", "password", "key", "insecure"))


class Nas(Plugin):
    id = "nas"
    keywords = ["Synology", "TrueNAS", "Unraid"]
    scope = "network"
    name = "nas.name"
    description = "nas.description"
    icon = "disk"
    interval = 10
    opt_in = True
    on_demand = True
    setup_help = "nas.type_help"
    units = ()

    settings = [
        field("notify", "nas.notify", kind="bool", default=True, help="nas.notify_help"),
        field("watch", "nas.watch", kind="bool", default=False, help="nas.watch_help", when="notify", advanced=True),
        field("full", "nas.full_from", kind="range", default=90, min=60, max=98, step=1, advanced=True),
        field("hot", "nas.hot_from", kind="range", default=55, min=40, max=70, step=1, help="nas.hot_from_help", advanced=True),
        *[f for n in SLOTS for f in (
            field(f"n{n}_type", LABELS[n], kind="select", default="", choices=TYPES, help="nas.type_help" if n == 1 else None, advanced=n > 1),
            field(f"n{n}_host", "nas.address", kind="remote", url=f"/p/nas/found?type={{n{n}_type}}", custom=True, when=f"n{n}_type", help="nas.address_help", advanced=n > 1),
            field(f"n{n}_user", "nas.account", when=f"n{n}_type=synology|truenas", help="nas.account_help", advanced=n > 1, setup=n == 1),
            field(f"n{n}_password", "nas.password", kind="secret", when=f"n{n}_type=synology", help="nas.password_help", advanced=n > 1, setup=n == 1),
            field(f"n{n}_key", "nas.key", kind="secret", when=f"n{n}_type=truenas|unraid", help="nas.key_help", advanced=n > 1, setup=n == 1),
            field(f"n{n}_insecure", "nas.self_signed", kind="bool", default=False, when=f"n{n}_type", help="nas.self_signed_help", advanced=n > 1, setup=n == 1),
            field(f"n{n}_name", "nas.its_name", when=f"n{n}_type", help="nas.its_name_help", advanced=n > 1, setup=n == 1),
        )],
    ]
    widgets = [
        dict(type="nas.overview", may=["nas.power"], needs=["n1_type", "n1_host"], label="nas.overview", icon="disk", w=4, h=4, keywords=["synology", "truenas", "unraid"], fields=[UNIT, DETAILS]),
        dict(type="nas.volumes", may=["nas.power"], needs=["n1_type", "n1_host"], label="nas.volumes", icon="pie-chart", w=4, h=2, fields=[UNIT, DETAILS]),
        dict(type="nas.disks", may=["nas.power"], needs=["n1_type", "n1_host"], label="nas.disks", icon="layers", w=4, h=2, fields=[UNIT, DETAILS]),
    ]
    presets = [
        preset("nas.used_space", "disk", "gauge", w=4, h=2, label="nas.used_space", path="nas.list.0.pct", max=100, unit="%", alert=90),
        ask_first(button("nas.restart_a_nas", "refresh", "nas.power", nas="", what="restart")),
        ask_first(button("nas.shut_down_a_nas", "power", "nas.power", nas="", what="shutdown")),
    ]
    stream_deck_support = {"nas.overview": "simple", "nas.volumes": "simple", "nas.disks": "simple"}

    async def start(self):
        self.units, self.resting = [], None
        told = await self.storage.get("told", [])
        self.told = {tuple(t) for t in told if isinstance(t, list) and len(t) == 3} if isinstance(told, list) else set()
        self._setup()
        self._publish()

    async def stop(self):
        if self.resting:
            self.resting.cancel()
            self.resting = None
        for u in self.units:
            u.client.closed = True
        await asyncio.gather(*(u.client.close() for u in self.units))

    async def configure(self):
        gone = self._setup()
        self._publish()
        await asyncio.gather(*(u.client.close() for u in gone))

    def wanted(self):
        return bool(self.config.get("notify", True) and self.config.get("watch"))

    def _setup(self):
        old, units = {u.slot: u for u in self.units}, []
        for n in SLOTS:
            kind = self.config.get(f"n{n}_type")
            if kind not in BRANDS:
                continue
            was = old.get(n)
            if was and was.signature == signature(n, self.config):
                was.name = common.text(self.config.get(f"n{n}_name"))
                was.retry_at = was.wait = 0
                units.append(old.pop(n))
            else:
                units.append(Unit(n, kind, self.config, self.http))
        self.units = units
        for u in old.values():
            u.client.closed = True
        return list(old.values())

    def _say(self, kind):
        return self.t(f"nas.problem_{kind}")

    def status(self):
        if not self.units:
            return self.t("nas.choose_a_nas")
        for u in self.units:
            if u.problem and not u.problem.startswith("going_"):
                return self.t("nas.name_problem", name=u.label, problem=self._say(u.problem))
        return self.error

    def _needs(self):
        usage = getattr(self.host, "usage", None)
        if usage is None or usage.everything or usage.editing():
            return True, True
        return "nas" in usage.words, "nas.overview" in usage.types or usage.reads(self.id, "list", strict=True)

    async def poll(self):
        now = time.monotonic()
        shown, live = self._needs()
        due = [u for u in self.units if not u.setup and now >= u.retry_at and (live or not u.online or now >= u.slow_at)]
        if not due:
            return
        self._rest_later()
        await asyncio.gather(*(self._read(u, now, shown, live) for u in due))
        await self._tell()
        self._publish()

    def _rest_later(self):
        if self.resting:
            self.resting.cancel()
        self.resting = asyncio.get_running_loop().call_later(IDLE, self._rest)

    def _rest(self):
        self.resting = asyncio.create_task(self._close_all())

    async def _close_all(self):
        await asyncio.gather(*(u.client.close() for u in self.units))
        self.resting = None

    async def _read(self, u, now, shown, live):
        try:
            if now >= u.slow_at:
                slow = await u.client.slow()
                slow["volumes"], slow["disks"] = slow["volumes"][:common.MAX_VOLUMES], slow["disks"][:common.MAX_DISKS]
                u.slow, u.slow_at = slow, now + (SLOW if shown else UNSEEN)
                if slow["uptime"] is not None:
                    boot = round(time.time() - slow["uptime"])
                    # The clocks of the PC and the NAS drift apart by a second or two: the start of the NAS did not move.
                    u.boot = u.boot if u.boot and abs(u.boot - boot) < 90 else boot
            if live:
                u.fast = await u.client.fast() or u.fast
            u.online, u.problem, u.wait, u.misses = True, None, 0, 0
        except common.Problem as e:
            u.misses += 1
            if e.kind in ("off", "server") and u.online and u.misses < 2:
                return
            u.online, u.slow_at = False, 0
            u.problem = f"going_{u.going[0]}" if e.kind == "off" and u.going and now < u.going[1] else e.kind
            u.wait = REFUSED_WAIT if e.kind in REFUSED else min(LAST_WAIT, u.wait * 2 or FIRST_WAIT)
            u.retry_at = now + (FIRST_WAIT if u.problem.startswith("going_") else u.wait)

    def _limit(self, key, default):
        return common.num(self.config.get(key)) or default

    async def _tell(self):
        full, hot = self._limit("full", 90), self._limit("hot", 55)
        told = {t for t in self.told if t[0] in {u.slot for u in self.units}}
        for u in self.units:
            if not u.online or not u.slow:
                continue
            mine = {t[1:] for t in told if t[0] == u.slot}
            u.alerts = common.judge(u.slow, hot, full, mine)
            seen = {(a["kind"], a["name"]) for a in u.alerts if a["kind"] != "own"}
            for a in u.alerts:
                if (a["kind"], a["name"]) in seen - mine and self.config.get("notify", True):
                    self.notify(self.t("nas.name_problem", name=u.label, problem=self._alert(a)), kind="error" if a["level"] == "bad" else "attention", sticky=a["level"] == "bad")
            told = {t for t in told if t[0] != u.slot} | {(u.slot, *k) for k in seen}
        if told != self.told:
            self.told = told
            await self.storage.set("told", sorted(map(list, told)))

    def _alert(self, a):
        return a["text"] if a["kind"] == "own" else self.t(f"nas.alert_{a['kind']}", name=a["name"], n=a.get("n", ""))

    def _publish(self):
        listed, storage = [], {}
        for u in self.units:
            slow = u.slow or {}
            volumes = [v for v in slow.get("volumes", ()) if v["total"]]
            used, total = sum(v["used"] for v in volumes), sum(v["total"] for v in volumes)
            fast = u.fast if u.online else {}
            listed.append({"slot": str(u.slot), "name": u.label, "type": u.kind, "model": slow.get("model") or "", "version": slow.get("version") or "", "base": u.client.base,
                           "online": u.online, "problem": u.problem or "", "ready": bool(u.slow), "health": u.alerts[0]["level"] if u.alerts else "ok",
                           "cpu": fast.get("cpu"), "mem": fast.get("mem"), "temp": common.temperature(fast.get("temp") or slow.get("temp")) if u.online else None,
                           "down": fast.get("down"), "up": fast.get("up"), "boot": u.boot if u.online else None,
                           "used": used, "total": total, "pct": round(used / total * 100, 1) if total else None})
            storage[str(u.slot)] = {"volumes": slow.get("volumes", []), "disks": slow.get("disks", []), "alerts": u.alerts, "apps": slow.get("apps", [])}
        trouble = sum(1 for r in listed if r["ready"] and r["online"] and r["health"] != "ok")
        self.publish({"count": len(listed), "online": sum(r["online"] for r in listed), "trouble": trouble, "ok": trouble == 0, "list": listed})
        self.publish(storage, part="storage")

    def routes(self):
        return [("GET", "units", self._units_route), ("GET", "found", self._found_route)]

    async def _units_route(self, req):
        first = [{"value": "", "label": self.t("nas.every_nas"), "icon": "disk"}] if req.query.get("all") else []
        return web.json_response(first + [{"value": str(u.slot), "label": u.label, "icon": u.kind} for u in self.units])

    async def _found_route(self, req):
        if req["role"] == "view":
            raise web.HTTPForbidden()
        kind, found = req.query.get("type"), {}
        if MDNS and kind in BRANDS:
            try:
                found = await asyncio.wait_for(browse(kind), 6)
            except Exception as e:
                print(f"nas: mDNS unavailable: {e!r}", flush=True)
        return web.json_response([{"value": a, "label": f"{n} ({a})", "icon": kind if kind == "synology" else "disk"} for a, n in sorted(found.items(), key=lambda f: f[1].lower())])

    def _find(self, wanted):
        wanted = str(wanted or "").strip().lower()
        if not wanted:
            return self.units[0] if len(self.units) == 1 else None
        return next((u for u in self.units if wanted in (str(u.slot), u.label.lower())), None)

    @action("power", "nas.restart_or_shut_down", icon="power", fields=[
        field("nas", "nas.nas", kind="remote", url="/p/nas/units", custom=True, help="nas.nas_help"),
        field("what", "nas.what_to_do", kind="select", default="restart", choices=[["restart", "nas.restart"], ["shutdown", "nas.shut_down"]]),
    ])
    async def power(self, nas="", what="restart"):
        u = self._find(nas)
        if not u or what not in ("restart", "shutdown"):
            raise RuntimeError(self.t("nas.pick_a_nas"))
        if u.setup:
            raise RuntimeError(self._say(u.problem))
        if u.problem in REFUSED and time.monotonic() < u.retry_at:
            raise RuntimeError(self._say(u.problem))
        self._rest_later()
        try:
            await u.client.power(what)
        except common.Problem as e:
            if e.kind in REFUSED and e.kind != "rights":
                u.online, u.problem, u.slow_at, u.retry_at = False, e.kind, 0, time.monotonic() + REFUSED_WAIT
                self._publish()
            raise RuntimeError(self._say("no_rights" if e.kind == "rights" else e.kind)) from None
        u.going = what, time.monotonic() + GOING

    def stream_deck(self, w, wide, high):
        state = self.host.state.get("nas") or {}
        units = [r for r in state.get("list") or [] if str(w.get("unit") or "").lower() in ("", r["slot"], r["name"].lower())]
        if not units:
            return keyart.away("disk")
        data = {r["slot"]: (self.host.state.get("nas_storage") or {}).get(r["slot"]) or {} for r in units}
        keys = max(1, wide * high)

        def ring(name, pct, bad, off=False):
            return {"t": "ring", "ratio": keyart.part((pct or 0) / 100), "foot": name, "alert": bad, "off": off, **({"icon": "wifi-off"} if off else {"text": f"{math.floor(pct)} %"} if pct is not None else {"icon": "disk"})}

        if w.get("type") == "nas.disks":
            faces = [keyart.big(f"{d['temp']}°" if d["temp"] is not None else "-", icon="alert" if d["state"] != "ok" else "disk", foot=d["name"])
                     for r in units for d in data[r["slot"]].get("disks") or []]
        elif w.get("type") == "nas.volumes":
            faces = [ring(v["name"], v["pct"], v["state"] in ("failed", "degraded")) for r in units for v in data[r["slot"]].get("volumes") or []]
        else:
            faces = [ring(r["name"], r["pct"], r["health"] == "bad", not r["online"]) for r in units]
            if len(units) == 1 and units[0]["online"]:
                r = units[0]
                faces += [keyart.big(f"{r[k]}{unit}", icon=icon) for k, unit, icon in (("cpu", " %", "cpu"), ("mem", " %", "memory"), ("temp", "°", "thermometer")) if r[k] is not None]
        return {"faces": faces[:keys]} if faces else keyart.away("disk")
