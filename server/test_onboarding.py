import asyncio
import contextlib
import io
import json
import os
import sys
import tempfile
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(HERE))

from aiohttp import web  # noqa: E402
from aiohttp.test_utils import make_mocked_request  # noqa: E402

from dashhub import catalogue, deck  # noqa: E402
from dashhub.host import Host  # noqa: E402
from dashhub.routes import onboarding  # noqa: E402

with contextlib.redirect_stdout(io.StringIO()):
    host = Host({"disabled": [], "opted": []})
    host.discover()
app = web.Application()
app["host"] = host
app["apps"] = []

BY_ID = {t.id: t for t in catalogue.TEMPLATES}
pages_of = lambda pack: [t for t in pack.pages if catalogue.offered(BY_ID[t], catalogue.Context(host, []))]
shown = [p for p in catalogue.PACKS if pages_of(p)]
# Whatever the catalogue holds: two profiles with a page in common, one with programs of its own, one opened by hand.
first, second = next((a, b) for a in shown for b in shown if a is not b and set(pages_of(a)) & set(pages_of(b)))
wide = max(shown, key=lambda p: len(p.apps) if p.switch else 0)
narrow = min((p for p in shown if p.switch and p.apps and p is not wide), key=lambda p: len(p.apps))
opens = lambda kind: next(p for p in shown if (p.extra or {}).get("trigger") == kind)
extra = next(t.id for t in catalogue.TEMPLATES if catalogue.offered(t, catalogue.Context(host, [])) and t.id not in {*pages_of(wide), *pages_of(narrow)})


async def apply(body):
    async def turn_on(pid, on):
        host.opted.add(pid)
        host.disabled.discard(pid)

    req = make_mocked_request("POST", "/api/admin/catalogue/apply", app=app)
    with mock.patch.object(host, "set_enabled", turn_on), mock.patch.object(host, "publish"), \
            mock.patch("aiohttp.web_request.BaseRequest.json", mock.AsyncMock(return_value=body)):
        return json.loads((await onboarding.apply_catalogue(req)).text)


async def refused(body):
    before = json.dumps(host.deck)
    try:
        await apply(body)
    except web.HTTPBadRequest:
        assert json.dumps(host.deck) == before, body
        return
    raise AssertionError(body)


async def main():
    host.set_deck(deck.empty())
    res = await apply({"templates": [], "packs": [second.id, first.id, second.id], "mode": "replace"})
    cfg, both = res["deck"], list(dict.fromkeys([*pages_of(second), *pages_of(first)]))
    assert len(cfg["pages"]) == len(both) == len({p["id"] for p in cfg["pages"]}), "a page two profiles share exists once"
    made = dict(zip(both, (p["id"] for p in cfg["pages"])))
    profiles = {p["name"]: p for p in cfg["profiles"]}
    label = catalogue.Context(host, []).label
    assert len(cfg["profiles"]) == 2 and cfg["defaultProfile"] == profiles[label(second.name)]["id"], "the first one named is the default"
    for pack in (first, second):
        assert profiles[label(pack.name)]["pages"] == [made[t] for t in pages_of(pack)], pack.id

    res = await apply({"templates": [extra], "packs": [wide.id, narrow.id], "mode": "replace"})
    small, large = res["deck"]["profiles"]
    assert small["name"] == label(narrow.name) and small["apps"] == [a.lower() for a in narrow.apps], "the profile with fewer programs is asked first"
    assert large["apps"] and res["deck"]["defaultProfile"] == large["id"]
    page = next(p["id"] for p in res["deck"]["pages"] if p["name"] == label(BY_ID[extra].name))
    assert large["pages"][-1] == page and page not in small["pages"], "a page picked alone goes with the default profile"

    night, game = opens("hours"), opens("state")
    res = await apply({"templates": [], "packs": [night.id, game.id], "mode": "replace"})
    assert [p["trigger"] for p in res["deck"]["profiles"]] == ["state", "hours"], "a game at night opens its own profile"
    assert res["deck"]["defaultProfile"] == res["deck"]["profiles"][1]["id"], "the first one picked stays the default"

    before = len(host.deck["pages"])
    res = await apply({"templates": [], "packs": [first.id], "mode": "build"})
    assert len(host.deck["pages"]) == before and len(res["profiles"]) == 1 and res["profile"] is None
    res = await apply({"templates": [extra], "mode": "replace"})
    assert len(res["deck"]["pages"]) == 1 and not res["deck"]["profiles"] and not res["deck"].get("defaultProfile")

    for bad in ({"templates": [], "packs": []}, {"templates": [extra], "packs": ["nope"]}, {"templates": [extra], "packs": first.id},
                {"templates": [extra], "packs": [["x"]]}, {"templates": [], "packs": [first.id], "profile": {}}, {"packs": [first.id]}):
        await refused({**bad, "mode": "replace"})
    with mock.patch.object(catalogue, "offered", return_value=False):
        await refused({"templates": [], "packs": [first.id], "mode": "replace"})


asyncio.run(main())
print(f"onboarding: ok ({first.id} + {second.id}, {wide.id} + {narrow.id})")
