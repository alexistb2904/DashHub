import asyncio
import importlib.util
import os
import sys
import tempfile
from pathlib import Path

import aiohttp
from aiohttp import web

HERE = Path(__file__).resolve().parent
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
spec = importlib.util.spec_from_file_location("rss_plugin", HERE / "plugin.py")
rss = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rss)

RSS = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel><title>Daily &amp; News</title>
<atom:link rel="self" href="https://news.example.com/feed"/>
<item><title>Older story</title><link>https://news.example.com/old</link><pubDate>Mon, 14 Dec 2026 08:00:00 +0000</pubDate></item>
<item><title><![CDATA[New <b>story</b> &amp; more]]></title><link>/new</link><pubDate>Wed, 16 Dec 2026 09:30:00 GMT</pubDate></item>
<item><title>No link</title><guid isPermaLink="false">abc</guid></item>
<item><title>Bad link</title><link>javascript:alert(1)</link></item>
</channel></rss>"""

ATOM = b"""<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom"><title type="text">Blog</title>
<entry><title type="html">&lt;i&gt;Release&lt;/i&gt; 2.0</title><link rel="enclosure" href="https://blog.example.com/a.mp3"/>
<link href="https://blog.example.com/release"/><updated>2026-12-15T10:00:00Z</updated><id>urn:uuid:1</id></entry>
</feed>"""

RDF = b"""<?xml version="1.0"?>
<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" xmlns="http://purl.org/rss/1.0/" xmlns:dc="http://purl.org/dc/elements/1.1/">
<channel><title>Old school</title></channel>
<item><title>RDF item</title><link>https://rdf.example.com/1</link><dc:date>2026-12-01T00:00:00+01:00</dc:date></item>
</rdf:RDF>"""

LAUGHS = b"""<?xml version="1.0"?><!DOCTYPE rss [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;&a;&a;">]>
<rss><channel><title>&b;</title></channel></rss>"""

EXTERNAL = b"""<?xml version="1.0"?><!DOCTYPE rss [<!ENTITY x SYSTEM "file:///etc/passwd">]><rss><channel><title>&x;</title></channel></rss>"""

OLD_DTD = b"""<?xml version="1.0"?><!DOCTYPE rss PUBLIC "-//Netscape Communications//DTD RSS 0.91//EN" "http://my.netscape.com/publish/formats/rss-0.91.dtd">
<rss version="0.91"><channel><title>Legacy</title><item><title>Still read</title><link>https://legacy.example.com/1</link></item></channel></rss>"""


class Site:
    def __init__(self):
        self.hits = []

    async def handle(self, req):
        self.hits.append((req.path, req.headers.get("If-None-Match")))
        if req.path == "/rss":
            if req.headers.get("If-None-Match") == '"v1"':
                return web.Response(status=304)
            return web.Response(body=RSS, content_type="application/rss+xml", headers={"ETag": '"v1"'})
        if req.path == "/atom":
            return web.Response(body=ATOM, content_type="application/atom+xml")
        if req.path == "/laughs":
            return web.Response(body=LAUGHS, content_type="application/xml")
        if req.path == "/html":
            return web.Response(text="<html><body>hi</body></html>", content_type="text/html")
        if req.path == "/huge":
            return web.Response(body=b"<rss>" + b" " * (rss.MAX_BYTES + 10) + b"</rss>")
        return web.Response(status=404)

    async def serve(self):
        app = web.Application()
        app.router.add_route("GET", "/{tail:.*}", self.handle)
        self.runner = web.AppRunner(app)
        await self.runner.setup()
        site = web.TCPSite(self.runner, "127.0.0.1", 0)
        await site.start()
        return site._server.sockets[0].getsockname()[1]


class Host:
    def __init__(self):
        self.state, self.data, self.http, self.deck = {}, Path(os.environ["DASHHUB_DATA"]), aiohttp.ClientSession(), {"pages": []}

    def set_state(self, key, value):
        self.state[key] = value


def refused(raw):
    try:
        rss.parse(raw, "https://x.example.com/")
    except (ValueError, rss.expat.ExpatError):
        return True
    return False


def parsing():
    title, items = rss.parse(RSS, "https://news.example.com/feed")
    assert title == "Daily & News", title
    assert [i["title"] for i in items] == ["Older story", "New story & more", "No link", "Bad link"]
    assert items[1]["link"] == "https://news.example.com/new" and items[1]["time"] == 1797413400
    assert items[2]["link"] is None and items[3]["link"] is None
    title, items = rss.parse(ATOM, "https://blog.example.com/atom")
    assert title == "Blog" and items == [{"title": "Release 2.0", "link": "https://blog.example.com/release", "time": 1797328800}], items
    title, items = rss.parse(RDF, "https://rdf.example.com/")
    assert title == "Old school" and items[0]["time"] == 1796079600
    assert rss.parse(OLD_DTD, "https://legacy.example.com/")[1][0]["title"] == "Still read", "a DOCTYPE without entities is fine"
    assert refused(LAUGHS) and refused(EXTERNAL) and refused(b"<html><body/></html>") and refused(b"not xml")
    got = rss.feeds(["https://a.example.com/feed", "Tech | b.example.com/rss", {"name": "", "url": "https://a.example.com/feed"},
                     {"name": "Bad", "url": "ftp://c.example.com"}, "", {"name": "Creds", "url": "https://u:p@d.example.com/"}])
    assert [(f["name"], f["url"]) for f in got] == [("", "https://a.example.com/feed"), ("Tech", "https://b.example.com/rss")]


async def plugin():
    site = Site()
    port = await site.serve()
    base = f"http://127.0.0.1:{port}"
    host = Host()
    p = rss.Rss(host, HERE)
    now = [1_800_000_000.0]
    rss.clock = lambda: now[0]
    opened = []
    rss.open_url = opened.append
    p.config = {"feeds": [{"name": "", "url": f"{base}/rss"}, {"name": "My blog", "url": f"{base}/atom"}, f"{base}/laughs", f"Page | {base}/html",
                          f"{base}/huge", f"{base}/missing"], "every": 15}
    host.deck = {"pages": [{"widgets": [{"type": "rss.list", "feed": rss.feeds([f"{base}/atom"])[0]["id"]}]}]}
    await p.start()
    assert p.status() is None
    s = await p.poll()
    assert [r["title"] for r in s["items"][:3]] == ["New story & more", "Release 2.0", "Older story"], s["items"]
    assert s["items"][0]["source"] == "Daily & News" and s["items"][1]["source"] == "My blog" and s["errors"] == 4
    assert list(s["by_feed"]) == [rss.feeds([f"{base}/atom"])[0]["id"]] and len(s["by_feed"][rss.feeds([f"{base}/atom"])[0]["id"]]) == 1
    reasons = {c["feed"]["url"].rsplit("/", 1)[1]: c["error"] for c in p.cache.values()}
    assert reasons["laughs"] == reasons["html"] == "This link isn't an RSS or Atom feed." and reasons["huge"] == "The feed is too large."
    assert reasons["missing"] == "The site answered 404." and reasons["rss"] is None
    assert p.status().startswith("Can't read") and "Page" in p.status()

    hits = len(site.hits)
    assert await p.poll() is None and len(site.hits) == hits, "nothing is downloaded again before the interval"
    now[0] += 15 * 60
    s2 = await p.poll()
    assert ("/rss", '"v1"') in site.hits[hits:] and [r["title"] for r in s2["items"][:3]] == [r["title"] for r in s["items"][:3]], "a 304 keeps the headlines"
    hits = len(site.hits)
    now[0] += 15 * 60
    await p.poll()
    assert ("/rss", '"v1"') in site.hits[hits:] and not any(path == "/laughs" for path, _ in site.hits[hits:]), "a broken feed waits longer each time"

    await p.open(s["items"][0]["id"])
    assert opened == [f"{base}/new"]
    bare = next(r for r in s["items"] if r["title"] == "No link")
    assert not bare["link"]
    try:
        await p.open(bare["id"])
        raise AssertionError("opened an item without a link")
    except ValueError:
        pass

    p.publish(s)
    faces = p.stream_deck({"source": True}, 2, 1)["faces"]
    assert faces[0]["text"] == "New story & more" and faces[0]["do"] == [{"do": "rss.open", "id": s["items"][0]["id"]}]

    hits = len(site.hits)
    await p.refresh_now()
    assert {path for path, _ in site.hits[hits:]} == {"/rss", "/atom", "/laughs", "/html", "/huge", "/missing"}, "a manual check reads every feed"

    p.config = {"feeds": []}
    await p.configure()
    assert p.status() == "Add a feed's link to see its headlines." and host.state["rss"]["items"] == []
    await host.http.close()
    await site.runner.cleanup()


parsing()
def check_deck():
    plugin = rss.Rss(__import__("types").SimpleNamespace(state={"rss": {"items": [{"id": n, "title": "x", "source": "s", "link": "u"} for n in range(5)]}}, settings={"port": 1}), HERE)
    deck = plugin.stream_deck({}, 2, 1)
    assert deck["more"] and len(deck["faces"]) == 5

check_deck()
asyncio.run(plugin())
print("rss: ok")
