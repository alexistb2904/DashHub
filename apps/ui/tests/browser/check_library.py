"""The Library of the editor: catalogue, required extensions, widget store and menus. Run by test_widget_setup.py."""
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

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


def check_search(page, base):
    """A search also finds the actions, which become a button, and the triggers, which start an automation."""
    shots = os.environ.get("DASHHUB_TEST_SCREENSHOTS")
    deck = lambda: page.evaluate("window.DashHub.deck.value")
    actions = lambda: [a["do"] for p in deck()["pages"] for w in p["widgets"] for a in w.get("actions") or []]

    def studio(kind):
        expect(page.locator(".guide-steps [aria-current=step]")).to_contain_text("When")
        made = deck()["automations"][-1]
        assert (made["trigger"]["kind"], made["enabled"], made["actions"]) == (kind, False, []), made
        if shots:
            page.screenshot(path=str(Path(shots) / f"search-{kind}.png"), animations="disabled")
        page.get_by_role("button", name="Back to the editor", exact=True).click()

    page.goto(f"{base}/edit")
    page.wait_for_function("window.DashHub?.deck.value?.pages && window.DashHub.plugins.value.length")
    before = deck()
    before.pop("rev", None)
    blank = {"id": "blank", "name": "Blank", "icon": "grid", "cols": 8, "rows": 5, "widgets": []}
    assert page.request.put(f"{base}/api/admin/deck", data={**before, "profiles": [], "pages": [blank]}).ok
    page.goto(f"{base}/edit")
    page.wait_for_function("window.DashHub?.deck.value?.pages[0].id === 'blank' && window.DashHub.plugins.value.length")
    search, rows = page.get_by_label("Search the library"), page.locator(".lib-add")
    page.locator(".lib-cat[data-cat=obs]").click()
    expect(rows.filter(has_text="Set the level of a filter")).to_have_count(0)
    search.fill("filter")
    named = {"action:obs.filter": "Turn a filter on or off", "action:obs.set_filter_level": "Set the level of a filter"}
    expect(page.locator(".lib-add[data-item='obs:button:Filter']")).to_have_count(1)
    for key, name in named.items():
        expect(page.locator(f"[data-item='{key}']")).to_contain_text(name)
    page.keyboard.press("ControlOrMeta+k")
    for typed in ("filter", "fitler"):
        page.get_by_role("combobox", name="Search everything").fill(typed)
        for key in named:
            expect(page.locator(f"[id='cmdk-lib-{key}']")).to_have_count(1)
    page.keyboard.press("Escape")
    search.fill("fitler")
    for key in named:
        expect(page.locator(f"[data-item='{key}']")).to_have_count(1)
    if shots:
        page.screenshot(path=str(Path(shots) / "search-library.png"), animations="disabled")
    page.locator(".lib-add[data-item='action:obs.set_filter_level']").click()
    page.wait_for_function("window.DashHub.deck.value.pages.some((p) => p.widgets.some((w) => w.actions?.[0]?.do === 'obs.set_filter_level' && w.actions[0].level === 50))")
    expect(page.locator(".ed-right")).to_contain_text("Set the level of a filter")
    search.fill("obs")
    rest = page.locator("section", has=page.locator("[data-item^='obs']")).get_by_role("button", name=re.compile("^Show all")).first
    before = rows.count()
    rest.click()
    assert rows.count() > before
    search.fill("")
    expect(page.locator("[data-item^='action:']")).to_have_count(0)
    page.evaluate("() => { const { state } = window.DashHub; state.subscribe((v) => { if (!v.probe) state.value = { ...v, probe: { webcam_blur: false } }; }); }")
    search.fill("blur")
    page.locator("[data-item='trigger:probe.webcam_blur']").click()
    studio("when")
    assert deck()["automations"][-1]["trigger"]["conds"] == [{"path": "probe.webcam_blur", "op": "true"}]
    search.fill("at a set time")
    page.locator("[data-item='trigger:time']").click()
    studio("time")

    find = page.get_by_role("combobox", name="Search everything")
    page.keyboard.press("ControlOrMeta+k")
    find.fill("volume of an audio source")
    if shots:
        page.screenshot(path=str(Path(shots) / "search-everything.png"), animations="disabled")
    page.locator(".cmdk-option[id='cmdk-lib-action:obs.set_volume']").click()
    expect(page.locator(".cmdk")).to_have_count(0)
    page.wait_for_function("window.DashHub.deck.value.pages.some((p) => p.widgets.some((w) => w.actions?.[0]?.do === 'obs.set_volume'))")
    page.keyboard.press("ControlOrMeta+k")
    find.fill("a value changes")
    page.locator(".cmdk-option[id='cmdk-lib-trigger:change']").click()
    studio("change")
    print(f"search: {len(actions())} actions on the page, 3 automations started")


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


def check_widget_shop(page, base):
    card = lambda slug, title, **more: {"slug": slug, "kind": "widget", "title": title, "summary": f"About {title}", "author": "ada", "tags": ["home"], "downloads": 3, "rating": None, "ratings": 0,
                                        "flags": {"html": True, "runs": []}, "preview": {"w": 4, "h": 2}, "url": f"https://getdashhub.app/widgets/{slug}", **more}
    metro = card("metro", "Metronome", downloads=41, rating=4.5, ratings=6, tags=["music"])
    lists = {"new": [card("bins", "Bin day"), metro], "popular": [metro, card("bins", "Bin day")]}
    theme = lambda slug, title: {**card(slug, title), "kind": "theme", "preview": {"accent": "#247254", "dark": {"ground": "#07110e", "tile": "#12211c", "text": "#d5e6df"}, "light": {"ground": "#e8efec", "tile": "#ffffff", "text": "#12211c"}}}
    asked = []

    def answer(route):
        asked.append(route.request.url)
        url = route.request.url
        if "kind=" in url:
            route.fulfill(json={"items": [theme("fern", "Fern"), theme("dusk", "Dusk")] if "kind=theme" in url else lists["popular" if "sort=popular" in url else "new"]})
        else:
            route.fulfill(json={"dashhub_widget": 1, "name": "x", "widget": {"type": "html", "w": 4, "h": 2, "html": "<b>drawn 730184</b>"}}, headers={"X-Share-Revision": "1"})

    page.set_viewport_size({"width": 1600, "height": 1000})
    page.route("**/api/admin/shares**", answer)
    page.goto(f"{base}/edit")
    page.wait_for_function("window.DashHub?.plugins.value.length")
    left = page.locator(".ed-left")
    left.get_by_label("Search the library").fill("metronom")
    look = left.get_by_role("button", name='Look for "metronom" in the widget store')
    assert look.evaluate("(b) => b.querySelector('span').offsetHeight <= b.clientHeight"), "its text runs out of the button"
    look.click()
    titles = left.locator(".widget-card .look-name")
    expect(titles).to_have_text(["Metronome"])
    box = left.get_by_label("Search the widget store")
    box.fill("metrnome")
    expect(titles).to_have_text(["Metronome"])
    box.fill("")
    expect(titles).to_have_text(["Bin day", "Metronome"])
    expect(left.get_by_role("note")).to_contain_text("come from the internet")
    first, second = left.locator(".widget-card").nth(0), left.locator(".widget-card").nth(1)
    expect(first.get_by_role("img", name="3 downloads")).to_be_visible()
    expect(first.get_by_role("img", name=re.compile("^Rated"))).to_have_count(0)
    expect(second.get_by_role("img", name="Rated 4.5 out of 5 (6)")).to_be_visible()
    expect(second.get_by_role("link", name="See on the site: Metronome")).to_have_attribute("href", "https://getdashhub.app/widgets/metro")
    expect(second.locator(".share-tags")).to_have_text("music")
    expect(first.locator(".code-preview iframe")).to_have_count(1, timeout=10000)
    assert all("preview=1" in u for u in asked if "kind=" not in u), "drawing the cards is not a download"
    if screenshots := os.environ.get("DASHHUB_TEST_SCREENSHOTS"):
        page.screenshot(path=str(Path(screenshots) / "shop-panel.png"), animations="disabled")
    left.get_by_role("button", name="Most downloaded").click()
    expect(titles).to_have_text(["Metronome", "Bin day"])
    first.get_by_role("button", name="Add", exact=True).click()
    dialog = page.get_by_role("dialog", name="Paste widget code")
    expect(dialog.get_by_label("Widget code", exact=True)).to_have_value(re.compile("drawn 730184"))
    dialog.get_by_role("button", name="Cancel").click()
    left.get_by_role("button", name="Library", exact=True).click()
    expect(left.locator(".lib-cats")).to_be_visible()

    page.get_by_role("button", name="Extensions", exact=True).click()
    modal = page.get_by_role("dialog", name="Extensions")
    modal.locator(".ext-tabs").get_by_role("tab").nth(1).click()
    modal.locator(".mk-shelf").get_by_role("tab", name="Widgets").click()
    modal.get_by_label("Search the widget store").fill("bin")
    expect(modal.locator(".widget-card .look-name")).to_have_text(["Bin day"])
    modal.get_by_label("Search the widget store").fill("")
    if screenshots:
        page.screenshot(path=str(Path(screenshots) / "shop-dialog.png"), animations="disabled")
    modal.locator(".mk-shelf").get_by_role("tab", name="Themes").click()
    modal.get_by_label("Search themes").fill("fern")
    expect(modal.locator(".look-card .look-name")).to_have_text(["Fern"])
    if screenshots:
        modal.get_by_label("Search themes").fill("")
        modal.locator(".share-meta").first.scroll_into_view_if_needed()
        page.screenshot(path=str(Path(screenshots) / "shop-themes.png"), animations="disabled")
    page.keyboard.press("Escape")

    many = [card(f"many-{n}", f"Many {n}") for n in range(130)]
    pages, down = [], []

    def paged(route):
        query = {k: v[0] for k, v in parse_qs(urlsplit(route.request.url).query).items()}
        if "kind" not in query:
            return answer(route)
        pages.append(query)
        if down:
            return route.fulfill(json={"items": [], "offline": True})
        found, at = [c for c in many if query.get("q", "") in c["title"].lower()], int(query["page"])
        route.fulfill(json={"items": found[(at - 1) * 48:at * 48], "next": at + 1 if len(found) > at * 48 else None})

    page.unroute("**/api/admin/shares**")
    page.route("**/api/admin/shares**", paged)
    page.goto(f"{base}/edit")
    page.wait_for_function("window.DashHub?.plugins.value.length")
    left.get_by_role("button", name="Widget store", exact=True).click()
    cards, drawn = left.locator(".widget-card"), left.locator(".widget-card:not(:empty)")
    expect(titles.first).to_have_text("Many 0")
    expect(cards).to_have_count(48)
    assert drawn.count() < 24, "the cards far below only keep their place"
    shop = left.locator(".lib-shop")
    for count in (96, 130):
        shop.evaluate("(e) => e.scrollTo(0, e.scrollHeight)")
        expect(cards).to_have_count(count, timeout=10000)
    shop.evaluate("(e) => e.scrollTo(0, e.scrollHeight)")
    expect(left.get_by_text("Many 129", exact=True)).to_be_visible(timeout=10000)
    assert [q["page"] for q in pages] == ["1", "2", "3"], pages
    assert drawn.count() < 24 and cards.first.evaluate("(e) => !e.firstChild && e.offsetHeight > 200"), "a card scrolled away is emptied and keeps its height"
    left.get_by_role("button", name="Refresh", exact=True).click()
    expect(cards).to_have_count(48, timeout=10000)
    assert (pages[-1]["page"], pages[-1].get("fresh")) == ("1", "1"), pages[-1]
    box.fill("many 12")
    expect(cards).to_have_count(11, timeout=10000)
    assert pages[-1]["q"] == "many 12", "until every page is here, the search asks the site"
    down.append(True)
    left.get_by_role("button", name="Refresh", exact=True).click()
    expect(page.get_by_text("Can't reach the marketplace").first).to_be_visible(timeout=10000)
    expect(cards).to_have_count(11)
    down.clear()
    page.get_by_role("button", name="Extensions", exact=True).click()
    modal.locator(".ext-tabs").get_by_role("tab").nth(1).click()
    modal.locator(".mk-shelf").get_by_role("tab", name="Widgets").click()
    expect(modal.get_by_text("Many 0", exact=True)).to_be_visible(timeout=10000)
    page.wait_for_timeout(1500)
    assert 0 < modal.locator(".widget-card:not(:empty)").count() < 40, "the window of the store draws only the cards near the screen too"
    page.keyboard.press("Escape")
    page.unroute("**/api/admin/shares**")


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
