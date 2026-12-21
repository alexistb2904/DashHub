import { Link } from "react-router";
import { env } from "../../../server/env";
import { DocCodeBlock } from "../../components/DocCodeBlock";
import { DocPage, DocTable } from "../../components/DocPage";
import { Icon } from "../../components/Icon";
import { article, crumbs, howTo, seo } from "../../seo";
import type { Route } from "./+types/custom-html";

const QUICK = `<button id="card">
  <b id="title">Nothing playing</b>
  <span id="artist"></span>
</button>
<style>
  #card {
    display: grid; align-content: center; gap: 4px;
    width: 100%; height: 100%; padding: 16px; box-sizing: border-box;
    border: 0; background: none; color: inherit; font: inherit; text-align: left;
  }
  b { font-size: 20px; }
  span { color: var(--text-2); }
</style>
<script>
  dashhub.on((s) => {
    title.textContent = s["media.title"] || "Nothing playing";
    artist.textContent = s["media.artist"] ?? "";
  });
  card.onclick = () => dashhub.press();
</script>
<script type="application/json" id="dashhub">
  { "actions": [{ "do": "media.toggle", "note": "Play or pause" }] }
</script>`;

const ON = `dashhub.on((s, settings) => {
  title.textContent = s["media.title"] ?? "";
});`;

const MANIFEST = `<script type="application/json" id="dashhub">
{
  "actions": [
    { "do": "media.toggle", "note": "Play or pause" }
  ],
  "settings": [
    { "key": "source", "label": "Variable", "type": "path", "default": "system.cpu" },
    { "key": "warn", "label": "Warn above", "type": "number", "default": 90, "min": 0, "max": 100 },
    { "key": "style", "label": "Style", "type": "select", "default": "ring", "options": [["ring", "Ring"], ["bar", "Bar"]] }
  ]
}
</script>`;

const PERMISSIONS = `<script type="application/json" id="dashhub">
{
  "permissions": ["webrtc"]
}
</script>`;

const PLAYER = `<div class="player">
  <div class="names">
    <b id="title">Nothing playing</b>
    <span id="artist"></span>
  </div>
  <div class="bar"><i id="fill"></i></div>
  <div class="keys">
    <button aria-label="Previous" onclick="dashhub.press(1)"><svg viewBox="0 0 24 24"><path d="M6 5h2v14H6zM20 5v14L9 12z"/></svg></button>
    <button aria-label="Play or pause" onclick="dashhub.press(2)"><svg viewBox="0 0 24 24"><path id="icon" d="M7 4v16l13-8z"/></svg></button>
    <button aria-label="Next" onclick="dashhub.press(3)"><svg viewBox="0 0 24 24"><path d="M16 5h2v14h-2zM4 5v14l11-7z"/></svg></button>
  </div>
</div>
<style>
  .player { display: grid; grid-template-rows: 1fr auto auto; gap: 12px; height: 100%; padding: 14px; box-sizing: border-box; }
  .names { display: grid; align-content: center; gap: 2px; min-width: 0; }
  .names * { overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
  b { font-size: 18px; }
  span { color: var(--text-2); }
  .bar { height: 4px; border-radius: 2px; background: var(--raise); overflow: hidden; }
  #fill { display: block; width: 0; height: 100%; background: var(--accent-hi); }
  .keys { display: flex; justify-content: center; gap: 8px; }
  button { width: 48px; height: 48px; border: 0; border-radius: 12px; background: var(--raise); color: var(--text); }
  button:active { background: var(--accent); color: var(--on-accent); }
  svg { width: 24px; height: 24px; fill: currentColor; }
</style>
<script>
  let last = {};
  dashhub.on((s) => {
    last = s;
    title.textContent = s["media.title"] || "Nothing playing";
    artist.textContent = s["media.artist"] ?? "";
    icon.setAttribute("d", s["media.playing"] ? "M6 5h4v14H6zM14 5h4v14h-4z" : "M7 4v16l13-8z");
  });
  setInterval(() => {
    const length = last["media.dur"] || 0;
    const played = (last["media.pos"] || 0) + (last["media.playing"] ? dashhub.now() / 1000 - last["media.at"] : 0);
    fill.style.width = length ? Math.min(played / length, 1) * 100 + "%" : "0";
  }, 500);
</script>
<script type="application/json" id="dashhub">
{
  "actions": [
    { "do": "media.prev", "note": "Previous track" },
    { "do": "media.toggle", "note": "Play or pause" },
    { "do": "media.next", "note": "Next track" }
  ]
}
</script>`;

const GAUGE = `<div class="gauge">
  <svg viewBox="0 0 120 64" aria-hidden="true">
    <path class="track" d="M10 58 A50 50 0 0 1 110 58" pathLength="100" />
    <path id="arc" d="M10 58 A50 50 0 0 1 110 58" pathLength="100" />
  </svg>
  <b id="reading">?</b>
  <span id="caption"></span>
</div>
<style>
  .gauge { display: grid; place-items: center; align-content: center; height: 100%; padding: 12px; box-sizing: border-box; }
  svg { width: min(100%, 220px); }
  path { fill: none; stroke-width: 10; stroke-linecap: round; }
  .track { stroke: var(--raise); }
  #arc { stroke-dasharray: 0 100; transition: stroke-dasharray 0.4s; }
  b { margin-top: -1.4em; font-size: 28px; font-variant-numeric: tabular-nums; }
  span { color: var(--text-2); }
</style>
<script>
  dashhub.on((s, settings) => {
    const raw = s[settings.source];
    const n = Number(raw?.value ?? raw);
    const known = raw != null && Number.isFinite(n);
    const pct = known ? Math.min(Math.max((n / (settings.max || 100)) * 100, 0), 100) : 0;
    arc.style.strokeDasharray = pct + " 100";
    arc.style.stroke = pct > settings.warn ? "#ef6b5b" : settings.color || "var(--accent-hi)";
    reading.textContent = known ? Math.round(n) : "?";
    caption.textContent = settings.label;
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
</script>`;

const THEME = `dashhub.on((s, settings, theme) => {
  ctx.fillStyle = theme.accent;
  document.body.classList.toggle("light", theme.mode === "light");
});`;

const POSITION = `const played = s["media.pos"] + (s["media.playing"] ? dashhub.now() / 1000 - s["media.at"] : 0);`;

const TITLE = "Custom HTML widgets in DashHub";
const DESCRIPTION =
	"Build your own DashHub widget in HTML, CSS and JavaScript. Read live variables such as the playing track, run actions on a tap, give the widget its own settings and match the deck's colors.";

const STEPS = [
	{ name: "Add the widget", text: "In the DashHub editor, open the library, go to Essentials and add Custom HTML to a page." },
	{ name: "Paste your code", text: "In the widget's settings, replace the code under HTML, CSS and JavaScript with your own. The tile updates as you type." },
	{ name: "Read a variable", text: "Write a variable's full name in quotes, such as dashhub.state[\"media.title\"]. DashHub shares it with the page on its own." },
	{ name: "Declare an action", text: "Add a JSON block with the id dashhub that lists the actions. The editor lists them and adds them when you click Add these actions, then dashhub.press() runs them." },
	{ name: "Try it on a screen", text: "The editor ignores taps on the page. Tap the tile on a phone, a tablet or another screen to run the action." },
];

export const loader = () => ({ origin: env.publicUrl });

export function meta({ loaderData: data }: Route.MetaArgs) {
	const origin = data?.origin ?? "";
	return seo({
		title: TITLE,
		description: DESCRIPTION,
		origin,
		path: "/docs/custom-html",
		type: "article",
		jsonLd: [
			article(origin, { title: TITLE, description: DESCRIPTION, path: "/docs/custom-html" }),
			howTo("Make a custom HTML widget in DashHub", STEPS, "PT5M"),
			crumbs(origin, [
				["DashHub", "/"],
				["Docs", "/docs"],
				["Custom HTML", "/docs/custom-html"],
			]),
		],
	});
}

export default function CustomHtmlGuide() {
	return (
		<DocPage
			crumb="Custom HTML"
			title="Make your own widget in HTML"
			lede="When no widget shows what you want, write one. A Custom HTML widget runs your HTML, CSS and JavaScript on a tile. It reads the DashHub variables you share with it, has settings like a built-in widget, and runs actions on the PC when someone taps it."
			toc={[
				["start", "Your first widget"],
				["how", "How it fits together"],
				["values", "Read variables"],
				["press", "Run actions"],
				["manifest", "Declare actions and settings"],
				["colors", "Match the deck's colors"],
				["examples", "Examples"],
				["api", "Page API"],
				["settings", "Setting types"],
				["editor", "The large editor"],
				["safety", "Sandbox and network"],
				["share", "Share and update"],
				["web", "Show a web page instead"],
				["trouble", "If something goes wrong"],
			]}
		>
			<h2 id="start">Your first widget</h2>
			<p>This takes about two minutes and gives you a tile that shows the song playing on the PC and plays or pauses it when you tap it.</p>
			<ol>
				<li>
					Open the editor, then the library on the left. In the <strong>Essentials</strong> section, click <strong>Custom HTML</strong> to add it to the page, or
					drag it where you want it. It needs no extension.
				</li>
				<li>
					Click <strong>Copy</strong> below, then replace the code under <strong>HTML, CSS and JavaScript</strong> in the widget settings.
					<DocCodeBlock language="HTML">{QUICK}</DocCodeBlock>
				</li>
				<li>
					The tile shows the song at once. Under <strong>Actions run by dashhub.press()</strong>, the editor lists <em>Play or pause</em>, read from the last
					block of the code. Click <strong>Add these actions</strong>.
				</li>
				<li>Tap the tile on a phone, a tablet or any other screen showing the page. The music pauses. Taps in the editor do nothing, on purpose.</li>
			</ol>
			<p>
				The code is a page body: tags, a <code>{"<style>"}</code> block and a <code>{"<script>"}</code> block, in any order. DashHub adds the{" "}
				<code>{"<html>"}</code> and <code>{"<head>"}</code>, removes the margins and makes the page fill the tile. The body is transparent and already uses the
				deck's text color and the system font.
			</p>

			<h2 id="how">How it fits together</h2>
			<ol className="api-flow" aria-label="From your code to the PC">
				<li>
					<strong>Code</strong>
					<span>Your HTML, CSS and JavaScript, saved in the widget on the PC.</span>
				</li>
				<li>
					<strong>Variables</strong>
					<span>DashHub sends the variables you share, then again each time one changes.</span>
				</li>
				<li>
					<strong>Page</strong>
					<span>Runs in a closed frame on the tile, in the deck's colors.</span>
				</li>
				<li>
					<strong>Actions</strong>
					<span>
						A tap calls <code>dashhub.press()</code> and the PC runs the widget's actions.
					</span>
				</li>
			</ol>

			<h2 id="values">Read variables</h2>
			<p>
				The page gets DashHub's variables in <code>dashhub.state</code>, each under its full name. Read them with <code>dashhub.on</code>: it calls your function
				right away, then again after every change, so the page is never out of date.
			</p>
			<DocCodeBlock language="JavaScript">{ON}</DocCodeBlock>
			<h3>Which variables reach the page</h3>
			<ul>
				<li>
					The ones your code writes in quotes as a full name, such as <code>{'s["media.title"]'}</code>. DashHub finds them in the code, there's nothing to set.
				</li>
				<li>
					The ones you add under <strong>State shared with the page</strong> in the widget's settings.
				</li>
				<li>
					The ones picked in a <a href="#settings">path setting</a> of the widget.
				</li>
			</ul>
			<p>
				Nothing else reaches the page. <strong>State shared with the page</strong> lists all of them, and the ones found in the code are marked{" "}
				<em>from the code</em>. Click one to stop sharing it: it stays in the list crossed out, and the page gets <code>undefined</code> for it. Click it again to
				share it again.
			</p>
			<p className="note">
				<Icon name="info" size={18} />
				<span>
					<strong>Write names whole.</strong> DashHub can't spot a name your code builds from pieces, such as <code>{'s["push." + key]'}</code>. Add those under{" "}
					<strong>State shared with the page</strong> yourself.
				</span>
			</p>
			<h3>Find a variable's name</h3>
			<p>
				Click <strong>Insert a variable</strong> in the <a href="#editor">large editor</a>, or <strong>Add</strong> under <strong>State shared with the page</strong>.
				Both list every variable DashHub has right now, grouped by extension, with its current value. Type to search: <code>media</code>, <code>system</code> or{" "}
				<code>weather</code> narrows the list fast. A few that often help:
			</p>
			<DocTable label="Shared variables">
				<thead>
					<tr>
						<th>Name</th>
						<th>What it holds</th>
					</tr>
				</thead>
				<tbody>
					<tr>
						<td>
							<code>media.title</code>, <code>media.artist</code>, <code>media.app</code>, <code>media.playing</code>
						</td>
						<td>What's playing on the PC, the app playing it, and whether it's playing or paused</td>
					</tr>
					<tr>
						<td>
							<code>media.pos</code>, <code>media.dur</code>, <code>media.at</code>
						</td>
						<td>
							The position in the track and its length, in seconds, and when the position was read. See <a href="#clock">Follow a position in time</a>.
						</td>
					</tr>
					<tr>
						<td>
							<code>system.cpu</code>, <code>system.ram</code>
						</td>
						<td>The PC's processor and memory use, in percent</td>
					</tr>
					<tr>
						<td>
							<code>push.temperature</code>
						</td>
						<td>
							A value a script sent to the key <code>temperature</code>, as an object with <code>value</code>, <code>unit</code>, <code>level</code> and{" "}
							<code>at</code>. See <Link to="/docs/webhooks">webhooks</Link>.
						</td>
					</tr>
					<tr>
						<td>
							<code>api.weather</code>
						</td>
						<td>
							What you kept from an <Link to="/docs/api-requests">API request</Link> named <code>weather</code>
						</td>
					</tr>
				</tbody>
			</DocTable>
			<p>The list depends on the extensions you turned on. A variable with no value yet comes through as <code>undefined</code>, so plan a fallback.</p>

			<h2 id="press">Run actions</h2>
			<p>
				The actions the page may run are listed under <strong>Actions run by dashhub.press()</strong>: change the volume, open an app, start a sequence. Call{" "}
				<code>dashhub.press()</code> from your page, usually in a click handler, to run the whole list, the same as pressing a button.
			</p>
			<p>
				To give each button of your page its own job, pass a number. <code>dashhub.press(1)</code> runs only the first action, <code>dashhub.press(2)</code> only
				the second. A number with no action behind it does nothing.
			</p>
			<p>
				The page can't send a value with the call or run an action that isn't in the list, so it can never do more than you set. If the code calls{" "}
				<code>dashhub.press()</code> and the widget has no action yet, the editor says so under the list.
			</p>
			<p className="note">
				<Icon name="info" size={18} />
				<span>
					<strong>Test taps on a screen.</strong> The editor ignores <code>dashhub.press()</code>, so you can click around the preview safely. Tap the tile on a
					phone, a tablet or the Nest Hub instead.
				</span>
			</p>

			<h2 id="manifest">Declare actions and settings</h2>
			<p>
				Your code can say what it needs in a JSON block. Someone who pastes it then gets a ready widget, with its actions in place and its own settings in the
				panel. Put the block anywhere in the code:
			</p>
			<DocCodeBlock language="HTML">{MANIFEST}</DocCodeBlock>
			<p>
				DashHub reads the block as plain text and never runs it. Only the first block with the id <code>dashhub</code> counts, and a block that isn't valid JSON is
				ignored.
			</p>
			<h3>actions</h3>
			<p>
				Each entry is an action, written the way DashHub stores it: <code>do</code> names it, the other fields are its options, and <code>note</code> is shown next
				to it. To get an action's exact fields, set it up on a button, <Link to="/docs/widgets">copy the button as code</Link> and take its action from there.
			</p>
			<ul>
				<li>
					The editor shows what the code asks for: each action with its extension, its options and its note. Nothing is added until you click{" "}
					<strong>Add these actions</strong>, or <strong>Use these actions</strong> when the widget already has some.
				</li>
				<li>Changing a note afterwards doesn't bring the notice back. Changing an action or its options does.</li>
			</ul>
			<p className="note">
				<Icon name="shield" size={18} />
				<span>
					<strong>Actions that can change your PC arrive turned off.</strong> Commands, power, keyboard shortcuts, opening apps and the like stay off until you
					check them in the widget's actions and switch them on.
				</span>
			</p>
			<h3>settings</h3>
			<p>
				Each entry becomes a field under <strong>Widget settings</strong>, like the fields of a built-in widget. The page reads the values in{" "}
				<code>dashhub.settings</code>, under each <code>key</code>, and <code>dashhub.on</code> passes them as its second argument, again each time one changes.
				The types and limits are in <a href="#settings">Setting types</a>.
			</p>
			<h3 id="permissions">permissions</h3>
			<p>
				A widget that someone else shared can't use WebRTC, the browser feature behind calls and live streams, because WebRTC can send data to any server. If
				your widget needs it, ask for it:
			</p>
			<DocCodeBlock language="HTML">{PERMISSIONS}</DocCodeBlock>
			<p>
				Whoever adds the widget sees the request in the editor and picks <strong>Allow</strong> or <strong>Not now</strong>. WebRTC works only after they
				allow it, and they can turn it off again later. <code>webrtc</code> is the only permission for now, and any other entry is ignored. Your own widget
				doesn't need to ask.
			</p>

			<h2 id="colors">Match the deck's colors</h2>
			<p>
				The page gets the deck's colors as CSS variables. Use them instead of fixed colors and the widget follows the deck, theme changes included.
			</p>
			<DocTable label="Theme colors">
				<tbody>
					<tr>
						<td>
							<code>var(--text)</code>, <code>var(--text-2)</code>
						</td>
						<td>Main text and quieter text</td>
					</tr>
					<tr>
						<td>
							<code>var(--accent)</code>, <code>var(--accent-hi)</code>, <code>var(--on-accent)</code>
						</td>
						<td>The accent, its lighter shade, and the text that goes on top of it</td>
					</tr>
					<tr>
						<td>
							<code>var(--tile)</code>, <code>var(--raise)</code>, <code>var(--ground)</code>, <code>var(--line)</code>
						</td>
						<td>Tile background, raised parts, page background and borders</td>
					</tr>
					<tr>
						<td>
							<code>var(--icon)</code>, <code>var(--tile-bg)</code>
						</td>
						<td>The icon color and the background picked for this widget, or the deck's when none is</td>
					</tr>
					<tr>
						<td>
							<code>var(--ts)</code>
						</td>
						<td>The widget's Text size as a number, 1 by default: <code>font-size: calc(14px * var(--ts))</code></td>
					</tr>
				</tbody>
			</DocTable>
			<p>
				These variables are read inside the widget's own tile, so a text or icon color picked for this widget, or set by one of its conditional looks,
				replaces the deck's. They also change while the page runs, without a reload, when the accent follows the album cover or when the theme or the light and
				dark mode change. The page itself is transparent, so the tile's background (its color, opacity or photo) shows through. Turn on{" "}
				<strong>Transparent background</strong> to remove that background too, and the widget sits directly on the deck.
			</p>
			<p>
				To use the colors in JavaScript, in a canvas for example, read <code>dashhub.theme</code>. It holds <code>accent</code>, <code>accent_hi</code>,{" "}
				<code>on_accent</code>, <code>text</code>, <code>text_2</code>, <code>icon</code>, <code>tile</code>, <code>tile_bg</code>, <code>raise</code>,{" "}
				<code>ground</code> and <code>line</code>, each as <code>rgb()</code> (<code>rgba()</code> for a see-through color), and <code>mode</code>,{" "}
				<code>"light"</code> or <code>"dark"</code>. <code>dashhub.on</code> passes it as its third argument whenever it changes:
			</p>
			<DocCodeBlock language="JavaScript">{THEME}</DocCodeBlock>
			<p>
				To see how the widget was set up, read <code>dashhub.tile</code>. <code>dashhub.on</code> passes it as its fourth argument.
			</p>
			<DocTable label="Tile settings">
				<tbody>
					<tr>
						<td>
							<code>transparent</code>
						</td>
						<td><code>true</code> when <strong>Transparent background</strong> is on</td>
					</tr>
					<tr>
						<td>
							<code>own_background</code>, <code>own_text_color</code>, <code>own_icon_color</code>
						</td>
						<td>
							<code>true</code> when a color was picked for this widget or set by its conditional look. The color itself is in <code>dashhub.theme</code>, as{" "}
							<code>tile_bg</code>, <code>text</code> and <code>icon</code>
						</td>
					</tr>
					<tr>
						<td>
							<code>photo</code>
						</td>
						<td>
							<code>true</code> when the tile has a background photo
						</td>
					</tr>
					<tr>
						<td>
							<code>text_size</code>
						</td>
						<td>The Text size, as 0.85, 1, 1.2 or 1.45</td>
					</tr>
					<tr>
						<td>
							<code>opacity</code>, <code>corners</code>
						</td>
						<td>The values picked, or <code>null</code></td>
					</tr>
					<tr>
						<td>
							<code>look</code>, <code>look_name</code>
						</td>
						<td>The position, counting from 1, and the name of the conditional look that applies right now, or <code>null</code> when none does</td>
					</tr>
				</tbody>
			</DocTable>

			<h2 id="examples">Examples</h2>
			<h3>A player with its own keys</h3>
			<p>
				Three buttons, each running its own action with <code>dashhub.press(n)</code>, and a progress bar that moves on the PC's clock. The bar updates twice a
				second, which stays light on an old phone.
			</p>
			<DocCodeBlock language="HTML">{PLAYER}</DocCodeBlock>
			<h3>A gauge you set up from the panel</h3>
			<p>
				This one has no action and five settings. Pick any variable under <strong>Variable</strong>, such as <code>system.cpu</code> or a webhook value: the gauge reads it, and{" "}
				<strong>Warn above</strong> shows as a slider because it has a <code>min</code> and a <code>max</code>. <strong>Arc color</strong> left on Auto uses the
				deck's accent.
			</p>
			<DocCodeBlock language="HTML">{GAUGE}</DocCodeBlock>
			<p>
				In these examples, elements are reached by their <code>id</code>, such as <code>title.textContent</code>, which keeps short scripts short. An id that
				matches a built-in name like <code>name</code>, <code>status</code> or <code>top</code> doesn't work that way: use{" "}
				<code>document.getElementById</code> for those.
			</p>

			<h2 id="api">Page API</h2>
			<p>
				Every page gets a <code>dashhub</code> object before your code runs.
			</p>
			<DocTable label="Page API">
				<thead>
					<tr>
						<th>Name</th>
						<th>What it does</th>
					</tr>
				</thead>
				<tbody>
					<tr>
						<td>
							<code>dashhub.state</code>
						</td>
						<td>
							The shared variables, each under its full name: <code>{'dashhub.state["media.title"]'}</code>. Empty until the first update, a moment after the page
							loads.
						</td>
					</tr>
					<tr>
						<td>
							<code>dashhub.on(fn)</code>
						</td>
						<td>
							Calls <code>fn(state, settings, theme, tile)</code> right away, then after every change to a shared variable, a setting, the screen's colors or
							the widget's look.
						</td>
					</tr>
					<tr>
						<td>
							<code>dashhub.settings</code>
						</td>
						<td>The values of the settings the code declares, by key.</td>
					</tr>
					<tr>
						<td>
							<code>dashhub.theme</code>
						</td>
						<td>
							The tile's colors as <code>rgb()</code> values, plus <code>mode</code>, which is <code>"light"</code> or <code>"dark"</code>. See{" "}
							<a href="#colors">Match the deck's colors</a>.
						</td>
					</tr>
					<tr>
						<td>
							<code>dashhub.tile</code>
						</td>
						<td>
							How the widget's tile was set up: transparent background, colors, text size, opacity, corners and the conditional look in use.
						</td>
					</tr>
					<tr>
						<td>
							<code>dashhub.press()</code>
						</td>
						<td>Runs all the widget's actions, in order.</td>
					</tr>
					<tr>
						<td>
							<code>dashhub.press(n)</code>
						</td>
						<td>
							Runs only the action at position <code>n</code>, counting from 1. No value can be sent with it.
						</td>
					</tr>
					<tr>
						<td>
							<code>dashhub.now()</code>
						</td>
						<td>The PC's clock, in milliseconds.</td>
					</tr>
				</tbody>
			</DocTable>
			<h3 id="clock">Follow a position in time</h3>
			<p>
				Some variables are tied to a moment. <code>media.pos</code> is the position in the track at the moment <code>media.at</code>, in seconds on the PC's clock.
				A phone or a tablet rarely has exactly the PC's time, so use <code>dashhub.now()</code> where you would write <code>Date.now()</code>:
			</p>
			<DocCodeBlock language="JavaScript">{POSITION}</DocCodeBlock>
			<p>Every screen then shows the same position, and the page needs no update between two changes.</p>

			<h2 id="settings">Setting types</h2>
			<DocTable label="Setting types">
				<thead>
					<tr>
						<th>Type</th>
						<th>Field in the panel</th>
						<th>What the page gets</th>
					</tr>
				</thead>
				<tbody>
					<tr>
						<td>
							<code>text</code>
						</td>
						<td>A text box</td>
						<td>A string, up to 500 characters</td>
					</tr>
					<tr>
						<td>
							<code>number</code>
						</td>
						<td>
							A number box, or a slider when <code>min</code> and <code>max</code> are both set. <code>step</code> sets the slider's step (1 by default).
						</td>
						<td>A number, kept between <code>min</code> and <code>max</code></td>
					</tr>
					<tr>
						<td>
							<code>bool</code>
						</td>
						<td>A switch</td>
						<td>
							<code>true</code> or <code>false</code>
						</td>
					</tr>
					<tr>
						<td>
							<code>select</code>
						</td>
						<td>
							A list of choices from <code>options</code>: strings, or <code>[value, label]</code> pairs, up to 50
						</td>
						<td>The chosen value</td>
					</tr>
					<tr>
						<td>
							<code>color</code>
						</td>
						<td>Text color swatches, with Auto first</td>
						<td>
							A CSS color, or an empty string for Auto: use your own default, as in <code>{'settings.color || "var(--accent-hi)"'}</code>
						</td>
					</tr>
					<tr>
						<td>
							<code>path</code>
						</td>
						<td>The variable picker</td>
						<td>
							A variable's name, which is also shared with the page. Read its value with <code>s[settings.source]</code>.
						</td>
					</tr>
				</tbody>
			</DocTable>
			<p>
				Each setting has a <code>key</code>, a <code>label</code>, a <code>type</code> and a <code>default</code>. Without a default, a number starts at its{" "}
				<code>min</code> or 0, a switch is off, a select takes its first option, and the rest start empty.
			</p>
			<h3>Limits</h3>
			<ul>
				<li>Up to 32 actions and 24 settings. Entries past that are dropped.</li>
				<li>
					A <code>key</code> starts with a letter and holds only letters, digits and <code>_</code>, up to 32 characters. Each key is used once.
				</li>
				<li>
					A <code>label</code> holds up to 60 characters and a <code>note</code> up to 200. A setting without a label shows its key.
				</li>
				<li>An entry DashHub can't read is skipped, and the rest of the block still works.</li>
			</ul>

			<h2 id="editor">The large editor</h2>
			<p>
				The field in the settings panel is small. Click <strong>Open the large editor</strong> under it to edit the code in a window that takes most of the screen.
			</p>
			<ul>
				<li>Line numbers sit on the left, and long lines scroll instead of wrapping.</li>
				<li>
					<kbd>Tab</kbd> indents the line or the selected lines, <kbd>Shift</kbd>+<kbd>Tab</kbd> removes one level, and <kbd>Enter</kbd> keeps the indent of the
					line, one step further after an opening tag or a brace.
				</li>
				<li>
					<strong>Format</strong> puts each tag on its own line and indents by depth. The inside of <code>{"<script>"}</code> and <code>{"<style>"}</code> is kept
					as you wrote it, only moved to the right depth.
				</li>
				<li>
					<strong>Insert a variable</strong> lists every DashHub variable with its current value, and writes the one you pick where the cursor is.
				</li>
				<li>
					<strong>Preview</strong> shows the widget on the right, at the tile's proportions, a moment after you stop typing. DashHub remembers whether you left it
					on.
				</li>
				<li>Problems show under the code with their line: a tag never closed, a brace too many, a JavaScript error.</li>
			</ul>
			<p>
				There's no syntax coloring, so the editor stays fast on small PCs. Every change is saved as you type, so <strong>Done</strong> only closes the window.
			</p>

			<h2 id="safety">Sandbox and network</h2>
			<p>Your code runs in a sandboxed frame with no origin of its own, cut off from DashHub:</p>
			<ul>
				<li>It has no local storage and no cookies, and can't reach the deck, the other widgets or the PC.</li>
				<li>It only sees the variables you share and only runs the actions in its list.</li>
				<li>Only the PC can change the code, from the editor, like the rest of the deck.</li>
			</ul>
			<h3>Your own code</h3>
			<p>
				Code you type or paste in the <strong>HTML, CSS and JavaScript</strong> field is yours. It can load scripts, images and fonts from the internet like any
				web page. It can also call a web API, as long as the API sends CORS headers that allow any origin, since the page has none. It can use WebRTC too. The
				limits below only apply to code from someone else.
			</p>
			<h3>Code from someone else</h3>
			<p>
				A widget added from the market, or pasted as widget code, starts with no address approved. Before you add it, DashHub tries it in a hidden frame, and the
				notice lists the addresses it tried to reach and the variables it reads. The browser then blocks its requests to any address you haven't approved, and
				to DashHub itself. Its API calls also need CORS headers. <Link to="/docs/widgets#html">Custom HTML in shared code</Link> explains each step.
			</p>
			<p>
				WebRTC is off for shared code as well, because it could send data to any server. A widget that needs it{" "}
				<a href="#permissions">asks for it</a>, and the editor shows you the request: it stays off until you click <strong>Allow</strong>. While it's off, the
				widget also can't open frames inside its page, and <code>javascript:</code> links do nothing.
			</p>
			<p>
				The variables you share still matter most. Stop sharing any variable that looks private before you use code from someone you don't know.
			</p>
			<p>
				A profile you import can contain Custom HTML widgets too. Read their code before you use the profile, the same way you'd read a script before running it.
			</p>

			<h2 id="share">Share and update</h2>
			<p>
				To share a widget, copy it as code and post it on <Link to="/share?kind=widget">the sharing page</Link>. The steps are in{" "}
				<Link to="/docs/widgets#share">Copy and share widgets</Link>. Add a description there: it takes Markdown, so you can list the steps, the actions to switch
				on, the addresses to allow and the settings to change. Each time you post a new version, a <strong>What changed</strong> note tells people what's new.
			</p>
			<p>
				Widgets and themes added from the market remember their version. When the author posts a new one, DashHub shows it in the store's{" "}
				<strong>Updates</strong> section. Updating keeps your settings, the addresses you approved and your actions.
			</p>

			<h2 id="web">Show a web page instead</h2>
			<p>
				To show an existing site rather than your own code, use the <strong>Web page</strong> widget, in the <strong>Websites</strong> section of the library. It
				takes an address, a zoom level and a reload interval. A Custom HTML widget set to a web page in an older version of DashHub becomes a Web page widget on its
				own, with the same address.
			</p>

			<h2 id="trouble">If something goes wrong</h2>
			<h3>A variable stays empty</h3>
			<p>
				Check the name in <strong>Insert a variable</strong>: it must match exactly, dots included. Look under <strong>State shared with the page</strong>: a
				crossed-out name isn't shared, click it to share it again. If your code builds the name, add it there yourself. Also make sure the extension that provides
				it is turned on.
			</p>
			<h3>Nothing shows on the tile</h3>
			<p>
				Open the large editor and read the problems under the code. A script error stops the rest of that script, so test one piece at a time with{" "}
				<strong>Preview</strong> on. If you open the editor in a browser, its developer tools show the full error.
			</p>
			<h3>A tap does nothing</h3>
			<ul>
				<li>Taps do nothing in the editor. Try on a screen.</li>
				<li>
					Check that the widget has actions under <strong>Actions run by dashhub.press()</strong>, and that none is switched off.
				</li>
				<li>
					With <code>dashhub.press(n)</code>, check that the list has an action at position <code>n</code>.
				</li>
			</ul>
			<h3>A shared widget can't load something</h3>
			<p>
				Select it in the editor: the side panel lists the addresses that were blocked, and <strong>Allow them</strong> adds them after you confirm. An API that
				sends no CORS headers stays out of reach either way.
			</p>
			<h3>Still stuck?</h3>
			<p>
				Look at the other <Link to="/docs/faq">questions and answers</Link>, or <a href="https://github.com/alexistb2904/DashHub/issues">open an issue on GitHub</a>{" "}
				with your code.
			</p>
		</DocPage>
	);
}
