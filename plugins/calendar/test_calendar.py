import asyncio
import datetime as dt
import importlib.util
import json
import os
import sys
import tempfile
from pathlib import Path
from zoneinfo import ZoneInfo

import aiohttp
from aiohttp import web

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "server"))
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
spec = importlib.util.spec_from_file_location("calendar_plugin", HERE / "plugin.py")
cal = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cal)

PARIS = ZoneInfo("Europe/Paris")
SECRET = "private-abc123/basic.ics"


def utc(*args):
    return int(dt.datetime(*args, tzinfo=dt.timezone.utc).timestamp())


def ics(*events, head=""):
    return "\r\n".join(["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//DashHub test//EN", *head.split("\n"), *events,
                        "END:VCALENDAR", ""]).replace("\r\n\r\n", "\r\n")


def event(*lines):
    return "\r\n".join(["BEGIN:VEVENT", *lines, "END:VEVENT"])


WORK = ics(
    # Weekly on Monday and Wednesday, with Wednesday 9 December removed and Monday 7 December moved to 11:00.
    event("UID:sync@test", "DTSTART;TZID=Europe/Paris:20261102T100000", "DTEND;TZID=Europe/Paris:20261102T103000",
          "RRULE:FREQ=WEEKLY;BYDAY=MO,WE;UNTIL=20261231T225959Z", "EXDATE;TZID=Europe/Paris:20261209T100000",
          "SUMMARY:Team sync", "LOCATION:Room 4\\, 2nd floor",
          "BEGIN:VALARM", "TRIGGER:-PT10M", "ACTION:DISPLAY", "DESCRIPTION:not an event", "END:VALARM"),
    event("UID:sync@test", "RECURRENCE-ID;TZID=Europe/Paris:20261207T100000", "DTSTART;TZID=Europe/Paris:20261207T110000",
          "DTEND;TZID=Europe/Paris:20261207T113000", "SUMMARY:Team sync (moved)",
          "LOCATION:Room 4\\, 2nd floor"),
    # Daily stand-up, ten times, the one of 8 December cancelled by an override.
    event("UID:standup@test", "DTSTART;TZID=Europe/Paris:20261201T090000", "DURATION:PT15M", "RRULE:FREQ=DAILY;COUNT=10",
          "SUMMARY:Stand-up"),
    event("UID:standup@test", "RECURRENCE-ID;TZID=Europe/Paris:20261208T090000", "DTSTART;TZID=Europe/Paris:20261208T090000",
          "DURATION:PT15M", "SUMMARY:Stand-up", "STATUS:CANCELLED"),
    event("UID:lunch@test", "DTSTART;TZID=Europe/Paris:20261208T120000", "DTEND;TZID=Europe/Paris:20261208T130000",
          "SUMMARY:Lunch", "STATUS:CANCELLED"),
    event("UID:holiday@test", "DTSTART;VALUE=DATE:20261208", "DTEND;VALUE=DATE:20261210", "SUMMARY:Holiday"),
    event("UID:ny@test", "DTSTART;TZID=America/New_York:20261208T090000", "DURATION:PT1H", "SUMMARY:Call with New York"),
    event("UID:win@test", 'DTSTART;TZID="Romance Standard Time":20261210T140000',
          'DTEND;TZID="Romance Standard Time":20261210T150000', "SUMMARY:Outlook meeting"),
    event("UID:custom@test", "DTSTART;TZID=Customized Time Zone:20261211T090000",
          "DTEND;TZID=Customized Time Zone:20261211T100000", "SUMMARY:Custom zone"),
    event("UID:early@test", "DTSTART:20261207T073000Z", "DTEND:20261207T083000Z", "SUMMARY:Early call"),
    event("UID:dinner@test", "DTSTART:20261211T180000", "DTEND:20261211T190000",
          "SUMMARY:Dinner\\, drinks and a very long ti", " tle that was folded"),
    event("UID:past@test", "DTSTART:20261206T100000Z", "DTEND:20261206T110000Z", "SUMMARY:Yesterday"),
    event("UID:later@test", "DTSTART:20261230T100000Z", "DTEND:20261230T110000Z", "SUMMARY:Later this month"),
    head="X-WR-CALNAME:Work\nBEGIN:VTIMEZONE\nTZID:Customized Time Zone\nBEGIN:STANDARD\nDTSTART:16010101T030000\n"
         "TZOFFSETFROM:+0200\nTZOFFSETTO:+0100\nRRULE:FREQ=YEARLY;BYDAY=-1SU;BYMONTH=10\nEND:STANDARD\nBEGIN:DAYLIGHT\n"
         "DTSTART:16010101T020000\nTZOFFSETFROM:+0100\nTZOFFSETTO:+0200\nRRULE:FREQ=YEARLY;BYDAY=-1SU;BYMONTH=3\n"
         "END:DAYLIGHT\nEND:VTIMEZONE",
)
FAMILY = ics(event("UID:bday@test", "DTSTART;VALUE=DATE:19901212", "RRULE:FREQ=YEARLY", "SUMMARY:Birthday"))
LOCAL = ics(event("UID:file@test", "DTSTART;TZID=Europe/Paris:20261209T200000", "DTEND;TZID=Europe/Paris:20261209T210000",
                  "SUMMARY:From a file"))


class Server:
    def __init__(self):
        self.hits = 0

    async def serve(self):
        async def work(req):
            self.hits += 1
            return web.Response(text=WORK, content_type="text/calendar")

        async def family(req):
            return web.Response(body=FAMILY.encode("utf-8"), content_type="text/calendar")

        app = web.Application()
        app.router.add_get(f"/{SECRET}", work)
        app.router.add_get("/family.ics", family)
        app.router.add_get("/page.ics", lambda r: web.Response(text="<html>sign in</html>", content_type="text/html"))
        self.runner = web.AppRunner(app)
        await self.runner.setup()
        site = web.TCPSite(self.runner, "127.0.0.1", 0)
        await site.start()
        return site._server.sockets[0].getsockname()[1]


class Host:
    def __init__(self):
        self.state, self.data, self.http, self.banners = {}, Path(os.environ["DASHHUB_DATA"]), aiohttp.ClientSession(), []
        self.plugins = {}

    def set_state(self, key, value):
        self.state[key] = value

    def kick(self, *_):
        pass

    def notify(self, app, title, body="", sticky=False, **kw):
        self.banners.append((title, body, kw))


class Clock:
    def __init__(self, at):
        self.at = at

    def __call__(self):
        return self.at


def sources():
    found = cal.sources(["webcal://p01-caldav.icloud.com/published/2/xyz", "Work | https://x/a.ics",
                         "https://x/b.ics | Gym", "Home | /tmp/home.ics", " ", ""])
    assert [s["address"] for s in found] == ["https://p01-caldav.icloud.com/published/2/xyz", "https://x/a.ics",
                                             "https://x/b.ics", "/tmp/home.ics"]
    assert [s["name"] for s in found] == ["", "Work", "Gym", "Home"]
    assert found[0]["key"] != found[1]["key"] and set(found[0]) == {"key", "name", "address"}
    assert cal.duration("PT1H30M") == dt.timedelta(minutes=90) and cal.duration("-P1W") == -dt.timedelta(weeks=1)
    zones = cal.Zones(cal.parse(WORK)["zones"], dt.timezone.utc)  # local time is UTC here, so no zone can fall back on Paris
    winter, summer = dt.datetime(2026, 12, 10, 12), dt.datetime(2026, 7, 10, 12)
    for name in ("Customized Time Zone", "Romance Standard Time", "/mozilla.org/20070129_1/Europe/Paris"):
        found = zones.get(name)
        assert found is not dt.timezone.utc and found.utcoffset(winter) == dt.timedelta(hours=1), name
        assert found.utcoffset(summer) == dt.timedelta(hours=2), name
    assert zones.get("Nowhere Standard Time") is dt.timezone.utc
    summer_start = ics(event("UID:dst@test", "DTSTART;TZID=Europe/Paris:20261019T100000", "DURATION:PT1H",
                             "RRULE:FREQ=WEEKLY;UNTIL=20261207T090000Z"))
    lo = dt.datetime(2026, 12, 1, tzinfo=PARIS)
    out = cal.expand([({"key": "k", "name": ""}, cal.parse(summer_start))], lo, lo + dt.timedelta(days=14), PARIS)
    assert [e["start"] for e in out] == [utc(2026, 12, 7, 9)], out  # still 10:00 in Paris after the clocks changed; UNTIL included
    real, cal.ZoneInfo = cal.ZoneInfo, None  # Windows without the tzdata package
    assert cal.iana("America/New_York").utcoffset(winter) == dt.timedelta(hours=-5)
    cal.ZoneInfo = real
    assert cal.split_line('DTSTART;TZID="A:B;C":20261210T140000') == ("DTSTART", {"TZID": "A:B;C"}, "20261210T140000")
    assert [set(e) for e in cal.parse(ics(event("UID:n@test", "DESCRIPTION:Long notes", "SUMMARY:Short")))["events"]] == [{"UID", "SUMMARY"}]


async def main():
    server = Server()
    port = await server.serve()
    folder = Path(tempfile.mkdtemp())
    (folder / "home.ics").write_text(LOCAL, encoding="utf-8")
    host = Host()
    clock = Clock(utc(2026, 12, 7, 7, 45))

    def plugin():
        p = cal.Calendar(host, HERE)
        p.clock, p.zone = clock, PARIS
        host.plugins["calendar"] = p
        return p

    p = plugin()
    p.config = {"calendars": [], "days": 7, "notify": 10, "refresh": 15, "hide_all_day": False}
    await p.start()
    assert "secret address" in p.status()[1] and (await p.poll())["configured"] is False

    work = f"http://127.0.0.1:{port}/{SECRET}"
    p.config["calendars"] = [work, f"Family | http://127.0.0.1:{port}/family.ics", f"Home | {folder / 'home.ics'}"]
    await p.configure()
    state = await p.poll()
    assert p.status() is None, p.status()
    events = host.state["calendar_events"]
    titles = [e["title"] for e in events]
    assert titles == ["Early call", "Stand-up", "Team sync (moved)", "Holiday", "Call with New York", "Stand-up",
                      "From a file", "Stand-up", "Outlook meeting", "Custom zone", "Dinner, drinks and a very long title that was folded",
                      "Birthday"], titles
    at = {e["title"]: e for e in events}
    assert at["Team sync (moved)"]["start"] == utc(2026, 12, 7, 10) and at["Team sync (moved)"]["calendar"] == "Work"
    assert not any(e["title"] == "Team sync" for e in events)
    assert [e["start"] for e in events if e["title"] == "Stand-up"] == [utc(2026, 12, 7, 8), utc(2026, 12, 9, 8), utc(2026, 12, 10, 8)]
    holiday = at["Holiday"]
    assert holiday["all_day"] and holiday["days"] == 2 and holiday["day"] == "2026-12-08"
    assert holiday["start"] == utc(2026, 12, 7, 23) and holiday["end"] == utc(2026, 12, 9, 23)
    assert at["Call with New York"]["start"] == utc(2026, 12, 8, 14) and at["Call with New York"]["end"] == utc(2026, 12, 8, 15)
    assert at["Outlook meeting"]["start"] == utc(2026, 12, 10, 13) and at["Outlook meeting"]["offset"] == 3600
    assert at["Custom zone"]["start"] == utc(2026, 12, 11, 8)
    assert at["Dinner, drinks and a very long title that was folded"]["start"] == utc(2026, 12, 11, 17)
    assert at["Birthday"]["calendar"] == "Family" and at["Birthday"]["day"] == "2026-12-12"
    assert at["From a file"]["calendar"] == "Home"

    assert state["now"] is True and state["current"]["title"] == "Early call"
    assert state["next"]["title"] == "Stand-up" and state["minutes_to_next"] == 15
    assert state["today_count"] == 3 and state["count"] == 12 and len(state["events"]) == cal.SHOWN
    assert state["today"] == "2026-12-07" and state["offset"] == 3600 and state["offline"] is False
    assert state["month"]["2026-12-30"] == 2 and state["month"]["2026-12-07"] == 3 and "2026-12-06" in state["month"]
    assert [c["name"] for c in state["calendars"]] == ["Work", "Family", "Home"]
    shown = json.dumps(host.state)
    assert SECRET not in shown and "127.0.0.1" not in shown and str(folder) not in shown
    assert "Room 4, 2nd floor" not in json.dumps(p.redact("calendar_events", events))
    assert host.banners == []

    clock.at = utc(2026, 12, 7, 7, 52)
    await p.poll()
    await p.poll()
    assert [(b[0], b[1]) for b in host.banners] == [("Stand-up", "Starts in 8 min")], host.banners
    assert server.hits == 1
    assert host.banners[0][2]["open"] == {"plugin": "calendar", "params": {"agenda": True}}
    clock.at = utc(2026, 12, 7, 9, 55)
    state = await p.poll()
    assert host.banners[-1][:2] == ("Team sync (moved)", "Starts in 5 min · Room 4, 2nd floor"), host.banners[-1]
    assert state["now"] is False and state["minutes_to_next"] == 5 and server.hits == 2
    src, at = cal.sources([work])[0], lambda time: WORK.replace("BEGIN:VEVENT", f"BEGIN:VEVENT\r\nDTSTAMP:20261207T{time}Z")
    loaded = [await p._load(src, text, False) for text in (at("095500"), at("101000"), at("101000").replace("Team", "Crew"))]
    assert loaded == [True, False, True], "a new DTSTAMP alone is not a change, a new title is"

    p.config["hide_all_day"] = True
    await p.configure()
    await p.poll()
    assert not any(e["all_day"] for e in host.state["calendar_events"]) and server.hits == 3

    await server.runner.cleanup()
    again = plugin()
    again.config = {**p.config, "hide_all_day": False}
    await again.start()
    state = await again.poll()
    assert state["offline"] is True and "Holiday" in [e["title"] for e in host.state["calendar_events"]]
    assert "Calendar 1" in again.status()[1] and "last copy" in again.status()[1] and SECRET not in again.status()[1]
    assert len(host.banners) == 2

    again.config["calendars"] = [f"Broken | http://127.0.0.1:{port}/missing.ics"]
    await again.configure()
    await again.poll()
    assert again.status()[1].startswith("Broken:"), again.status()[1]

    home, alone = f"Home | {folder / 'home.ics'}", plugin()
    await alone.start()
    for rows, count in (([home], 1), ([], 0), ([home], 1)):
        alone.config = {"calendars": rows}
        await alone.configure()
        assert (await alone.poll())["count"] == count, "the only calendar comes back when it is added again"

    async def load(src, text, save):
        await asyncio.sleep(0.05 if src["name"] == "Moved" else 0.1)
        return src["name"] == "Moved"

    alone._load = load
    assert await alone._fetch(cal.sources([f"Moved | {folder / 'home.ics'}", home])), "a calendar with no change does not hide the change of another"
    await host.http.close()


sources()
entries = cal.sources([{"name": "Work", "url": "webcal://x/a.ics"}, {"name": "", "url": "https://x/b.ics"}, {"name": "Empty", "url": ""}, "Home | https://x/c.ics"])
assert [(e["name"], e["address"]) for e in entries] == [("Work", "https://x/a.ics"), ("", "https://x/b.ics"), ("Home", "https://x/c.ics")], entries
asyncio.run(main())
print("calendar: ok")
