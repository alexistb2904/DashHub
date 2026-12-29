import asyncio
import contextlib
import datetime as dt
import hashlib
import io
import math
import re
import secrets
import sys
import time
from pathlib import Path
from urllib.parse import urlencode, urlparse
from urllib.request import url2pathname

import aiohttp
from aiohttp import web

from dashhub.core import i18n
from dashhub.stream_deck import keyart
from dashhub.toolkit import setup_page
from dashhub.api import Plugin, action, field
from dashhub.platform.xdg import open_url

from .accounts import EVENTS, FETCH, LISTS, MAX_BYTES, Problem, google_token
from .details import NOTES, details, unescape

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None

UTC = dt.timezone.utc
SHOWN = 8
MAX_OCCURRENCES = 2000
FAST = re.compile(r"FREQ=(SECONDLY|MINUTELY)", re.I)  # too many steps from a start years ago: shown once
STAMP = re.compile(r"\nDTSTAMP[^\r\n]*")  # Google writes the time of the download there: no sign of a change
SIGN_IN = "https://accounts.google.com"
SCOPE = "https://www.googleapis.com/auth/calendar.readonly"
MAX_GUESTS = 100
# All that build() and details() read: the rest would only fill the memory.
USED = {"DESCRIPTION", "URL", "ORGANIZER", "ATTENDEE", "X-GOOGLE-CONFERENCE", "X-MICROSOFT-SKYPETEAMSMEETINGURL", "UID", "SUMMARY", "LOCATION", "STATUS", "TRANSP", "DTSTART", "DTEND", "DURATION", "RECURRENCE-ID", "RRULE", "RDATE", "EXDATE"}

# The Windows names Outlook and Exchange put in TZID, for the most common zones.
WINDOWS = {
    "Romance Standard Time": "Europe/Paris", "W. Europe Standard Time": "Europe/Berlin",
    "Central Europe Standard Time": "Europe/Budapest", "Central European Standard Time": "Europe/Warsaw",
    "GMT Standard Time": "Europe/London", "Greenwich Standard Time": "Atlantic/Reykjavik",
    "E. Europe Standard Time": "Europe/Chisinau", "FLE Standard Time": "Europe/Kiev", "GTB Standard Time": "Europe/Bucharest",
    "Russian Standard Time": "Europe/Moscow", "Turkey Standard Time": "Europe/Istanbul", "Israel Standard Time": "Asia/Jerusalem",
    "Egypt Standard Time": "Africa/Cairo", "South Africa Standard Time": "Africa/Johannesburg", "Morocco Standard Time": "Africa/Casablanca",
    "W. Central Africa Standard Time": "Africa/Lagos", "Arabian Standard Time": "Asia/Dubai", "Arab Standard Time": "Asia/Riyadh",
    "India Standard Time": "Asia/Kolkata", "SE Asia Standard Time": "Asia/Bangkok", "China Standard Time": "Asia/Shanghai",
    "Singapore Standard Time": "Asia/Singapore", "Taipei Standard Time": "Asia/Taipei", "Tokyo Standard Time": "Asia/Tokyo",
    "Korea Standard Time": "Asia/Seoul", "AUS Eastern Standard Time": "Australia/Sydney", "E. Australia Standard Time": "Australia/Brisbane",
    "Cen. Australia Standard Time": "Australia/Adelaide", "W. Australia Standard Time": "Australia/Perth",
    "New Zealand Standard Time": "Pacific/Auckland", "Eastern Standard Time": "America/New_York", "Central Standard Time": "America/Chicago",
    "Mountain Standard Time": "America/Denver", "US Mountain Standard Time": "America/Phoenix", "Pacific Standard Time": "America/Los_Angeles",
    "Alaskan Standard Time": "America/Anchorage", "Hawaiian Standard Time": "Pacific/Honolulu", "Atlantic Standard Time": "America/Halifax",
    "Newfoundland Standard Time": "America/St_Johns", "Canada Central Standard Time": "America/Regina",
    "Central Standard Time (Mexico)": "America/Mexico_City", "SA Pacific Standard Time": "America/Bogota",
    "E. South America Standard Time": "America/Sao_Paulo", "Argentina Standard Time": "America/Argentina/Buenos_Aires",
    "UTC": "UTC", "Coordinated Universal Time": "UTC",
}


def unfold(text):
    """Content lines of an ICS file, with the folded continuation lines joined back."""
    out = []
    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if line[:1] in (" ", "\t") and out:
            out[-1] += line[1:]
        elif line:
            out.append(line)
    return out


def split_line(line):
    """NAME;PARAM=a;PARAM="b:c":value -> ("NAME", {"PARAM": "a", ...}, "value")."""
    quoted, cut, parts, start = False, None, [], 0
    for i, ch in enumerate(line):
        if ch == '"':
            quoted = not quoted
        elif not quoted and ch == ";":
            parts.append(line[start:i])
            start = i + 1
        elif not quoted and ch == ":":
            cut = i
            break
    if cut is None:
        return None
    parts.append(line[start:cut])
    params = {}
    for p in parts[1:]:
        key, _, value = p.partition("=")
        params[key.upper()] = value.strip('"')
    return parts[0].upper(), params, line[cut + 1:]


def parse(text):
    """The VEVENTs (as {NAME: [(params, value)]}), the calendar's name and its VTIMEZONE blocks."""
    events, zones, name, stack, current, zone_lines = [], [], "", [], None, None
    for line in unfold(text):
        parsed = split_line(line)
        if not parsed:
            continue
        key, params, value = parsed
        if key == "BEGIN":
            stack.append(value.upper())
            if stack == ["VCALENDAR", "VEVENT"] or stack == ["VEVENT"]:
                current = {}
            elif value.upper() == "VTIMEZONE":
                zone_lines = []
                continue
        elif key == "END":
            kind = stack.pop() if stack else ""
            if kind == "VEVENT" and current is not None and not any(s == "VEVENT" for s in stack):
                events.append(current)
                current = None
            if kind == "VTIMEZONE" and zone_lines is not None:
                block = ["BEGIN:VTIMEZONE", *zone_lines, "END:VTIMEZONE"]
                if block not in zones:  # an account answers with one calendar per event, each with its own copy
                    zones.append(block)
                zone_lines = None
                continue
        elif current is not None and stack and stack[-1] == "VEVENT" and key in USED:
            held = current.setdefault(key, [])
            if key != "ATTENDEE" or len(held) < MAX_GUESTS:
                held.append((params, value[:NOTES] if key == "DESCRIPTION" else value))
        elif key == "X-WR-CALNAME" and stack == ["VCALENDAR"]:
            name = unescape(value).strip()
        if zone_lines is not None:
            zone_lines.append(line)
    return {"events": events, "name": name, "zones": zones}


class Zones:
    def __init__(self, blocks, local):
        self.blocks, self.local, self.cache, self._ical = blocks, local, {}, None

    def get(self, tzid):
        if tzid not in self.cache:
            self.cache[tzid] = self._find(tzid)
        return self.cache[tzid]

    def _find(self, tzid):
        name = tzid.strip().strip('"')
        if name.upper() in ("UTC", "GMT", "Z", "ETC/UTC"):
            return UTC
        tail = name.strip("/").split("/")
        for n in range(len(tail)):  # "/mozilla.org/20070129_1/Europe/Berlin" ends with an IANA name
            found = iana("/".join(tail[n:]))
            if found:
                return found
        if name in WINDOWS:
            found = iana(WINDOWS[name])
            if found:
                return found
        if self.blocks:
            try:
                if self._ical is None:
                    from dateutil import tz

                    self._ical = tz.tzical(io.StringIO("\n".join("\n".join(b) for b in self.blocks)))
                found = self._ical.get(name)
                if found:
                    return found
            except Exception:
                self.blocks = []
        return self.local


def iana(name):
    if not name or not re.fullmatch(r"[A-Za-z0-9_+\-]+(/[A-Za-z0-9_+\-]+)*", name):
        return None
    if ZoneInfo is not None:
        try:
            return ZoneInfo(name)
        except Exception:
            pass
    try:  # Windows without the tzdata package: dateutil ships its own copy of the database
        from dateutil.zoneinfo import get_zonefile_instance
        return get_zonefile_instance().get(name)
    except Exception:
        return None


def when(params, value, zones):
    value = value.strip()
    if params.get("VALUE", "").upper() == "DATE" or re.fullmatch(r"\d{8}", value):
        return dt.datetime.strptime(value[:8], "%Y%m%d").date()
    stamp = dt.datetime.strptime(value[:15], "%Y%m%dT%H%M%S")
    if value.endswith("Z"):
        return stamp.replace(tzinfo=UTC)
    if params.get("TZID"):
        return stamp.replace(tzinfo=zones.get(params["TZID"]))
    return stamp.replace(tzinfo=zones.local)


def duration(value):
    m = re.fullmatch(r"([+-])?P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", value.strip())
    if not m:
        return None
    sign, w, d, h, mi, s = m.groups()
    total = dt.timedelta(weeks=int(w or 0), days=int(d or 0), hours=int(h or 0), minutes=int(mi or 0), seconds=int(s or 0))
    return -total if sign == "-" else total


def first(props, key):
    return props[key][0] if props.get(key) else (None, None)


def values(props, key, zones):
    out = []
    for params, value in props.get(key, []):
        if params.get("VALUE", "").upper() == "PERIOD":
            continue
        for part in value.split(","):
            try:
                out.append(when(params, part, zones))
            except ValueError:
                pass
    return out


def stamp_of(moment, local):
    """Seconds since the epoch: an all-day date starts at local midnight."""
    if isinstance(moment, dt.datetime):
        return int(moment.timestamp())
    return int(dt.datetime.combine(moment, dt.time()).replace(tzinfo=local).timestamp())


def key_of(moment, local):
    return moment.isoformat() if not isinstance(moment, dt.datetime) else str(stamp_of(moment, local))


def build(raw, zones):
    params, value = first(raw, "DTSTART")
    if value is None:
        return None
    try:
        start = when(params, value, zones)
    except ValueError:
        return None
    all_day = not isinstance(start, dt.datetime)
    end = None
    params, value = first(raw, "DTEND")
    if value:
        try:
            end = when(params, value, zones)
        except ValueError:
            end = None
        if end is not None and isinstance(end, dt.datetime) == all_day:
            end = None
    if end is None:
        _, value = first(raw, "DURATION")
        span = duration(value) if value else None
        if span is not None:
            end = start + (dt.timedelta(days=span.days) if all_day else span)
    if end is None or end < start:
        end = start + dt.timedelta(days=1) if all_day else start
    if all_day and end <= start:
        end = start + dt.timedelta(days=1)
    rid_params, rid = first(raw, "RECURRENCE-ID")
    try:
        rid = when(rid_params, rid, zones) if rid else None
    except ValueError:
        rid = None
    text = lambda key: unescape(first(raw, key)[1] or "").strip()  # noqa: E731
    return {
        "raw": raw, "uid": text("UID"), "title": text("SUMMARY"), "location": text("LOCATION"),
        "cancelled": text("STATUS").upper() == "CANCELLED", "transparent": text("TRANSP").upper() == "TRANSPARENT",
        "start": start, "end": end, "all_day": all_day, "rid": rid,
        "rrule": first(raw, "RRULE")[1], "rdate": values(raw, "RDATE", zones), "exdate": values(raw, "EXDATE", zones),
    }


def _until(rule, zone, all_day):
    """RRULE with UNTIL written in the same terms as the naive start it is expanded from."""
    parts = []
    for part in rule.strip().strip(";").split(";"):
        key, _, value = part.partition("=")
        if key.upper() == "UNTIL":
            value = value.strip()
            try:
                if value.endswith("Z"):
                    moment = dt.datetime.strptime(value[:15], "%Y%m%dT%H%M%S").replace(tzinfo=UTC).astimezone(zone)
                    value = moment.strftime("%Y%m%d") + ("T235959" if all_day else moment.strftime("T%H%M%S"))
                elif len(value) == 8:
                    value += "T235959"
                else:
                    value = value[:15]
            except ValueError:
                continue
        if part:
            parts.append(f"{key}={value}")
    return ";".join(parts)


def occurrences(ev, lo, hi, local):
    start = ev["start"]
    if not ev["rrule"] and not ev["rdate"]:
        return [start]
    all_day = ev["all_day"]
    zone = local if all_day else start.tzinfo
    naive = dt.datetime.combine(start, dt.time()) if all_day else start.replace(tzinfo=None)
    span = (ev["end"] - ev["start"]) if all_day else dt.timedelta(seconds=stamp_of(ev["end"], local) - stamp_of(start, local))
    lo_w = lo.astimezone(zone).replace(tzinfo=None) - span - dt.timedelta(days=1)
    hi_w = hi.astimezone(zone).replace(tzinfo=None) + dt.timedelta(days=1)
    found = []
    if ev["rrule"] and not FAST.search(ev["rrule"]):
        try:
            from dateutil.rrule import rrulestr

            rule = rrulestr(_until(ev["rrule"], zone, all_day), dtstart=naive)
            for n, occ in enumerate(rule.xafter(lo_w, inc=True)):
                if occ > hi_w or n > MAX_OCCURRENCES:
                    break
                found.append(occ)
        except Exception:
            found.append(naive)
    else:
        found.append(naive)
    for extra in ev["rdate"]:
        if isinstance(extra, dt.datetime) and not all_day:
            found.append(extra.astimezone(zone).replace(tzinfo=None))
        elif not isinstance(extra, dt.datetime):
            found.append(dt.datetime.combine(extra, naive.time()))
    skip_days = {x for x in ev["exdate"] if not isinstance(x, dt.datetime)}
    skip = {int(x.timestamp()) for x in ev["exdate"] if isinstance(x, dt.datetime)}
    out = []
    for occ in sorted(set(found)):
        if all_day:
            moment = occ.date()
            if moment in skip_days or stamp_of(moment, local) in skip:
                continue
        else:
            moment = occ.replace(tzinfo=zone)
            if int(moment.timestamp()) in skip or moment.date() in skip_days:
                continue
        out.append(moment)
    return out


def expand(calendars, lo, hi, local, hide_all_day=False, raws=None):
    """Every occurrence of every event of `calendars` that overlaps [lo, hi), sorted.
    `calendars` is a list of (meta, parsed) where meta holds the calendar's name and key.
    `raws` receives the lines of each one, under its id."""
    out = []
    lo_ts, hi_ts = int(lo.timestamp()), int(hi.timestamp())
    for meta, parsed in calendars:
        zones = Zones(parsed["zones"], local)
        events = [e for e in (build(raw, zones) for raw in parsed["events"]) if e]
        moved = {(e["uid"], key_of(e["rid"], local)) for e in events if e["rid"] is not None}
        for ev in events:
            if ev["cancelled"] or (hide_all_day and ev["all_day"]):
                continue
            if ev["rid"] is not None:
                starts = [ev["start"]]
            else:
                starts = [s for s in occurrences(ev, lo, hi, local) if (ev["uid"], key_of(s, local)) not in moved]
            for s in starts:
                if ev["all_day"]:
                    end = s + (ev["end"] - ev["start"])
                    a, b = stamp_of(s, local), stamp_of(end, local)
                else:
                    a = stamp_of(s, local)
                    b = a + stamp_of(ev["end"], local) - stamp_of(ev["start"], local)
                if max(b, a + 1) <= lo_ts or a >= hi_ts:
                    continue
                ident = hashlib.sha1(f"{meta['key']}|{ev['uid']}|{a}".encode()).hexdigest()[:12]
                if raws is not None:
                    raws[ident] = ev["raw"]
                begins = dt.datetime.fromtimestamp(a, local)
                out.append({
                    "id": ident, "title": ev["title"], "start": a, "end": b, "all_day": ev["all_day"],
                    "day": (s if ev["all_day"] else begins.date()).isoformat(),
                    "days": (end - s).days if ev["all_day"] else None,
                    "location": ev["location"], "calendar": meta["name"] or parsed["name"], "calendar_id": meta["key"],
                    "offset": int(begins.utcoffset().total_seconds()), "free": ev["transparent"],
                })
    out.sort(key=lambda e: (e["start"] if not e["all_day"] else e["start"] - 1, not e["all_day"], e["title"]))
    return out


def address(text):
    text = text.strip()
    if text.lower().startswith("webcal://"):
        return "https://" + text[9:]
    if text.lower().startswith("webcals://"):
        return "https://" + text[10:]
    return text


def is_address(text):
    low = text.strip().lower()
    return low.startswith(("http://", "https://", "webcal://", "webcals://", "file://")) or low.endswith(".ics") or "\\" in low or low.startswith(("/", "~"))


def sources(lines):
    """Calendars from the settings list: "address", "Name | address" or {"name", "url"}."""
    out = []
    for line in lines or []:
        if isinstance(line, dict):
            if not (line.get("url") or "").strip():
                continue
            line = f"{line.get('name') or ''} | {line['url']}"
        parts = [p.strip() for p in str(line).split("|")]
        parts = [p for p in parts if p] if len(parts) > 1 else parts
        if not parts or not parts[0]:
            continue
        if len(parts) == 1:
            name, where = "", parts[0]
        else:
            if is_address(parts[0]) and not is_address(parts[1]):
                parts[0], parts[1] = parts[1], parts[0]
            name, where = parts[0], parts[1]
        where = address(where)
        out.append({"key": hashlib.sha1(where.encode()).hexdigest()[:16], "name": name, "address": where})
    return out


def is_file(src):
    return "account" not in src and not src["address"].lower().startswith(("http://", "https://"))


def clamp(value, lo, hi, default):
    try:
        return max(lo, min(hi, int(value)))
    except (TypeError, ValueError):
        return default


class Calendar(Plugin):
    id = "calendar"
    keywords = ["Google Calendar", "Outlook", "iCloud", "Apple Calendar", "Notion", "Nextcloud", "CalDAV"]
    private_storage = True
    scope = "network"
    name = "calendar.name"
    description = "calendar.description"
    icon = "calendar"
    setup_help = "calendar.setup_help"
    # Checked every minute, with no screen too, so "calendar.now" drives automations and the banner
    # before an event reaches the notification list. The calendars are downloaded every `refresh` minutes only.
    interval = 60
    always = True

    settings = [
        field("connect", "calendar.connect", kind="link", url="/p/calendar/setup", quick=True, setup=True, help="calendar.connect_help"),
        field("calendars", "calendar.calendars", kind="entries", default=[], quick=True, required=True, help="calendar.rows_help",
              choices=[["name", "calendar.entry_name"], ["url", "calendar.link"]]),
        field("days", "calendar.days_ahead", kind="number", default=7, quick=True, min=1, max=31),
        field("hide_all_day", "calendar.hide_all_day", kind="bool", default=False, quick=True),
        field("notify", "calendar.notify_before", kind="number", default=10, min=0, max=120, help="calendar.notify_before_help"),
        field("refresh", "calendar.refresh_minutes", kind="number", default=15, min=5, max=1440, advanced=True,
              help="calendar.refresh_help"),
    ]

    calendar_field = field("calendar", "calendar.calendars", kind="remote", url="/p/calendar/calendars")
    widgets = [
        dict(type="calendar.agenda", may=["calendar.open_link"], label="calendar.agenda", icon="list", w=4, h=4, fields=[
            calendar_field, field("expand", "calendar.open_the_agenda_on_tap", kind="bool", default=True),
            field("location", "calendar.show_the_location", kind="bool", default=True),
        ]),
        dict(type="calendar.next", may=["calendar.open_link"], label="calendar.next_up", icon="clock", w=4, h=2, fields=[
            calendar_field, field("expand", "calendar.open_the_details_on_tap", kind="bool", default=True),
        ]),
        dict(type="calendar.current", may=["calendar.open_link"], label="calendar.current_event", icon="info", w=6, h=5, fields=[
            calendar_field, field("expand", "calendar.open_the_details_on_tap", kind="bool", default=True),
        ]),
        dict(type="calendar.month", may=["calendar.open_link"], label="calendar.month", icon="calendar", w=4, h=4, fields=[
            calendar_field, field("expand", "calendar.open_the_agenda_on_tap", kind="bool", default=True),
        ]),
    ]

    stream_deck_support = {"calendar.agenda": "simple", "calendar.next": "simple", "calendar.current": "simple", "calendar.month": "simple"}

    clock = staticmethod(time.time)
    accounts = ()

    async def start(self):
        from dateutil import tz

        self.zone = getattr(self, "zone", None) or tz.tzlocal()
        self.parsed = {}
        self.digests = {}
        self.problems = {}
        self.offline = set()
        self.fetched = 0.0
        self.expanded = None
        self.occ, self.raws, self.read = [], {}, 0
        self.timer = None
        self.upcoming = []
        self.notified = await self.storage.get("notified", {})
        self.accounts = await self.storage.get("accounts", [])
        self.google = await self.storage.get("google_client", ["", ""])
        self.pending, self.said = {}, ("", "")
        kept = {self._upload(a["id"]) for a in self.accounts}
        self._erase(*(path for path in self.data_dir.glob("calendar-upload-*.ics") if path not in kept))

    async def stop(self):
        if self.timer:
            self.timer.cancel()

    async def configure(self):
        self.fetched = 0.0
        self.expanded = None

    def routes(self):
        return [("GET", "calendars", self._calendars_route), ("GET", "event", self._event_route), ("GET", "setup", self.setup_get), ("POST", "setup", self.setup_post),
                ("GET", "login", self.login), ("GET", "callback", self.callback)]

    def missing_settings(self):
        return [] if self.accounts else super().missing_settings()

    def remote(self):
        # Google sends the browser back to this very machine, which a DashHub Server's editor never runs on.
        return bool(getattr(self.host, "hub", None))

    def on_mac(self):
        return sys.platform == "darwin" and not self.remote()

    def _url(self, name):
        return f"http://127.0.0.1:{self.host.settings['port']}/p/calendar/{name}"

    def _sources(self):
        out = sources(self.config.get("calendars"))
        for a in self.accounts:
            for c in a["calendars"]:
                if c["on"]:
                    src = {"key": self._key(a, c), "name": c["name"], "address": ""}
                    out.append({**src, "address": str(self._upload(a["id"]))} if a["kind"] == "file" else {**src, "account": a, "calendar": c})
        return out

    @staticmethod
    def _key(account, calendar):
        return hashlib.sha1(f"{account['id']}|{calendar['id']}".encode()).hexdigest()[:16]

    def _upload(self, ident):
        return self.data_dir / f"calendar-upload-{ident}.ics"

    def trouble(self, account):
        return [self.problems[k] for k in (self._key(account, c) for c in account["calendars"]) if k in self.problems]

    async def _pull(self, src):
        _, _, _, lo, hi = self._window(self.clock())
        lo, hi = (lo - dt.timedelta(days=1)).astimezone(UTC), (hi + dt.timedelta(days=31)).astimezone(UTC)
        try:
            return await EVENTS[src["account"]["kind"]](self.http, src["account"], src["calendar"], lo, hi)
        except Problem as e:
            raise RuntimeError(self.t(e.key, **e.values)) from None

    async def _keep(self):
        await self.storage.set("accounts", self.accounts)
        await self.configure()
        self.refresh()
        self.host.publish("manifest", {})

    async def _connect(self, account, renewed=None):
        """Asks the account for its calendars, then adds it, or renews the one it already is with the ticks it had."""
        account["owner"], account["name"], found = await LISTS[account["kind"]](self.http, account)
        if not found:
            raise Problem("calendar.no_server")
        if renewed and not any(a is renewed for a in self.accounts):
            return  # removed, or signed in again, while it answered
        old = next((a for a in self.accounts if (a["kind"], a["owner"]) == (account["kind"], account["owner"])), None)
        ticked = {c["id"]: c["on"] for c in old["calendars"]} if old else {}
        account["id"] = old["id"] if old else secrets.token_hex(6)
        account["calendars"] = [{**c, "on": ticked.get(c["id"], c["on"])} for c in found]
        self.accounts = [account if a is old else a for a in self.accounts] if old else [*self.accounts, account]
        await self._keep()
        self._erase(*(self._cache({"key": self._key(account, {"id": i})}) for i in ticked.keys() - {c["id"] for c in found}))

    async def _add_file(self, upload):
        data = await asyncio.to_thread(upload.file.read) if isinstance(upload, web.FileField) else b""
        text = data.decode("utf-8-sig", errors="replace")
        if "BEGIN:VCALENDAR" not in text[:2000].upper():
            raise Problem("calendar.not_ics")
        ident = secrets.token_hex(6)
        name = (await asyncio.to_thread(parse, text))["name"] or Path(upload.filename).stem or "ICS"
        await asyncio.to_thread(self._upload(ident).write_bytes, data)
        self.accounts = [*self.accounts, {"id": ident, "kind": "file", "owner": ident, "name": name, "calendars": [{"id": "file", "name": name, "on": True}]}]
        await self._keep()

    async def _remove(self, account):
        self.accounts = [a for a in self.accounts if a is not account]
        await self._keep()
        self._erase(self._upload(account["id"]), *(self._cache({"key": self._key(account, c)}) for c in account["calendars"]))

    @staticmethod
    def _erase(*paths):
        for path in paths:
            with contextlib.suppress(OSError):  # Windows refuses while a download writes it: _fetch and start() erase it then
                path.unlink(missing_ok=True)

    @staticmethod
    def _owner(req):
        if req.get("role") != "admin":
            raise web.HTTPForbidden()

    async def setup_get(self, req):
        self._owner(req)
        from .setup import SCRIPT, STYLE, main

        body = main(self)
        # Saving the client goes on to Google's sign-in, and a browser holds the pages a form leads to against its policy.
        return setup_page.response(body if req.query.get("part") else setup_page.document(self.t("calendar.connect"), body, SCRIPT, STYLE), SIGN_IN)

    async def setup_post(self, req):
        self._owner(req)
        if req.headers.get("Sec-Fetch-Site", "same-origin") != "same-origin":
            raise web.HTTPForbidden()
        try:
            form = await req.clone(client_max_size=MAX_BYTES).post()
        except web.HTTPRequestEntityTooLarge:
            self.said = "file", self.t("calendar.too_large")
            raise web.HTTPSeeOther("/p/calendar/setup") from None
        text = lambda key: str(form.get(key) or "").strip()[:2000]  # noqa: E731
        do, account = text("do"), next((a for a in self.accounts if a["id"] == text("account")), None)
        self.said = "", ""
        try:
            if do == "client":
                self.google = [text("client_id"), text("client_secret") or self.google[1]]
                await self.storage.set("google_client", self.google)
                raise web.HTTPSeeOther("/p/calendar/login")
            if do == "caldav":
                server = text("server")
                await self._connect({"kind": do, "server": (server if "://" in server else f"https://{server}").rstrip("/"),
                                     "user": text("user"), "password": text("password")})
            elif do == "notion":
                await self._connect({"kind": do, "token": text("token")})
            elif do == "mac" and self.on_mac():
                await self._connect({"kind": do})
            elif do == "file":
                await self._add_file(form.get("file"))
            elif account and do == "refresh":
                do = account["kind"]
                await self._connect(dict(account), account)
            elif account and do == "remove":
                await self._remove(account)
            elif account and do == "tick":
                ticked = form.getall("calendar", [])
                for c in account["calendars"]:
                    c["on"] = c["id"] in ticked
                await self._keep()
        except Problem as e:
            self.said = do, self.t(e.key, **e.values)
        raise web.HTTPSeeOther("/p/calendar/setup")

    async def login(self, req):
        self._owner(req)
        if self.remote() or not all(self.google):
            raise web.HTTPSeeOther("/p/calendar/setup")
        (verifier, challenge), state = setup_page.pkce(), secrets.token_urlsafe(16)
        self.pending = {state: verifier}
        raise web.HTTPFound(f"{SIGN_IN}/o/oauth2/v2/auth?" + urlencode({
            "client_id": self.google[0], "redirect_uri": self._url("callback"), "response_type": "code", "scope": SCOPE, "state": state,
            "code_challenge": challenge, "code_challenge_method": "S256", "access_type": "offline", "prompt": "consent select_account",
        }))

    async def callback(self, req):
        self._owner(req)
        verifier, problem = self.pending.pop(req.query.get("state", ""), None), None
        if verifier is None or not req.query.get("code"):
            problem = Problem("calendar.sign_in_expired" if verifier is None else "calendar.sign_in_canceled")
        else:
            account = {"kind": "google", "client": self.google[0], "secret": self.google[1]}
            try:
                data = await google_token(self.http, account, grant_type="authorization_code", code=req.query["code"], code_verifier=verifier,
                                          redirect_uri=self._url("callback"))
                if SCOPE not in str(data.get("scope") or SCOPE).split():
                    raise Problem("calendar.google_scope")
                await self._connect(account)
            except Problem as e:
                problem = e
        self.said = ("google", self.t(problem.key, **problem.values)) if problem else ("", "")
        raise web.HTTPSeeOther("/p/calendar/setup")

    async def _calendars_route(self, _):
        out = [{"value": "", "label": self.t("calendar.calendars")}]
        out.extend({"value": s["key"], "label": s["name"] or
                    self.parsed.get(s["key"], {}).get("name") or self.t("calendar.calendar_n", n=i + 1)}
                   for i, s in enumerate(self._sources()))
        return web.json_response(out)

    async def _event_route(self, req):
        raw = self.raws.get(req.query.get("id", ""))
        if raw is None:
            raise web.HTTPNotFound()
        return web.json_response({} if req.get("see", req.get("role")) == "view" else details(raw), headers={"Cache-Control": "no-store"})

    @action("open_link", "calendar.open_the_link", icon="external", hidden=True, fields=[field("id", "calendar.event")])
    async def open_link(self, id=""):
        link = details(self.raws.get(str(id)) or {})["link"]
        if not link:
            raise ValueError(self.t("calendar.no_link"))
        await asyncio.to_thread(open_url, link)

    def status(self):
        if not self._sources():
            return "warn", self.t("calendar.add_a_calendar")
        if self.problems:
            text = " ".join(self.problems.values())
            return ("error", text) if any(self.trouble(a) for a in self.accounts) else ("error", text, "calendars")
        return ("error", self.t("calendar.error", error=self.error)) if self.error else None

    def redact(self, key, value):
        # View-only screens get the agenda without the places.
        strip = lambda e: {**e, "location": ""} if isinstance(e, dict) else e  # noqa: E731
        if key == "calendar_events" and isinstance(value, list):
            return [strip(e) for e in value]
        if key == "calendar" and isinstance(value, dict):
            return {**value, "events": [strip(e) for e in value.get("events") or []],
                    "next": strip(value.get("next")), "current": strip(value.get("current"))}
        return value

    async def _read(self, src):
        where = src["address"]
        if "account" in src:
            return await self._pull(src)
        if is_file(src):
            path = Path(url2pathname(urlparse(where).path) if where.lower().startswith("file://") else where).expanduser()
            try:
                data = await asyncio.to_thread(path.read_bytes)
            except OSError:
                raise RuntimeError(self.t("calendar.file_not_found"))
        else:
            try:
                async with self.http.get(where, timeout=FETCH, headers={"Accept": "text/calendar"}) as r:
                    if r.status in (401, 403, 404, 410):
                        raise RuntimeError(self.t("calendar.address_refused", code=r.status))
                    if r.status >= 400:
                        raise RuntimeError(self.t("calendar.server_error", code=r.status))
                    chunks, size = [], 0
                    async for chunk in r.content.iter_chunked(65536):
                        size += len(chunk)
                        if size > MAX_BYTES:
                            raise RuntimeError(self.t("calendar.too_large"))
                        chunks.append(chunk)
                    data = b"".join(chunks)
            except (aiohttp.ClientError, asyncio.TimeoutError):
                raise RuntimeError(self.t("calendar.unreachable"))
        text = data.decode("utf-8-sig", errors="replace")
        if "BEGIN:VCALENDAR" not in text[:2000].upper():
            raise RuntimeError(self.t("calendar.not_a_calendar"))
        return text

    def _cache(self, src):
        return self.data_dir / f"calendar-{src['key']}.ics"

    async def _load(self, src, text, save):
        digest = await asyncio.to_thread(lambda: hashlib.sha1(STAMP.sub("", text).encode()).hexdigest())
        if self.digests.get(src["key"]) == digest:
            return False
        self.parsed[src["key"]] = await asyncio.to_thread(parse, text)
        self.digests[src["key"]] = digest
        if save and not is_file(src):
            await asyncio.to_thread(self._cache(src).write_text, text, "utf-8")
        return True

    async def _fetch(self, srcs, due):
        changed = False

        async def one(src):
            nonlocal changed
            label = src["name"] or self.t("calendar.calendar_n", n=srcs.index(src) + 1)
            try:
                text = await self._read(src)
                # Not `changed |= await`: it would forget the change another calendar found meanwhile.
                if await self._load(src, text, save=True):
                    changed = True
                self.problems.pop(src["key"], None)
                self.offline.discard(src["key"])
            except Exception as e:
                saved = self._cache(src)
                if src["key"] not in self.parsed and not is_file(src) and saved.exists():
                    if await self._load(src, await asyncio.to_thread(saved.read_text, "utf-8"), save=False):
                        changed = True
                shown = src["key"] in self.parsed and not is_file(src)
                if shown:
                    self.offline.add(src["key"])
                self.problems[src["key"]] = self.t("calendar.failed_kept" if shown else "calendar.failed",
                                                   name=label, error=str(e) or type(e).__name__)

        await asyncio.gather(*(one(s) for s in due))
        now = {s["key"] for s in self._sources()}
        self._erase(*(self._cache(s) for s in srcs if "account" in s and s["key"] not in now))
        keys = {s["key"] for s in srcs}
        self.offline &= keys
        for old in [k for k in self.parsed if k not in keys]:
            del self.parsed[old]
            self.digests.pop(old, None)
            changed = True
        for old in [k for k in self.problems if k not in keys]:
            del self.problems[old]
        return changed

    def _window(self, now):
        days = clamp(self.config.get("days"), 1, 31, 7)
        today = dt.datetime.fromtimestamp(now, self.zone).date()
        midnight = lambda d: dt.datetime.combine(d, dt.time()).replace(tzinfo=self.zone)  # noqa: E731
        first_of_month = today.replace(day=1)
        next_month = (first_of_month + dt.timedelta(days=32)).replace(day=1)
        end = today + dt.timedelta(days=days)
        return today, midnight(today), midnight(end), midnight(min(today, first_of_month)), midnight(max(end, next_month))

    async def poll(self):
        now = self.clock()
        srcs = self._sources()
        if not srcs:
            self.parsed.clear()
            self.digests.clear()
            self.problems.clear()
            self.raws = {}
            self.publish([], part="events")
            return {"configured": False, "events": [], "next": None, "current": None, "now": False, "today_count": 0,
                    "minutes_to_next": None, "count": 0, "calendars": [], "month": {}, "today": None}
        refresh = clamp(self.config.get("refresh"), 5, 1440, 15) * 60
        changed = False
        if self.problems:
            refresh = min(refresh, 300)
        # The Mac keeps its calendars in sync itself, and reading them there costs nothing.
        due = [s for s in srcs if s.get("account", {}).get("kind") == "mac"]
        if not self.fetched or now - self.fetched >= refresh:
            self.fetched, due = now, srcs
        if due:
            changed = await self._fetch(srcs, due)
        today, lo, hi, month_lo, month_hi = self._window(now)
        hide = bool(self.config.get("hide_all_day"))
        stamp = (today, hide, tuple((s["key"], s["name"]) for s in srcs), int(hi.timestamp()))
        if changed or stamp != self.expanded:
            cals = [(s, self.parsed[s["key"]]) for s in srcs if s["key"] in self.parsed]
            raws = {}
            self.occ = await asyncio.to_thread(expand, cals, month_lo, month_hi, self.zone, hide, raws)
            self.raws, self.read = raws, int(now)
            self.expanded = stamp
        state = self._state(now, today, lo, hi, srcs)
        if self._notify(self.upcoming, now):
            await self.storage.set("notified", self.notified)
        return state

    def _state(self, now, today, lo, hi, srcs):
        lo_ts, hi_ts = int(lo.timestamp()), int(hi.timestamp())
        inside = [e for e in self.occ if e["start"] < hi_ts and (e["end"] > now or e["start"] == e["end"] >= now)]
        events = [{**e, "now": e["start"] <= now < e["end"]} for e in inside]
        timed = [e for e in events if not e["all_day"]]
        upcoming = [e for e in timed if e["start"] > now]
        ongoing = [e for e in timed if e["now"] and not e["free"]]
        nxt = upcoming[0] if upcoming else None
        month, months, today_counts = {}, {}, {}
        today_iso = today.isoformat()
        for e in self.occ:
            month[e["day"]] = month.get(e["day"], 0) + 1
            days = months.setdefault(e["calendar_id"], {})
            days[e["day"]] = days.get(e["day"], 0) + 1
            if e["day"] == today_iso or (e["all_day"] and e["start"] <= now < e["end"]):
                today_counts[e["calendar_id"]] = today_counts.get(e["calendar_id"], 0) + 1
        self.publish(events, part="events")
        self._arm(now, timed)
        self.upcoming = upcoming
        return {
            "configured": True,
            "events": events[:SHOWN],
            "next": nxt,
            "current": ongoing[-1] if ongoing else None,
            "now": bool(ongoing),
            "today_count": sum(today_counts.values()),
            "minutes_to_next": math.ceil((nxt["start"] - now) / 60) if nxt else None,
            "count": len(events),
            "days": (hi.date() - lo.date()).days,
            "today": today_iso,
            "offset": int(dt.datetime.fromtimestamp(now, self.zone).utcoffset().total_seconds()),
            "month": month,
            "months": months, "today_counts": today_counts,
            "updated": int(self.fetched),
            "details": self.read,
            "offline": bool(self.offline),
            "problem": " ".join(self.problems.values()),
            "calendars": [{"name": s["name"] or self.parsed.get(s["key"], {}).get("name") or self.t("calendar.calendar_n", n=i + 1),
                           "ok": s["key"] not in self.problems} for i, s in enumerate(srcs)],
        }

    def stream_deck(self, w, wide, high):
        c, keys, now = self.host.state.get("calendar") or {}, wide * high, self.clock()
        if not c.get("configured"):
            return keyart.away("calendar")
        today = dt.date.fromisoformat(c["today"])
        if w.get("type") == "calendar.month":
            month = (c.get("months") or {}).get(w["calendar"]) if w.get("calendar") else c.get("month")
            days = [today + dt.timedelta(days=i) for i in range(keys)]
            return {"faces": [keyart.big(str(d.day), foot="•" * min((month or {}).get(d.isoformat(), 0), 3) or " ", fill="on" if d == today else None) for d in days]}
        events = [e for e in self.host.state.get("calendar_events") or c.get("events") or [] if not w.get("calendar") or e["calendar_id"] == w["calendar"]]

        def at(ts, e, hour=False):
            moment = dt.datetime.fromtimestamp(ts, dt.timezone(dt.timedelta(seconds=e.get("offset") or 0)))
            return i18n.hour_minute(moment.hour, moment.minute) if hour or moment.date() == today else f"{moment.day}/{moment.month:02}"

        if w.get("type") == "calendar.agenda":
            return {"faces": [{"t": "words", "text": e["title"] or "…", "fill": "on" if e["now"] else None,
                               "top": self.t("calendar.now") if e["now"] and not e["all_day"] else self.t("calendar.all_day") if e["all_day"] else at(e["start"], e)}
                              for e in events[:keys]]} if events else keyart.away("calendar")
        timed = [e for e in events if not e["all_day"]]
        cur = next((e for e in reversed(timed) if e["start"] <= now < e["end"] and not e["free"]), None) if w.get("calendar") else c.get("current")
        nxt = next((e for e in timed if e["start"] > now), None) if w.get("calendar") else c.get("next")
        e = cur or nxt
        if not e:
            return keyart.away("calendar")
        left = (e["end"] if cur else e["start"]) - now
        when = keyart.fmt(left, "minutes") if cur or e["day"] == c["today"] else at(e["start"], e)
        if keys == 1:
            return {"faces": [{"t": "words", "text": e["title"] or "…", "top": when, "fill": "on" if cur else None}]}
        head = keyart.big(when, self.t("calendar.now") if cur else at(e["start"], e, hour=True), fill="on" if cur else None,
                          **({"bar": keyart.part((now - e["start"]) / (e["end"] - e["start"]))} if cur and e["end"] > e["start"] else {}))
        then = [{"t": "words", "text": nxt["title"] or "…", "top": at(nxt["start"], nxt), "off": True}] if cur and nxt else []
        return {"faces": [head, {"t": "words", "text": e["title"] or "…"}] + then}

    def _notify(self, upcoming, now):
        lead = clamp(self.config.get("notify"), 0, 120, 10) * 60
        if not lead:
            return False
        fresh = False
        for e in upcoming:
            if e["start"] - lead > now:
                break
            if e["id"] in self.notified:
                continue
            self.notified[e["id"]] = e["start"]
            fresh = True
            minutes = max(1, math.ceil((e["start"] - now) / 60))
            body = self.t("calendar.starts_in_n_min", n=minutes)
            if e["location"]:
                body = self.t("calendar.body_with_location", body=body, location=e["location"])
            self.notify(e["title"] or self.t("calendar.untitled"), body, open={"event": e["id"]})
        if fresh:
            self.notified = {k: v for k, v in self.notified.items() if v > now - 86400}
        return fresh

    def _arm(self, now, timed):
        lead = clamp(self.config.get("notify"), 0, 120, 10) * 60
        moments = [m for e in timed for m in (e["start"], e["end"], e["start"] - lead if lead else 0) if m > now]
        if self.timer:
            self.timer.cancel()
            self.timer = None
        if moments and min(moments) - now < self.interval:
            self.timer = asyncio.get_running_loop().call_later(min(moments) - now + 0.5, self.refresh)
