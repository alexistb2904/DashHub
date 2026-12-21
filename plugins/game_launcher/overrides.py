"""What the user changed about a game in the editor: its name, pictures, description and tags, a rating and a note of their
own, and the Steam game it really is. A part left empty follows what the launchers and the stores say."""

import hashlib
import re

PHOTO = re.compile(r"[0-9a-f]{24}\.(?:webp|jpg|png|gif)")
GAME = re.compile(r"\d{1,10}|[a-z][a-z0-9_]{1,15}:[^\x00-\x1f\x7f]{1,200}")
LINES = {"name": 120, "match_name": 120}
TEXTS = {"text": 2000, "note": 1000}
IMAGES = ("cover", "wide", "logo", "icon")
MAX_GAMES, MAX_TAGS = 2000, 12


def _line(value, limit):
    return " ".join(str(value or "").split())[:limit]


def _text(value, limit):
    text = re.sub(r"[\x00-\x09\x0b-\x1f\x7f]", "", str(value or "").replace("\r\n", "\n"))
    return re.sub(r"\n{3,}", "\n\n", text).strip()[:limit]


def clean(raw):
    """The changes as the editor sends them, kept in the one shape the library reads back. A game with nothing changed is left out."""
    out = {}
    for gid, entry in raw.items() if isinstance(raw, dict) else []:
        if len(out) >= MAX_GAMES or not isinstance(gid, str) or not GAME.fullmatch(gid) or not isinstance(entry, dict):
            continue
        game = {**{k: _line(entry.get(k), n) for k, n in LINES.items()}, **{k: _text(entry.get(k), n) for k, n in TEXTS.items()}}
        tags = {}
        for tag in entry.get("tags") if isinstance(entry.get("tags"), list) else []:
            if isinstance(tag, str) and _line(tag, 40):
                tags.setdefault(_line(tag, 40).casefold(), _line(tag, 40))
        game["tags"] = list(tags.values())[:MAX_TAGS]
        stars = entry.get("stars")
        game["stars"] = stars if type(stars) is int and 1 <= stars <= 5 else 0
        match = str(entry.get("match") or "")
        # a Steam game is already itself
        game["match"] = match if not gid.isdigit() and (match == "none" or re.fullmatch(r"[1-9]\d{0,9}", match)) else ""
        if not game["match"].isdigit():
            game["match_name"] = ""
        game.update({k: entry[k] for k in IMAGES if isinstance(entry.get(k), str) and PHOTO.fullmatch(entry[k])})
        game = {k: v for k, v in game.items() if v}
        if game:
            out[gid] = game
    return out


def images(games):
    return {game[k] for game in games.values() for k in IMAGES if game.get(k)}


def version(game):
    """Changes with the pictures, and with the name and Steam game they are found by, so a screen asks again for the new ones."""
    names = "|".join((game or {}).get(k, "") for k in (*IMAGES, "name", "match"))
    return hashlib.sha1(names.encode()).hexdigest()[:8] if names.strip("|") else ""
