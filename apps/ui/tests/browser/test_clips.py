"""Clips has its own tab in Settings, with ready-made words, and is left out of the Extensions window."""
import json
import tempfile
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from harness import free_port, start


def config(data):
    return json.loads((data / "plugins/clips.json").read_text(encoding="utf-8"))


def saved(page, action):
    with page.expect_response(lambda r: r.url.endswith("/api/admin/plugin/clips") and r.request.method == "PUT") as sent:
        action()
    assert sent.value.ok, sent.value.text()


with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder, sync_playwright() as p:
    data, port = Path(folder), free_port()
    (data / "plugins").mkdir()
    # Nothing records or listens on the computer that runs this.
    (data / "plugins/clips.json").write_text(json.dumps({"when": "manual"}), encoding="utf-8")
    server = start(data, port)
    try:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1600, "height": 900}, locale="en-US")
        page.goto(f"http://127.0.0.1:{port}/edit")
        page.wait_for_selector(".ed-grid")
        page.get_by_role("button", name="Settings", exact=True).click()
        page.get_by_role("tab", name="Clips", exact=True).click()
        panel = page.locator("#settings-panel")
        expect(panel.locator("h3")).to_contain_text("Experimental")

        panel.get_by_role("tab", name="Automatic clips", exact=True).click()
        expect(panel.locator("#set-clips-banks")).to_have_count(0)
        saved(page, lambda: panel.locator("#set-clips-auto .switch").click())
        banks = panel.locator("#set-clips-banks")
        surprise, own = (banks.locator(".bank", has=page.get_by_text(name, exact=True)) for name in ("Surprise", "My own words"))
        expect(surprise).to_contain_text("oh my god")
        surprise.get_by_role("button", expanded=False).click()
        saved(page, lambda: surprise.get_by_role("button", name="Remove no way", exact=True).click())
        assert "no way" not in config(data)["banks"]["surprise"]["words"]
        saved(page, lambda: surprise.get_by_role("button", name="Go back to the original words", exact=True).click())
        assert "words" not in config(data)["banks"]["surprise"], "it follows the language again"
        own.get_by_role("button", expanded=False).click()
        own.get_by_role("textbox").fill("pineapple, watch this")
        saved(page, lambda: own.get_by_role("textbox").press("Enter"))
        banked = config(data)["banks"]
        assert banked["own"] == {"words": ["pineapple", "watch this"], "on": True} and banked["kills"] == {"on": False}, banked

        page.get_by_role("searchbox", name="Search settings").fill("bitrate")
        page.locator(".settings-found button").first.click()
        expect(panel.locator("#set-clips-bitrate")).to_be_visible()

        page.get_by_role("dialog").get_by_role("button", name="Close", exact=True).click()
        page.get_by_role("button", name="Extensions", exact=True).click()
        expect(page.locator(".ext-row[data-ids]").first).to_be_visible()
        expect(page.locator(".ext-row[data-ids~=clips]")).to_have_count(0)
        page.get_by_role("searchbox", name="Search extensions").fill("clips")
        page.locator(".ext-row", has_text="Settings").click()
        saved(page, lambda: panel.locator("#set-clips .switch").click())
        expect(panel.get_by_role("tab", name="Automatic clips", exact=True)).to_have_count(0)
        browser.close()
    finally:
        server.terminate()
        server.wait(timeout=10)
print("clips settings: ok")
