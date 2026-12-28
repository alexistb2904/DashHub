import json
import os
import re
import sys
import tempfile
from collections import Counter
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

from test_ui import MENU_AT, free_port, start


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


def check_widget_shop(page, base):
    card = lambda slug, title, **more: {"slug": slug, "kind": "widget", "title": title, "summary": f"About {title}", "author": "ada", "tags": ["home"], "downloads": 3, "rating": None, "ratings": 0,
                                        "flags": {"html": True, "runs": []}, "preview": {"w": 4, "h": 2}, "url": f"https://dashhub.alexistb.com/widgets/{slug}", **more}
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
    left.get_by_role("button", name='Look for "metronom" in the widget store').click()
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
    expect(second.get_by_role("link", name="See on the site: Metronome")).to_have_attribute("href", "https://dashhub.alexistb.com/widgets/metro")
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


def check_rail(page, directory):
    names = lambda: [p["name"] for p in json.loads((Path(directory) / "deck.json").read_text(encoding="utf-8"))["pages"]]
    before = names()
    keys = page.locator(".hub > .rail .rail-btn")
    first, third = (keys.nth(i).bounding_box() for i in (0, 2))
    page.mouse.move(first["x"] + first["width"] / 2, first["y"] + first["height"] / 2)
    page.mouse.down()
    page.mouse.move(third["x"] + third["width"] / 2 + 4, third["y"] + third["height"] / 2 + 4, steps=6)
    page.wait_for_timeout(200)
    page.mouse.up()
    wanted = [*before[1:3], before[0], *before[3:]]
    for _ in range(30):
        if names() == wanted:
            break
        page.wait_for_timeout(200)
    assert names() == wanted, names()


def open_profile(page, name):
    """The profiles that suit this PC come first, the others are folded."""
    tile, more = page.locator(f".su-pick[aria-label='{name}']"), page.locator(".su-more-apps > summary")
    more.wait_for()
    if not tile.count():
        more.click()
    tile.wait_for()
    return tile


def check_ai_pages(page, base, directory):
    page.goto(f"{base}/setup?step=apps")
    page.get_by_role("button", name="Continue", exact=True).click()
    open_profile(page, "Streamer").click()
    page.get_by_role("button", name="Continue", exact=True).click()
    page.get_by_role("button", name="Replace my pages", exact=True).click()
    expect(page.get_by_role("heading", name="Want to add more pages?", exact=True)).to_be_visible()
    page.locator(".su-stepbtn").filter(has_text="Profiles").click()
    page.get_by_role("button", name="Let your AI build it").click()
    clock = {"id": "w1", "type": "clock", "x": 0, "y": 0, "w": 6, "h": 4}
    made = {"format": "dashhub.profile", "version": 1, "profile": {"name": "From my AI", "icon": "star", "trigger": "manual"},
            "pages": [{"id": "p1", "name": "Made by my AI", "icon": "star", "cols": 16, "rows": 10, "widgets": [clock]}], "sequences": []}
    page.get_by_role("textbox", name="Paste its answer here").fill(f"```json\n{json.dumps(made)}\n```")
    page.get_by_role("button", name="See what it made").click()
    page.locator(".import-foot .primary").click()
    expect(page.get_by_role("button", name="Keep my pages", exact=True)).to_have_attribute("aria-pressed", "true")
    open_profile(page, "Gamer").click()
    page.get_by_role("button", name="Continue", exact=True).click()
    expect(page.get_by_role("button", name="Replace my pages", exact=True)).to_be_visible()
    page.get_by_role("button", name="Cancel", exact=True).click()
    assert "Made by my AI" in [p["name"] for p in json.loads((Path(directory) / "deck.json").read_text(encoding="utf-8"))["pages"]]


def past_settings(page):
    """The step of the extensions only shows when one of them needs something."""
    heading = page.locator(".su-step h1")
    expect(heading).to_have_text(re.compile("Set up your extensions|Connect your screen"))
    if heading.text_content() == "Set up your extensions":
        page.get_by_role("button", name="Continue", exact=True).click()
    expect(page.get_by_role("heading", name="Connect your screen", exact=True)).to_be_visible()


def check_changed_mind(page, base):
    enabled = lambda: {p["id"] for p in page.request.get(f"{base}/api/manifest").json()["plugins"] if p["enabled"]}
    listed = page.request.get(f"{base}/api/admin/catalogue").json()
    pages = next(p for p in listed["profiles"] if p["id"] == "streamer")["pages"]
    page.goto(f"{base}/setup?step=apps")
    page.get_by_role("button", name="Continue", exact=True).click()
    streamer = open_profile(page, "Streamer")
    page.wait_for_load_state("networkidle")
    before = enabled()
    needs = {n["id"] for t in listed["templates"] if t["id"] in pages for n in t["needs"]} - before
    assert needs, "the profile turns something on"

    def settles(wanted):
        for _ in range(40):
            if enabled() == wanted:
                break
            page.wait_for_timeout(200)
        page.wait_for_timeout(600)
        assert enabled() == wanted, enabled() ^ wanted

    for clicks, wanted in ((4, before), (5, before | needs)):
        for _ in range(clicks):
            streamer.click()
            page.wait_for_timeout(40)
        settles(wanted)
    page.locator(".su-stepbtn").filter(has_text="Pages").click()
    page.get_by_role("button", name="Replace my pages", exact=True).click()
    more = page.get_by_role("heading", name="Want to add more pages?", exact=True)
    expect(more).to_be_visible()
    back = page.locator(".su-stepbtn").filter(has_text="Profiles")
    back.click()
    page.get_by_role("button", name="Keep my pages", exact=True).click()
    settles(before | needs)
    page.get_by_role("button", name="Continue", exact=True).click()
    past_settings(page)
    back.click()
    open_profile(page, "Everyday").click()
    page.get_by_role("button", name="Skip", exact=True).click()
    expect(more).to_be_visible()
    settles(before | needs)
    back.click()
    expect(page.locator(".su-picked")).to_contain_text("Streamer profile")


def check_minimal(page, base, directory):
    read = lambda name="deck.json": json.loads((Path(directory) / name).read_text(encoding="utf-8"))
    button = lambda name: page.get_by_role("button", name=name, exact=True)
    step = lambda name: page.locator(".su-stepbtn").filter(has_text=name).click()
    style = lambda name: page.locator(".su-styles .su-key", has_text=name).click()
    connect = page.get_by_role("heading", name="Connect your phone or tablet", exact=True)
    mine = {**read(), "theme": {"accent": "#3f8fb0", "bar": "show", "dots": False}, "automations": []}
    assert page.request.put(f"{base}/api/admin/deck", data={**mine, "rev": None}).ok
    mine = read()

    def starts():
        button("Get started").click()
        expect(page.locator(".su-stepbtn[aria-current=step]")).to_contain_text("Where")
        expect(page.locator(".su-devices .su-key.on")).to_contain_text("Android phone or tablet")
        expect(page.locator(".su-places")).to_have_count(0)
        button("Continue").click()

    def reaches_the_end():
        for name in ("Theme", "Apps"):
            expect(page.locator(".su-stepbtn[aria-current=step]")).to_contain_text(name)
            if name == "Apps":
                expect(page.locator(".su-app").first).to_be_visible()
                expect(page.get_by_text("Looking for apps and local devices")).to_have_count(0)
            button("Continue").click()

    page.goto(f"{base}/setup")
    starts()
    style("Minimal")
    button("Continue").click()
    reaches_the_end()
    button("Cancel").click()
    page.wait_for_timeout(800)
    parts = lambda deck: {k: v for k, v in deck.items() if k not in ("theme", "rev")}
    assert parts(read()) == parts(mine), "no page nor automation of the owner changes before they say yes"
    button("Continue").click()
    button("Replace my pages").click()
    expect(connect).to_be_visible()
    made = read()
    assert made["theme"]["look"]["id"] == "minimal" and made["automations"] and made["pages"] != mine["pages"]
    assert read("deck.backup.json")["pages"] == mine["pages"]
    step("Style")
    style("Complete")
    page.wait_for_timeout(1000)
    assert {k: v for k, v in read()["theme"].items() if k != "previous"} == mine["theme"], "the theme of before comes back whole"
    style("Minimal")
    page.locator(".su-autos .switch").click()
    button("Continue").click()
    reaches_the_end()
    expect(connect).to_be_visible()
    assert read()["theme"]["look"]["id"] == "minimal" and not read()["automations"], "an automation of the setup goes when it is turned off"
    assert read("deck.backup.json")["pages"] == mine["pages"], "a second build keeps the owner's copy"

    found = {pid: {"detected": pid != "epic", "suggested": wanted, "configured": True, "app": None}
             for pid, wanted in (("github", True), ("obs", None), ("epic", False))}
    enabled = lambda: {p["id"] for p in page.request.get(f"{base}/api/manifest").json()["plugins"] if p["enabled"]}
    page.route("**/api/admin/setup/apps", lambda route: route.fulfill(json=found))
    turn = lambda pid, on: page.request.put(f"{base}/api/admin/plugin/{pid}", data={"enabled": on})
    for pid, on in (("github", False), ("obs", True), ("epic", True)):
        assert turn(pid, on).ok
    # Run again, reloaded halfway with its pages made, then new on an empty deck.
    for onboarded, new in ((True, False), (False, False), (False, True)):
        assert page.request.put(f"{base}/api/admin/settings", data={"onboarded": onboarded}).ok
        if new:
            empty = {"id": "blank", "name": "Page", "icon": "grid", "cols": 16, "rows": 10, "widgets": []}
            assert page.request.put(f"{base}/api/admin/deck", data={**read(), "pages": [empty], "profiles": [], "automations": [], "rev": None}).ok
        page.goto(f"{base}/setup")
        starts()
        expect(page.locator(".su-styles .su-key.on")).to_have_count(int(new))
        if new:
            expect(page.locator(".su-styles .su-key.on")).to_contain_text("Complete")
        style("Minimal")
        button("Continue").click()
        reaches_the_end()
        if not new:
            button("Replace my pages").click()
        expect(connect).to_be_visible()
        now = enabled()
        assert "github" in now, "what the PC has is turned on"
        assert ("epic" in now) == (not new) and "obs" in now, "only a new setup turns a launcher off, and OBS is left alone"
        turn("github", False)
    page.unroute("**/api/admin/setup/apps")
    assert page.request.put(f"{base}/api/admin/settings", data={"onboarded": True}).ok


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


def main():
    with tempfile.TemporaryDirectory(prefix="dashhub-widget-setup-") as directory, sync_playwright() as pw:
        port = free_port()
        base = f"http://127.0.0.1:{port}"
        server = start(Path(directory), port)
        try:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={"width": 1600, "height": 820})
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.set_default_timeout(12000)
            # The setup has a step of its own on macOS and on some Linux PCs: test_ui.py covers it.
            for system in ("macos/permissions", "linux"):
                page.route(f"**/api/admin/{system}", lambda route: route.fulfill(json={}))
            for plugin in ("steam", "github", "jellyfin", "twitch"):
                assert page.request.put(f"{base}/api/admin/plugin/{plugin}", data={"enabled": False}).ok
            page.goto(f"{base}/edit")
            page.wait_for_function("() => window.DashHub?.plugins.value.some((p) => p.id === 'push')")
            check_catalog(page)
            page.get_by_role("button", name="Extensions", exact=True).click()
            modal = page.get_by_role("dialog")
            modal.get_by_role("searchbox", name="Search extensions").fill("Screen brightness")
            modal.locator(".ext-list").get_by_text("Screen brightness", exact=True).click()
            expect(modal.get_by_role("heading", name="Screen brightness", exact=True)).to_be_visible()
            modal.get_by_role("button", name="Close", exact=True).click()
            check_extension_menu(page, base)
            check_casts(page, base)
            page.locator(".lib-cat").get_by_text("Computer", exact=True).click()
            expect(page.locator(".lib-add").filter(has_text="Screen brightness")).to_have_count(1)
            search = page.get_by_role("searchbox", name="Search the library")
            search.fill("Steam friends")
            item = page.locator(".lib-add").filter(has_text="Steam friends")
            expect(item).to_have_count(1)
            source = item.bounding_box()
            target = page.locator(".ed-grid").bounding_box()
            assert source and target
            page.mouse.move(source["x"] + 20, source["y"] + source["height"] / 2)
            page.mouse.down()
            page.mouse.move(target["x"] + target["width"] / 2, target["y"] + target["height"] / 2, steps=12)
            page.mouse.up()
            expect(modal).to_be_visible()
            expect(modal.locator('input[type="password"]')).to_be_visible()
            expect(modal.get_by_role("button", name="Turn on", exact=True)).to_be_disabled()
            screenshots = os.environ.get("DASHHUB_TEST_SCREENSHOTS")
            if screenshots:
                page.screenshot(path=str(Path(screenshots) / "widget-setup.png"), animations="disabled")
            modal.locator('input[type="password"]').fill("fixture-not-a-valid-key")
            modal.get_by_role("button", name="Turn on", exact=True).click()
            expect(modal).to_have_count(0)
            expect(page.locator(".ed-tile")).to_have_count(1)
            manifest = page.request.get(f"{base}/api/manifest").json()
            steam = next(p for p in manifest["plugins"] if p["id"] == "steam")
            assert steam["enabled"] and steam["secrets_set"] == ["key"] and steam["config"]["key"] == ""

            search.fill("GitHub stars")
            stars = page.locator(".lib-add").filter(has_text="GitHub stars")
            expect(stars).to_have_count(1)
            stars.click()
            expect(modal).to_be_visible()
            expect(modal.locator('input[type="password"]')).to_have_count(0)
            modal.get_by_role("button", name="Turn on", exact=True).click()
            page.locator(".ed-right .field").filter(has_text="Repository").locator(".select-btn").first.click()
            page.locator(".select-pop:popover-open .select-search").fill("owner/repo")
            page.locator(".select-pop:popover-open .select-opt").filter(has_text="owner/repo").click()
            expect(page.locator(".save.saved")).to_be_visible()
            doc = json.loads((Path(directory) / "deck.json").read_text(encoding="utf-8"))
            tile = next(w for w in doc["pages"][0]["widgets"] if w["type"] == "github.stars")
            assert tile["repository"] == "owner/repo"
            assert "fixture-not-a-valid-key" not in json.dumps(doc)

            page.get_by_role("button", name="New page", exact=True).click()
            page.get_by_role("menuitem", name="Add pages from the catalogue").click()
            find = modal.get_by_role("searchbox", name="Search the catalogue")
            find.fill("Twitch chat")
            modal.locator(".cat-row").filter(has=page.get_by_text("Twitch chat", exact=True)).click()
            expect(modal.locator(".cat-stage [data-type='twitch.chat']")).to_contain_text("harborlight")
            expect(modal.get_by_text("Example data", exact=True)).to_be_visible()
            manifest = page.request.get(f"{base}/api/manifest").json()
            assert not next(p for p in manifest["plugins"] if p["id"] == "twitch")["enabled"], "looking at a page turns nothing on"
            find.fill("zzzz")
            expect(modal.get_by_text('Nothing matches "zzzz".', exact=True)).to_be_visible()
            find.fill("")
            modal.locator('.cat-row[aria-current="true"]').press("End")
            expect(modal.locator('.cat-row[aria-current="true"]')).to_be_focused()
            laptop = next(x for x in page.request.get(f"{base}/api/admin/catalogue").json()["templates"] if x["id"] == "laptop")
            find.fill(laptop["name"])
            modal.locator(".cat-row").filter(has=page.get_by_text(laptop["name"], exact=True)).click()
            expect(modal.locator('.cat-row[aria-current="true"]')).to_have_count(1)
            expect(modal.locator(".cat-stage .tile").first).to_be_visible()
            modal.get_by_role("button", name="Add 1 page", exact=True).click()
            expect(modal).to_have_count(0)
            expect(page.locator(".pagetab.on")).to_contain_text(laptop["name"])
            expect(page.locator(".ed-tile")).to_have_count(len(laptop["page"]["widgets"]))
            page.locator(".ed-tile").first.click()
            page.locator(".ed-right .select-btn").filter(has_text="Screen brightness").click()
            picker = page.locator(".select-pop:popover-open")
            expect(picker.locator(".select-group").get_by_text("Computer", exact=True)).to_be_visible()
            expect(picker.locator(".select-group").get_by_text("Screen brightness", exact=True)).to_have_count(0)

            page.goto(f"{base}/edit?studio=1#automations")
            page.get_by_role("button", name="Templates", exact=True).click()
            page.get_by_role("searchbox", name="Search templates").fill("Cinema mode")
            expect(page.locator(".tpl")).to_have_count(1)
            page.get_by_role("button", name="Automations", exact=True).click()
            page.locator(".kind[data-card=time]").click()
            page.get_by_role("button", name="Continue", exact=True).click()
            page.get_by_role("button", name="Add an action", exact=True).click()
            palette = page.get_by_role("dialog", name="Add an action")
            palette.get_by_role("searchbox").fill("brightness")
            group = palette.locator("section").filter(has=page.get_by_role("heading", name="Computer", exact=True))
            expect(group.get_by_role("button", name="Set brightness", exact=True)).to_be_visible()
            expect(group.get_by_role("button", name="Increase brightness", exact=True)).to_be_visible()
            expect(group.get_by_role("button", name="Decrease brightness", exact=True)).to_be_visible()
            palette.get_by_role("searchbox").fill("Start or stop recording")
            expect(palette.get_by_role("button", name="Start or stop recording · OBS Studio", exact=True)).to_be_visible()
            expect(palette.get_by_role("button", name="Start or stop recording · Streamlabs Desktop")).to_be_visible()

            page.set_viewport_size({"width": 1024, "height": 700})
            page.goto(f"{base}/setup")
            page.get_by_role("button", name="Get started", exact=True).click()
            page.get_by_role("button", name="Continue", exact=True).click()
            profiles_step = page.locator(".su-stepbtn").filter(has_text="Profiles")
            page.locator(".su-styles .su-key", has_text="Minimal").click()
            expect(profiles_step).to_have_count(0)
            page.locator(".su-styles .su-key", has_text="Complete").click()
            expect(profiles_step).to_have_count(1)
            page.get_by_role("button", name="Continue", exact=True).click()
            expect(page.get_by_role("heading", name="Pick your theme", exact=True)).to_be_visible()
            page.get_by_role("button", name="Let your AI design it").click()
            answer = page.get_by_role("textbox", name="Paste its answer here")
            answer.fill("Sorry, no theme today.")
            page.get_by_role("button", name="Use this theme").click()
            expect(page.get_by_role("alert")).to_contain_text("no code in this text")
            answer.fill('Here you go:\n```json\n{"dashhub_theme": 1, "name": "Harbor", "accent": "#3f8fb0"}\n```\nEnjoy {it}!')
            page.get_by_role("button", name="Use this theme").click()
            expect(page.get_by_role("button", name="Harbor").first).to_have_attribute("aria-pressed", "true")
            page.locator(".color-card", has_text="Tiles").click()
            page.get_by_role("button", name="Transparent", exact=True).click()
            expect(page.locator(".color-card", has_text="Tiles")).to_contain_text("Transparent")
            page.keyboard.press("Escape")
            page.get_by_role("button", name="Minimal", exact=True).click()
            expect(page.get_by_role("dialog")).to_have_count(0)
            page.evaluate("() => { const { state } = window.DashHub; state.subscribe((v) => { if (v.appearance?.accent !== '#12a5c8') state.value = { ...v, appearance: { os: 'Windows', accent: '#12a5c8' } }; }); }")
            editor = page.locator(".su-look-accent", has_text="Editor accent")
            expect(editor.get_by_role("button", name="Same as the theme")).to_have_attribute("aria-pressed", "true")
            editor.get_by_role("button", name="Windows accent color").click()
            expect(editor.get_by_role("button", name="Windows accent color")).to_have_attribute("aria-pressed", "true")
            page.wait_for_function("document.documentElement.style.getPropertyValue('--accent-raw') === document.querySelector('.su-look-accent + .su-look-accent .swatch.auto.on')?.style.getPropertyValue('--c')")
            page.locator(".color-card", has_text="Tiles").click()
            page.locator(".color-pop:popover-open input").last.fill("#1f1a")
            page.keyboard.press("Escape")
            page.get_by_role("radio", name="Top", exact=True).click()
            page.get_by_role("button", name="Continue", exact=True).click()
            expect(page.get_by_role("heading", name="Pick your theme", exact=True)).to_have_count(0)
            page.goto(f"{base}/setup?step=apps")
            expect(page.get_by_role("heading", name="Which apps do you use?", exact=True)).to_be_visible()
            page.get_by_role("searchbox", name="Find an app or an extension").fill("Jellyfin")
            jellyfin = page.get_by_role("button", name="Jellyfin", exact=True)
            jellyfin.click()
            expect(jellyfin).to_have_attribute("aria-pressed", "true")
            page.get_by_role("button", name="Continue", exact=True).click()
            expect(page.get_by_role("heading", name="What do you want to see?", exact=True)).to_be_visible()
            expect(page.get_by_role("button", name="Keep my pages", exact=True)).to_have_attribute("aria-pressed", "true")
            listed = page.request.get(f"{base}/api/admin/catalogue").json()
            named = {x["id"]: x["name"] for x in listed["templates"]}
            packs = {p["name"]: [named[t] for t in p["pages"]] for p in listed["profiles"]}
            picked = page.locator(".su-picked")
            gamer = open_profile(page, "Gamer")
            gamer.hover()
            expect(page.locator(".su-shown b")).to_have_text("Gamer")
            expect(page.locator(".su-look-stage .page .tile").first).to_be_visible()
            expect(gamer).to_have_attribute("aria-pressed", "false")
            gamer.click()
            expect(gamer).to_have_attribute("aria-pressed", "true")
            expect(page.get_by_role("button", name="Keep my pages", exact=True)).to_have_attribute("aria-pressed", "false")
            expect(picked).to_contain_text(f"{len(packs['Gamer'])} pages selected · Gamer profile")
            for name in ("Everyday", "Discord"):
                open_profile(page, name).click()
            page.get_by_role("button", name="Continue", exact=True).click()
            page.get_by_role("button", name="Replace my pages", exact=True).click()
            expect(page.get_by_role("heading", name="Want to add more pages?", exact=True)).to_be_visible()
            page.get_by_role("searchbox", name="Search the catalogue").fill("Weather")
            page.locator(".su-pick[aria-label='Weather']").click()
            expected = list(dict.fromkeys([*packs["Everyday"], "Weather", *packs["Gamer"], *packs["Discord"]]))
            expect(picked).to_contain_text(f"{len(expected)} pages selected · 3 profiles, Everyday first")
            if screenshots:
                page.screenshot(path=str(Path(screenshots) / "onboarding-want.png"), animations="disabled")
            page.get_by_role("searchbox", name="Search the catalogue").fill("")
            expect(page.get_by_role("group", name="Catalogue", exact=True).get_by_role("button", name=re.compile("^All"))).to_have_attribute("aria-pressed", "true")
            expect(page.locator(".su-app-config")).to_have_count(0)
            page.get_by_role("button", name="Continue", exact=True).click()
            page.locator(".su-setup-list").get_by_role("button", name="Jellyfin", exact=True).click()
            expect(page.get_by_role("heading", name="Jellyfin", exact=True)).to_be_visible()
            past_settings(page)
            theme = json.loads((Path(directory) / "deck.json").read_text(encoding="utf-8"))["theme"]
            assert (theme["look"]["id"], theme["look"]["nav"], theme["side"]) == ("minimal", "slim", "top"), theme
            page.get_by_role("button", name="Open the editor", exact=True).click()
            page.wait_for_url("**/edit")
            page.wait_for_selector(".pagetab")
            doc = json.loads((Path(directory) / "deck.json").read_text(encoding="utf-8"))
            assert [p["name"] for p in doc["pages"]] == expected, "a page of two profiles exists once"
            profiles = {p["name"]: [next(x["name"] for x in doc["pages"] if x["id"] == i) for i in p["pages"]] for p in doc["profiles"]}
            assert profiles == {"Everyday": list(dict.fromkeys([*packs["Everyday"], "Weather"])), "Gamer": packs["Gamer"], "Discord": packs["Discord"]}, profiles
            assert next(p["id"] for p in doc["profiles"] if p["name"] == "Everyday") == doc["defaultProfile"]
            manifest = page.request.get(f"{base}/api/manifest").json()
            assert next(p for p in manifest["plugins"] if p["id"] == "jellyfin")["enabled"]
            assert next(p for p in manifest["plugins"] if p["id"] == "weather")["enabled"]
            check_rail(page, directory)
            check_changed_mind(page, base)
            check_ai_pages(page, base, directory)
            check_minimal(page, base, directory)
            check_usage_refresh(page, base)
            check_required_extensions(page, base)
            check_widget_shop(page, base)
            assert not errors, errors
            print("widget setup, page catalogue and onboarding: ok")
        finally:
            server.terminate()
            server.wait(10)


if __name__ == "__main__":
    main()
