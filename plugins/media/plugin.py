import asyncio
import contextlib
import json
import re
import statistics
import sys
import time

from aiohttp import web

from dashhub.api import LYRICS_COLORS, LYRICS_NO_CREDIT, LYRICS_STYLE, Plugin, action, field, player

def make_backend(http, changed):
    if sys.platform == "win32":
        from .gsmtc import Backend

        return Backend(changed)
    if sys.platform == "darwin":
        from .macos import Backend
    else:
        from .mpris import Backend
    return Backend(http)


HEADERS = {"User-Agent": "DashHub (https://github.com/alexistb2904/DashHub; contact@alexitb.com)", "Accept-Language": "en"}
LOOKUP_TIMEOUT = 8
PROFILE_TIMEOUT = 3
ART_TIMEOUT = 5
LYRICS_KEPT = 8
LYRICS_SITES = [["lrclib", "LRCLIB"], ["unison", "Unison"], ["lrcred", "lrc.red"], ["lrcmux", "lrcmux"]]

PLAIN, LINE_SYNC, WORD_SYNC = 0, 1, 2

TTML = "{http://www.w3.org/ns/ttml}"
TTML_META = "{http://www.w3.org/ns/ttml#metadata}"
EVERYONE_SINGS = "v1000"
BACKGROUND_ROLES = {"x-bg", "background", "backing", "x-backing"}

LRC_LINE = r"^((?:\[\d+:\d+(?:[.:]\d+)?\])+)(.*)$"
LRC_STAMP = r"\[(\d+):(\d+(?:[.:]\d+)?)\]"
LRC_WORD_TAG = r"<\d+:\d+(?:[.:]\d+)?>"

# Lyrics as the widget reads them:
#   line = [start, text, words] + [1] when a second singer sings it
#   word = [start, end, text] + [1] when it is a background vocal
# Times are in seconds. A word's text keeps the space that follows it.

def _line(start, text, words=(), duet=False):
    line = [start, text, list(words)]
    return line + [1] if duet else line

def _word(start, end, text, background=False):
    word = [start, end, text]
    return word + [1] if background else word

def _lyrics(lines, synced, credit=None):
    """`credit` is shown under the lyrics, for the sources whose terms ask for it (Unison, lrc.red)."""
    lyrics = {"lines": lines, "synced": synced}
    return {**lyrics, "credit": credit} if credit else lyrics

def _plain(text, credit=None):
    return _lyrics([_line(None, line.strip()) for line in (text or "").splitlines()], False, credit)

def _unquote(value):
    value = value.strip()
    if value.startswith('"'):
        try:
            return json.loads(value)
        except ValueError:
            return value.strip('"')
    if value.startswith("'") and value.endswith("'"):
        return value[1:-1].replace("''", "'")
    return value

def parse_lyricsfile(text):
    lines = []
    line = word = None
    in_lines = False
    line_indent = None
    for raw in text.splitlines():
        match = re.match(r"^(\s*)(- )?(\w+):\s?(.*)$", raw)
        if not match:
            continue
        indent = len(match.group(1))
        is_item = bool(match.group(2))
        key, value = match.group(3), match.group(4)

        if indent == 0 and not is_item:
            in_lines = key == "lines"
        elif not in_lines:
            continue
        elif is_item and key == "text" and line_indent in (None, indent):
            line_indent = indent
            line = {"text": _unquote(value), "words": []}
            lines.append(line)
            word = None
        elif line is None:
            continue
        elif is_item and key == "text":
            word = {"text": _unquote(value)}
            line["words"].append(word)
        elif key in ("start_ms", "end_ms") and value.strip().isdigit():
            belongs_to_word = word is not None and indent > line_indent + 2
            (word if belongs_to_word else line)[key] = int(value)

    timed = [line for line in lines if "start_ms" in line]
    out = []
    for i, line in enumerate(timed):
        next_start = timed[i + 1]["start_ms"] if i + 1 < len(timed) else line["start_ms"] + 3000
        words = _words_with_ends(line["words"], line.get("end_ms") or next_start)
        out.append(_line(line["start_ms"] / 1000, line["text"].strip(), words))
    return out

def _words_with_ends(words, line_end):
    """LRCLIB rarely gives end_ms: a word then lasts until the next one starts, and the last one until the line ends."""
    timed = [word for word in words if "start_ms" in word]
    out = []
    for i, word in enumerate(timed):
        next_start = timed[i + 1]["start_ms"] if i + 1 < len(timed) else line_end
        end = max(word["start_ms"], word.get("end_ms") or next_start)
        out.append(_word(word["start_ms"] / 1000, end / 1000, word["text"]))
    return out

def parse_lrc(text):
    """Read LRC lines. A line sung several times has several stamps."""
    out = []
    for raw in text.splitlines():
        match = re.match(LRC_LINE, raw.strip())
        if not match:
            continue
        stamps, words = match.groups()
        words = re.sub(LRC_WORD_TAG, "", words).strip()
        for minutes, seconds in re.findall(LRC_STAMP, stamps):
            out.append(_line(int(minutes) * 60 + float(seconds.replace(":", ".")), words))
    return sorted(out, key=lambda line: line[0])

def _seconds(clock):
    """A TTML time: "1:02.5", "62.5", "62.5s" or "62500ms"."""
    clock = clock.strip()
    if clock.endswith("ms"):
        return float(clock[:-2]) / 1000
    if clock.endswith("s"):
        return float(clock[:-1])
    seconds = 0.0
    for part in clock.split(":"):
        seconds = seconds * 60 + float(part)
    return seconds

def parse_ttml(text, voices=None):
    import xml.etree.ElementTree as ET

    out = []
    lead_singer = None
    paragraphs = list(ET.fromstring(text).iter(TTML + "p"))
    dynamic_lead = next((p.get(TTML_META + "agent") for p in paragraphs
                         if p.get(TTML_META + "agent") not in (None, EVERYONE_SINGS)
                         and not BACKGROUND_ROLES.intersection(p.get(TTML_META + "role", "").split())), None)
    for paragraph in paragraphs:
        if paragraph.get("begin") is None:
            continue
        words = []
        _read_spans(paragraph, words, background=False)
        if words:
            line_text = "".join(word[2] for word in words)
        else:
            line_text = re.sub(r"\s+", " ", "".join(paragraph.itertext()))
        singer = paragraph.get(TTML_META + "agent")
        lead_singer = lead_singer or singer
        duet = singer not in (None, lead_singer, EVERYONE_SINGS)
        out.append(_line(_seconds(paragraph.get("begin")), line_text.strip(), words, duet))
        if voices is not None:
            _ttml_voices(paragraph, dynamic_lead, voices)
    if voices is not None:
        voices.sort(key=lambda voice: voice[0])
    return sorted(out, key=lambda line: line[0])

def _ttml_voices(paragraph, lead_singer, voices):
    groups = []

    def visit(node, parent=None, start=None, end=None):
        begin, finish = node.get("begin"), node.get("end")
        start = _seconds(begin) if begin is not None else start
        end = _seconds(finish) if finish is not None else end
        agent = node.get(TTML_META + "agent") or (parent["agent"] if parent else lead_singer)
        role = node.get(TTML_META + "role")
        background = bool(BACKGROUND_ROLES.intersection((role or "").split())) or bool(
            not role and parent and parent["role"] == "back")
        voice = "back" if background else "duet" if agent not in (None, lead_singer, EVERYONE_SINGS) else "lead"
        group = parent
        if not parent or voice != parent["role"] or agent != parent["agent"] or background and role:
            group = {"role": voice, "agent": agent, "end": end, "parts": [], "precise": False, "declared": False}
            groups.append(group)
        group["declared"] |= bool(role)

        def append(text, timed=False):
            part = re.sub(r"\s+", " ", text or "")
            if not part.strip():
                if part and group["parts"]:
                    group["parts"][-1][2] += part
                return
            group["parts"].append([start, end, part])
            group["precise"] |= timed

        append(node.text, begin is not None and node.tag == TTML + "span")
        for child in node:
            if child.tag == TTML + "span":
                visit(child, group, start, end)
            append(child.tail)

    visit(paragraph)
    for group in groups:
        parts = group["parts"]
        if not parts:
            continue
        start = min(part[0] for part in parts)
        end = max((part[1] for part in parts if part[1] is not None), default=group["end"])
        words = [[first, last if last is not None else first, text] for first, last, text in parts] if group["precise"] else []
        text = "".join(part[2] for part in parts).strip()
        voices.append([start, end, text, words, group["role"], group["agent"], group["declared"]])

def _read_spans(element, words, background):
    for span in element.findall(TTML + "span"):
        is_background = background or span.get(TTML_META + "role") == "x-bg"
        if span.get("begin") is not None and span.find(TTML + "span") is None:
            end = span.get("end") or span.get("begin")
            words.append(_word(_seconds(span.get("begin")), _seconds(end), span.text or "", is_background))
        else:
            _read_spans(span, words, is_background)
        # Syllables of one word touch. Whitespace after a span ends the word.
        gap = re.sub(r"\s+", " ", span.tail or "")
        if gap and words:
            words[-1][2] += gap

def _simplify(text):
    """Lowercase, without punctuation or a " - Remastered" / " (Live)" suffix."""
    text = re.split(r" [-(\[]", (text or "").lower())[0]
    return re.sub(r"\W+", " ", text).strip()

def _main_artist(artist):
    return _simplify(re.split(r",|&| feat\.? | ft\.? | x ", artist or "", flags=re.I)[0])

def _same_track(hit, title, artist):
    hit_artist = _simplify(hit.get("artist"))
    same_artist = bool(hit_artist) and (_main_artist(artist) in hit_artist or hit_artist in _simplify(artist))
    return same_artist and _simplify(hit.get("title")) == _simplify(title)

def _with_duration(params, duration):
    return {**params, "duration": round(duration)} if duration else params

def _first(items, key):
    return next((item for item in items if item.get(key)), None)

class Media(Plugin):
    id = "media"
    keywords = ["Spotify", "Apple Music"]
    opt_in = sys.platform == "darwin"
    system = True
    name = "media.now_playing"
    icon = "music"
    description = "media.title_cover_art_and_playback_controls"
    interval = 1
    on_demand = shown_only = True
    credits = [
        ("LRCLIB", "https://lrclib.net"),
        ("Unison", "https://unison.betterlyrics.org"),
        ("lrc.red", "https://lrc.red"),
        ("lrcmux", "https://lrcmux.dev"),
        ("ReccoBeats", "https://reccobeats.com"),
        ("iTunes", "https://www.apple.com/itunes/"),
    ]
    settings = [
        field("prefer", "media.preferred_app", default="Music", kind="select", choices=[["Music", "Apple Music"], ["Spotify", "Spotify"]], quick=True, help="media.if_several_apps_are_playing_sound") if sys.platform == "darwin" else field("prefer", "media.preferred_app", default="Spotify", quick=True, help="media.if_several_apps_are_playing_sound"),
        *([field("mediaremote", "media.system_now_playing_helper", kind="bool", default=False,
                 help="media.system_now_playing_helper_help")] if sys.platform == "darwin" else []),
        field("ambient", "media.tint_the_whole_interface_to_match", kind="bool", default=False, quick=True),
        field(
            "lead",
            "media.lyrics_lead_time",
            kind="lead",
            default={"all": 0.5},
            min=-5,
            max=5,
            step=0.1,
            plus="media.s_early",
            minus="media.s_late",
            zero="media.no_offset",
            help="media.sound_takes_a_moment_to_come",
        ),
        field("words", "media.word_by_word_lyrics_when_available", kind="bool", default=True, quick=True),
        field(
            "whole",
            "media.whole_line_without_word_timing",
            kind="bool",
            default=False,
            quick=True,
            when="words",
            help="media.whole_line_help",
        ),
        field(
            "lyrics",
            "media.look_up_lyrics_online",
            kind="bool",
            default=True,
            quick=True,
            help="media.only_the_title_and_artist_are",
        ),
        field("pick", "media.lyrics_pick", kind="select", default="auto", when="lyrics", quick=True, choices=[
            ["auto", "media.lyrics_pick_auto"], ["order", "media.lyrics_pick_order"]]),
        field("sites", "media.lyrics_sites", kind="order", default=[site for site, _ in LYRICS_SITES], choices=LYRICS_SITES,
              when="pick=order", quick=True, help="media.lyrics_sites_help"),
    ]
    widgets = [
        player("media.player", "media.now_playing_any_app", may=["media.toggle", "media.next", "media.prev", "media.seek"],
               keywords=["musique", "music", "lecture", "titre", "morceau", "song", "player", "média", "media", "spotify"]),
        dict(type="media.lyrics", may=[], label="media.lyrics_text", icon="type", w=6, h=4, lyrics=True, fields=[LYRICS_STYLE, LYRICS_COLORS, LYRICS_NO_CREDIT]),
    ]

    def wanted(self):
        return bool(self.config.get("ambient"))

    async def start(self):
        self._backend = None
        self.last = {}
        self.sent_at = 0
        self.searches = {}
        before = self.config.pop("offset", None)
        if before is not None and self.config["lead"] == {"all": 0.5}:
            self.config["lead"] = {"all": before}
        await self.configure()

    async def stop(self):
        if self._backend and hasattr(self._backend, "reset"):
            self._backend.reset()

    async def configure(self):
        self.lyrics_cache = {}
        self.publish(self.preferred_sites, part="sites")
        self.publish(self.config["lead"], part="lead")

    def screen_moved(self, old, new):
        lead = self.config["lead"]
        if old in lead.get("screens", {}):
            screens = {new if key == old else key: seconds for key, seconds in lead["screens"].items() if key != new}
            asyncio.get_running_loop().create_task(self.host.set_config(self.id, {"lead": {**lead, "screens": screens}}))

    @property
    def backend(self):
        if self._backend is None:
            self._backend = make_backend(self.http, self.refresh)
            if hasattr(self._backend, "options"):
                self._backend.options = lambda: self.config
        return self._backend

    @property
    def prefer(self):
        return self.config.get("prefer") or ""

    def _look_again(self):
        # The player takes a moment to load the song: the reading that follows the action still finds the old one.
        asyncio.get_running_loop().call_later(0.4, self.refresh)

    async def poll(self):
        try:
            return await self._read()
        except OSError:
            self.backend.reset()
            raise

    async def _read(self):
        found = await self.backend.read(self.prefer)
        if found is None:
            state = {"has": False}
        else:
            pos, dur = found["pos"], found["dur"]
            state = {
                "has": True,
                "title": found["title"],
                "artist": found["artist"],
                "playing": found["playing"],
                "app": found.get("app") or "",
                "at": round(time.time(), 2),
                "ambient": bool(self.config.get("ambient")),
                "offset": self.config["lead"].get("all", 0.5),
                "whole": bool(self.config.get("words", True) and self.config.get("whole")),
                "pos": round(min(pos, dur) if dur else pos, 1),
                "dur": round(dur, 1),
                "has_lyrics": self._has_lyrics(found["title"], found["artist"], dur),
            }
        old = self.last
        expected = old.get("pos", 0) + (time.time() - self.sent_at if old.get("playing") else 0)
        moving = ("pos", "at")
        same = {k: v for k, v in state.items() if k not in moving} == {k: v for k, v in old.items() if k not in moving}
        if same and abs(state.get("pos", 0) - expected) < 1.5:
            return None
        self.last, self.sent_at = state, time.time()
        return state

    async def art(self, _req):
        try:
            found = await asyncio.wait_for(self.backend.art(self.prefer), ART_TIMEOUT)
        except asyncio.TimeoutError:
            found = None
        if not found:
            raise web.HTTPNotFound()
        data, kind = found
        return web.Response(body=data, content_type=kind, headers={"Cache-Control": "max-age=3600"})

    def _has_lyrics(self, title, artist, duration):
        """Either "word", "line" or "plain" (no timing), False without lyrics, None as long as nobody searched."""
        if not self.config.get("lyrics", True) or not title:
            return False
        key = f"{title}|{artist}"
        found = self.lyrics_cache.get(key)
        if found is None:
            # The song is only sent to the lyrics sites when the deck reads this value, or when a widget shows the lyrics.
            if key not in self.searches and self.host.usage.reads(self.id, "has_lyrics", strict=True):
                asyncio.create_task(self.lyrics_of(key, title, artist or "", duration)).add_done_callback(lambda _: self.refresh())
            return None
        if not found["lines"]:
            return False
        return "word" if found.get("words") else "line" if found["synced"] else "plain"

    async def lyrics(self, req):
        m = dict(req.query) if req.query.get("title") else self.last
        if not self.config.get("lyrics", True) or not m.get("title"):
            return web.json_response(_lyrics([], synced=False))
        key = f"{m['title']}|{m.get('artist')}"
        answer = await self.lyrics_of(key, m["title"], m.get("artist") or "", float(m.get("dur") or 0))
        selected = answer.get("dynamic", answer) if req.query.get("style") == "dynamic" else answer
        return web.json_response({**{k: v for k, v in selected.items() if k != "dynamic"}, "key": key})

    async def lyrics_of(self, key, title, artist, duration):
        if key not in self.lyrics_cache:
            # Several screens ask for a new song at once: one search answers them all.
            if key not in self.searches:
                self.searches[key] = asyncio.create_task(self._find_lyrics(title, artist, duration))
                self.searches[key].add_done_callback(lambda _: self.searches.pop(key, None))
            answer = await asyncio.shield(self.searches[key])
            # A song without lyrics is only kept until the next one, a service may have been down.
            kept = [(k, found) for k, found in self.lyrics_cache.items() if found["lines"] and k != key]
            self.lyrics_cache = {**dict(kept[1 - LYRICS_KEPT:]), key: answer}
        return self.lyrics_cache[key]

    @property
    def preferred_sites(self):
        return list(self.config.get("sites") or []) if self.config.get("pick") == "order" else []

    async def _find_lyrics(self, title, artist, duration):
        preferred = self.preferred_sites
        sites = sorted((site for site, _ in LYRICS_SITES), key=lambda site: preferred.index(site) if site in preferred else len(preferred))
        sources = [getattr(self, f"_from_{site}") for site in sites]
        *answers, profile = await asyncio.gather(
            *(asyncio.wait_for(source(title, artist, duration), LOOKUP_TIMEOUT) for source in sources),
            self._profile(title, artist, duration),
            return_exceptions=True,
        )
        found = [answer for answer in answers if isinstance(answer, dict) and answer["lines"]]
        if not found:
            return _lyrics([], synced=False)
        # max() keeps the first of equal levels, and sources are listed by reputation.
        best = max(found, key=self._sync_level)
        dynamic = max(found, key=lambda answer: (
            self._sync_level(answer) > PLAIN,
            any(voice[4] != "lead" for voice in answer.get("voices", ())),
            self._sync_level(answer),
            bool(answer.get("voices")),
        ))
        if preferred:
            best = dynamic = max(found, key=lambda answer: self._sync_level(answer) > PLAIN)

        def playback(answer):
            word_sync = self._sync_level(answer) == WORD_SYNC
            lines = answer["lines"] if word_sync else [[start, text, [], *duet] for start, text, _words, *duet in answer["lines"]]
            return {**{k: v for k, v in answer.items() if k != "voices"}, "lines": lines, "words": word_sync}

        result = playback(best)
        if isinstance(profile, dict):
            result["profile"] = profile
        if dynamic.get("voices"):
            voices = dynamic["voices"]
            if not self.config.get("words", True):
                voices = [[start, end, text, [], *voice] for start, end, text, _, *voice in voices]
            result["dynamic"] = {**playback(dynamic), "voices": voices, **{k: v for k, v in result.items() if k == "profile"}}
        return result

    async def _profile(self, title, artist, duration):
        """The genre and the tempo set the look of the dynamic lyrics, whatever plays the song."""
        bpm, genre = await asyncio.gather(*(asyncio.wait_for(ask(title, artist, duration), PROFILE_TIMEOUT) for ask in (self._bpm, self._genre)), return_exceptions=True)
        found = {"bpm": bpm if isinstance(bpm, (int, float)) else 0, "genre": genre if isinstance(genre, str) else ""}
        return found if any(found.values()) else None

    async def _bpm(self, title, artist, duration):
        spotify, now = self.host.plugins.get("spotify"), self.host.state.get("spotify") or {}
        uri, song = str(now.get("uri") or ""), ""
        if spotify and now.get("track") == title and uri.startswith("spotify:track:"):
            song = uri.rpartition(":")[2]
            if spotify.desktop_mode:
                with contextlib.suppress(Exception):
                    if bpm := await spotify.local.bpm(uri):
                        return bpm
        song = song or next((hit["isrc"] for hit in await self._lrcred_hits(title, artist, duration)), "")
        features = song and await self._get("https://api.reccobeats.com/v1/audio-features", {"ids": song})
        # One code covers every release of the recording, and a few of them are measured at half or twice the tempo.
        tempos = [t["tempo"] for t in (features or {}).get("content", []) if t.get("tempo")]
        return statistics.median_low(tempos) if tempos else 0

    async def _genre(self, title, artist, duration):
        found = await self._get("https://itunes.apple.com/search", {"term": f"{_main_artist(artist)} {_simplify(title)}", "entity": "song", "limit": 10}) or {}
        genres = [hit.get("primaryGenreName", "").lower() for hit in found.get("results", [])
                  if _same_track({"title": hit.get("trackName"), "artist": hit.get("artistName")}, title, artist)
                  and (not duration or abs(hit.get("trackTimeMillis", 0) / 1000 - duration) <= 4)]
        # Apple files every R&B song under this name, and most of them are not soul.
        return " ".join(dict.fromkeys(genres)).replace("r&b/soul", "r&b")

    def _sync_level(self, lyrics):
        if self.config.get("words", True) and any(line[2] for line in lyrics["lines"]):
            return WORD_SYNC
        return LINE_SYNC if lyrics["synced"] else PLAIN

    async def _get(self, url, params=None, as_text=False):
        async with self.http.get(url, params=params, headers=HEADERS) as response:
            if response.status != 200:
                return None
            return await (response.text() if as_text else response.json(content_type=None))

    async def _from_lrclib(self, title, artist, duration):
        query = {"track_name": title, "artist_name": artist}
        track = await self._get("https://lrclib.net/api/get", _with_duration(query, duration))
        if not track:
            short_title = re.split(r" [-(]", title)[0]
            results = await self._get("https://lrclib.net/api/search", {**query, "track_name": short_title}) or []
            track = _first(results, "hasWordSync") or _first(results, "syncedLyrics") or next(iter(results), None)
        if track and not track.get("hasWordSync"):
            # Another upload of the same recording may be timed word by word.
            results = await self._get("https://lrclib.net/api/search", query) or []
            length = track.get("duration") or 0
            same_length = [r for r in results if abs((r.get("duration") or 0) - length) <= 3]
            track = _first(same_length, "hasWordSync") or track
        if not track:
            return None
        credit = {"name": "LRCLIB", "url": "https://lrclib.net"}
        if track.get("hasWordSync") and track.get("lyricsfile"):
            lines = parse_lyricsfile(track["lyricsfile"])
            if lines:
                return _lyrics(lines, True, credit)
        if track.get("syncedLyrics"):
            return _lyrics(parse_lrc(track["syncedLyrics"]), True, credit)
        return _plain(track.get("plainLyrics"), credit)

    async def _from_unison(self, title, artist, duration):
        answer = await self._get(
            "https://unison.betterlyrics.org/lyrics", _with_duration({"song": title, "artist": artist}, duration)
        )
        track = (answer or {}).get("data") or {}
        text = track.get("lyrics")
        if not text:
            return None
        submitter = track.get("submitter") or {}
        credit = {
            "name": "Unison",
            "url": f"https://unison.betterlyrics.org/song/{track.get('videoId', '')}",
            "by": submitter.get("displayName"),
            "by_url": f"https://unison.betterlyrics.org/curator/{submitter.get('keyId', '')}",
        }
        if track.get("format") == "ttml":
            return self._ttml(text, credit)
        if track.get("format") == "lrc":
            return _lyrics(parse_lrc(text), True, credit)
        return _plain(text, credit)

    async def _lrcred_hits(self, title, artist, duration):
        answer = await self._get("https://lrc.red/search.json", {"q": f"{title} {artist}"})
        hits = [hit for hit in (answer or {}).get("hits", []) if _same_track(hit, title, artist)]
        if duration:
            hits = [hit for hit in hits if abs((hit.get("duration") or duration) - duration) <= 4]
            hits.sort(key=lambda hit: abs((hit.get("duration") or duration) - duration))
        return hits

    async def _from_lrcred(self, title, artist, duration):
        hits = await self._lrcred_hits(title, artist, duration)
        if not hits:
            return None
        isrc = hits[0]["isrc"]
        ttml = await self._get(f"https://lrc.red/s/{isrc}.ttml", as_text=True)
        if not ttml:
            return None
        return self._ttml(ttml, {"name": "lrc.red", "url": f"https://lrc.red/s/{isrc}"})

    @staticmethod
    def _ttml(text, credit):
        voices = []
        return {**_lyrics(parse_ttml(text, voices), True, credit), "voices": voices}

    async def _from_lrcmux(self, title, artist, duration):
        answer = await self._get(
            "https://api.lrcmux.dev/get", _with_duration({"artist": artist, "title": title}, duration)
        )
        if not answer or not answer.get("lines"):
            return None
        credit = {"name": "lrcmux", "url": "https://lrcmux.dev"}
        if (answer.get("meta") or {}).get("level") == "none":
            return _plain("\n".join(line.get("text", "") for line in answer["lines"]), credit)
        lines = []
        for line in answer["lines"]:
            if "start" not in line:
                continue
            words = [_word(w["start"] / 1000, w["end"] / 1000, w["text"]) for w in line.get("words") or []]
            lines.append(_line(line["start"] / 1000, line.get("text", ""), words))
        return _lyrics(lines, True, credit)

    def routes(self):
        return [("GET", "art", self.art), ("GET", "lyrics", self.lyrics)]

    @action("toggle", "shared.player_play_or_pause", icon="play", icon_on="pause", short="shared.player_play_or_pause", active="media.playing")
    async def toggle(self):
        await self.backend.toggle(self.prefer)

    @action("next", "shared.player_next_track", icon="next", short="media.next_text")
    async def next(self):
        await self.backend.next(self.prefer)
        self._look_again()

    @action("prev", "shared.player_previous_track", icon="prev", short="media.previous")
    async def prev(self):
        await self.backend.prev(self.prefer)
        self._look_again()

    @action(
        "seek",
        "media.go_to_a_position",
        icon="clock",
        fields=[field("pos", "media.position_in_seconds", kind="number", default=0)],
    )
    async def seek(self, pos=0):
        await self.backend.seek(self.prefer, pos)
