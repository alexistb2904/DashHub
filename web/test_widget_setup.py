"""Browser coverage for extension setup, the page catalogue and onboarding."""
import json
import os
import tempfile
from collections import Counter
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from test_ui import free_port, start


def check_catalog(page):
    nav = page.locator(".lib-cat")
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
    nav.get_by_text("Websites", exact=True).click()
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


def main():
    with tempfile.TemporaryDirectory(prefix="dashhub-widget-setup-") as directory, sync_playwright() as pw:
        port = free_port()
        base = f"http://127.0.0.1:{port}"
        server = start(Path(directory), port)
        try:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={"width": 1280, "height": 820})
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.set_default_timeout(12000)
            for plugin in ("steam", "github", "jellyfin"):
                assert page.request.put(f"{base}/api/admin/plugin/{plugin}", data={"enabled": False}).ok
            page.goto(f"{base}/edit")
            page.wait_for_function("() => window.DashHub?.plugins.value.some((p) => p.id === 'push')")
            check_catalog(page)
            page.get_by_role("button", name="Extensions", exact=True).click()
            modal = page.get_by_role("dialog")
            modal.get_by_role("searchbox", name="Search extensions").fill("Screen brightness")
            modal.get_by_role("tab", name="Computer", exact=True).click()
            expect(modal.get_by_role("heading", name="Screen brightness", exact=True)).to_be_visible()
            expect(modal.get_by_role("tab", name="Screen brightness", exact=True)).to_have_count(0)
            modal.get_by_role("button", name="Close", exact=True).click()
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
            repo = page.get_by_role("textbox", name="Repository", exact=True)
            repo.fill("owner/repo")
            expect(page.locator(".save.saved")).to_be_visible()
            doc = json.loads((Path(directory) / "deck.json").read_text(encoding="utf-8"))
            tile = next(w for w in doc["pages"][0]["widgets"] if w["type"] == "github.stars")
            assert tile["repository"] == "owner/repo"
            assert "fixture-not-a-valid-key" not in json.dumps(doc)

            page.get_by_role("button", name="Add pages from the catalogue", exact=True).click()
            expect(modal.get_by_role("radio")).to_have_count(16)
            expect(modal.get_by_role("radio", name="For you", exact=True)).to_have_attribute("aria-checked", "true")
            modal.get_by_role("searchbox", name="Search pages").fill("Evening controls")
            modal.locator(".cat-card").filter(has_text="Evening controls").click()
            expect(modal.locator(".cat-card.on")).to_have_count(1)
            modal.get_by_role("button", name="Add 1 page", exact=True).click()
            expect(modal).to_have_count(0)
            expect(page.locator(".pagetab.on")).to_contain_text("Evening controls")
            expect(page.locator(".ed-tile")).to_have_count(3)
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
            page.get_by_role("button", name="Create an automation", exact=True).click()
            page.get_by_role("button", name="Add an action", exact=True).click()
            palette = page.get_by_role("dialog", name="Add an action")
            palette.get_by_role("searchbox").fill("brightness")
            group = palette.locator("section").filter(has=page.get_by_role("heading", name="Computer", exact=True))
            expect(group.get_by_role("button", name="Set brightness", exact=True)).to_be_visible()
            expect(group.get_by_role("button", name="Increase brightness", exact=True)).to_be_visible()
            expect(group.get_by_role("button", name="Decrease brightness", exact=True)).to_be_visible()
            palette.get_by_role("searchbox").fill("Start or stop recording")
            expect(palette.get_by_role("button", name="Start or stop recording · OBS Studio", exact=True)).to_be_visible()
            expect(palette.get_by_role("button", name="Start or stop recording · Streamlabs Desktop", exact=True)).to_be_visible()

            app = {"slug": "fixture", "title": "Community extension", "summary": "Extension for this test",
                   "author": "Test author", "url": "https://example.com/extensions/fixture", "builtin": False, "installed": False}
            release = {"tag": "v1.0", "version": "1.0", "dashhub": "0.3.6"}
            page.route("**/api/admin/market", lambda route: route.fulfill(json={"extensions": [app]}))
            page.route("**/api/admin/market/fixture", lambda route: route.fulfill(json={
                **app, "author": {"name": app["author"]}, "releases": [release], "latest": release, "compatible": True,
            }))
            installed, restarted = [], []

            def install(route):
                installed.append(route.request.post_data_json)
                route.fulfill(json={"ok": True, "restart": True})

            def restart(route):
                restarted.append(route.request.method)
                route.fulfill(json={"port": port})

            page.route("**/api/admin/market/install", install)
            page.route("**/api/admin/restart", restart)
            page.set_viewport_size({"width": 1024, "height": 700})
            page.goto(f"{base}/setup?step=apps")
            page.get_by_role("searchbox", name="Search extensions").fill("Jellyfin")
            jellyfin = page.get_by_role("button", name="Jellyfin", exact=True)
            expect(jellyfin).to_be_visible()
            jellyfin.click()
            page.get_by_role("button", name="Continue", exact=True).click()
            expect(page.locator(".mk")).to_be_visible()
            expect(page.locator(".mk-name")).to_contain_text("Community extension")
            if screenshots:
                page.screenshot(path=str(Path(screenshots) / "onboarding-market.png"), animations="disabled")
            page.get_by_role("button", name="Install Community extension").click()
            modal.get_by_role("button", name="Install", exact=True).click()
            expect(modal.get_by_role("status")).to_contain_text("ready to load")
            modal.get_by_role("button", name="Close", exact=True).last.click()
            assert installed == [{"slug": "fixture", "tag": "v1.0"}]
            page.get_by_role("button", name="Skip", exact=True).click()
            expect(page.get_by_role("heading", name="Connect your apps", exact=True)).to_be_visible()
            page.get_by_role("button", name="Skip", exact=True).click()
            expect(page.get_by_role("button", name="Keep my pages", exact=True)).to_have_attribute("aria-pressed", "true")
            page.get_by_role("radio", name="Focus and wellbeing", exact=True).click()
            pack = page.locator(".cat-pack")
            expect(pack).to_have_count(1)
            if pack.get_by_role("button", name="Profile chosen", exact=True).count() == 0:
                pack.get_by_role("button", name="Use this profile", exact=True).click()
            expect(page.locator(".cat-card.on")).to_have_count(3)
            expect(page.locator(".su-picked")).to_contain_text("3 pages selected")
            page.get_by_role("button", name="Open the editor", exact=True).click()
            page.wait_for_url("**/edit")
            expect(page.locator(".pagetab.on")).to_contain_text("Focus")
            assert restarted == ["POST"]
            manifest = page.request.get(f"{base}/api/manifest").json()
            assert next(p for p in manifest["plugins"] if p["id"] == "jellyfin")["enabled"]
            check_usage_refresh(page, base)
            assert not errors, errors
            print("widget setup, page catalogue and onboarding: ok")
        finally:
            server.terminate()
            server.wait(10)


if __name__ == "__main__":
    main()
