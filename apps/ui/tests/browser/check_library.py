"""The Library of the editor: catalogue, required extensions, menus and casts. Run by test_widget_setup.py."""
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path

from playwright.sync_api import expect

from harness import MENU_AT


def check_catalog(page):
    nav = page.locator(".lib-cat:not(.lib-more)")
    labels = []
    for tab in nav.all():
        tab.click()
        labels.extend(page.locator(".lib-add .lib-text > span:first-child").all_text_contents())
    duplicates = [name for name, count in Counter(label.casefold() for label in labels).items() if count > 1]
    assert not duplicates, duplicates
    assert len(labels) >= 270, len(labels)
    nav.get_by_text("Computer", exact=True).click()
    expect(page.locator(".lib-add").filter(has_text="Batteries")).to_have_count(1)
    expect(page.locator(".lib-add").filter(has_text="Open the screen capture tool")).to_have_count(1)
    expect(page.locator(".lib-add").filter(has_text="Take a screenshot right away")).to_have_count(1)
    nav.get_by_text("Keyboard", exact=True).click()
    expect(page.locator(".lib-add").filter(has_text="Volume +")).to_have_count(0)
    nav.get_by_text("Calendar", exact=True).click()
    expect(page.locator(".lib-add").get_by_text("Reminders", exact=True)).to_have_count(1)
    nav.get_by_text("Essentials", exact=True).click()
    expect(page.locator(".lib-add").filter(has_text="Custom HTML")).to_have_count(1)
    print(f"catalog: {len(labels)} distinct widget and preset labels")


def check_usage_refresh(page, base):
    page.route("**/p/agents/codex-limits", lambda route: route.fulfill(json={"resets": []}))
    page.goto(f"{base}/")
    page.wait_for_function("() => !!window.DashHub?.deck.value")
    fixture = page.evaluate("""() => {
      const { deck } = window.DashHub;
      return { ...deck.value, profiles: [], pages: [{
        id: "quotas", name: "Quotas", icon: "bot", cols: 4, rows: 2,
        widgets: [{ id: "usage-test", type: "agents.usage", x: 0, y: 0, w: 4, h: 4 }],
      }] };
    }""")
    assert page.request.put(f"{base}/api/admin/deck", data=fixture).ok
    page.reload()
    page.get_by_role("button", name="Open agent usage", exact=True).click()
    with page.expect_response(f"{base}/api/do/usage-test") as sent:
        page.get_by_role("button", name="Refresh usage", exact=True).click()
    assert sent.value.ok and sent.value.json()["errors"] == []
    assert sent.value.request.post_data_json == {"do": "agents.refresh_usage"}
    expect(page.get_by_role("button", name="Refresh usage", exact=True)).to_be_enabled()
    if screenshots := os.environ.get("DASHHUB_TEST_SCREENSHOTS"):
        page.screenshot(path=str(Path(screenshots) / "agents-usage.png"), animations="disabled")
    page.evaluate("window.DashHub.access.value = 'view'")
    expect(page.get_by_role("button", name="Refresh usage", exact=True)).to_have_count(0)


def check_required_extensions(page, base):
    plugin = f"{base}/api/admin/plugin/habits"
    assert page.request.put(plugin, data={"enabled": False}).ok
    page.goto(f"{base}/edit")
    page.wait_for_function("window.DashHub?.deck.value?.pages && window.DashHub.plugins.value.length")
    before = page.evaluate("window.DashHub.deck.value")
    before.pop("rev", None)
    asks = '<script type="application/json" id="dashhub">{"requires": ["habits"]}</script><b>page 730184</b>'
    reads = '<b>demo 730184</b><script>dashhub.on(function (s) { s["habits.today"]; })</script>'
    box = {"type": "html", "y": 0, "w": 4, "h": 4}
    fixture = {**before, "profiles": [], "pages": [{"id": "needs", "name": "Needs", "icon": "grid", "cols": 4, "rows": 2, "widgets": [
        {**box, "id": "asks", "label": "Asks 730184", "x": 0, "html": asks}, {**box, "id": "reads", "label": "Reads 730184", "x": 4, "html": reads}]}]}
    assert page.request.put(f"{base}/api/admin/deck", data=fixture).ok
    page.goto(f"{base}/")
    expect(page.locator("[data-id=asks]")).to_contain_text("Needs Habit Streaks")
    expect(page.locator("[data-id=asks] iframe")).to_have_count(0)
    expect(page.frame_locator("[data-id=reads] iframe").get_by_text("demo 730184")).to_be_visible()

    page.goto(f"{base}/edit")
    page.locator(".ed-tile[aria-label^='Reads 730184,']").click()
    page.locator(".html-needs-spotted").get_by_role("button", name="Habit Streaks").click()
    page.wait_for_function("window.DashHub.deck.value.pages[0].widgets[1].needs?.join() === 'habits'")
    expect(page.locator(".html-needs-spotted")).to_have_count(0)
    expect(page.locator(".ed-tile[aria-label^='Reads 730184,']")).to_contain_text("Needs Habit Streaks")
    if screenshots := os.environ.get("DASHHUB_TEST_SCREENSHOTS"):
        page.screenshot(path=str(Path(screenshots) / "html-needs.png"), animations="disabled")
        page.locator(".html-needs").scroll_into_view_if_needed()
        page.screenshot(path=str(Path(screenshots) / "html-needs-field.png"), animations="disabled")
    page.get_by_label("Show it anyway", exact=True).check(force=True)
    expect(page.locator(".ed-tile[aria-label^='Reads 730184,'] iframe")).to_have_count(1)
    page.locator(".ext-needs").get_by_role("button", name="Turn on").click()
    page.get_by_role("dialog").get_by_role("button", name="Turn on").click()
    expect(page.locator(".ext-needs")).to_have_count(0)
    expect(page.locator(".ed-tile[aria-label^='Asks 730184,'] iframe")).to_have_count(1)

    here = {"win32": "Windows", "darwin": "macOS"}.get(sys.platform, "Linux")
    page.locator(".ed-tile[aria-label^='Asks 730184,']").click()
    systems = page.get_by_role("group", name="Works on", exact=True)
    systems.get_by_role("button", name=here, exact=True).click()
    asks_tile = page.locator(".ed-tile[aria-label^='Asks 730184,']")
    expect(asks_tile).to_contain_text("Only works on")
    notice = page.locator(".insp-needs")
    expect(notice).to_contain_text(f"This PC runs {here}")
    panel, card = notice.evaluate("(e) => [e.parentElement, e].map((x) => { const r = x.getBoundingClientRect(); return [r.left, r.right]; })")
    assert card[0] - panel[0] >= 12 and panel[1] - card[1] >= 12, "the notice keeps its distance from both edges of the panel"
    if screenshots:
        page.screenshot(path=str(Path(screenshots) / "html-os.png"), animations="disabled")
    systems.get_by_role("button", name=here, exact=True).click()
    expect(asks_tile.locator("iframe")).to_have_count(1)

    page.get_by_label("Summary", exact=True).fill("Shows a page 730184")
    page.get_by_label("Tags", exact=True).fill("Demo, home")
    if screenshots:
        page.get_by_label("Tags", exact=True).scroll_into_view_if_needed()
        page.screenshot(path=str(Path(screenshots) / "html-share.png"), animations="disabled")
    with page.expect_response("**/api/admin/widget-code/export") as exported:
        page.get_by_role("button", name="Copy widget code", exact=True).click()
    code = exported.value.json()
    assert (code["name"], code["summary"], code["tags"], code["needs"]) == ("Asks 730184", "Shows a page 730184", ["demo", "home"], ["habits"]), code

    page.wait_for_selector(".save.saved")
    grid = page.locator(".ed-grid")
    size = grid.bounding_box()
    grid.evaluate(MENU_AT, [size["width"] - 30, size["height"] - 30])
    page.get_by_role("menuitem", name="Paste widget code…").click()
    dialog = page.get_by_role("dialog", name="Paste widget code")
    dialog.get_by_label("Widget code", exact=True).fill(json.dumps({"dashhub_widget": 1, "widget": {
        "type": "html", "w": 2, "h": 2, "html": asks.replace('"habits"', '"habits", "store_only_730184"')}}))
    row = dialog.locator(".ext-needs li")
    expect(row).to_have_count(1)
    expect(row).to_contain_text("store_only_730184")
    expect(row.get_by_role("button", name="Install")).to_be_visible()
    dialog.get_by_role("button", name="Cancel").click()


def check_extension_menu(page, base):
    """Right click on an extension: on or off in two clicks, and favorites at the top of the list."""
    enabled = lambda: next(p["enabled"] for p in page.request.get(f"{base}/api/manifest").json()["plugins"] if p["id"] == "weather")
    page.get_by_role("button", name="Extensions", exact=True).click()
    modal = page.get_by_role("dialog")
    row = modal.locator(".ext-row[data-ids~=weather]")
    item = lambda name: page.get_by_role("menuitem", name=name, exact=True)
    for before, label in ((True, "Turn off"), (False, "Turn on")):
        assert enabled() is before
        row.click(button="right")
        expect(page.get_by_role("menuitem").first).to_have_text(label)
        item(label).click()
        page.wait_for_timeout(300)
        assert enabled() is before, "the first click only asks"
        item("Confirm").click()
        expect(page.get_by_role("menuitem")).to_have_count(0)
        expect(row).to_have_class("ext-row" + (" off" if before else ""))
        assert enabled() is not before
    row.click(button="right")
    item("Turn off").click()
    page.keyboard.press("Escape")
    expect(modal).to_be_visible()
    row.click(button="right")
    expect(item("Turn off")).to_be_visible()
    item("Add to favorites").click()
    expect(modal.locator(".ext-list > li").first).to_have_text("Favorites")
    expect(modal.locator(".ext-list > li").nth(1).locator(".ext-row")).to_have_attribute("data-ids", row.get_attribute("data-ids"))
    expect(modal.locator(".ext-list > li").nth(2).locator("hr")).to_be_visible()
    expect(row).to_have_count(1)
    if os.environ.get("DASHHUB_TEST_SCREENSHOTS"):
        row.click(button="right")
        page.screenshot(path=str(Path(os.environ["DASHHUB_TEST_SCREENSHOTS"]) / "extension-menu.png"), animations="disabled")
        page.keyboard.press("Escape")
    page.reload()
    # The library on the left has the same menu and the same favorites.
    first = page.locator(".lib-cat").first
    listed = page.locator(".lib-cat[data-cat=weather]")
    expect(first).to_have_attribute("data-cat", "weather")
    expect(page.locator(".lib-cat").nth(1)).to_have_class(re.compile(r"\bsplit\b"))
    for before, label in ((True, "Turn off"), (False, "Turn on")):
        listed.click(button="right")
        item(label).click()
        assert enabled() is before, "the first click only asks"
        item("Confirm").click()
        expect(listed).to_have_class(re.compile(r"\boff\b") if before else re.compile(r"^(?!.*\boff\b)"))
        assert enabled() is not before
        expect(first).to_have_attribute("data-cat", "weather")
    if os.environ.get("DASHHUB_TEST_SCREENSHOTS"):
        listed.click(button="right")
        page.screenshot(path=str(Path(os.environ["DASHHUB_TEST_SCREENSHOTS"]) / "library-menu.png"), animations="disabled")
        page.keyboard.press("Escape")
    # An entry made of several extensions comes back as it was.
    running = lambda: {p["id"] for p in page.request.get(f"{base}/api/manifest").json()["plugins"] if p["enabled"]}
    computer = page.locator(".lib-cat[data-cat=windows]")
    before = running()
    computer.click(button="right")
    item("Turn off").click()
    item("Confirm").click()
    computer.wait_for(state="detached")
    page.wait_for_timeout(500)
    assert len(before - running()) > 1
    page.locator(".lib-more").click()
    computer.click(button="right")
    item("Turn on").click()
    item("Confirm").click()
    expect(computer).to_have_class(re.compile(r"^(?!.*\boff\b)"))
    page.wait_for_timeout(500)
    assert running() == before, running() ^ before
    page.locator(".lib-more").click()
    page.get_by_role("button", name="Extensions", exact=True).click()
    expect(modal.locator(".ext-list > li").first).to_have_text("Favorites")
    row.click(button="right")
    item("Remove from favorites").click()
    expect(modal.locator(".ext-line")).to_have_count(0)
    expect(first).to_have_attribute("data-cat", "core")
    modal.get_by_role("button", name="Close", exact=True).click()


def check_casts(page, base):
    """Each Cast screen starts and stops alone in Settings, and stays stopped."""
    casts = [{"ip": "192.0.2.10", "name": "Kitchen", "show": ""}, {"ip": "192.0.2.11", "name": "Office", "show": ""}]
    assert page.request.put(f"{base}/api/admin/settings", data={"casts": casts}).ok
    paused = lambda: [bool(c.get("paused")) for c in page.request.get(f"{base}/api/admin/cast").json()["casts"]]

    def settles(wanted):
        for _ in range(50):
            if paused() == wanted:
                return
            page.wait_for_timeout(100)
        raise AssertionError((paused(), wanted))

    page.locator(".ed-settings").click()
    modal = page.get_by_role("dialog")
    modal.get_by_text("Devices", exact=True).first.click()
    page.get_by_role("button", name="Stop casting to Kitchen", exact=True).click()
    settles([True, False])
    expect(page.locator(".screens-table tr:has(button[aria-label='Start casting to Kitchen'])")).to_contain_text("Stopped")
    if os.environ.get("DASHHUB_TEST_SCREENSHOTS"):
        page.screenshot(path=str(Path(os.environ["DASHHUB_TEST_SCREENSHOTS"]) / "casts.png"), animations="disabled")
    page.get_by_role("button", name="Stop all casts", exact=True).click()
    settles([True, True])
    page.get_by_role("button", name="Start casting to Office", exact=True).click()
    settles([True, False])
    page.get_by_role("button", name="Start all casts", exact=True).click()
    settles([False, False])
    assert page.request.put(f"{base}/api/admin/settings", data={"casts": []}).ok
    modal.get_by_role("button", name="Close", exact=True).click()
