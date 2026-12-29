"""The widget store inside the editor. Run by test_widget_setup.py."""
import os
import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect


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
