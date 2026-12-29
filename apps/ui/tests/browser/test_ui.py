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
from check_themes import CONTRAST, check_contrast, check_themes
from check_tiles import check_agent_conversation, check_hold_slider, check_live_stream, check_page_swipe, check_readouts, check_waiting_requests
from harness import free_port, start


def check_guess(page):
    guessed = page.evaluate("""async () => {
      const { guess, state } = window.DashHub;
      guess(["_guess", "on"], true, new Promise((r) => setTimeout(() => r(false), 50)));
      const atOnce = state.value._guess?.on;
      await new Promise((r) => setTimeout(r, 150));
      return [atOnce, state.value._guess?.on ?? "gone"];
    }""")
    assert guessed == [True, "gone"], f"an optimistic guess shows at once and goes when the action fails: {guessed}"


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


def check_light_mode(page, base):
    page.get_by_role("tab", name="Appearance", exact=True).click()
    swatch = "() => getComputedStyle(document.querySelector('.accents .swatch')).backgroundColor"
    dark_swatch = page.evaluate(swatch)
    page.get_by_role("radio", name="Light", exact=True).click()
    page.wait_for_selector(".hub-frame[data-light]", state="attached")
    page.emulate_media(color_scheme="light")
    page.wait_for_selector("html[data-light]", state="attached")
    assert page.evaluate(swatch) != dark_swatch, "the accent swatches follow the theme"
    check_contrast(page, "editor")
    page.emulate_media(color_scheme="dark")
    page.locator("#set-accent .swatch.pick").click()
    page.get_by_role("slider", name="Hue", exact=True).press("ArrowRight")
    page.keyboard.press("Escape")
    page.wait_for_selector(".save.saved")
    page.goto(f"{base}/")
    page.wait_for_selector("html[data-light] nav.rail")
    check_contrast(page, "hub")
    tones = page.evaluate("""async () => {
      const { deck } = window.DashHub;
      const shade = async (bg) => {
        const next = structuredClone(deck.value);
        const key = { id: "ink", type: "clock", x: 0, y: 0, w: 2, h: 2, bg };
        next.pages[0].widgets = [key];
        deck.value = next;
        await new Promise((r) => setTimeout(r, 100));
        const tile = document.querySelector(`.tile[data-id="${key.id}"]`);
        const probe = tile.appendChild(document.createElement("i"));
        const red = (css) => { const c = document.createElement("canvas").getContext("2d"); c.fillStyle = css; c.fillRect(0, 0, 1, 1); return c.getImageData(0, 0, 1, 1).data[0]; };
        const seen = [red(getComputedStyle(probe).color), red(getComputedStyle(tile).backgroundColor)];
        probe.remove();
        return seen;
      };
      return [await shade("#ffffff"), await shade("#101010"), await shade("#141f2e"), await shade("#6b1a22")];
    }""")
    assert tones[0][0] < 80 and tones[1][0] > 180, f"text turns dark on a white key and light on a dark one: {tones}"
    assert tones[2][1] > 150 and tones[2][0] < 80, f"in light mode a dark preset tint shows as a pale one under dark text: {tones}"
    assert tones[3][1] > 0x6b + 30 and tones[3][0] > 180, f"in light mode an on fill is lifted like the accent, under light text: {tones}"
    page.evaluate("""() => {
      const { deck } = window.DashHub;
      const next = structuredClone(deck.value);
      next.pages[0].widgets = [{ id: "rail-bg", type: "slider", design: "rail", x: 0, y: 0, w: 2, h: 4, bg: "#17a86b" }];
      deck.value = next;
    }""")
    rail_bg = page.locator('.tile[data-id="rail-bg"] .slider').evaluate("""(slider) => {
      const rgba = (css) => { const c = document.createElement("canvas").getContext("2d"); c.fillStyle = css; c.fillRect(0, 0, 1, 1); return [...c.getImageData(0, 0, 1, 1).data]; };
      return [rgba(getComputedStyle(slider.closest(".tile")).backgroundColor), rgba(getComputedStyle(slider).backgroundColor)];
    }""")
    assert rail_bg == [[23, 168, 107, 255], [0, 0, 0, 0]], f"the slider shows the chosen tile background: {rail_bg}"
    labels = page.evaluate("""async () => {
      const { deck } = window.DashHub;
      const label = async (bg) => {
        const next = structuredClone(deck.value);
        next.pages[0].widgets = [{ id: "lab", type: "button", x: 0, y: 0, w: 2, h: 2, bg, labels: [{ text: "Label", color: "#ffffff" }] }];
        deck.value = next;
        await new Promise((r) => setTimeout(r, 100));
        await Promise.all(document.getAnimations().map((a) => a.finished.catch(() => {})));
        const c = document.createElement("canvas").getContext("2d");
        c.fillStyle = getComputedStyle(document.querySelector('.tile[data-id="lab"] .key-label')).color;
        c.fillRect(0, 0, 1, 1);
        return c.getImageData(0, 0, 1, 1).data[0];
      };
      return [await label("#ffffff"), await label("#101010"), await label("#6b1a22"), await label(undefined), await label("#b0707a")];
    }""")
    assert labels[0] < 80 and labels[3] < 80, f"a white label on a light key gives way to dark text: {labels}"
    assert labels[4] < 80, f"on a mid tone where the icon turns dark, a white label turns dark with it: {labels}"
    assert labels[1] > 240 and labels[2] > 240, f"a white label stays white on a dark key and on a lifted fill: {labels}"

    page.goto(f"{base}/edit")
    page.wait_for_selector(".ed-grid")
    page.get_by_role("button", name="Settings", exact=True).click()
    page.get_by_role("tab", name="Appearance", exact=True).click()
    page.get_by_role("radio", name="Auto", exact=True).click()
    for button, at, option in (("#light-from", "07:30", "07:30 AM"), ("#light-to", "07:31", "07:31")):
        page.locator(button).click()
        page.locator(f"{button} ~ .select-pop input").fill(at)
        page.locator(f"{button} ~ .select-pop .select-opt", has_text=option).click()
    page.wait_for_selector(".save.saved")
    page.wait_for_selector(".hub-frame:not([data-light])", state="attached")
    page.reload()
    page.wait_for_selector(".ed-grid")
    saved = page.evaluate("() => window.DashHub.deck.value.theme")
    assert (saved.get("mode"), saved.get("from"), saved.get("to")) == ("hours", "07:30", "07:31"), f"the scheduled theme is saved: {saved}"
    page.get_by_role("button", name="Settings", exact=True).click()
    page.get_by_role("tab", name="Appearance", exact=True).click()
    page.get_by_role("radio", name="Sunrise to sunset", exact=True).click()
    page.wait_for_selector(".save.saved")
    page.reload()
    page.wait_for_selector(".ed-grid")
    assert page.evaluate("() => window.DashHub.deck.value.theme.mode") == "sun", "the sunrise to sunset choice is saved"
    print("light mode: editor and hub readable, text follows the key colour")


def main():
    port = free_port()
    with tempfile.TemporaryDirectory() as tmp:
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
                page.on("console", lambda m: m.type == "error" and not any(x in (m.location or {}).get("url", "") for x in ("/p/games/cover", "/p/media/art?t=Bare")) and note(m.text))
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
                check_live_stream(page.context.browser, base)
                check_themes(page, base)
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
