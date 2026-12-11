import { Link } from "react-router";
import { env } from "../../../server/env";
import { DocPage } from "../../components/DocPage";
import { article, crumbs, howTo, seo } from "../../seo";
import type { Route } from "./+types/custom-html";

const CLOCK = `<div style="display:grid;place-content:center;height:100%;text-align:center">
  <b id="time" style="font-size:40px"></b>
  <span id="song" style="color:var(--text-2)"></span>
</div>
<script>
  const tick = () => (time.textContent = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }));
  tick();
  setInterval(tick, 1000);
  dashhub.on((s) => {
    song.textContent = s["media.title"] ?? "";
  });
</script>`;

const NOW_PLAYING = `<div class="card">
  <b id="title">Nothing playing</b>
  <span id="artist"></span>
  <span id="app"></span>
</div>
<style>
  .card { display: grid; align-content: center; gap: 4px; height: 100%; padding: 16px; box-sizing: border-box; }
  b { font-size: 20px; }
  span { color: var(--text-2); }
  .paused b { opacity: 0.5; }
</style>
<script>
  dashhub.on((s) => {
    title.textContent = s["media.title"] || "Nothing playing";
    artist.textContent = s["media.artist"] ?? "";
    app.textContent = s["media.app"] ?? "";
    document.body.classList.toggle("paused", !s["media.playing"]);
  });
</script>`;

const TEMPERATURE = `<div id="t" style="display:grid;place-items:center;height:100%;font-size:40px"></div>
<script>
  dashhub.on((s) => {
    const v = s["push.temperature"];
    t.textContent = v ? \`\${v.value}°\` : "?";
  });
  document.body.onclick = () => dashhub.press();
</script>`;

const TITLE = "Custom HTML widgets in DashHub";
const DESCRIPTION =
	"Build your own DashHub widget in HTML, CSS and JavaScript. Read live values such as the playing track or a webhook value, run the widget's actions on a tap, and match the deck's colours.";

const STEPS = [
	{ name: "Add the widget", text: "In the DashHub editor, open the library, go to Websites and add Custom HTML to a page." },
	{ name: "Open the large editor", text: "In the widget's settings, click Open the large editor under the HTML, CSS and JavaScript field." },
	{ name: "Write your code", text: "Type or paste your HTML, CSS and JavaScript. Turn on Preview to see the widget on the right as you type." },
	{ name: "Read a value", text: "Click Insert a variable and pick one, such as media.title. The editor writes dashhub.state with that name, and the page receives its value." },
	{ name: "Close the editor", text: "Click Done. Your changes are already saved to the widget." },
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
			lede="When no widget shows what you want, write one. The Custom HTML widget runs your HTML, CSS and JavaScript on a tile, reads the DashHub values you choose, and can run actions on the PC when someone taps it."
			toc={[
				["start", "Your first widget"],
				["editor", "The large editor"],
				["values", "Read DashHub values"],
				["names", "Find a value's name"],
				["press", "Run actions from the page"],
				["colours", "Match the deck's colours"],
				["examples", "Examples"],
				["safety", "What the page can and can't do"],
				["web", "Show a web page instead"],
				["trouble", "If something goes wrong"],
			]}
		>
			<h2 id="start">Your first widget</h2>
			<ol>
				<li>
					Open the editor, then the library on the left. The widget is in the <strong>Websites</strong> section, under the name <strong>Custom HTML</strong>. It
					needs no extension.
				</li>
				<li>
					Click it to add it to the page, or drag it where you want it. It starts with a small example: a clock, with the song playing on the PC under it.
				</li>
				<li>
					In its settings on the right, change the code in <strong>HTML, CSS and JavaScript</strong>, or replace it with your own, for example{" "}
					<code>{"<h1>Hello</h1>"}</code>. The tile on the page updates as you type.
				</li>
			</ol>
			<p>
				The code is a page body: write tags, a <code>{"<style>"}</code> block and a <code>{"<script>"}</code> block in any order. DashHub adds the{" "}
				<code>{"<html>"}</code> and <code>{"<head>"}</code> around it, removes the margins and makes the page fill the tile.
			</p>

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
					<strong>Insert a variable</strong> lists every DashHub value with its current content, and writes the one you pick where the cursor is.
				</li>
				<li>
					<strong>Preview</strong> shows the widget on the right, at the tile's proportions, a moment after you stop typing. DashHub remembers whether you
					left it on.
				</li>
			</ul>
			<p>
				There's no syntax colouring, so the editor stays fast on small PCs. Every change is saved as you type, so <strong>Done</strong> only closes the window.
			</p>

			<h2 id="values">Read DashHub values</h2>
			<p>
				Your page can't reach DashHub by itself. It only gets the values you give it, in an object called <code>dashhub.state</code> where each value sits under its
				full name. This is the example a new widget starts with:
			</p>
			<pre>
				<code>{CLOCK}</code>
			</pre>
			<p>
				<code>dashhub.on(fn)</code> calls <code>fn</code> once right away, then again each time one of the values changes. Use it rather than reading{" "}
				<code>dashhub.state</code> once, since the values arrive just after the page loads.
			</p>
			<p>A page gets a value in two ways:</p>
			<ul>
				<li>
					Your code names it in quotes, as in <code>{'s["media.title"]'}</code> above. DashHub finds those names in the code and sends their values, so there's nothing
					else to set.
				</li>
				<li>
					You add it under <strong>State shared with the page</strong> in the widget's settings. Use this when the code builds a name from pieces, such as{" "}
					<code>{'s["push." + key]'}</code>, which DashHub can't spot.
				</li>
			</ul>
			<p>The page never sees any other value.</p>

			<h2 id="names">Find a value's name</h2>
			<p>
				Click <strong>Insert a variable</strong> in the large editor, or <strong>Add</strong> under <strong>State shared with the page</strong>. Both list every value
				DashHub has right now, grouped by extension, with its current content next to it. Type to search: <code>media</code>, <code>cpu</code> or <code>weather</code>{" "}
				narrows the list fast.
			</p>
			<p>A few that are often useful:</p>
			<table>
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
							<code>push.temperature</code>
						</td>
						<td>
							A value sent by a script to the key <code>temperature</code>, as an object with <code>value</code>, <code>unit</code>, <code>level</code> and{" "}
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
			</table>
			<p>The list depends on the extensions you turned on. A name with no value yet comes through as <code>undefined</code>, so plan a fallback.</p>

			<h2 id="press">Run actions from the page</h2>
			<p>
				Under <strong>Actions run by dashhub.press()</strong>, add the actions a tap should run: change the volume, open an app, start a sequence. Then call{" "}
				<code>dashhub.press()</code> from your page, usually in a click handler. It runs that list, the same as pressing a button.
			</p>
			<p>
				The page can't pick which action runs or send anything with it, so it can't do more than the list you set. In the editor, <code>dashhub.press()</code> does
				nothing, so you can click around the preview safely. It works on the screens.
			</p>

			<h2 id="colours">Match the deck's colours</h2>
			<p>
				The page gets the deck's colours as CSS variables. Use them and the widget matches the rest of the deck.
			</p>
			<table>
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
				</tbody>
			</table>
			<p>
				The page is transparent, so the tile's own background shows through. Turn on <strong>Transparent background</strong> to remove the tile background as well.
			</p>

			<h2 id="examples">Examples</h2>
			<h3>Now playing</h3>
			<pre>
				<code>{NOW_PLAYING}</code>
			</pre>
			<p>
				Elements with an <code>id</code> are reachable by that name in JavaScript, which keeps short scripts short. Use <code>document.getElementById</code> if you
				prefer.
			</p>
			<h3>A webhook value that runs an action on tap</h3>
			<pre>
				<code>{TEMPERATURE}</code>
			</pre>
			<p>
				Push a number to the key <code>temperature</code> from any script (see <Link to="/docs/webhooks">webhooks</Link>), and add an action under{" "}
				<strong>Actions run by dashhub.press()</strong>, for instance one that turns on a fan.
			</p>

			<h2 id="safety">What the page can and can't do</h2>
			<p>Your code runs in a sandboxed frame, cut off from DashHub:</p>
			<ul>
				<li>It can't read the deck, the other widgets, the PC or any value you didn't give it.</li>
				<li>It can't run an action except the list under <strong>Actions run by dashhub.press()</strong>.</li>
				<li>It can load scripts, images and fonts from the internet, and call web APIs that allow it, like any web page.</li>
				<li>Only the PC can change the code, from the editor, like the rest of the deck.</li>
			</ul>
			<p>
				A profile you import can contain Custom HTML widgets. Read their code before you use the profile, the same way you'd read a script before running it.
			</p>

			<h2 id="web">Show a web page instead</h2>
			<p>
				To show an existing site rather than your own code, use the <strong>Web page</strong> widget, next to Custom HTML in the <strong>Websites</strong> section. It
				takes an address, a zoom level and a reload interval. A Custom HTML widget set to a web page in an older version of DashHub becomes a Web page widget on its
				own, with the same address.
			</p>

			<h2 id="trouble">If something goes wrong</h2>
			<h3>A value stays empty</h3>
			<p>
				Check the name in <strong>Insert a variable</strong>: it must match exactly, dots included. If your code builds the name, add it under{" "}
				<strong>State shared with the page</strong>. Also make sure the extension that provides the value is turned on.
			</p>
			<h3>Nothing shows on the tile</h3>
			<p>
				Turn on <strong>Preview</strong> in the large editor and look for a typo in a tag. A script error stops the rest of that script, so test one piece at a time.
				If you open the editor in a browser, its developer tools show the error.
			</p>
			<h3>A tap does nothing</h3>
			<p>
				<code>dashhub.press()</code> does nothing in the editor. Try it on a screen, and check that the widget has at least one action under{" "}
				<strong>Actions run by dashhub.press()</strong>.
			</p>
			<h3>Still stuck?</h3>
			<p>
				Look at the other <Link to="/docs/faq">questions and answers</Link>, or <a href="https://github.com/alexistb2904/DashHub/issues">open an issue on GitHub</a>{" "}
				with your code.
			</p>
		</DocPage>
	);
}
