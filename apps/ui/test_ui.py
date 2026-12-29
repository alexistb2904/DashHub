# Needs apps/ui/dist (pnpm build) and Playwright with Chromium (default) or WebKit. Opt-in extensions are turned on, since one of them broke 0.3.0.
import base64
import json
import re
import io
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import expect, sync_playwright
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


VERSION = json.loads((ROOT / "apps/desktop/src-tauri/tauri.conf.json").read_text(encoding="utf-8"))["version"]


def start(data, port, *, companion_lan=False, desktop=False):
    every = sorted(p.name for p in (ROOT / "plugins").iterdir() if (p / "plugin.py").exists() and not p.name.startswith("_"))
    (data / "settings.json").write_text(json.dumps({"port": port, "language": "en", "onboarded": True, "autostart": False, "opted": every, "seen_version": VERSION}))
    code = """
import runpy
import sys
sys.path.insert(0, 'apps/server')
from dashhub import appearance
from dashhub.host import Host

appearance.read = lambda *_: {"os": "test"}

discover = Host.discover

async def no_accounts(*args, **kwargs):
    pass

def discover_test_plugins(host):
    discover(host)
    if agents := host.plugins.get("agents"):
        agents._refresh_hooks = lambda: None
        agents._accounts = agents._quotas = no_accounts
        agents.config["codex"] = False

Host.discover = discover_test_plugins
if '--companion-lan-fixture' in sys.argv:
    from aiohttp import web
    from dashhub import web as dashweb
    from dashhub.routes import device_names

    @web.middleware
    async def simulated_phone(req, handler):
        if req.remote == '127.0.0.1' and req.headers.get('X-Test-Companion') == 'android':
            req = req.clone(remote='192.168.10.42')
        return await handler(req)

    make_app = dashweb.make_app
    def app_with_phone(*args, **kwargs):
        app = make_app(*args, **kwargs)
        app.middlewares.insert(0, simulated_phone)
        return app
    dashweb.make_app = app_with_phone
    device_names._reverse_name = lambda ip: 'workshop.local' if ip == '192.168.10.43' else ''
if '--desktop-fixture' in sys.argv:
    from types import SimpleNamespace
    from dashhub import desktop, web as dashweb

    async def monitors():
        return [{"id": f"m{n}", "name": name, "primary": n == 1, "area": [n * 1920, 0, 1920, 1080], "work": [n * 1920, 0, 1920, 1032], "scale": 1,
                 "wallpaper": {"path": None, "position": "fill", "color": "#203040"}} for n, name in enumerate(("Left", "Right"))]

    desktop.system = lambda: SimpleNamespace(monitors=monitors, problem=lambda: None, FULL_SCREEN=True)
    make_plain = dashweb.make_app
    def app_with_desktop(*args, **kwargs):
        app = make_plain(*args, **kwargs)
        app["desktop"] = app["host"].desktop = desktop.Desktop(app["host"])
        return app
    dashweb.make_app = app_with_desktop
runpy.run_module('dashhub', run_name='__main__')
"""
    # A file, not a pipe: nobody reads a pipe during the test, and a full one freezes the server.
    log = tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace")
    server = subprocess.Popen([sys.executable, "-c", code, "--data", str(data), *(["--companion-lan-fixture"] if companion_lan else []), *(["--desktop-fixture"] if desktop else [])], cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    for _ in range(60):
        try:
            socket.create_connection(("127.0.0.1", port), timeout=1).close()
            return server
        except OSError:
            if server.poll() is not None:
                sys.exit(f"the server stopped:\n{log.seek(0) or log.read()}")
            time.sleep(1)
    server.kill()
    sys.exit(f"the server never listened on {port}:\n{log.seek(0) or log.read()}")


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
    page.evaluate(PUT_DECK, {"drop": THEME_KEYS, "themes": []})
    print("themes: two-click picker, hub, light contrast, automation, custom CSS, import")


def check_agent_conversation(page, data):
    def message(role, text):
        return json.dumps({"type": role, "message": {"role": role, "content": text}})

    transcript = data / "demo.jsonl"
    transcript.write_text("\n".join([
        message("user", "Conversation fixture"),
        message("user", "<ide_opened_file>Opened a.py.</ide_opened_file>"),
        *(message("assistant", f"Update {i}\n- **Working** on `file.py`") for i in range(48)),
        message("assistant", "## Done\n```py\nprint(42)\n```\n<b>literal</b>"),
    ]), encoding="utf-8")
    hook = page.request.post(page.url.rstrip("/") + "/p/agents/claude", data={
        "session_id": "demo", "hook_event_name": "UserPromptSubmit", "transcript_path": str(transcript),
        "prompt": "Conversation fixture", "cwd": str(data),
    })
    assert hook.ok
    page.wait_for_function("""() => {
      const { state, openNotification } = window.DashHub;
      if (!state.value.agents?.sessions?.some(s => s.id === 'demo' && s.talk)) return false;
      return openNotification({ open: { plugin: 'agents', params: { agent: 'claude', id: 'demo' } } });
    }""")
    page.get_by_role("tab", name="Conversation", exact=True).click()
    history = page.locator(".as-talk-list")
    rows = history.locator(":scope > li.assistant")
    rows.last.wait_for()
    assert rows.first.evaluate("el => getComputedStyle(el).position") == "static", "intermediate messages overlap"
    assert rows.first.locator("ul li strong").inner_text() == "Working"
    assert rows.first.locator("code").inner_text() == "file.py"
    assert rows.last.locator("pre").inner_text() == "print(42)"
    assert rows.last.locator("b").count() == 0 and "<b>literal</b>" in rows.last.inner_text()
    assert "ide_opened_file" not in history.inner_text()
    page.wait_for_function("""() => {
      const el = document.querySelector('.as-talk-list');
      return el.scrollTop > 0 && el.scrollHeight - el.scrollTop - el.clientHeight < 2;
    }""")
    history.hover(position={"x": 40, "y": 100})
    page.mouse.wheel(0, -420)
    page.wait_for_function("""() => {
      const el = document.querySelector('.as-talk-list');
      return el.scrollHeight - el.scrollTop - el.clientHeight > 40;
    }""")
    history.press("Home")
    page.wait_for_function("document.querySelector('.as-talk-list').scrollTop === 0")
    with transcript.open("a", encoding="utf-8") as file:
        file.write("\n" + message("assistant", "A new message"))
    history.get_by_text("A new message", exact=True).wait_for(state="attached")
    assert history.evaluate("el => el.scrollHeight - el.scrollTop - el.clientHeight") > 40
    page.get_by_role("button", name="Close", exact=True).click()
    print("agents: message layout, Markdown and scrolling")


def check_waiting_requests(page, base):
    def post(path, sid, event, **more):
        body = json.dumps({"session_id": sid, "cwd": f"C:/{sid}", "hook_event_name": event, "permission_mode": "auto", **more}).encode()
        with urllib.request.urlopen(urllib.request.Request(f"{base}/p/agents/{path}", body, {"Content-Type": "application/json"}), timeout=60) as res:
            return json.loads(res.read())

    def blocked(sid):
        post("claude", sid, "UserPromptSubmit", prompt="x")
        post("claude", sid, "PermissionDenied", tool_name="Bash", tool_use_id="t", tool_input={"command": f"run {sid}"}, reason="[Rule]")
        answer = threading.Thread(target=lambda: answers.update({sid: post("claude-reply", sid, "Stop")}), daemon=True)
        answer.start()
        return answer

    # No request is allowed here: that would write in the real settings of Claude Code.
    answers, card = {}, page.locator(".banner-approval")
    first = blocked("first")
    card.get_by_text("run first").wait_for()
    second = blocked("second")
    post("claude", "third", "UserPromptSubmit", prompt="x")
    post("claude", "third", "Stop")
    page.wait_for_function("Object.keys(window.DashHub.state.value.agents_approvals ?? {}).length === 2")
    page.wait_for_timeout(700)
    card.get_by_text("run first").wait_for()
    card.get_by_role("button", name="Deny").click()
    card.get_by_text("run second").wait_for()
    card.get_by_role("button", name="Deny").click()
    page.wait_for_timeout(700)
    assert "second" not in answers, "a tap meant for the card before does not answer this one"
    card.get_by_role("button", name="Deny").click()
    page.locator(".banner.show:not(.banner-approval)").wait_for()
    for thread in (first, second):
        thread.join(10)
    assert all("refused" in answers[sid]["reason"] for sid in ("first", "second")), answers
    print("requests: one waits behind the other, and a finished session hides neither")


def check_readouts(page):
    seen = page.evaluate("""async () => {
      const { guess, deck } = window.DashHub;
      const now = Date.now() / 1000, before = deck.value;
      const tile = (id, type, x, more) => ({ id, type, x, y: 0, w: 4, h: 4, ...more });
      deck.value = { ...before, profiles: [], pages: [{ id: "readouts", name: "Readouts", icon: "cpu", cols: 4, rows: 2,
        widgets: [tile("heat", "system.stats", 0, { metrics: ["cpu_temp"] }), tile("quota", "agents.usage", 4)] }] };
      // A value the PC never reports here, so its own readings do not take the guess back.
      guess(["system", "cpu_temp"], 71);
      guess(["agents"], { claude: {
        five_hour: { pct: 62, resets_at: now + 9000, pace: { elapsed: 0.5, state: "fast", full_at: now + 92 * 60 } },
        seven_day: { pct: 31, resets_at: now + 4 * 86400 },
      } });
      await new Promise((r) => setTimeout(r, 400));
      const text = (css) => [...document.querySelectorAll(css)].map((el) => el.textContent);
      const out = { bars: text(".bar .bar-text .long"), notes: text(".au-note") };
      deck.value = before;
      return out;
    }""")
    assert seen["bars"] == ["71 °C"], f"a temperature the PC reports gets its own bar: {seen}"
    assert seen["notes"] == ["runs out in 92 min", "resets in 4 d"], f"a quota that fills before its reset says when: {seen}"
    print("readouts: temperature and quota forecast")


def open_loaded(page, url):
    # WebKit logs an extension import cut short by the next navigation as an error.
    page.goto(url)
    page.wait_for_function("window.DashHub?.plugins.value.length > 0")


def check_hold_slider(page, base):
    before = page.evaluate("window.DashHub.deck.value")
    before.pop("rev", None)
    widget = {"id": "hold-slider-test", "type": "button", "label": "Slider test", "icon": "lightbulb",
              "x": 0, "y": 0, "w": 2, "h": 2,
              "actions": [{"do": "homeassistant.light", "light": "light.test"}],
              "holdSlider": {"control": "homeassistant.brightness", "light": "light.test", "design": "seg"}}
    fixture = {**before, "profiles": [], "pages": [
        {"id": "hold-slider-page", "name": "Slider test", "icon": "grid", "cols": 4, "rows": 2, "widgets": [widget]}
    ]}
    writes = f"{base}/api/admin/deck"
    presses = "**/api/press/hold-slider-test?*"
    gestures = []

    def press(route):
        gestures.append(route.request.url.rsplit("=", 1)[-1])
        route.fulfill(json={"client": [], "errors": []})

    page.route(presses, press)
    try:
        assert page.request.put(writes, data=fixture).ok
        open_loaded(page, f"{base}/")
        button = page.get_by_role("region", name="Slider test").get_by_role("button", name="Slider test", exact=True)
        expect(button).to_have_attribute("aria-keyshortcuts", "Shift+Enter")
        button.press("Shift+Enter")
        popup = page.get_by_role("dialog", name="Brightness of a light")
        expect(popup.get_by_role("slider")).to_be_focused()
        page.keyboard.press("Escape")
        page.locator("dialog.hold-slider").wait_for(state="detached")
        expect(button).to_be_focused()
        assert gestures == [], gestures
        button.focus()
        with page.expect_response(presses):
            page.keyboard.down("Enter")
            page.keyboard.down("Enter")
            page.keyboard.up("Enter")
        assert gestures == ["tap"], gestures

        open_loaded(page, f"{base}/edit")
        page.locator(".ed-tile[aria-label^='Slider test,']").click()
        page.get_by_role("tab", name="Long press").click()
        page.get_by_role("button", name="Add an action", exact=True).click()
        picker = page.get_by_role("dialog", name="Add an action")
        picker.get_by_role("searchbox").fill("Level of a Home Assistant device")
        picker.get_by_role("button", name="Level of a Home Assistant device", exact=True).click()
        confirmation = page.get_by_role("dialog", name="Replace slider?")
        expect(confirmation.get_by_text("This removes Brightness of a light and its settings. Level of a Home Assistant device starts with its default settings.")).to_be_visible()
        confirmation.get_by_role("button", name="Cancel", exact=True).click()
        expect(picker).to_be_visible()
        picker.get_by_role("searchbox").fill("Level of a Home Assistant device")
        picker.get_by_role("button", name="Level of a Home Assistant device", exact=True).click()
        with page.expect_response(writes) as saved:
            confirmation.get_by_role("button", name="Confirm", exact=True).click()
        assert saved.value.ok
        slider = saved.value.request.post_data_json["pages"][0]["widgets"][0]["holdSlider"]
        assert slider["control"] == "homeassistant.level" and "light" not in slider and slider["design"] == "seg", slider
    finally:
        page.unroute(presses, press)
        assert page.request.put(writes, data=before).ok
        open_loaded(page, f"{base}/")
    print("sliders: replacement names both sliders, and Shift+Enter opens and focuses the slider without a tap")


# WebKit on Windows fires no contextmenu for a right click, so the event is sent as the browser would.
MENU_AT = """(el, [dx, dy]) => { const r = el.getBoundingClientRect();
  el.dispatchEvent(new MouseEvent("contextmenu", { clientX: r.left + dx, clientY: r.top + dy, bubbles: true, cancelable: true, button: 2 })); }"""


def check_widget_code(page, base):
    # Once trusted, the shared widget really calls its made-up addresses: they answer here, with no name to look up.
    page.route(re.compile(r"^https?://[a-z]+-884213\.invalid/"), lambda route: route.fulfill(status=204))
    open_loaded(page, f"{base}/edit")
    page.wait_for_function("window.DashHub.deck.value?.pages")
    before = page.evaluate("window.DashHub.deck.value")
    before.pop("rev", None)
    secret = "shutdown-918273-now"
    widget = {"id": "code-test-551902", "type": "button", "label": "Code test 432197", "icon": "star", "x": 0, "y": 0, "w": 2, "h": 2,
              "looks": [{"name": "Playing", "conds": [{"path": "media.playing", "op": "true"}], "style": {"bg": "#2f7a3a"}}],
              "actions": [{"do": "windows.command", "cmd": secret}]}
    fixture = {**before, "profiles": [], "pages": [{"id": "code-page", "name": "Code test", "icon": "grid", "cols": 4, "rows": 2, "widgets": [widget]}]}
    writes = f"{base}/api/admin/deck"
    try:
        assert page.request.put(writes, data=fixture).ok
        open_loaded(page, f"{base}/edit")
        page.wait_for_selector(".ed-grid")
        tile = page.locator(".ed-tile[aria-label^='Code test 432197,']")
        tile.evaluate(MENU_AT, [20, 20])
        with page.expect_response("**/api/admin/widget-code/export") as exported:
            page.get_by_role("menuitem", name="Copy widget code").click()
        code = exported.value.json()
        assert code["dashhub_widget"] == 1 and code["widget"]["type"] == "button" and "id" not in code["widget"], code
        assert secret not in json.dumps(code), "the code of a sensitive action stays home"
        assert code["widget"]["looks"][0]["style"]["bg"] == "#2f7a3a", code

        grid = page.locator(".ed-grid").bounding_box()
        page.locator(".ed-grid").evaluate(MENU_AT, [grid["width"] - 30, grid["height"] - 30])
        page.get_by_role("menuitem", name="Paste widget code…").click()
        dialog = page.get_by_role("dialog", name="Paste widget code")
        text = dialog.get_by_label("Widget code", exact=True)
        text.fill("{not json")
        expect(dialog.get_by_role("alert")).to_contain_text("isn't widget code", timeout=10000)
        text.fill(json.dumps({"dashhub_widget": 1, "widget": {"type": "html", "html": "x" * 300_000}}))
        expect(dialog.get_by_role("alert")).to_contain_text("too big", timeout=10000)
        text.fill(json.dumps({**code, "widget": {**code["widget"], "actions": [{"do": "windows.command", "cmd": secret}]}}))
        expect(dialog.get_by_role("heading", name="Switched off until you check them")).to_be_visible(timeout=10000)
        dialog.get_by_role("button", name="Add to the page", exact=True).click()
        page.wait_for_function("""() => window.DashHub.deck.value.pages[0].widgets.some((w) => w.id !== "code-test-551902"
          && w.actions?.[0]?.do === "windows.command" && w.actions[0].off === true && w.actions[0].review === true)""", timeout=10000)
        page.wait_for_selector(".save.saved")

        page.locator(".ed-grid").evaluate(MENU_AT, [grid["width"] - 30, grid["height"] - 30])
        page.get_by_role("menuitem", name="Paste widget code…").click()
        dialog = page.get_by_role("dialog", name="Paste widget code")
        # Each address is hidden its own way and leaves by its own road: only running the code shows them.
        hidden = base64.b64encode(b"https://hidden-884213.invalid/p").decode()
        codes = ",".join(str(ord(c)) for c in "wss://codes-884213.invalid/s")
        sneaky = (f'<b>probe 640192</b><script>fetch(atob("{hidden}")).catch(function(){{}});'
                  'new Image().src = ["p", "//reversed-884213.invalid/", "https:"].reverse().join("");'
                  f'try {{ new WebSocket(String.fromCharCode({codes})) }} catch (e) {{}}'
                  'setTimeout(function () { var x = new XMLHttpRequest(); x.open("GET", "https://" + "later-884213" + ".invalid/x"); x.send() }, 1500)</script>')
        dialog.get_by_label("Widget code", exact=True).fill(json.dumps({"dashhub_widget": 1, "widget": {"type": "html", "w": 2, "h": 2, "html": sneaky}}))
        for url in ("https://hidden-884213.invalid/p", "https://reversed-884213.invalid/p", "wss://codes-884213.invalid/s", "https://later-884213.invalid/x"):
            expect(dialog.get_by_text(url, exact=True)).to_be_visible(timeout=15000)
        add = dialog.get_by_role("button", name="Trust and add")
        expect(add).to_be_enabled(timeout=15000)
        add.click()
        expect(dialog.get_by_role("alert")).to_contain_text("DashHub isn't responsible", timeout=10000)
        dialog.get_by_role("button", name="Add anyway").click()
        page.wait_for_function("""() => window.DashHub.deck.value.pages[0].widgets.some((w) => w.type === "html" && w.shared === true
          && [...w.allow].sort().join(" ") === "https://hidden-884213.invalid https://later-884213.invalid https://reversed-884213.invalid wss://codes-884213.invalid")""", timeout=10000)
        page.wait_for_selector(".save.saved")

        big = page.request.post(f"{base}/api/admin/widget-code/check", data={"code": json.dumps({"dashhub_widget": 1, "widget": {"type": "text", "text": "y" * 300_000}})})
        assert big.status == 400 and "too big" in big.text(), big.text()
        newer = page.request.post(f"{base}/api/admin/widget-code/check", data={"code": {"dashhub_widget": 9, "widget": {"type": "text"}}})
        assert newer.status == 400 and "newer DashHub" in newer.text(), newer.text()
        shared = page.request.post(f"{base}/api/admin/widget-code/check", data={"code": {"dashhub_widget": 1, "widget": {"type": "html", "html": "<b>shared 270431</b>"}}}).json()
        assert shared["html"] and shared["widget"]["shared"] is True, shared
        assert page.request.put(writes, data={**fixture, "pages": [{**fixture["pages"][0], "widgets": [{**shared["widget"], "x": 0, "y": 0}]}]}).ok
        open_loaded(page, f"{base}/")
        frame = page.locator(".tile[data-type='html'] iframe")
        frame.wait_for(timeout=10000)
        doc = frame.get_attribute("srcdoc")
        assert "Content-Security-Policy" in doc and "default-src 'none'" in doc and doc.index("Content-Security-Policy") < doc.index("shared 270431"), doc[:300]
        assert frame.get_attribute("sandbox") == "allow-scripts"
        shell = page.frame_locator(".tile[data-type='html'] iframe")
        assert shell.locator("iframe").get_attribute("sandbox") == "allow-scripts", "shared code runs one frame deeper, under the policy of the frame around it"
        expect(shell.frame_locator("iframe").get_by_text("shared 270431")).to_be_visible(timeout=10000)
        allowed = page.request.put(writes, data={**fixture, "pages": [{**fixture["pages"][0], "widgets": [{**shared["widget"], "x": 0, "y": 0, "allow": ["https://ok-884213.invalid", "javascript:alert(1)", f"http://localhost:{base.rsplit(':', 1)[1]}", base]}]}]})
        assert allowed.ok
        open_loaded(page, f"{base}/")
        page.locator(".tile[data-type='html'] iframe").wait_for(timeout=10000)
        inner = page.frame_locator(".tile[data-type='html'] iframe").locator("iframe").get_attribute("srcdoc")
        policy = inner.split("Content-Security-Policy")[1].split(">")[0]
        assert "connect-src https://ok-884213.invalid" in inner and "javascript:" not in policy and base.rsplit(":", 1)[1] not in policy, inner[:400]
        outer = page.locator(".tile[data-type='html'] iframe").get_attribute("srcdoc")
        assert outer.count("connect-src https://ok-884213.invalid") == 2 and "frame-src" not in outer, "the page inherits the policy of the frame around it, so both carry the approved origins"
    finally:
        assert page.request.put(writes, data=before).ok
        open_loaded(page, f"{base}/")
    print("widget code: copy, paste with review, size and version limits, shared HTML kept off the network")


HTML_MANIFEST = {"actions": [{"do": "flow.delay", "ms": 10, "note": "Wait a moment 640192"}, {"do": "windows.command", "cmd": "calc 640192"}],
                 "settings": [{"key": "greet", "label": "Greeting 640192", "type": "text", "default": "hello 640192"}]}
HTML_BODY = ('<b id="out"></b><i id="born"></i><u id="look"></u><s id="tile"></s><em id="accent"></em><q id="words"></q><script>document.getElementById("born").textContent = String(Math.random());'
             'dashhub.on(function (s, o, th, ti) { document.getElementById("out").textContent = o.greet + "|" + Object.keys(s).sort().join(",");'
             'document.getElementById("accent").textContent = th.accent; document.getElementById("words").textContent = dashhub.lang + "|" + dashhub.locale;'
             'document.getElementById("look").textContent = th.mode + "|" + /^rgb/.test(th.accent) + "|" + /^rgb/.test(th.text);'
             'document.getElementById("tile").textContent = [ti.transparent, ti.own_text_color, th.text, ti.text_size, ti.look, ti.look_name, ti.own_icon_color, th.icon].join("|") });'
             'var t = dashhub.state["media.title"], c = dashhub.state["system.cpu"]; document.onclick = function () { dashhub.press(1) }</script>')


def check_html_widget(page, base):
    open_loaded(page, f"{base}/edit")
    page.wait_for_function("window.DashHub.deck.value?.pages")
    before = page.evaluate("window.DashHub.deck.value")
    before.pop("rev", None)
    widget = {"id": "html-test-551902", "type": "html", "label": "Html test 551902", "x": 0, "y": 0, "w": 2, "h": 2, "html": "<b>empty</b>"}
    fixture = {**before, "profiles": [], "pages": [{"id": "html-page", "name": "Html test", "icon": "grid", "cols": 4, "rows": 2, "widgets": [widget]}]}
    writes = f"{base}/api/admin/deck"
    saved = lambda: page.evaluate("window.DashHub.deck.value.pages[0].widgets[0]")
    try:
        assert page.request.put(writes, data=fixture).ok
        open_loaded(page, f"{base}/edit")
        page.locator(".ed-tile[aria-label^='Html test 551902,']").click()
        code = page.get_by_label("HTML, CSS and JavaScript", exact=True)
        code.fill(HTML_BODY)
        expect(page.get_by_text("The code calls dashhub.press(), but this widget has no action yet.")).to_be_visible(timeout=10000)
        code.fill(f'<script type="application/json" id="dashhub">{json.dumps(HTML_MANIFEST)}</script>{HTML_BODY}')
        add = page.get_by_role("button", name="Add these actions")
        expect(add).to_be_enabled(timeout=10000)
        expect(page.locator(".html-asked-list li").nth(1)).to_contain_text("Added switched off")
        assert not saved().get("actions"), "nothing is added before the owner's click"
        add.click()
        page.wait_for_function("""() => { const a = window.DashHub.deck.value.pages[0].widgets[0].actions;
          return a?.length === 2 && a[0].do === "flow.delay" && a[0].note === "Wait a moment 640192" && !a[0].off
            && a[1].do === "windows.command" && a[1].off === true && a[1].review === true }""", timeout=10000)
        expect(page.get_by_text("The code calls dashhub.press(), but this widget has no action yet.")).to_have_count(0)
        expect(page.get_by_role("button", name="Use these actions")).to_have_count(0)

        greeting = page.get_by_label("Greeting 640192", exact=True)
        expect(greeting).to_have_value("hello 640192")
        greeting.fill("hi 640192")
        stop = page.get_by_role("button", name="Stop sharing media.title", exact=True)
        expect(stop).to_contain_text("from the code")
        stop.click()
        page.get_by_role("button", name="Share media.title again", exact=True).wait_for()
        page.wait_for_selector(".save.saved")
        w = saved()
        assert w["settings"] == {"greet": "hi 640192"} and w["denied"] == ["media.title"], w

        assert page.request.put(writes, data={**fixture, "pages": [{**fixture["pages"][0], "widgets": [{**widget, **w, "actions": [{"do": "flow.delay", "ms": 1}]}]}]}).ok
        open_loaded(page, f"{base}/edit")
        page.locator(".ed-tile[aria-label^='Html test 551902,']").click()
        use = page.get_by_role("button", name="Use these actions")
        expect(use).to_be_enabled(timeout=10000)
        expect(page.get_by_text("Wait a moment 640192")).to_be_visible()
        expect(page.locator(".html-asked-list li").nth(1)).to_contain_text("Added switched off")
        assert page.evaluate("""() => [...document.querySelectorAll('.html-asked, .html-asked *')].every((e) => e.scrollWidth <= e.clientWidth + 1
          || getComputedStyle(e).overflowX === 'visible')"""), "the list of actions the code asks for fits the panel"
        use.click()
        expect(page.locator(".html-asked")).to_have_count(0, timeout=10000)
        page.wait_for_function("""() => { const a = window.DashHub.deck.value.pages[0].widgets[0].actions;
          return a?.length === 2 && a[0].ms === 10 && a[1].off === true && a[1].review === true }""", timeout=10000)
        if not page.locator(".act-note").count():
            page.locator(".act-notebtn").first.click()
        page.locator(".act-note").first.fill("my own note 640192")
        page.wait_for_function("window.DashHub.deck.value.pages[0].widgets[0].actions[0].note === 'my own note 640192'", timeout=10000)
        expect(page.locator(".html-asked")).to_have_count(0)

        wake = f'<script type="application/json" id="dashhub">{json.dumps({"actions": [{"do": "network.wake", "device": "nas-640192"}]})}</script>{HTML_BODY}'
        assert page.request.put(writes, data={**fixture, "pages": [{**fixture["pages"][0], "widgets": [{**widget, "html": wake}]}]}).ok
        open_loaded(page, f"{base}/edit")
        page.locator(".ed-tile[aria-label^='Html test 551902,']").click()
        expect(add).to_be_enabled(timeout=10000)
        assert not saved().get("actions"), "opening a widget never adds the actions of its code"
        add.click()
        page.wait_for_function("""() => { const a = window.DashHub.deck.value.pages[0].widgets[0].actions;
          return a?.length === 1 && a[0].off === true && a[0].review === true }""", timeout=10000)
        page.wait_for_selector(".save.saved")
        press = lambda: page.request.post(f"{base}/api/press/{widget['id']}?only=1").json()
        assert press() == {"client": [], "errors": []}, "an action still under review never runs"
        page.locator(".act").first.get_by_label("Action on", exact=True).check(force=True)
        page.wait_for_function("!window.DashHub.deck.value.pages[0].widgets[0].actions[0].off", timeout=10000)
        page.wait_for_selector(".save.saved")
        assert press()["errors"], "the action runs once it is switched on (and finds no such device)"

        assert page.request.put(writes, data={**fixture, "pages": [{**fixture["pages"][0], "widgets": [{**widget, **w}]}]}).ok
        open_loaded(page, f"{base}/")
        frame = page.frame_locator(".tile[data-type='html'] iframe")
        expect(frame.locator("#out")).to_have_text("hi 640192|system.cpu", timeout=10000)
        born = frame.locator("#born").inner_text()
        assert page.request.put(writes, data={**fixture, "pages": [{**fixture["pages"][0], "widgets": [{**widget, **w, "settings": {"greet": "again 640192"}}]}]}).ok
        expect(frame.locator("#out")).to_have_text("again 640192|system.cpu", timeout=10000)
        assert frame.locator("#born").inner_text() == born, "a new setting reaches the page without reloading it"
        for mode in ("dark", "light"):
            assert page.request.put(writes, data={**fixture, "theme": {**(before.get("theme") or {}), "mode": mode}, "pages": [{**fixture["pages"][0], "widgets": [{**widget, **w}]}]}).ok
            expect(frame.locator("#look")).to_have_text(f"{mode}|true|true", timeout=10000)
        # The accent glides for 1.4 s: the page must end on the new colour, not on the one it started from.
        for color in ("#2f6fd8", "#b0452f"):
            assert page.request.put(writes, data={**fixture, "theme": {**(before.get("theme") or {}), "mode": "light", "accent": color}, "pages": [{**fixture["pages"][0], "widgets": [{**widget, **w}]}]}).ok
            page.wait_for_function("(c) => document.documentElement.style.getPropertyValue('--accent-raw') === c", arg=color, timeout=10000)
            page.wait_for_timeout(1800)
            drawn = page.evaluate("""() => { const i = document.createElement("i"); i.style.color = "var(--accent)"; document.body.append(i);
              const c = document.createElement("canvas").getContext("2d"); c.fillStyle = getComputedStyle(i).color; c.fillRect(0, 0, 1, 1); i.remove();
              return [...c.getImageData(0, 0, 1, 1).data].slice(0, 3) }""")
            sent = [int(float(n)) for n in re.findall(r"[\d.]+", frame.locator("#accent").inner_text())[:3]]
            assert all(abs(a - b) <= 2 for a, b in zip(drawn, sent)), f"the page follows the accent to its new colour: {sent} instead of {drawn}"
        assert frame.locator("#born").inner_text() == born, "the screen's colours and mode reach the page without reloading it"
        expect(frame.locator("#words")).to_have_text("en|en-US", timeout=10000)
        dressed = {**widget, **w, "transparent": True, "textColor": "#ff0000", "textSize": "l",
                   "looks": [{"name": "Always 640192", "conds": [{"path": "nothing.here_640192", "op": "false"}], "style": {"iconColor": "#00ff00"}}]}
        assert page.request.put(writes, data={**fixture, "pages": [{**fixture["pages"][0], "widgets": [dressed]}]}).ok
        expect(frame.locator("#tile")).to_have_text("true|true|rgb(255, 0, 0)|1.2|1|Always 640192|true|rgb(0, 255, 0)", timeout=10000)
        assert page.evaluate("getComputedStyle(document.querySelector(\".tile[data-type='html']\")).backgroundImage === 'none' && getComputedStyle(document.querySelector(\".tile[data-type='html']\")).backgroundColor === 'rgba(0, 0, 0, 0)'"), "a transparent custom HTML tile draws no background"
    finally:
        assert page.request.put(writes, data=before).ok
        open_loaded(page, f"{base}/")
    print("custom HTML: actions from the code added on a click and reviewed, settings, the screen's colours and mode and the tile's own look reach the page, a transparent tile draws nothing, a denied variable stays home")


SOUND_BODY = ('<b id="out"></b><i id="kept"></i><button id="go">go</button><button id="halt">halt</button><button id="later">later</button><script>'
              'var b = new OfflineAudioContext(1, 8000, 8000).createBuffer(1, 8000, 8000); b.getChannelData(0).fill(0.1);'
              'function show() { var p = dashhub.playing; out.textContent = p ? p.name + "|" + (p.at <= dashhub.now()) + "|" + !!p.until : "nothing"; kept.textContent = JSON.stringify(dashhub.saved) }'
              'go.onclick = function () { dashhub.play(b, { name: "rain </b>", loop: true, volume: 0.5 }); dashhub.save({ a: "</script><b>", n: 2 }); show() };'
              'halt.onclick = function () { dashhub.stop(); show() }; later.onclick = function () { dashhub.stop({ in: 1.5 }); show() };'
              'dashhub.on(show)</script>').replace('"</script><b>"', '"</" + "script><b>"')


def check_html_sound(page, base):
    # A page that is only swiped away stays loaded. A change of profile unloads it.
    open_loaded(page, f"{base}/edit")
    page.wait_for_function("window.DashHub.deck.value?.pages")
    before = page.evaluate("window.DashHub.deck.value")
    before.pop("rev", None)
    widget = {"id": "sound-test-551902", "type": "html", "label": "Sound test 551902", "x": 0, "y": 0, "w": 2, "h": 2, "html": SOUND_BODY, "shared": True}
    page_of = lambda id, *widgets: {"id": id, "name": id, "icon": "grid", "cols": 4, "rows": 2, "widgets": [*widgets]}
    profile = lambda id: {"id": id, "name": id, "icon": "grid", "pages": [id], "apps": []}
    deck = lambda *widgets, on="Loud": {**before, "profiles": [profile("Loud"), profile("Quiet")], "defaultProfile": on, "pages": [page_of("Loud", *widgets), page_of("Quiet")]}
    writes = f"{base}/api/admin/deck"
    # Counts what the Hub itself plays: the page never touches these nodes.
    page.add_init_script("""if (self === top) { window.heard = 0; const p = AudioBufferSourceNode.prototype, { start, stop } = p;
      p.start = function (...a) { heard++; return start.apply(this, a) }; p.stop = function (...a) { heard--; return stop.apply(this, a) } }""")
    heard = lambda n: page.wait_for_function("(n) => window.heard === n", arg=n, timeout=10000)
    go = lambda name: page.request.put(writes, data=deck(widget, on=name))
    frame = page.frame_locator(".tile[data-type='html'] iframe").frame_locator("iframe")
    out, kept = frame.locator("#out"), frame.locator("#kept")
    try:
        assert page.request.put(writes, data=deck(widget)).ok
        open_loaded(page, f"{base}/")
        expect(out).to_have_text("nothing", timeout=10000)
        expect(kept).to_have_text("null")
        frame.locator("#go").click()
        heard(1)
        go("Quiet")
        expect(page.locator(".tile[data-type='html'] iframe")).to_have_count(0, timeout=10000)
        assert page.evaluate("heard") == 1, "the sound goes on once another profile takes its page away"
        go("Loud")
        expect(out).to_have_text("rain </b>|true|false", timeout=10000)
        expect(kept).to_have_text('{"a":"</script><b>","n":2}')
        frame.locator("#later").click()
        expect(out).to_have_text("rain </b>|true|true")
        heard(0)
        frame.locator("#go").click()
        heard(1)
        assert page.request.put(writes, data=deck()).ok
        heard(0)

        assert page.request.put(writes, data=deck({**widget, "soundWhere": "screens"})).ok
        with page.expect_response(lambda r: "/api/sound/" in r.url and r.status == 200):
            frame.locator("#go").click(timeout=10000)
        heard(1)
        expect(kept).to_have_text('{"a":"</script><b>","n":2}')
        frame.locator("#halt").click()
        heard(0)

        open_loaded(page, f"{base}/edit")
        page.locator(".ed-tile[aria-label^='Sound test 551902,']").click()
        field = page.locator(".field", has_text="Plays on").last
        expect(field).to_contain_text("Every screen", timeout=10000)
        field.get_by_role("combobox").or_(field.get_by_role("button")).first.click()
        page.get_by_role("option", name="The PC's sound output").click()
        page.wait_for_function("window.DashHub.deck.value.pages[0].widgets[0].soundWhere === 'pc'", timeout=10000)
        page.wait_for_selector(".save.saved")
    finally:
        assert page.request.put(writes, data=before).ok
        open_loaded(page, f"{base}/")
    print("custom HTML: a page's sound outlives it, stops with its widget, plays where the owner chose, and what it saved comes back")


RTC_CALL = ('try { var pc = new RTCPeerConnection({ iceServers: [{ urls: "stun:127.0.0.1:PORT" }] }); pc.createDataChannel("x");'
            ' pc.createOffer().then(function (o) { return pc.setLocalDescription(o) }); SAID("called") } catch (e) { SAID("none") }')
RTC_KID = "<script>" + RTC_CALL.replace("SAID", "void").replace('"', "'") + "; parent.postMessage('kid 640192', '*')</" + "script>"
RTC_BODY = ('<b id="out"></b><script type="application/json" id="dashhub">{"permissions": ["webrtc", "camera"]}</script><script>'
            'var seen = [], note = function (x) { seen.push(x); document.getElementById("out").textContent = seen.join(" ") };'
            'var said = function (x) { note("page:" + x) };' + RTC_CALL.replace("SAID", "said") + ';'
            'addEventListener("message", function (e) { if (e.data === "kid 640192") note("kid:ran") });'
            'var kid = document.createElement("iframe"); kid.srcdoc = ' + json.dumps(RTC_KID).replace("</", "<\\/") + '; document.body.appendChild(kid);'
            'setTimeout(function () { note("frames:" + window.length); note("done") }, 1500)</script>')


def check_shared_webrtc(page, base):
    # No policy holds WebRTC back, so the shared page is tried for real, against a listener on this machine and nothing else.
    listener = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    listener.bind(("127.0.0.1", 0))
    listener.setblocking(False)

    def arrived(seconds):
        until = time.monotonic() + seconds
        while time.monotonic() < until:
            try:
                listener.recvfrom(2048)
                return True
            except BlockingIOError:
                page.wait_for_timeout(100)
        return False

    open_loaded(page, f"{base}/edit")
    page.wait_for_function("window.DashHub.deck.value?.pages")
    before = page.evaluate("window.DashHub.deck.value")
    before.pop("rev", None)
    widget = {"id": "rtc-test-551902", "type": "html", "label": "Rtc test 551902", "x": 0, "y": 0, "w": 2, "h": 2, "shared": True,
              "html": RTC_BODY.replace("PORT", str(listener.getsockname()[1]))}
    fixture = {**before, "profiles": [], "pages": [{"id": "rtc-page", "name": "Rtc test", "icon": "grid", "cols": 4, "rows": 2, "widgets": [widget]}]}
    writes = f"{base}/api/admin/deck"
    saved = lambda: page.evaluate("window.DashHub.deck.value.pages[0].widgets[0]")
    has_rtc = control = False
    try:
        assert page.request.put(writes, data=fixture).ok
        open_loaded(page, f"{base}/")
        shell = page.frame_locator(".tile[data-type='html'] iframe")
        expect(shell.frame_locator("iframe").locator("#out")).to_have_text("page:none frames:0 done", timeout=20000)
        inner = shell.locator("iframe").get_attribute("srcdoc")
        assert "script-src-elem 'nonce-dashhub'" in inner and "<script nonce=dashhub>" in inner, "a javascript: address runs nowhere in a locked page"
        assert not arrived(3), "a shared page reached the listener through WebRTC, from itself or from a frame it added"

        open_loaded(page, f"{base}/edit")
        page.locator(".ed-tile[aria-label^='Rtc test 551902,']").click()
        expect(page.get_by_text("This widget wants to use WebRTC")).to_be_visible(timeout=10000)
        page.get_by_role("button", name="Not now", exact=True).click()
        expect(page.get_by_text("WebRTC is off for this widget.")).to_be_visible(timeout=10000)
        page.wait_for_selector(".save.saved")
        assert saved().get("refused") == ["webrtc"] and not saved().get("grants"), saved()
        assert not arrived(2), "refusing WebRTC leaves the editor's preview locked too"
        page.get_by_role("button", name="Allow", exact=True).click()
        expect(page.get_by_text("This widget can use WebRTC")).to_be_visible(timeout=10000)
        page.wait_for_selector(".save.saved")
        assert saved().get("grants") == ["webrtc"] and not saved().get("refused"), saved()
        out = page.frame_locator(".ed-grid iframe.html-frame").first.frame_locator("iframe").locator("#out")
        expect(out).to_contain_text("kid:ran", timeout=20000)
        has_rtc = "page:called" in out.inner_text()
        assert has_rtc or page.context.browser.browser_type.name != "chromium", "once allowed, the page gets WebRTC back"
        # The engine decides which interface it sends from, so the packet of an allowed page is noted, not required.
        control = has_rtc and arrived(10)
        page.get_by_role("button", name="Turn off WebRTC", exact=True).click()
        expect(page.get_by_text("WebRTC is off for this widget.")).to_be_visible(timeout=10000)
        page.wait_for_selector(".save.saved")
        assert saved().get("refused") == ["webrtc"] and not saved().get("grants"), saved()
    finally:
        listener.close()
        assert page.request.put(writes, data=before).ok
        open_loaded(page, f"{base}/")
    proof = "its packet arrives once allowed" if control else "this browser has no WebRTC" if not has_rtc else "no packet seen even once allowed, so the silence proves little here"
    print(f"shared HTML and WebRTC: constructors gone, added frame removed, nothing sent until the owner allows it ({proof})")


def check_html_colours(page, base):
    open_loaded(page, f"{base}/edit")
    page.wait_for_function("window.DashHub.deck.value?.pages")
    before = page.evaluate("window.DashHub.deck.value")
    before.pop("rev", None)
    pages = [{"id": f"tint-{n}", "name": f"Tint {n}", "icon": "grid", "cols": 6, "rows": 2, "widgets": [
        {"id": f"tint-{n}-{i}", "type": "html", "label": "Tint", "x": i * 2, "y": 0, "w": 2, "h": 2, "shared": True, "html": "<p>Tint</p>"} for i in range(3)]} for n in range(4)]
    seen = {}

    def themes():
        found = [f.evaluate("() => window.dashhub?.theme?.text ? [dashhub.theme.mode, dashhub.theme.text, dashhub.theme.accent] : null") for f in page.frames[1:] if not f.child_frames]
        return [t for t in found if t]

    try:
        for mode in ("dark", "light"):
            assert page.request.put(f"{base}/api/admin/deck", data={**before, "profiles": [], "pages": pages, "theme": {**before["theme"], "mode": mode}}).ok
            for _ in range(3):
                open_loaded(page, f"{base}/")
                page.wait_for_function("document.querySelectorAll('iframe.html-frame').length === 12", timeout=20000)
                for _ in range(40):
                    page.wait_for_timeout(250)
                    seen[mode] = themes()
                    if len(seen[mode]) == 12 and all(t == seen[mode][0] and t[0] == mode and t[1] != t[2] for t in seen[mode]):
                        break
                else:
                    raise AssertionError(f"every page, shown or not, gets the colours of the deck in {mode} mode: {seen[mode]}")
        assert seen["dark"][0][1] != seen["light"][0][1], seen
    finally:
        assert page.request.put(f"{base}/api/admin/deck", data=before).ok
        open_loaded(page, f"{base}/")
    print("HTML colours: right on the pages that aren't shown, in dark and light mode")


def check_html_early_state(page, base):
    open_loaded(page, f"{base}/edit")
    page.wait_for_function("window.DashHub.deck.value?.pages")
    before = page.evaluate("window.DashHub.deck.value")
    before.pop("rev", None)
    html = '<p id="out">wait</p><img src="http://slow-551903.invalid/a.png"><script>dashhub.on(function (s) { if (s.appearance) document.getElementById("out").textContent = "ready" })</script>'
    widget = {"id": "early-551903", "type": "html", "label": "Early", "x": 0, "y": 0, "w": 2, "h": 2, "shared": True,
              "allow": ["http://slow-551903.invalid"], "paths": ["appearance"], "html": html}
    fixture = {**before, "profiles": [], "pages": [{"id": "early-page", "name": "Early", "icon": "grid", "cols": 4, "rows": 2, "widgets": [widget]}]}
    slow, held = "http://slow-551903.invalid/**", []
    page.route(slow, lambda route: held.append(route))
    try:
        assert page.request.put(f"{base}/api/admin/deck", data=fixture).ok
        page.goto(f"{base}/", wait_until="commit")
        out = page.frame_locator(".tile[data-type='html'] iframe").frame_locator("iframe").locator("#out")
        expect(out).to_have_text("ready", timeout=10000)
        assert held, "the image is still loading when the values arrive"
    finally:
        for route in held:
            route.fulfill(status=200, content_type="image/svg+xml", body='<svg xmlns="http://www.w3.org/2000/svg"/>')
        page.unroute(slow)
        assert page.request.put(f"{base}/api/admin/deck", data=before).ok
        open_loaded(page, f"{base}/")
    print("shared HTML: values arrive while an image is still loading")


SWIPE_WIDGETS = """() => {
  const { deck, html, registerWidget } = window.DashHub;
  window.taps = 0;
  const list = (n, css) => () => html`<ul data-noswipe style=${`display:flex;height:100%;margin:0;padding:0;${css}`}>
    ${Array.from({ length: n }, () => html`<li style="flex:none"><button type="button" style="width:200px;height:60px" onClick=${() => window.taps++}>row</button></li>`)}</ul>`;
  registerWidget("swipe-short", list(1, "flex-direction:column;overflow-y:auto;touch-action:pan-y"));
  registerWidget("swipe-long", list(30, "flex-direction:column;overflow-y:auto;touch-action:pan-y"));
  registerWidget("swipe-wide", list(30, "overflow-x:auto;touch-action:pan-x"));
  deck.value = { ...deck.value };
}"""


def check_html_cover(page, base):
    open_loaded(page, f"{base}/edit")
    page.wait_for_function("window.DashHub.deck.value?.pages")
    before = page.evaluate("window.DashHub.deck.value")
    before.pop("rev", None)
    html = '<p id="out">wait</p><script>dashhub.on(function (s) { document.getElementById("out").textContent = String(s["media.cover"]).slice(0, 22) })</script>'
    widget = {"id": "cover-551904", "type": "html", "label": "Cover", "x": 0, "y": 0, "w": 2, "h": 2, "shared": True, "html": html}
    deck = lambda **more: {**before, "profiles": [], "pages": [{"id": "cover-page", "name": "Cover", "icon": "grid", "cols": 4, "rows": 2, "widgets": [{**widget, **more}]}]}
    art = io.BytesIO()
    Image.new("RGB", (900, 900), "#c03050").save(art, "PNG")
    page.route("**/p/media/art*", lambda route: route.fulfill(status=404) if "Bare" in route.request.url else route.fulfill(content_type="image/png", body=art.getvalue()))
    play = """(title) => { const { state, effect } = window.DashHub; window.song = title;
      const put = () => { if (state.value.media?.title !== window.song) state.value = { ...state.value, media: { has: true, title: window.song, artist: "" } } };
      window.held ? put() : (window.held = effect(put)) }"""
    out = page.frame_locator(".tile[data-type='html'] iframe").frame_locator("iframe").locator("#out")
    try:
        assert page.request.put(f"{base}/api/admin/deck", data=deck()).ok
        open_loaded(page, f"{base}/")
        page.evaluate(play, "Song")
        expect(out).to_have_text("data:image/jpeg;base64", timeout=10000)
        page.evaluate(play, "Bare")
        expect(out).to_have_text("undefined", timeout=10000)
        assert page.request.put(f"{base}/api/admin/deck", data=deck(denied=["media.cover"])).ok
        open_loaded(page, f"{base}/")
        page.evaluate(play, "Song")
        page.wait_for_timeout(500)
        expect(out).to_have_text("undefined")
    finally:
        page.unroute("**/p/media/art*")
        assert page.request.put(f"{base}/api/admin/deck", data=before).ok
        open_loaded(page, f"{base}/")
    print("shared HTML: the cover of the current track reaches the page, unless it has none or the owner holds it back")


def check_page_swipe(browser, base):
    context = browser.new_context(viewport={"width": 1200, "height": 900}, has_touch=True, service_workers="block")
    page = context.new_page()
    open_loaded(page, f"{base}/")
    page.wait_for_function("window.DashHub.deck.value?.pages")
    before = page.evaluate("window.DashHub.deck.value")
    before.pop("rev", None)
    frame = '<div style="height:100%;touch-action:{}">still</div>'
    kinds = {
        "button": {"type": "button", "label": "Key"},
        "slider": {"type": "slider", "control": "audio.master", "direction": "h"},
        "fader": {"type": "slider", "control": "audio.master", "direction": "v"},
        "short": {"type": "swipe-short"}, "long": {"type": "swipe-long"}, "wide": {"type": "swipe-wide"},
        "frame": {"type": "html", "html": frame.format("auto")}, "pad": {"type": "html", "html": frame.format("none")},
    }
    widgets = [{**w, "id": f"swipe-{k}", "x": i % 4 * 2, "y": i // 4 * 2, "w": 2, "h": 2} for i, (k, w) in enumerate(kinds.items())]
    pages = [{"id": f"swipe-{i}", "name": f"Swipe {i}", "icon": "grid", "cols": 8, "rows": 4, "widgets": w} for i, w in enumerate((widgets, []))]
    turned = "() => document.querySelector('.page[aria-hidden=false]').getAttribute('aria-label') === 'Swipe 1'"
    touch = context.new_cdp_session(page)

    def swipe(kind, dx, dy, mouse=False):
        page.locator("nav.rail").get_by_role("button", name="Swipe 0").click()
        page.wait_for_timeout(450)
        box = page.locator(f".tile[data-id='swipe-{kind}']").bounding_box()
        x, y = box["x"] + box["width"] / 2, box["y"] + min(box["height"] / 2, 40)
        if mouse:
            page.mouse.move(x, y)
            page.mouse.down()
            page.mouse.move(x + dx, y + dy, steps=8)
            page.mouse.up()
        else:
            touch.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x, "y": y}]})
            for i in range(1, 9):
                touch.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": x + dx * i / 8, "y": y + dy * i / 8}]})
            touch.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
        page.wait_for_timeout(250)
        return page.evaluate(turned)

    try:
        for way, (dx, dy), stay in (("x", (-260, -10), {"slider", "wide", "pad"}), ("y", (-10, -260), {"slider", "fader", "long", "pad"})):
            fixture = {**before, "profiles": [], "theme": {**before["theme"], "swipe": way}, "pages": pages}
            assert page.request.put(f"{base}/api/admin/deck", data=fixture).ok
            open_loaded(page, f"{base}/")
            page.wait_for_selector(".tile[data-id='swipe-button']")
            page.evaluate(SWIPE_WIDGETS)
            page.wait_for_selector(".tile[data-id='swipe-wide'] li")
            for kind in kinds:
                assert swipe(kind, dx, dy) == (kind not in stay), f"a swipe along {way} from {kind}"
            assert way == "y" or swipe("short", dx, dy, mouse=True) and page.evaluate("window.taps") == 0, "a drag that turns the page does not press the button under it"
    finally:
        assert page.request.put(f"{base}/api/admin/deck", data=before).ok
        context.close()
    print("page swipe: starts from buttons, still lists and frames, and leaves sliders and scrolling lists alone")


def check_html_pace(browser, base):
    page = browser.new_page()
    page.goto(f"{base}/")
    page.wait_for_function("window.DashHub?.deck.value?.pages")
    before = page.evaluate("window.DashHub.deck.value")
    before.pop("rev", None)
    code = '<b id="n">0</b><script>(function f(){n.textContent++;requestAnimationFrame(f)})()</script>'
    widget = {"id": "pace-730991", "type": "html", "x": 0, "y": 0, "w": 4, "h": 4, "html": code}
    try:
        assert page.request.put(f"{base}/api/admin/deck", data={**before, "profiles": [], "pages": [
            {"id": "pace", "name": "Pace", "icon": "grid", "cols": 8, "rows": 5, "widgets": [widget]}]}).ok
        for path, most in (("/", 66), ("/edit", 34)):
            page.goto(f"{base}{path}")
            count = page.frame_locator("iframe.html-frame").first.locator("#n")
            count.wait_for()
            page.wait_for_timeout(700)
            rate = count.evaluate("n => { const from = +n.textContent, at = performance.now(); return new Promise(ok => setTimeout(() => ok((n.textContent - from) / (performance.now() - at) * 1000), 1500)); }")
            assert 3 < rate < most, f"a custom HTML page draws {rate:.0f} times a second on {path}"
    finally:
        assert page.request.put(f"{base}/api/admin/deck", data=before).ok
        page.close()
    print("custom HTML: a page that draws without end keeps to 60 frames a second, 30 in the editor")


def check_live_stream(browser, base):
    page = browser.new_page(service_workers="block")
    streams = []
    page.on("request", lambda r: "/api/events" in r.url and streams.append(r.url))
    try:
        page.clock.install()
        page.goto(f"{base}/")
        page.wait_for_selector("nav.rail")
        page.evaluate("window.kept = true")
        page.clock.fast_forward(20_000)
        page.wait_for_timeout(500)
        assert len(streams) == 1, streams
        with page.expect_request("**/api/events*", timeout=15000):
            page.clock.fast_forward(90_000)
        assert page.evaluate("window.kept") is True, "the page is not reloaded"
    finally:
        page.close()

    page = browser.new_page(service_workers="block")
    down = lambda route: route.fulfill(status=502, content_type="text/html", body="proxy error")
    loads = []
    try:
        page.route("**/api/events*", down)
        page.route("**/api/ping", down)
        page.on("framenavigated", lambda f: f == page.main_frame and loads.append(f.url))
        page.goto(f"{base}/", wait_until="commit")
        page.wait_for_timeout(8000)
        assert len(loads) == 1, "the Hub never reloads into the error page of a proxy"
        page.unroute("**/api/events*")
        page.unroute("**/api/ping")
        page.wait_for_selector("nav.rail", timeout=15000)
        assert len(loads) == 2, loads
    finally:
        page.close()
    print("live stream: a silent one is opened again, an error page of a proxy is never loaded")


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

                guessed = page.evaluate("""async () => {
                  const { guess, state } = window.DashHub;
                  guess(["_guess", "on"], true, new Promise((r) => setTimeout(() => r(false), 50)));
                  const atOnce = state.value._guess?.on;
                  await new Promise((r) => setTimeout(r, 150));
                  return [atOnce, state.value._guess?.on ?? "gone"];
                }""")
                assert guessed == [True, "gone"], f"an optimistic guess shows at once and goes when the action fails: {guessed}"

                if sys.platform == "darwin":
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
        subprocess.run([sys.executable, str(ROOT / "apps" / "ui" / "test_activity.py")], check=True)
