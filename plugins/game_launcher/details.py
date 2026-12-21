"""Store pages for the games Steam doesn't sell: Epic's own catalog on this PC, GOG's and Microsoft's public store APIs, and
Steam's store when it sells the same game under the same name. None of these needs an account or a key."""

import base64
import html
import json
import re
import unicodedata
from urllib.parse import quote, urlencode, urlsplit

GOG_PRODUCT = "https://api.gog.com/products/{id}?expand=description,screenshots&locale={locale}"
GOG_GAME = "https://api.gog.com/v2/games/{id}?locale={locale}"
GOG_RATING = "https://reviews.gog.com/v1/products/{id}/averageRating?reception=verified_owner"
XBOX = ("https://displaycatalog.mp.microsoft.com/v7.0/products/lookup?alternateId=PackageFamilyName&value={family}"
        "&market={market}&languages={language}&fieldsTemplate=details")
EPIC_FREE = "https://store-site-backend-static-ipv4.ak.epicgames.com/freeGamesPromotions?locale={locale}&country={country}&allowCountries={country}"
EPIC_STORE = "https://store.epicgames.com/{lang}/p/{slug}"
SLUG = re.compile(r"[a-z0-9][a-z0-9_-]{0,120}")
STORE_HOSTS = ("www.gog.com",)
# no "@", "\" or space: a browser reads https://evil.example\@www.gog.com/ as evil.example
STORE_URL = re.compile(r"https://[a-z0-9.-]+(/[A-Za-z0-9_.~%/?&=+-]*)?")
EPIC_CONTENT = "https://store-content-ipv4.ak.epicgames.com/api/{locale}/content/products/{slug}"
WIKI = "https://{lang}.wikipedia.org/w/api.php?{query}"
# How each Wikipedia names a game's page when the plain title is taken, and the word its short description uses for one.
WIKI_GAME = {"en": ("video game", "video game"), "fr": ("jeu vidéo", "jeu vidéo"), "de": ("Computerspiel", "spiel"), "es": ("videojuego", "videojuego"),
             "it": ("videogioco", "videogioco"), "pt": ("jogo eletrônico", "jogo"), "nl": ("computerspel", "spel"), "pl": ("gra komputerowa", "gra"),
             "ru": ("игра", "игра")}
STEAM_DISCOVER = ("https://store.steampowered.com/search/results/?query&start={start}&count=50&tags={tags}&category1=998&filter=topsellers"
                  "&json=1&cc={cc}&l={language}")
# Steam's own tag numbers
DISCOVER_GENRES = {"action": 19, "adventure": 21, "rpg": 122, "strategy": 9, "simulation": 599, "puzzle": 1664, "racing": 699, "sports": 701,
                   "horror": 1667, "platformer": 1625, "shooter": 1774, "survival": 1662, "roguelike": 1716, "open_world": 1695, "story": 1742,
                   "indie": 492, "casual": 597}
DISCOVER_MODES = {"solo": 4182, "coop": 1685, "multi": 3859}
STEAM_SEARCH = "https://store.steampowered.com/api/storesearch/?term={term}&l={language}&cc=US"
IMAGE_HOSTS = (".steamstatic.com", ".akamaihd.net", ".gog-statics.com", ".gog.com", ".epicgames.com", ".unrealengine.com",
               ".s-microsoft.com", ".steamgriddb.com")
GRIDDB = "https://www.steamgriddb.com/api/v2"
GRIDDB_ART = {"cover": "/grids/game/{id}?dimensions=600x900", "wide": "/heroes/game/{id}", "logo": "/logos/game/{id}"}
MARKETS = {"en": "US", "fr": "FR", "de": "DE", "es": "ES", "it": "IT", "pt": "BR", "nl": "NL", "pl": "PL", "ru": "RU", "uk": "UA",
           "tr": "TR", "ja": "JP", "zh": "CN", "ko": "KR", "id": "ID", "nb": "NO"}


# Each store names the same features its own way: the sheet shows one set of words for all of them.
FEATURES = ("solo", "multi", "coop", "crossplay", "achievements", "cloud", "controller", "vr")
STEAM_FEATURES = {2: "solo", 1: "multi", 49: "multi", 36: "multi", 47: "multi", 9: "coop", 38: "coop", 39: "coop", 48: "coop", 27: "crossplay",
                  22: "achievements", 23: "cloud", 28: "controller", 18: "controller", 31: "vr", 53: "vr", 54: "vr"}
GOG_FEATURES = {"single": "solo", "multi": "multi", "coop": "coop", "achievements": "achievements", "cloud_saves": "cloud",
                "controller_support": "controller"}
XBOX_FEATURES = {"SinglePlayer": "solo", "XblOnlineMultiPlayer": "multi", "XblLocalMultiPlayer": "multi", "XblOnlineCoop": "coop",
                 "XblLocalCoop": "coop", "XblCrossPlatformMultiPlayer": "crossplay", "XblCrossPlatformCoop": "crossplay",
                 "XblAchievements": "achievements", "XblCloudSaves": "cloud", "VREnabled": "vr"}


def features(names, table):
    found = {table.get(n) for n in names}
    return [f for f in FEATURES if f in found]


def rating(value, count, scale=5):
    """A store's average rating, shown only once enough people gave one to mean something."""
    ok = isinstance(value, (int, float)) and 0 < value <= scale and isinstance(count, int) and count >= 10
    return {"value": round(float(value), 1), "scale": scale, "count": count} if ok else None


def image_ok(url):
    parts = urlsplit(url) if isinstance(url, str) else None
    return bool(parts) and parts.scheme == "https" and ("." + (parts.hostname or "")).endswith(IMAGE_HOSTS)


def absolute(url):
    url = str(url or "")
    return "https:" + url if url.startswith("//") else url


def plain(value, limit=600):
    text = re.sub(r"<br\s*/?>|</p>|</li>", " ", str(value or ""), flags=re.I)
    # [^<>] keeps this linear: a megabyte of "<" took minutes with [^>]
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^<>]*>", "", text))).strip()[:limit]


def sized(url, width):
    """Epic and Microsoft serve their art at full size (often 2560 px and over 1 MB) unless the address asks for a width."""
    host = urlsplit(url).hostname or ""
    if "?" in url or not host.endswith((".epicgames.com", ".unrealengine.com", ".s-microsoft.com")):
        return url
    return f"{url}?w={width}" if host.endswith(".s-microsoft.com") else f"{url}?resize=1&w={width}"


def page(text="", genres=(), released="", developer="", shots=(), cover=None, feats=(), stars=None, age="", wide=None, store=None):
    """The shape of Steam's store page in plugin.py, plus the address of a tall cover."""
    shots = [sized(s, 960) for s in dict.fromkeys(absolute(x) for x in shots) if image_ok(s)][:10]
    return {"text": plain(text), "genres": [plain(g, 40) for g in genres if g][:5], "released": plain(released, 40),
            "developer": plain(developer, 120), "score": None, "shots": shots,
            "cover": sized(absolute(cover), 600) if image_ok(absolute(cover)) else None,
            "features": [f for f in feats if f in FEATURES], "rating": stars, "age": plain(age, 20),
            "wide": sized(absolute(wide), 1280) if image_ok(absolute(wide)) else None, "store": store_ok(store)}


def store_ok(url):
    """A store page the PC may open: https on a store's own site only, since it comes from a store's answer."""
    parts = urlsplit(url) if isinstance(url, str) and STORE_URL.fullmatch(url) else None
    return url if parts and parts.scheme == "https" and parts.hostname in STORE_HOSTS else None


def same_name(name):
    return re.sub(r"[^\w]+", " ", re.sub(r"[™®©]", "", str(name or ""))).strip().casefold()


# Words a store adds after a game's title for one of its versions: "GOTY Edition", "Director's Cut", "Remastered"...
EDITION = re.compile(r"(?: (?:goty|game of the year|definitive|deluxe|complete|enhanced|ultimate|gold|special|anniversary|collectors|digital|"
                     r"standard|premium|legendary|remastered|directors cut|hd|edition|version))+$")
NAMED_EDITION = re.compile(r"(?: (?:edition|version))+$")
# Names a publisher puts before a title, which a launcher often leaves out
AUTHOR = re.compile(r"^(?:tom clancys|sid meiers) (?=\w)")
ROMAN = {"ii": "2", "iii": "3", "iv": "4", "v": "5", "vi": "6", "vii": "7", "viii": "8", "ix": "9", "xi": "11", "xii": "12", "xiii": "13",
         "xiv": "14", "xv": "15", "xvi": "16"}


def title_key(name, level=0):
    """A title the way stores write it in so many ways: accents, ™, apostrophes and "&" left out. Level 1 also drops a leading
    "The" or "Tom Clancy's", a year in brackets and a last "Edition", and reads a Roman numeral as a number. Level 2 drops every edition word."""
    # before NFKD, which spells ™ as "TM"
    text = re.sub(r"[™®©'’`]", "", str(name or ""))
    text = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c)).replace("&", " and ")
    if level:
        text = re.sub(r"\(\s*(?:19|20)\d\d\s*\)", " ", text)
    words = re.sub(r"[\W_]+", " ", text).casefold().split()
    if not level:
        return " ".join(words)
    words = [ROMAN.get(w, w) for w in words]
    words = " ".join(words[1:] if words[:1] == ["the"] and len(words) > 1 else words)
    return (EDITION if level > 1 else NAMED_EDITION).sub("", AUTHOR.sub("", words)) or words


def steam_results(found):
    items = (found.get("items") or []) if isinstance(found, dict) else []
    return [(str(i["id"]), plain(i.get("name"), 120)) for i in items if isinstance(i, dict) and i.get("type") == "app" and re.fullmatch(r"\d{1,10}", str(i.get("id", "")))]


def steam_match(found, name):
    """The app id Steam's store search gives for this name."""
    return best(steam_results(found), name)


def best(results, name):
    """The id of the (id, title) that is this game: the same title first, else the only one that differs by its edition, a "The"
    or a numeral. Two of those is no match, since a near match could be another game."""
    for level in (0, 1, 2):
        want = title_key(name, level)
        hits = list(dict.fromkeys(appid for appid, title in results if want and title_key(title, level) == want))
        if hits and (len(hits) == 1 or not level):
            return hits[0]
    return None


def griddb_match(found, name):
    """The SteamGridDB game of this name, from its search."""
    items = (found.get("data") or []) if isinstance(found, dict) and found.get("success") else []
    return best([(str(i["id"]), plain(i.get("name"), 120)) for i in items if isinstance(i, dict) and re.fullmatch(r"\d{1,10}", str(i.get("id", "")))], name)


def griddb_url(found):
    """The first picture of a SteamGridDB list, only from its own image hosts."""
    items = (found.get("data") or []) if isinstance(found, dict) and found.get("success") else []
    return next((i["url"] for i in items if isinstance(i, dict) and image_ok(i.get("url"))), None)


def steam_choices(found):
    """A Steam store search as the editor's list to pick the right game from."""
    return [{"value": appid, "label": title} for appid, title in steam_results(found) if title][:10]


def pegi(age):
    return f"PEGI {age}" if str(age) in ("3", "7", "12", "16", "18") else ""


def gog_page(product, game=None, stars=None):
    """A GOG game's page from api.gog.com: products/<id> for the text and screenshots, v2/games/<id> for the cover."""
    if not isinstance(product, dict) or not product.get("title"):
        return None
    game = game if isinstance(game, dict) else {}
    embedded, links = game.get("_embedded") or {}, game.get("_links") or {}
    shots = [s["formatter_template_url"].replace("{formatter}", "ggvgm") for s in product.get("screenshots") or []
             if isinstance(s, dict) and isinstance(s.get("formatter_template_url"), str)]
    description = product.get("description") or {}
    developers = [d.get("name") for d in embedded.get("developers") or [] if isinstance(d, dict)]
    genres = [t.get("name") for t in embedded.get("tags") or [] if isinstance(t, dict)]
    released = str(product.get("release_date") or (embedded.get("product") or {}).get("globalReleaseDate") or "")[:10]
    feats = features([f.get("id") for f in embedded.get("features") or [] if isinstance(f, dict)], GOG_FEATURES)
    stars = rating(stars.get("value"), stars.get("count")) if isinstance(stars, dict) else None
    age = pegi((embedded.get("pegiRating") or {}).get("ageRating")) if isinstance(embedded.get("pegiRating"), dict) else ""
    href = lambda key: (links.get(key) or {}).get("href") if isinstance(links.get(key), dict) else None
    return page(description.get("full") or description.get("lead") if isinstance(description, dict) else "", genres, released,
                ", ".join(d for d in developers if d), shots, href("boxArtImage"), feats, stars, age,
                href("galaxyBackgroundImage") or href("backgroundImage"), href("store"))


def xbox_page(found):
    """An Xbox game's page from Microsoft's public store catalog."""
    products = found.get("Products") or ([found["Product"]] if isinstance(found.get("Product"), dict) else []) if isinstance(found, dict) else []
    product = products[0] if products and isinstance(products[0], dict) else None
    if not product:
        return None
    props = (product.get("LocalizedProperties") or [{}])[0]
    images = [i for i in props.get("Images") or [] if isinstance(i, dict)]
    pick = lambda purpose: [i.get("Uri") for i in images if i.get("ImagePurpose") == purpose]
    market = (product.get("MarketProperties") or [{}])[0]
    info = product.get("Properties") if isinstance(product.get("Properties"), dict) else {}
    category = info.get("Categories") or [info.get("Category")]
    usage = next((u for u in market.get("UsageData") or [] if isinstance(u, dict) and u.get("AggregateTimeSpan") == "AllTime"), {})
    ratings = {str(r.get("RatingSystem")): str(r.get("RatingId") or "").rsplit(":", 1)[-1] for r in market.get("ContentRatings") or [] if isinstance(r, dict)}
    feats = features([a.get("Name") for a in info.get("Attributes") or [] if isinstance(a, dict)], XBOX_FEATURES)
    return page(props.get("ProductDescription") or props.get("ShortDescription"), category, str(market.get("OriginalReleaseDate") or "")[:10],
                props.get("DeveloperName") or props.get("PublisherName"), pick("Screenshot"), (pick("Poster") or pick("BoxArt") or [None])[0],
                feats, rating(usage.get("AverageRating"), usage.get("RatingCount")), pegi(ratings.get("PEGI")),
                (pick("SuperHeroArt") or pick("TitledHeroArt") or [None])[0])


def epic_page(item, art=None):
    """An Epic game's page from the catalog Epic's launcher or Heroic keeps on this PC. art is the launcher's own store art
    for the game (product-art-cache.json): its carousel and release date, which the catalog lacks."""
    if not isinstance(item, dict):
        return None
    meta = item.get("metadata") if isinstance(item.get("metadata"), dict) else item
    art = art if isinstance(art, dict) else {}
    images = [i for i in meta.get("keyImages") or [] if isinstance(i, dict)]
    pick = lambda *kinds: [i.get("url") for k in kinds for i in images if i.get("type") == k]
    release = [r for r in meta.get("releaseInfo") or [] if isinstance(r, dict)] if isinstance(meta.get("releaseInfo"), list) else []
    released = str((release[0].get("dateAdded") if release else None) or meta.get("creationDate") or art.get("releaseDate") or "")[:10]
    # some catalogs repeat the title as the description
    text = next((t for t in (meta.get("description"), meta.get("longDescription"))
                 if isinstance(t, str) and same_name(plain(t)) not in ("", same_name(meta.get("title")))), "")
    media = [u for u in art.get("media") or [] if isinstance(u, str)]
    shots = pick("Screenshot") + media + pick("Featured", "DieselGameBox", "OfferImageWide")
    cover = (pick("DieselGameBoxTall", "OfferImageTall") + [art.get("portraitUrl")])[0]
    custom = meta.get("customAttributes") if isinstance(meta.get("customAttributes"), dict) else {}
    wide = art.get("landscapeUrl") or (pick("DieselGameBox", "OfferImageWide", "Featured") + [None])[0]
    found = page(text, [], released, meta.get("developer") or art.get("developer"), shots, cover, ["cloud"] if custom.get("CloudSaveFolder") else [],
                 wide=wide)
    return found if found["text"] or found["cover"] else None


def slug(title):
    return same_name(title).replace(" ", "-")


def epic_slugs(text):
    """product-mapping-cache.json of the rebuilt Epic launcher: the store slug of each catalog namespace."""
    try:
        mapping = json.loads(text).get("mapping")
    except (ValueError, AttributeError):
        return {}
    return {str(k): v for k, v in mapping.items() if isinstance(v, str)} if isinstance(mapping, dict) else {}


def epic_arts(text):
    """The store art the rebuilt Epic launcher cached (product-art-cache.json), by store slug."""
    try:
        entries = json.loads(text).get("entries")
    except (ValueError, AttributeError):
        return {}
    return {str(k).rsplit(":", 1)[-1]: e["art"] for k, e in entries.items()
            if isinstance(e, dict) and isinstance(e.get("art"), dict)} if isinstance(entries, dict) else {}


def epic_catcache(data):
    """Epic's launcher keeps its catalog as base64 JSON: the items by catalog id."""
    try:
        items = json.loads(base64.b64decode(data))
    except ValueError:
        return {}
    return {str(i["id"]): i for i in items if isinstance(i, dict) and i.get("id")} if isinstance(items, list) else {}


def epic_free(data, lang="en"):
    """The games Epic gives away now and next, from its public promotions feed: title, pictures, dates and store page."""
    try:
        items = data["data"]["Catalog"]["searchStore"]["elements"]
    except (KeyError, TypeError):
        return []
    out = []
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict) or not item.get("title"):
            continue
        promos = item.get("promotions") if isinstance(item.get("promotions"), dict) else {}
        for when, key in (("now", "promotionalOffers"), ("next", "upcomingPromotionalOffers")):
            offers = [o for g in promos.get(key) or [] if isinstance(g, dict) for o in g.get("promotionalOffers") or [] if isinstance(o, dict)]
            free = [o for o in offers if (o.get("discountSetting") or {}).get("discountPercentage") == 0]
            if not free:
                continue
            images = [i for i in item.get("keyImages") or [] if isinstance(i, dict)]
            pick = lambda *kinds: next((absolute(i.get("url")) for k in kinds for i in images if i.get("type") == k and image_ok(absolute(i.get("url")))), None)
            ns = item.get("catalogNs") if isinstance(item.get("catalogNs"), dict) else {}
            mappings = [m for m in [*(ns.get("mappings") or []), *(item.get("offerMappings") or [])] if isinstance(m, dict)]
            slug = next((s for s in [item.get("productSlug"), *(m.get("pageSlug") for m in mappings)] if isinstance(s, str) and SLUG.fullmatch(s)), None)
            wide, tall = pick("OfferImageWide", "DieselStoreFrontWide", "VaultClosed"), pick("OfferImageTall", "Thumbnail", "VaultClosed")
            price = ((item.get("price") or {}).get("totalPrice") or {}) if isinstance(item.get("price"), dict) else {}
            worth = (price.get("fmtPrice") or {}).get("originalPrice") if isinstance(price.get("fmtPrice"), dict) and price.get("originalPrice") else ""
            out.append({"title": plain(item["title"], 120), "when": when, "start": iso_day(free[0].get("startDate")), "end": iso_day(free[0].get("endDate")),
                        "slug": slug, "wide": sized(wide, 960) if wide else None, "tall": sized(tall, 600) if tall else None,
                        "worth": plain(worth, 20)})
            break
    return sorted(out, key=lambda g: (g["when"] != "now", g["start"]))[:8]


def iso_day(value):
    return str(value)[:19] + "Z" if isinstance(value, str) and re.match(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d", value) else ""


def epic_content_page(data):
    """A game's page from the Epic store's own content: its about text, studio and gallery."""
    pages = [p for p in (data.get("pages") or []) if isinstance(p, dict)] if isinstance(data, dict) else []
    for item in sorted(pages, key=lambda p: p.get("type") != "productHome"):
        info = item.get("data") if isinstance(item.get("data"), dict) else {}
        about = info.get("about") if isinstance(info.get("about"), dict) else {}
        text = about.get("shortDescription") or re.sub(r"^.*?\n=+\n", "", str(about.get("description") or ""), count=1, flags=re.S)
        if not str(text).strip():
            continue
        gallery = info.get("gallery") if isinstance(info.get("gallery"), dict) else {}
        shots = [g.get("src") for g in gallery.get("galleryImages") or [] if isinstance(g, dict)]
        return page(re.sub(r"[#*_`]+", "", str(text)), [], "", about.get("developerAttribution") or "", shots)
    return None


def wiki_url(name, lang):
    lang = lang if lang in WIKI_GAME else "en"
    query = urlencode({"action": "query", "prop": "extracts|description|pageprops", "ppprop": "disambiguation", "exintro": 1, "explaintext": 1,
                       "redirects": 1, "format": "json", "titles": f"{name} ({WIKI_GAME[lang][0]})|{name}"})
    return WIKI.format(lang=lang, query=query)


def wiki_text(found, lang):
    """The opening of a game's Wikipedia article: only a page whose short description says it's a game, never a disambiguation page."""
    word = WIKI_GAME.get(lang, WIKI_GAME["en"])[1].casefold()
    pages = ((found.get("query") or {}).get("pages") or {}).values() if isinstance(found, dict) else []
    games = [p for p in pages if isinstance(p, dict) and "missing" not in p and "disambiguation" not in (p.get("pageprops") or {})
             and word in str(p.get("description") or "").casefold() and str(p.get("extract") or "").strip()]
    # the page named "<title> (video game)" is the surer match
    games.sort(key=lambda p: "(" not in str(p.get("title")))
    return plain(games[0]["extract"]) if games else ""


def merge(pages):
    """Several stores' pages of one game: the first that says something wins each part, features add up."""
    pages = [p for p in pages if isinstance(p, dict)]
    if not pages:
        return None
    out = dict(pages[0])
    for more in pages[1:]:
        out.update({k: v for k, v in more.items() if v and not out.get(k)})
    out["features"] = [f for f in FEATURES if any(f in (p.get("features") or []) for p in pages)]
    return out


def steam_ids(found):
    """The app ids of a Steam store search, read from the address of each result's picture."""
    items = found.get("items") if isinstance(found, dict) else None
    ids = [re.search(r"/apps/(\d+)/", str(i.get("logo") or "")) for i in items or [] if isinstance(i, dict)]
    return list(dict.fromkeys(m.group(1) for m in ids if m))


STEAM_FEATURED = "https://store.steampowered.com/api/featuredcategories?cc={cc}&l={language}"
STEAM_LISTS = {"new": "new_releases", "top": "top_sellers", "specials": "specials", "coming": "coming_soon"}


def steam_featured(found):
    """Steam's store front lists (new, top sellers, deals, coming soon): each game's id, name and price, games only."""
    out = {}
    for key, name in STEAM_LISTS.items():
        items = found.get(name, {}).get("items") if isinstance(found, dict) and isinstance(found.get(name), dict) else None
        games, seen = [], set()
        for i in items or []:
            appid = i.get("id") if isinstance(i, dict) else None
            if type(appid) is not int or not 0 < appid < 10**10 or appid in seen or i.get("type") not in (0, None):
                continue
            seen.add(appid)
            price = lambda v: v if type(v) is int and 0 <= v < 10**9 else None
            currency = str(i.get("currency") or "")
            games.append({"id": str(appid), "name": plain(i.get("name"))[:120], "price": price(i.get("final_price")),
                          "was": price(i.get("original_price")) if i.get("discounted") else None,
                          "discount": max(0, min(100, i.get("discount_percent"))) if type(i.get("discount_percent")) is int else 0,
                          "currency": currency if re.fullmatch(r"[A-Z]{3}", currency) else ""})
        out[key] = games[:30]
    return out


def steam_search_url(name, language):
    return STEAM_SEARCH.format(term=quote(name[:100]), language=language)
