"""What an AI needs to write a Custom HTML widget: the guide it reads first, edits by passage, and the mistakes that show nowhere."""
import re

from ..dashboard import profiles
from ..dashboard.widget_code import _addresses

# Read on demand and paid for at each step that follows: every line has to change what a small model draws.
HTML_GUIDE = r"""CUSTOM HTML WIDGET: a small page you write, alone on its tile. The bar: the owner shows it to a friend. One strong idea, drawn with care, alive with their real data.

SEND with add_widgets: {"type": "html", "label": "Name", "w": 6, "h": 4, "html": "...", "actions": [...]}. 4x4 is square, 6x4 usual, 8x6 large, 6x2 a strip. One unit is about 60 px on a tablet. "transparent": true removes the tile behind it.
Look up the state paths (get_state) and the action ids (list_actions) you need in one step, then write the code once, complete. Compact code: short names, no comments, no blank lines, 5 to 9 kB, two thirds of it in the drawing. To change it later, send update_widget with edits, never the whole code again.

PAGE
- Only what goes in the body: tags, <style>, <script>. The page is the tile, so vw, vh and vmin measure the tile.
- No network: no fetch, CDN, web font or image address. Draw with inline SVG, CSS or canvas. Icons are SVG paths, never emoji.
- Runs on old phones (Chromium 95): no color-mix, :has, container queries, CSS nesting or translate property. No large blur.
- No localStorage, alert or form. Find elements with getElementById.

dashhub (global)
- dashhub.on((state, settings, theme, tile) => ...) runs now and at every change. Read state["media.title"] with the whole path between quotes, never built from pieces. Any value can be missing: plan what shows then.
- dashhub.press(2) runs the 2nd of the widget's actions, dashhub.press(2, 40) also puts 40 where a param is exactly "{value}" (number or bool). The page can do nothing else on the PC, so every control needs its action. To keep a number that all screens and automations share: {"do": "flow.set", "name": "water", "op": "add", "value": "1"}, read back as state["vars.water"].
- dashhub.save(data) keeps data on this screen, dashhub.saved gives it back at load (null at first).
- dashhub.now(): the PC clock in ms, for all time math. dashhub.locale for Intl. dashhub.play(audioBuffer, {loop, volume}) and dashhub.stop() for sound made with OfflineAudioContext.
- Music: media.title, media.artist, media.playing, media.pos and media.dur (s), media.at. Live position: pos + (playing ? dashhub.now() / 1000 - at : 0). media.cover is a picture address for an img, or undefined.
- Settings the owner changes without code: <script type="application/json" id="dashhub">{"settings": [{"key": "goal", "label": "Goal", "type": "number", "default": 8, "min": 1, "max": 30}]}</script>, read as settings.goal. Types: text, number, bool, select (options [["value", "Label"]]), color ("" is the theme's), path (the owner picks a state path: state[settings.key]). Offer the 2 to 4 that matter. Never put actions there.

DESIGN. Decide 1 to 3 before the code.
1. Idea: an object, a place or a creature that says the subject by itself, and whose shape, light or pace is the data. A ring, a bar, a gauge or a number with a title is not an idea: DashHub has widgets for those. A vague request is a chance to surprise. Music: a turntable, a cassette, a radio dial, a stage. The PC: a city whose windows light up with the load, a reactor, an engine, a creature that sweats. A habit: a plant that grows, a jar that fills. Time: a sky, a candle, a train board. Friends: a campfire. Weather: a window, a landscape.
2. Style, one, held in every detail, the closest to the request and the theme:
 - Object: real material (metal, wood, glass, paper), one light from above, inner shadows, a thin highlight.
 - Instrument: ticks, needle, fine lines, monospace digits, exact alignment.
 - Poster: one giant word, digit or shape that fills the tile, two colours, hard edges.
 - Soft: big round shapes, plump type, springy motion.
 - Scene: 3 or 4 layers of depth, sky and light that follow the hour or the data.
 - Pixel or terminal: strict grid, few colours, steps() motion.
 - Ambient: colour or the cover fills the tile edge to edge, very little text.
3. The drawing is where the work goes: 15 to 40 shapes or generated ones, with a backdrop of its own (sky, wall, room, water, never the bare tile), light, shadow, reflections and two small details that make people smile. A bare outline is not a drawing. It is complete and pretty at zero too: an empty glass still stands on a table in the light. Useful: linear and radial gradients, clipPath, groups moved by transform, paths rebuilt with sin() for water, smoke and flames, loops for ticks, stars, windows and rain, canvas for particles.
4. Composition: the drawing fills the tile edge to edge. An object is large and stands in its place: the glass on a table by a window, the turntable from above, cropped by the edges. Never a small icon in an empty tile with text beside it. At most three text sizes, the largest at least twice the next.
5. Type: system-ui, ui-rounded or ui-monospace. Large text light (300) or heavy (800), letter-spacing -.03em, tabular-nums for digits that change. Font sizes multiply by var(--ts).
6. Colour: var(--text), var(--text-2), var(--accent), var(--accent-hi), var(--on-accent) (text on the accent), var(--raise) (a surface on the tile), var(--line), var(--tile-bg). The accent goes to what matters most, the rest stays calm. Fixed colours only for a material or a meaning (fire, wood, red for danger). It reads in light and in dark mode. In canvas, use the rgb() strings of theme.accent and theme.text.
7. Motion: values glide, idle motion means something (it turns only while music plays, faster under load). Animate transform and opacity.
8. Touch: targets of 44 px or more that never shrink, their text on one line. The screen changes before the PC confirms. In a tile too small for its buttons, a tap anywhere does the main action.
9. States, all drawn: normal, nothing to show (a short friendly sentence), goal reached or alert.
10. Depth: one or two extras, such as the last minutes as a sparkline kept in memory, the record of the day, the time left, a second view on tap.
Avoid what looks generated: purple to blue gradients, cards in cards, small uppercase labels, glow everywhere, rows of stats, "--" for a missing value. Texts in the owner's language, short.

START FROM THIS FRAME. Other tile shapes crop the sides of the drawing: keep its subject large, between x 80 and 220, y 15 and 120, and calm ground below, where the text sits.
<div id="app"><svg id="art" viewBox="0 0 300 200" preserveAspectRatio="xMidYMid slice" aria-hidden="true"></svg><div id="info"><div id="txt"><b id="big"></b><span id="sub"></span></div><div id="ctl"><button id="go" aria-label="...">...</button></div></div></div>
<style>
*{box-sizing:border-box}
#app{position:relative;height:100%;overflow:hidden;user-select:none;-webkit-tap-highlight-color:transparent}
#art{position:absolute;inset:0;width:100%;height:100%}
#info{position:absolute;inset:auto 0 0;display:flex;flex-wrap:wrap;align-items:flex-end;gap:8px 4vmin;padding:12vmin 6vmin 5vmin;background:linear-gradient(transparent,var(--tile-bg) 60%)}
#txt{flex:1 1 130px;min-width:0}
#big,#sub{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;line-height:1.25}
#big{font-size:calc(clamp(20px,min(20vh,11vw),84px)*var(--ts));font-weight:300;letter-spacing:-.03em;font-variant-numeric:tabular-nums}
#sub{font-size:calc(clamp(13px,min(7vh,5vw),20px)*var(--ts));color:var(--text-2)}
#ctl{display:flex;gap:8px}
button{flex:none;min-width:44px;height:44px;padding:0 16px;border:0;border-radius:99px;background:var(--raise);color:inherit;font:inherit;white-space:nowrap;cursor:pointer;transition:transform .15s}
button:active{transform:scale(.94)}
@media (max-height:170px),(max-width:200px){#ctl{display:none}}
@media (max-height:130px) and (max-width:130px){#sub{display:none}}
</style>
<script>
const $=id=>document.getElementById(id),num=v=>v==null||!isFinite(v)?null:+v,many=(n,f)=>Array.from({length:n},(_,i)=>f(i)).join(""),rnd=i=>Math.abs(Math.sin(i*127.1)*43758.5)%1,calm=matchMedia("(prefers-reduced-motion:reduce)").matches;
let s={},c={},goal=0,at=0,last=0;
$("art").innerHTML=`<defs><linearGradient id="bg" x2="0" y2="1"><stop stop-color="..."/><stop offset="1" stop-color="..."/></linearGradient></defs><rect width="300" height="200" fill="url(#bg)"/>`+many(40,i=>`<circle cx="${rnd(i)*300}" cy="${rnd(i+50)*110}" r="${.4+rnd(i+9)}" fill="#fff" opacity=".5"/>`)+`...`;
dashhub.on((state,settings)=>{s=state;c=settings;goal=num(s["system.cpu"])||0;$("big").textContent="...";if(calm){at=goal;draw(0)}});
function draw(t){}
function loop(t){requestAnimationFrame(loop);if(t-last<33)return;last=t;at+=(goal-at)*.08;draw(t/1000)}
if(!calm)requestAnimationFrame(loop);
</script>
many and rnd fill a scene cheaply (stars, windows, leaves, rain, ticks). draw(t) moves everything from at (the value, gliding) and t (seconds). Drop the loop when nothing moves by itself, and use setInterval(draw,1000) for a clock.

BEFORE YOU SEND: every press number has its action, every path was seen in get_state, nothing is cut at 2x2, 6x2, 4x4 or 8x6, zero and missing values look good."""

MANIFEST = re.compile(r"<script\b[^>]{0,300}application/json[^>]{0,300}>.*?(?:</script\s*>|\Z)", re.I | re.S)
NAMED = re.compile(r"""["'`]([a-z_][\w-]*(?:\.[\w%-]+)+)["'`]""", re.I)
PRESS = re.compile(r"\bdashhub\.press\(\s*(\d*)")
# Given to the page by the hub itself (apps/ui/src/widgets/CustomHtml.tsx), so the state never holds it.
MADE_BY_HUB = {"media.cover"}


def named(code):
    """The state paths a page reads: the ones it writes whole between quotes, as apps/ui/src/widgets/htmlManifest.ts finds them."""
    return {name for name in NAMED.findall(MANIFEST.sub("", code)) if name not in MADE_BY_HUB}


def patched(code, edits):
    """The code with a few passages replaced, so that a detail doesn't cost the whole code again."""
    if not isinstance(edits, list) or not edits or not all(isinstance(e, dict) and isinstance(e.get("find"), str) and e["find"] and isinstance(e.get("replace"), str) for e in edits):
        raise ValueError('edits are a list of {"find": "text of the code", "replace": "new text"}.')
    for e in edits:
        if (times := code.count(e["find"])) != 1:
            raise ValueError(f"{e['find'][:80]!r} is {times} times in the code, not once. Nothing was changed. Copy it exactly from get_page with this widget, with enough text around it.")
        code = code.replace(e["find"], e["replace"])
    return code


def html_notes(widget):
    code, notes = str(widget.get("html") or ""), []
    presses, actions = [int(n or 1) for n in PRESS.findall(code)], len(widget.get("actions") or [])
    if presses and max(presses) > actions:
        notes.append(f"The page calls dashhub.press({max(presses)}) and the widget has {actions} actions: set them all in its actions field, in order.")
    if MANIFEST.search(code) and not profiles._html_manifest(widget):
        notes.append('The settings block can\'t be read, so no setting shows: it needs id="dashhub" and valid JSON.')
    if re.search(r"\b(?:localStorage|sessionStorage|indexedDB)\b", code):
        notes.append("Browser storage throws an error here and stops the script: use dashhub.save and dashhub.saved.")
    if widget.get("shared") and not widget.get("allow") and (away := [a for a in _addresses(widget) if a.lower().startswith(("http", "ws")) and "//www.w3.org/" not in a]):
        notes.append(f"{', '.join(away[:3])} stays blocked until the owner allows it in the settings of the widget: tell them, or do without.")
    return [f"{widget.get('label') or 'Custom HTML'}: {note}" for note in notes]
