import asyncio
import base64
import importlib.util
import json
import os
import sqlite3
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

import aiohttp
from aiohttp import web

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
spec = importlib.util.spec_from_file_location("steam_plugin", HERE / "plugin.py", submodule_search_locations=[str(HERE)])
steam = importlib.util.module_from_spec(spec)
sys.modules["steam_plugin"] = steam
spec.loader.exec_module(steam)
details, launchers = steam.details, steam.launchers

JPG = b"\xff\xd8poster"
EPIC_ITEM = {"id": "cat1", "title": "Skyward Ruins", "description": "Climb <b>floating</b> ruins.", "developer": "Cloudmade",
             "creationDate": "2021-05-04T10:00:00Z", "keyImages": [{"type": "DieselGameBox", "url": "https://cdn1.epicgames.com/wide.jpg"},
                                                                   {"type": "DieselGameBoxTall", "url": "https://cdn1.epicgames.com/tall.jpg"}]}
GOG_PRODUCT = {"title": "The Quiet Keep", "release_date": "2019-03-01T00:00:00+0200", "description": {"lead": "Short.", "full": "<p>A keep.</p><p>Quiet.</p>"},
               "screenshots": [{"formatter_template_url": "https://images.gog-statics.com/abc_{formatter}.jpg"}, {"nope": 1}]}
GOG_GAME = {"_links": {"boxArtImage": {"href": "https://images.gog-statics.com/box.jpg"}},
            "_embedded": {"developers": [{"name": "Stillwater"}], "tags": [{"name": "Strategy"}, {"name": "Indie"}], "pegiRating": {"ageRating": 12},
                          "features": [{"id": "cloud_saves"}, {"id": "single"}, {"id": "overlay"}, "bad"]}}
GOG_RATING = {"value": 4.6, "count": 14176}
XBOX = {"Products": [{"LocalizedProperties": [{"ProductDescription": "Race on coral.", "DeveloperName": "Reef Studio", "Images": [
    {"ImagePurpose": "BoxArt", "Uri": "//store-images.s-microsoft.com/box"}, {"ImagePurpose": "Poster", "Uri": "//store-images.s-microsoft.com/poster"},
    {"ImagePurpose": "Screenshot", "Uri": "//store-images.s-microsoft.com/shot1"}, {"ImagePurpose": "Screenshot", "Uri": "https://evil.example/x"}]}],
    "MarketProperties": [{"OriginalReleaseDate": "2022-02-02T00:00:00.0000000Z", "ContentRatings": [{"RatingSystem": "ESRB", "RatingId": "ESRB:E10"},
                                                                                                    {"RatingSystem": "PEGI", "RatingId": "PEGI:7"}],
                          "UsageData": [{"AggregateTimeSpan": "7Days", "AverageRating": 3.1, "RatingCount": 50},
                                        {"AggregateTimeSpan": "AllTime", "AverageRating": 4.75, "RatingCount": 2253985}]}],
    "Properties": {"Categories": ["Racing"], "Attributes": [{"Name": "XblOnlineMultiPlayer"}, {"Name": "SinglePlayer"}, {"Name": "XboxLive"}]}}]}


def parser_tests():
    assert details.plain("<p>A <b>b</b>&amp;c</p><br/>d") == "A b&c d"
    began = time.monotonic()
    assert details.plain("<" * 200000) == "<" * 600 and steam.store_page({"1": {"data": {"name": "<" * 200000}}}, "1")["name"] == "<" * 120
    assert time.monotonic() - began < 10, "stripping tags must stay linear: a store's answer can be a megabyte"
    assert details.image_ok("https://images.gog-statics.com/x.jpg") and details.image_ok("https://cdn.cloudflare.steamstatic.com/a.jpg")
    assert not details.image_ok("http://images.gog-statics.com/x.jpg") and not details.image_ok("https://gog-statics.com.evil.example/x")
    gog = details.gog_page(GOG_PRODUCT, GOG_GAME, GOG_RATING)
    assert gog == {"text": "A keep. Quiet.", "genres": ["Strategy", "Indie"], "released": "2019-03-01", "developer": "Stillwater", "score": None,
                   "shots": ["https://images.gog-statics.com/abc_ggvgm.jpg"], "cover": "https://images.gog-statics.com/box.jpg",
                   "features": ["solo", "cloud"], "rating": {"value": 4.6, "scale": 5, "count": 14176}, "age": "PEGI 12", "wide": None, "store": None}, gog
    linked = details.gog_page(GOG_PRODUCT, {**GOG_GAME, "_links": {**GOG_GAME["_links"], "backgroundImage": {"href": "https://images.gog-statics.com/bg.jpg"},
                                                                 "store": {"href": "https://www.gog.com/en/game/the_quiet_keep"}}})
    assert linked["wide"] == "https://images.gog-statics.com/bg.jpg" and linked["store"] == "https://www.gog.com/en/game/the_quiet_keep"
    assert details.store_ok("https://www.gog.com.evil.example/x") is None and details.store_ok("http://www.gog.com/x") is None
    assert details.store_ok("https://evil.example\\@www.gog.com/x") is None and details.store_ok(" https://www.gog.com/x") is None
    free = details.epic_free({"data": {"Catalog": {"searchStore": {"elements": [
        {"title": "Mystery Game", "keyImages": [{"type": "VaultClosed", "url": "https://cdn1.epicgames.com/vault.png"}],
         "promotions": {"upcomingPromotionalOffers": [{"promotionalOffers": [{"startDate": "2026-12-20T16:00:00.000Z", "endDate": "2026-12-21T16:00:00.000Z",
                                                                            "discountSetting": {"discountPercentage": 0}}]}]}},
        {"title": "Resist", "productSlug": "resist-fd05", "keyImages": [{"type": "OfferImageWide", "url": "https://cdn1.epicgames.com/w.jpg"},
                                                                       {"type": "OfferImageTall", "url": "https://evil.example/t.jpg"}],
         "promotions": {"promotionalOffers": [{"promotionalOffers": [{"startDate": "2026-12-19T16:00:00.000Z", "endDate": "2026-12-20T16:00:00.000Z",
                                                                    "discountSetting": {"discountPercentage": 0}}]}]}},
        {"title": "Half off", "productSlug": "half", "promotions": {"promotionalOffers": [{"promotionalOffers": [{"discountSetting": {"discountPercentage": 50}}]}]}},
        {"title": "Bad slug", "productSlug": "../x", "promotions": {"promotionalOffers": [{"promotionalOffers": [{"discountSetting": {"discountPercentage": 0}}]}]}},
    ]}}}})
    assert [(g["title"], g["when"], g["slug"]) for g in free] == [("Bad slug", "now", None), ("Resist", "now", "resist-fd05"), ("Mystery Game", "next", None)], free
    assert free[1]["wide"] == "https://cdn1.epicgames.com/w.jpg?resize=1&w=960" and free[1]["tall"] is None and free[1]["end"] == "2026-12-20T16:00:00Z"
    assert details.epic_free(None) == [] and details.epic_free({"data": {}}) == []
    content = {"pages": [{"type": "info", "data": {"about": {}}}, {"type": "productHome", "data": {
        "about": {"description": "About\n=====\n\nBe the **bean**.", "developerAttribution": "Mediatonic"},
        "gallery": {"galleryImages": [{"src": "https://cdn2.unrealengine.com/g1.jpg"}, {"src": "https://evil.example/x.jpg"}]}}}]}
    epic_home = details.epic_content_page(content)
    assert epic_home["text"] == "Be the bean." and epic_home["developer"] == "Mediatonic" and epic_home["shots"] == ["https://cdn2.unrealengine.com/g1.jpg?resize=1&w=960"]
    assert details.epic_content_page({"pages": [{"type": "productHome", "data": {"about": {}}}]}) is None and details.epic_content_page(None) is None
    wiki = {"query": {"pages": {"1": {"title": "Control", "pageprops": {"disambiguation": ""}, "description": "page d'homonymie", "extract": "Un mot."},
                                "2": {"title": "Control (jeu vidéo)", "description": "jeu vidéo de 2019", "extract": "Control est un jeu d'action."},
                                "-1": {"title": "Nope", "missing": ""}}}}
    assert details.wiki_text(wiki, "fr") == "Control est un jeu d'action." and details.wiki_text(wiki, "en") == "" and details.wiki_text(None, "fr") == ""
    assert "titles=Control+%28jeu+vid%C3%A9o%29%7CControl" in details.wiki_url("Control", "fr") and details.wiki_url("X", "xx").startswith("https://en.")
    merged = details.merge([None, {"text": "", "genres": ["A"], "features": ["coop"]}, {"text": "T", "genres": ["B"], "features": ["solo"]}])
    assert merged == {"text": "T", "genres": ["A"], "features": ["solo", "coop"]} and details.merge([None]) is None
    assert details.steam_ids({"items": [{"logo": "https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/3041230/a/capsule.jpg"},
                                        {"logo": "x"}, {"logo": "https://x/apps/3041230/b.jpg"}]}) == ["3041230"] and details.steam_ids(None) == []
    assert details.gog_page(GOG_PRODUCT, GOG_GAME, {"value": 5, "count": 2})["rating"] is None, "two votes are no rating"
    assert details.gog_page({}, None) is None and details.gog_page(GOG_PRODUCT, None)["cover"] is None
    xbox = details.xbox_page(XBOX)
    assert xbox["cover"] == "https://store-images.s-microsoft.com/poster?w=600" and xbox["shots"] == ["https://store-images.s-microsoft.com/shot1?w=960"]
    assert xbox["text"] == "Race on coral." and xbox["released"] == "2022-02-02" and xbox["genres"] == ["Racing"] and xbox["developer"] == "Reef Studio"
    assert xbox["rating"] == {"value": 4.8, "scale": 5, "count": 2253985} and xbox["age"] == "PEGI 7" and xbox["features"] == ["solo", "multi"], xbox
    assert details.epic_page({"title": "T", "description": "D", "customAttributes": {"CloudSaveFolder": {"value": "x"}}})["features"] == ["cloud"]
    assert details.xbox_page({"Products": []}) is None and details.xbox_page({"Product": XBOX["Products"][0]})["text"] == "Race on coral."
    epic = details.epic_page({"metadata": EPIC_ITEM})
    assert epic["cover"] == "https://cdn1.epicgames.com/tall.jpg?resize=1&w=600" and epic["text"] == "Climb floating ruins." and epic["released"] == "2021-05-04"
    assert epic["shots"] == ["https://cdn1.epicgames.com/wide.jpg?resize=1&w=960"], "the wide key art stands in for missing screenshots"
    assert details.epic_page({"description": ""}) is None
    arts = details.epic_arts(json.dumps({"entries": {"fr:skyward-ruins": {"art": {
        "portraitUrl": "https://cdn2.unrealengine.com/portrait.jpg", "releaseDate": "2023-08-09T00:00:00.000Z", "developer": "Art Dev",
        "media": ["https://cdn2.unrealengine.com/m1.jpg", "https://evil.example/m2.jpg", "https://cdn1.epicgames.com/wide.jpg"]}}, "fr:x": "nope"}}))
    assert set(arts) == {"skyward-ruins"} and details.slug("Skyward Ruins™") == "skyward-ruins" and details.epic_arts("{") == {}
    bare = {"title": "Skyward Ruins", "description": "Skyward Ruins", "longDescription": "Climb the <i>long</i> way."}
    rich = details.epic_page(bare, arts["skyward-ruins"])
    assert rich["text"] == "Climb the long way." and rich["released"] == "2023-08-09" and rich["developer"] == "Art Dev", rich
    assert rich["cover"] == "https://cdn2.unrealengine.com/portrait.jpg?resize=1&w=600"
    assert rich["shots"] == ["https://cdn2.unrealengine.com/m1.jpg?resize=1&w=960", "https://cdn1.epicgames.com/wide.jpg?resize=1&w=960"], rich["shots"]
    assert details.epic_page({"title": "Echo", "description": "Echo™"}) is None, "a description that only repeats the title is no description"
    assert details.sized("https://cdn1.epicgames.com/a.jpg?h=1", 600) == "https://cdn1.epicgames.com/a.jpg?h=1"
    assert details.sized("https://images.gog-statics.com/a.jpg", 600) == "https://images.gog-statics.com/a.jpg"
    assert details.epic_catcache(base64.b64encode(json.dumps([EPIC_ITEM, {"x": 1}]).encode()))["cat1"]["title"] == "Skyward Ruins"
    assert details.epic_catcache(b"!!") == {}
    search = {"items": [{"type": "app", "name": "Tux Kart", "id": 1}, {"type": "app", "name": "Tux Kart Deluxe™", "id": 2}]}
    assert details.steam_match(search, "Tux Kart Deluxe") == "2" and details.steam_match(search, "Tux") is None and details.steam_match(None, "x") is None
    found = lambda *names: {"items": [{"type": "app", "name": n, "id": 100 + i} for i, n in enumerate(names)]}
    assert details.steam_match(found("The Witcher 3: Wild Hunt", "The Witcher 3: Wild Hunt - Blood and Wine"), "The Witcher® 3: Wild Hunt GOTY Edition") == "100"
    assert details.steam_match(found("FINAL FANTASY VII", "FINAL FANTASY VII REMAKE"), "Final Fantasy 7") == "100"
    assert details.steam_match(found("Ori and the Blind Forest"), "Ori & the Blind Forest") == "100"
    assert details.steam_match(found("Assassin's Creed® II"), "Assassins Creed 2") == "100"
    assert details.steam_match(found("Pokémon Quest"), "Pokemon Quest") == "100" and details.steam_match(found("Prey"), "Prey (2017)") == "100"
    assert details.steam_match(found("Tom Clancy's Ghost Recon® Breakpoint", "Tom Clancy’s Ghost Recon® Breakpoint Year 1 Pass"), "Ghost Recon® Breakpoint") == "100"
    assert details.steam_match(found("Mortal Kombat 11", "Mortal Kombat 11 Ultimate"), "Mortal Kombat 11 Ultimate Edition") == "101"
    for near, name in ((("Halo: The Master Chief Collection",), "Halo"), (("Tom Clancy's Rainbow Six Siege",), "Tom Clancy's The Division"), (("Portal 2",), "Portal"), (("DOOM Eternal",), "Doom"),
                       (("Skyrim", "Skyrim Special Edition"), "Skyrim Anniversary Edition")):
        assert details.steam_match(found(*near), name) is None, f"{name} matched another game"
    assert details.steam_match({"items": [{"type": "dlc", "name": "Portal", "id": 5}]}, "Portal") is None
    assert details.steam_choices(found("Tux Kart", "")) == [{"value": "100", "label": "Tux Kart"}]
    grid = {"success": True, "data": [{"id": 9, "name": "Tiny Farm"}, {"id": "x", "name": "Tiny Farm"}]}
    assert details.griddb_match(grid, "Tiny Farm™") == "9" and details.griddb_match({**grid, "success": False}, "Tiny Farm") is None
    pictures = {"success": True, "data": [{"url": "https://evil.example/a.png"}, {"url": "https://cdn2.steamgriddb.com/grid/a.png"}]}
    assert details.griddb_url(pictures) == "https://cdn2.steamgriddb.com/grid/a.png" and details.griddb_url(None) is None

    mine = steam.overrides
    assert mine.clean({"shortcut:1": {"stars": True}, "custom:abc": {"stars": 3, "match": "0"}, "1" * 11: {"name": "x"}, "steam:": {"name": "x"},
                       "epic:a b": "x"}) == {"custom:abc": {"stars": 3}}
    long = mine.clean({"epic:a": {"text": "a\r\n\n\n\nb\x07" + "x" * 3000, "name": "n" * 500, "tags": ["Cozy", "cozy", "", 5, *map(str, range(20))]}})["epic:a"]
    assert long["text"].startswith("a\n\nbxx") and len(long["text"]) == 2000 and len(long["name"]) == 120 and long["tags"][:2] == ["Cozy", "0"] and len(long["tags"]) == 12
    assert mine.clean({"4242": {"match": "77", "match_name": "x", "cover": "../../a.jpg", "logo": "0123456789abcdef01234567.png"}}) == {
        "4242": {"logo": "0123456789abcdef01234567.png"}}, "a Steam game is matched to nothing, and a picture is a photo's name"
    assert mine.version({"match": "1"}) != mine.version({"match": "2"}) and mine.version({"stars": 3}) == ""
    assert mine.version({}) == "" and mine.version({"cover": "a"}) != mine.version({"icon": "a"})


class Host:
    def __init__(self):
        self.state, self.http, self.settings = {}, None, {"port": 9000}
        self.data = Path(os.environ["DASHHUB_DATA"])

    def set_state(self, key, value):
        self.state[key] = json.loads(json.dumps(value))

    def kick(self, *_):
        pass

    def enabled(self, plugin):
        return True

    def launchers(self, folder, *sources):
        """The launcher extensions that are on, as the library finds them. The games added to Steam follow a Steam setting."""
        steam_ext = SimpleNamespace(config={"folder": folder, "shortcuts": "shortcut" in sources})
        self.plugins = {"games": getattr(self, "plugins", {}).get("games"), "steam": steam_ext, **{s: SimpleNamespace() for s in sources if s != "shortcut"}}


async def get(route, **query):
    class Req(dict):
        pass
    req = Req(role="control")
    req.query, req.remote = query, "192.168.1.20"
    return await route(req)


async def send(route, body=None, role="admin", **query):
    class Req(dict):
        async def json(self):
            return body
    req = Req(role=role)
    req.query, req.remote = query, "192.168.1.20"
    return await route(req)


async def overrides_tests(plugin, host, ids, calls, url):
    """What the user changes about a game in the editor: kept clean, shown everywhere, and the Steam game they picked."""
    steam.HERO, steam.LOGO = url + "/img/hero/{appid}.jpg", url + "/img/logo/{appid}.png"
    body = lambda r: json.loads(r.body)
    shot, other = steam.photos.store(b"\x89PNG\r\n\x1a\n" + b"mine" * 10), steam.photos.store(b"\xff\xd8\xff" + b"gone" * 10)
    nowhere, coral, kart = ids["Nowhere Game"], ids["Coral Racers"], ids["Tux Kart Deluxe"]
    for route, args in ((plugin._save_overrides, {}), (plugin._overrides_route, {}), (plugin._steam_search, {"q": "Tux"})):
        try:
            await send(route, {}, role="control", **args)
            raise AssertionError(f"{route.__name__} answered a screen")
        except web.HTTPForbidden:
            pass
    for wrong in (None, [], {}, {"overrides": None}):
        try:
            await send(plugin._save_overrides, wrong)
            raise AssertionError(f"{wrong} was taken for a wish to lose every change")
        except web.HTTPBadRequest:
            pass
    saved = body(await send(plugin._save_overrides, {"overrides": {
        nowhere: {"name": "  Somewhere   Game ", "cover": shot, "icon": "../../etc/passwd", "tags": ["Cozy"], "stars": 9, "note": "Chapter 3",
                  "text": "My words.", "match": "4242", "match_name": "Tux Kart Deluxe"},
        coral: {"wide": other}, kart: {"match": "none", "icon": shot, "stars": 4}, "../x": {"name": "bad"}, ids["Skyward Ruins"]: {"name": ""}}}))
    assert saved["overrides"] == {nowhere: {"name": "Somewhere Game", "cover": shot, "tags": ["Cozy"], "note": "Chapter 3", "text": "My words.", "match": "4242",
                                            "match_name": "Tux Kart Deluxe"}, coral: {"wide": other}, kart: {"match": "none", "icon": shot, "stars": 4}}, saved
    assert {g["id"]: g["name"] for g in saved["games"]}[nowhere] == "Nowhere Game", "the editor sees the launcher's own name"
    shown = {g["id"]: g for g in host.state["games_library"]}
    assert shown[nowhere]["name"] == "Somewhere Game" and shown[nowhere]["auto"] == "Nowhere Game" and shown[nowhere]["art"] and "art" not in shown[ids["Skyward Ruins"]]
    assert sorted(p.name for p in plugin._own_art.iterdir()) == sorted([shot, other])
    assert json.loads((plugin.data_dir / "game-overrides.json").read_text())[coral] == {"wide": other}

    assert (await get(plugin._cover, id=nowhere)).body.endswith(b"mine")
    assert (await get(plugin._cover, id=nowhere, auto="1")).body == JPG + b"/img/steam/4242.jpg", "the Steam game the user picked gives the cover"
    assert (await get(plugin._cover, id=nowhere, wide="1")).body == JPG + b"/img/hero/4242.jpg"
    assert (await get(plugin._cover, id=nowhere, logo="1")).body == JPG + b"/img/logo/4242.png"
    assert (await get(plugin._cover, id=coral, wide="1")).body.endswith(b"gone") and (await get(plugin._cover, id=kart, icon="1")).body.endswith(b"mine")
    for missing in ({"id": nowhere, "icon": "1"}, {"id": ids["Skyward Ruins"], "logo": "1"}):
        try:
            await get(plugin._cover, **missing)
            raise AssertionError(f"a picture for {missing}")
        except web.HTTPNotFound:
            pass
    assert "&icon=1&v=" in plugin._deck_url(kart) and plugin._deck_url(ids["Skyward Ruins"]).endswith("?id=" + steam.quote(ids["Skyward Ruins"], safe=""))

    page = body(await get(plugin._details, id=nowhere, lang="en"))
    assert page["text"] == "My words." and page["genres"] == ["Cozy"] and page["note"] == "Chapter 3" and "source" not in page and "stars" not in page, page
    raw = body(await get(plugin._details, id=nowhere, lang="en", raw="1"))
    assert raw["text"] == "Karts & penguins." and raw["genres"] == ["Racing"] and "note" not in raw, raw
    asked = len(calls)
    plugin.pages = {k: v for k, v in plugin.pages.items() if not k.startswith(kart + "|")}
    kart_page = body(await get(plugin._details, id=kart, lang="en"))
    assert kart_page == {"stars": 4} and not any(c.startswith("/search") for c in calls[asked:]), "a game the user says Steam doesn't sell was looked up there"

    assert body(await send(plugin._steam_search, q="  Tux  Kart Deluxe ")) == [{"value": "4242", "label": "Tux Kart Deluxe"}]
    assert body(await send(plugin._steam_search, q="https://store.steampowered.com/app/4242/Tux/")) == [{"value": "4242", "label": "Tux Kart Deluxe"}]
    assert body(await send(plugin._steam_search, q="")) == []

    plugin.discovered = []
    try:
        await send(plugin._details, id="4242", lang="en")
        raise AssertionError("a store page for a game nobody searched")
    except web.HTTPNotFound:
        pass
    await send(plugin._steam_search, q="Tux Kart Deluxe")
    assert body(await send(plugin._details, id="4242", lang="en", raw="1"))["text"] == "Karts & penguins.", "the game just picked is previewed before it is saved"
    assert (await get(plugin._cover, id="4242", logo="1", auto="1")).body == JPG + b"/img/logo/4242.png"

    # a nickname no store knows still finds the game by the launcher's own name, and a picked match wins over the launcher's page and cover
    sky = ids["Skyward Ruins"]
    before = {g["id"]: g for g in host.state["games_library"]}[sky].get("art")
    await send(plugin._save_overrides, {"overrides": {kart: {"name": "Friday karts"}, sky: {"match": "4242"}}})
    assert (await get(plugin._cover, id=kart)).body == JPG + b"/img/steam/4242.jpg" and body(await get(plugin._details, id=kart, lang="en"))["genres"] == ["Racing"]
    steam.HERO = url + "/img/gone/steam/apps/{appid}/library_hero.jpg"
    plugin.pages = {k: v for k, v in plugin.pages.items() if not k.startswith(sky + "|")}
    assert (await get(plugin._cover, id=sky, wide="1")).body == JPG + b"/img/header/4242.jpg", "a game without a hero picture shows its header"
    assert (await get(plugin._cover, id=sky)).body == JPG + b"/img/steam/4242.jpg" and body(await get(plugin._details, id=sky, lang="en"))["text"] == "Karts & penguins."
    assert before is None and {g["id"]: g for g in host.state["games_library"]}[sky]["art"], "a screen keeps the old cover for a day"

    # Steam refuses for a while: the picked game keeps its pictures, and its page is asked again the next day
    plugin.pages = {k: v for k, v in plugin.pages.items() if not k.startswith(sky + "|")}
    plugin.store, real, steam.STORE = {}, steam.STORE, url + "/refused"
    await get(plugin._details, id=sky, lang="en")
    steam.STORE = real
    page = plugin.pages[f"{sky}|en|4"]
    assert page["keep"] == steam.MISS_KEEP and page["page"]["cover"].endswith("/4242.jpg"), page
    plugin.offline_at = 0.0

    # a page asked before the user changed the match is not kept for the new one
    plugin.pages = {k: v for k, v in plugin.pages.items() if not k.startswith(sky + "|")}
    online = plugin._online_page

    async def slow(*args):
        plugin.overrides = {**plugin.overrides, sky: {"match": "none"}}
        return await online(*args)

    before, plugin._online_page = plugin.overrides, slow
    await get(plugin._details, id=sky, lang="en")
    plugin._online_page, plugin.overrides = online, before
    assert not any(k.startswith(sky + "|") for k in plugin.pages), "the old match's page was kept"

    assert (await plugin._installed("Friday karts"))["id"] == kart == (await plugin._installed("Tux Kart Deluxe"))["id"], "a button that names the game lost it"

    # two editors open at once: each sends only what it changed
    both = await asyncio.gather(send(plugin._save_overrides, {"overrides": {coral: {"wide": other}}}), send(plugin._save_overrides, {"overrides": {sky: {"note": "Mine"}}}))
    assert {kart, coral, sky} <= set(plugin.overrides) and all(r.status == 200 for r in both), plugin.overrides
    assert (plugin._own_art / other).is_file()

    kept = body(await send(plugin._save_overrides, {"overrides": {nowhere: {"cover": shot}, kart: None, coral: None, sky: None}}))
    assert list(kept["overrides"]) == [nowhere] and [p.name for p in plugin._own_art.iterdir()] == [shot], "a picture no game uses stayed"
    shown = {g["id"]: g for g in host.state["games_library"]}
    assert shown[nowhere]["name"] == "Nowhere Game" and "auto" not in shown[nowhere]
    plugin._decorate()
    assert shown[nowhere]["name"] == "Nowhere Game"
    await send(plugin._save_overrides, {"overrides": {}})
    assert list(plugin.overrides) == [nowhere], "nothing changed, nothing lost"
    await send(plugin._save_overrides, {"overrides": {nowhere: None}})
    assert not list(plugin._own_art.iterdir())


async def main():
    parser_tests()
    calls = []

    async def fake(req):
        calls.append(req.path_qs)
        path = req.path
        if path == "/gog/products/1450000000":
            return web.json_response(GOG_PRODUCT)
        if path == "/gog/v2/games/1450000000":
            return web.json_response(GOG_GAME)
        if path == "/gog/rating/1450000000":
            return web.json_response(GOG_RATING)
        if path == "/xbox":
            return web.json_response(XBOX)
        if path == "/search":
            term = req.query["term"]
            return web.json_response({"items": [{"type": "app", "name": term, "id": 4242}] if term in ("Tux Kart Deluxe", "Resist") else []})
        if path == "/store":
            return web.json_response({"4242": {"success": True, "data": {"name": "Tux Kart Deluxe", "short_description": "Karts &amp; penguins.", "genres": [{"description": "Racing"}],
                                                                            "developers": ["Ice"], "release_date": {"date": "1 Jan 2020"},
                                                                            "categories": [{"id": 1}, {"id": 22}, {"id": 999}], "ratings": {"pegi": {"rating": "3"}}}}})
        if path == "/free":
            assert req.query["c"] == "FR" and req.query["l"] == "fr"
            return web.json_response({"data": {"Catalog": {"searchStore": {"elements": [{"title": "Resist", "productSlug": "resist-fd05",
                "price": {"totalPrice": {"originalPrice": 1999, "fmtPrice": {"originalPrice": "19,99 €"}}},
                "keyImages": [{"type": "OfferImageWide", "url": url + "/img/free-wide.jpg"}],
                "promotions": {"promotionalOffers": [{"promotionalOffers": [{"startDate": "2026-12-19T16:00:00.000Z", "endDate": "2026-12-20T16:00:00.000Z",
                                                                            "discountSetting": {"discountPercentage": 0}}]}]}}]}}}})
        if path == "/wiki":
            title = "Nowhere Game"
            return web.json_response({"query": {"pages": {"7": {"title": title, "description": "2021 video game", "extract": "A game from nowhere."}}}}
                                     if title in req.query.get("titles", "") else {"query": {"pages": {}}})
        if path == "/epic/fr/resist-fd05":
            return web.json_response({"pages": [{"type": "productHome", "data": {"about": {"shortDescription": "Resist the bugs.", "developerAttribution": "Sunset"}}}]})
        if path == "/discover" and req.query["t"] == "9":
            return web.json_response({"items": [{"logo": f"https://x/apps/{77000 + i}/c.jpg"} for i in range(40)]})
        if path == "/discover":
            return web.json_response({"items": [{"logo": "https://x/apps/4242/c.jpg"}, {"logo": "https://x/apps/9999/c.jpg"}]})
        if path == "/featured":
            item = lambda appid, name, **more: {"id": appid, "type": 0, "name": name, "final_price": 1499, "original_price": 2999, "currency": "EUR", **more}
            return web.json_response({"new_releases": {"items": [item(5550123, "Moss &amp; Moths"), item(5550123, "Moss &amp; Moths"), item("x", "Bad"),
                                                                 item(5550456, "Soundtrack", type=6)]},
                                      "top_sellers": {"items": [item(5550789, "Quiet Keep", discounted=True, discount_percent=50)]}, "status": 1})
        if path.startswith("/img/gone/"):
            raise web.HTTPNotFound()
        if path.startswith("/img/"):
            return web.Response(body=JPG + path.encode(), content_type="image/jpeg")
        raise web.HTTPNotFound()

    app = web.Application()
    app.router.add_get("/{tail:.*}", fake)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    url = f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}"
    details.GOG_PRODUCT = url + "/gog/products/{id}?locale={locale}"
    details.GOG_GAME = url + "/gog/v2/games/{id}?locale={locale}"
    details.GOG_RATING = url + "/gog/rating/{id}"
    details.XBOX = url + "/xbox?f={family}&m={market}&l={language}"
    details.STEAM_SEARCH = url + "/search?term={term}&l={language}"
    steam.STORE = url + "/store"
    steam.CDN, steam.HEADER = url + "/img/steam/{appid}.jpg", url + "/img/header/{appid}.jpg"
    real_ok = details.image_ok
    details.image_ok = lambda u: real_ok(u) or str(u).startswith(url + "/img/")
    GOG_GAME["_links"]["boxArtImage"]["href"] = url + "/img/gogbox.jpg"
    GOG_GAME["_links"]["backgroundImage"] = {"href": url + "/img/gogwide.jpg"}
    GOG_GAME["_links"]["store"] = {"href": "https://www.gog.com/en/game/the_quiet_keep"}
    details.EPIC_FREE = url + "/free?l={locale}&c={country}"
    details.WIKI = url + "/wiki?l={lang}&{query}"
    details.EPIC_CONTENT = url + "/epic/{locale}/{slug}"
    details.STEAM_DISCOVER = url + "/discover?s={start}&t={tags}&c={cc}&l={language}"
    details.STEAM_FEATURED = url + "/featured?c={cc}&l={language}"
    XBOX["Products"][0]["LocalizedProperties"][0]["Images"][1]["Uri"] = url + "/img/xboxposter.jpg"

    home = Path(tempfile.mkdtemp())
    for folder in ("sky", "keep"):
        (home / folder).mkdir()
    heroic = home / "heroic"
    legendary = heroic / "legendaryConfig" / "legendary"
    (legendary / "metadata").mkdir(parents=True)
    (legendary / "installed.json").write_text(json.dumps({"Sky": {"title": "Skyward Ruins", "install_path": str(home / "sky")}}))
    (legendary / "metadata" / "Sky.json").write_text(json.dumps({"app_name": "Sky", "metadata": {**EPIC_ITEM, "keyImages": [
        {"type": "DieselGameBoxTall", "url": url + "/img/epictall.jpg"}]}}))
    gog_store = heroic / "gog_store"
    gog_store.mkdir()
    (gog_store / "installed.json").write_text(json.dumps({"installed": [{"appName": "1450000000", "install_path": str(home / "keep")}]}))
    (gog_store / "library.json").write_text(json.dumps({"games": [{"app_name": "1450000000", "title": "The Quiet Keep"}]}))
    lutris = home / "lutris"
    lutris.mkdir()
    con = sqlite3.connect(lutris / "pga.db")
    con.execute("CREATE TABLE games (id INTEGER, name TEXT, slug TEXT, runner TEXT, installed INTEGER, lastplayed INTEGER, playtime REAL, directory TEXT)")
    con.executemany("INSERT INTO games VALUES (?, ?, ?, 'linux', 1, 0, 0, '')", [(3, "Tux Kart Deluxe", "tux-kart"), (4, "Nowhere Game", "nowhere")])
    con.commit()
    con.close()
    content = home / "XboxGames" / "Coral" / "Content"
    content.mkdir(parents=True)
    (content / "appxmanifest.xml").write_text('<Package><Identity Name="Studio.Coral" Publisher="CN=Studio"/><Properties><DisplayName>Coral Racers</DisplayName>'
                                              '<Logo>logo.png</Logo></Properties><Applications><Application Id="Game"/></Applications></Package>')
    (content / "logo.png").write_bytes(b"\x89PNG\r\n\x1a\nlogo")
    launchers.heroic_folders = lambda: [heroic]
    launchers.lutris_folders = lambda: [lutris]
    launchers.xbox_folders = lambda: [home / "XboxGames"]
    launchers.epic_folders = lambda: []
    launchers.eglv2_roots = lambda: []
    launchers.gog_registry = lambda: {}
    launchers.uninstall_entries, launchers.registry_tree = dict, lambda *a: {}
    launchers.riot_folders = launchers.amazon_folders = launchers.itch_folders = list

    host = Host()
    host.http = aiohttp.ClientSession()
    plugin = steam.Games(host, HERE)
    plugin.config = {"cdn": False}
    host.launchers(str(home / "no steam"), *steam.SOURCES)
    await plugin.start()
    await plugin.poll()
    ids = {g["name"]: g["id"] for g in host.state["games_library"]}
    assert set(ids) == {"Skyward Ruins", "The Quiet Keep", "Tux Kart Deluxe", "Nowhere Game", "Coral Racers"}, ids
    page = lambda gid, lang="en": get(plugin._details, id=gid, lang=lang)
    body = lambda r: json.loads(r.body)

    offline = body(await page(ids["Skyward Ruins"]))
    assert offline == {"text": "Climb floating ruins.", "released": "2021-05-04", "developer": "Cloudmade"}, offline
    assert body(await page(ids["The Quiet Keep"])) == {} and calls == []
    try:
        await get(plugin._cover, id=ids["Skyward Ruins"])
        raise AssertionError("asked the internet for a cover with covers off")
    except web.HTTPNotFound:
        pass
    assert (await get(plugin._cover, id=ids["Coral Racers"])).body.endswith(b"logo")
    assert calls == []

    plugin.config["cdn"] = True
    plugin.pages.clear()
    keep = body(await page(ids["The Quiet Keep"], "fr"))
    assert keep["text"] == "A keep. Quiet." and keep["developer"] == "Stillwater" and "cover" not in keep and keep["shots"] == ["https://images.gog-statics.com/abc_ggvgm.jpg"]
    assert any("locale=fr-FR" in c for c in calls)
    assert keep["rating"]["value"] == 4.6 and keep["age"] == "PEGI 12" and keep["features"] == ["solo", "cloud"], keep
    coral = body(await page(ids["Coral Racers"]))
    assert coral["text"] == "Race on coral." and coral["genres"] == ["Racing"] and any(c.startswith("/xbox?f=Studio.Coral_") for c in calls)
    kart = body(await page(ids["Tux Kart Deluxe"]))
    assert kart["text"] == "Karts & penguins." and kart["developer"] == "Ice" and kart["genres"] == ["Racing"]
    assert kart["features"] == ["multi", "achievements"] and kart["age"] == "PEGI 3", kart
    nowhere = body(await page(ids["Nowhere Game"]))
    assert nowhere == {"text": "A game from nowhere.", "source": "wikipedia"}, nowhere
    asked = len(calls)
    await page(ids["Nowhere Game"])
    assert len(calls) == asked, "a game no store knows was asked again"

    assert (await get(plugin._cover, id=ids["The Quiet Keep"])).body == JPG + b"/img/gogbox.jpg"
    assert (await get(plugin._cover, id=ids["Coral Racers"])).body == JPG + b"/img/xboxposter.jpg"
    assert (await get(plugin._cover, id=ids["Tux Kart Deluxe"])).body == JPG + b"/img/steam/4242.jpg"
    assert (await get(plugin._cover, id=ids["Skyward Ruins"])).body == JPG + b"/img/epictall.jpg"
    assert len(list(plugin._art.iterdir())) == 4

    free = body(await get(plugin._free_route, lang="fr"))
    assert [(g["title"], g["when"], g["page"], g["end"]) for g in free] == [("Resist", "now", True, "2026-12-20T16:00:00Z")] and "slug" not in free[0], free
    assert (await get(plugin._cover, id="", free="0", lang="fr")).body == JPG + b"/img/free-wide.jpg"
    assert free[0]["worth"] == "19,99 €"
    sheet = body(await get(plugin._free_details, index="0", lang="fr"))
    assert sheet["text"] == "Resist the bugs." and sheet["developer"] == "Sunset" and sheet["genres"] == ["Racing"], "Epic's own page first, Steam fills in"
    found = body(await get(plugin._discover, genre="action", mode="solo", count="3", lang="fr"))
    assert [g["id"] for g in found] == ["4242"] and found[0]["name"] == "Tux Kart Deluxe" and found[0]["genres"] == ["Racing"] and plugin.discovered == ["4242"], found
    assert any(c.startswith("/discover?") and "t=19,4182" in c for c in calls)
    assert (await get(plugin._cover, id="4242")).body == JPG + b"/img/steam/4242.jpg", "a suggested game's cover"
    asked = len(calls)
    assert body(await get(plugin._free_details, index="0", lang="fr")) == sheet and len(calls) == asked, "a free game's page was asked twice"
    assert body(await get(plugin._discover, genre="strategy", count="2")) == []
    assert len({c for c in calls if c.startswith("/store?appids=77")}) == 6, "a draw asks Steam for a few games, never the whole page of results"
    async with plugin.discovering:
        try:
            await get(plugin._discover, genre="action")
            raise AssertionError("a second draw ran while one was going")
        except web.HTTPTooManyRequests:
            pass
    assert plugin._epic_locale("fr") == "fr" and plugin._epic_locale("en") == "en-US" and plugin._epic_locale("..") == "en-US"
    await page(ids["Nowhere Game"], "..")
    assert not any("|..|" in k for k in plugin.pages), "a language nobody speaks got its own kept page"
    suggested = []
    steam.open_url = suggested.append
    await plugin.open_suggested("4242")
    assert suggested == ["steam://store/4242"]
    try:
        await plugin.open_suggested("9999")
        raise AssertionError("opened a game nobody suggested")
    except RuntimeError:
        pass
    news = body(await get(plugin._steam_list, list="new", lang="fr"))
    assert news == [{"id": "5550123", "name": "Moss & Moths", "price": 1499, "was": None, "discount": 0, "currency": "EUR", "owned": False}], news
    top = body(await get(plugin._steam_list, list="top", lang="fr"))
    assert top[0]["was"] == 2999 and top[0]["discount"] == 50
    asked = len(calls)
    assert body(await get(plugin._steam_list, list="coming", lang="fr")) == [] and len(calls) == asked, "the store front was asked twice"
    assert body(await get(plugin._steam_list, list="../x", lang="fr")) == []
    await plugin.open_suggested("5550789")
    assert suggested[-1] == "steam://store/5550789", "a game from a store front list opens in Steam"
    assert body(await get(plugin._free_details, index="9", lang="fr")) == {}
    opened = []
    steam.open_url = opened.append
    await plugin.open_free(0, "fr")
    assert opened == ["https://store.epicgames.com/fr/p/resist-fd05"], opened
    try:
        await plugin.open_free(5, "fr")
        raise AssertionError("opened a free game the feed doesn't name")
    except RuntimeError:
        pass
    assert (await get(plugin._cover, id=ids["The Quiet Keep"], wide="1")).body == JPG + b"/img/gogwide.jpg"
    assert plugin._store_url(ids["The Quiet Keep"]) == "https://www.gog.com/en/game/the_quiet_keep"
    for missing in ({"id": ids["Nowhere Game"], "wide": "1"}, {"id": "", "free": "3", "lang": "fr"}):
        try:
            await get(plugin._cover, **missing)
            raise AssertionError(f"a picture for {missing}")
        except web.HTTPNotFound:
            pass

    await overrides_tests(plugin, host, ids, calls, url)

    await host.http.close()
    await runner.cleanup()
    host.http = aiohttp.ClientSession()
    plugin.config["cdn"] = False
    assert not any(key[0] == "art" and kept for key, kept in plugin.images.items()), "a cover kept on disk does not stay in memory too"
    plugin.images.clear()
    again = steam.Games(host, HERE)
    again.config = {"cdn": False}
    await again.start()
    await again.poll()
    assert body(await get(again._details, id=ids["Coral Racers"], lang="en")) == {k: v for k, v in coral.items() if k != "shots"}
    assert (await get(again._cover, id=ids["The Quiet Keep"])).body == JPG + b"/img/gogbox.jpg"
    await host.http.close()


asyncio.run(main())
print("details: ok")
