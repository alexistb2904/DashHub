"""The desktop widgets in the setup and in the editor, with two monitors that do not exist."""
import json
import tempfile
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from test_ui import free_port, start

BLANK = {"id": "blank", "name": "Page", "icon": "grid", "cols": 8, "rows": 5, "widgets": []}
SCREENS, HERE, BOTH = range(3)


def check_setup(browser, base, read):
    def begin(place):
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        assert page.request.put(f"{base}/api/admin/desktop", data={"on": False}).ok
        assert page.request.put(f"{base}/api/admin/settings", data={"onboarded": False}).ok
        assert page.request.put(f"{base}/api/admin/deck", data={**read("deck"), "pages": [BLANK], "profiles": [], "automations": [], "desktop": {"pages": []}, "rev": None}).ok
        page.goto(f"{base}/setup")
        page.get_by_role("button", name="Get started", exact=True).click()
        expect(page.locator(".su-places .su-key.on")).to_contain_text("On another screen")
        page.locator(".su-places .su-key").nth(place).click()
        return page

    names = lambda page: [text.split("\n")[-1] for text in page.locator(".su-stepbtn").all_inner_texts()]
    step = lambda page: page.locator(".su-stepbtn[aria-current=step]")
    desks = lambda: {p["name"]: p["widgets"] for p in read("deck").get("desktop", {}).get("pages", [])}

    page = begin(SCREENS)
    expect(page.locator(".su-devices")).to_be_visible()
    assert "Desktop" not in names(page) and names(page)[-1] == "Connect", "nothing about the desktop for who wants a phone"
    page.locator(".su-places .su-key").nth(BOTH).click()
    assert names(page)[-2:] == ["Desktop", "Connect"]
    page.close()

    page = begin(BOTH)
    page.route("**/api/admin/catalogue", lambda route: (page.wait_for_timeout(1500), route.continue_()))
    page.locator(".su-skipall").click()
    page.get_by_role("heading", name="What do you want on your desktop?").wait_for()
    page.get_by_role("button", name="Continue", exact=True).click()
    expect(step(page)).to_contain_text("Connect", timeout=15000)
    assert desks()["Right"], "a page still on its way is waited for"
    page.close()

    page = begin(BOTH)
    page.locator(".su-skipall").click()
    page.locator(".su-skipall").click()
    expect(step(page)).to_contain_text("Connect")
    page.get_by_role("button", name="Open the editor").click()
    page.wait_for_url("**/edit?tour=start")
    assert not read("settings").get("desktop", {}).get("on"), "a skipped desktop stays off"
    page.close()

    page = begin(HERE)
    expect(page.locator(".su-devices")).to_have_count(0)
    assert names(page) == ["Language", "Where", "Theme", "Apps", "Desktop"], names(page)
    for name in ("Theme", "Apps"):
        page.get_by_role("button", name="Continue", exact=True).click()
        expect(step(page)).to_contain_text(name)
    page.get_by_role("button", name="Continue", exact=True).click()
    page.get_by_role("heading", name="What do you want on your desktop?").wait_for()
    page.wait_for_selector(".desk-sample .tile")
    assert not read("settings").get("desktop", {}).get("on"), "nothing shows before the owner says so"
    page.locator(".su-desk .su-key", has_text="My day").click()
    page.get_by_role("button", name="Open the editor").click()
    page.wait_for_url("**/edit?surface=desktop")
    page.wait_for_selector(".desk-screen [data-widget]")
    made = desks()
    assert read("settings").get("desktop", {}).get("on") and made.get("Right") and not made.get("Left"), "on the main monitor"
    assert any(p["widgets"] for p in read("deck")["pages"]), "the pages of a later screen are ready"

    assert page.request.put(f"{base}/api/admin/settings", data={"onboarded": True}).ok
    page.goto(f"{base}/setup")
    page.get_by_role("button", name="Get started", exact=True).click()
    expect(page.locator(".su-places .su-key.on")).to_contain_text("On this computer")
    page.locator(".su-places .su-key").nth(BOTH).click()
    page.locator(".su-skipall").click()
    expect(page.locator(".su-desk .su-key.on")).to_contain_text("Keep my widgets")
    group = lambda: [w["group"] for w in desks()["Right"]]
    before = group()
    page.locator(".su-desk .su-key", has_text="Large player").click()
    page.get_by_role("button", name="Continue", exact=True).click()
    expect(step(page)).to_contain_text("Connect")
    added = set(group()) - set(before)
    assert len(added) == 1 and set(before) <= set(group()), "what was there stays"
    page.locator(".su-stepbtn", has_text="Desktop").click()
    page.locator(".su-desk .su-key", has_text="Keep my widgets").click()
    page.get_by_role("button", name="Continue", exact=True).click()
    expect(step(page)).to_contain_text("Connect")
    assert group() == before, "another choice takes the place of the one before"
    page.locator(".su-stepbtn", has_text="Desktop").click()
    page.locator(".su-desk .su-key", has_text="Large player").click()
    page.locator(".desk-map button", has_text="Left").click()
    page.get_by_role("button", name="Continue", exact=True).click()
    expect(step(page)).to_contain_text("Connect")
    left = desks()["Left"]
    assert left and group() == before
    page.locator(".su-stepbtn", has_text="Desktop").click()
    page.get_by_role("button", name="Continue", exact=True).click()
    expect(step(page)).to_contain_text("Connect")
    assert desks()["Left"] == left and group() == before, "coming back leaves it on the monitor that was picked"
    page.reload()
    page.get_by_role("button", name="Get started", exact=True).click()
    expect(page.locator(".su-places .su-key.on")).to_contain_text("On both")
    page.close()
    print("setup: another screen, this computer only, and both")


def check_selection(browser, base, read):
    page = browser.new_page(viewport={"width": 1600, "height": 950})
    clock = lambda name, x, y, **more: {"id": name, "type": "clock", "x": x, "y": y, "w": 248, "h": 120, **more}
    monitor = {"id": "m1", "name": "Right", "w": 1920, "h": 1032}
    widgets = [clock("a", 4, 136), clock("b", 324, 136), clock("c", 1284, 136), clock("d", 4, 520, group="g"), clock("e", 260, 520, group="g")]
    assert page.request.put(f"{base}/api/admin/deck", data={**read("deck"), "desktop": {"pages": [{"id": "right", "name": "Right", "icon": "monitor", "monitor": monitor, "widgets": widgets}]}, "rev": None}).ok
    assert page.request.put(f"{base}/api/admin/desktop", data={"on": True, "grid": 64}).ok
    page.goto(f"{base}/edit?surface=desktop")
    tile = lambda name: page.locator(f"[data-widget={name}]")
    tile("a").wait_for()
    page.wait_for_timeout(500)
    desk = page.locator(".ed-desk").bounding_box()
    scale = desk["width"] / 1920

    def drag(x0, y0, x1, y1):
        page.mouse.move(desk["x"] + x0 * scale, desk["y"] + y0 * scale)
        page.mouse.down()
        page.mouse.move(desk["x"] + x1 * scale, desk["y"] + y1 * scale, steps=8)
        page.mouse.up()
        page.wait_for_timeout(150)

    chosen = lambda: "".join(page.locator("[data-widget].sel").evaluate_all("all => all.map((e) => e.dataset.widget)"))
    places = lambda: [tile(name).evaluate("e => [e.offsetLeft, e.offsetTop, e.offsetWidth, e.offsetHeight]") for name in "ab"]

    drag(600, 60, 100, 200)
    assert chosen() == "ab", chosen()
    expect(page.locator(".ed-right")).to_contain_text("2 widgets selected")
    before = places()
    drag(50, 200, 178, 264)
    moved = places()
    assert [[b[i] - a[i] for i in range(4)] for a, b in zip(before, moved)] == [[128, 64, 0, 0]] * 2, (before, moved)
    page.locator(".ed-right .swatch.clear").click()
    page.wait_for_timeout(1000)
    page.locator(".ed-right .ink-swatches").first.get_by_role("button", name="Amber").click()
    page.wait_for_timeout(1000)
    looks = {}
    for _ in range(50):
        looks = {w["id"]: (w.get("bg"), w.get("textColor")) for p in read("deck")["desktop"]["pages"] for w in p["widgets"]}
        if looks["a"][1]:
            break
        page.wait_for_timeout(100)
    assert looks["a"] == looks["b"] == ("transparent", "#f5c451") and looks["c"] == (None, None), looks
    assert tile("a").evaluate("e => getComputedStyle(e).backgroundColor") in ("rgba(0, 0, 0, 0)", "oklab(0 0 0 / 0)", "color(srgb 0 0 0 / 0)")
    corner = page.locator(".desk-block .ed-se").bounding_box()
    x, y = (corner["x"] + corner["width"] / 2 - desk["x"]) / scale, (corner["y"] + corner["height"] / 2 - desk["y"]) / scale
    drag(x, y, x + 256, y + 64)
    assert all(b[2] > a[2] and b[3] > a[3] for a, b in zip(moved, places())), "both grow"
    page.keyboard.press("Delete")
    expect(page.locator("[data-widget]")).to_have_count(3)
    page.keyboard.press("Control+z")
    expect(page.locator("[data-widget]")).to_have_count(5)
    tile("c").click()
    tile("d").click(modifiers=["Shift"], position={"x": 3, "y": 3})
    assert chosen() == "cde", "a ready-made page comes whole"
    tile("d").click(modifiers=["Shift"])
    assert chosen() == "c"
    page.keyboard.press("Control+a")
    assert len(chosen()) == 5
    page.keyboard.press("Escape")
    assert not chosen()
    drag(600, 480, 100, 560)
    assert chosen() == "de"
    page.keyboard.press("Delete")
    expect(page.locator("[data-widget]")).to_have_count(3)
    page.wait_for_timeout(1000)
    tile("a").click()
    page.keyboard.press("Control+d")
    expect(page.locator("[data-widget]")).to_have_count(4)
    tile("a").click(modifiers=["Shift"])
    expect(page.locator(".ed-right")).to_contain_text("2 widgets selected")
    page.keyboard.press("Control+z")
    expect(page.locator("[data-widget]")).to_have_count(3)
    expect(page.locator(".ed-right")).not_to_contain_text("widgets selected")
    page.close()
    print("editor: several widgets selected, moved, resized and deleted together")


def main():
    with tempfile.TemporaryDirectory(prefix="dashhub-desktop-", ignore_cleanup_errors=True) as directory:
        port = free_port()
        server = start(Path(directory), port, desktop=True)
        read = lambda name: json.loads((Path(directory) / f"{name}.json").read_text(encoding="utf-8"))
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch()
                check_setup(browser, f"http://127.0.0.1:{port}", read)
                check_selection(browser, f"http://127.0.0.1:{port}", read)
        finally:
            server.terminate()
            server.wait()


if __name__ == "__main__":
    main()
