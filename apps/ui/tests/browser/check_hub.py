"""The hub: tiles, waiting requests, page swipes and the live stream. Run by test_ui.py."""
import json
import threading
import urllib.request

from playwright.sync_api import expect

from harness import open_loaded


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


def check_guess(page):
    guessed = page.evaluate("""async () => {
      const { guess, state } = window.DashHub;
      guess(["_guess", "on"], true, new Promise((r) => setTimeout(() => r(false), 50)));
      const atOnce = state.value._guess?.on;
      await new Promise((r) => setTimeout(r, 150));
      return [atOnce, state.value._guess?.on ?? "gone"];
    }""")
    assert guessed == [True, "gone"], f"an optimistic guess shows at once and goes when the action fails: {guessed}"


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
    pages = [{"id": f"swipe-{i}", "name": f"Swipe {i}", "icon": "grid", "cols": 8, "rows": 4, "widgets": w} for i, w in enumerate((widgets, [], []))]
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
            page.wait_for_function("() => !document.querySelector('.track.moving')")
            page.wait_for_function("() => document.querySelectorAll('.page.kept').length === 2 && document.querySelector('.page.beside')")
            drawn = page.locator(".track > .page").evaluate_all("pages => pages.map(p => [getComputedStyle(p).contentVisibility, getComputedStyle(p).opacity])")
            assert drawn == [["visible", "1"], ["visible", "1"], ["visible", "0"]], f"every page is laid out, only the one beside is painted for the finger: {drawn}"
            moving = page.evaluate("""async () => {
              const style = document.head.appendChild(document.createElement("style"));
              style.textContent = "@keyframes check-spin { to { rotate: 1turn } } .check-spin { animation: check-spin 1s linear infinite }";
              const rates = [];
              for (const page of document.querySelectorAll(".track > .page")) {
                const el = page.appendChild(document.createElement("i"));
                el.className = "check-spin";
                const rate = () => el.getAnimations()[0].playbackRate;
                const end = performance.now() + (page.getAttribute("aria-hidden") === "false" ? 150 : 5000);
                do await new Promise((done) => setTimeout(done, 50));
                while (rate() && performance.now() < end);
                rates.push(rate());
                el.remove();
              }
              style.remove();
              return rates; }""")
            assert moving == [1, 0, 0], f"nothing moves on a page nobody sees: {moving}"
            for kind in kinds:
                assert swipe(kind, dx, dy) == (kind not in stay), f"a swipe along {way} from {kind}"
            assert way == "y" or swipe("short", dx, dy, mouse=True) and page.evaluate("window.taps") == 0, "a drag that turns the page does not press the button under it"
    finally:
        assert page.request.put(f"{base}/api/admin/deck", data=before).ok
        context.close()
    print("page swipe: starts from buttons, still lists and frames, and leaves sliders and scrolling lists alone")


def check_printer_countdown(browser, base):
    """A printer that sends nothing new: its card still counts down, because the clock draws it again."""
    page = browser.new_page(service_workers="block")
    try:
        page.goto(f"{base}/")
        page.wait_for_function("window.DashHub?.deck.value?.pages")
        deck = page.evaluate("window.DashHub.deck.value")
        deck["pages"] = [{"id": "print", "name": "Print", "cols": 12, "rows": 6, "widgets": [{"id": "print-status", "type": "printers.status", "x": 0, "y": 0, "w": 12, "h": 6}]}]
        at = 1_800_000_000
        printer = {"slot": 1, "name": "Voron", "type": "klipper", "online": True, "problem": None, "state": "printing", "progress": 0.5,
                   "remaining": 2990, "eta": at + 2990}
        events = [("time", at), ("deck", deck), ("state", {"printers": {"count": 1, "online": 1, "printing": 1, "any_printing": True, "list": [printer]}})]
        body = "retry: 100000000\n\n" + "".join(f"event: {name}\ndata: {json.dumps(data)}\n\n" for name, data in events)
        page.route("**/api/events*", lambda route: route.fulfill(content_type="text/event-stream", body=body))
        page.clock.install()
        page.goto(f"{base}/")
        card = page.locator(".printers-card")
        card.wait_for()
        assert "50 min" in card.inner_text(), card.inner_text()
        page.clock.run_for(45_000)  # less than the silence after which the page opens the stream again
        assert "49 min" in card.inner_text(), f"45 seconds later: {card.inner_text()}"
    finally:
        page.close()
    print("printer card: counts down without news from the printer")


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
        page.wait_for_function("window.DashHub.online.value")
    finally:
        page.close()

    page = browser.new_page(service_workers="block")
    gone = lambda route: route.abort()

    def pings(n):
        for _ in range(8 * n):
            page.clock.run_for(4_000)
            page.wait_for_timeout(80)

    try:
        page.add_init_script("window.EventSource = class extends EventSource { constructor(...a) { super(...a); window.stream = this; } }")
        page.clock.install()
        page.goto(base)
        page.wait_for_selector("nav.rail")
        page.evaluate("window.kept = true")
        page.route("**/*", gone)
        page.evaluate("() => { window.stream.close(); window.stream.dispatchEvent(new Event('error')); }")
        pings(2)
        page.locator(".lost .sleep time").wait_for(timeout=5000)
        assert not page.evaluate("!!window.DashHub.widgetFor('pet.home')"), "no page uses the pet, so its code was not loaded"
        page.route("**/api/ping", lambda route: route.fulfill(status=200, body="ok"))
        pings(1)
        assert page.evaluate("window.kept === true && !!document.querySelector('.lost')"), "a PC that wakes for a moment leaves an empty page behind"
        page.unroute("**/*")
        pings(2)
        page.wait_for_function("window.DashHub.online.value", timeout=10000)
        page.locator(".lost").wait_for(state="detached", timeout=5000)
        assert page.evaluate("window.kept") is True
        page.wait_for_function("!!window.DashHub.widgetFor('pet.home')", timeout=10000)
    finally:
        page.close()
    print("live stream: a silent one is opened again, an error page of a proxy is never loaded, and the page outlives a PC that comes and goes")


CAST_SDK = """window.cast = { framework: (() => {
  const make = () => class {}, started = [], pictures = [];
  window.castSeen = { started, pictures };
  const receiver = { addEventListener: (_, ready) => { receiver.ready = ready; }, setLastSenderDisconnectedHandler: (left) => { window.castSeen.left = left; }, getPlayerManager: () => ({ load: (r) => { pictures.push(r.media); return Promise.resolve(); } }),
    start: (options) => { started.push(options);
      const layer = document.createElement("touch-controls"); layer.style.cssText = "display:block;position:fixed;inset:0;z-index:99999"; document.body.append(layer);
      receiver.ready(); } };
  return { CastReceiverContext: { getInstance: () => receiver }, CastReceiverOptions: make(), system: { EventType: { READY: "ready" } },
    messages: { LoadRequestData: make(), MediaInformation: make(), GenericMediaMetadata: make(), StreamType: { NONE: "NONE" } } }; })() };"""


def check_cast_receiver(browser, base):
    asked = []

    def opened(**options):
        page = browser.new_page(service_workers="block", viewport={"width": 1024, "height": 600}, **options)
        page.route("https://www.gstatic.com/cast/**", lambda route: (asked.append(route.request.url), route.fulfill(content_type="text/javascript", body=CAST_SDK)))
        page.clock.install()
        page.goto(base)
        page.wait_for_selector("nav.rail")
        return page

    page = opened()
    page.wait_for_timeout(500)
    assert not asked, "a browser that is no Cast screen loads Google's receiver"
    page.close()

    page = opened(user_agent="Mozilla/5.0 (Fuchsia) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/114.0.0.0 Safari/537.36 CrKey/1.56.500000")
    try:
        page.wait_for_function("window.castSeen?.pictures.length === 1")
        assert page.evaluate("castSeen.started.length === 1 && castSeen.started[0].disableIdleTimeout")
        assert page.evaluate("typeof castSeen.left") == "function", "the receiver closes the page when the PC leaves"
        assert page.evaluate("castSeen.pictures[0].contentId.startsWith('data:')"), "the picture must not need the PC"
        assert page.evaluate("document.elementFromPoint(512, 300).tagName") != "TOUCH-CONTROLS", "Google's layer takes the touches"
        page.clock.fast_forward(9 * 60_000 + 1000)
        page.wait_for_function("castSeen.pictures.length === 2")
    finally:
        page.close()
    print("cast screen: shows Google's receiver a picture every 9 minutes, and keeps the touches")


def check_pinned_profile(browser, base):
    context = browser.new_context(viewport={"width": 1024, "height": 600})
    page = context.new_page()
    page.add_init_script("""const Real = EventSource; window.EventSource = class extends Real {
      constructor(...a) { super(...a); window.hubEvents = this; } };""")
    page.goto(base)
    page.wait_for_function("window.DashHub?.deck.value")
    before = page.evaluate("window.DashHub.deck.value")
    before.pop("rev", None)
    leave = {"id": "leave1", "type": "button", "label": "Leave", "x": 0, "y": 0, "w": 4, "h": 4, "actions": [{"do": "flow.profile_on", "profile": "free"}]}
    pages = [{"id": i, "name": i, "icon": "home", "cols": 4, "rows": 2, "widgets": [leave] if i == "kiosk1" else []} for i in ("kiosk1", "kiosk2", "free1")]
    profiles = [{"id": "kiosk", "name": "Kiosk", "icon": "lock", "pages": ["kiosk1", "kiosk2"], "apps": ["zz-kiosk.exe"], "side": "right"}, {"id": "free", "name": "Free", "icon": "home", "pages": ["free1"], "apps": []}]
    assert page.request.put(f"{base}/api/admin/deck", data={**before, "pages": pages, "profiles": profiles, "defaultProfile": "free"}).ok
    shown = "window.DashHub.deck.value?.profiles.length === 2 && [...document.querySelectorAll('.rail > .rail-btn:not(.rail-profile)')].map((b) => b.ariaLabel).join()"
    switch = page.locator(".rail-profile")
    try:
        page.evaluate("localStorage.setItem('dashhub.profile', JSON.stringify({ version: 2, active: 'kiosk', manual: true, locked: true, follow: false }))")
        page.goto(f"{base}/?profile=kiosk")
        page.wait_for_function(f"{shown} === 'kiosk1,kiosk2'")
        assert switch.count() == 0, "a screen held to a profile still offers the others"
        with page.expect_response("**/api/press/leave1**") as sent:
            page.get_by_role("button", name="Leave", exact=True).click()
        assert sent.value.ok and sent.value.json()["client"], "the button did ask for the other profile"
        page.wait_for_timeout(500)
        assert page.evaluate(shown) == "kiosk1,kiosk2", "a button took the screen out of its profile"
        page.goto(base)
        page.wait_for_function(f"{shown} === 'free1'")
        assert switch.count() == 1, "a screen that is no longer held gets the button back"
        page.evaluate("() => { const { deck } = window.DashHub; deck.value = { ...deck.value, screen: { hide_profiles: true } }; }")
        switch.wait_for(state="detached", timeout=5000)
        page.goto(f"{base}/?profile=kiosk")
        page.wait_for_function(f"{shown} === 'kiosk1,kiosk2'")
        page.evaluate("() => { const { deck } = window.DashHub; deck.value = { ...deck.value, screen: { cast: true, show: 'pages:kiosk2,free1' } }; }")
        page.wait_for_function(f"{shown} === 'kiosk2,free1'", timeout=5000)
        page.get_by_role("button", name="free1", exact=True).click()
        on_screen = "document.querySelector('.rail > .rail-btn.on').ariaLabel"
        page.wait_for_function(f"{on_screen} === 'free1'")
        page.wait_for_function("""() => { const system = { ...window.DashHub.state.value.system, focus: "zz-kiosk.exe" };
          window.hubEvents.dispatchEvent(new MessageEvent("state", { data: JSON.stringify({ system }) }));
          return document.querySelector("[data-side]")?.dataset.side === "right"; }""", timeout=15000)
        page.wait_for_timeout(300)
        assert page.evaluate(on_screen) == "free1", "an app that switches the profile moves a screen held to some pages"
        page.get_by_role("button", name="kiosk2", exact=True).click()
        page.wait_for_function(f"{on_screen} === 'kiosk2'")
        page.evaluate("window.hubEvents.dispatchEvent(new MessageEvent('client', { data: JSON.stringify([{ do: 'flow.profile', profile: 'free', on: true }]) }))")
        page.wait_for_function("document.querySelector('[data-side]')?.dataset.side !== 'right'")
        page.wait_for_timeout(300)
        assert page.evaluate(on_screen) == "kiosk2", "a button that switches the profile moves a screen held to some pages"
        page.evaluate("() => { const { deck } = window.DashHub; deck.value = { ...deck.value, screen: { cast: true } }; }")
        page.wait_for_function(f"{shown} === 'free1'", timeout=5000)
        assert switch.count() == 1, "a Cast screen set back to automatic gets the button without starting again"
    finally:
        assert page.request.put(f"{base}/api/admin/deck", data=before).ok
    context.close()
    print("pinned profile: the screen keeps its pages without the profile button, and is free again once unpinned")


def check_sent_screen(browser, base):
    context = browser.new_context(viewport={"width": 1024, "height": 600})
    page = context.new_page()
    # The app in front of the PC that runs the suite must not take the place of the ones made up here.
    page.add_init_script("""const Real = EventSource; window.EventSource = class extends Real {
      constructor(...a) { super(...a); window.hubEvents = this; }
      addEventListener(type, run, ...rest) {
        super.addEventListener(type, type !== "state" ? run : (e) => {
          const data = JSON.parse(e.data);
          if (window.hubFront && data.system) data.system.focus = window.hubFront;
          run(new MessageEvent("state", { data: JSON.stringify(data) }));
        }, ...rest);
      } };""")
    page.goto(base)
    page.wait_for_function("window.DashHub?.deck.value")
    before = page.evaluate("window.DashHub.deck.value")
    before.pop("rev", None)
    pages = [{"id": i, "name": i, "icon": "home", "cols": 4, "rows": 2, "widgets": []} for i in ("home1", "home2", "race1", "chat1", "alone1")]
    profiles = [{"id": "me", "name": "Me", "icon": "home", "pages": ["home1", "home2"], "apps": [], "trigger": "manual"},
                {"id": "race", "name": "Race", "icon": "home", "pages": ["race1"], "apps": []},
                {"id": "chat", "name": "Chat", "icon": "home", "pages": ["chat1", "race1"], "apps": ["zz-chat.exe"]}]
    idle = {**before["idle"], "seconds": 2, "mode": "black", "wake": "home"}
    away = {"id": "away", "name": "Away", "enabled": True, "actions": [{"do": "flow.profile_on", "profile": "race"}],
            "trigger": {"kind": "when", "conds": [{"path": "vars.away", "op": "true"}], "join": "and"}}
    assert page.request.put(f"{base}/api/admin/deck", data={**before, "pages": pages, "profiles": profiles, "defaultProfile": "me", "idle": idle, "automations": [away]}).ok
    shown = "document.querySelector('.rail > .rail-btn.on:not(.rail-profile)')?.ariaLabel"
    covered = "document.documentElement.dataset.covered"

    def ask(do, **more):
        return page.request.post(f"{base}/api/admin/run", data={"actions": [{"do": do, **more}]}).json()["errors"]

    def front(app):
        page.evaluate("""(focus) => { window.hubFront = focus; const system = { ...window.DashHub.state.value.system, focus };
          window.hubEvents.dispatchEvent(new MessageEvent("state", { data: JSON.stringify({ system }) })); }""", app)

    try:
        page.reload()
        page.wait_for_function(f"{shown} === 'home1'")
        listed = page.request.get(f"{base}/api/admin/screens?all=1").json()
        assert [s["value"] for s in listed[:2]] == ["all", "pc"] and "hint" not in listed[1], listed
        page.wait_for_function(f"{covered} === 'black'", timeout=8000)
        assert ask("flow.next_page", screens=[{"value": "pc"}]) == []
        page.wait_for_function(f"{shown} === 'home2' && !{covered}", timeout=3000)
        page.wait_for_function(f"{covered} === 'black'", timeout=8000)
        assert ask("flow.page", page="race1", screens=[{"value": "all"}]) == []
        page.wait_for_function(f"{shown} === 'race1' && !{covered}", timeout=3000)
        assert ask("flow.page", page="alone1") == [], "what the editor tries reaches the screens"
        page.wait_for_function(f"{shown} === 'alone1'", timeout=3000)
        assert ask("flow.page", page="home1", screens=[{"value": "192.0.2.9"}]), "a screen that is not there"

        assert ask("flow.profile_off", profile="race") == [] and ask("flow.profile_on", profile="me") == []
        page.wait_for_function(f"{shown} === 'home1'", timeout=3000)
        front("zz-other.exe")
        page.wait_for_timeout(1000)
        front("zz-chat.exe")
        page.wait_for_function(f"{shown} === 'chat1'", timeout=8000)
        assert ask("flow.profile_on", profile="me") == []
        page.wait_for_function(f"{shown} === 'home1'", timeout=3000)
        front("zz-chat.exe")
        page.wait_for_timeout(2000)
        assert page.evaluate(shown) == "home1", "the app in front takes the screen back at once"

        assert ask("flow.set", name="away", value="true") == []
        page.wait_for_function(f"{shown} === 'race1'", timeout=8000)

        page.evaluate("localStorage.setItem('dashhub.profile', JSON.stringify({ version: 2, active: 'me', manual: true, locked: true, follow: true }))")
        page.goto("about:blank")
        page.goto(base)
        page.wait_for_function(f"{shown} === 'home1'")
        page.wait_for_timeout(1000)
        assert ask("flow.profile_on", profile="race"), "a screen that keeps its profile says why nothing moved"
        assert page.request.get(f"{base}/api/admin/screens?all=1").json()[1].get("hint")
        assert page.evaluate(shown) == "home1"
    finally:
        assert page.request.put(f"{base}/api/admin/deck", data=before).ok
    context.close()
    print("pages and profiles sent from elsewhere: they wake the screen, reach any page, and stay")


def check_lost_screen(browser, base):
    context = browser.new_context(viewport={"width": 1024, "height": 600}, has_touch=True)
    page = context.new_page()
    page.goto(base)
    page.wait_for_function("window.DashHub?.deck.value && window.DashHub.plugins.value.length > 0")
    page.wait_for_function("""() => { const { deck } = window.DashHub;
      if (deck.value.idle.lost !== "pet") deck.value = { ...deck.value, idle: { ...deck.value.idle, lost: "pet" } };
      return window.dashhubLost(); }""", timeout=15000)
    page.get_by_role("button", name="Feed", exact=True).click()
    page.get_by_role("button", name="Apple").click()
    page.wait_for_function("JSON.parse(localStorage.getItem('dashhub.pet')).mine.food > 85")
    page.evaluate("window.dashhubBack()")
    page.get_by_text("The PC is back", exact=True).wait_for(timeout=15000)
    page.wait_for_timeout(1500)
    assert page.locator(".pt-lost").is_visible(), "the pet left while someone was playing"
    page.get_by_role("button", name="Resume", exact=True).click()
    page.locator(".lost").wait_for(state="detached", timeout=10000)
    page.wait_for_function("window.dashhubLost()")
    page.get_by_role("button", name="Quit", exact=True).click()
    page.locator(".lost .sleep time").wait_for(timeout=5000)
    quit_app = page.get_by_role("button", name="Quit", exact=True).bounding_box()
    middle = (quit_app["x"] + quit_app["width"] / 2, quit_app["y"] + quit_app["height"] / 2)
    page.evaluate("""() => { window.closes = window.clicks = 0; window.close = () => { window.closes++; };
      document.addEventListener("click", () => window.clicks++, true);
      window.away = true;
      const ask = window.fetch;
      window.fetch = (url, ...rest) => window.away && String(url).includes("/api/ping") ? Promise.reject(new TypeError("away")) : ask(url, ...rest); }""")
    page.touchscreen.tap(*middle)
    page.locator(".lost-black.rests").wait_for(timeout=5000)
    page.touchscreen.tap(*middle)
    page.locator(".lost-black:not(.rests)").wait_for(timeout=5000)
    page.wait_for_timeout(500)
    assert page.evaluate("[window.closes, window.clicks]") == [1, 1], "the touch that wakes the screen pressed Quit"
    page.touchscreen.tap(*middle)
    page.locator(".lost-black.rests").wait_for(timeout=5000)
    page.evaluate("() => { window.away = false; window.dashhubBack(); }")
    page.wait_for_function("window.DashHub.online.value")
    page.wait_for_timeout(1500)
    assert page.locator(".lost-black").is_visible(), "the pages came back after Quit"
    page.touchscreen.tap(*middle)
    page.locator(".lost").wait_for(state="detached", timeout=10000)
    page.wait_for_timeout(500)
    assert page.evaluate("[window.closes, window.clicks]") == [2, 2], "the touch that wakes the screen pressed a widget"
    context.close()
    print("lost screen: the pet eats, stays until Resume, Quit goes to the clock, then to black until a touch that presses nothing")


def check_pet_saver(browser, base):
    context = browser.new_context(viewport={"width": 1024, "height": 600}, reduced_motion="reduce")
    page = context.new_page()
    page.goto(base)
    page.wait_for_function("window.DashHub?.deck.value && window.DashHub.plugins.value.length > 0")
    page.wait_for_function("""() => { const { deck } = window.DashHub;
      if (deck.value.idle.mode !== "pet") deck.value = { ...deck.value, idle: { ...deck.value.idle, mode: "pet", night: null, seconds: 1 } };
      return document.querySelector(".saver .pt"); }""", timeout=15000)
    assert page.locator(".saver .pt-cards").count() == 0, "a card shows while none is turned on"
    page.evaluate("""() => { const { deck } = window.DashHub;
      deck.value = { ...deck.value, idle: { ...deck.value.idle, overlays: ["music", "notification"] } }; }""")
    page.wait_for_function("""() => { const { state } = window.DashHub;
      const media = { has: true, playing: true, title: "A song of the test", artist: "Someone" };
      if (state.value.media?.title !== media.title) state.value = { ...state.value, media };
      return document.querySelector(".saver .pt-cards")?.textContent.includes(media.title); }""", timeout=15000)
    assert page.locator(".saver .pt-cards > div").count() == 2 and page.locator(".saver-over").count() == 0, "the cards are not in the ground of the scene"
    page.mouse.click(500, 300)
    page.locator(".saver").wait_for(state="detached", timeout=5000)
    context.close()
    print("pet screensaver: the cards that are turned on are in the ground, it leaves at once with reduced motion")


PET_PAGES = """() => { const { deck } = window.DashHub;
  const page = (id, widgets) => ({ id, name: id, icon: "home", cols: 12, rows: 8, widgets });
  const other = [{ id: "note1", type: "text", text: "Hi", x: 0, y: 0, w: 4, h: 4 }];
  const pet = { id: "pet1", type: "pet.home", x: 0, y: 0, w: 12, h: 8 };
  const profiles = [{ id: "home", name: "Home", icon: "home", pages: ["a", "b"], apps: [] },
    { id: "game", name: "Game", icon: "gamepad", pages: ["b"], apps: ["zz-game.exe"], mode: "foreground" }];
  deck.value = { ...deck.value, pages: [page("a", [pet]), page("b", other)], profiles, defaultProfile: "home", idle: { ...deck.value.idle, seconds: 0 } }; }"""
PET_DRAWS = """() => { window.petDraws = { page: 0, sheet: 0 }; const draw = CanvasRenderingContext2D.prototype.drawImage;
  CanvasRenderingContext2D.prototype.drawImage = function (...a) {
    if (this.canvas.isConnected) window.petDraws[this.canvas.closest(".sheet") ? "sheet" : "page"]++;
    return draw.apply(this, a); }; }"""


def check_pet_sheet(browser, base):
    context = browser.new_context(viewport={"width": 1024, "height": 600})
    page = context.new_page()
    page.add_init_script("""const Real = EventSource; window.EventSource = class extends Real {
      constructor(...a) { super(...a); window.hubEvents = this; } };""")
    page.goto(base)
    page.wait_for_function("window.DashHub?.deck.value && window.DashHub.plugins.value.length > 0")
    page.evaluate(PET_DRAWS)
    sheet = page.locator(".sheet.show .pt")

    def start():
        page.evaluate(PET_PAGES)
        page.evaluate("window.hubEvents.dispatchEvent(new MessageEvent('client', { data: JSON.stringify([{ do: 'flow.page', page: 'a' }]) }))")
        page.locator(".tile[data-type='pet.home'] .pt-go", has_text="Album").click()
        sheet.wait_for()

    def draws(where):
        page.wait_for_timeout(300)
        page.evaluate("window.petDraws = { page: 0, sheet: 0 }")
        page.wait_for_timeout(1000)
        seen = page.evaluate("window.petDraws")
        assert [k for k in seen if seen[k]] == where, (where, seen)

    start()
    late = page.evaluate("""async () => { const { openSheet, closeSheet, html } = window.DashHub, set = window.setTimeout, clear = window.clearTimeout;
      const waiting = new Map(), Page = () => html`<p>again</p>`;
      window.setTimeout = (fn, ms, ...rest) => { const id = set(fn, ms, ...rest); if (ms === 400) waiting.set(id, fn); return id; };
      window.clearTimeout = (id) => { waiting.delete(id); clear(id); };
      closeSheet();
      await new Promise((done) => set(done, 200));
      const waited = waiting.size;
      openSheet(Page, {});
      for (let n = 0; n < 5; n++) await null;
      for (const fn of waiting.values()) fn();
      Object.assign(window, { setTimeout: set, clearTimeout: clear });
      const box = document.querySelector(".sheet.show");
      const seen = [waited, Boolean(box), box?.classList.contains("gone")];
      closeSheet();
      return seen; }""")
    assert late == [1, True, False], ("a sheet opened again while the last one goes away stays blank", late)
    page.locator(".sheet.show").wait_for(state="detached", timeout=2000)

    start()
    draws(["sheet"])
    sheet.get_by_role("button", name="Back", exact=True).click()
    page.locator(".sheet.show").wait_for(state="detached", timeout=2000)
    draws(["page"])

    page.locator(".tile[data-type='pet.home'] .pt-go", has_text="Shop").click()
    sheet.wait_for()
    seen = set()
    for tab in ("House", "Garden", "Outfit"):
        sheet.locator(".pt-tabs button", has_text=tab).click()
        items = sheet.locator(".pt-scroll:visible .pt-item")
        items.first.wait_for(timeout=5000)
        assert sheet.locator(".pt-scroll:visible").count() == 1, "two shelves show at once"
        seen.add(items.first.get_attribute("aria-label"))
    assert len(seen) == 3, seen
    page.wait_for_function("document.querySelectorAll('.sheet.show .pt-item').length > 100", timeout=10000)
    sheet.get_by_role("button", name="Back", exact=True).click()
    page.locator(".sheet.show").wait_for(state="detached", timeout=2000)

    for where in ("b", "a"):
        start()
        page.evaluate("(p) => window.hubEvents.dispatchEvent(new MessageEvent('client', { data: JSON.stringify([{ do: 'flow.page', page: p }]) }))", where)
        page.locator(".sheet.show").wait_for(state="detached", timeout=2000)
        draws([] if where == "b" else ["page"])

    start()
    page.evaluate("""() => { const { deck } = window.DashHub, d = structuredClone(deck.value);
      d.pages[0].widgets[0].showWhen = { path: "nothing.here", op: "==", value: "1" }; deck.value = d; }""")
    page.locator(".sheet.show").wait_for(state="detached", timeout=2000)

    start()
    page.evaluate("""() => { const { state } = window.DashHub;
      const front = () => ({ ...state.value, system: { ...state.value.system, focus: "zz-game.exe" } });
      setInterval(() => window.hubEvents.dispatchEvent(new MessageEvent("state", { data: JSON.stringify(front()) })), 50); }""")
    page.locator(".sheet.show").wait_for(state="detached", timeout=12000)
    context.close()
    print("pet sheet: back goes to the page, each shelf of the shop shows its items, and a page, a profile or a hidden widget closes it")
