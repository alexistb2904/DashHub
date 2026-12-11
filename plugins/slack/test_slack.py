import asyncio
import contextlib
import importlib.util
import io
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path

import aiohttp
from aiohttp import web
from aiohttp.test_utils import make_mocked_request

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "server"))
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
spec = importlib.util.spec_from_file_location("slack_plugin", HERE / "plugin.py")
slack = importlib.util.module_from_spec(spec)
spec.loader.exec_module(slack)

TOKEN = "xoxp-1111-2222-secret-token"
SECRETS = (TOKEN, "secret-token")
NOW = time.time()


def match(channel, ts, user, text, permalink=None, **ch):
    return {"type": "message", "ts": ts, "user": user, "username": user.lower(), "text": text,
            "channel": {"id": channel, "name": ch.pop("name", channel.lower()), **ch},
            "permalink": permalink if permalink is not None else f"https://team.slack.com/archives/{channel}/p{ts.replace('.', '')}"}


class FakeSlack:
    def __init__(self):
        self.calls = []
        self.fail = None
        self.mentions = [
            match("C1", "1700000200.000100", "U1", "hi <@UME> see <https://example.com/x|https://example.com/x> &amp; <#C9|random> <!here>",
                  name="general"),
            match("C1", "1700000050.000000", "U2", "older <@UME>", name="general"),
            match("C2", "1700000300.000000", "U1", "in a channel I left <@UME>", name="news"),
            match("C1", "1700000400.000000", "U2", "thread reply <@UME>", name="general",
                  permalink="https://team.slack.com/archives/C1/p1700000400000000?thread_ts=1700000000.000000&cid=C1"),
            match("C1", "1700000450.000000", "UME", "note to self <@UME>", name="general"),
            match("C3", "1700000460.000000", "U404", "<@UME> " + "x" * 300, name="big", permalink="http://evil.example/x"),
        ]
        self.direct = [
            match("D1", "1700000250.000000", "U2", "psst", name="U2", is_im=True),
            match("C1", "1700000260.000000", "U1", "not a dm", name="general"),
            match("G1", "1700000270.000000", "U1", "group hello", name="mpdm-ada--bob--me-1", is_mpim=True),
        ]
        self.read = {"C1": "1700000100.000000", "D1": "0000000000.000000", "C3": "1700000500.000000", "G1": "1700000270.000000"}

    async def api(self, req):
        method = req.match_info["method"]
        self.calls.append((method, dict(req.query)))
        if req.headers.get("Authorization") != f"Bearer {TOKEN}":
            return web.json_response({"ok": False, "error": "invalid_auth"})
        if self.fail == "rate":
            return web.json_response({"ok": False, "error": "ratelimited"}, status=429, headers={"Retry-After": "120"})
        if self.fail:
            return web.json_response({"ok": False, "error": self.fail, "needed": "search:read"})
        if method == "auth.test":
            return web.json_response({"ok": True, "user_id": "UME", "user": "me", "team": "Team"},
                                     headers={"X-OAuth-Scopes": ",".join(slack.SCOPES) + ",chat:write"})
        if method == "search.messages":
            found = self.mentions if req.query["query"] == "<@UME>" else self.direct if req.query["query"] == "to:me" else []
            return web.json_response({"ok": True, "messages": {"matches": found}})
        if method == "users.info":
            users = {"U1": {"name": "ada", "profile": {"display_name": "Ada"}}, "U2": {"name": "bob", "real_name": "Bob B", "profile": {}}}
            if req.query["user"] not in users:
                return web.json_response({"ok": False, "error": "user_not_found"})
            return web.json_response({"ok": True, "user": users[req.query["user"]]})
        if method == "conversations.info":
            c = req.query["channel"]
            channel = {"id": c, **({"last_read": self.read[c]} if c in self.read else {})}
            return web.json_response({"ok": True, "channel": channel})
        if method == "conversations.replies":
            return web.json_response({"ok": True, "messages": [{"ts": req.query["ts"], "last_read": "1700000500.000000"}]})
        return web.json_response({"ok": False, "error": "unknown_method"})


class Host:
    def __init__(self, http):
        self.state, self.data, self.http, self.notes = {}, Path(os.environ["DASHHUB_DATA"]), http, []

    def set_state(self, key, value):
        self.state[key] = value

    def kick(self, *_):
        pass

    def notify(self, app, title, body="", sticky=False, **kw):
        self.notes.append((title, body, kw))


async def main():
    fake = FakeSlack()
    app = web.Application()
    app.router.add_route("*", "/api/{method}", fake.api)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]
    slack.API = f"http://127.0.0.1:{port}/api/"
    opened = []
    slack.open_url = opened.append
    session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8))
    host = Host(session)
    state = lambda: host.state["slack"]

    async def tick(plugin, force=True):
        if force:
            plugin.due = 0
        s = await plugin.poll()
        if s is not None:
            host.set_state("slack", s)

    # Not set up: no call, an actionable status.
    plugin = slack.Slack(host, HERE)
    plugin.config = {"notify": True}
    await plugin.start()
    await tick(plugin)
    assert state() == slack.BLANK and "manifest" in plugin.status() and not fake.calls
    plugin.config = {"token": "xoxb-bot-token", "notify": True}
    await plugin.configure()
    await tick(plugin)
    assert state() == slack.BLANK and "xoxp-" in plugin.status() and not fake.calls

    # First read: counts, names, plain text, no banner for what was already there.
    plugin.config = {"token": f"  {TOKEN} ", "notify": True}
    await plugin.configure()
    await tick(plugin)
    s = state()
    assert s["connected"] and s["mentions"] == 1 and s["unread_dms"] == 1 and s["unread"] == 2, s
    by = {m["id"]: m for m in s["recent"]}
    first = by["C1:1700000200.000100"]
    assert first["author"] == "Ada" and first["channel"] == "#general" and first["unread"] and first["kind"] == "mention"
    assert first["text"] == "hi @me see example.com & #random @here", first["text"]
    assert first["permalink"] == "https://team.slack.com/archives/C1/p1700000200000100"
    assert not by["C1:1700000050.000000"]["unread"] and by["C1:1700000050.000000"]["author"] == "Bob B"
    assert not by["C2:1700000300.000000"]["unread"], "a channel without a read position counts as read"
    assert not by["C1:1700000400.000000"]["unread"], "the thread's own read position wins"
    assert "C1:1700000450.000000" not in by, "own messages are left out"
    assert "C1:1700000260.000000" not in by, "a channel message from the DM search is not a DM"
    dm = by["D1:1700000250.000000"]
    assert dm["kind"] == "dm" and dm["unread"] and dm["channel"] == "Bob B" and dm["author"] == "Bob B"
    group = by["G1:1700000270.000000"]
    assert group["channel"] == "ada, bob, me" and not group["unread"]
    big = by["C3:1700000460.000000"]
    assert big["author"] == "u404" and big["permalink"] == "" and len(big["text"]) <= slack.MAX_TEXT and big["text"].endswith("…")
    assert [m["ts"] for m in s["recent"]] == sorted((m["ts"] for m in s["recent"]), reverse=True)
    assert not host.notes
    assert "chat:write" in plugin.status()
    methods = [c[0] for c in fake.calls]
    assert methods[:3] == ["auth.test", "search.messages", "search.messages"], methods
    search = fake.calls[1][1]
    assert search == {"query": "<@UME>", "sort": "timestamp", "sort_dir": "desc", "count": str(slack.SEARCH_COUNT)}
    assert ("conversations.replies", {"channel": "C1", "ts": "1700000000.000000", "limit": "1"}) in fake.calls

    # View-only screens get who and where, never the text or the link.
    seen = plugin.redact("slack", s)
    assert all(m["text"] == "" and m["permalink"] == "" for m in seen["recent"]) and seen["recent"][0]["author"]
    assert s["recent"][0]["text"], "redact() must not change the published state"

    # At most one read a minute, even when buttons call poll().
    count = len(fake.calls)
    assert await plugin.poll() is None and len(fake.calls) == count

    # A new mention: one banner with who and where, and a tap that opens it on the PC.
    ts = f"{NOW + 5:.6f}"
    fake.mentions.insert(0, match("C1", ts, "U1", "urgent <@UME>", name="general"))
    count = len(fake.calls)
    await tick(plugin)
    assert state()["mentions"] == 2, state()
    assert fake.calls[count + 2][0] == "conversations.info" and fake.calls[count + 2][1] == {"channel": "C1"}, "the new message's read position goes first"
    assert len(host.notes) == 1
    title, body, kw = host.notes[0]
    assert title == "New Slack mention" and body == "Ada in #general" and "urgent" not in body
    assert kw["actions"] == [{"do": "slack.open_message", "id": f"C1:{ts}"}]
    await tick(plugin)
    assert len(host.notes) == 1, "a message is announced once"
    await plugin.open_message(id=f"C1:{ts}")
    assert opened == [f"https://team.slack.com/archives/C1/p{ts.replace('.', '')}"]
    for bad in ("nope", "C3:1700000460.000000"):
        try:
            await plugin.open_message(id=bad)
            raise AssertionError("opened " + bad)
        except ValueError:
            pass
    assert len(opened) == 1

    # Read in Slack: the count goes down.
    fake.read["C1"] = f"{NOW + 10:.6f}"
    await tick(plugin)
    await tick(plugin)
    assert state()["mentions"] == 0, state()

    # Two new messages at once: one summary banner. The setting turns banners off.
    fake.direct.insert(0, match("D1", f"{NOW + 20:.6f}", "U2", "one", name="U2", is_im=True))
    fake.direct.insert(0, match("G1", f"{NOW + 21:.6f}", "U1", "two", name="mpdm-ada--bob--me-1", is_mpim=True))
    await tick(plugin)
    assert state()["unread_dms"] == 3, state()
    assert host.notes[-1][0] == "2 new Slack messages" and host.notes[-1][1] == "Bob B, Ada", host.notes[-1]
    plugin.config["notify"] = False
    fake.mentions.insert(0, match("C1", f"{NOW + 30:.6f}", "U2", "quiet <@UME>", name="general"))
    await tick(plugin)
    assert len(host.notes) == 2 and state()["mentions"] == 1

    # Rate limits: wait as long as Slack asks, keep the list.
    fake.fail = "rate"
    kept = state()
    await tick(plugin)
    assert state() == kept and "slow down" in plugin.status() and plugin.due - time.monotonic() > 100
    count = len(fake.calls)
    assert await plugin.poll() is None and len(fake.calls) == count

    fake.fail = "missing_scope"
    await tick(plugin)
    assert "search:read" in plugin.status() and state() == kept

    api, slack.API = slack.API, "http://127.0.0.1:9/api/"
    await tick(plugin)
    assert "internet" in plugin.status() and state() == kept
    slack.API, fake.fail = api, None
    await tick(plugin)
    assert plugin.status() and "chat:write" in plugin.status()

    # A refused token clears the list and stops asking until the settings change.
    fake.fail = "token_revoked"
    await tick(plugin)
    assert state() == slack.BLANK and "token_revoked" in plugin.status()
    count = len(fake.calls)
    await tick(plugin)
    assert len(fake.calls) == count
    fake.fail = None
    await plugin.configure()
    await tick(plugin)
    assert state()["connected"] and fake.calls[count][0] == "auth.test"

    # The manifest: the route, the help text and the scopes the code checks are the same list.
    req = make_mocked_request("GET", "/p/slack/manifest")
    text = (await plugin._manifest(req)).text
    assert all(f"      - {scope}\n" in text for scope in slack.SCOPES) and text.startswith("display_information:")
    for lang in ("en", "fr"):
        help_text = json.loads((HERE / "locales" / f"{lang}.json").read_text("utf-8"))["slack.token_help"]
        manifest = json.loads(re.search(r"\{\"display_information\".*?\]\}\}\}", help_text).group(0))
        assert manifest["oauth_config"]["scopes"]["user"] == list(slack.SCOPES), lang
        assert "slack.com" in help_text

    assert slack.safe_link("https://team.slack.com/archives/C1/p1") and slack.safe_link("https://app.slack.com/x")
    for bad in ("http://team.slack.com/x", "https://slack.com.evil.com/x", "https://user@team.slack.com/x", "javascript:alert(1)", None):
        assert slack.safe_link(bad) is None, bad

    assert not any(secret in json.dumps(host.state) + json.dumps(host.notes) for secret in SECRETS)
    await plugin.stop()
    await session.close()
    await runner.cleanup()


out = io.StringIO()
with contextlib.redirect_stdout(out):
    asyncio.run(main())
assert not any(secret in out.getvalue() for secret in SECRETS), "a secret reached stdout"
sys.stdout.write(out.getvalue())
print("slack: ok")
