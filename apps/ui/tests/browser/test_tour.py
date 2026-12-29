# The tutorials, from the end of the setup to the last card. Needs apps/ui/dist (pnpm build) and Playwright.
# DASHHUB_TEST_BROWSER picks chromium (default), webkit or firefox. DASHHUB_TEST_SCREENSHOTS=<dir> saves pictures.
import json
import os
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from playwright.sync_api import TimeoutError as Late, expect, sync_playwright

from harness import free_port, start

SHOTS = os.environ.get("DASHHUB_TEST_SCREENSHOTS")
ENGINE = os.environ.get("DASHHUB_TEST_BROWSER", "chromium")
WIDE = {"viewport": {"width": 1680, "height": 940}, "color_scheme": "dark"}
NARROW = {"viewport": {"width": 1100, "height": 720}, "color_scheme": "light"}
CHAPTERS = ["start", "buttons", "profiles", "look", "extensions", "automations", "macros", "sequences", "apis"]
PICKER = "dialog.modal .pal-item"


def shot(page, name):
    if SHOTS:
        page.wait_for_timeout(300)
        page.screenshot(path=str(Path(SHOTS) / f"tour-{name}.png"))


def centre(locator):
    box = locator.bounding_box()
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


def drag(page, start_at, end_at):
    page.mouse.move(*start_at)
    page.mouse.down()
    page.mouse.move((start_at[0] + end_at[0]) / 2, (start_at[1] + end_at[1]) / 2, steps=4)
    page.mouse.move(*end_at, steps=4)
    page.mouse.up()


def spot(page, x, y):
    frame = page.locator(".hub-frame").bounding_box()
    return frame["x"] + frame["width"] * x, frame["y"] + frame["height"] * y


def title(page, text):
    # A finished step moves on by itself: nothing here ever presses Continue after a task.
    expect(page.locator("#tour-title")).to_have_text(text, timeout=9000)
    # The card slides to its place, over what the step asks to click.
    page.wait_for_timeout(650)


def deck_of(page, base):
    page.goto(f"{base}/")
    page.wait_for_function("() => !!window.DashHub?.deck.value")
    return page.evaluate("JSON.stringify(window.DashHub.deck.value.pages)")


def tool(page, n, name):
    button = page.locator(".ed-tools > .btn").nth(n)
    if button.is_visible():
        button.click()
    else:
        page.locator(".ed-more").click()
        page.get_by_role("menuitem", name=name).click()


def pick_action(page, foot):
    page.locator(f"{foot} .acts-foot .btn.dashed").click()
    page.locator(PICKER).first.click()


def move_corner(page):
    box = page.locator(".ed-tile.sel").bounding_box()
    corner = (box["x"] + box["width"] - 3, box["y"] + box["height"] - 3)
    drag(page, corner, (corner[0] - 60, corner[1] + 60))


def add_app(page):
    page.locator(".prof-trigger").nth(1).click()
    page.locator(".prof-when .prof-sub").first.locator("button, input").first.click()
    field = page.locator("dialog.modal input.search")
    field.fill("tutorial.exe")
    field.press("Enter")


def pick_saver(page):
    page.locator("#set-saver button").first.click()
    page.locator(".select-pop:visible .select-opt").nth(1).click()


def press_shortcut(page):
    page.locator(".keys-record").click()
    page.locator(".keys.listening").wait_for()
    for key in ("a", "e"):
        page.keyboard.down(key)
    for key in ("a", "e"):
        page.keyboard.up(key)


def record(page):
    page.locator(".acts-record").click()
    page.locator(".rec .btn.primary").click()
    page.locator(".rec ol.rec-steps").wait_for(timeout=15000)
    page.locator("button.rec-wait").first.click()
    page.locator(".rec-wait input").fill("1.5")
    page.locator(".rec-wait input").press("Enter")
    expect(page.locator("button.rec-wait").first).to_have_text("1.5 s")
    page.locator(".rec .btn.primary").click()


STEPS = {
    "start": [
        ("Put a clock on the page", lambda p: drag(p, centre(p.locator(".lib-add[data-item='clock']")), spot(p, 0.6, 0.35))),
        ("Move it", lambda p: drag(p, centre(p.locator(".ed-tile.sel")), spot(p, 0.75, 0.6))),
        ("Resize it", move_corner),
        ("Change how it looks", lambda p: p.locator(".ed-right .variant").nth(1).click()),
        ("Changed your mind?", lambda p: p.locator(".ed-top > .mini").first.click()),
        ("Give a button something to do", lambda p: p.locator("[data-widget='tour-music']").click()),
        ("Add a page", lambda p: (p.locator(".ed-new-page").click(), p.get_by_role("menuitem", name="Blank page").click())),
        ("The bar that switches pages", lambda p: tool(p, 0, "Profiles")),
        ("Hide the bar", lambda p: p.locator(".prof-nav .look-opt").nth(1).click()),
        ("Can't find something?", lambda p: p.keyboard.press("ControlOrMeta+k")),
        ("See it on a screen", lambda p: p.get_by_role("button", name="Continue").click()),
    ],
    "buttons": [
        ("Give it an action", lambda p: pick_action(p, ".ed-right")),
        ("Add a second one", lambda p: pick_action(p, ".ed-right")),
        ("One button, three gestures", lambda p: p.get_by_role("tab", name="Long press").click()),
        ("Let its look change", lambda p: p.get_by_role("button", name="Add a state").click()),
    ],
    "profiles": [
        ("Create a profile", lambda p: p.locator(".prof .auto-side > .btn.dashed").click()),
        ("Choose its pages", lambda p: p.locator(".prof-shot.off").last.click()),
        ("Let it open by itself", add_app),
    ],
    "look": [
        ("Change the theme", lambda p: p.locator(".ed-theme").click()),
        ("Pick one", lambda p: (p.locator(".look-pop .look-opt").nth(1).click(), p.get_by_role("button", name="Keep mine").click())),
        ("When nobody touches the screen", pick_saver),
    ],
    "extensions": [
        ("Open the extensions", lambda p: tool(p, 2, "Extensions")),
        ("Choose an extension", lambda p: p.locator(".ext-row[data-ids~=weather]").click()),
        ("Turn it on", lambda p: p.locator(".ext-head .switch").first.click()),
        ("Get more of them", lambda p: p.locator("#ext-tab-store").click()),
        ("Use it on a page", lambda p: drag(p, centre(p.locator(".lib-items .lib-add").first), spot(p, 0.6, 0.35))),
    ],
    "automations": [
        ("Open the automations", lambda p: tool(p, 1, "Automations")),
        ("Pick what starts it", lambda p: p.locator(".kind[data-card=time]").click()),
        ("Choose the days", lambda p: p.locator(".trigger .chip.day").last.click()),
        ("Choose what it does", lambda p: pick_action(p, ".flow-step:nth-child(1)")),
        ("Switch it on", lambda p: p.locator(".guide-on").click()),
        ("Start from a template", lambda p: p.locator(".studio-tab[data-tab=templates]").click()),
    ],
    "macros": [
        ("Press your shortcut", press_shortcut),
        ("Limit when it works", lambda p: p.locator(".btn[data-quick=hours]").click()),
        ("Record your actions", record),
        ("Make it loop", lambda p: p.locator(".kind[data-mode=again]").click()),
    ],
    "sequences": [
        ("Open the sequences", lambda p: p.locator(".studio-tab[data-tab=sequences]").click()),
        ("Make your first one", lambda p: p.locator(".kind[data-card=pick]").click()),
        ("Add an action to it", lambda p: pick_action(p, ".flow-step:nth-child(1)")),
        ("Start it from a button", lambda p: p.locator(".kind[data-card=button]").click()),
    ],
    "apis": [
        ("Open the API requests", lambda p: p.locator(".studio-tab[data-tab=apis]").click()),
        ("Create a request", lambda p: p.locator(".studio-empty .btn.primary").click()),
        ("Ask for the data", lambda p: p.locator(".api-bar .btn.primary").click()),
        ("Keep the value you need", lambda p: p.locator(".jtree .jk", has_text="temperature").click()),
        ("Put it on a page", lambda p: p.locator(".api-head > .btn:not(.ghost)").click()),
    ],
}


def watch(page):
    seen = {"writes": [], "errors": []}
    page.on("request", lambda r: r.method not in ("GET", "HEAD") and "client-error" not in r.url and seen["writes"].append(f"{r.method} {r.url}"))
    page.on("pageerror", lambda e: seen["errors"].append(str(e)))
    return seen


def play(page, chapter, name):
    for n, (text, act) in enumerate(STEPS[chapter], 1):
        title(page, text)
        shot(page, f"{name}-{chapter}-{n:02}")
        act(page)
        try:
            page.wait_for_function("(was) => document.querySelector('#tour-title').textContent !== was || document.querySelector('.tour-task.ok')", arg=text)
        except Late as e:
            now = page.evaluate("""() => ({ platform: navigator.platform, palette: !!document.querySelector('.cmdk'), focus: document.activeElement?.outerHTML.slice(0, 160),
                dialogs: [...document.querySelectorAll('dialog')].map((d) => d.className), selected: document.querySelector('.ed-tile.sel')?.outerHTML.slice(0, 200) })""")
            raise AssertionError(f"{name} {chapter}, step {n} ({text}) is not seen as done: {now}") from e
        if page.locator(".tour-task.ok").count():
            shot(page, f"{name}-{chapter}-{n:02}b")


def chapters(browser, base, name, view, wanted):
    page = browser.new_page(**view)
    for chapter in wanted:
        page.goto(f"{base}/edit?tour={chapter}")
        page.wait_for_selector("#tour-title")
        seen = watch(page)
        kept = page.evaluate("JSON.stringify(localStorage)")
        shot(page, f"{name}-{chapter}-00")
        page.get_by_role("button", name="Start the tutorial").last.click()
        play(page, chapter, name)
        title(page, "You know the basics" if chapter == "start" else "Chapter finished")
        shot(page, f"{name}-{chapter}-99")
        assert seen == {"writes": [], "errors": []}, seen
        assert page.evaluate("JSON.stringify(localStorage)") == kept, "the tutorial leaves nothing in the browser"
    page.close()
    return f"{', '.join(wanted)}: played on a {name} window"


def leaving(browser, base):
    page = browser.new_page(**WIDE)
    seen = watch(page)
    page.goto(f"{base}/edit?tour=start")
    page.get_by_role("button", name="Start the tutorial").last.click()
    title(page, "Put a clock on the page")
    page.locator(".ed-settings").click(force=True)
    expect(page.locator("dialog")).to_have_count(0)
    page.get_by_role("button", name="Skip the tutorial").click()
    page.wait_for_url(f"{base}/edit")
    expect(page.locator(".tour")).to_have_count(0)

    page.locator(".ed-settings").click()
    page.get_by_role("button", name="Open: Tutorials").click()
    shot(page, "settings")
    page.get_by_role("button", name="Play: The whole tutorial").click()
    page.wait_for_url("**/edit?tour=all")
    page.get_by_role("button", name="Start the tutorial").last.click()
    titles = []
    for _ in range(60):
        if page.get_by_role("button", name="Go to my pages").is_visible():
            break
        titles.append(page.locator("#tour-title").inner_text())
        page.locator(".tour-foot .btn").last.click()
    assert titles == [text for c in CHAPTERS for text, _ in STEPS[c]], titles
    title(page, "You've seen it all")
    page.locator(".tour-more button", has_text="Extensions").click()
    title(page, "Open the extensions")
    assert seen["errors"] == [], seen
    page.close()
    return "every step can be skipped, and a tutorial can be left at any step"


def timing(browser, base):
    page = browser.new_page(**WIDE)
    page.goto(f"{base}/edit?tour=buttons")
    page.get_by_role("button", name="Start the tutorial").last.click()
    title(page, "Give it an action")
    pick_action(page, ".ed-right")
    expect(page.locator(".tour-task.ok")).to_be_visible()
    x, y = centre(page.locator("#tour-text"))
    for n in range(8):
        page.mouse.move(x + n * 5, y)
        page.wait_for_timeout(100)
    expect(page.locator("#tour-title")).to_have_text("Add a second one", timeout=2500)

    page.goto(f"{base}/edit?tour=extensions")
    page.get_by_role("button", name="Start the tutorial").last.click()
    title(page, "Open the extensions")
    tool(page, 2, "Extensions")
    expect(page.locator("#tour-title")).to_have_text("Choose an extension", timeout=900)
    page.close()
    return "a pointer on the card does not hold the next step back, and a step that opens a place moves on at once"


def keyboard(browser, base):
    page = browser.new_page(**WIDE)

    def tab_to(selector):
        for _ in range(60):
            page.keyboard.press("Tab")
            if page.evaluate("(s) => document.activeElement.matches(s)", selector):
                return
        raise AssertionError(f"Tab never reaches {selector}")

    page.goto(f"{base}/edit?tour=start")
    page.get_by_role("button", name="Start the tutorial").last.click()
    title(page, "Put a clock on the page")
    tab_to(".lib-add[data-item='clock']")
    page.keyboard.press("Enter")
    title(page, "Move it")
    page.keyboard.press("Escape")
    expect(page.locator(".ed-tile.sel")).to_have_count(1)
    tab_to(".ed-tile.sel:not([data-widget^='tour-'])")
    page.keyboard.press("ArrowDown")
    title(page, "Resize it")
    page.close()
    return "the keyboard alone reaches what a step asks for, and Escape takes nothing away"


def alone(job, *args):
    with sync_playwright() as pw:
        browser = getattr(pw, ENGINE).launch()
        try:
            return job(browser, *args)
        finally:
            browser.close()


def main():
    with tempfile.TemporaryDirectory(prefix="dashhub-tour-", ignore_cleanup_errors=True) as directory:
        port = free_port()
        base = f"http://127.0.0.1:{port}"
        server = start(Path(directory), port)

        def setup(browser):
            page = browser.new_page(**WIDE)
            assert page.request.put(f"{base}/api/admin/settings", data={"onboarded": False}).ok
            page.goto(f"{base}/edit?install=weather-plus")
            page.wait_for_url("**/setup?install=weather-plus")
            page.locator(".su-skipall").click()
            page.get_by_role("button", name="Open the editor").click()
            page.wait_for_url("**/edit?install=weather-plus")
            assert page.request.put(f"{base}/api/admin/settings", data={"onboarded": False}).ok
            page.goto(f"{base}/setup")
            page.locator(".su-skipall").click()
            page.get_by_role("button", name="Open the editor").click()
            page.wait_for_url("**/edit?tour=start")
            title(page, "Learn the editor in two minutes")
            return deck_of(page, base)

        try:
            before = alone(setup)
            print("the first setup comes before the editor, then opens the extension asked for or the tutorial")
            jobs = [
                (chapters, base, "wide", WIDE, CHAPTERS[:1]),
                (chapters, base, "wide", WIDE, CHAPTERS[1:4]),
                (chapters, base, "wide", WIDE, CHAPTERS[4:6]),
                (chapters, base, "wide", WIDE, CHAPTERS[6:]),
                (chapters, base, "narrow", NARROW, CHAPTERS[:1]),
                (chapters, base, "narrow", NARROW, CHAPTERS[1:4]),
                (chapters, base, "narrow", NARROW, CHAPTERS[4:6]),
                (chapters, base, "narrow", NARROW, CHAPTERS[6:]),
                (leaving, base),
                (timing, base),
                (keyboard, base),
            ]
            with ThreadPoolExecutor(4) as pool:
                results = [pool.submit(alone, *job) for job in jobs]
            failed = [r.exception() for r in results if r.exception()]
            for r in results:
                print(f"FAILED {r.exception()}" if r.exception() else r.result())
            if failed:
                raise failed[0]
            assert alone(lambda browser: deck_of(browser.new_page(), base)) == before, "the owner's pages are untouched"
        finally:
            server.terminate()
            server.wait()
    print(json.dumps({"tour": "ok", "browser": ENGINE}))


if __name__ == "__main__":
    main()
