"""The steps of the first start. Run by test_widget_setup.py."""
import json
import re
from pathlib import Path

from playwright.sync_api import expect


def check_rail(page, directory):
    names = lambda: [p["name"] for p in json.loads((Path(directory) / "deck.json").read_text(encoding="utf-8"))["pages"]]
    before = names()
    keys = page.locator(".hub > .rail .rail-btn")
    first, third = (keys.nth(i).bounding_box() for i in (0, 2))
    page.mouse.move(first["x"] + first["width"] / 2, first["y"] + first["height"] / 2)
    page.mouse.down()
    page.mouse.move(third["x"] + third["width"] / 2 + 4, third["y"] + third["height"] / 2 + 4, steps=6)
    page.wait_for_timeout(200)
    page.mouse.up()
    wanted = [*before[1:3], before[0], *before[3:]]
    for _ in range(30):
        if names() == wanted:
            break
        page.wait_for_timeout(200)
    assert names() == wanted, names()


def open_profile(page, name):
    """The profiles that suit this PC come first, the others are folded."""
    tile, more = page.locator(f".su-pick[aria-label='{name}']"), page.locator(".su-more-apps > summary")
    more.wait_for()
    if not tile.count():
        more.click()
    tile.wait_for()
    return tile


def check_ai_pages(page, base, directory):
    page.goto(f"{base}/setup?step=apps")
    page.get_by_role("button", name="Continue", exact=True).click()
    open_profile(page, "Streamer").click()
    page.get_by_role("button", name="Continue", exact=True).click()
    page.get_by_role("button", name="Replace my pages", exact=True).click()
    expect(page.get_by_role("heading", name="Want to add more pages?", exact=True)).to_be_visible()
    page.locator(".su-stepbtn").filter(has_text="Profiles").click()
    page.get_by_role("button", name="Let your AI build it").click()
    clock = {"id": "w1", "type": "clock", "x": 0, "y": 0, "w": 6, "h": 4}
    made = {"format": "dashhub.profile", "version": 1, "profile": {"name": "From my AI", "icon": "star", "trigger": "manual"},
            "pages": [{"id": "p1", "name": "Made by my AI", "icon": "star", "cols": 16, "rows": 10, "widgets": [clock]}], "sequences": []}
    page.get_by_role("textbox", name="Paste its answer here").fill(f"```json\n{json.dumps(made)}\n```")
    page.get_by_role("button", name="See what it made").click()
    page.locator(".import-foot .primary").click()
    expect(page.get_by_role("button", name="Keep my pages", exact=True)).to_have_attribute("aria-pressed", "true")
    open_profile(page, "Gamer").click()
    page.get_by_role("button", name="Continue", exact=True).click()
    expect(page.get_by_role("button", name="Replace my pages", exact=True)).to_be_visible()
    page.get_by_role("button", name="Cancel", exact=True).click()
    assert "Made by my AI" in [p["name"] for p in json.loads((Path(directory) / "deck.json").read_text(encoding="utf-8"))["pages"]]


def past_settings(page):
    """The step of the extensions only shows when one of them needs something."""
    heading = page.locator(".su-step h1")
    expect(heading).to_have_text(re.compile("Set up your extensions|Connect your screen"))
    if heading.text_content() == "Set up your extensions":
        page.get_by_role("button", name="Continue", exact=True).click()
    expect(page.get_by_role("heading", name="Connect your screen", exact=True)).to_be_visible()


def check_changed_mind(page, base):
    enabled = lambda: {p["id"] for p in page.request.get(f"{base}/api/manifest").json()["plugins"] if p["enabled"]}
    listed = page.request.get(f"{base}/api/admin/catalogue").json()
    pages = next(p for p in listed["profiles"] if p["id"] == "streamer")["pages"]
    page.goto(f"{base}/setup?step=apps")
    page.get_by_role("button", name="Continue", exact=True).click()
    streamer = open_profile(page, "Streamer")
    page.wait_for_load_state("networkidle")
    before = enabled()
    needs = {n["id"] for t in listed["templates"] if t["id"] in pages for n in t["needs"]} - before
    assert needs, "the profile turns something on"

    def settles(wanted):
        for _ in range(40):
            if enabled() == wanted:
                break
            page.wait_for_timeout(200)
        page.wait_for_timeout(600)
        assert enabled() == wanted, enabled() ^ wanted

    for clicks, wanted in ((4, before), (5, before | needs)):
        for _ in range(clicks):
            streamer.click()
            page.wait_for_timeout(40)
        settles(wanted)
    page.locator(".su-stepbtn").filter(has_text="Pages").click()
    page.get_by_role("button", name="Replace my pages", exact=True).click()
    more = page.get_by_role("heading", name="Want to add more pages?", exact=True)
    expect(more).to_be_visible()
    back = page.locator(".su-stepbtn").filter(has_text="Profiles")
    back.click()
    page.get_by_role("button", name="Keep my pages", exact=True).click()
    settles(before | needs)
    page.get_by_role("button", name="Continue", exact=True).click()
    past_settings(page)
    back.click()
    open_profile(page, "Everyday").click()
    page.get_by_role("button", name="Skip", exact=True).click()
    expect(more).to_be_visible()
    settles(before | needs)
    back.click()
    expect(page.locator(".su-picked")).to_contain_text("Streamer profile")


def check_minimal(page, base, directory):
    read = lambda name="deck.json": json.loads((Path(directory) / name).read_text(encoding="utf-8"))
    button = lambda name: page.get_by_role("button", name=name, exact=True)
    step = lambda name: page.locator(".su-stepbtn").filter(has_text=name).click()
    style = lambda name: page.locator(".su-styles .su-key", has_text=name).click()
    connect = page.get_by_role("heading", name="Connect your phone or tablet", exact=True)
    mine = {**read(), "theme": {"accent": "#3f8fb0", "bar": "show", "dots": False}, "automations": []}
    assert page.request.put(f"{base}/api/admin/deck", data={**mine, "rev": None}).ok
    mine = read()

    def starts():
        button("Get started").click()
        expect(page.locator(".su-stepbtn[aria-current=step]")).to_contain_text("Where")
        expect(page.locator(".su-devices .su-key.on")).to_contain_text("Android phone or tablet")
        expect(page.locator(".su-places")).to_have_count(0)
        button("Continue").click()

    def reaches_the_end():
        for name in ("Theme", "Apps"):
            expect(page.locator(".su-stepbtn[aria-current=step]")).to_contain_text(name)
            if name == "Apps":
                expect(page.locator(".su-app").first).to_be_visible()
                expect(page.get_by_text("Looking for apps and local devices")).to_have_count(0)
            button("Continue").click()

    page.goto(f"{base}/setup")
    starts()
    style("Minimal")
    button("Continue").click()
    reaches_the_end()
    button("Cancel").click()
    page.wait_for_timeout(800)
    parts = lambda deck: {k: v for k, v in deck.items() if k not in ("theme", "rev")}
    assert parts(read()) == parts(mine), "no page nor automation of the owner changes before they say yes"
    button("Continue").click()
    button("Replace my pages").click()
    expect(connect).to_be_visible()
    made = read()
    assert made["theme"]["look"]["id"] == "minimal" and made["automations"] and made["pages"] != mine["pages"]
    assert read("deck.backup.json")["pages"] == mine["pages"]
    step("Style")
    style("Complete")
    page.wait_for_timeout(1000)
    assert {k: v for k, v in read()["theme"].items() if k != "previous"} == mine["theme"], "the theme of before comes back whole"
    style("Minimal")
    page.locator(".su-autos .switch").click()
    button("Continue").click()
    reaches_the_end()
    expect(connect).to_be_visible()
    assert read()["theme"]["look"]["id"] == "minimal" and not read()["automations"], "an automation of the setup goes when it is turned off"
    assert read("deck.backup.json")["pages"] == mine["pages"], "a second build keeps the owner's copy"

    found = {pid: {"detected": pid != "epic", "suggested": wanted, "configured": True, "app": None}
             for pid, wanted in (("github", True), ("obs", None), ("epic", False))}
    enabled = lambda: {p["id"] for p in page.request.get(f"{base}/api/manifest").json()["plugins"] if p["enabled"]}
    page.route("**/api/admin/setup/apps", lambda route: route.fulfill(json=found))
    turn = lambda pid, on: page.request.put(f"{base}/api/admin/plugin/{pid}", data={"enabled": on})
    for pid, on in (("github", False), ("obs", True), ("epic", True)):
        assert turn(pid, on).ok
    # Run again, reloaded halfway with its pages made, then new on an empty deck.
    for onboarded, new in ((True, False), (False, False), (False, True)):
        assert page.request.put(f"{base}/api/admin/settings", data={"onboarded": onboarded}).ok
        if new:
            empty = {"id": "blank", "name": "Page", "icon": "grid", "cols": 16, "rows": 10, "widgets": []}
            assert page.request.put(f"{base}/api/admin/deck", data={**read(), "pages": [empty], "profiles": [], "automations": [], "rev": None}).ok
        page.goto(f"{base}/setup")
        starts()
        expect(page.locator(".su-styles .su-key.on")).to_have_count(int(new))
        if new:
            expect(page.locator(".su-styles .su-key.on")).to_contain_text("Complete")
        style("Minimal")
        button("Continue").click()
        reaches_the_end()
        if not new:
            button("Replace my pages").click()
        expect(connect).to_be_visible()
        now = enabled()
        assert "github" in now, "what the PC has is turned on"
        assert ("epic" in now) == (not new) and "obs" in now, "only a new setup turns a launcher off, and OBS is left alone"
        turn("github", False)
    page.unroute("**/api/admin/setup/apps")
    assert page.request.put(f"{base}/api/admin/settings", data={"onboarded": True}).ok
