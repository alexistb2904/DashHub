"""Custom HTML widgets, those of the owner and the shared ones. Run by test_ui.py."""
import base64
import io
import json
import re
import socket
import time

from PIL import Image
from playwright.sync_api import Error, expect

from harness import MENU_AT, open_loaded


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
        try:
            found = [f.evaluate("() => window.dashhub?.theme?.text ? [dashhub.theme.mode, dashhub.theme.text, dashhub.theme.accent] : null") for f in page.frames[1:] if not f.child_frames]
        except Error:
            return []  # a frame still loading its page is read again at the next turn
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
