"""Pictures of the home page hero, taken from the live deck. Needs the site running with a fresh demo: python demo/capture/hero.py [http://localhost:5180]"""
import io
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

SITE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:5180"
OUT = Path(__file__).parents[2] / "public/home"
NIGHT = datetime(2026, 12, 12, 21, 34)
DECK, REEL = (360, 676), (230, 432)
# The page, then where the finger lands: the same shares as in app/reel.ts. The wait lets the change settle.
TAPS = {"music": (0.84, 0.42, 1500), "home": (0.13, 0.17, 1500), "agents": (0.18, 0.53, 6500), "discord": (0.24, 0.61, 1500)}


def open_deck(browser, lang, size):
    page = browser.new_context(viewport={"width": size[0], "height": size[1]}, device_scale_factor=2, has_touch=True).new_page()
    page.clock.set_fixed_time(NIGHT)
    page.goto(f"{SITE}/robots.txt")
    page.evaluate(
        "src => { const f = document.createElement('iframe'); f.src = src; f.style = 'position:fixed;inset:0;width:100%;height:100%;border:0'; document.body.replaceChildren(f) }",
        f"/demo/hub.html?stage&lang={lang}",
    )
    page.wait_for_timeout(3500)
    return page


def shoot(page, *names):
    picture = Image.open(io.BytesIO(page.screenshot())).convert("RGB")
    for name, width in names:
        size = (width, round(width * picture.height / picture.width))
        (picture if size == picture.size else picture.resize(size, Image.LANCZOS)).save(OUT / f"{name}.webp", quality=84, method=6)


def tell(page, message):
    page.evaluate("m => document.querySelector('iframe').contentWindow.postMessage(m, location.origin)", message)


def take(lang):
    with sync_playwright() as p:
        browser = p.chromium.launch()
        shoot(open_deck(browser, lang, DECK), (f"deck-{lang}", 720), (f"deck-{lang}-360", 360))
        page = open_deck(browser, lang, REEL)
        shoot(page, (f"reel/{lang}-start", 460))
        for i, (name, (x, y, wait)) in enumerate(TAPS.items(), 1):
            tell(page, {"page": name})
            tell(page, {"approval": name == "agents"})
            page.wait_for_timeout(1200)
            shoot(page, (f"reel/{lang}-{name}", 460))
            # An approval ignores a tap in its first moments, and this clock only moves when told to.
            page.clock.set_fixed_time(NIGHT + timedelta(seconds=5 * i))
            page.touchscreen.tap(x * REEL[0], y * REEL[1])
            page.wait_for_timeout(wait)
            shoot(page, (f"reel/{lang}-{name}-after", 460))
        browser.close()


if __name__ == "__main__":
    (OUT / "reel").mkdir(exist_ok=True)
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(take, ("en", "fr", "es")))
