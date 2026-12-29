# A page arranged for one screen: size reported by the screen, preview, own layout, rotation, sync. Needs apps/ui/dist (pnpm build) and Playwright.
# DASHHUB_TEST_SCREENSHOTS=<dir> saves pictures.
import io
import json
import os
import tempfile
from pathlib import Path

from PIL import Image
from playwright.sync_api import expect, sync_playwright

from harness import free_port, start

SHOTS = os.environ.get("DASHHUB_TEST_SCREENSHOTS")
WIDGETS = [
    {"id": "clock", "type": "clock", "x": 0, "y": 0, "w": 8, "h": 4},
    {"id": "one", "type": "button", "label": "One", "icon": "star", "x": 8, "y": 0, "w": 4, "h": 4, "actions": []},
    {"id": "two", "type": "button", "label": "Two", "icon": "mic", "x": 12, "y": 0, "w": 4, "h": 4, "actions": []},
]

OLD = {"cols": 8, "rows": 8, "at": {"clock": [0, 0, 16, 8], "one": [0, 8, 16, 4], "two": [0, 12, 16, 4]}}


def shot(page, name):
    if SHOTS:
        page.wait_for_timeout(300)
        page.screenshot(path=str(Path(SHOTS) / f"layouts-{name}.png"))


def pick(page, name):
    page.locator(".stage-bar .select-btn").click()
    page.locator(".stage-bar .select-opt").filter(has_text=name).first.click()


def drag(page, widget, dx, dy):
    box = page.locator(f'[data-widget="{widget}"]').bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + dx / 2, y + dy / 2, steps=4)
    page.mouse.move(x + dx, y + dy, steps=4)
    page.mouse.up()


def cut_short(page, data):
    """A phone call or a system gesture takes the finger away in the middle of a drag: the tile goes back where it was."""
    before = deck(data)
    tile = page.locator('[data-widget="one"]')
    box = tile.bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    fire = """([type, x, y]) => (type === "pointerdown" ? document.elementFromPoint(x, y) : window)
        .dispatchEvent(new PointerEvent(type, { clientX: x, clientY: y, bubbles: true, cancelable: true, pointerId: 7, pointerType: "touch", isPrimary: true }))"""
    page.evaluate(fire, ["pointerdown", x, y])
    page.evaluate(fire, ["pointermove", x, y + box["height"] * 2])
    expect(page.locator(".ed-tile.moving")).to_have_count(1)
    page.evaluate(fire, ["pointercancel", 0, 0])
    expect(page.locator(".ed-tile.moving")).to_have_count(0)
    page.evaluate(fire, ["pointermove", x, y + box["height"] * 2])
    page.evaluate(fire, ["pointerup", x, y + box["height"] * 2])
    page.wait_for_timeout(500)
    assert deck(data) == before and tile.bounding_box() == box, "a cancelled drag moves nothing, then or at the next touch"
    page.keyboard.press("Escape")


def saved(page):
    page.wait_for_timeout(500)
    expect(page.locator(".ed-top .save.saved")).to_be_visible()


def deck(data):
    return json.loads((data / "deck.json").read_text("utf-8"))["pages"][0]


def place(page, widget):
    return page.locator(f'.tile[data-id="{widget}"]').evaluate("e => [e.style.gridColumn, e.style.gridRow]")


def ratio(page):
    box = page.locator(".hub-frame").bounding_box()
    return box["width"] / box["height"]


PHOTO_SIZES = "() => Object.fromEntries([...document.querySelectorAll('.tile')].map(e => [e.dataset.id, getComputedStyle(e).backgroundImage.match(/photos[^?]+([^\"]*)/)?.[1]]))"
COVERS = """async () => {
    for (const tile of document.querySelectorAll('.tile')) {
        const image = new Image();
        image.src = getComputedStyle(tile).backgroundImage.match(/url\\("([^"]+)/)[1];
        await image.decode();
        const { width, height } = tile.getBoundingClientRect();
        if (image.naturalWidth < width * devicePixelRatio || image.naturalHeight < height * devicePixelRatio) return tile.dataset.id;
    }
}"""


def check_photos(screen, base):
    """A tile asks for a photo of its own size, at an address that stays the same when the screen turns."""
    def photo(kind, colour):
        out = io.BytesIO()
        Image.new("RGB", (3840, 2160), colour).save(out, kind)
        sent = screen.request.post(f"{base}/api/admin/photo", data=out.getvalue(), headers={"Content-Type": "application/octet-stream"})
        assert sent.ok, sent.text()
        return sent.json()["name"]

    def show(**page):
        put = screen.request.put(f"{base}/api/admin/deck", data={"pages": [{"id": "home", "name": "Home", "icon": "home", "cols": 8, "rows": 5, **page}], "rev": None})
        assert put.ok, put.text()
        screen.reload()
        screen.wait_for_selector('.tile[data-id="small"]')
        return screen.evaluate(PHOTO_SIZES)

    blue, red, moving = photo("JPEG", "navy"), photo("PNG", "maroon"), photo("GIF", "green")
    tile = lambda name, image, x, y, w, h, **more: {"id": name, "type": "button", "label": name, "bgImage": image, "x": x, "y": y, "w": w, "h": h, "actions": [], **more}
    widgets = [tile("wide", blue, 0, 0, 8, 4), tile("small", red, 8, 0, 4, 4), tile("gif", moving, 12, 0, 4, 4), tile("low", photo("JPEG", "teal"), 0, 4, 16, 6)]
    screen.set_viewport_size({"width": 1280, "height": 800})
    full = "?w=1280&h=1280"
    sizes = show(widgets=widgets)
    assert sizes == {"wide": "?w=640&h=640", "small": "?w=320&h=640", "gif": full, "low": "?w=1280&h=960"}, sizes
    assert screen.evaluate(COVERS) is None
    screen.set_viewport_size({"width": 800, "height": 1280})
    screen.wait_for_timeout(300)
    assert screen.evaluate(PHOTO_SIZES) == sizes, "a new address would make the photos blink"
    assert screen.evaluate(COVERS) is None

    hides = [{**widgets[0], "showWhen": {"path": "media.playing", "op": "is", "value": True}}, *widgets[1:]]
    assert show(widgets=hides)["small"] == full, "it takes the place of the tile that hides"
    assert show(widgets=[{**w, "bgImage": blue} for w in widgets[:2]]) == {"wide": "?w=640&h=640", "small": "?w=640&h=640"}, "one copy of a photo for all its tiles"
    assert show(widgets=widgets, layouts={"1280x800": {"cols": 8, "rows": 5, "at": {}}})["wide"] == full, "a layout of its own for one way up"
    screen.set_viewport_size({"width": 480, "height": 900})
    assert set(show(widgets=widgets).values()) == {"?w=960&h=960"}, "a phone folds the page when it turns"


def main():
    data, port = Path(tempfile.mkdtemp()), free_port()
    (data / "deck.json").write_text(json.dumps({"pages": [{"id": "home", "name": "Home", "icon": "home", "cols": 8, "rows": 5, "widgets": WIDGETS, "layouts": {"b:192.168.9.9@p": OLD}}]}))
    server = start(data, port)
    base = f"http://127.0.0.1:{port}"
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            errors = []

            def opened(width, height, path, scale=1, **device):
                page = browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=scale, locale="en-US", **device).new_page()
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.goto(base + path)
                return page

            screen = opened(800, 1280, "/?screen", 2)
            screen.wait_for_selector('.tile[data-id="one"]')
            screen.wait_for_timeout(1200)
            assert json.loads((data / "screen_sizes.json").read_text())["pc"]["p"] == [800, 1280, 2]
            before = place(screen, "one")

            edit = opened(1680, 940, "/edit")
            edit.wait_for_selector(".stage-bar")
            assert abs(ratio(edit) - 1024 / 600) < 0.01
            pick(edit, "This computer")
            assert abs(ratio(edit) - 800 / 1280) < 0.01
            expect(edit.locator(".stage-bar .btn.small")).to_have_count(0)
            shot(edit, "follows")
            drag(edit, "one", 0, 300)
            expect(edit.locator(".stage-bar .btn.small")).to_be_visible()
            saved(edit)
            shot(edit, "own")
            page = deck(data)
            assert [w["y"] for w in page["widgets"]] == [0, 0, 0], "the page itself did not move"
            assert set(page["layouts"]) == {"b:192.168.9.9@p", "pc@p"} and page["layouts"]["pc@p"]["at"]["one"][1] > 0
            screen.wait_for_timeout(300)
            assert place(screen, "one") != before, "the screen shows its own layout at once"
            shot(screen, "screen")

            screen.set_viewport_size({"width": 1280, "height": 800})
            screen.wait_for_timeout(300)
            assert place(screen, "one") == before, "held the other way, the screen follows the page"
            screen.set_viewport_size({"width": 800, "height": 1280})
            edit.get_by_label("Turn the screen").click()
            assert ratio(edit) > 1
            expect(edit.locator(".stage-bar .btn.small")).to_have_count(0)
            edit.get_by_label("Turn the screen").click()

            pick(edit, "All screens")
            drag(edit, "two", 0, 200)
            saved(edit)
            assert deck(data)["widgets"][2]["y"] > 0 and deck(data)["layouts"]["pc@p"]["at"]["two"][1] == 0, "a screen with its own layout does not follow"

            pick(edit, "This computer")
            edit.locator(".stage-bar .btn.small").click()
            saved(edit)
            assert list(deck(data)["layouts"]) == ["b:192.168.9.9@p"]
            screen.wait_for_timeout(300)
            assert place(screen, "one") == before
            edit.keyboard.press("Control+z")
            saved(edit)
            assert "pc@p" in deck(data)["layouts"], "Ctrl+Z brings the layout back"

            edit.locator(".screen-take").click()
            shot(edit, "take")
            edit.get_by_role("menuitem").filter(has_text="192.168.9.9").click()
            saved(edit)
            after = deck(data)["layouts"]
            assert after["pc@p"] == OLD and after["b:192.168.9.9@p"] == OLD and "pc@l" not in after, "the places of a screen that is gone, given by hand"
            screen.wait_for_timeout(300)
            assert place(screen, "one") == ["1 / span 16", "9 / span 4"]
            edit.keyboard.press("Control+z")
            saved(edit)
            assert deck(data)["layouts"]["pc@p"] != OLD

            start_at = edit.get_by_text("Empty button", exact=True).bounding_box()
            frame = edit.locator(".hub-frame").bounding_box()
            edit.mouse.move(start_at["x"] + 10, start_at["y"] + 8)
            edit.mouse.down()
            edit.mouse.move(frame["x"] + frame["width"] / 2, frame["y"] + frame["height"] / 2, steps=6)
            edit.mouse.move(frame["x"] + frame["width"] * 0.3, frame["y"] + frame["height"] * 0.9, steps=6)
            edit.mouse.up()
            saved(edit)
            now = deck(data)
            new = next(w for w in now["widgets"] if w["id"] not in ("clock", "one", "two"))
            assert now["layouts"]["pc@p"]["at"][new["id"]][1] >= 7, "dropped where it was let go on this screen"
            screen.wait_for_timeout(300)
            assert screen.locator(f'.tile[data-id="{new["id"]}"]').is_visible()
            edit.keyboard.press("Delete")
            saved(edit)
            assert new["id"] not in deck(data)["layouts"]["pc@p"]["at"], "deleted everywhere"

            cut_short(edit, data)

            phone = opened(360, 800, "/?screen", 3, has_touch=True, is_mobile=True)
            phone.wait_for_selector('.grid.stack .tile[data-id="one"]')
            stacked = place(phone, "one")
            pick(edit, "1080 × 2400")
            expect(edit.locator(".hub.phone .ed-grid")).to_be_visible()
            shot(edit, "phone")
            size = lambda pg, w, q: pg.locator(q.format(w)).evaluate(
                "e => { const g = e.parentElement, own = e.offsetParent === g; return [e.offsetLeft - (own ? 0 : g.offsetLeft), e.offsetTop - (own ? 0 : g.offsetTop), e.offsetWidth, e.offsetHeight]; }")
            for w in ("clock", "one", "two"):
                here, there = size(edit, w, '[data-widget="{}"]'), size(phone, w, '.tile[data-id="{}"]')
                assert here == there, f"the preview is what the phone draws: {w} {here} {there}"
            box = edit.locator('[data-widget="one"]').bounding_box()
            for _ in range(3):
                edit.get_by_role("button", name="Increase Rows", exact=True).click()
            assert edit.locator('[data-widget="one"]').bounding_box()["height"] < box["height"], "more rows on the same screen"
            drag(edit, "one", 0, edit.locator(".hub-frame").bounding_box()["height"] / 2)
            saved(edit)
            assert deck(data)["layouts"]["360x800"]["view"] == 0, "a phone's page fits its screen"
            phone.wait_for_timeout(300)
            assert place(phone, "one") != stacked, "a layout kept by size reaches every screen of that size"
            shot(phone, "phone-screen")
            taller = "e => e.scrollHeight - e.clientHeight"
            assert phone.locator(".page").first.evaluate(taller) <= 1, "nothing to scroll by default"
            edit.keyboard.press("Escape")
            edit.get_by_role("checkbox", name="Let this page scroll").click(force=True)
            saved(edit)
            kept = deck(data)["layouts"]["360x800"]
            assert 0 < kept["view"] < kept["rows"], kept
            phone.wait_for_timeout(300)
            assert phone.locator(".page").first.evaluate(taller) > 100, "the other rows are reached by scrolling"
            shot(edit, "scrolls")
            edit.get_by_role("checkbox", name="Let this page scroll").click(force=True)
            saved(edit)
            phone.wait_for_timeout(300)
            assert phone.locator(".page").first.evaluate(taller) <= 1

            pick(edit, "Custom size")
            edit.get_by_label("Width in pixels").fill("1600")
            edit.get_by_label("Width in pixels").press("Enter")
            assert abs(ratio(edit) - 2) < 0.01
            shot(edit, "custom")

            pick(edit, "All screens")
            full = [{"id": "clock", "type": "clock", "x": 0, "y": 0, "w": 10, "h": 10}, {**WIDGETS[1], "x": 10, "y": 0, "w": 6, "h": 6}, {**WIDGETS[2], "x": 10, "y": 6, "w": 6, "h": 4}]
            assert edit.request.put(f"{base}/api/admin/deck", data={"pages": [{"id": "home", "name": "Home", "icon": "home", "cols": 8, "rows": 5, "widgets": full}], "rev": None}).ok
            edit.reload()
            edit.wait_for_selector('[data-widget="two"]')
            spots = lambda: {w["id"]: [w[k] for k in ("x", "y", "w", "h")] for w in deck(data)["widgets"]}
            step = edit.locator(".ed-grid").bounding_box()["width"] / 16
            drag(edit, "one", -9 * step, 0)
            saved(edit)
            assert spots() == {"clock": [10, 0, 6, 6], "one": [0, 0, 10, 10], "two": [10, 6, 6, 4]}, "dropped on another widget of a full page, the two trade places"
            edit.keyboard.press("Control+z")
            saved(edit)
            assert spots()["one"] == [10, 0, 6, 6], "one Ctrl+Z undoes both"
            check_photos(opened(1280, 800, "/"), base)
            assert not errors, errors
            browser.close()
    finally:
        server.kill()
    print("ok")


if __name__ == "__main__":
    main()
