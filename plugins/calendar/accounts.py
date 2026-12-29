import asyncio
import base64
import datetime as dt
import json
import platform
import re
import time
import xml.etree.ElementTree as ET
from urllib.parse import quote, unquote, urljoin

import aiohttp

from dashhub.api import read_capped
from dashhub.platform.macos import eventkit, permissions

UTC = dt.timezone.utc
MAX_BYTES = 20 * 1024 * 1024
FETCH = aiohttp.ClientTimeout(total=30)
PAGES = 20
GOOGLE = "https://www.googleapis.com/calendar/v3"
GOOGLE_TOKEN = "https://oauth2.googleapis.com/token"
NOTION = "https://api.notion.com/v1"
ICLOUD = "https://caldav.icloud.com"
D, C = "{DAV:}", "{urn:ietf:params:xml:ns:caldav}"
PROPFIND = '<?xml version="1.0" encoding="utf-8"?><d:propfind xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav"><d:prop>{}</d:prop></d:propfind>'
REPORT = ('<?xml version="1.0" encoding="utf-8"?><c:calendar-query xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav"><d:prop><c:calendar-data/></d:prop>'
          '<c:filter><c:comp-filter name="VCALENDAR"><c:comp-filter name="VEVENT"><c:time-range start="{}" end="{}"/></c:comp-filter></c:comp-filter></c:filter></c:calendar-query>')


class Problem(Exception):
    def __init__(self, key, **values):
        super().__init__(key)
        self.key, self.values = key, values


async def ask(http, method, url, **kw):
    try:
        async with http.request(method, url, timeout=FETCH, **kw) as r:
            body = await read_capped(r, MAX_BYTES)
            if len(body) > MAX_BYTES:
                raise Problem("calendar.too_large")
            return r.status, body, str(r.url)
    except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
        raise Problem("calendar.unreachable") from None


def decoded(body):
    try:
        data = json.loads(body)
    except ValueError:
        data = None
    return data if isinstance(data, dict) else {}


# Every account answers with an ICS text, so the parser, the saved copy and the change check of the links serve it too.
def escaped(text):
    return re.sub(r"([\\;,])", r"\\\1", str(text or "")).replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\\n")


def moment(name, value):
    if "T" not in value:
        return f"{name};VALUE=DATE:{value.replace('-', '')}"
    return f"{name}:{dt.datetime.fromisoformat(value).astimezone(UTC):%Y%m%dT%H%M%SZ}"


def person(name, state=""):
    name = " ".join(str(name or "").replace('"', "").split())
    return f';CN="{name}"' + (f";PARTSTAT={state}" if state else "") + ":" + (f"mailto:{name}" if "@" in name else "")


def vevent(uid, title, start, end, location="", free=False, notes="", link="", meeting="", organizer="", guests=()):
    more = [f"DESCRIPTION:{escaped(notes)}"] if notes else []
    more += [f"{key}:{''.join(url.split())}" for key, url in (("URL", link), ("X-GOOGLE-CONFERENCE", meeting)) if url]
    more += [f"ORGANIZER{person(organizer)}"] if organizer else []
    more += [f"ATTENDEE{person(name, state)}" for name, state in guests if name]
    return "\n".join(["BEGIN:VEVENT", f"UID:{escaped(uid)}", f"SUMMARY:{escaped(title)}", moment("DTSTART", start), *([moment("DTEND", end)] if end else []),
                      *([f"LOCATION:{escaped(location)}"] if location else []), *(["TRANSP:TRANSPARENT"] if free else []), *more, "END:VEVENT"])


def vcalendar(events):
    return "\n".join(["BEGIN:VCALENDAR", *events, "END:VCALENDAR"])


async def google_token(http, account, **form):
    status, body, _ = await ask(http, "POST", GOOGLE_TOKEN, data={"client_id": account["client"], "client_secret": account["secret"], **form})
    data = decoded(body)
    if status != 200 or not data.get("access_token"):
        if data.get("error") == "invalid_grant":
            raise Problem("calendar.sign_in_again")
        raise Problem("calendar.client_wrong") if status in (400, 401) else Problem("calendar.server_error", code=status)
    account.update(access=data["access_token"], expires=time.time() + int(data.get("expires_in") or 3600), refresh=data.get("refresh_token") or account.get("refresh"))
    return data


async def google_get(http, account, path, **params):
    items = []
    for _ in range(PAGES):
        if account.get("expires", 0) < time.time() + 60:
            await google_token(http, account, grant_type="refresh_token", refresh_token=account["refresh"])
        status, body, _ = await ask(http, "GET", GOOGLE + path, params=params, headers={"Authorization": f"Bearer {account['access']}"})
        if status == 401:
            account["expires"] = 0
            raise Problem("calendar.sign_in_again")
        if status == 403 and (b"accessNotConfigured" in body or b"SERVICE_DISABLED" in body):
            raise Problem("calendar.google_api_off")
        if status != 200:
            raise Problem("calendar.server_error", code=status)
        data = decoded(body)
        items += data.get("items") or []
        if not data.get("nextPageToken"):
            break
        params["pageToken"] = data["nextPageToken"]
    return items


async def google_lists(http, account):
    found = await google_get(http, account, "/users/me/calendarList", maxResults="250", minAccessRole="reader")
    owner = next((c["id"] for c in found if c.get("primary")), "Google")
    return owner, owner, [{"id": c["id"], "name": c.get("summaryOverride") or c.get("summary") or c["id"], "on": bool(c.get("selected") or c.get("primary"))} for c in found]


ANSWERS = {"accepted": "ACCEPTED", "declined": "DECLINED", "tentative": "TENTATIVE"}


def google_name(who):
    return (who or {}).get("displayName") or (who or {}).get("email") or ""


async def google_events(http, account, calendar, lo, hi):
    out = []
    for e in await google_get(http, account, f"/calendars/{quote(calendar['id'], safe='')}/events", singleEvents="true", maxResults="2500",
                              timeMin=f"{lo:%Y-%m-%dT%H:%M:%SZ}", timeMax=f"{hi:%Y-%m-%dT%H:%M:%SZ}",
                              fields="nextPageToken,items(id,status,summary,location,transparency,eventType,start,end,description,hangoutLink,htmlLink,"
                                     "organizer(displayName,email),attendees(displayName,email,self,resource,responseStatus))"):
        start, end = ((e.get(k) or {}).get("dateTime") or (e.get(k) or {}).get("date") for k in ("start", "end"))
        declined = any(a.get("self") and a.get("responseStatus") == "declined" for a in e.get("attendees") or [])
        if start and not declined and e.get("status") != "cancelled" and e.get("eventType") != "workingLocation":
            out.append(vevent(e.get("id"), e.get("summary"), start, end, e.get("location"), e.get("transparency") == "transparent",
                              e.get("description"), e.get("htmlLink"), e.get("hangoutLink"), google_name(e.get("organizer")) if e.get("attendees") else "",
                              [(google_name(a), ANSWERS.get(a.get("responseStatus"), "")) for a in e.get("attendees") or [] if not a.get("resource")]))
    return vcalendar(out)


async def dav(http, account, method, url, body, depth):
    sign = base64.b64encode(f"{account['user']}:{account['password']}".encode()).decode()
    status, data, final = await ask(http, method, url, data=body.encode(), headers={
        "Authorization": f"Basic {sign}", "Depth": str(depth), "Content-Type": "application/xml; charset=utf-8"})
    if status in (401, 403):  # iCloud answers 403 to a wrong password
        raise Problem("calendar.wrong_password")
    if status != 207:
        raise Problem("calendar.server_error", code=status)
    try:
        return ET.fromstring(data), final
    except ET.ParseError:
        raise Problem("calendar.no_server") from None


def target(base, node, path):
    href = node.findtext(path)
    if not href or not href.strip():
        raise Problem("calendar.no_server")
    url = urljoin(base, href.strip())
    # The password goes along: a server reached over HTTPS must not send it on in the clear.
    if not url.startswith("https://" if base.startswith("https://") else ("http://", "https://")):
        raise Problem("calendar.no_server")
    return url


async def caldav_lists(http, account):
    problem = principal = None
    for start in dict.fromkeys((account["server"], urljoin(account["server"], "/.well-known/caldav"))):
        try:
            root, base = await dav(http, account, "PROPFIND", start, PROPFIND.format("<d:current-user-principal/>"), 0)
            principal = target(base, root, f".//{D}current-user-principal/{D}href")
            break
        except Problem as e:
            if problem is None or e.key == "calendar.wrong_password":
                problem = e
    if not principal:
        raise problem if problem.key != "calendar.server_error" else Problem("calendar.no_server")
    root, base = await dav(http, account, "PROPFIND", principal, PROPFIND.format("<c:calendar-home-set/>"), 0)
    home = target(base, root, f".//{C}calendar-home-set/{D}href")
    root, base = await dav(http, account, "PROPFIND", home, PROPFIND.format("<d:displayname/><d:resourcetype/><c:supported-calendar-component-set/>"), 1)
    out = []
    for item in root.iter(f"{D}response"):
        kinds = {c.get("name") for c in item.iter(f"{C}comp")}
        if item.find(f".//{D}resourcetype/{C}calendar") is None or (kinds and "VEVENT" not in kinds):
            continue
        url = target(base, item, f"{D}href")
        out.append({"id": url, "name": (item.findtext(f".//{D}displayname") or "").strip() or unquote(url.rstrip("/").rsplit("/", 1)[-1]), "on": True})
    return f"{account['user']}|{account['server']}", account["user"], out


async def caldav_events(http, account, calendar, lo, hi):
    root, _ = await dav(http, account, "REPORT", calendar["id"], REPORT.format(f"{lo:%Y%m%dT%H%M%SZ}", f"{hi:%Y%m%dT%H%M%SZ}"), 1)
    return "\n".join(sorted((x.text or "").strip() for x in root.iter(f"{C}calendar-data")))


async def notion(http, account, method, path, **kw):
    status, body, _ = await ask(http, method, NOTION + path, headers={"Authorization": f"Bearer {account['token']}", "Notion-Version": "2025-09-03"}, **kw)
    if status == 401:
        raise Problem("calendar.token_refused")
    if status != 200:
        raise Problem("calendar.server_error", code=status)
    return decoded(body)


async def notion_pages(http, account, path, query):
    out = []
    for _ in range(PAGES):
        data = await notion(http, account, "POST", path, json={**query, "page_size": 100})
        out += data.get("results") or []
        if not data.get("has_more"):
            break
        query["start_cursor"] = data["next_cursor"]
    return out


def plain(parts):
    return "".join(p.get("plain_text") or "" for p in parts or []).strip()


def dates(source):
    return {p["id"]: name for name, p in (source.get("properties") or {}).items() if p.get("type") == "date"}


async def notion_lists(http, account):
    me = await notion(http, account, "GET", "/users/me")
    bot = me.get("bot") or {}
    out = []
    for source in await notion_pages(http, account, "/search", {"filter": {"property": "object", "value": "data_source"}}):
        found = dates(source)
        title = plain(source.get("title")) or "Notion"
        out += [{"id": f"{source['id']}|{prop}", "name": f"{title} · {name}" if len(found) > 1 else title, "on": False} for prop, name in found.items()]
    if not out:
        raise Problem("calendar.notion_empty")
    if len(out) == 1:
        out[0]["on"] = True
    return bot.get("workspace_id") or me.get("id") or "", bot.get("workspace_name") or "Notion", out


async def notion_events(http, account, calendar, lo, hi):
    source, _, prop = calendar["id"].partition("|")
    # The filter takes the name of the property, which its owner may have changed since.
    name = dates(await notion(http, account, "GET", f"/data_sources/{source}")).get(prop)
    if not name:
        raise Problem("calendar.server_error", code=404)
    # Notion compares the start only: a month more catches what began earlier and still runs.
    early = lo - dt.timedelta(days=31)
    out = []
    for page in await notion_pages(http, account, f"/data_sources/{source}/query", {"filter": {"and": [
            {"property": name, "date": {"on_or_after": early.isoformat()}}, {"property": name, "date": {"on_or_before": hi.isoformat()}}]}}):
        fields = page.get("properties") or {}
        when = (fields.get(name) or {}).get("date") or {}
        start, end = when.get("start"), when.get("end")
        if not start:
            continue
        if end and "T" not in end:
            end = (dt.date.fromisoformat(end) + dt.timedelta(days=1)).isoformat()
        out.append(vevent(page["id"], next((plain(p.get("title")) for p in fields.values() if p.get("type") == "title"), ""), start, end, link=page.get("url")))
    return vcalendar(out)


async def mac_lists(http, account):
    if not await asyncio.to_thread(eventkit.ask, eventkit.EVENTS):
        await asyncio.to_thread(permissions.open_pane, "calendars")
        raise Problem("calendar.mac_denied")
    return "mac", platform.node().removesuffix(".local") or "Mac", await asyncio.to_thread(eventkit.lists, eventkit.EVENTS)


async def mac_events(http, account, calendar, lo, hi):
    try:
        found = await asyncio.to_thread(eventkit.events, calendar["id"], lo, hi)
    except PermissionError:
        raise Problem("calendar.mac_denied") from None
    except LookupError:
        raise Problem("calendar.mac_gone") from None
    return vcalendar([vevent(**e) for e in found])


LISTS = {"google": google_lists, "caldav": caldav_lists, "notion": notion_lists, "mac": mac_lists}
EVENTS = {"google": google_events, "caldav": caldav_events, "notion": notion_events, "mac": mac_events}
