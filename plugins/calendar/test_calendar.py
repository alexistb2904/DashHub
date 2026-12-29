import asyncio
import base64
import datetime as dt
import importlib.util
import json
import os
import sys
import tempfile
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from zoneinfo import ZoneInfo

import aiohttp
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
spec = importlib.util.spec_from_file_location("calendar_plugin", HERE / "plugin.py", submodule_search_locations=[str(HERE)])
cal = sys.modules["calendar_plugin"] = importlib.util.module_from_spec(spec)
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
        self.plugins, self.settings = {}, {"port": 47615}

    def set_state(self, key, value):
        self.state[key] = value

    def kick(self, *_):
        pass

    publish = kick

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
    assert [set(e) for e in cal.parse(ics(event("UID:n@test", "X-APPLE-STRUCTURED-LOCATION:geo", "SUMMARY:Short")))["events"]] == [{"UID", "SUMMARY"}]


def about():
    def of(*lines):
        return cal.details(cal.parse(ics(event("UID:d@test", "DTSTART:20261208T100000Z", *lines)))["events"][0])

    assert of() == {"notes": "", "link": "", "call": False, "organizer": "", "guests": [], "more": 0}
    d = of("DESCRIPTION:<p>Bring the <b>plans</b> &amp\\; tea</p><br><a href=\"https://us02web.zoom.us/j/123?pwd=a&amp\\;b=1\">Call</a>", "URL:https://example.com/e",
           'ORGANIZER;CN="Doe, Ana":mailto:ana@example.com', "ATTENDEE;PARTSTAT=ACCEPTED;CN=Bo:mailto:bo@example.com", "ATTENDEE;PARTSTAT=DECLINED:mailto:cy@example.com",
           "ATTENDEE;CUTYPE=ROOM;CN=Room 4:mailto:room@example.com")
    assert d["notes"] == "Bring the plans & tea\n\nCall" and d["call"] and d["link"] == "https://us02web.zoom.us/j/123?pwd=a&b=1", d
    assert d["organizer"] == "Doe, Ana" and d["guests"] == [{"name": "Bo", "state": "yes"}, {"name": "cy@example.com", "state": "no"}], d
    wave = "-::~:~::~:~:~::~:~::-"
    d = of(f"DESCRIPTION:Agenda 1 < 2\\n\\n{wave}\\nJoin with Google Meet: https://meet.google.com/abc-defg-hij\\n{wave}")
    assert d["notes"] == "Agenda 1 < 2" and d["link"] == "https://meet.google.com/abc-defg-hij" and d["call"], d
    assert of("URL:javascript:alert(1)")["link"] == "" and of("X-GOOGLE-CONFERENCE:file:///etc/passwd")["link"] == ""
    assert of("URL:https://example.com/e")["link"] == "https://example.com/e" and not of("URL:https://example.com/e")["call"]
    many = of(*(f"ATTENDEE;CN=G{i}:mailto:g{i}@example.com" for i in range(200)))
    assert len(many["guests"]) == 30 and many["more"] == cal.MAX_GUESTS - 30
    acc = sys.modules["calendar_plugin.accounts"]
    line = acc.vevent("u", "T", "2026-12-08", None, notes="a\nEND:VEVENT", link="https://x/\nATTENDEE:evil", organizer='A"\nB', guests=[("C;D:E", "ACCEPTED"), ("", "")])
    raw = cal.parse(ics(line))["events"]
    assert len(raw) == 1 and cal.details(raw[0])["guests"] == [{"name": "C;D:E", "state": "yes"}] and cal.details(raw[0])["organizer"] == "A B", raw


async def mac():
    acc, host, clock = sys.modules["calendar_plugin.accounts"], Host(), Clock(utc(2026, 12, 8, 7))
    host.data = Path(tempfile.mkdtemp()).resolve()
    kit = acc.eventkit
    kept, panes = (kit.ask, kit.lists, kit.events, acc.permissions.open_pane), []
    title, allowed, reads = "Mac call", False, []

    def events(calendar, lo, hi):
        if not allowed:
            raise PermissionError
        reads.append(calendar)
        return [{"uid": "m1", "title": title, "start": "2026-12-08T09:00:00+00:00", "end": "2026-12-08T10:00:00+00:00", "location": "", "free": False,
                 "notes": "Bring tea", "link": "", "organizer": "", "guests": [("Bo", "ACCEPTED")]}]

    kit.ask, kit.events, acc.permissions.open_pane = lambda kind: allowed, events, panes.append
    kit.lists = lambda kind: [{"id": "home", "name": "Home", "on": True}, {"id": "days", "name": "Birthdays", "on": False}]
    p = cal.Calendar(host, HERE)
    p.clock, p.zone, p.config = clock, PARIS, {"calendars": [], "days": 1, "refresh": 15}
    await p.start()
    try:
        try:
            await p._connect({"kind": "mac"})
            raise AssertionError("connected without a yes")
        except acc.Problem as e:
            assert e.key == "calendar.mac_denied" and panes == ["calendars"]
        allowed = True
        await p._connect({"kind": "mac"})
        await p.poll()
        first = host.state["calendar_events"][0]
        assert reads == ["home"] and first["title"] == "Mac call", "only the ticked calendars are read"

        class Req(dict):
            query = {"id": first["id"]}

        seen = json.loads((await p._event_route(Req(role="control"))).text)
        assert seen["notes"] == "Bring tea" and seen["guests"] == [{"name": "Bo", "state": "yes"}]
        assert json.loads((await p._event_route(Req(role="view"))).text) == {}, "a view-only screen gets no details"
        assert "Bring tea" not in json.dumps(host.state), "the details only travel when asked for"
        try:
            await p.open_link(first["id"])
            raise AssertionError("opened nothing")
        except ValueError:
            pass
        title, before = "Moved", (await p.poll())["details"]
        clock.at += 60
        assert (await p.poll())["details"] > before, "an open event asks for its details again"
        assert host.state["calendar_events"][0]["title"] == "Moved", "the Mac is read every minute"
        p.accounts[0]["calendars"][0]["on"] = False
        await p.configure()
        assert (await p.poll())["configured"] is False and not p.raws
        p.accounts[0]["calendars"][0]["on"], allowed = True, False
        await p.configure()
        await p.poll()
        assert "System Settings" in p.status()[1]
    finally:
        kit.ask, kit.lists, kit.events, acc.permissions.open_pane = kept
        await host.http.close()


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
    assert "Connect an account" in p.status()[1] and p.missing_settings() == ["calendars"] and (await p.poll())["configured"] is False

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
    assert host.banners[0][2]["open"] == {"plugin": "calendar", "params": {"event": host.state["calendar_events"][1]["id"]}}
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
    assert await alone._fetch(*[cal.sources([f"Moved | {folder / 'home.ics'}", home])] * 2), "a calendar with no change does not hide the change of another"
    await host.http.close()


def dav(*responses):
    return web.Response(status=207, content_type="application/xml", text='<?xml version="1.0"?><multistatus xmlns="DAV:" xmlns:C="urn:ietf:params:xml:ns:caldav">'
                        + "".join(f"<response><href>{href}</href><propstat><prop>{prop}</prop></propstat></response>" for href, prop in responses) + "</multistatus>")


class Cloud:
    """Google, a CalDAV server and Notion, with one event each on 8 December."""
    def __init__(self):
        self.revoked, self.api_off, self.asked = False, False, []

    def app(self):
        app = web.Application()
        app.router.add_post("/token", self.token)
        app.router.add_get("/google/users/me/calendarList", self.lists)
        app.router.add_get("/google/calendars/{id}/events", self.events)
        app.router.add_route("*", "/dav{path:.*}", self.dav)
        app.router.add_route("*", "/.well-known/caldav", self.moved)
        app.router.add_route("*", "/notion/{path:.*}", self.notion)
        return app

    async def token(self, req):
        form = await req.post()
        if form["client_id"] != "cid" or self.revoked:
            return web.json_response({"error": "invalid_grant" if self.revoked else "invalid_client"}, status=400 if self.revoked else 401)
        assert form["grant_type"] == "refresh_token" or form["code_verifier"]
        return web.json_response({"access_token": "ya29-access", "expires_in": 1, **({"refresh_token": "1//refresh-token"} if form.get("code") else {})})

    async def lists(self, req):
        assert req.headers["Authorization"] == "Bearer ya29-access"
        if self.api_off:
            return web.json_response({"error": {"status": "PERMISSION_DENIED", "details": [{"reason": "SERVICE_DISABLED"}]}}, status=403)
        return web.json_response({"items": [{"id": "ana@example.com", "summary": "Ana", "primary": True, "selected": True},
                                            {"id": "fr#holiday@group.v.calendar.google.com", "summary": "Holidays"}]})

    async def events(self, req):
        self.asked.append(req.match_info["id"])
        assert req.query["timeMin"].endswith("Z") and req.query["singleEvents"] == "true"
        if req.query.get("pageToken"):
            return web.json_response({"items": [{"id": "g2", "summary": "Trip, with\nAna", "start": {"date": "2026-12-08"}, "end": {"date": "2026-12-10"}}]})
        slot = {"start": {"dateTime": "2026-12-08T10:00:00+01:00"}, "end": {"dateTime": "2026-12-08T11:00:00+01:00"}}
        return web.json_response({"nextPageToken": "p2", "items": [
            {"id": "g1", "summary": "Google call", "location": "Room 4", **slot}, {"id": "g3", "summary": "Gone", "status": "cancelled"},
            {"id": "g4", "summary": "Declined", "attendees": [{"self": True, "responseStatus": "declined"}], **slot},
            {"id": "g5", "summary": "Home", "eventType": "workingLocation", **slot}]})

    async def moved(self, req):
        raise web.HTTPMovedPermanently("/dav/")

    async def dav(self, req):
        if req.headers.get("Authorization") != "Basic " + base64.b64encode("ana:äpp-pass".encode()).decode():
            raise web.HTTPForbidden()
        path, body = req.match_info["path"], await req.text()
        if req.method == "PROPFIND" and path == "/":
            return dav(("/dav/", "<current-user-principal><href>/dav/me/</href></current-user-principal>"))
        if req.method == "PROPFIND" and path == "/me/":
            return dav(("/dav/me/", "<C:calendar-home-set><href>/dav/me/calendars/</href></C:calendar-home-set>"))
        if req.method == "PROPFIND" and path == "/me/calendars/":
            row = lambda kind: f'<displayname>{kind}</displayname><resourcetype><collection/><C:calendar/></resourcetype><C:supported-calendar-component-set><C:comp name="{kind}"/></C:supported-calendar-component-set>'  # noqa: E731
            return dav(("/dav/me/calendars/", "<resourcetype><collection/></resourcetype>"), ("/dav/me/calendars/home/", row("VEVENT")), ("/dav/me/calendars/tasks/", row("VTODO")))
        if req.method == "REPORT" and path == "/me/calendars/home/" and "time-range" in body:
            item = lambda title, *more: "<C:calendar-data>" + ics(event(f"UID:{title}@dav", f"SUMMARY:{title}", "DTSTART;TZID=Europe/Paris:20261201T120000", "DURATION:PT1H", *more)) + "</C:calendar-data>"  # noqa: E731
            return dav(("/dav/me/calendars/home/1.ics", item("Yoga &amp; tea", "RRULE:FREQ=WEEKLY")), ("/dav/me/calendars/home/2.ics", item("Swim", "RRULE:FREQ=WEEKLY")))
        raise web.HTTPNotFound()

    async def notion(self, req):
        if req.headers["Authorization"] != "Bearer ntn_token":
            raise web.HTTPUnauthorized()
        dates = {"Name": {"id": "title", "type": "title"}, "Due": {"id": "%3Adue", "type": "date"}, "Done": {"id": "done", "type": "date"}}
        path = req.match_info["path"]
        if path == "users/me":
            return web.json_response({"id": "bot-id", "bot": {"workspace_name": "Studio"}})
        if path == "search":
            return web.json_response({"has_more": False, "results": [{"id": "ds1", "title": [{"plain_text": "Tasks"}], "properties": dates},
                                                                     {"id": "ds2", "title": [], "properties": {"Name": dates["Name"]}}]})
        if path == "data_sources/ds1":
            return web.json_response({"id": "ds1", "properties": dates})
        asked = await req.json()
        assert path == "data_sources/ds1/query" and asked["filter"]["and"][0]["property"] == "Due"
        page = lambda n, start, end: {"id": f"page{n}", "properties": {"Name": {"type": "title", "title": [{"plain_text": f"Task {n}"}]}, "Due": {"id": "%3Adue", "type": "date", "date": {"start": start, "end": end}}}}  # noqa: E731
        if asked.get("start_cursor"):
            return web.json_response({"has_more": False, "results": [page(2, "2026-12-08T09:00:00.000+01:00", None)]})
        return web.json_response({"has_more": True, "next_cursor": "c2", "results": [page(1, "2026-12-08", "2026-12-09")]})


async def accounts():
    acc, cloud, host = sys.modules["calendar_plugin.accounts"], Cloud(), Host()
    host.data = Path(tempfile.mkdtemp()).resolve()
    role = "admin"

    @web.middleware
    async def door(req, handler):
        req["role"] = role
        return await handler(req)

    p = cal.Calendar(host, HERE)
    p.clock, p.zone, p.config = Clock(utc(2026, 12, 8, 7)), PARIS, {"calendars": [], "days": 1, "refresh": 15}
    await p.start()
    app = web.Application(middlewares=[door], client_max_size=2_000_000)
    for method, name, handler in p.routes():
        app.router.add_route(method, f"/p/calendar/{name}", handler)
    async with TestServer(cloud.app()) as fake, TestClient(TestServer(app)) as client:
        base = str(fake.make_url("")).rstrip("/")
        acc.GOOGLE, acc.GOOGLE_TOKEN, acc.NOTION = f"{base}/google", f"{base}/token", f"{base}/notion"

        async def send(**form):
            async with client.post("/p/calendar/setup", data=form, allow_redirects=False) as r:
                return r.headers.get("Location"), r.status

        async def page():
            async with client.get("/p/calendar/setup") as r:
                return await r.text()

        async def titles():
            await p.poll()
            return [e["title"] for e in host.state["calendar_events"]]

        for role in ("view", "control", None):
            assert (await client.get("/p/calendar/setup")).status == 403 and (await send(do="notion", token="ntn_token"))[1] == 403
        role = "admin"
        assert (await client.post("/p/calendar/setup", data={"do": "file"}, headers={"Sec-Fetch-Site": "cross-site"})).status == 403

        await send(do="caldav", server=base, user="ana", password="nope")
        assert "only takes an app-specific password" in await page() and not p.accounts
        await send(do="caldav", server=base, user="ana", password="äpp-pass")
        assert [(a["name"], [c["name"] for c in a["calendars"]]) for a in p.accounts] == [("ana", ["VEVENT"])], p.said
        assert await titles() == ["Swim", "Yoga & tea"] and p.status() is None and p.missing_settings() == []

        await send(do="notion", token="wrong")
        assert "refused the token" in await page()
        await send(do="notion", token="ntn_token")
        notion = p.accounts[1]
        assert [(c["name"], c["on"]) for c in notion["calendars"]] == [("Tasks · Due", False), ("Tasks · Done", False)]
        await send(do="tick", account=notion["id"], calendar="ds1|%3Adue")
        assert await titles() == ["Task 1", "Task 2", "Swim", "Yoga & tea"]
        assert next(e for e in host.state["calendar_events"] if e["title"] == "Task 1")["days"] == 2, "Notion counts the last day in"
        await send(do="refresh", account=notion["id"])
        assert len(p.accounts) == 2 and [c["on"] for c in p.accounts[1]["calendars"]] == [True, False], "a refresh keeps the ticks"

        async def sign_in(**query):
            async with client.get("/p/calendar/login", allow_redirects=False) as r:
                sent = parse_qs(urlsplit(r.headers["Location"]).query)
            assert sent["redirect_uri"] == ["http://127.0.0.1:47615/p/calendar/callback"] and sent["scope"] == [cal.SCOPE]
            await client.get("/p/calendar/callback", params={"state": sent["state"][0], **query}, allow_redirects=False)

        assert await send(do="client", client_id="cid", client_secret="shh-secret") == ("/p/calendar/login", 303)
        await client.get("/p/calendar/callback", params={"state": "forged", "code": "c"}, allow_redirects=False)
        assert "expired" in p.said[1] and len(p.accounts) == 2
        await sign_in(error="access_denied")
        assert "canceled" in p.said[1]
        cloud.api_off = True
        await sign_in(code="c0")
        assert "Google Calendar API is off" in p.said[1] and len(p.accounts) == 2
        cloud.api_off = False
        await sign_in(code="c1")
        await sign_in(code="c2")
        assert [a["name"] for a in p.accounts] == ["ana", "Studio", "ana@example.com"], "signing in twice keeps one account"
        google = p.accounts[2]
        assert await titles() == ["Task 1", "Trip, with\nAna", "Task 2", "Google call", "Swim", "Yoga & tea"]
        await send(do="tick", account=google["id"], calendar="fr#holiday@group.v.calendar.google.com")
        await p.poll()
        assert cloud.asked[-1] == "fr#holiday@group.v.calendar.google.com"

        upload = aiohttp.FormData({"do": "file"})
        upload.add_field("file", LOCAL.encode() + b" " * 3_000_000, filename="Club.ics", content_type="text/calendar")
        assert (await client.post("/p/calendar/setup", data=upload, allow_redirects=False)).status == 303
        assert p.accounts[3]["name"] == "Club" and len(list(p.data_dir.glob("calendar-upload-*.ics"))) == 1, p.said
        bad = aiohttp.FormData({"do": "file"})
        bad.add_field("file", b"<html>", filename="page.html")
        await client.post("/p/calendar/setup", data=bad, allow_redirects=False)
        assert "ICS calendar" in p.said[1] and len(p.accounts) == 4

        cloud.revoked = True
        await p.configure()
        kept = await titles()
        assert "Google call" in kept and "sign-in has ended" in p.status()[1] and len(p.status()) == 2
        text = await page()
        assert "sign-in has ended" in text and "ana@example.com" in text
        for hidden in ("äpp-pass", "ntn_token", "shh-secret", "1//refresh-token", "ya29-access"):
            assert hidden not in text and hidden not in json.dumps(host.state, ensure_ascii=False), hidden

        slow, lists = asyncio.Event(), acc.LISTS["notion"]

        async def late(http, account):
            await slow.wait()
            return await lists(http, account)

        acc.LISTS["notion"] = late
        waiting = asyncio.create_task(send(do="refresh", account=notion["id"]))
        await asyncio.sleep(0.3)
        await send(do="remove", account=notion["id"])
        slow.set()
        await waiting
        assert [a["name"] for a in p.accounts] == ["ana", "ana@example.com", "Club"], "a removed account does not come back with a late answer"
        acc.LISTS["notion"] = lists
        await send(do="notion", token="ntn_token")
        await send(do="tick", account=p.accounts[-1]["id"], calendar="ds1|%3Adue")
        slow, events = asyncio.Event(), acc.EVENTS["notion"]

        async def later(*args):
            await slow.wait()
            return await events(*args)

        acc.EVENTS["notion"] = later
        polling = asyncio.create_task(p.poll())
        await asyncio.sleep(0.3)
        gone = p._cache({"key": p._key(p.accounts[-1], {"id": "ds1|%3Adue"})})
        await send(do="remove", account=p.accounts[-1]["id"])
        slow.set()
        await polling
        assert not gone.exists(), "a download under way does not leave the copy of a removed calendar"
        assert p.offline
        await send(do="remove", account=google["id"])
        assert (await p.poll())["offline"] is False, "the failing account is gone, so nothing is offline"

        again = cal.Calendar(host, HERE)
        await again.start()
        assert [a["name"] for a in again.accounts] == ["ana", "Club"], "accounts survive a restart"
        for a in list(p.accounts):
            await send(do="remove", account=a["id"])
        assert not p.accounts and not list(p.data_dir.glob("calendar-*")) and (await p.poll())["configured"] is False
    await host.http.close()


sources()
entries = cal.sources([{"name": "Work", "url": "webcal://x/a.ics"}, {"name": "", "url": "https://x/b.ics"}, {"name": "Empty", "url": ""}, "Home | https://x/c.ics"])
assert [(e["name"], e["address"]) for e in entries] == [("Work", "https://x/a.ics"), ("", "https://x/b.ics"), ("Home", "https://x/c.ics")], entries
about()
asyncio.run(mac())
asyncio.run(main())
asyncio.run(accounts())
print("calendar: ok")
