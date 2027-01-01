# Needs apps/ui/dist (pnpm build) and Playwright with Chromium (default) or WebKit. Opt-in extensions are turned on, since one of them broke 0.3.0.
import base64
import io
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

from check_html_widgets import check_html_colours, check_html_cover, check_html_early_state, check_html_pace, check_html_sound, check_html_widget, check_shared_webrtc, check_widget_code
from check_hub import check_agent_conversation, check_cast_receiver, check_guess, check_hold_slider, check_live_stream, check_lost_screen, check_page_swipe, check_pet_saver, check_pet_sheet, check_pinned_profile, check_printer_countdown, check_readouts, check_sent_screen, check_waiting_requests
from check_themes import CONTRAST, check_light_mode, check_themes
from harness import free_port, start


def check_macos_setup(page, base):
    page.goto(f"{base}/setup")
    page.get_by_role("button", name="Get started", exact=True).click()
    page.get_by_role("button", name="Continue", exact=True).click()
    page.locator(".su-styles .su-key", has_text="Complete").click()
    page.get_by_role("button", name="Continue", exact=True).click()
    page.get_by_role("heading", name="Pick your theme", exact=True).wait_for()
    page.get_by_role("button", name="Continue", exact=True).click()
    page.get_by_role("heading", name="macOS permissions", exact=True).wait_for()
    page.get_by_role("button", name="Request access", exact=True).wait_for()
    page.goto(f"{base}/setup?step=macos")
    page.get_by_role("heading", name="macOS permissions", exact=True).wait_for()
    page.get_by_role("button", name="Check again", exact=True).click()
    print("macOS onboarding: permission guide available without triggering consent")


def check_previews(page, base):
    page.goto(f"{base}/edit")
    page.wait_for_selector(".ed-grid")
    peeks = 0
    for cat in page.locator(".lib-cat").all():
        cat.click()
        for item in page.locator(".lib-row .lib-add").all():
            item.dispatch_event("pointerenter", {"pointerType": "mouse"})
            page.wait_for_selector(".lib-peek", timeout=3000)
            peeks += 1
            item.dispatch_event("pointerleave", {"pointerType": "mouse"})
    assert peeks > 50, f"only {peeks} widgets in the library"
    assert page.locator(".missing").count() == 0, "a widget shows an error in the editor"
    print(f"editor: {peeks} widget previews")


def check_profiles_and_apis(page):
    page.get_by_role("button", name="Profiles", exact=True).click()
    page.locator(".studio-tab.on", has_text="Profiles").wait_for(timeout=3000)
    page.get_by_role("button", name="Back to the editor", exact=True).click()
    page.wait_for_selector(".ed-grid")
    page.get_by_role("button", name="Automations and APIs", exact=True).click()
    page.wait_for_timeout(500)
    assert page.locator(".ed-grid").count() == 0, "the editor still shows under the automations"
    page.locator(".studio-tab", has_text="API requests").click()
    page.get_by_role("button", name="Create a request").click()
    page.wait_for_timeout(300)
    assert page.locator(".api-work .api-url").count() == 1, "a new API request opens its workspace"
    print("profiles and automations: opened")


def check_guided_automation(page):
    page.locator(".studio-tab[data-tab=automations]").click()
    page.locator(".kind[data-card=click]").click()
    page.locator(".keys-record").click()
    page.locator(".keys.listening").wait_for()
    page.keyboard.down("Control")
    page.locator(".guide h2").click()
    page.keyboard.up("Control")
    page.locator(".keycap", has_text="Left click").wait_for()
    page.locator(".btn[data-quick=hours]").click()
    page.get_by_role("button", name="Continue", exact=True).click()
    page.locator(".acts-ideas .chip", has_text="Type").click()
    page.locator(".kind[data-mode=again]").click()
    page.get_by_role("button", name="Continue", exact=True).click()
    page.locator(".guide-on").wait_for()
    page.get_by_role("button", name="See every setting", exact=True).click()
    page.locator(".save.saved").wait_for(timeout=8000)
    made = page.evaluate("window.DashHub.deck.value.automations.at(-1)")
    assert (made["trigger"]["kind"], made["trigger"]["keys"], made["trigger"]["button"]) == ("click", "ctrl", "left"), made
    assert made["repeat"]["mode"] == "again" and made["actions"][0]["do"] == "keyboard.text" and made["enabled"] is False, made
    assert made["name"].startswith("Ctrl + Left click") and [c["value"] for c in made["only"]["conds"][0]["conds"]] == ["540", "1080"], made
    print("automations: a guided one with a key, a click, hours and a loop")


def check_vision(page, base):
    """Leaves the settings open: check_light_mode starts from there."""
    page.goto(f"{base}/edit")
    page.wait_for_selector(".ed-grid")
    assert not page.evaluate(CONTRAST)["light"], "the editor starts dark"
    page.get_by_role("button", name="Settings", exact=True).click()
    pack_requests = []
    page.on("request", lambda request: pack_requests.append((request.method, request.url))
            if request.url.split("?")[0].endswith("/api/admin/vision/ocr") else None)
    with page.expect_response(lambda response: response.url == base + "/api/admin/vision/ocr"):
        page.get_by_role("tab", name="Vision", exact=True).click()
    page.get_by_text("Vision and OCR are experimental", exact=True).wait_for(timeout=4000)
    page.get_by_text("Optional OCR pack", exact=True).click()
    assert pack_requests == [("GET", base + "/api/admin/vision/ocr")], pack_requests

    image = Image.new("RGB", (4, 2), "#1648aa")
    image.paste("#48b22c", (2, 0, 4, 2))
    encoded = io.BytesIO()
    image.save(encoded, format="PNG")
    url = "data:image/png;base64," + base64.b64encode(encoded.getvalue()).decode()
    previews = []

    def preview(route):
        previews.append(route.request.post_data_json["monitor"])
        route.fulfill(json={"image": url, "width": 1280, "height": 640, "aspect": "2:1"})

    page.route("**/api/admin/vision/preview", preview)
    page.get_by_label("Display number", exact=True).fill("2")
    page.get_by_role("button", name="Show screen preview", exact=True).click()
    page.wait_for_function("() => document.querySelector('.vision-preview')?.naturalWidth === 4")
    area = page.locator(".vision-selection").get_attribute("style")
    picker = page.get_by_role("button", name="Pick from preview", exact=True)
    picker.click(timeout=4000)
    page.keyboard.press("Escape")
    assert picker.get_attribute("aria-pressed") == "false"
    picker.click()
    box = page.locator(".vision-preview").bounding_box()
    page.mouse.click(box["x"] + box["width"] * .75, box["y"] + box["height"] * .5)
    assert page.get_by_label("Target color", exact=True).input_value() == "#48b22c"
    assert page.locator(".vision-selection").get_attribute("style") == area
    assert previews == [2]
    page.unroute("**/api/admin/vision/preview", preview)


def check_update_ask(browser, base):
    view = {"supported": True, "reason": "", "status": "downloading", "automatic": True, "current": "1.0.0", "latest": "1.1.0", "notes": ""}
    posts = []

    def answer(route):
        if route.request.method == "POST":
            posts.append(route.request.post_data_json)
            view["status"] = "installing"
        route.fulfill(json=view)

    page = browser.new_page()
    page.route("**/api/admin/updates", answer)
    with page.expect_response("**/api/admin/updates"):
        page.goto(f"{base}/edit")
    card = page.locator(".update-ask")
    assert card.count() == 0, "a download that runs by itself asks nothing"
    view["status"] = "ready"
    card.get_by_role("button", name="Restart to update").click(timeout=10000)
    card.get_by_text("Installing").wait_for(timeout=4000)
    assert posts == [{"action": "install"}], posts
    view["status"] = "error"
    card.get_by_role("button", name="Update", exact=True).wait_for(timeout=10000)
    card.get_by_role("button", name="Later").click()
    card.wait_for(state="detached")
    with page.expect_response("**/api/admin/updates"):
        page.reload()
    page.wait_for_timeout(500)
    assert card.count() == 0, "closed until the next start"
    page.close()
    print("update card: it waits for the download, installs, and stays closed once closed")


def main():
    port = free_port()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        server = start(Path(tmp), port)
        errors = []
        try:
            with sync_playwright() as p:
                browser_name = sys.argv[1] if len(sys.argv) > 1 else "chromium"
                if browser_name not in ("chromium", "webkit"):
                    raise ValueError(f"Unknown test browser: {browser_name}")
                page = getattr(p, browser_name).launch().new_page(viewport={"width": 1600, "height": 1000}, service_workers="block", color_scheme="dark")
                # WebKit words a fetch cancelled by a reload like a refused one. The page is served from one origin, so nothing is refused.
                # The shared widget of the widget code check is meant to be refused its hidden addresses.
                note = lambda text: "due to access control checks" in text or "-884213.invalid" in text or errors.append(f"{page.url}: {text}")
                page.on("pageerror", lambda e: note(str(e)))
                # The server sees the games of this PC, and one without a cover is normal: the page shows its name instead.
                # The cover check plays a track without a picture on purpose.
                page.on("console", lambda m: m.type == "error" and not any(x in (m.location or {}).get("url", "") for x in ("/p/games/cover", "/p/media/art?t=Bare")) and note(f"{m.text} {(m.location or {}).get('url', '')}"))
                base = f"http://127.0.0.1:{port}"

                page.goto(f"{base}/")
                page.wait_for_selector("nav.rail")
                pages = page.locator("nav.rail > button.rail-btn:not(.rail-view)")
                for i in range(pages.count()):
                    pages.nth(i).click()
                    page.wait_for_timeout(300)
                print(f"hub: {pages.count()} pages")
                check_agent_conversation(page, Path(tmp))
                check_readouts(page)
                check_waiting_requests(page, base)
                check_hold_slider(page, base)
                check_guess(page)
                if sys.platform == "darwin":
                    check_macos_setup(page, base)
                check_previews(page, base)
                check_profiles_and_apis(page)
                check_guided_automation(page)
                check_vision(page, base)
                check_light_mode(page, base)
                check_widget_code(page, base)
                check_html_widget(page, base)
                check_html_sound(page, base)
                check_shared_webrtc(page, base)
                check_html_colours(page, base)
                check_html_early_state(page, base)
                check_html_cover(page, base)
                # Touches are sent through the DevTools protocol, which WebKit does not have.
                if browser_name == "chromium":
                    check_page_swipe(page.context.browser, base)
                check_html_pace(page.context.browser, base)
                check_printer_countdown(page.context.browser, base)
                check_live_stream(page.context.browser, base)
                check_cast_receiver(page.context.browser, base)
                check_pinned_profile(page.context.browser, base)
                page.goto("about:blank")  # A second open screen would take what is sent to the locked one.
                check_sent_screen(page.context.browser, base)
                check_lost_screen(page.context.browser, base)
                check_pet_saver(page.context.browser, base)
                check_pet_sheet(page.context.browser, base)
                check_themes(page, base)
                check_update_ask(page.context.browser, base)
        finally:
            if errors:
                print("errors in the page:\n" + "\n".join(dict.fromkeys(errors)))
            server.terminate()
            server.wait(10)
    if errors:
        sys.exit(1)
    print("ui: ok")


if __name__ == "__main__":
    main()
    # The separate macOS WebKit job does not install Chromium.
    if len(sys.argv) == 1 or sys.argv[1] == "chromium":
        subprocess.run([sys.executable, str(Path(__file__).with_name("test_activity.py"))], check=True)
