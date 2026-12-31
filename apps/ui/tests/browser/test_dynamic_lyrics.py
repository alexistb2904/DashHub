import os
from pathlib import Path
import tempfile

from playwright.sync_api import sync_playwright

from harness import free_port, start


VOICES = [
    [1, 3.35, "We come alive", [[1, 1.28, "We "], [1.28, 1.58, "come "], [1.58, 1.85, "a"], [1.85, 3.35, "live"]], "lead", "v1"],
    [1.6, 4.5, "oh, higher", [[1.6, 2.45, "oh, "], [2.45, 4.5, "higher"]], "back", "v1"],
    [1.8, 3.3, "Take me there", [], "duet", "v2"],
    [3.35, 5, "Into the night", [], "lead", "v1"],
    [5.1, 6.45, "Run run run let it go", [], "lead", "v1"],
    [11, 13.35, "We come alive", [], "lead", "v1"],
    [13.35, 15, "Into the night", [], "lead", "v1"],
]
WORDS = {"synced": True, "words": True, "lines": [v[:1] + v[2:4] for v in VOICES if v[4] != "back"], "voices": VOICES,
         "credit": {"name": "lrc.red", "url": "https://lrc.red", "by": "someone", "by_url": "https://lrc.red/u"}}
LINE = {"synced": True, "words": False, "lines": [[1, "Rush (go)"], [2, "All the way"], [5, "Breathe out"]]}
INTRO = {"synced": True, "words": False, "lines": [[12, "After the intro"], [14, "It starts"]]}
PLAIN = {"synced": False, "lines": [[None, "A plain song"], [None, "A second line"]]}
SIM_AUDIO = """
(() => {
  const Native = window.EventSource, send = window.fetch;
  const subscriptions = window.dynamicStreams = new Set();
  let events;
  window.EventSource = class {
    static CLOSED = Native.CLOSED;
    constructor(url) {
      const source = events = new Native(url);
      const listen = source.addEventListener.bind(source);
      // An extension that changes its status reloads the list, which would drop the song made up here.
      source.addEventListener = (name, run) => { if (name !== "state") listen(name, (e) => name === "manifest" && window.songSet || run(e)); };
      return source;
    }
  };
  window.fetch = async (url, options) => {
    if (url !== "/api/audio") return send(url, options);
    if (JSON.parse(options.body).on) subscriptions.add(events);
    else subscriptions.delete(events);
    return new Response("{}");
  };
})();
"""


def media(page, pos, playing=False, title="Voices"):
    page.evaluate("""([pos, playing, title]) => {
        const { state, now } = window.DashHub;
        state.value = { ...state.value, media_lead: { all: 0 }, media: { has: true, title, artist: "Fixture", pos,
            dur: 300, at: now(), playing, app: "fixture" } };
    }""", [pos, playing, title])


def keep_media(page, shown, *args):
    page.wait_for_function(f"() => ({shown}) || !window.DashHub.state.value.media")
    media(page, *args)


def assert_centered(stage):
    displacement = stage.evaluate("""stage => {
        const lane = stage.querySelector('.dy-main:not([hidden])');
        const words = [...lane.querySelectorAll('.dy-word')];
        const left = Math.min(...words.map(word => word.offsetLeft));
        const right = Math.max(...words.map(word => word.offsetLeft + word.offsetWidth));
        const box = lane.getBoundingClientRect(), panel = stage.getBoundingClientRect();
        return box.left + (left + right) * .5 * box.width / lane.offsetWidth - (panel.left + panel.width / 2);
    }""")
    assert abs(displacement) <= 2, f"phrase layout is {displacement:.1f}px from the center"


def run():
    port = free_port()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        server = start(Path(tmp), port)
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch()
                page = browser.new_page(viewport={"width": 1024, "height": 600})
                page.set_default_timeout(6000)
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.add_init_script(SIM_AUDIO)
                page.route("**/p/media/art*", lambda route: route.fulfill(
                    content_type="image/svg+xml", body='<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20"><path fill="#42516b" d="M0 0h20v20H0z"/></svg>'))
                lyrics = {"data": WORDS}
                page.route("**/p/media/lyrics*", lambda route: route.fulfill(json=lyrics["data"]))
                base = f"http://127.0.0.1:{port}"
                page.goto(base + "/")
                page.wait_for_function("() => window.DashHub?.dynamicLyrics")
                widgets = [
                    {"id": "words", "type": "media.lyrics", "style": "dynamic", "x": 0, "y": 0, "w": 10, "h": 7},
                    {"id": "player", "type": "media.player", "style": "dynamic", "x": 10, "y": 0, "w": 6, "h": 4},
                ]
                for i, style in enumerate(("fill", "glow", "karaoke", "pop")):
                    widgets.append({"id": style, "type": "media.lyrics", "style": style,
                                    "x": i * 4, "y": 7, "w": 4, "h": 3})
                deck = page.evaluate("""(widgets) => ({
                    ...window.DashHub.deck.value,
                    pages: [{id:"music", name:"Music", icon:"music", cols:8, rows:5, widgets},
                            {id:"other", name:"Other", icon:"star", cols:8, rows:5, widgets:[]}],
                    profiles: [], defaultProfile: "",
                })""", widgets)
                response = page.request.put(base + "/api/admin/deck", data=deck)
                assert response.ok, response.text()
                page.wait_for_selector('[data-id="words"]')
                page.wait_for_selector(".boot", state="detached")
                page.wait_for_function("window.DashHub.plugins.value.some((p) => p.id === 'media' && !p.asleep)")
                page.evaluate("window.songSet = true")
                media(page, 2.05)
                stage = page.locator('[data-id="words"] .dy-stage')
                stage.wait_for()
                stage.locator(".dy-main .dy-label", has_text="alive").wait_for()
                stage.locator(".dy-partner .dy-label", has_text="Take").wait_for()
                stage.locator(".dy-partner .dy-label", has_text="there").wait_for(state="hidden")
                stage.locator('.dy-lane[data-voice="back"] .dy-label', has_text="oh,").wait_for()
                stage.locator('.dy-lane[data-voice="back"] .dy-label', has_text="higher").wait_for(state="hidden")
                assert stage.locator(".dy-meter").count() == 0
                lanes = stage.locator(".dy-lane:not([hidden])")
                positions = lanes.evaluate_all("lanes => lanes.map(lane => { const { e, f } = new DOMMatrix(getComputedStyle(lane).transform); return [e, f].map(Math.round); })")
                initial_stretch = stage.locator(".dy-main .dy-word", has=page.locator(".dy-label", has_text="alive")).evaluate(
                    "(el) => new DOMMatrix(getComputedStyle(el).transform).a")
                media(page, 3.10)
                stretch = stage.locator(".dy-main .dy-word", has=page.locator(".dy-label", has_text="alive")).evaluate(
                    "(el) => new DOMMatrix(getComputedStyle(el).transform).a")
                assert stretch > initial_stretch, (initial_stretch, stretch)
                assert lanes.evaluate_all("lanes => lanes.map(lane => { const { e, f } = new DOMMatrix(getComputedStyle(lane).transform); return [e, f].map(Math.round); })") == positions
                font = stage.locator(".dy-main:not([hidden])").evaluate("(el) => el.style.fontSize")
                media(page, 1.3)
                stage.locator('.dy-lane[data-voice="back"]:not([hidden])').wait_for(state="hidden")
                stage.locator(".dy-main .dy-label", has_text="We").wait_for()
                stage.locator(".dy-main .dy-label", has_text="alive").wait_for(state="hidden")
                assert stage.locator(".dy-main:not([hidden])").evaluate("(el) => el.style.fontSize") == font
                media(page, 1.3, True)
                stage.locator(".dy-main .dy-label", has_text="alive").wait_for()
                media(page, 2.05)
                for style in ("fill", "glow", "karaoke", "pop"):
                    page.locator(f'[data-id="{style}"] .ly.s-{style}.synced p.words').wait_for()
                saver = lambda on: page.evaluate("(on) => { if (on) document.documentElement.dataset.covered = 'clock'; else delete document.documentElement.dataset.covered; }", on)
                running = "() => document.querySelector('[data-id=words] .dy-stage').getAnimations({ subtree: true }).some(a => a.playState === 'running')"
                fill = "() => document.querySelector('[data-id=fill] p.now.words')?.textContent.trim()"
                media(page, 1.3, True)
                page.wait_for_function(running)
                saver(True)
                page.wait_for_timeout(500)
                assert page.evaluate(running), "the words still move while the screen saver fades in"
                page.wait_for_timeout(1500)
                media(page, 1.3, True)
                page.wait_for_timeout(200)
                assert not page.evaluate(running), "nothing moves behind a screen saver"
                media(page, 3.5, True)
                saver(False)
                stage.locator(".dy-main:not([hidden]) .dy-label", has_text="night").wait_for()
                page.wait_for_function(f"() => ({fill})() === 'Into the night'")

                page.evaluate("""() => {
                    const { animate } = Element.prototype, motions = window.dynamicMotions = [];
                    Element.prototype.animate = function (...args) {
                        const motion = animate.apply(this, args);
                        motions.push(motion);
                        return motion;
                    };
                }""")
                on_beat = [[at, "Few words to sing right now", [[at + i * .5, at + i * .5 + .4, word + " "] for i, word in enumerate("Few words to sing right now".split())]]
                           for at in (1, 4, 7)]
                lyrics["data"] = {"synced": True, "words": True, "profile": {"bpm": 120}, "lines": on_beat}
                beats = "() => window.dynamicMotions.some(m => !m.old && m.playState === 'running' && m.effect.getTiming().iterations === Infinity)"
                for title in ("Beat one", "Beat two"):
                    page.evaluate("() => { for (const motion of window.dynamicMotions) motion.old = true; }")
                    media(page, 1.6, True, title)
                    page.wait_for_function(beats)
                lyrics["data"] = WORDS
                media(page, 2.05)
                stage.locator(".dy-main .dy-label", has_text="alive").wait_for()
                left = page.evaluate("() => window.dynamicMotions.filter(m => m.playState === 'running' && !m.effect.target.isConnected).length")
                assert not left, f"{left} animations of the songs before still run"

                media(page, 2.05)
                for style in ("dynamic", "fill", "glow", "karaoke", "pop"):
                    tile = page.locator(f'[data-id="{"words" if style == "dynamic" else style}"]')
                    credit = tile.locator(".ly-credit")
                    credit.wait_for()
                    box, frame = credit.bounding_box(), tile.bounding_box()
                    assert box["x"] + box["width"] > frame["x"] + frame["width"] - 24, f"{style}: credit is not at the right: {box} in {frame}"
                    assert box["y"] + box["height"] > frame["y"] + frame["height"] - 20, f"{style}: credit is not at the bottom: {box} in {frame}"
                    assert credit.evaluate("(el) => parseFloat(getComputedStyle(el).fontSize)") <= 10, style
                if path := os.environ.get("DASHHUB_TEST_LYRICS_SHOT"):
                    page.screenshot(path=path)

                tile, light = page.locator('[data-id="words"]').bounding_box(), stage.bounding_box()
                assert abs(tile["y"] + tile["height"] - light["y"] - light["height"]) <= 3, f"the background stops above the credit: {light} in {tile}"

                clipped = page.locator('[data-id="player"]').evaluate("""tile => {
                    const found = [], player = tile.querySelector('.mp'), before = [tile.style.cssText, player.className];
                    for (const design of ['ambient', 'vinyl', 'classic', 'sleeve', 'ring', 'cassette', 'polaroid', 'poster', 'ticket'])
                        for (const [width, height] of [[320, 200], [540, 262], [640, 284], [900, 330], [640, 460]]) {
                            tile.style.cssText = before[0] + `;position:fixed!important;width:${width}px!important;height:${height}px!important`;
                            player.className = before[1].replace(/\\bd-\\w+/, 'd-' + design);
                            const row = player.querySelector('.mp-ctrl').getBoundingClientRect();
                            for (const button of player.querySelectorAll('.mp-btn')) {
                                const box = button.getBoundingClientRect();
                                if (box.height && (box.top < row.top - 1 || box.bottom > row.bottom + 1)) found.push([design, width, height]);
                            }
                        }
                    [tile.style.cssText, player.className] = before;
                    return found;
                }""")
                assert not clipped, f"player buttons cut: {clipped}"

                media(page, 3.72)
                stage.locator(".dy-main .dy-label", has_text="Into").wait_for()
                stage.locator(".dy-main .dy-label", has_text="night").wait_for(state="hidden")
                stage.locator('.dy-lane[data-voice="back"] .dy-label', has_text="higher").wait_for()
                media(page, 5.72)
                stage.locator(".dy-main .dy-repeat[data-phase='1'][data-effect]").first.wait_for()
                assert stage.locator(".dy-main .dy-label:visible", has_text="Run").count() == 3
                assert_centered(stage)
                media(page, 7.7)
                page.wait_for_function("() => !document.querySelector('.dy-lane:not([hidden])')")
                media(page, 2.05)
                stage.locator(".dy-main .dy-label", has_text="alive").wait_for()

                page.locator('[data-id="player"] .mp-artbtn').click()
                page.locator(".sheet.show .dy-main .dy-label", has_text="alive").wait_for()
                page.locator(".sheet.show .ly-credit").wait_for()
                box, frame = page.locator(".sheet.show .ly-credit").bounding_box(), page.locator(".sheet.show .ps").bounding_box()
                assert box["x"] + box["width"] > frame["x"] + frame["width"] - 24 and box["y"] + box["height"] > frame["y"] + frame["height"] - 20, f"sheet: {box} in {frame}"
                page.keyboard.press("Escape")
                page.locator(".sheet.show").wait_for(state="hidden")

                for style in ("dynamic", "fill"):
                    page.evaluate("""style => {
                        const { html, openSheet, widgetFor } = window.DashHub;
                        const Lyrics = widgetFor("media.lyrics");
                        openSheet(({ w }) => html`<${Lyrics} w=${w} />`, { w: { type: "media.lyrics", style, hideCredit: true } });
                    }""", style)
                    page.locator(".sheet.show .dy-main .dy-label" if style == "dynamic" else ".sheet.show .ly.s-fill p").first.wait_for()
                    assert page.locator(".sheet.show .ly-credit").count() == 0, f"{style}: the source is still there"
                    page.keyboard.press("Escape")
                    page.locator(".sheet.show").wait_for(state="hidden")

                # A badge or tabs that an extension adds to the full-screen player leave the lyrics their half.
                for kind in ("spotify", "deezer", "applemusic"):
                    page.wait_for_function("kind => window.DashHub.widgetFor(`${kind}.player`) !== undefined", arg=kind)
                    page.evaluate("""kind => {
                        const { state, now, html, openSheet, widgetFor } = window.DashHub;
                        const Player = widgetFor(`${kind}.player`);
                        state.value = { ...state.value, [kind]: { connected: true, track: "Voices", artist: "Fixture", pos: 2.05, dur: 300, at: now(), playing: false, can: ["seek"] } };
                        openSheet(({ w }) => html`<${Player} w=${w} />`, { w: { type: `${kind}.player`, style: "dynamic" } });
                    }""", kind)
                    page.locator(".sheet.show .mp-artbtn").evaluate("button => button.click()")
                    page.locator(".sheet.show .dy-main .dy-label", has_text="alive").wait_for()
                    room = page.locator(".sheet.show .dy-stage").bounding_box()
                    assert room["height"] > 400 and room["width"] > 400, f"{kind}: the lyrics are left {room}"
                    page.keyboard.press("Escape")
                    page.locator(".sheet.show").wait_for(state="hidden")

                glows = "stage => [...stage.querySelectorAll('.dy-glow')].filter(el => getComputedStyle(el).display !== 'none').length"
                assert stage.evaluate(glows) == 4
                page.evaluate("""() => {
                    const { html, openSheet, widgetFor } = window.DashHub;
                    const Lyrics = widgetFor("media.lyrics");
                    openSheet(({ w }) => html`<${Lyrics} w=${w} />`, { w: { type: "media.lyrics", style: "dynamic", lyricsColors: false } });
                }""")
                page.locator(".sheet.show .dy-main .dy-label", has_text="alive").wait_for(state="attached")
                assert page.locator(".sheet.show .dy-stage").evaluate(glows) == 0
                page.keyboard.press("Escape")
                page.locator(".sheet.show").wait_for(state="hidden")

                faintest = stage.evaluate("""async stage => {
                    const { state, now } = window.DashHub;
                    const sung = [...stage.querySelectorAll('.dy-main .dy-word[data-phase="2"]')];
                    state.value = { ...state.value, media: { ...state.value.media, playing: true, at: now() } };
                    let faintest = sung.length ? 1 : 0;
                    for (let i = 0; i < 8; i++) {
                        await new Promise(resolve => setTimeout(resolve, 10));
                        for (const word of sung) faintest = Math.min(faintest, +getComputedStyle(word).opacity);
                    }
                    return faintest;
                }""")
                assert faintest > 0.99, f"words already sung came in again when the song resumed: opacity {faintest}"
                media(page, 2.05, True)
                hidden = stage.evaluate("""async stage => {
                    const { state, now } = window.DashHub;
                    const shown = () => stage.querySelectorAll('.dy-main .dy-word:not([data-phase="0"])').length;
                    const before = shown(), media = state.value.media;
                    state.value = { ...state.value, media: { ...media, pos: media.pos + now() - media.at - .25, at: now() } };
                    await new Promise(resolve => setTimeout(resolve, 60));
                    return before - shown();
                }""")
                assert hidden <= 0, "a small correction of the position hid words already sung"
                page.wait_for_function("() => window.dynamicStreams.size === 1")
                page.evaluate("""() => {
                    for (const stream of window.dynamicStreams) for (let i = 0; i < 12; i++) {
                        stream.dispatchEvent(new MessageEvent('audio', {data: JSON.stringify(
                            ['Voices|Fixture', window.DashHub.now() + i * .125, -10, 96, 95, 55, 32, 90, 90, 91, 220, 82, 16, 77, 0, 0, 500, 0])}));
                    }
                }""")
                page.wait_for_function("() => document.querySelector('.dy-stage').dataset.mood === 'burst'")
                media(page, 4.0)
                page.wait_for_function("() => window.dynamicStreams.size === 0")
                media(page, 4.0, True)
                page.wait_for_function("() => window.dynamicStreams.size === 1")
                page.get_by_role("button", name="Other", exact=True).click()
                page.locator(".pages > .track.moving").wait_for()
                page.wait_for_function("() => window.dynamicStreams.size === 0")
                page.locator(".pages > .track:not(.moving)").wait_for()
                page.get_by_role("button", name="Music", exact=True).click()
                keep_media(page, "window.dynamicStreams.size === 1", 4.0, True)
                page.wait_for_function("() => window.dynamicStreams.size === 1")
                lyrics["data"] = INTRO
                media(page, 9, False, "Intro")
                stage.locator(".dy-interlude svg").wait_for()
                early = """([all, screens]) => { const { state } = window.DashHub; state.value = { ...state.value, media_lead: { all, screens } }; }"""
                page.evaluate(early, [0, {"pc": 4, "b:1.2.3.4": -4}])
                stage.locator(".dy-main .dy-label", has_text="After").wait_for()
                page.evaluate(early, [-1, {"b:1.2.3.4": 4}])
                stage.locator(".dy-interlude svg").wait_for()
                lyrics["data"] = LINE
                media(page, 1.67, False, "Line")
                page.locator(".dy-main .dy-label", has_text="Rush").wait_for()
                page.locator('.dy-lane[data-voice="back"] .dy-label', has_text="go").wait_for()
                reply_words = [[1, 2.4, "Stay "], [1.7, 2.05, "(oh "], [2.05, 2.6, "(yeah)) "],
                               [2.5, 2.9, "with "], [2.9, 3.4, "me"]]
                lyrics["data"] = {"synced": True, "words": True, "lines": [[1, "Stay (oh (yeah)) with me", reply_words]],
                                  "voices": [[1, 3.4, "Stay (oh (yeah)) with me", reply_words, "lead", "v1"]]}
                media(page, 1.6, False, "Backing")
                stage.locator(".dy-main .dy-label", has_text="Stay").wait_for()
                stage.locator('.dy-lane[data-voice="back"]:not([hidden])').wait_for(state="hidden")
                media(page, 1.9, False, "Backing")
                stage.locator('.dy-lane[data-voice="back"] .dy-label', has_text="oh").wait_for()
                stage.locator('.dy-lane[data-voice="back"] .dy-label', has_text="yeah").wait_for(state="hidden")
                assert stage.locator(".dy-main .dy-label:visible").all_text_contents() == ["Stay"]
                media(page, 2.1, False, "Backing")
                stage.locator('.dy-lane[data-voice="back"] .dy-label', has_text="yeah").wait_for()
                assert stage.locator(".dy-main .dy-label:visible").all_text_contents() == ["Stay"]
                media(page, 2.7, False, "Backing")
                stage.locator(".dy-main .dy-label", has_text="with").wait_for()
                stage.locator('.dy-lane[data-voice="back"] .dy-label', has_text="yeah").wait_for()
                media(page, 3.04, False, "Backing")
                stage.locator('.dy-lane[data-voice="back"]:not([hidden])').wait_for(state="hidden")

                lyrics["data"] = {"synced": True, "words": True, "lines": [
                    [1, "Stay (Hey)", [[1, 1.6, "Stay "], [1.7, 1.72, "(Hey)"]]],
                    [2, "Here we are"],
                ]}
                media(page, 1.69, False, "Short backing")
                stage.locator(".dy-main .dy-label", has_text="Stay").wait_for()
                stage.locator('.dy-lane[data-voice="back"]:not([hidden])').wait_for(state="hidden")
                media(page, 2.32, False, "Short backing")
                stage.locator(".dy-main .dy-label", has_text="Here").wait_for()
                reply = stage.locator('.dy-lane[data-voice="back"]:not([hidden])', has_text="Hey")
                reply.wait_for()
                assert float(reply.evaluate("(el) => getComputedStyle(el).opacity")) >= .5
                media(page, 2.65, False, "Short backing")
                reply.wait_for(state="hidden")
                lyrics["data"] = PLAIN
                media(page, 1.3, False, "Plain")
                page.locator('[data-id="words"] .s-dynamic p', has_text="A plain song").wait_for()
                assert stage.count() == 0

                text = "I saw you in the rain and I knew that we would go home as one"
                lyrics["data"] = {"synced": True, "lines": [[1, text + " (oh yeah)"], [7, "Next line"]]}
                media(page, 5.35, False, "Long line")
                line = stage.locator(".dy-main:not([hidden])")
                line.locator(".dy-label", has_text="one").wait_for()
                assert " ".join(line.locator(".dy-label").all_text_contents()) == text
                stage.locator('.dy-lane[data-voice="back"]:not([hidden]) .dy-label', has_text="oh").wait_for()

                dense_line = [("And ", 0, .113), ("I ", .113, .157), ("said, ", .157, .289),
                              ("'Stay ", .289, .488), ("here'", .488, .673)]
                lyrics["data"] = {"synced": True, "words": True, "lines": [
                    [at, "And I said, 'Stay here'", [[at + start, at + end, text] for text, start, end in dense_line]]
                    for at in (1, 5, 9)
                ]}
                media(page, 1.12, False, "Tight chorus")
                stage.locator('.dy-main[data-layout="anthem"] .dy-label:visible').first.wait_for()
                smallest_gap = stage.evaluate("""async stage => {
                    const { state, now } = window.DashHub;
                    let minimum = Infinity;
                    for (let i = 6; i <= 76; i += 2) {
                        state.value = { ...state.value, media: { ...state.value.media, pos: 1 + i / 100, at: now() } };
                        await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
                        const words = [...stage.querySelectorAll('.dy-main .dy-word:not([data-phase="0"]) .dy-label')];
                        for (let j = 1; j < words.length; j++) {
                            const left = words[j - 1].getBoundingClientRect(), right = words[j].getBoundingClientRect();
                            if (words[j - 1].closest('.dy-row, .dy-part') === words[j].closest('.dy-row, .dy-part'))
                                minimum = Math.min(minimum, right.left - left.right);
                        }
                    }
                    return minimum;
                }""")
                assert 4 <= smallest_gap < float("inf"), f"only {smallest_gap:.1f}px between adjacent animated words"

                rapid = "I think we can make it there by morning".split()
                lyrics["data"] = {"synced": True, "words": True, "lines": [
                    [1, " ".join(rapid), [[1 + i * .2, 1 + (i + 1) * .2, word] for i, word in enumerate(rapid)]],
                ]}
                media(page, 3.08, False, "Flat rhythmic line")
                line = stage.locator('.dy-main[data-layout="rhythm"]:not([hidden])')
                line.locator(".dy-label", has_text="morning").wait_for()
                offsets = line.locator(".dy-word:visible").evaluate_all(
                    "words => words.map(word => new DOMMatrix(getComputedStyle(word).transform).m42)")
                assert len(offsets) == len(rapid)
                assert max(offsets) - min(offsets) < 1, offsets

                lyrics["data"] = {"synced": True, "words": True, "lines": [
                    [at, f"Tonight {i}", [[at, at + 1.1, "Tonight "], [at + 1.1, at + 1.4, str(i)]]]
                    for i, at in enumerate(range(1, 190, 3))
                ]}
                accents = page.evaluate("""async data => {
                    const { planLyrics, pickAccent } = await import('/ext/_shared/dynamic-lyrics.js');
                    const cues = planLyrics(data).cues;
                    const passes = Object.fromEntries(cues.map(cue => [cue.words[0].effect, [cue.start, cue.end]]));
                    const audio = cues.find(({words}) => {
                        const strong = pickAccent(words[0].seed, 'strong');
                        return strong !== words[0].effect && ['stamp','stack','outline','duotone','hollow'].includes(strong);
                    });
                    const last = cues[cues.length - 1];
                    return { passes, audio: [audio.start, pickAccent(audio.words[0].seed, 'strong')],
                        ending: [last.end, last.words[0].effect] };
                }""", lyrics["data"])
                for effect in ("outline", "stamp", "cut", "stack", "hollow", "fold", "duotone", "neon", "glitch", "cut"):
                    at, end = accents["passes"][effect]
                    media(page, at + .08, False, "Accents")
                    word = stage.locator(f'.dy-main .dy-word[data-effect="{effect}"]', has_text="Tonight")
                    word.wait_for()
                    assert stage.locator(".dy-main .dy-label:visible").all_text_contents() == ["Tonight"]
                    treatment = word.evaluate("""word => {
                      const label = getComputedStyle(word.querySelector('.dy-label'));
                      const echo = word.querySelector('.dy-echo');
                      return {
                        outline: !echo.hidden && getComputedStyle(echo).webkitTextStrokeWidth !== '0px',
                        neon: label.textShadow.split('rgb').length > 2 && label.textShadow.includes(' 0px 0px '),
                        glitch: !echo.hidden && getComputedStyle(echo).zIndex === '-1',
                        stamp: getComputedStyle(word, '::before').content !== 'none',
                        cut: !echo.hidden && label.clipPath !== 'none' && getComputedStyle(echo).clipPath !== 'none',
                        stack: label.textShadow !== 'none' && !label.textShadow.includes(' 0px 0px '),
                        hollow: label.webkitTextStrokeWidth !== '0px',
                        fold: label.transform.startsWith('matrix3d'),
                        duotone: label.backgroundImage.startsWith('linear-gradient'),
                      };
                    }""")
                    assert treatment[effect] and sum(treatment.values()) == 1, treatment
                    if effect == "duotone":
                        tail = word.evaluate("word => (word.querySelector('.dy-label').getBoundingClientRect().bottom - word.getBoundingClientRect().bottom) / parseFloat(getComputedStyle(word).fontSize)")
                        assert tail > 0.2, f"the tail of the g is cut: {tail:.2f}em under the line"
                    media(page, end - .08, False, "Accents")
                    word.locator("xpath=self::*[@data-phase='2']").wait_for()
                    assert len(stage.locator(".dy-main .dy-label:visible").all_text_contents()) == 2

                end, effect = accents["ending"]
                word = stage.locator(f'.dy-main .dy-word[data-effect="{effect}"]', has_text="Tonight")
                media(page, end - .08, False, "Accents")
                word.wait_for()
                media(page, end + .04, False, "Accents")
                word.wait_for(state="hidden")

                at, expected = accents["audio"]
                media(page, at - .75, True, "Audio accents")
                page.wait_for_function("() => window.dynamicStreams.size === 1")
                page.evaluate("""() => {
                    const stamp = window.DashHub.now();
                    for (const stream of window.dynamicStreams) for (let i = 0; i < 7; i++) {
                        stream.dispatchEvent(new MessageEvent('audio', {data: JSON.stringify(
                            ['Audio accents|Fixture', stamp + i * .125, -10, 98, 90, 55, 32, 90, 90, 95, 220, 82, 16, 77, 0, 0, 0, 0])}));
                    }
                }""")
                word = stage.locator(f'.dy-main .dy-word[data-effect="{expected}"]', has_text="Tonight")
                word.wait_for()
                page.evaluate("""() => {
                    const stamp = window.DashHub.now() + .04;
                    for (const stream of window.dynamicStreams) for (let i = 0; i < 6; i++) {
                        stream.dispatchEvent(new MessageEvent('audio', {data: JSON.stringify(
                            ['Audio accents|Fixture', stamp + i * .125, -34, 20, 20, 52, 23, 3, 6, 20, 0, 0, 0, 0, 0, 0, 0, 0])}));
                    }
                }""")
                stage.locator("xpath=self::*[@data-mood='hush']").wait_for()
                word.wait_for()
                media(page, at + .12, False, "Audio accents")
                word.wait_for()
                media(page, at - .1, False, "Audio accents")
                word.wait_for(state="hidden")
                media(page, at + .12, False, "Audio accents")
                word.wait_for()

                split_lines = []
                for i in range(60):
                    start_at = i * 5
                    line = f"Way {i} through the light"
                    split_lines.append([start_at, line, [[start_at + j * .4, start_at + (j + 1) * .4, word]
                                                         for j, word in enumerate(line.split())]])
                lyrics["data"] = {"synced": True, "words": True, "lines": split_lines}
                examples = page.evaluate("""async (data) => {
                    const { planLyrics } = await import('/ext/_shared/dynamic-lyrics.js');
                    return Object.fromEntries(planLyrics(data).cues.filter(cue => cue.split)
                        .map(cue => [cue.split, [cue.start, cue.words.map(w => w.text).join(' ')]]));
                }""", lyrics["data"])
                start_at, expected = examples["diagonal"]
                media(page, start_at + .75, False, "Splits")
                line = stage.locator(".dy-main:not([data-split]):not([hidden])")
                line.wait_for()
                assert " ".join(line.locator(".dy-label").all_text_contents()) == expected
                assert stage.locator(".dy-main .dy-part:nth-child(2) .dy-label").count() == 0
                assert line.locator(".dy-word:visible").count() < line.locator(".dy-word").count()
                assert_centered(stage)
                media(page, start_at + 2.05, False, "Splits")
                line.locator(".dy-label", has_text="light").wait_for()
                assert_centered(stage)
                # Narrow enough that one line does not fit, wide enough that two columns of the longest word do. The font changes both limits.
                stage.evaluate("""(stage) => {
                    const context = document.createElement('canvas').getContext('2d');
                    context.font = '900 100px ' + getComputedStyle(stage).fontFamily;
                    stage.style.width = Math.ceil(72 * (context.measureText('through').width / 100 + 0.38)) + 'px';
                }""")
                for split in ("diagonal", "columns", "answer", "diagonal"):
                    start_at, expected = examples[split]
                    media(page, start_at + .75, False, "Splits")
                    line = stage.locator(f'.dy-main[data-split="{split}"]:not([hidden])')
                    line.wait_for()
                    assert " ".join(line.locator(".dy-word:not([hidden]) .dy-label").all_text_contents()) == expected
                    geometry = line.locator(".dy-part").evaluate_all("""parts => parts.map(p => {
                        const box = p.getBoundingClientRect();
                        const style = getComputedStyle(p);
                        return { x: box.x, y: box.y, transform: style.transform, size: parseFloat(style.fontSize) };
                    })""")
                    first, second = geometry
                    if split == "columns":
                        assert second["x"] > first["x"] + 30
                    elif split == "diagonal":
                        assert first["transform"] != second["transform"] and second["y"] > first["y"]
                    else:
                        assert second["size"] > first["size"] and second["y"] > first["y"]
                stage.evaluate("(stage) => stage.style.width = ''")

                rail = page.locator("nav.rail > .rail-btn")
                rail.nth(1).click()
                page.wait_for_function("() => document.querySelector('[data-id=words]').closest('.page.away')")
                for i in range(5):
                    media(page, i * 5 + 1, True, "Splits")
                    page.wait_for_timeout(150)
                kept = page.evaluate("document.getAnimations().filter(a => a instanceof CSSTransition && a.effect.target.closest('.page.away')).length")
                assert not kept, f"{kept} transitions wait on a page nobody sees"
                rail.nth(0).click()
                media(page, 27, True, "Splits")
                keep_media(page, "[...document.querySelectorAll('[data-id=words] .dy-main:not([hidden]) .dy-label')].some((word) => word.textContent.includes('through'))", 27, True, "Splits")
                stage.locator(".dy-main:not([hidden]) .dy-label", has_text="through").wait_for()

                lyrics["data"] = WORDS
                page.goto(base + "/edit")
                page.wait_for_selector(".ed-inner")
                media(page, 2.05)
                page.locator(".ed-inner .dy-main .dy-label", has_text="alive").wait_for()
                page.locator(".ed-inner .dy-stage").click()
                field = page.get_by_role("group", name="Lyrics animation")
                assert field.get_by_role("button", name="Dynamic", exact=False).get_attribute("aria-pressed") == "true"
                field.get_by_role("button", name="Pop", exact=False).click()
                keep_media(page, "document.querySelector('.ed-tile.sel .ly.s-pop p.words')", 2.05)
                page.locator(".ed-tile.sel .ly.s-pop p.words").wait_for()
                field.get_by_role("button", name="Dynamic", exact=False).click()
                keep_media(page, "document.querySelector('.ed-inner .dy-stage')", 2.05)
                page.locator(".ed-inner .dy-stage").wait_for()
                assert not errors, errors
                print("Dynamic lyrics: nine word effects, audio-weighted choice and seek, timed reveals, splits, TTML and parenthetical voices, legacy modes, editor")
        finally:
            server.terminate()
            server.communicate(timeout=10)


if __name__ == "__main__":
    run()
