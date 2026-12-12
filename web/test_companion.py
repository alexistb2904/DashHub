"""Browser smoke test for Companion Apps with real server routes and a simulated Android client."""

import argparse
import json
import tempfile
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from urllib.request import ProxyHandler, Request, build_opener

from playwright.sync_api import sync_playwright
from test_ui import free_port, start


def android(url, path, body, token=""):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = Request(url + path, json.dumps(body).encode(), headers, method="POST")
    with build_opener(ProxyHandler({})).open(request, timeout=5) as response:
        return json.load(response)


def smoke(page, base, *, capture):
    page.set_default_timeout(9_000)
    errors, links = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("response", lambda r: links.append(r) if r.url.endswith("/api/admin/companion/pair") and r.request.method == "POST" else None)
    page.goto(f"{base}/edit")
    page.get_by_role("button", name="Settings", exact=True).click()
    page.get_by_role("tab", name="Companion Apps", exact=True).click()
    panel = page.get_by_role("tabpanel")
    panel.get_by_text("No Android devices paired yet.", exact=True).wait_for()
    assert panel.get_by_text("USB", exact=True).is_visible()
    assert panel.get_by_text("ADB over Wi-Fi", exact=True).is_visible()
    panel.get_by_role("button", name="Pair an Android device", exact=True).click()
    pairing = page.get_by_role("dialog", name="Pair an Android device")
    image = pairing.get_by_role("img", name="One-time QR code for DashHub Companion")
    image.wait_for()
    image.evaluate("el => el.decode()")
    assert links and "companion_pair" not in image.get_attribute("src")
    assert pairing.get_by_text("Expires in", exact=False).is_visible()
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
    panel.get_by_text("82% · Plugged in", exact=True).wait_for()
    assert panel.get_by_text("Wi-Fi · No Internet access", exact=True).is_visible()
    assert panel.get_by_text("Vibrate", exact=True).is_visible()
    assert panel.get_by_text("20%", exact=True).is_visible()
    if capture:
        page.screenshot(path=capture / "companion-settings.png")
    panel.get_by_role("button", name="Manage Kitchen Panel").click()
    device = page.get_by_role("dialog", name="Kitchen Panel")
    telemetry["batteryHealth"] = {"plugged": True, "actuallyCharging": False, "status": 4,
                                  "temperatureDeciC": 294, "voltageMv": 3900, "thermalLevel": 0}
    android(host, "/api/companion/sync", {"ack": 0, "state": telemetry}, pair["token"])
    device.get_by_text("Not charging", exact=True).wait_for()
    assert device.get_by_text("29.4°C", exact=False).is_visible() or device.get_by_text("29.4 °C", exact=False).is_visible()
    device.get_by_role("checkbox", name="Full screen").press("Space")
    device.get_by_role("spinbutton", name="Media volume").fill("57")
    device.get_by_role("button", name="Save", exact=True).click()
    device.get_by_text("Waiting for the device to confirm.", exact=True).wait_for()
    update = android(host, "/api/companion/sync", {"ack": 0, "state": telemetry}, pair["token"])
    assert update["settings"] == {"fullScreen": True, "mediaVolume": 57}
    android(host, "/api/companion/sync", {"ack": update["revision"], "state": {**telemetry, "mediaVolume": 57}}, pair["token"])
    device.get_by_text("Device received the settings.", exact=True).wait_for()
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
    device.get_by_role("button", name="Forget device", exact=True).click()
    device.get_by_role("button", name="Confirm", exact=True).click()
    panel.get_by_text("No Android devices paired yet.", exact=True).wait_for()
    print("Companion Apps: live endpoints and simulated Android client over loopback: pairing, telemetry, preferences, device actions, diagnostics and forget passed")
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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--chromium")
    parser.add_argument("--capture", type=Path)
    args = parser.parse_args()
    if args.capture:
        args.capture.mkdir(parents=True, exist_ok=True)
    port = free_port()
    with tempfile.TemporaryDirectory() as temp:
        # Test-only fixture: the production native endpoints still require a real private LAN peer.
        server = start(Path(temp), port, companion_loopback=True)
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(executable_path=args.chromium)
                try:
                    page = browser.new_page(viewport={"width": 1380, "height": 900}, reduced_motion="reduce")
                    smoke(page, f"http://127.0.0.1:{port}", capture=args.capture)
                finally:
                    browser.close()
        finally:
            server.terminate()
            server.wait(timeout=10)


if __name__ == "__main__":
    main()
