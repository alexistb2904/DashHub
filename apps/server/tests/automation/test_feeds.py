import asyncio
import os
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

SERVER = Path(__file__).resolve().parents[2]
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(SERVER))

from dashhub.dashboard import deck  # noqa: E402
from dashhub.builtin.feeds import Feeds, extract, fill, script, shape  # noqa: E402

RELEASES = [
    {"tag_name": "v0.3.0", "assets": [{"name": "DashHub_0.3.0_x64-setup.exe", "download_count": 4},
                                      {"name": "DashHub_0.3.0_x64-setup.exe.sig", "download_count": 9},
                                      {"name": "latest.json", "download_count": 50}]},
    {"tag_name": "v0.2.9", "assets": [{"name": "DashHub_0.2.9_amd64.AppImage", "download_count": 3},
                                      {"name": "DashHub_0.2.9_aarch64.dmg", "download_count": 1}]},
]
PACKAGES = r"*.assets[name!~\.(sig|json)$].download_count | sum"

assert extract(RELEASES, "0.tag_name") == "v0.3.0"
assert extract(RELEASES, "-1.tag_name") == "v0.2.9"
assert extract(RELEASES, "*.tag_name") == ["v0.3.0", "v0.2.9"]
assert extract(RELEASES, PACKAGES) == 8
assert extract(RELEASES, r"*.assets[name~\.exe$].download_count") == [4]
assert extract(RELEASES, "*.assets[download_count>3].name") == ["DashHub_0.3.0_x64-setup.exe", "DashHub_0.3.0_x64-setup.exe.sig", "latest.json"]
assert extract(RELEASES, "*.assets.*.download_count | max") == 50
assert extract(RELEASES, "* | count") == 2
assert extract(RELEASES, "*.tag_name | reverse") == ["v0.2.9", "v0.3.0"]
assert extract(RELEASES, "missing") is None and extract(RELEASES, "") == RELEASES
assert extract({"data": {"users": 12, "rate": "41.5"}}, "data.rate") == "41.5"
assert extract([1.5, 2, "x", None], "| avg") == 1.75
assert extract([], "| sum") == 0 and extract([], "| max") is None

rows = shape(RELEASES, {"path": "| reverse", "map": f"tag = tag_name\ndownloads = {PACKAGES.split('*.', 1)[1]}\n# a note\n"})
assert rows == [{"tag": "v0.2.9", "downloads": 4}, {"tag": "v0.3.0", "downloads": 4}], rows
split = {"whole": True, "map": "windows = *.assets[name~\\.exe$].download_count | sum\nlinux = *.assets[name~AppImage].download_count | sum"}
assert shape(RELEASES, split) == {"windows": 4, "linux": 3}, shape(RELEASES, split)
assert shape({"data": {"users": 3, "pageviews": 9}}, {"path": "data", "map": "visitors = users"}) == {"visitors": 3}

js = {"mode": "js", "path": "ignored", "script": "return data.map(r => ({ tag: r.tag_name, n: r.assets.length }))"}
assert shape(RELEASES, js) == [{"tag": "v0.3.0", "n": 3}, {"tag": "v0.2.9", "n": 2}]
assert script({"a": 2}, "data.a * 21") == 42 and script("text", "data.length") == 4 and script([1], "") == [1]
assert script({}, "let x = 1") is None
for code, word in (("while (true) {}", "1 s"), ("throw new Error('nope')", "nope"), ("fetch('http://x')", "fetch")):
    try:
        script({}, code)
        raise AssertionError(code)
    except ValueError as e:
        assert word in str(e), e

try:
    extract(RELEASES, "*[oops]")
    raise AssertionError("a filter without an operator must fail")
except ValueError:
    pass

month_ago = (date.today() - timedelta(days=29)).isoformat()
assert fill("/x?start={today-29}&end={today}&q={vars.q}", {"vars": {"q": "a"}}) == f"/x?start={month_ago}&end={date.today().isoformat()}&q=a"

cfg = deck.clean({"pages": [{"widgets": []}], "apis": [{"name": "my api", "url": "u", "every": 0.5}, {"name": "my api"}, "junk", {"every": "x"}]})
assert [a["name"] for a in cfg["apis"]][:2] == ["my_api", "my_api_2"] and cfg["apis"][0]["every"] == 1
assert len(cfg["apis"]) == 3 and cfg["apis"][2]["every"] == 0 and cfg["apis"][2]["name"].startswith("api_")
feeds = Feeds(None, None)
asyncio.run(feeds.start())
assert feeds.status() is None, "the extension list calls status() on every extension"


class Host:
    state, published = {}, {}

    def __init__(self, apis):
        self.deck = {"pages": [], "apis": apis}

    def set_state(self, key, value):
        self.published[key] = value


async def manual():
    calls = []
    host = Host([{"id": "1", "name": "hook", "url": "u", "manual": True, "open": True},
                 {"id": "2", "name": "off", "url": "u", "manual": True, "enabled": False}, {"id": "3", "name": "data", "url": "u"}])
    f = Feeds(host, None)
    await f.start()

    async def answer(source):
        calls.append(source["name"])
        return {"status": 500 if source["name"] == "data" else 201, "ms": 3, "data": {"ok": 1}, "text": "", "size": 6, "headers": {}}

    f.request = answer
    for _ in range(3):
        await f.poll()
    f.due = {k: 0 for k in f.due}
    await f.poll()
    await asyncio.sleep(0)
    assert "hook" not in calls, "a manual request never runs by itself"
    await f.refresh()
    assert "hook" not in calls and calls.count("data") == 2
    await f.run("hook")
    assert calls[-1] == "hook" and host.published["api"]["hook"] == {"ok": 1} and host.published["api_status"]["hook"]["status"] == 201
    for name, word in (("off", "turned off"), ("nope", "nope"), ("data", "500")):
        try:
            await f.run(name)
            raise AssertionError(name)
        except (ValueError, RuntimeError) as e:
            assert word in str(e), e


asyncio.run(manual())

from dashhub.builtin.feeds import limits  # noqa: E402

got = limits({"timeout": 999, "value_kb": "x", "script_seconds": 0.01, "open_gap": True})
assert got["timeout"] == 300 and got["value_kb"] == 150 and got["script_seconds"] == 0.1 and got["open_gap"] == 10 and limits() == limits(None)
try:
    script({}, "while (true) {}", {**limits(), "script_seconds": 0.2})
    raise AssertionError("no timeout")
except ValueError as e:
    assert "0.2 s" in str(e), e


async def small():
    host = Host([{"id": "1", "name": "big", "url": "u"}])
    host.settings = {"api_limits": {"value_kb": 10}}
    f = Feeds(host, None)
    await f.start()

    async def answer(source):
        return {"status": 200, "ms": 1, "data": "x" * 20_000, "text": "", "size": 20_000, "headers": {}}

    f.request = answer
    await f.fetch(host.deck["apis"][0])
    assert "10 KB" in f.health["big"]["error"]


asyncio.run(small())

async def leaks():
    import aiohttp
    import logging
    import socket
    from dashhub.builtin.feeds import Safe, explain

    canary = "CANARY_tok_9f3a"
    seen = []

    class Tap(logging.Handler):
        def emit(self, record):
            seen.append(record.getMessage())

    tap = Tap()
    logging.getLogger().addHandler(tap)
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        closed = probe.getsockname()[1]
    host = Host([{"id": "1", "name": "bad", "url": f"http://[bad/{canary}", "headers": f'{{"Authorization": "Bearer {canary}"}}'},
                 {"id": "2", "name": "refused", "url": f"http://127.0.0.1:{closed}/hook/{canary}?key={canary}", "method": "POST", "body": canary},
                 {"id": "3", "name": "slow", "url": f"http://127.0.0.1:{closed}/{canary}"},
                 {"id": "4", "name": "headers", "url": "http://127.0.0.1", "headers": canary}])
    f = Feeds(host, None)
    await f.start()
    host.http = aiohttp.ClientSession()
    for source in host.deck["apis"][:2] + host.deck["apis"][3:]:
        await f.fetch(source)
    await host.http.close()
    real = f.request

    async def slow(source):
        raise asyncio.TimeoutError(f"timed out on http://x/{canary}")

    f.request = slow
    await f.fetch(host.deck["apis"][2])
    f.request = real
    errors = {k: v["error"] for k, v in f.health.items()}
    assert len(errors) == 4 and all(e and len(e) < 100 for e in errors.values()), errors
    assert errors["bad"] != errors["refused"] != errors["slow"], errors
    for rendered in (str(errors), str(host.published), "".join(seen)):
        assert canary not in rendered, rendered
    for e in (aiohttp.InvalidURL(f"http://x/{canary}"), aiohttp.ClientConnectorError(None, OSError(f"{canary}")), ValueError(canary),
              RuntimeError(f"https://h/{canary}"), aiohttp.ClientResponseError(None, (), message=canary)):
        assert canary not in explain(e) and explain(e), e
    assert explain(Safe("shown as written")) == "shown as written"
    logging.getLogger().removeHandler(tap)


asyncio.run(leaks())
print("feeds: ok")
