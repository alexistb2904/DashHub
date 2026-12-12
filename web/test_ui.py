# Needs web/dist (pnpm build) and Playwright with Chromium (default) or WebKit. Opt-in extensions are turned on, since one of them broke 0.3.0.
import json
import base64
import io
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from playwright.sync_api import sync_playwright
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


# Marks the current version as seen, so the "what's new" window stays out of the way.
VERSION = json.loads((ROOT / "desktop/src-tauri/tauri.conf.json").read_text(encoding="utf-8"))["version"]


def start(data, port, *, companion_lan=False):
    every = sorted(p.name for p in (ROOT / "plugins").iterdir() if (p / "plugin.py").exists() and not p.name.startswith("_"))
    (data / "settings.json").write_text(json.dumps({"port": port, "language": "en", "onboarded": True, "autostart": False, "opted": every, "seen_version": VERSION}))
    code = """
import runpy
import sys
sys.path.insert(0, 'server')
from dashhub.host import Host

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
runpy.run_module('dashhub', run_name='__main__')
"""
    server = subprocess.Popen([sys.executable, "-c", code, "--data", str(data), *(["--companion-lan-fixture"] if companion_lan else [])], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    for _ in range(60):
        try:
            socket.create_connection(("127.0.0.1", port), timeout=1).close()
            return server
        except OSError:
            if server.poll() is not None:
                sys.exit(f"the server stopped:\n{server.stdout.read()}")
            time.sleep(1)
    server.kill()
    sys.exit(f"the server never listened on {port}:\n{server.stdout.read()}")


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
                page = getattr(p, browser_name).launch().new_page(viewport={"width": 1600, "height": 1000}, service_workers="block")
                # WebKit words a fetch cancelled by a reload like a refused one. The page is served from one origin, so nothing is refused.
                note = lambda text: "due to access control checks" in text or errors.append(f"{page.url}: {text}")
                page.on("pageerror", lambda e: note(str(e)))
                page.on("console", lambda m: m.type == "error" and note(m.text))
                base = f"http://127.0.0.1:{port}"

                page.goto(f"{base}/")
                page.wait_for_selector("nav.rail")
                pages = page.locator("nav.rail > button.rail-btn:not(.rail-view):not(.rail-immersive)")
                for i in range(pages.count()):
                    pages.nth(i).click()
                    page.wait_for_timeout(300)
                print(f"hub: {pages.count()} pages")
                check_agent_conversation(page, Path(tmp))
                check_readouts(page)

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
                page.wait_for_timeout(300)
                page.keyboard.press("Escape")
                page.get_by_role("button", name="Automations and APIs", exact=True).click()
                page.wait_for_timeout(500)
                assert page.locator(".ed-grid").count() == 0, "the editor still shows under the automations"
                page.locator(".studio-tab", has_text="API requests").click()
                page.get_by_role("button", name="Create a request").click()
                page.wait_for_timeout(300)
                assert page.locator(".api-work .api-url").count() == 1, "a new API request opens its workspace"
                print("profiles and automations: opened")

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
                page.wait_for_selector("html[data-light]")
                assert page.evaluate(swatch) != dark_swatch, "the accent swatches follow the theme"
                check_contrast(page, "editor")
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
                rail_bg = page.locator('.tile[data-id="rail-bg"] .slider').evaluate("""(slider) => [
                  getComputedStyle(slider.closest(".tile")).backgroundColor, getComputedStyle(slider).backgroundColor,
                ]""")
                assert rail_bg == ["rgb(23, 168, 107)", "rgba(0, 0, 0, 0)"], f"the slider shows the chosen tile background: {rail_bg}"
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
                page.locator("#light-from").fill("07:30")
                page.locator("#light-to").fill("07:31")
                page.wait_for_selector(".save.saved")
                page.wait_for_selector("html:not([data-light])")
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
        subprocess.run([sys.executable, str(ROOT / "web" / "test_activity.py")], check=True)
