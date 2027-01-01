from pathlib import Path
import tempfile

from playwright.sync_api import sync_playwright

from harness import free_port, start
from test_dynamic_lyrics import SIM_AUDIO, media

LINE = {"synced": True, "words": False, "lines": [[1, "We are running through the city lights"], [9, "Hold on"]]}
CHOIR = {"synced": True, "words": False, "lines": [[1, "Every gypsy singing"], [20, "Hold on"]], "voices": [
    [1, 15, "Every gypsy singing", [], "lead", "a", False],
    [1.2, 15, "going higher and higher every single day, trying to fly away from everything they say, baby", [], "back", "b", True],
    [1.3, 15, "only you, only you, singing slowly through the evening, waiting for the morning to come, baby", [], "back", "b", True]]}
SOUND = """() => {
    const users = window.heard = new Map(), raf = window.requestAnimationFrame.bind(window);
    window.DashHub.hearSpectrum = (fn, sources) => { users.set(fn, sources); return () => users.delete(fn); };
    window.sound = (level) => { for (const [fn, sources] of users) for (const source of sources) fn(source, new Array(48).fill(level)); };
    window.drawn = 0;
    window.requestAnimationFrame = (fn) => raf((at) => { window.drawn++; fn(at); });
}"""
PAINTED = """(id) => { const canvas = document.querySelector(`[data-id="${id}"] canvas`);
    return canvas.getContext("2d").getImageData(0, 0, canvas.width, canvas.height).data.reduce((sum, v, i) => sum + (i % 4 === 3 && v > 0), 0); }"""
EDGES = """() => { const canvas = document.querySelector('[data-id="lyrics"] canvas'), brush = canvas.getContext("2d"), { width, height } = canvas;
    return [[0, 0, width, 1], [0, height - 1, width, 1], [0, 0, 1, height], [width - 1, 0, 1, height]].every((edge) => brush.getImageData(...edge).data.every((v, i) => i % 4 < 3 || v > 0)); }"""
OUTSIDE = """() => { const stage = document.querySelector('[data-id="lyrics"] .dy-stage').getBoundingClientRect();
    return [...document.querySelectorAll('[data-id="lyrics"] .dy-lane:not([hidden]) .dy-word')].filter((word) => {
        const { top, bottom } = word.getBoundingClientRect(), tail = parseFloat(getComputedStyle(word).fontSize) * 0.16;
        return top < stage.top || bottom + tail > stage.bottom;
    }).map((word) => word.querySelector(".dy-label").textContent); }"""
SIDES = """() => {
    const box = document.querySelector('[data-id="lyrics"]').getBoundingClientRect(), middle = box.left + box.width / 2, free = box.width * 0.15;
    return [...document.querySelectorAll('[data-id="lyrics"] .dy-main:not([hidden]) .dy-word')].map((word) => {
        const { left, right } = word.getBoundingClientRect();
        return right <= middle - free ? "left" : left >= middle + free ? "right" : "over the cover";
    });
}"""


def run():
    port = free_port()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        server = start(Path(tmp), port)
        try:
            with sync_playwright() as p:
                page = p.chromium.launch().new_page(viewport={"width": 1024, "height": 600})
                page.set_default_timeout(8000)
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.add_init_script(SIM_AUDIO)
                page.route("**/p/media/art*", lambda route: route.fulfill(
                    content_type="image/svg+xml", body='<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20"><path fill="#42516b" d="M0 0h20v20H0z"/></svg>'))
                page.route("**/p/media/lyrics*", lambda route: route.fulfill(json=CHOIR if "Choir" in route.request.url else LINE))
                base = f"http://127.0.0.1:{port}"
                page.goto(base + "/")
                page.wait_for_function("() => window.DashHub?.deck.value && window.DashHub.plugins.value.length")
                page.evaluate(SOUND)
                deck = page.evaluate("""() => ({ ...window.DashHub.deck.value, profiles: [], defaultProfile: "", pages: [{ id: "m", name: "M", icon: "music", cols: 8, rows: 5, widgets: [
                    { id: "lyrics", type: "visualizer.lyrics", x: 0, y: 0, w: 16, h: 7, style: "cosmos" },
                    { id: "bars", type: "visualizer.sound", x: 0, y: 7, w: 8, h: 3, sources: [{ value: "Spotify", level: 100 }, { value: "input:default", on: false }] },
                ] }] })""")
                response = page.request.put(base + "/api/admin/deck", data=deck)
                assert response.ok, response.text()
                page.wait_for_function("() => window.heard.size === 2")
                assert sorted(page.evaluate("[...window.heard.values()].flat()")) == ["all", "app:Spotify"], "a source turned off is not listened to"

                quiet = page.evaluate(PAINTED, "bars")
                page.evaluate("() => { window.player = setInterval(() => window.sound(140), 32); }")
                page.wait_for_function(f"(id) => ({PAINTED})(id) > {quiet} + 500", arg="bars")

                media(page, 4.9)
                page.locator('[data-id="lyrics"] .dy-main .dy-label', has_text="lights").wait_for()
                sides = page.evaluate(SIDES)
                assert sides == sorted(sides) and set(sides) == {"left", "right"}, sides
                page.wait_for_function(EDGES)

                page.set_viewport_size({"width": 1280, "height": 460})
                media(page, 10, title="Choir")
                page.wait_for_function("""() => document.querySelectorAll('[data-id="lyrics"] :is(.dy-back-top, .dy-back-bottom):not([hidden])').length === 2""")
                outside = page.evaluate(OUTSIDE)
                assert not outside, f"words cut by the edge of the widget: {outside}"
                page.set_viewport_size({"width": 1024, "height": 600})

                wide = """() => document.querySelector('[data-id="lyrics"] canvas').width"""
                sizes = []
                page.evaluate("() => { Object.defineProperty(window, 'devicePixelRatio', { value: 3 }); }")
                for level in ("performance", "normal", "quality"):
                    page.evaluate("(level) => { document.documentElement.dataset.graphics = level; }", level)
                    page.wait_for_function(f"(before) => ({wide})() > before" if sizes else f"() => ({wide})() <= 1024", arg=sizes[-1] if sizes else None)
                    sizes.append(page.evaluate(wide))

                page.locator('[data-id="bars"] .vz-tap').click()
                page.wait_for_function("() => window.heard.size === 1")
                page.keyboard.press("Escape")
                page.wait_for_function("() => window.heard.size === 2")

                page.evaluate("() => { clearInterval(window.player); window.sound(0); }")
                page.wait_for_function("""() => new Promise((done) => { const before = window.drawn; setTimeout(() => done(window.drawn === before), 700); })""", timeout=20000)
                assert not errors, errors
                print("Visualizer: sources, bars, a line that crosses the cover, a sky up to the edges, a choir inside the widget, full screen, nothing drawn in silence")
        finally:
            server.terminate()
            server.communicate(timeout=10)


if __name__ == "__main__":
    run()
