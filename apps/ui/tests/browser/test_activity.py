import argparse
import asyncio
import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from playwright.sync_api import sync_playwright
from harness import ROOT, VERSION, free_port

SCREEN = "127.0.0.2"
FAILED = json.loads((ROOT / "plugins" / "activity" / "locales" / "en.json").read_text("utf-8"))["activity.operation_failed"]


def seed(data):
    sys.path.insert(0, str(ROOT / "apps" / "server"))
    sys.path.insert(0, str(ROOT / "plugins"))
    from activity.store import ActivityStore, Session
    from dashhub.core.storage import Storage

    async def write():
        storage = Storage(data / "storage" / "activity.db", None)
        store = ActivityStore(storage)
        now = time.time()
        local_today = dt.datetime.fromtimestamp(now).replace(hour=0, minute=0, second=0, microsecond=0)
        step = min(1.0, (now - local_today.timestamp()) / 300)
        await store.start()
        await store.record([
            Session("coding", now - 8500, now - 6400, app="Visual Studio Code", category="development", project="sample-site",
                    language="Python", editor="Visual Studio Code", branch="main"),
            Session("gaming", now - 6000, now - 3300, app="Minecraft", category="gaming", game="Minecraft"),
            Session("study", now - 3000, now - 1500, app="Firefox", category="studies"),
            Session("agent", now - 7900, now - 6500, agent="Codex", project="sample-site", kind="agent", edits=3, tasks=1),
            Session("day-coding", now - 265 * step, now - 235 * step, app="Visual Studio Code", category="development", project="sample-site",
                    language="Python", editor="Visual Studio Code", branch="main"),
            Session("day-study", now - 230 * step, now - 135 * step, app="Firefox", category="studies"),
            Session("day-gaming", now - 130 * step, now - 60 * step, app="Minecraft", category="gaming", game="Minecraft"),
            *(Session(f"older-{day}", now - day * 86400 - 4320, now - day * 86400 - 3000 + (day % 9) * 320,
                       app="Zed", category="development", project="sample-cli", language="Rust", editor="Zed")
              for day in range(1, 150, 2) if day % 7 not in (0, 6)),
            *(Session(f"game-{day}", now - day * 86400 - 5400, now - day * 86400 - 1800,
                       app="Portal 2", game="Portal 2", category="gaming") for day in range(1, 5)),
        ])
        await storage.close()

    with ThreadPoolExecutor(1) as pool:
        pool.submit(lambda: asyncio.run(write())).result()


def _screen(base, path):
    from http.client import HTTPConnection
    from urllib.parse import urlsplit

    url = urlsplit(base)
    conn = HTTPConnection(url.hostname, url.port, timeout=5, source_address=(SCREEN, 0))
    conn.request("GET", path, headers={"Accept": "text/event-stream"})
    return conn, conn.getresponse()


def as_screen(base, path):
    conn, response = _screen(base, path)
    try:
        return response.status, response.read().decode()
    finally:
        conn.close()


def screen_deck(base):
    conn, response = _screen(base, "/api/events")
    try:
        assert response.status == 200
        for _ in range(20):
            if response.readline().startswith(b"event: deck"):
                return json.loads(response.readline().decode().removeprefix("data: "))
        raise AssertionError("The screen never received its deck.")
    finally:
        conn.close()


def test_browser(browser, base, data, capture):
    page = browser.new_page(viewport={"width": 1366, "height": 850}, reduced_motion="reduce")
    page.set_default_timeout(8_000)
    errors = []
    calls = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda r: calls.append(r.url) if "/p/activity/metrics?" in r.url else None)
    page.goto(f"{base}/edit")
    page.get_by_role("button", name="Extensions", exact=True).click()
    page.locator(".ext-row:has(.ext-name:text-is('Activity'))").click()
    assert not (data / "storage" / "activity.db").exists(), "opt-in extension opened its database before activation"
    page.get_by_role("checkbox", name="Turn on Activity", exact=True).press("Space")
    page.get_by_role("region", name="Your activity").wait_for()
    page.get_by_text("To start, add a widget from the library", exact=False).wait_for()
    settings = page.locator(".ext-detail .fields").first
    assert settings.locator(":scope > .field").count() == 3, "only sharing, the daily goal and what not to count stay visible"
    assert (data / "storage" / "activity.db").exists()
    seed(data)
    detail = page.get_by_role("region", name="Your activity")
    detail.get_by_role("button", name="Period").click()
    detail.get_by_role("option", name="This week").click()
    detail.get_by_text("Minecraft", exact=True).wait_for()
    if capture:
        detail.screenshot(path=capture / "activity-details.png")
    assert page.request.get(f"{base}/p/activity/metrics?period=day&game=Minecraft").json()["gaming"] > 0
    apps = page.request.get(f"{base}/p/activity/labels?dimension=app").json()
    assert apps[0]["value"] == "" and {"Minecraft", "Firefox", "Zed"} <= {o["value"] for o in apps}, apps
    categories = page.request.get(f"{base}/p/activity/labels?dimension=category").json()
    assert {"value": "gaming", "label": "Gaming"} in categories, categories
    assert as_screen(base, "/p/activity/labels?dimension=app")[0] == 403
    csv = page.request.get(f"{base}/p/activity/export?format=csv")
    assert csv.ok and "Minecraft" in csv.text() and "attachment" in csv.headers["content-disposition"]

    page.keyboard.press("Escape")
    assert not page.get_by_role("button", name="Activity · Developer", exact=True).count()
    page.locator(".lib-cats").get_by_role("button", name="Activity", exact=True).click()
    assert page.locator(".lib-items .lib-row").count() == 12, "one Activity tab with a short list"
    page.get_by_role("button", name="Coding Time", exact=False).first.hover()
    page.get_by_text("Example data", exact=True).first.wait_for()
    page.get_by_role("button", name="Profiles", exact=True).click()
    page.get_by_role("button", name="New profile from the catalogue", exact=True).first.click()
    catalogue = page.locator(".prof-catalogue")
    search = catalogue.get_by_role("searchbox", name="Search the catalogue")
    catalogue.get_by_role("button", name="Pages", exact=False).first.click()
    reports = ("Screen time", "Coding time", "Gaming time")
    for title in reports:
        search.fill(title)
        catalogue.get_by_role("checkbox", name=f"Select {title}", exact=True).click()
    catalogue.get_by_role("status").filter(has_text="Screen time, Coding time, Gaming time").wait_for()
    catalogue.get_by_role("button", name="Create a profile", exact=True).click()
    page.wait_for_function("""() => window.DashHub.deck.value.profiles.some((p) => p.trigger === 'manual' && p.pages.length === 3)""")
    page.keyboard.press("Escape")
    deck = page.evaluate("window.DashHub.deck.value")
    made = [p for p in deck["pages"] if p["name"] in reports]
    assert [p["name"] for p in made] == list(reports) and all(p["requires"] == "activity" and len(p["widgets"]) == 6 for p in made)
    deck.pop("rev", None)
    deck["profiles"] = []
    deck.pop("defaultProfile", None)
    deck["idle"]["seconds"] = 0
    assert page.request.put(f"{base}/api/admin/deck", data=deck).ok
    page.goto(f"{base}/")
    page.set_viewport_size({"width": 1024, "height": 600})
    page.get_by_role("button", name="Screen time", exact=True).click()
    general = page.get_by_role("region", name="Screen time")
    general.locator(".activity-timeline").wait_for()
    assert general.locator(".tile").count() == 6 and general.get_by_text("Example data").count() == 0
    assert general.get_by_text("Visual Studio Code").count() >= 1
    general.get_by_text("Loading activity…", exact=True).wait_for(state="hidden")
    if capture:
        page.screenshot(path=capture / "activity-general-1024-dark.png", animations="disabled")
    page.get_by_role("button", name="Coding time", exact=True).click()
    developer = page.get_by_role("region", name="Coding time")
    developer.locator(".heat").wait_for()
    assert developer.locator(".heat-cell").count() == 371
    developer.get_by_text("Loading activity…", exact=True).first.wait_for(state="hidden")
    if capture:
        page.screenshot(path=capture / "activity-developer-1024-dark.png", animations="disabled")
    deck["theme"]["mode"] = "light"
    assert page.request.put(f"{base}/api/admin/deck", data=deck).ok
    page.set_viewport_size({"width": 1280, "height": 800})
    page.get_by_role("button", name="Gaming time", exact=True).click()
    gaming = page.get_by_role("region", name="Gaming time")
    gaming.locator(".ranks").wait_for()
    assert gaming.get_by_text("Minecraft", exact=True).count() >= 1
    assert page.evaluate("getComputedStyle(document.documentElement).colorScheme") == "light"
    gaming.get_by_text("Loading activity…", exact=True).first.wait_for(state="hidden")
    if capture:
        page.screenshot(path=capture / "activity-gaming-1280-light.png", animations="disabled")
    page.set_viewport_size({"width": 390, "height": 844})
    active_tiles = gaming.locator(".tile")
    assert active_tiles.count() == 6 and all(w["width"] > 0 for w in [tile.bounding_box() for tile in active_tiles.all()])
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    if capture:
        page.screenshot(path=capture / "activity-gaming-phone-light.png", animations="disabled")
    page.set_viewport_size({"width": 1280, "height": 800})

    activity = page.request.get(f"{base}/api/manifest").json()
    catalog = next(p for p in activity["plugins"] if p["id"] == "activity")["presets"]
    assert len(catalog) == 55 and sum(not p.get("hidden") for p in catalog) == 9
    every = []
    col, y, tallest = 0, 0, 0
    for i, preset in enumerate(catalog):
        w = {**preset["widget"], "id": f"report{i}"}
        if col + w["w"] > 32:
            col, y, tallest = 0, y + tallest, 0
        w.update(x=col, y=y)
        col += w["w"]
        tallest = max(tallest, w["h"])
        every.append(w)
    for w in every:
        if w["report"] in ("app_time", "category_time", "project_time", "language_time", "game_time"):
            w.update({**{"app_time": {"app": "Firefox"}, "category_time": {"category": "gaming"},
                        "project_time": {"project": "sample-site"}, "language_time": {"language": "Python"},
                        "game_time": {"game": "Minecraft"}}[w["report"]]})
    deck["pages"] = [{"id": "every", "name": "All reports", "icon": "chart", "cols": 16,
                      "rows": (y + tallest + 1) // 2, "widgets": every}]
    no_error = page.request.put(f"{base}/api/admin/deck", data=deck)
    assert no_error.ok, no_error.text()
    status, body = as_screen(base, "/p/activity/metrics?period=week&limit=5")
    assert status == 200 and "Minecraft" in body and '"current"' in body, (status, body[:200])
    assert as_screen(base, "/p/activity/export")[0] == 403
    shared = next(w for p in screen_deck(base)["pages"] for w in p["widgets"] if w.get("report") == "app_time")
    assert shared.get("app") == "Firefox" and not shared.get("activityPrivate"), shared
    page.wait_for_timeout(400)
    calls.clear()
    page.goto(f"{base}/")
    page.wait_for_function("document.querySelectorAll('.activity-box').length === 55")
    page.wait_for_function("!document.querySelector('.activity-loading')")
    # A slow runner can retry or refresh a query while 55 tiles load: sharing means few distinct queries.
    active_calls = len(set(calls))
    assert active_calls <= 9, f"{active_calls} distinct requests for 55 widgets didn't share queries"
    assert not page.locator(".missing").count() and not errors, errors
    choices = page.request.get(f"{base}/p/activity/exclusions").json()
    assert {"app:Minecraft", "project:sample-site", "kind:ai", "category:gaming", "agent:claude"} <= {c["value"] for c in choices}
    assert as_screen(base, "/p/activity/exclusions")[0] == 403
    page.set_viewport_size({"width": 1366, "height": 850})
    page.goto(f"{base}/edit")
    page.get_by_role("button", name="Extensions", exact=True).click()
    page.locator(".ext-row:has(.ext-name:text-is('Activity'))").click()
    detail = page.get_by_role("region", name="Your activity")
    chip = page.locator(".ext-detail .fields .chip.on", has_text="Firefox")
    detail.get_by_role("button", name="Don't count Firefox", exact=True).click()
    page.get_by_text("Firefox is no longer counted.", exact=True).wait_for()
    chip.wait_for()
    detail.get_by_role("button", name="Undo", exact=True).click()
    chip.wait_for(state="detached")
    detail.get_by_role("button", name="Don't count Firefox", exact=True).focus()
    page.keyboard.press("Enter")
    page.wait_for_function("document.activeElement.textContent === 'Undo'")
    # A second press by mistake, with the keyboard or the mouse, must not erase anything.
    erased = []
    page.on("request", lambda r: erased.append(r.url) if r.url.endswith("/p/activity/delete") else None)
    first = page.get_by_role("button", name="Erase its history too", exact=True)
    first.focus()
    page.keyboard.press("Enter")
    page.keyboard.press("Enter")
    first.wait_for()
    width = first.bounding_box()["width"]
    for x in (4, width / 2, width - 4):
        first.dblclick(position={"x": x, "y": 8})
        page.wait_for_timeout(150)
        cancel = detail.get_by_role("button", name="Cancel", exact=True)
        if cancel.count():
            cancel.click()
        first.wait_for()
    assert not erased, erased
    first.click()
    page.get_by_role("button", name="Erase", exact=True).click()
    detail.get_by_role("button", name="Don't count Firefox", exact=True).wait_for(state="detached")
    assert "Firefox" not in page.request.get(f"{base}/p/activity/export?format=csv").text()
    assert [e["value"] for e in json.loads((data / "plugins" / "activity.json").read_text())["exclude"]] == ["app:Firefox"]
    adder = page.locator(".ext-detail .fields .select-btn.adder").first
    adder.click()
    page.get_by_placeholder("Search or type", exact=False).fill("Work-*")
    page.keyboard.press("Enter")
    page.locator(".ext-detail .fields .chip.on", has_text="Work-*").wait_for()
    page.route("**/api/admin/run", lambda route: route.fulfill(json={"errors": ["no"]}))
    detail.get_by_role("button", name="Pause for an hour", exact=True).click()
    page.get_by_text(FAILED, exact=True).first.wait_for()
    page.unroute("**/api/admin/run")
    detail.get_by_role("button", name="Pause for an hour", exact=True).click()
    detail.get_by_role("button", name="Resume", exact=True).click()
    detail.get_by_text("Activity is being recorded.", exact=True).wait_for()
    assert page.request.post(f"{base}/p/activity/delete", data={"app": "Minecraft"}).ok
    assert page.request.get(f"{base}/p/activity/metrics?period=day&game=Minecraft").json()["gaming"] == 0
    page.set_viewport_size({"width": 1366, "height": 850})
    page.goto(f"{base}/edit")
    page.get_by_role("button", name="Extensions", exact=True).click()
    page.locator(".ext-row:has(.ext-name:text-is('Activity'))").click()
    page.get_by_text("Export or erase history", exact=True).click()
    page.get_by_role("button", name="Delete all history", exact=True).click()
    page.get_by_role("button", name="Confirm", exact=True).click()
    page.get_by_text("Activity history deleted.", exact=True).wait_for()
    assert page.request.get(f"{base}/p/activity/metrics?period=week").json()["gaming"] == 0
    # An extension that is off answers nothing: its lists wait until it is on.
    listed = []
    page.on("request", lambda r: listed.append(r.url) if r.url.endswith("/p/activity/exclusions") else None)
    assert page.request.put(f"{base}/api/admin/plugin/activity", data={"enabled": False}).ok
    page.goto(f"{base}/edit")
    page.get_by_role("button", name="Extensions", exact=True).click()
    page.locator(".ext-row:has(.ext-name:text-is('Activity'))").click()
    page.locator(".switch:has(input[aria-label='Turn on Activity'])").wait_for()
    page.wait_for_timeout(500)
    assert not listed, listed
    with page.expect_response("**/p/activity/exclusions") as answer:
        page.locator(".switch:has(input[aria-label='Turn on Activity'])").click()
    assert answer.value.ok
    assert not errors, errors
    print(f"Activity UI: one library tab with 12 items, 55 reports, three report pages from the catalogue, {active_calls} requests for 55 widgets, "
          "dark/light at 1024×600/1280×800, local activation, export and deletion with test sessions.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--capture", type=Path)
    parser.add_argument("--chromium")
    args = parser.parse_args()
    if args.capture:
        args.capture.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        data, port = Path(tmp), free_port()
        (data / "plugins").mkdir()
        (data / "plugins" / "activity.json").write_text(json.dumps({"daily_goal": 120, "weekly_goal": 600,
                                                                    "coding_goal": 45, "gaming_limit": 90}))
        (data / "settings.json").write_text(json.dumps({"port": port, "language": "en", "onboarded": True,
                                                         "autostart": False, "opted": ["agents"], "seen_version": VERSION,
                                                         "clients": [{"ip": SCREEN, "can": "control"}],
                                                         "disabled": ["weather", "network"]}))
        base = f"http://127.0.0.1:{port}"
        home = data / "home"
        home.mkdir()
        env = dict(os.environ, PYTHONPATH=str(ROOT / "apps" / "server"), DASHHUB_DATA=str(data),
                   HOME=str(home), USERPROFILE=str(home), CODEX_HOME=str(home / ".codex"),
                   XDG_DATA_HOME=str(home / "data"), XDG_CONFIG_HOME=str(home / "config"))
        with (data / "fixture-log.txt").open("w+", encoding="utf-8") as log:
            server = subprocess.Popen([sys.executable, "-m", "dashhub"], cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)
            try:
                from urllib.request import urlopen
                for _ in range(120):
                    try:
                        with urlopen(f"{base}/api/manifest", timeout=1):
                            break
                    except OSError:
                        if server.poll() is not None:
                            log.seek(0)
                            raise RuntimeError(log.read()) from None
                        time.sleep(.25)
                else:
                    raise RuntimeError("DashHub never started")
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(executable_path=args.chromium)
                    try:
                        test_browser(browser, base, data, args.capture)
                    finally:
                        browser.close()
            finally:
                server.terminate()
                server.wait(timeout=10)


if __name__ == "__main__":
    main()
