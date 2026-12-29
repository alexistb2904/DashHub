"""Contrast of the screens and the editor, and the themes. Run by test_ui.py."""
import io
import json

from PIL import Image

CONTRAST = """() => {
  const root = getComputedStyle(document.documentElement);
  const probe = document.body.appendChild(document.createElement("i"));
  const lum = (name) => {
    probe.style.color = `var(--${name})`;
    const c = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
    c.fillStyle = getComputedStyle(probe).color;
    c.fillRect(0, 0, 1, 1);
    const [r, g, b] = [...c.getImageData(0, 0, 1, 1).data].slice(0, 3).map((v) => (v /= 255) <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  };
  const ratio = (a, b) => { const [hi, lo] = [lum(a), lum(b)].sort((x, y) => y - x); return (hi + 0.05) / (lo + 0.05); };
  const pairs = {};
  for (const ink of ["text", "text-2"]) for (const on of ["ground", "shell", "tile", "raise"]) pairs[`${ink} on ${on}`] = ratio(ink, on);
  pairs["on-accent on accent"] = ratio("on-accent", "accent");
  pairs["accent-hi on ground"] = ratio("accent-hi", "ground");
  pairs["accent-hi on tile"] = ratio("accent-hi", "tile");
  const light = lum("ground") > 0.5;
  probe.remove();
  return { pairs, light, scheme: root.colorScheme };
}"""


def check_contrast(page, where):
    seen = page.evaluate(CONTRAST)
    assert seen["light"] and seen["scheme"] == "light", f"{where}: light mode gives a light ground: {seen}"
    low = {k: round(v, 2) for k, v in seen["pairs"].items() if v < 4.5}
    assert not low, f"{where}: text under 4.5:1 in light mode: {low}"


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


PUT_DECK = """async (change) => {
  const { deck } = window.DashHub;
  const next = structuredClone(deck.value);
  for (const k of change.drop ?? []) delete next.theme[k];
  Object.assign(next.theme, change.theme ?? {});
  if ("themes" in change) next.themes = change.themes;
  const r = await fetch("/api/admin/deck", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ...next, rev: null }) });
  if (!r.ok) throw new Error(await r.text());
}"""

THEME_KEYS = ["mode", "look", "previous", "css", "cssOff", "auto", "image", "dim"]


def wait_token(page, name, value, where):
    try:
        page.wait_for_function("([n, v]) => getComputedStyle(document.documentElement).getPropertyValue(n).trim() === v", arg=[name, value], timeout=10000)
    except Exception:
        seen = page.evaluate("(n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim()", name)
        raise AssertionError(f"{where}: {name} is {seen!r}, not {value!r}") from None


def check_themes(page, base):
    page.goto(f"{base}/edit")
    page.wait_for_selector(".ed-grid")
    looks = page.evaluate("fetch('/api/admin/themes').then((r) => r.json())")
    paper, ocean = (next(look for look in looks if look["id"] == want) for want in ("paper", "dashhub-ocean"))
    page.evaluate(PUT_DECK, {"drop": THEME_KEYS, "themes": [{**ocean, "id": "tide", "name": "Tide", "editor": "#12a5c8"}]})
    page.evaluate("localStorage.setItem('dashhub.editor_accent', '#ff00aa')")
    page.reload()
    page.wait_for_selector(".ed-grid")
    page.locator(".ed-top").get_by_role("button", name="Theme", exact=True).click()
    page.locator(".look-pop .look-opt", has_text="Tide").click()
    page.wait_for_function("['#12a5c8', 'rgb(18, 165, 200)'].includes(getComputedStyle(document.documentElement).getPropertyValue('--accent-raw').trim())", timeout=10000)
    assert page.evaluate("localStorage.getItem('dashhub.editor_accent')") == "system", "a theme's editor accent replaces the one picked in settings"
    page.wait_for_selector(".save.saved")
    page.evaluate(PUT_DECK, {"drop": THEME_KEYS, "themes": []})
    page.reload()
    page.wait_for_selector(".ed-grid")

    page.locator(".ed-top").get_by_role("button", name="Theme", exact=True).click()
    page.locator(".look-pop .look-opt", has_text="Paper").click()
    wait_token(page, "--ground", paper["dark"]["ground"], "two clicks put Paper on the editor")
    page.wait_for_selector(".save.saved")
    page.goto(f"{base}/")
    page.wait_for_selector("nav.rail")
    wait_token(page, "--ground", paper["dark"]["ground"], "the hub wears Paper")
    assert "Palatino" in page.evaluate("getComputedStyle(document.body).fontFamily"), "the theme's font reaches the hub"

    for look in looks:
        page.evaluate(PUT_DECK, {"theme": {"look": look, "accent": look["accent"], "mode": "light"}})
        page.reload()
        page.wait_for_selector("nav.rail", state="attached")
        wait_token(page, "--ground", look["light"]["ground"], f"{look['id']} in light mode")
        check_contrast(page, f"theme {look['id']}")

    page.evaluate(PUT_DECK, {"theme": {"look": paper, "accent": paper["accent"], "mode": "light"}})
    page.reload()
    page.wait_for_selector("nav.rail")
    switch = lambda theme: page.request.post(f"{base}/api/admin/run", data={"actions": [{"do": "flow.theme", "theme": theme}]})
    assert switch("dashhub-ocean").ok
    wait_token(page, "--ground", ocean["light"]["ground"], "an automation switches the screens to another theme")
    assert switch("usual").ok
    wait_token(page, "--ground", paper["light"]["ground"], "an automation puts the usual theme back")
    page.evaluate("() => { const { state } = window.DashHub; state.value = { ...state.value, flow_theme: { dashhub_theme: 1, name: 'x', accent: 'red' } }; }")
    wait_token(page, "--ground", paper["light"]["ground"], "an invalid theme from the server is ignored")

    # Built here: WebKit on the Intel Mac runner draws no PNG from a canvas.
    png = io.BytesIO()
    Image.new("RGB", (64, 64), (0x1E, 0x5A, 0xDC)).save(png, "PNG")
    sent = page.request.post(f"{base}/api/admin/photo", data=png.getvalue(), headers={"Content-Type": "image/png"})
    assert sent.ok, sent.text()
    photo = sent.json()["name"]
    page.evaluate(PUT_DECK, {"theme": {"image": photo, "auto": "photo"}})
    page.reload()
    page.wait_for_selector("nav.rail")
    page.wait_for_function("[\"#1e5adc\", \"rgb(30, 90, 220)\"].includes(getComputedStyle(document.documentElement).getPropertyValue(\"--accent-raw\").trim())", timeout=10000)
    check_contrast(page, "accent from the background photo")
    page.evaluate(PUT_DECK, {"drop": ["auto", "image"]})

    page.evaluate(PUT_DECK, {"theme": {"css": "@import url(https://example.invalid/x.css); body { visibility: hidden }"}})
    page.reload()
    page.wait_for_function("getComputedStyle(document.body).visibility === 'hidden'")
    assert "@import" not in page.evaluate("[...document.querySelectorAll('style')].map((s) => s.textContent).join('')"), "custom CSS never loads anything"
    page.goto(f"{base}/?safe")
    page.wait_for_selector("nav.rail")
    assert page.evaluate("getComputedStyle(document.body).visibility") == "visible", "?safe skips the custom CSS"
    page.goto(f"{base}/edit")
    page.wait_for_selector(".ed-grid")
    assert page.evaluate("getComputedStyle(document.body).visibility") == "visible", "the editor never wears the custom CSS"
    page.evaluate(PUT_DECK, {"theme": {"cssOff": True}})
    page.goto(f"{base}/")
    page.wait_for_selector("nav.rail")
    assert page.evaluate("getComputedStyle(document.body).visibility") == "visible", "the switch turns the custom CSS off"
    page.evaluate(PUT_DECK, {"drop": ["mode"]})

    page.goto(f"{base}/edit")
    page.wait_for_selector(".ed-grid")
    page.get_by_role("button", name="Extensions", exact=True).click()
    page.get_by_role("tab", name="Store", exact=True).click()
    page.get_by_role("tab", name="Themes", exact=True).click()
    page.wait_for_selector(".look-cards .look-card >> nth=5")
    picker = page.locator(".look-store input[type=file]")
    picker.set_input_files({"name": "broken.json", "mimeType": "application/json", "buffer": b"{not json"})
    page.locator(".look-store [role=alert]").wait_for()
    picker.set_input_files({"name": "evil.json", "mimeType": "application/json",
                            "buffer": json.dumps({"dashhub_theme": 1, "name": "Evil", "accent": "#fff", "dark": {"ground": "#000", "tile": "#111", "text": "red;}body{display:none"}}).encode()})
    page.locator(".look-store [role=alert]").wait_for()
    arcade = {"dashhub_theme": 1, "name": "Arcade 432197", "accent": "#ff3366", "dark": {"ground": "#0a0410", "tile": "#1a0b26", "text": "#f4e9ff"}}
    picker.set_input_files({"name": "arcade.json", "mimeType": "application/json", "buffer": json.dumps(arcade).encode()})
    page.locator(".look-card", has_text="Arcade 432197").wait_for()
    wait_token(page, "--ground", "#0a0410", "an imported theme is applied")
    page.keyboard.press("Escape")
    page.wait_for_selector(".save.saved")
    page.evaluate(PUT_DECK, {"drop": THEME_KEYS, "themes": []})
    print("themes: two-click picker, hub, light contrast, automation, custom CSS, import")
