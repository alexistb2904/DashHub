"""Lyricsfile parsing: both indent styles, and word ends filled in when lrclib leaves them out.

Run: python plugins/media/test_lyrics.py
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "apps" / "server"), str(HERE.parent)]

from media.plugin import parse_lrc, parse_lyricsfile, parse_ttml  # noqa: E402

# lrclib style: sequences not indented, words without end_ms.
LRCLIB = """version: '1.0'
metadata:
  title: T
  artist: A
lines:
- text: We're no strangers
  start_ms: 19220
  end_ms: 21504
  words:
  - text: 'We''re '
    start_ms: 19220
  - text: 'no '
    start_ms: 19485
  - text: strangers
    start_ms: 19665
- text: Next
  start_ms: 23000
  words:
  - text: Next
    start_ms: 23000
"""

# Spec style: indented sequences, explicit end_ms, a plain block that must be ignored.
SPEC = """version: '1.0'
metadata:
  title: 'T'
  artist: 'A'
lines:
  - text: 'Hello world'
    start_ms: 1000
    end_ms: 2000
    words:
      - text: 'Hello '
        start_ms: 1000
        end_ms: 1400
      - text: 'world'
        start_ms: 1400
plain: |
  - text: not a line
"""

assert parse_lyricsfile(LRCLIB) == [
    [19.22, "We're no strangers", [[19.22, 19.485, "We're "], [19.485, 19.665, "no "], [19.665, 21.504, "strangers"]]],
    [23.0, "Next", [[23.0, 26.0, "Next"]]],
]
assert parse_lyricsfile(SPEC) == [[1.0, "Hello world", [[1.0, 1.4, "Hello "], [1.4, 2.0, "world"]]]]

# Apple-style TTML as lrc.red and Unison send it: syllables, a background vocal, a second singer, a line-only paragraph.
TTML = """<tt xmlns="http://www.w3.org/ns/ttml" xmlns:ttm="http://www.w3.org/ns/ttml#metadata"><body><div>
<p begin="1:02.5" end="1:04.0" ttm:agent="v1"><span begin="1:02.5" end="1:03.0">No</span><span begin="1:03.0" end="1:03.5">thing</span> <span ttm:role="x-bg"><span begin="1:03.5" end="1:04.0">(oh)</span></span></p>
<p begin="70s" end="71s" ttm:agent="v2"><span begin="70s" end="71s">Hi</span></p>
<p begin="72.000" end="74.000" ttm:agent="v1000">Line only</p>
</div></body></tt>"""

assert parse_ttml(TTML) == [
    [62.5, "Nothing (oh)", [[62.5, 63.0, "No"], [63.0, 63.5, "thing "], [63.5, 64.0, "(oh)", 1]]],
    [70.0, "Hi", [[70.0, 71.0, "Hi"]], 1],
    [72.0, "Line only", []],
]

assert parse_lrc("[ar:x]\n[00:01.50][01:00.00]Chorus\n[00:30.00]<00:30.00>Two <00:30.50>words") == [
    [1.5, "Chorus", []], [30.0, "Two words", []], [60.0, "Chorus", []]]
print("ok")

voices = []
extended = """<tt xmlns="http://www.w3.org/ns/ttml" xmlns:ttm="http://www.w3.org/ns/ttml#metadata"><body><div>
<p begin="1s" end="2s" ttm:agent="v1"><span begin="1s" end="2s">(Keep singing)</span>
<span begin="1.5s" end="4s" ttm:role="x-bg">oh <span begin="3s" end="3.5s" ttm:role="x-bg" ttm:agent="v3">yeah</span></span></p>
<p begin="2s" end="3s" ttm:agent="v2">Hold</p></div></body></tt>"""
assert parse_ttml(extended, voices) == parse_ttml(extended)
assert [(v[0], v[1], v[2], v[4], v[5]) for v in voices] == [
    (1, 2, "(Keep singing)", "lead", "v1"),
    (1.5, 4, "oh", "back", "v1"),
    (2, 3, "Hold", "duet", "v2"),
    (3, 3.5, "yeah", "back", "v3"),
]

import asyncio  # noqa: E402

from media.plugin import Media  # noqa: E402

media = Media.__new__(Media)


async def fake_get(url, params=None, as_text=False):
    if url.endswith("/search"):
        return []
    if "lrclib" in url:
        return {"syncedLyrics": "[00:01.00]Hi", "duration": 3}
    return {"lines": [{"start": 1000, "text": "Hi"}], "meta": {"level": "line"}}


media._get = fake_get
for source, name in ((media._from_lrclib, "LRCLIB"), (media._from_lrcmux, "lrcmux")):
    found = asyncio.run(source("Hi", "Me", 3))
    assert found["credit"]["name"] == name and found["credit"]["url"].startswith("https://"), name

from types import SimpleNamespace  # noqa: E402
from unittest import mock  # noqa: E402

with mock.patch.dict(sys.modules, {name: mock.MagicMock() for name in ("objc", "AppKit", "dashhub.platform.macos.builtin")}):
    from media import macos  # noqa: E402

for playing, app, scripts in ((("Music", "Spotify"), "Spotify", ["Spotify"]), (("Music",), "Music", ["Spotify", "Music"]),
                              ((), "Spotify", ["Spotify", "Music"])):
    asked = []
    with mock.patch.multiple(macos, running=lambda: ["Music", "Spotify"], find_cli=lambda: None,
                             read_player=lambda name: asked.append(name) or {"app": name, "playing": name in playing}):
        found = asyncio.run(macos.Backend(None).read("Spotify"))
    assert found["app"] == app and asked == scripts, "the other app is asked only when the preferred one does not play"


async def sites(url, params=None, as_text=False):
    if "lrc.red" in url:
        return {"hits": [{"title": "Hi", "artist": "Me", "isrc": "SHORT", "duration": 90}, {"title": "Hi (Remastered)", "artist": "Me", "isrc": "FULL", "duration": 201}]}
    if "reccobeats" in url:
        return {"content": [{"tempo": t} for t in {"FULL": (62.4, 124.9, 124.8), "4uLU6hMC": (90,)}[params["ids"]]]}
    return {"results": [{"trackName": "Hi (Remix)", "artistName": "Me", "trackTimeMillis": 90000, "primaryGenreName": "House"},
                        {"trackName": "Hi", "artistName": "Me", "trackTimeMillis": 200000, "primaryGenreName": "Soundtrack"},
                        {"trackName": "Hi", "artistName": "Me & You", "trackTimeMillis": 201000, "primaryGenreName": "R&B/Soul"}]}


async def spotify_bpm(uri):
    return 128.0


async def signed_out(uri):
    raise RuntimeError


media._get = sites
media.host = mock.Mock(plugins={}, state={})
assert asyncio.run(media._profile("Hi", "Me, You", 200)) == {"bpm": 124.8, "genre": "soundtrack r&b"}
assert asyncio.run(media._profile("Hi", "Other", 200)) is None
with mock.patch.multiple(sys.modules[type(media).__module__], PROFILE_TIMEOUT=0.05), mock.patch.object(media, "_bpm", lambda *_: asyncio.sleep(5)):
    assert asyncio.run(media._profile("Hi", "Me, You", 200)) == {"bpm": 0, "genre": "soundtrack r&b"}, "a slow tempo keeps the genre"
media.host = mock.Mock(plugins={"spotify": mock.Mock(desktop_mode=True, local=mock.Mock(bpm=spotify_bpm))},
                       state={"spotify": {"track": "Hi", "uri": "spotify:track:4uLU6hMC"}})
assert asyncio.run(media._bpm("Hi", "Me", 200)) == 128, "Spotify knows the tempo of the song it plays"
assert asyncio.run(media._bpm("Other", "Me", 200)) == 0
media.host.plugins["spotify"].local.bpm = signed_out
assert asyncio.run(media._bpm("Hi", "Me", 200)) == 90


async def timing():
    saved = {}

    async def set_config(pid, values):
        saved.update(values)

    timed = type(media)(mock.Mock(state={}, set_config=set_config), None)
    timed.config = {"lead": {"all": 0.5}, "offset": -1.2}
    await timed.start()
    assert timed.config["lead"] == {"all": -1.2} and "offset" not in timed.config, "the timing chosen before stays"
    timed.host.set_state.assert_called_with("media_lead", {"all": -1.2})
    timed.config = {"lead": {"all": 0.5, "screens": {"pc": 2}}, "offset": 1}
    await timed.start()
    assert timed.config["lead"]["screens"] == {"pc": 2}, "a timing chosen while the extension was off is kept"
    timed.config["lead"] = {"all": 0.5, "screens": {"b:192.168.1.9": 3, "b:192.168.1.20": 1, "pc": 0}}
    timed.screen_moved("b:192.168.1.8", "b:192.168.1.7")
    timed.screen_moved("b:192.168.1.9", "b:192.168.1.20")
    await asyncio.sleep(0)
    assert saved == {"lead": {"all": 0.5, "screens": {"b:192.168.1.20": 3, "pc": 0}}}, "a screen keeps its timing at its new address"


asyncio.run(timing())


async def favorite_site():
    chosen = Media.__new__(Media)
    words, line, plain = ({"lines": [[0, "x", w]], "synced": synced} for w, synced in (([[0, 1, "x"]], True), ([], True), ([], False)))
    found = {"lrclib": line, "unison": plain, "lrcred": {**words, "voices": [[0, 1, "x", [], "back", "v1"]]}, "lrcmux": None}
    for site, answer in found.items():
        async def give(*_, site=site, answer=answer):
            return answer and {**answer, "credit": site}
        setattr(chosen, f"_from_{site}", give)

    async def no_profile(*_):
        return None

    chosen._profile = no_profile

    async def credit(**config):
        chosen.config = config
        answer = await chosen._find_lyrics("x", "", 0)
        return answer["credit"], answer.get("dynamic", answer)["credit"]

    assert await credit() == ("lrcred", "lrcred"), "the most precise timing wins by default"
    assert await credit(pick="auto", sites=["lrclib"]) == ("lrcred", "lrcred")
    assert await credit(pick="order", sites=["lrclib", "lrcred"]) == ("lrclib", "lrclib"), "the favorite site wins, even without word timing"
    assert await credit(pick="order", sites=["lrcmux", "unison", "lrcred"]) == ("lrcred", "lrcred"), "lyrics without timing come last"
    assert await credit(pick="order", sites=["gone", "lrcmux"]) == ("lrclib", "lrclib"), "a site missing from the list comes after it"


asyncio.run(favorite_site())


async def one_search():
    media = Media(SimpleNamespace(set_state=lambda *_: None), {})
    media.config = {"lead": {"all": 0.5}}
    await media.start()
    asked = []

    async def find(title, *_):
        asked.append(title)
        await asyncio.sleep(0)
        return {"lines": [] if title == "none" else [[0, title, []]]}

    media._find_lyrics = find
    ask = lambda title: media.lyrics_of(title, title, "", 0)  # noqa: E731
    first, second = await asyncio.gather(ask("a"), ask("a"))
    assert first is second and asked == ["a"] and not media.searches, "two screens share one search"
    for title in ("none", "none", "b", "a", "none"):
        await ask(title)
    assert asked == ["a", "none", "b", "none"], "a known song is not searched again, one without lyrics is"
    for i in range(20):
        await ask(str(i))
    assert len(media.lyrics_cache) == 8


asyncio.run(one_search())


async def has_lyrics():
    asked, read = [], [False]
    host = SimpleNamespace(set_state=lambda *_: None, kick=lambda *_: None, usage=SimpleNamespace(reads=lambda *_, **__: read[0]))
    media = Media(host, {})
    media.config = {"lead": {"all": 0.5}}
    await media.start()
    line = [[0, "x", []]]
    answers = {"word": {"lines": line, "synced": True, "words": True}, "line": {"lines": line, "synced": True, "words": False},
               "plain": {"lines": line, "synced": False, "words": False}, "none": {"lines": [], "synced": False}}

    async def find(title, *_):
        asked.append(title)
        return answers[title]

    async def playing(_):
        return {"title": song, "artist": "", "playing": True, "pos": 0, "dur": 60}

    async def settle():
        for _ in range(5):
            await asyncio.sleep(0)

    media._find_lyrics, media._backend = find, SimpleNamespace(read=playing)
    song = "word"
    assert (await media.poll())["has_lyrics"] is None
    await settle()
    assert not asked, "nothing is searched while the deck does not read the value"
    read[0] = True
    for song, expected in (("word", "word"), ("line", "line"), ("plain", "plain"), ("none", False)):
        await media.poll()
        assert media.last["title"] == song and media.last["has_lyrics"] is None, "the value of the song before does not stay"
        await settle()
        assert (await media.poll())["has_lyrics"] == expected
        assert await media.poll() is None, "nothing new to publish"
    assert asked == ["word", "line", "plain", "none"]
    media.config["lyrics"] = False
    await media.configure()
    assert (media._has_lyrics("word", "", 60), len(asked)) == (False, 4), "the search is off"


asyncio.run(has_lyrics())
