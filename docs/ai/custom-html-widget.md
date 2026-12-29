---
title: "DashHub Custom HTML widget: agent reference"
description: Everything an AI agent needs to write the code of a Custom HTML widget.
order: 20
---

# DashHub Custom HTML widget: agent reference

Covers: writing the code of a `html` widget (sandboxed page on a tile), its manifest, bridge API, theming, limits, sharing.
Human guide: https://dashhub.alexistb.com/docs/custom-html. Source of truth: `apps/ui/src/widgets/CustomHtml.tsx` (`CustomHtml`, `bridge`), `apps/ui/src/widgets/htmlIsolation.ts`, `apps/ui/src/widgets/htmlManifest.ts`.

## Runtime

- Widget type `html`. Default size `w:4 h:4` grid cells (1 to 24 each). Fields: `html` (code), `settings` (values by key), `paths` (extra shared variables), `needs` (required extension ids), `os` (systems it works on), `denied` (unshared ones), `actions`, `transparent` (bool).
- Code is a page BODY: tags, `<style>`, `<script>`, any order. DashHub wraps it in `<!doctype html><html><head>` with `meta charset=utf-8`, `meta viewport width=device-width`, the bridge script, and `html,body{margin:0;height:100%;background:transparent;color:var(--text);font-family:system-ui,sans-serif}`.
- NEVER write `<html>`, `<head>`, `<body>`, `<!doctype>`.
- Rendered in `<iframe srcdoc sandbox="allow-scripts">`: opaque origin. Blocked: `localStorage`/`sessionStorage`/`indexedDB`/cookies (access throws), `alert`/`confirm`/`prompt`, form submission, popups/`window.open`, top navigation, access to `parent` DOM, DashHub API, other widgets.
- Own code (typed or pasted in the field): no CSP. Network, CDN scripts, web fonts, images, WebRTC all allowed. `fetch` works only if the API answers CORS `Access-Control-Allow-Origin: *` (origin is `null`).
- Shared code (from market or pasted widget code, `shared:true`): runs one frame deeper under CSP `default-src 'none'`. Only origins in `allow` (owner approved, empty at first) are reachable for script, style, img, font, media, connect. `img`/`media` also allow `data:` `blob:`, `font` allows `data:`. DashHub's own server is NEVER reachable. Blocked URLs are reported to the editor (`Allow them`). Unless `permissions:["webrtc"]` is granted by the owner: no `RTCPeerConnection`, no nested `iframe/frame/object/embed`, no declarative shadow roots, `javascript:` URLs dead, `worker-src 'none'`, only inline `<script>` and `on*=` attributes plus origins in `allow`.
- MUST write code that works as shared code: inline everything (SVG inline, images as `data:`), no external fonts, no `fetch` unless the user is told which origin to allow.

## Bridge: global `dashhub` (exists before user code runs)

| Member             | Type   | Notes                                                                                                                                                                |
| ------------------ | ------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `dashhub.state`    | object | Shared variables keyed by full dotted name. `{}` until first message (shortly after load). Missing value: `undefined`.                                               |
| `dashhub.settings` | object | Manifest setting values by `key`. Present at load.                                                                                                                   |
| `dashhub.theme`    | object | `{mode:"light"\|"dark", accent, accent_hi, on_accent, text, text_2, icon, tile, tile_bg, raise, ground, line}` as `rgb()` or `rgba()` strings. Read inside the tile: `text`, `text_2`, `icon`, `tile_bg` already include the owner's picks and the active look. |
| `dashhub.tile`     | object | How the owner dressed the tile: `{transparent: bool, own_background, own_text_color, own_icon_color: bool (owner or active look picked one, the drawn value is in theme.tile_bg, text, icon), photo: bool (background photo), text_size: number (0.85, 1, 1.2, 1.45), opacity: 0..1 or null, corners: px or null, look: 1 based index of the active conditional look or null, look_name: string or null}`. With `transparent`, `own_background` and `photo` are false and `theme.tile_bg` holds the deck's tile colour. Looks can test variables the widget was denied, so `look` reveals whether such a condition holds. |
| `dashhub.on(fn)`   | void   | Calls `fn(state, settings, theme, tile)` immediately, then on every state, setting, theme or tile change. Exceptions in `fn` go to the browser console. Multiple listeners allowed. |
| `dashhub.press()`  | void   | Runs all widget `actions` in order.                                                                                                                                  |
| `dashhub.press(n)` | void   | Runs only action `n` (1 based integer). Integer beyond the list: does nothing. Non integer or `<1`: runs all.                                  |
| `dashhub.now()`    | number | PC clock in ms. Use instead of `Date.now()` for state timestamps.                                                                                                    |
| `dashhub.press(n, value)` | void | NEW. As above, and every action field that is exactly `"{value}"` takes `value`. Number (finite) or boolean only, never text. Example: action `{"do":"windows.volume_step","step":"{value}"}`, call `dashhub.press(1, -6)`. |
| `dashhub.lang` | string | NEW. DashHub's language: `en fr de es it pt nl pl ru uk tr ja zh ko id nb`. The `lang` attribute of `<html>` is set to it. |
| `dashhub.locale` | string | NEW. Locale for `Intl`, 12 or 24 hour clock of the owner included. |
| `dashhub.play(buffer, {name, loop, volume, in})` | void | NEW. Hands an `AudioBuffer` (first channel, max 1,000,000 samples) to DashHub, which plays it after `in` seconds. It goes on when the page is unloaded and comes out where the owner chose (field `Plays on`, shown when the code contains `dashhub.play(`). One sound per widget: a new one replaces the last. Never blocked in shared code. |
| `dashhub.stop({in, fade})` | void | NEW. Stops it, now or after `in` seconds. `in: Infinity` takes back a planned stop. `fade` in seconds, max 30. |
| `dashhub.volume(v)` | void | NEW. Level of the sound, 0 to 1. |
| `dashhub.playing` | object | NEW. `{name, at, until}` (PC clock, ms) or `null`. Read at load to show a sound that is already playing. |
| `dashhub.save(data)` | void | NEW. Keeps JSON data for this widget on this screen, max 20,000 characters. Other screens don't get it. |
| `dashhub.saved` | any | NEW. What was last saved, `null` at first. Present at load. |

- NEW = needs a DashHub later than 0.5.4. Older versions lack these members: test them (`dashhub.play ? ... : ...`, `dashhub.save?.(x)`, `dashhub.lang || navigator.language`) and MUST keep a fallback in a published widget. `press(n, value)` cannot be detected by itself: test `dashhub.play`.
- A page left by swiping stays loaded: its timers and its own `AudioContext` go on. It is unloaded by a change of profile, a reload of the Hub or a change of its code. Use `dashhub.play` and `dashhub.save` for what must survive that.
- A speaker of an extension (Sonos, Google Home) plays the sound once: no loop, no stop. On a tile that belongs to a linked PC, the sound plays on the screen.

Transport (internal, do not call directly): parent posts `{dashhub:"state",state,settings,tile,now}` and `{dashhub:"theme",css,theme}`. Page posts `{dashhub:"press",only:n,value}`, which becomes `POST /api/press/{widgetId}?only=n` with `{value}` as body, and `play`, `stop`, `volume`, `save` messages.

- `press` is ignored in the editor preview and when the widget has no actions. Test on a screen.
- Page CANNOT run anything outside its `actions` list, send text, or write state.

## Which variables reach the page

Only these, minus names in `denied`:

1. Every quoted string literal (`"` `'` or backtick) in the code matching `[a-z_][\w-]*(\.[\w%-]+)+`, outside the manifest block. Example `s["media.title"]`.
2. Names in the widget `paths` field.
3. Values picked in `path` settings.

- MUST write names whole as literals. `s["push."+k]` is NOT detected (add to `paths` instead).
- Side effect: any quoted dotted literal (`"logo.png"`) is also requested. Harmless, avoid when easy.
- Value is resolved by dotted path in the state tree, so `push.temperature` gives an object `{value,unit,level,at}`. Read numbers as `Number(v?.value ?? v)`.

Common names: `media.title` `media.artist` `media.app` `media.playing` (bool) `media.pos` `media.dur` (s) `media.at` (PC time, s), `media.cover` (needs a DashHub later than 0.5.6: picture of the current track as a `data:image/jpeg` URL, 480 px at most, `undefined` without one, works in shared code), `system.cpu` `system.ram` (%), `windows.muted` `windows.mic_muted` `discord.mute` (bool), `discord.channel` (name of the voice channel, `null` outside a call), `obs.streaming` `obs.recording`, `clock.minute` (minutes since midnight), `clock.weekday` (1 Monday to 7 Sunday), `vars.<name>` (set with `flow.set`), `push.<key>` (webhooks), `api.<name>` (API requests). Available names depend on enabled extensions. More names: https://raw.githubusercontent.com/alexistb2904/DashHub/main/HUB_CREATOR.md, section 7.
Live position: `pos + (playing ? dashhub.now()/1000 - at : 0)`.

## Manifest

First `<script type="application/json" id="dashhub">` in the code. Parsed as JSON text, never executed. Invalid JSON: whole manifest ignored. Bad entries: dropped one by one.

```json
{
	"actions": [{ "do": "media.toggle", "note": "Play or pause" }],
	"settings": [{ "key": "source", "label": "Variable", "type": "path", "default": "system.cpu" }],
	"permissions": ["webrtc"],
	"requires": ["obs"],
	"os": ["windows"],
	"summary": "Play and pause the current track.",
	"tags": ["music", "player"],
	"translations": { "fr": { "Play or pause": "Lecture ou pause" } }
}
```

- `actions`: max 32. Each `{do, ...options, note?}` in DashHub's stored action format. `do` matches `^[\w-]+(\.[\w-]+)+$`, max 80 chars. `note` max 200. `off`/`review` stripped. Get exact option fields by copying a configured button as code. The owner MUST click `Add these actions` (or `Use these actions`) in the editor. Risky actions (commands, power, keys, open app, `clipboard.read`...) arrive switched off in shared code.

  Verified actions:

  | `do` | fields |
  | --- | --- |
  | `media.toggle` `media.next` `media.prev` | none |
  | `windows.volume_step` | `step` (such as `5` or `-5`) |
  | `windows.mute` | none |
  | `windows.app` | `path` |
  | `keyboard.hotkey` | `keys` (`ctrl+shift+m`) |
  | `flow.page` | `page` (page id) |
  | `flow.set` | `name`, `op` (`set` `toggle` `add`), `value` |
  | `flow.call` | `sequence` (sequence id) |
  | `homeassistant.entity` | `entity`, `mode` (`toggle` `on` `off`) |
  | `api.run` | `source` (API request name) |
  | `push.set` | `key`, `value` |

  Every other action: https://raw.githubusercontent.com/alexistb2904/DashHub/main/HUB_CREATOR.md, section 6. A value from the user's setup (entity, sequence, path, page id) MUST be asked for or left to the editor, NEVER invented.

- `settings`: max 24. `key` matches `^[a-z][a-z0-9_]{0,31}$` (case insensitive), unique ignoring case. `label` max 60 (empty: shows key).
- `permissions`: only `"webrtc"`, others ignored. Only matters for shared code. Owner picks Allow or Not now.
- `requires`: NEW. Ids of the extensions the widget can't work without, max 10, matching `^[a-z][a-z0-9_]{1,39}$`: bundled ones (`obs`, `spotify`) and store ones alike. While one is off or not installed, the tile shows `Needs <name>` instead of the page, and the editor offers to turn it on or install it. The owner can still choose `Show it anyway`. The widget field `needs` (same list) adds to it. Do NOT list an extension the page only reads when present: test the variable instead. Older versions ignore this entry.
- `os`: NEW. Systems the widget works on, among `windows` `macos` `linux`. Missing or empty: all. Compared with the PC the tile is aimed at. On another one the tile shows `Only works on <list>` and the owner can choose `Show it anyway`. The widget field `os` (same list) replaces it.
- `summary` (one English sentence, 10 to 200 chars) and `tags` (max 8, 24 chars each): NEW. What the sharing form of the site asks for. `Copy widget code` puts them at the top level of the code, and pasting that code on the site fills the form in. The widget fields `summary` and `tags` (comma separated text) replace them.
- `translations`: NEW. Per language, the setting labels, option labels and action notes by the text they replace. A missing text stays as written. The page can read the same block for its own texts: `JSON.parse(document.getElementById("dashhub").textContent).translations[dashhub.lang]`.

| type     | extra keys                                                                               | panel field                                | page value                      | default when missing or invalid                     |
| -------- | ---------------------------------------------------------------------------------------- | ------------------------------------------ | ------------------------------- | --------------------------------------------------- |
| `text`   |                                                                                          | text box                                   | string, max 500                 | `""`                                                |
| `number` | `min` `max` `step`                                                                       | slider if `min` and `max`, else number box | number clamped to min/max       | `min` or `0`                                        |
| `bool`   |                                                                                          | switch                                     | boolean                         | `false`                                             |
| `select` | `options`: `["a",...]` or `[["value","Label"],...]`, max 50, value max 500, label max 60 | dropdown                                   | chosen value                    | first option (no valid option: setting dropped)     |
| `color`  |                                                                                          | swatches with Auto                         | CSS color string, `""` for Auto | `""`, so write `settings.c \|\| "var(--accent-hi)"` |
| `path`   |                                                                                          | variable picker                            | variable name (also shared)     | `""`. Value: `state[settings.key]`                  |

## Theme

CSS variables on `:root`, live updated (accent may follow album art, theme, light/dark, the tile's own colours and active look): `--text` `--text-2` `--icon` `--accent` `--accent-hi` `--on-accent` `--tile` `--tile-bg` `--raise` `--ground` `--line`, plus `--ts` (text size scale, number).

- Text size: `font-size: calc(14px * var(--ts))` follows the widget's Text size setting.

- MUST use these instead of fixed colors (fixed colors only for semantic states like warning red).
- Body is transparent, tile background (colour, opacity, photo) shows through. `transparent:true` removes the tile background and its blur: the page sits on the deck. Check `dashhub.tile.transparent` to add your own backdrop when needed.
- NEVER paint a full opaque background on `body` unless the design needs it: it hides the owner's background choice.
- Canvas or JS colors: read `theme` (third arg) and `tile` (fourth arg) from `dashhub.on` and redraw on change.

## Sizing and layout

- Page fills the tile: `html,body{height:100%}`. Tile pixel size varies with screen (old phones, tablets, Nest Hub 1024x600) and grid span.
- MUST: root element `height:100%; box-sizing:border-box`, flex or grid, `min-width:0`, text ellipsis, `clamp()`/`%`/`min()` sizes, no fixed px width for the whole layout.
- Touch targets at least 44px. Reset `button` with `border:0;background:none;color:inherit;font:inherit`.
- Elements with an `id` are globals (`title.textContent`). NEVER rely on that for ids that collide with window props (`name`, `status`, `top`, `parent`, `length`, `close`, `open`): use `document.getElementById`.

## Performance

- Targets include old Android phones. Update DOM in `dashhub.on`, not in a tight loop. Timers at 500 ms or slower, `requestAnimationFrame` only while animating. Prefer CSS transitions. No heavy libraries when a few lines do it.
- `dashhub.on` fires on every shared variable change: keep it cheap, set `textContent`, not `innerHTML`.

## Minimal example

```html
<button id="card"><b id="t">Nothing playing</b><span id="a"></span></button>
<style>
	#card {
		display: grid;
		align-content: center;
		gap: 4px;
		width: 100%;
		height: 100%;
		padding: 16px;
		box-sizing: border-box;
		border: 0;
		background: none;
		color: inherit;
		font: inherit;
		text-align: left;
	}
	b {
		font-size: 20px;
	}
	span {
		color: var(--text-2);
	}
</style>
<script>
	dashhub.on((s) => {
		t.textContent = s["media.title"] || "Nothing playing";
		a.textContent = s["media.artist"] ?? "";
	});
	card.onclick = () => dashhub.press();
</script>
<script type="application/json" id="dashhub">
	{ "actions": [{ "do": "media.toggle", "note": "Play or pause" }] }
</script>
```

## Settings + state example (gauge, per button actions pattern: `onclick="dashhub.press(2)"`)

```html
<div class="g">
	<svg viewBox="0 0 120 64">
		<path class="k" d="M10 58A50 50 0 0 1 110 58" pathLength="100" />
		<path id="arc" d="M10 58A50 50 0 0 1 110 58" pathLength="100" /></svg
	><b id="val">?</b><span id="cap"></span>
</div>
<style>
	.g {
		display: grid;
		place-items: center;
		align-content: center;
		height: 100%;
		padding: 12px;
		box-sizing: border-box;
	}
	svg {
		width: min(100%, 220px);
	}
	path {
		fill: none;
		stroke-width: 10;
		stroke-linecap: round;
	}
	.k {
		stroke: var(--raise);
	}
	#arc {
		stroke-dasharray: 0 100;
		transition: stroke-dasharray 0.4s;
	}
	b {
		margin-top: -1.4em;
		font-size: 28px;
		font-variant-numeric: tabular-nums;
	}
	span {
		color: var(--text-2);
	}
</style>
<script>
	dashhub.on((s, c) => {
		const raw = s[c.source],
			n = Number(raw?.value ?? raw),
			ok = raw != null && Number.isFinite(n);
		const pct = ok ? Math.min(Math.max((n / (c.max || 100)) * 100, 0), 100) : 0;
		arc.style.strokeDasharray = pct + " 100";
		arc.style.stroke = pct > c.warn ? "#ef6b5b" : c.color || "var(--accent-hi)";
		val.textContent = ok ? Math.round(n) : "?";
		cap.textContent = c.label;
	});
</script>
<script type="application/json" id="dashhub">
	{
		"settings": [
			{ "key": "source", "label": "Variable", "type": "path", "default": "system.cpu" },
			{ "key": "label", "label": "Name", "type": "text", "default": "CPU" },
			{ "key": "max", "label": "Full scale", "type": "number", "default": 100 },
			{ "key": "warn", "label": "Warn above (%)", "type": "number", "default": 85, "min": 0, "max": 100, "step": 5 },
			{ "key": "color", "label": "Arc color", "type": "color", "default": "" }
		]
	}
</script>
```

## Sharing (widget code)

Pasteable JSON (editor paste, or `.json` file, max 256 KB):

```json
{
	"dashhub_widget": 1,
	"name": "CPU gauge",
	"widget": { "type": "html", "w": 4, "h": 4, "html": "<div>...</div>", "settings": {}, "paths": [], "actions": [], "transparent": false },
	"needs": []
}
```

- `name` max 60. `needs`: extension ids the widget or its actions require (core actions need none). `w`/`h` clamped 1 to 24, default 2.
- Import strips `id x y machine review off shared allow share grants refused soundWhere anyway`, sets `shared:true`, runs the page 3 s in a hidden no network frame and lists every address it tried plus every URL literal in the code. User clicks `Trust and add` to approve them.
- Publish: https://dashhub.alexistb.com/share?kind=widget (account, 10 shares per day, public at once). Description takes Markdown: list actions to switch on, origins to allow, settings. New versions show in the store `Updates`, keeping user settings, allowed origins and actions.
- NEVER put secrets, tokens, personal names or LAN addresses in shared code.

## Common errors

| Symptom                     | Cause                                                                                                           |
| --------------------------- | --------------------------------------------------------------------------------------------------------------- |
| Value always `undefined`    | Name built dynamically, typo, name in `denied`, extension off, or read before first state (use `dashhub.on`).   |
| Blank tile                  | Script error (stops that script, errors in `on` callbacks go to the browser console). Large editor lists problems with line numbers. |
| Tap does nothing            | In editor preview, no actions added, action switched off, `press(n)` beyond list.                               |
| `SecurityError` on storage  | Opaque origin. Use `dashhub.save()`.                                                                         |
| Shared widget loads nothing | Origin not in `allow`, API without CORS, or external font/image. Inline assets.                                 |
| Settings missing in panel   | Invalid JSON, wrong `id`/`type` on the block, bad `key`, unknown `type`, select without options.                |
| Manifest not applied        | Only the first `id="dashhub"` block counts.                                                                     |

## Checklist

- [ ] Body only, no `<html>`/`<head>`.
- [ ] Root fills tile (`height:100%`, `box-sizing:border-box`), no overflow at small sizes.
- [ ] Colors from `var(--...)`, text on accent uses `--on-accent`.
- [ ] Every variable name is a whole string literal, all reads have a fallback.
- [ ] All rendering inside `dashhub.on`. Time math with `dashhub.now()`.
- [ ] Manifest is valid JSON with `type="application/json" id="dashhub"`, keys valid, actions in stored format.
- [ ] `press(n)` indexes match the `actions` order.
- [ ] No browser storage (`dashhub.save()` instead), no alerts, popups, forms. No external assets unless documented as origins to allow.
- [ ] New bridge members tested before use, with a fallback.
- [ ] Timers 500 ms or slower, no heavy libraries.
