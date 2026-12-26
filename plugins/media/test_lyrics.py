"""Lyricsfile parsing: both indent styles, and word ends filled in when lrclib leaves them out.

Run: python plugins/media/test_lyrics.py
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "server"), str(HERE.parent)]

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

from unittest import mock  # noqa: E402

with mock.patch.dict(sys.modules, {name: mock.MagicMock() for name in ("objc", "AppKit", "dashhub.macos.builtin")}):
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
