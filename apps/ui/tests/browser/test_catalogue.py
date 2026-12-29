"""The catalogue in a browser: every page has something to show, and what was ticked is what gets added."""
import os
import tempfile
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from harness import free_port, start

# What a preview may leave empty: a picture that only plays on the screens, and a search nobody typed yet.
EMPTY = {"obs.monitor", "spotify.search"}
FOCUS = "() => document.activeElement.innerText"


def check_every_page(page):
    page.locator(".cat-modes button").nth(1).click()
    rows = page.locator(".cat-row")
    left = {}
    for i in range(rows.count()):
        rows.nth(i).click()
        name = rows.nth(i).locator(".cat-row-name").inner_text()
        page.locator(".cat-stage .page").wait_for()
        try:
            page.wait_for_function("""(fine) => [...document.querySelectorAll('.cat-stage :is(.empty-state, .sp-gate)')]
                .every((e) => fine.includes(e.closest('[data-type]').dataset.type))""", arg=sorted(EMPTY), timeout=2500)
        except Exception:
            left[name] = page.locator(".cat-stage :is(.empty-state, .sp-gate)").all_inner_texts()
    assert not left, left
    return rows.count()


def main():
    with tempfile.TemporaryDirectory(prefix="dashhub-catalogue-", ignore_cleanup_errors=True) as directory, sync_playwright() as pw:
        port = free_port()
        base = f"http://127.0.0.1:{port}"
        server = start(Path(directory), port)
        try:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={"width": 1366, "height": 768})
            page.set_default_timeout(12000)
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"{base}/edit?studio=1#automations")
            page.locator('[data-tab="profiles"]').click()
            opener = page.locator(".prof-browse")
            opener.click()
            row = page.locator('.cat-row[aria-current="true"]')
            row.wait_for()
            assert page.evaluate(FOCUS) == "Profiles", "the way back has the keyboard"
            page.get_by_role("button", name="Profiles", exact=True).last.click()
            expect(opener).to_be_focused()
            opener.click()
            row.wait_for()

            row.focus()
            expect(page.locator(".cat-stage .page")).to_be_visible()
            page.keyboard.press("ArrowDown")
            page.wait_for_timeout(40)
            page.keyboard.press("ArrowUp")
            expect(page.locator(".cat-stage .page")).to_be_visible()
            page.wait_for_timeout(400)
            expect(page.locator(".cat-stage .empty-state")).to_have_count(0)

            tick = page.locator('.cat-strip .cat-tick[aria-checked="true"]').first
            tick.click()
            expect(page.locator(".cat-foot [role=status]")).to_have_text("2 pages")
            page.keyboard.press("Tab")
            page.locator(".cat-row").nth(1).click()
            page.locator(".cat-row").first.click()
            expect(page.locator(".cat-foot [role=status]")).to_have_text("2 pages")

            find = page.get_by_role("searchbox", name="Search the catalogue")
            chosen = row.locator(".cat-row-name").inner_text()
            find.fill("steam")
            expect(page.locator(".cat-row").filter(has_text="Gamer")).to_have_count(1)
            find.fill("lap times")
            expect(page.locator(".cat-main h3")).to_have_text(chosen)
            find.fill("next mention")
            page.get_by_role("button", name="Look in", exact=False).click()
            expect(page.locator(".cat-row")).to_have_count(1)
            find.fill("zzzz")
            expect(page.get_by_role("button", name="Create a profile", exact=True)).to_be_disabled()
            find.fill("")
            seen = check_every_page(page)
            page.locator(".cat-row").filter(has=page.get_by_text("Racing", exact=True)).first.click()
            for kind in ("fuel", "tyres"):
                expect(page.locator(f'.cat-stage [data-type="simracing.{kind}"]')).to_be_visible()

            page.locator(".cat-modes button").first.click()
            page.locator(".cat-row").filter(has_text="Office").click()
            page.get_by_role("button", name="Create this profile", exact=True).click()
            expect(page.locator(".prof .auto-row.on")).to_be_focused()
            made = "() => (window.DashHub.deck.value.profiles ?? []).filter((p) => p.name.startsWith('Office and meetings'))"
            pages = "() => window.DashHub.deck.value.pages.length"
            had = page.evaluate(pages)
            page.locator(".prof-browse").click()
            page.locator(".cat-row").filter(has_text="Office").click()
            page.get_by_role("button", name="Create this profile", exact=True).click()
            expect(page.locator(".prof .auto-row.on")).to_be_focused()
            assert [p["name"] for p in page.evaluate(made)] == ["Office and meetings 2", "Office and meetings"]
            assert page.evaluate(pages) == had, "the second profile shows the pages of the first"
            names = lambda: [p["name"] for p in page.evaluate("() => window.DashHub.deck.value.profiles")]
            order = names()
            rows = page.locator(".prof .auto-row")
            chosen = page.locator(".prof .auto-row.on .ext-name").inner_text()
            rows.first.drag_to(rows.last)
            assert names() == [*order[1:], order[0]], names()
            expect(page.locator(".prof .auto-row.on .ext-name")).to_have_text(chosen)
            rows.last.drag_to(rows.first)
            assert names() == order, names()
            rows.first.click()
            options = lambda: page.locator(".prof-detail").get_by_role("button", name="More options", exact=True).click()
            options()
            page.get_by_role("menuitem", name="Move down", exact=True).click()
            assert names() == [order[1], order[0], *order[2:]], names()
            options()
            page.get_by_role("menuitem", name="Move up", exact=True).click()
            assert names() == order, names()
            options()
            expect(page.get_by_role("menuitem", name="Move down", exact=True)).to_be_visible()
            expect(page.get_by_role("menuitem", name="Move up", exact=True)).to_have_count(0)
            page.keyboard.press("Escape")
            if shots := os.environ.get("DASHHUB_TEST_SCREENSHOTS"):
                page.screenshot(path=str(Path(shots) / "profiles-order.png"))
            for _ in range(4):
                page.keyboard.press("Control+z")
            for _ in range(2):
                page.keyboard.press("Control+z")
            assert not page.evaluate(made)

            page.goto(f"{base}/edit")
            open_window = lambda: (page.get_by_role("button", name="New page", exact=True).click(), page.get_by_role("menuitem", name="Add pages from the catalogue").click())
            open_window()
            modal = page.get_by_role("dialog")
            modal.get_by_role("checkbox", name="Select Morning", exact=True).click()
            modal.locator(".cat-row").filter(has_text="Time zones").click()
            expect(modal.locator(".cat-foot [role=status]")).to_have_text("Morning")
            modal.get_by_role("checkbox", name="Select this page", exact=True).click()
            expect(modal.locator(".cat-foot [role=status]")).to_have_text("Morning, Time zones")
            page.keyboard.press("Escape")
            expect(modal).to_have_count(0)
            open_window()
            expect(modal.locator(".cat-foot [role=status]")).to_have_text("Morning, Time zones")

            page.route("**/api/admin/catalogue/apply", lambda route: route.fulfill(status=500, body="The disk is full"))
            add = modal.get_by_role("button", name="Add 2 pages", exact=True)
            add.click()
            expect(modal.get_by_role("alert")).to_have_text("The disk is full")
            expect(add).to_be_focused()
            page.unroute("**/api/admin/catalogue/apply")
            add.click()
            expect(modal).to_have_count(0)
            expect(page.locator(".pagetab.on")).to_contain_text("Morning")
            expect(page.locator(".pagetab.on")).to_be_focused()

            # Turned off while the page is open, an extension leaves its name, not its texts without their translation.
            page.goto(f"{base}/edit")
            page.wait_for_function("window.DashHub?.deck.value")
            deck = {**page.evaluate("() => JSON.parse(JSON.stringify(window.DashHub.deck.value))"), "rev": None}
            deck["pages"] = [{"id": "off", "name": "Off", "cols": 16, "rows": 9, "widgets": [{"id": "queue", "type": "spotify.queue", "x": 0, "y": 0, "w": 8, "h": 8}]}]
            assert page.request.put(f"{base}/api/admin/deck", data=deck).ok
            for path in ("/", "/edit"):
                assert page.request.put(f"{base}/api/admin/plugin/spotify", data={"enabled": True}).ok
                page.goto(f"{base}{path}")
                tile = page.locator('[data-id="queue"], [data-widget="queue"]').first
                tile.wait_for()
                expect(tile.locator(".missing")).to_have_count(0)
                assert page.request.put(f"{base}/api/admin/plugin/spotify", data={"enabled": False}).ok
                expect(tile.locator(".missing")).to_contain_text("Extension turned off")
                expect(tile.locator(".missing")).to_contain_text("Spotify")
                assert "spotify." not in tile.inner_text(), tile.inner_text()
                if shots:
                    page.screenshot(path=str(Path(shots) / f"extension-off{path.strip('/')}.png"))
            assert not errors, errors
            print(f"catalogue in a browser: ok ({seen} pages drawn)")
        finally:
            server.terminate()
            server.wait(10)


if __name__ == "__main__":
    main()
