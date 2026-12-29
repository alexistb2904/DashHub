from pathlib import Path
import tempfile

from playwright.sync_api import sync_playwright

from test_ui import free_port, start

# Screens give tiles any size, also between two whole pixels: a rule that ends at 150px and one that starts at 151px both miss 150.4px.
WIDTHS = [60, 74.5, 90, 120, 150, 150.5, 175, 200, 230, 260, 260.5, 280, 300, 300.5, 340, 380, 420, 420.5, 480, 520, 539, 560, 640, 800, 1000]
HEIGHTS = [60, 74, 74.5, 88, 99.5, 100, 110, 120.5, 135, 150, 150.5, 158, 166, 178, 190, 190.5, 200, 210.5, 220.5, 240, 259.5, 280, 299.5, 300, 320, 350, 380.5, 420, 500, 600]
VARIANTS = [{"seek": True, "more": 6, "scale": 1}, {"seek": True, "more": 0, "scale": 1}, {"seek": True, "more": 6, "scale": 1.3},
            {"seek": False, "more": 6, "scale": 1}, {"seek": False, "more": 0, "scale": 1.3}]
SLACK = 1

MEASURE = """({ designs, widths, heights, variants, slack }) => {
    const bad = [];
    const box = document.createElement("div");
    box.className = document.querySelector(".tile").parentElement.className;
    box.style.cssText = "position:fixed;inset:0;display:block;overflow:auto;opacity:0;pointer-events:none";
    document.body.append(box);
    let count = 0;
    for (const design of designs) for (const v of variants) {
        const from = document.querySelector(`.tile[data-id="${design}${v.seek ? "" : "-still"}"] .mp`);
        const tiles = [];
        for (const w of widths) for (const h of heights) {
            const tile = document.createElement("div");
            tile.className = "tile";
            tile.style.cssText = `width:${w}px;height:${h}px;--ts:${v.scale}`;
            const player = from.cloneNode(true);
            if (!v.more) player.querySelector(".mp-more")?.remove(), player.classList.remove("has-more");
            for (const el of player.querySelectorAll("[data-fit]")) el.removeAttribute("style");
            tile.append(player);
            tiles.push([w, h, tile, player]);
        }
        box.replaceChildren(...tiles.map((t) => t[2]));
        for (const [w, h, tile, player] of tiles) {
            count++;
            const room = tile.getBoundingClientRect();
            const title = player.querySelector(".mp-title");
            const rect = (el) => {
                if (!el || getComputedStyle(el).display === "none") return null;
                const r = el.getBoundingClientRect(), tail = parseFloat(getComputedStyle(el).paddingBottom);
                return r.width && r.height ? (el === title ? new DOMRect(r.x, r.y, r.width, r.height - tail) : r) : null;
            };
            const say = (what) => bad.push({ design, ...v, w, h, what });
            const out = (r) => Math.max(room.left - r.left, room.top - r.top, r.right - room.right, r.bottom - room.bottom);
            const over = (a, b) => Math.min(a.right, b.right) - Math.max(a.left, b.left) > slack && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > slack;
            const ctrl = rect(player.querySelector(".mp-ctrl"));
            const parts = {};
            if (rect(title) && title.clientHeight < parseFloat(getComputedStyle(title).fontSize) * 1.2) say("title letters cut");
            for (const name of ["mp-artbtn", "mp-title", "mp-artist", "mp-seek", "mp-time", "mp-track"]) {
                const r = (parts[name] = rect(player.querySelector("." + name)));
                if (r && out(r) > slack) say(`${name} ${out(r).toFixed(1)}px out`);
            }
            const info = player.querySelector(".mp-info"), text = rect(info);
            if (text && getComputedStyle(info).overflow === "hidden") for (const name of ["mp-title", "mp-artist"]) {
                const r = parts[name];
                if (r && r.bottom - text.bottom > slack) say(`${name} cut by ${(r.bottom - text.bottom).toFixed(1)}px`), parts[name] = null;
            }
            if (w > 151 && design !== "art" && !(parts["mp-title"]?.width > 24)) say("no title");
            if (h >= 300 && w >= 200 && w / h < 1.25 && parts["mp-artbtn"]?.width < 40) say("tiny cover");
            const main = [...player.querySelectorAll(".mp-ctrl > .mp-btn")].map(rect).filter(Boolean);
            for (const r of main) if (out(r) > slack) say(`button ${out(r).toFixed(1)}px out`);
            if (!main.length && design !== "minimal" && design !== "art") say("no button");
            // Extra buttons that wrap to a row the bar hides are gone on purpose. One cut in half is not.
            const more = player.querySelector(".mp-more"), shown = rect(more);
            for (const r of [...player.querySelectorAll(".mp-extra")].map(rect).filter(Boolean)) {
                const top = Math.max(r.top, room.top, ctrl.top - 4, getComputedStyle(more).overflow === "hidden" ? shown.top : -Infinity);
                const end = Math.min(r.bottom, room.bottom, getComputedStyle(player.querySelector(".mp-ctrl")).overflow === "hidden" ? ctrl.bottom : Infinity,
                    getComputedStyle(more).overflow === "hidden" ? shown.bottom : Infinity);
                if (end - top <= 6) continue;
                if (r.height - (end - top) > 6) say(`extra button cut to ${(end - top).toFixed(0)}px`);
                if (r.right - room.right > slack) say("extra button out on the right");
            }
            const drawn = design === "cover" || design === "art" || w <= 150;
            const pairs = [["mp-title", "mp-artist"], ["mp-title", "mp-seek"], ["mp-artist", "mp-seek"],
                ...(drawn ? [] : [["mp-artbtn", "mp-title"], ["mp-artbtn", "mp-artist"], ["mp-artbtn", "mp-seek"]])];
            for (const [a, b] of pairs) if (parts[a] && parts[b] && over(parts[a], parts[b])) say(`${a} over ${b}`);
            for (const name of ["mp-title", "mp-artist", "mp-seek", ...(drawn ? [] : ["mp-artbtn"])])
                if (parts[name] && main.some((r) => over(r, parts[name]))) say(`button over ${name}`);
        }
    }
    box.remove();
    return { bad, count };
}"""


def summary(bad):
    rows = {}
    for b in bad:
        what = b["what"].split(" ")[0] if "out" in b["what"] or "cut" in b["what"] else b["what"]
        rows.setdefault((b["design"], what), []).append(b)
    return "\n".join(f"{design:9} {what:24} {len(found):4}  {min(b['w'] for b in found)}-{max(b['w'] for b in found)} x "
                     f"{min(b['h'] for b in found)}-{max(b['h'] for b in found)}  such as {found[0]}" for (design, what), found in sorted(rows.items()))


def run():
    port = free_port()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        server = start(Path(tmp), port)
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch()
                page = browser.new_page(viewport={"width": 1280, "height": 800})
                page.route("**/p/media/art*", lambda route: route.fulfill(
                    content_type="image/svg+xml", body='<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20"><path fill="#42516b" d="M0 0h20v20H0z"/></svg>'))
                base = f"http://127.0.0.1:{port}"
                page.goto(base + "/")
                page.wait_for_function("() => window.DashHub?.player && window.DashHub.deck.value?.pages")
                designs = [d for d, _ in PLAYER_DESIGNS]
                page.evaluate("""() => window.DashHub.player.extend(() => ["shuffle", "repeat", "heart", "star", "list", "plus"].map((icon) => ({ icon, label: icon, action: "media.next" })))""")
                widgets = [{"id": design + still, "type": "media.player", "design": design, "seek": not still, "x": i % 5 * 3, "y": i // 5 * 2, "w": 3, "h": 2}
                           for i, (design, still) in enumerate((d, s) for d in designs for s in ("", "-still"))]
                deck = page.evaluate("""(widgets) => ({ ...window.DashHub.deck.value, profiles: [], defaultProfile: "",
                    pages: [{ id: "music", name: "Music", icon: "music", cols: 8, rows: 6, widgets }] })""", widgets)
                response = page.request.put(base + "/api/admin/deck", data=deck)
                assert response.ok, response.text()
                page.wait_for_selector('[data-id="ticket-still"]')
                page.wait_for_function("""() => {
                    const { state, now } = window.DashHub;
                    if (!state.value.media?.has || state.value.media.app !== "fixture")
                        state.value = { ...state.value, media: { has: true, title: "A song with quite a long name (Remastered)", artist: "Somebody and the Others", pos: 61, dur: 3700, at: now(), playing: false, app: "fixture" } };
                    return document.querySelectorAll(".tile .mp").length === %d;
                }""" % len(widgets))
                found = page.evaluate(MEASURE, {"designs": designs, "widths": WIDTHS, "heights": HEIGHTS, "variants": VARIANTS, "slack": SLACK})
                assert not found["bad"], f"{len(found['bad'])} problems in {found['count']} players\n" + summary(found["bad"])
                print(f"player: {len(designs)} layouts whole in {found['count']} tiles")
        finally:
            server.terminate()


if __name__ == "__main__":
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "apps" / "server"))
    from dashhub.api import PLAYER_DESIGNS

    run()
