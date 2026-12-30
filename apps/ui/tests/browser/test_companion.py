import argparse
import json
import tempfile
import time
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from urllib.request import ProxyHandler, Request, build_opener

from playwright.sync_api import sync_playwright
from harness import free_port, start

PHONE_IP = "192.168.10.42"
PHONE_LABEL = f"{PHONE_IP} (Kitchen Panel)"
PHONE_HEADERS = {"X-Test-Companion": "android"}
DEFAULT_BACKUP = "http://192.168.10.50:8770"
PHONE_BACKUP = "http://192.168.10.51:8770"
BACKUP_FIELD = "Backup address for this screen"


def android(url, path, body, token=""):
    headers = {"Content-Type": "application/json", **PHONE_HEADERS}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = Request(url + path, json.dumps(body).encode(), headers, method="POST")
    with build_opener(ProxyHandler({})).open(request, timeout=5) as response:
        return json.load(response)


def screen_deck(url, headers=None):
    request = Request(url + "/api/events", headers=headers or {})
    with build_opener(ProxyHandler({})).open(request, timeout=5) as response:
        for line in response:
            if line.strip() == b"event: deck":
                return json.loads(response.readline().removeprefix(b"data: "))
    raise AssertionError("The dashboard never received its screen configuration")


def smoke(page, base, *, capture):
    page.set_default_timeout(9_000)
    errors, links = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("response", lambda r: links.append(r) if r.url.endswith("/api/admin/companion/pair") and r.request.method == "POST" else None)
    deck = screen_deck(base)
    test_page = {"id": "test-companion-page", "name": "Second screen page", "widgets": []}
    deck["pages"].append(test_page)
    deck["profiles"].append({"id": "test-companion-profile", "name": "Companion test profile", "pages": [test_page["id"]]})
    assert page.request.put(f"{base}/api/admin/deck", data=deck).ok
    page.goto(f"{base}/edit")
    saved = page.request.put(f"{base}/api/admin/settings",
                             data={"clients": [{"ip": PHONE_IP, "can": "view"}, {"ip": "192.168.10.43", "can": "view"}],
                                   "display_failover": DEFAULT_BACKUP})
    assert saved.ok
    page.get_by_role("button", name="Settings", exact=True).click()
    page.get_by_role("tab", name="Companion Apps", exact=True).click()
    panel = page.get_by_role("tabpanel")
    panel.get_by_text("No Android devices paired yet.", exact=True).wait_for()
    assert panel.get_by_role("button", name="With a USB cable", exact=True).is_visible()
    assert panel.get_by_text("ADB over Wi-Fi", exact=True).is_visible()
    panel.get_by_role("button", name="Pair an Android device", exact=True).click()
    pairing = page.get_by_role("dialog", name="Pair an Android device")
    assert pairing.get_by_role("button", name="With a USB cable").is_visible()
    pairing.get_by_role("button", name="With the app").click()
    pairing.get_by_role("button", name="No, not yet").click()
    pairing.get_by_role("img", name="QR code of the DashHub Companion download page").wait_for()
    assert pairing.get_by_text("Scan it with the phone's camera", exact=True).is_visible()
    pairing.get_by_role("button", name="The app is installed", exact=True).click()
    pairing.get_by_text("Scan it with the DashHub Companion app", exact=True).wait_for()
    image = pairing.get_by_role("img", name="One-time QR code for DashHub Companion")
    image.wait_for()
    image.evaluate("el => el.decode()")
    assert links and "companion_pair" not in image.get_attribute("src")
    assert pairing.get_by_text("New code in", exact=False).is_visible()
    if capture:
        pairing.screenshot(path=capture / "companion-pair.png")
    page.keyboard.press("Escape")
    pairing.wait_for(state="hidden")
    assert panel.is_visible(), "closing pairing also closed Settings"

    pair_url = urlsplit(links[-1].json()["url"])
    ticket = parse_qs(pair_url.query)["companion_pair"][0]
    host = base
    pair = android(host, "/api/companion/pair", {"ticket": ticket, "name": "Kitchen Panel", "model": "Android test client"})
    telemetry = {"battery": 82, "charging": True, "network": "wifi", "internet": False, "ringer": "vibrate", "mediaVolume": 20,
                 "diagnostics": {"android": "14", "sdk": 34, "appVersion": "0.2.0", "uptimeSeconds": 4500}}
    assert android(host, "/api/companion/sync", {"ack": 0, "state": telemetry}, pair["token"])["revision"] == 0
    panel.get_by_text("82%", exact=False).wait_for()
    if capture:
        page.screenshot(path=capture / "companion-settings.png")
    panel.get_by_role("button", name="Manage Kitchen Panel").click()
    device = page.get_by_role("dialog", name="Kitchen Panel")
    assert device.get_by_text("82% · Plugged in", exact=True).is_visible()
    assert device.get_by_text("Wi-Fi · No Internet access", exact=True).is_visible()
    assert device.get_by_text("Vibrate", exact=True).is_visible()
    assert device.get_by_text("20%", exact=True).is_visible()
    telemetry["batteryHealth"] = {"plugged": True, "actuallyCharging": False, "status": 4,
                                  "temperatureDeciC": 294, "voltageMv": 3900, "thermalLevel": 0}
    android(host, "/api/companion/sync", {"ack": 0, "state": telemetry}, pair["token"])
    device.get_by_text("Not charging", exact=True).wait_for()
    assert device.get_by_text("29.4°C", exact=False).is_visible() or device.get_by_text("29.4 °C", exact=False).is_visible()
    device.get_by_role("checkbox", name="Full screen").press("Space")
    device.get_by_role("slider", name="Media volume").press("ArrowRight")
    device.get_by_role("button", name="Save", exact=True).click()
    device.wait_for(state="hidden")
    panel.get_by_role("button", name="Manage Kitchen Panel").click()
    pending = device.get_by_text("Waiting for the device to confirm.", exact=True)
    pending.wait_for()
    update = android(host, "/api/companion/sync", {"ack": 0, "state": telemetry}, pair["token"])
    assert update["settings"] == {"fullScreen": False, "mediaVolume": 5}, update["settings"]
    android(host, "/api/companion/sync", {"ack": update["revision"], "state": {**telemetry, "mediaVolume": 5}}, pair["token"])
    pending.wait_for(state="hidden")
    if capture:
        device.locator(".modal-body").evaluate("el => el.scrollTop = 0")
        device.screenshot(path=capture / "companion-device.png")
    open_companion = device.get_by_role("button", name="Open Companion settings", exact=True)
    open_android = device.get_by_role("button", name="Open Android settings", exact=True)
    for button, kind, result, message in (
        (open_companion, "open_companion_settings", "opened", "The device opened the settings screen."),
        (open_android, "open_android_settings", "blocked", "The device couldn’t open the settings."),
    ):
        button.click()
        device.get_by_text("Request sent. Waiting for the device to respond.", exact=True).wait_for()
        assert open_companion.is_disabled() and open_android.is_disabled()
        update_body = {"ack": update["revision"], "state": telemetry}
        command = android(host, "/api/companion/sync", update_body, pair["token"])["action"]
        assert command["kind"] == kind
        android(host, "/api/companion/sync", {
            **update_body, "actionAck": {"id": command["id"], "result": result},
        }, pair["token"])
        device.get_by_text(message, exact=(result == "opened")).wait_for()
    diagnostics = device.locator(".companion-diagnostics")
    assert not diagnostics.evaluate("el => el.open")
    diagnostics.locator("summary").click()
    assert diagnostics.get_by_text("0.2.0", exact=True).is_visible()
    assert diagnostics.get_by_text("34", exact=True).is_visible()
    assert diagnostics.get_by_text("1 hr 15 min", exact=True).is_visible()
    if capture:
        device.locator(".modal-body").evaluate("el => el.scrollTop = el.scrollHeight")
        device.screenshot(path=capture / "companion-diagnostics.png")

    device.get_by_role("radio", name="Display and control", exact=True).click()
    device.get_by_text("More options", exact=True).click()
    device.get_by_role("checkbox", name="Show agent commands").press("Space")
    device.get_by_role("radio", name="Some pages", exact=True).click()
    pages = device.get_by_role("group", name="Some pages").get_by_role("button")
    pages.nth(0).click()
    pages.nth(1).click()
    device.get_by_role("button", name="Bar position").click()
    device.get_by_role("option", name="Top", exact=True).click()
    device.get_by_role("button", name="Bar thickness").click()
    device.get_by_role("option", name="Wide", exact=True).click()
    device.get_by_role("textbox", name=BACKUP_FIELD, exact=True).fill(PHONE_BACKUP)
    device.get_by_role("button", name="Save", exact=True).click()
    device.wait_for(state="hidden")
    capabilities = page.request.get(f"{base}/api/manifest", headers=PHONE_HEADERS).json()
    assert capabilities["access"] == "control"
    assert capabilities["display_failover"] == PHONE_BACKUP
    screen = screen_deck(base, PHONE_HEADERS)["screen"]
    assert screen["side"] == "top" and screen["size"] == 76
    assert screen["show"].startswith("pages:") and len(screen["show"][6:].split(",")) == 2

    page.get_by_role("tab", name="Devices", exact=True).click()
    panel.get_by_role("button", name="Settings for Kitchen Panel", exact=True).click()
    ip_settings = device
    assert ip_settings.get_by_role("radio", name="Display and control", exact=True).get_attribute("aria-checked") == "true"
    assert not ip_settings.get_by_role("checkbox", name="Show agent commands").is_checked()
    assert ip_settings.get_by_role("group", name="Some pages").get_by_role("button", pressed=True).count() == 2
    assert ip_settings.get_by_role("button", name="Bar position").inner_text() == "Top"
    backup = ip_settings.get_by_role("textbox", name=BACKUP_FIELD, exact=True)
    assert backup.input_value() == PHONE_BACKUP
    backup.fill("")
    ip_settings.get_by_role("radio", name="Display only", exact=True).click()
    ip_settings.get_by_role("radio", name="A profile", exact=True).click()
    ip_settings.get_by_role("radiogroup", name="A profile", exact=True).get_by_role("radio", name="Companion test profile", exact=False).click()
    ip_settings.get_by_role("button", name="Save", exact=True).click()
    ip_settings.wait_for(state="hidden")
    capabilities = page.request.get(f"{base}/api/manifest", headers=PHONE_HEADERS).json()
    assert capabilities["access"] == "view"
    assert capabilities["display_failover"] == DEFAULT_BACKUP
    assert screen_deck(base, PHONE_HEADERS)["screen"]["show"] == "profile:test-companion-profile"

    for hidden in (True, False):
        page.get_by_role("tab", name="Devices", exact=True).click()
        panel.get_by_role("button", name="Settings for Kitchen Panel", exact=True).click()
        ip_settings.get_by_role("radio", name="A profile" if hidden else "Automatic profile", exact=True, checked=True).wait_for()
        assert ip_settings.get_by_role("checkbox", name="Profile button").count() == (0 if hidden else 1), "a screen held to a profile has no button to hide"
        ip_settings.get_by_role("radio", name="Automatic profile", exact=True).click()
        ip_settings.locator(".switch", has=page.get_by_role("checkbox", name="Profile button")).click()
        if not hidden:
            ip_settings.get_by_role("radio", name="A profile", exact=True).click()
            ip_settings.get_by_role("radiogroup", name="A profile", exact=True).get_by_role("radio", name="Companion test profile", exact=False).click()
        ip_settings.get_by_role("button", name="Save", exact=True).click()
        ip_settings.wait_for(state="hidden")
        assert screen_deck(base, PHONE_HEADERS)["screen"].get("hide_profiles", False) is hidden

    page.get_by_role("tab", name="Devices", exact=True).click()
    panel.get_by_role("button", name="Settings for workshop.local", exact=True).click()
    browser_settings = page.get_by_role("dialog", name="192.168.10.43 (workshop.local)")
    browser_settings.get_by_text("More options", exact=True).click()
    browser_backup = browser_settings.get_by_role("textbox", name=BACKUP_FIELD, exact=True)
    assert browser_backup.get_attribute("placeholder") == DEFAULT_BACKUP
    browser_backup.fill(PHONE_BACKUP)
    browser_settings.get_by_role("button", name="Save", exact=True).click()
    browser_settings.wait_for(state="hidden")
    clients = page.request.get(f"{base}/api/admin/settings").json()["settings"]["clients"]
    assert next(client for client in clients if client["ip"] == "192.168.10.43")["display_failover"] == PHONE_BACKUP

    search = page.get_by_role("searchbox", name="Search settings")
    search.fill("Kitchen Panel")
    panel.get_by_role("button", name=PHONE_LABEL, exact=False).wait_for()
    search.fill(PHONE_IP)
    panel.get_by_role("button", name=PHONE_LABEL, exact=False).wait_for()
    search.fill("workshop.local")
    panel.get_by_role("button", name="192.168.10.43 (workshop.local)", exact=False).wait_for()
    screen_choices = page.request.get(f"{base}/api/admin/screens").json()
    assert any(option["value"] == PHONE_IP and option["label"] == PHONE_LABEL for option in screen_choices)
    assert any(option["value"] == "192.168.10.43" and option["label"] == "192.168.10.43 (workshop.local)" for option in screen_choices)

    page.get_by_role("tab", name="Companion Apps", exact=True).click()
    panel.get_by_role("button", name="Manage Kitchen Panel").click()
    assert device.get_by_role("radio", name="Display only", exact=True).get_attribute("aria-checked") == "true"
    assert device.get_by_role("radio", name="A profile", exact=True).get_attribute("aria-checked") == "true"
    assert not device.get_by_role("checkbox", name="Show agent commands").is_checked()
    page.keyboard.press("Escape")
    assert page.request.put(f"{base}/api/admin/settings", data={"clients": []}).ok
    page.get_by_role("tab", name="Devices", exact=True).click()
    panel.get_by_role("button", name="Settings for Kitchen Panel", exact=True).click()
    for choice, access in (("Display only", "view"), ("Display and control", "control")):
        ip_settings.get_by_role("radio", name=choice, exact=True).click()
        ip_settings.get_by_role("button", name="Save", exact=True).click()
        ip_settings.wait_for(state="hidden")
        assert page.request.get(f"{base}/api/manifest", headers=PHONE_HEADERS).json()["access"] == access
        if access == "view":
            panel.get_by_role("button", name="Manage Kitchen Panel").click()
    assert page.request.get(f"{base}/api/admin/settings").json()["settings"]["clients"] == []

    page.get_by_role("tab", name="Companion Apps", exact=True).click()
    panel.get_by_role("button", name="Manage Kitchen Panel").click()
    assert device.get_by_role("radio", name="Display and control", exact=True).get_attribute("aria-checked") == "true"
    device.get_by_role("button", name="Forget device", exact=True).click()
    device.get_by_role("button", name="Forget device", exact=True).click()
    panel.get_by_text("No Android devices paired yet.", exact=True).wait_for()
    print("Companion Apps: pairing, telemetry, preferences, device actions, diagnostics, synchronized screen rights and device search passed")
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(f"{base}/?companion=1")
    launcher = page.get_by_role("link", name="Companion settings")
    launcher.wait_for()
    assert launcher.get_attribute("href") == "/_companion/settings"
    assert not page.locator("nav.rail a[href='/edit']").count()
    page.goto(f"{base}/")
    page.locator("nav.rail").wait_for()
    assert not page.locator("a[href='/_companion/settings']").count()
    assert not errors, errors
    print("Companion Apps: QR image, modal dismissal, dedicated setup choices and Android-only settings link passed")


def usb_guide(page, base):
    page.set_default_timeout(9_000)
    errors, phone = [], {"tool": False, "devices": [], "active": None}
    page.on("pageerror", lambda e: errors.append(str(e)))

    sent = []

    def feedback(route):
        if route.request.method == "POST":
            sent.append(route.request.post_data_json)
        route.fulfill(json={"ok": True, "tickets": [], "unread": 0})

    page.route("**/api/admin/feedback", feedback)

    def adb(route):
        if route.request.method == "GET":
            return route.fulfill(json={"adb": phone["tool"], "os": "win32", "active": phone["active"], "install": None,
                                       "failures": {"reverse": "exit 1 | adb: error: closed"} if phone.get("fail") else {}})
        body = route.request.post_data_json
        if body["action"] == "open" and phone.get("fail"):
            return route.fulfill(status=422, json={"error": "command"})
        if body["action"] == "open":
            phone["active"] = body["serial"]
            return route.fulfill(json={"ok": True})
        return route.fulfill(json={"devices": phone["devices"]})

    page.route("**/api/admin/android", adb)
    page.goto(f"{base}/setup")
    page.locator(".su-skipall").click()
    page.locator(".su-devices .su-key").first.click()
    page.locator(".ways button").first.wait_for()
    assert page.locator(".ways button strong").all_inner_texts() == ["With the app", "In the browser", "Direct connection", "With a USB cable", "Old device"]
    assert page.locator(".ways button").first.get_attribute("aria-pressed") == "true", "Android starts with the app"
    page.get_by_role("button", name="With a USB cable").click()
    now = page.locator(".path-step.now")
    now.get_by_text("Get this PC ready").wait_for()
    assert "winget install" in now.get_by_role("textbox").input_value()
    device = {"serial": "ABC123", "state": "unauthorized", "model": "Pixel 7", "wireless": False, "installed": True}
    phone["tool"] = True
    now.get_by_text("Turn on USB debugging on the device").wait_for()
    phone["devices"] = [device]
    now.get_by_text("Pixel 7", exact=True).wait_for()
    phone["devices"] = [{**device, "state": "device"}]
    phone["fail"] = True
    now.get_by_role("button", name="Open DashHub", exact=True).click()
    report = now.locator(".report")
    report.get_by_text("adb reverse: exit 1 | adb: error: closed", exact=False).wait_for()
    assert "ABC123" not in report.inner_text()
    report.get_by_role("button", name="Send to the developer").click()
    now.get_by_text("Sent, thank you.", exact=False).wait_for()
    assert "ADB open, command" in sent[0]["text"] and "Device: Pixel 7, device, USB" in sent[0]["text"]
    phone["fail"] = False
    now.get_by_role("button", name="Open DashHub", exact=True).click()
    page.get_by_text("DashHub is open on Pixel 7.", exact=True).wait_for()
    assert page.locator(".path-step.done").count() == 4
    page.get_by_role("button", name="With the app").click()
    with page.expect_response("**/api/admin/companion/pair") as made:
        page.get_by_role("button", name="Yes, it").click()
    page.get_by_role("img", name="One-time QR code for DashHub Companion").wait_for()
    ticket = parse_qs(urlsplit(made.value.json()["url"]).query)["companion_pair"][0]
    paired = android(base, "/api/companion/pair", {"ticket": ticket, "name": "Desk Phone", "model": "Android test client"})
    page.get_by_text("Desk Phone is ready. Its taps work on this PC.", exact=True).wait_for()
    rights = page.get_by_role("group", name="Choose what it can do").get_by_role("button")
    assert [b.get_attribute("aria-pressed") for b in rights.all()] == ["true", "false"], "a new phone controls the PC from the start"
    rights.nth(1).click()
    page.get_by_text("Desk Phone is ready. It shows your pages, and taps do nothing.", exact=True).wait_for()
    assert page.request.delete(f"{base}/api/admin/companion/{paired['id']}").ok
    assert not errors, errors
    print("Setup: the USB guide follows the tool, the phone and the cable, and the app pairs in the page")


def direct_connection(page, base):
    """No real hotspot nor radio: the PC's answers are played back."""
    errors, asked = [], []
    page.set_default_timeout(9_000)
    page.on("pageerror", lambda e: errors.append(str(e)))
    hotspot = {"on": False, "why": "", "keep": False, "port": 47615, "os": "win32", "ssid": "DESK 1234", "password": "pass-1234", "via": "Ethernet", "clients": 0, "ip": ""}
    now = {"hotspot": hotspot, "bluetooth": {"on": False, "wanted": False, "why": "", "linked": []}}

    def direct(route):
        if route.request.method == "GET":
            return route.fulfill(json=now)
        body = route.request.post_data_json
        asked.append(body)
        if body.get("hotspot"):
            if len(asked) == 1:
                return route.fulfill(status=409, json={**now, "error": "no_network"})
            hotspot.update(on=True, ip="192.168.137.1", clients=1)
        now["bluetooth"]["on"] = bool(body.get("bluetooth"))
        route.fulfill(json=now)

    page.route("**/api/admin/direct", direct)
    codes = []

    def code(route):
        codes.append(1)
        if len(codes) == 2:
            return route.fulfill(status=409, json={"error": "bluetooth"})
        route.fulfill(json={"url": "http://192.168.1.5/?companion_pair=x&bt=AABBCC001122", "left": 2 if len(codes) == 1 else 100})

    page.route("**/api/admin/companion/pair?*", code)
    page.goto(f"{base}/setup")
    page.locator(".su-skipall").click()
    page.locator(".su-devices .su-key").first.click()
    page.get_by_role("button", name="Direct connection").click()
    page.get_by_role("heading", name="This turns your PC into a Wi-Fi hotspot").wait_for()
    page.get_by_text("A new Wi-Fi network named DESK 1234 appears", exact=False).wait_for()
    assert not asked, "nothing is turned on before the owner says so"
    page.get_by_role("button", name="Turn on the hotspot").click()
    page.get_by_role("alert").get_by_text("only makes a hotspot when this PC is connected", exact=False).wait_for()
    page.get_by_role("button", name="Try again").click()
    page.get_by_text("The hotspot is on", exact=True).wait_for()
    assert page.get_by_role("textbox", name="Password").input_value() == "pass-1234"
    assert page.get_by_role("textbox", name="Address to open").input_value() == "http://192.168.137.1:47615/"
    page.get_by_text("open http://192.168.137.1:47615/old-tablet", exact=False).wait_for()
    page.get_by_role("group", name="How to connect them directly").get_by_role("button", name="Bluetooth").click()
    page.get_by_role("button", name="Turn on the Bluetooth connection").click()
    page.get_by_text("remove the phone", exact=False).wait_for()
    with page.expect_request("**/api/admin/companion/pair?way=bluetooth"):
        page.get_by_role("button", name="Yes, it").click()
    page.get_by_role("alert").get_by_text("DashHub will try again in a moment", exact=False).wait_for()
    page.get_by_text("New code in 1:", exact=False).wait_for()
    assert len(codes) == 3, "a code that ends, or that cannot be made, is replaced with nobody asking"
    assert asked == [{"hotspot": True}, {"hotspot": True}, {"bluetooth": True}] and not errors, (asked, errors)
    print("Setup: the direct connection says what it does, then guides through the hotspot and Bluetooth")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--chromium")
    parser.add_argument("--capture", type=Path)
    args = parser.parse_args()
    if args.capture:
        args.capture.mkdir(parents=True, exist_ok=True)
    port = free_port()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
        server = start(Path(temp), port, companion_lan=True)
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(executable_path=args.chromium)
                try:
                    page = browser.new_page(viewport={"width": 1380, "height": 900}, reduced_motion="reduce")
                    usb_guide(browser.new_page(viewport={"width": 1380, "height": 900}, reduced_motion="reduce"), f"http://127.0.0.1:{port}")
                    direct_connection(browser.new_page(viewport={"width": 1380, "height": 900}, reduced_motion="reduce"), f"http://127.0.0.1:{port}")
                    smoke(page, f"http://127.0.0.1:{port}", capture=args.capture)
                finally:
                    browser.close()
        finally:
            server.terminate()
            server.wait(timeout=10)


if __name__ == "__main__":
    main()
