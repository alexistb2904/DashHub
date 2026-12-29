import asyncio
import hashlib
import html
import os
import re
import sys
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin, urlsplit
from xml.parsers import expat

import aiohttp
from aiohttp import web

from dashhub.stream_deck import keyart
from dashhub.platform import xdg
from dashhub.api import Plugin, action, button, field

clock = time.time

MAX_FEEDS = 20
PER_FEED = 30
MAX_ITEMS = 60
MAX_BYTES = 2_000_000
MAX_TITLE = 200
MAX_WAIT = 6 * 3600
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; DashHub feed reader)", "Accept": "application/rss+xml, application/atom+xml, application/xml;q=0.9, */*;q=0.5"}
TAG = re.compile(r"<[^>]*>")


def open_url(url):
    if sys.platform == "win32":
        os.startfile(url)
    else:
        xdg.spawn(["open" if sys.platform == "darwin" else "xdg-open", url])


def web_link(url, base=""):
    url = str(url or "").strip()
    if not url:
        return None
    try:
        url = urljoin(base, url)
        parts = urlsplit(url)
        ok = parts.scheme in ("http", "https") and parts.hostname and not parts.username and not parts.password
    except ValueError:
        return None
    return url if ok else None


def feeds(rows):
    out, seen = [], set()
    for row in rows or []:
        if isinstance(row, dict):
            name, url = str(row.get("name") or "").strip(), str(row.get("url") or "").strip()
        else:
            parts = [p.strip() for p in str(row or "").split("|")]
            name, url = (parts[0], parts[1]) if len(parts) > 1 else ("", parts[0])
        if url and "://" not in url:
            url = "https://" + url
        url = web_link(url)
        if url and url not in seen and len(out) < MAX_FEEDS:
            seen.add(url)
            out.append({"id": hashlib.sha1(url.encode()).hexdigest()[:12], "name": name, "url": url})
    return out


def text(node):
    return " ".join(html.unescape(TAG.sub(" ", "".join(node.itertext()))).split())[:MAX_TITLE] if node is not None else ""


def when(value):
    value = (value or "").strip()
    if not value:
        return None
    try:
        moment = parsedate_to_datetime(value)
    except (TypeError, ValueError, IndexError):
        try:
            moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    return int((moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)).timestamp())


class FeedError(Exception):
    pass


def refuse(*_):
    raise ValueError("entities are not allowed")


def local(el):
    return el.tag.rpartition("}")[2] if isinstance(el.tag, str) else ""


def parse(raw, base):
    import xml.etree.ElementTree as ET

    builder, parser = ET.TreeBuilder(), expat.ParserCreate(namespace_separator="}")
    # No entity declaration is accepted, which stops entity expansion and external entities.
    parser.EntityDeclHandler = parser.UnparsedEntityDeclHandler = refuse
    parser.StartElementHandler, parser.EndElementHandler, parser.CharacterDataHandler = builder.start, builder.end, builder.data
    parser.Parse(raw, True)
    root = builder.close()
    if local(root) not in ("rss", "feed", "RDF"):
        raise ValueError("not a feed")
    title, items = "", []
    for el in root.iter():
        name = local(el)
        if name == "title" and not title and not items:
            title = text(el)
        if name not in ("item", "entry"):
            continue
        fields = {}
        for child in el:
            key = local(child)
            if key == "link":
                href = child.get("href")
                if href is None or child.get("rel", "alternate") == "alternate":
                    fields.setdefault("link", href if href is not None else (child.text or ""))
            elif key in ("title", "pubDate", "published", "updated", "date", "guid", "id"):
                fields.setdefault(key, child)
        heading = text(fields.get("title"))
        link = web_link(fields.get("link"), base)
        guid = fields.get("guid", fields.get("id"))
        if not link and guid is not None and guid.get("isPermaLink", "true") == "true":
            link = web_link(guid.text, base)
        stamp = next((when(fields[k].text) for k in ("pubDate", "published", "updated", "date") if k in fields), None)
        if heading or link:
            items.append({"title": heading or link, "link": link, "time": stamp})
    return title, items[:PER_FEED]


class Rss(Plugin):
    id = "rss"
    scope = "network"
    name = "rss.name"
    description = "rss.description"
    icon = "bookmark"
    on_demand = True
    interval = 60
    setup_help = "rss.feeds_help"

    settings = [
        field("feeds", "rss.feeds", kind="entries", default=[], quick=True, required=True, help="rss.feeds_help",
              choices=[["name", "rss.feed_name"], ["url", "rss.feed_link"]]),
        field("every", "rss.every", kind="number", default=15, min=5, max=1440, help="rss.every_help"),
    ]
    widgets = [
        dict(type="rss.list", may=["rss.open"], label="rss.headlines", icon="bookmark", w=6, h=6, fields=[
            field("feed", "rss.feed", kind="remote", url="/p/rss/feeds"),
            field("source", "rss.show_the_feed_name", kind="bool", default=True),
        ]),
    ]
    stream_deck_support = {"rss.list": "keys"}
    presets = [
        button("rss.check_now", "refresh", "rss.refresh"),
    ]

    async def start(self):
        self.cache = {}
        self._load()
        self.publish(self._state())

    async def configure(self):
        self._load()
        self.publish(self._state())

    def _load(self):
        self.feeds = feeds(self.config.get("feeds"))
        self.cache = {f["url"]: {**self.cache.get(f["url"], {"etag": None, "modified": None, "title": "", "items": [], "error": None, "fails": 0}),
                                 "due": 0, "feed": f} for f in self.feeds}

    def status(self):
        if not self.feeds:
            return self.t("rss.add_a_feed")
        broken = [self._name(c) for c in self.cache.values() if c["error"]]
        return self.t("rss.cant_read", names=", ".join(broken)) if broken else None

    def routes(self):
        return [("GET", "feeds", self._feeds_route)]

    async def _feeds_route(self, _):
        return web.json_response([{"value": "", "label": self.t("rss.every_feed")}, *({"value": c["feed"]["id"], "label": self._name(c)} for c in self.cache.values())])

    @staticmethod
    def _name(c):
        return c["feed"]["name"] or c["title"] or urlsplit(c["feed"]["url"]).hostname

    def _every(self):
        try:
            return min(max(float(self.config.get("every") or 15), 5), 1440) * 60
        except (TypeError, ValueError):
            return 900

    async def poll(self):
        now = clock()
        due = [c for c in self.cache.values() if now >= c["due"]]
        if due:
            await asyncio.gather(*(self._fetch(c, now) for c in due))
            return self._state()
        return None

    @action("refresh", "rss.check_the_feeds_now", icon="refresh")
    async def refresh_now(self):
        for c in self.cache.values():
            c["due"] = 0
        await self.poll()
        self.publish(self._state())

    @action("open", "rss.open_on_the_pc", hidden=True, fields=[field("id", "rss.headline")])
    async def open(self, id=""):
        link = next((i["link"] for c in self.cache.values() for i in c["items"] if i["id"] == id and i["link"]), None)
        if not link:
            raise ValueError(self.t("rss.headline_gone"))
        await asyncio.to_thread(open_url, link)

    async def _fetch(self, c, now):
        url = c["feed"]["url"]
        headers = {**HEADERS, **({"If-None-Match": c["etag"]} if c["etag"] else {}), **({"If-Modified-Since": c["modified"]} if c["modified"] else {})}
        try:
            async with self.http.get(url, headers=headers) as r:
                if r.status == 304:
                    c.update(error=None, fails=0, due=now + self._every())
                    return
                if r.status != 200:
                    raise FeedError(self.t("rss.answered_status", status=r.status))
                raw = bytearray()
                async for chunk in r.content.iter_chunked(65536):
                    raw += chunk
                    if len(raw) > MAX_BYTES:
                        raise FeedError(self.t("rss.too_big"))
                title, items = await asyncio.to_thread(parse, bytes(raw), str(r.url))
                etag, modified = r.headers.get("ETag"), r.headers.get("Last-Modified")
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
            return self._failed(c, now, self.t("rss.cant_connect"))
        except FeedError as e:
            return self._failed(c, now, str(e))
        except (expat.ExpatError, ValueError):
            return self._failed(c, now, self.t("rss.not_a_feed"))
        for i in items:
            i["id"] = hashlib.sha1(f"{url} {i['link'] or i['title']}".encode()).hexdigest()[:12]
        c.update(title=title, items=items, etag=etag, modified=modified, error=None, fails=0, due=now + self._every())

    def _failed(self, c, now, reason):
        c.update(error=reason, due=now + min(self._every() * 2 ** c["fails"], MAX_WAIT), fails=c["fails"] + 1)

    def _state(self):
        rows = []
        for c in self.cache.values():
            rows += [{"id": i["id"], "title": i["title"], "time": i["time"], "feed": c["feed"]["id"], "source": self._name(c), "link": bool(i["link"])}
                     for i in c["items"]]
        rows.sort(key=lambda r: -(r["time"] or 0))
        placed = {w.get("feed") for w in self.deck_widgets("list")}
        return {"items": rows[:MAX_ITEMS], "by_feed": {f["id"]: [r for r in rows if r["feed"] == f["id"]] for f in self.feeds if f["id"] in placed},
                "count": len(rows), "errors": sum(bool(c["error"]) for c in self.cache.values())}

    def stream_deck(self, w, wide, high):
        s = self.host.state.get("rss") or {}
        rows = (s.get("by_feed") or {}).get(w.get("feed")) if w.get("feed") else s.get("items")
        if not rows:
            return keyart.away("bookmark")
        return {"faces": [{"t": "words", "text": r["title"], "top": r["source"] if w.get("source", True) else None,
                           "do": [{"do": "rss.open", "id": r["id"]}] if r["link"] else None} for r in rows[:60]], "more": True}
