import { Link } from "react-router";
import { env } from "../../../server/env";
import { DocCodeBlock } from "../../components/DocCodeBlock";
import { DocPage, DocTable } from "../../components/DocPage";
import { article, crumbs, howTo, seo } from "../../seo";
import type { Route } from "./+types/webhooks";

const FIRST = "curl -X POST http://127.0.0.1:PORT/api/push/temperature -d 21.5";
const RICH = `curl -X POST http://127.0.0.1:PORT/api/push/build -H "Content-Type: application/json" \\
     -d '{"value": "passed", "sub": "main · 3m 12s"}'`;
const TTL = `curl -X POST "http://127.0.0.1:PORT/api/push/door?ttl=600" -d open`;
const MANY = `curl -X POST http://127.0.0.1:PORT/api/push -H "Content-Type: application/json" \\
     -d '{"cpu": 41, "ram": {"value": 63, "unit": "%"}, "visitors": {"add": 1}}'`;
const NOTIFY = `curl -X POST http://127.0.0.1:PORT/api/notify -H "Content-Type: application/json" \\
     -d '{"title": "Deploy", "text": "Production is live", "level": "ok", "page": "work"}'`;
const GOTO = `curl -X POST http://127.0.0.1:PORT/api/goto/music   # a page by its id
curl -X POST http://127.0.0.1:PORT/api/goto/2       # by its number, from 1
curl -X POST http://127.0.0.1:PORT/api/goto/next    # or next / prev`;
const RUN = `curl -X POST "http://127.0.0.1:PORT/api/run/Lights off"`;
const REMOTE = `curl -X POST http://192.168.1.10:PORT/api/push/temperature -H "Authorization: Bearer KEY" -d 21.5`;
const PYTHON = `import requests

requests.post("http://127.0.0.1:PORT/api/push/cpu_temp", json={"value": 64, "unit": "°C"})`;
const HOME_ASSISTANT = `rest_command:
  dashhub_push:
    url: "http://192.168.1.10:PORT/api/push/{{ key }}"
    method: POST
    headers:
      Authorization: "Bearer KEY"
    content_type: "application/json"
    payload: '{"value": "{{ value }}", "unit": "{{ unit }}"}'`;

const TITLE = "Webhooks: send values to DashHub from any program";
const DESCRIPTION =
	"Put a value, a banner or a page change on your DashHub screens from a script, Home Assistant, a CI job or any program that can send an HTTP request. No extension to write.";

const STEPS = [
	{ name: "Turn on the extension", text: "In the DashHub editor, open Extensions and turn on Webhooks." },
	{ name: "Add the widget", text: "Open the library, go to Webhooks and add Webhook value to a page." },
	{ name: "Send a value", text: `From a terminal on the PC, run ${FIRST}, with DashHub's port in place of PORT.` },
	{ name: "Pick the key", text: "In the widget's settings, choose temperature under Key. The tile shows 21.5." },
];

export const loader = () => ({ origin: env.publicUrl });

export function meta({ loaderData: data }: Route.MetaArgs) {
	const origin = data?.origin ?? "";
	return seo({
		title: TITLE,
		description: DESCRIPTION,
		origin,
		path: "/docs/webhooks",
		type: "article",
		jsonLd: [
			article(origin, { title: TITLE, description: DESCRIPTION, path: "/docs/webhooks" }),
			howTo("Show a value from a script on DashHub", STEPS, "PT2M"),
			crumbs(origin, [
				["DashHub", "/"],
				["Docs", "/docs"],
				["Webhooks", "/docs/webhooks"],
			]),
		],
	});
}

export default function WebhooksGuide() {
	return (
		<DocPage
			crumb="Webhooks"
			title="Send values to your deck from any program"
			lede="A webhook is an HTTP request a program sends to DashHub. With the Webhooks extension, a script, Home Assistant, a CI job or a Raspberry Pi can put a value on a tile, show a banner, switch the page or run a sequence, in any language, without writing an extension."
			toc={[
				["what", "What you can send"],
				["first", "Your first value"],
				["value", "What a value can hold"],
				["many", "Several values at once"],
				["use", "Use a value elsewhere"],
				["banner", "Show a banner"],
				["page", "Switch the page"],
				["run", "Run a sequence"],
				["remote", "From another machine"],
				["examples", "Examples"],
				["trouble", "If something goes wrong"],
			]}
		>
			<h2 id="what">What you can send</h2>
			<DocTable label="Webhook types">
				<thead>
					<tr>
						<th>You want</th>
						<th>Send</th>
					</tr>
				</thead>
				<tbody>
					<tr>
						<td>A number or a word on a tile: a temperature, a build state, a counter</td>
						<td>
							<code>POST /api/push/KEY</code> and the <strong>Webhook value</strong> widget
						</td>
					</tr>
					<tr>
						<td>Several values in one request</td>
						<td>
							<code>POST /api/push</code>
						</td>
					</tr>
					<tr>
						<td>A banner on every screen</td>
						<td>
							<code>POST /api/notify</code>
						</td>
					</tr>
					<tr>
						<td>The screens to show a page</td>
						<td>
							<code>POST /api/goto/PAGE</code>
						</td>
					</tr>
					<tr>
						<td>A sequence to run on the PC</td>
						<td>
							<code>POST /api/run/SEQUENCE</code>
						</td>
					</tr>
					<tr>
						<td>Another program to read the values</td>
						<td>
							<code>GET /api/push</code>
						</td>
					</tr>
				</tbody>
			</DocTable>
			<p>
				Turn on the Webhooks extension first, in the editor under <strong>Extensions</strong>. Its settings live there too. If you want DashHub to fetch data on a
				schedule rather than wait for it, use <Link to="/docs/api-requests">API requests</Link> instead.
			</p>

			<h2 id="first">Your first value</h2>
			<ol>
				<li>
					Find DashHub's port in <strong>Settings</strong>, <strong>Network</strong>, or in the address of the screen page. Replace <code>PORT</code> with it in
					the commands on this page.
				</li>
				<li>
					From a terminal on the PC, send a value to the key <code>temperature</code>:
					<DocCodeBlock>{FIRST}</DocCodeBlock>
				</li>
				<li>
					In the editor, open the library, go to <strong>Webhooks</strong> and add <strong>Webhook value</strong> to a page. In its settings, choose{" "}
					<code>temperature</code> under <strong>Key</strong>. The list shows every key DashHub has received so far, and you can type a new one before anything
					arrives.
				</li>
			</ol>
			<p>
				Send another number to the same key and the tile changes right away. The widget offers four styles: a big value, a gauge, a graph of the last 48 numbers, and
				a list.
			</p>

			<h2 id="value">What a value can hold</h2>
			<p>Plain text or a number is the value. A JSON object can say more:</p>
			<DocCodeBlock>{RICH}</DocCodeBlock>
			<DocTable label="Webhook JSON fields">
				<thead>
					<tr>
						<th>Field</th>
						<th>Meaning</th>
					</tr>
				</thead>
				<tbody>
					<tr>
						<td>
							<code>value</code>
						</td>
						<td>What the widget shows in large type.</td>
					</tr>
					<tr>
						<td>
							<code>title</code>, <code>sub</code>, <code>unit</code>, <code>icon</code>
						</td>
						<td>A caption, a line under the value, a unit, and an icon name from the editor's set.</td>
					</tr>
					<tr>
						<td>
							<code>level</code>
						</td>
						<td>
							<code>ok</code>, <code>warn</code>, <code>error</code> or <code>info</code>. A <code>warn</code> or <code>error</code> value is drawn in the accent
							so it stands out. Words such as <code>passed</code>, <code>failed</code>, <code>running</code>, <code>up</code> or <code>down</code> get a level on
							their own.
						</td>
					</tr>
					<tr>
						<td>
							<code>progress</code>
						</td>
						<td>From 0 to 1, or 0 to 100: a bar under the value, or the ring of the gauge style.</td>
					</tr>
					<tr>
						<td>
							<code>items</code>
						</td>
						<td>
							A list of texts or of <code>{"{label, value, level}"}</code> objects, for the list style.
						</td>
					</tr>
					<tr>
						<td>
							<code>add</code>
						</td>
						<td>
							A number to add to the current value, for counters: <code>{'{"add": 1}'}</code>. A key with no number yet starts at 0.
						</td>
					</tr>
					<tr>
						<td>
							<code>history</code>
						</td>
						<td>
							<code>false</code> to keep no graph for this value.
						</td>
					</tr>
					<tr>
						<td>
							<code>ttl</code>
						</td>
						<td>
							Seconds until the value goes away. You can also put it in the address as <code>?ttl=</code>.
						</td>
					</tr>
				</tbody>
			</DocTable>
			<DocCodeBlock>{TTL}</DocCodeBlock>
			<p>
				A key uses letters, digits, <code>-</code> and <code>_</code>, up to 64 characters. DashHub keeps up to 200 keys, and the values survive a restart.{" "}
				<code>DELETE /api/push/KEY</code> removes one.
			</p>

			<h2 id="many">Several values at once</h2>
			<DocCodeBlock>{MANY}</DocCodeBlock>
			<p>
				The body maps each key to what you would send to it alone, 50 keys at most. If one key or value is refused, DashHub keeps none of them.
			</p>

			<h2 id="use">Use a value elsewhere</h2>
			<p>
				Every value is also a DashHub variable named <code>push.</code> followed by the key: <code>push.temperature.value</code>, <code>push.temperature.level</code>{" "}
				and so on. So you can:
			</p>
			<ul>
				<li>
					write it in a button's label, as <code>{"{push.temperature.value}°"}</code>
				</li>
				<li>light a button up or hide a tile depending on it</li>
				<li>start an automation when it changes, or when it passes a number</li>
				<li>
					read it in your own <Link to="/docs/custom-html">Custom HTML widget</Link>
				</li>
			</ul>
			<p>
				Buttons and automations can set or remove a value too, with the actions <strong>Set a webhook value</strong> and <strong>Remove a webhook value</strong>. The
				automation templates include a few ready-made ones, such as a sound when a build fails.
			</p>

			<h2 id="banner">Show a banner</h2>
			<DocCodeBlock>{NOTIFY}</DocCodeBlock>
			<p>
				<code>title</code> and <code>text</code> make the banner, and <code>page</code> is the page a tap opens. A <code>level</code> of <code>warn</code> or{" "}
				<code>error</code> plays the sound you chose for those in <strong>Settings</strong>, <strong>Sounds</strong>. <code>{'"sound": false'}</code> keeps it silent
				and <code>{'"sticky": true'}</code> keeps it up longer. A plain-text body becomes the title.
			</p>

			<h2 id="page">Switch the page</h2>
			<DocCodeBlock>{GOTO}</DocCodeBlock>
			<p>Every screen showing the deck switches. Screens showing the editor don't move.</p>

			<h2 id="run">Run a sequence</h2>
			<DocCodeBlock>{RUN}</DocCodeBlock>
			<p>
				Give the sequence's name or id. From the PC, any sequence runs. From another machine, only the ones you tick under{" "}
				<strong>Sequences other programs can run</strong> in the extension's settings. The others answer 404, like a name that doesn't exist. A sequence does what its
				steps say, so tick only the ones you'd let anyone on your network start.
			</p>

			<h2 id="remote">From another machine</h2>
			<p>From the PC itself, you don't need a key. To accept webhooks from other machines on your local network or on Tailscale:</p>
			<ol>
				<li>
					In the editor, open <strong>Extensions</strong>, <strong>Webhooks</strong>, and turn on <strong>Accept webhooks from other machines</strong>.
				</li>
				<li>
					Copy one of the two keys that appear. The <strong>Webhook key</strong> sends values, banners and page changes and runs the sequences you allowed. The{" "}
					<strong>Read key</strong> only reads values with <code>GET /api/push</code>, for a program that only needs to read.
				</li>
				<li>
					Send the key with each request, in a header, or in the address for senders that can't set headers:
					<DocCodeBlock>{REMOTE}</DocCodeBlock>
					<p>
						Add <code>?token=KEY</code> to the address instead of the header if you must, but a header stays out of proxy and router logs.
					</p>
				</li>
			</ol>
			<p>
				The keys open the webhook addresses only, never the editor, the screens or the actions of your buttons. Requests from public internet addresses are always
				refused, key or not. After ten wrong keys in a minute, an address is blocked for five minutes. A sender with a key can make 60 requests every 10 seconds.
			</p>
			<p>To change a key, empty the field and save: DashHub makes a new one, and senders using the old one are refused from then on.</p>

			<h2 id="examples">Examples</h2>
			<h3>Python</h3>
			<DocCodeBlock>{PYTHON}</DocCodeBlock>
			<h3>Home Assistant</h3>
			<DocCodeBlock>{HOME_ASSISTANT}</DocCodeBlock>
			<p>
				Then call <code>rest_command.dashhub_push</code> from an automation with <code>key</code>, <code>value</code> and <code>unit</code>.
			</p>
			<h3>A CI job</h3>
			<p>
				At the end of a build, send <code>passed</code> or <code>failed</code> to a key such as <code>build</code>. The widget colours a failure on its own, and the{" "}
				<strong>Pushed build failed</strong> automation template plays a sound.
			</p>

			<h2 id="trouble">If something goes wrong</h2>
			<h3>Connection refused</h3>
			<p>DashHub isn't running, or the port is wrong. Check it in Settings, Network.</p>
			<h3>503: turn on the Webhooks extension</h3>
			<p>
				The extension is off. Turn it on in the editor, under <strong>Extensions</strong>.
			</p>
			<h3>403 from another machine</h3>
			<p>
				The key is missing or wrong, or <strong>Accept webhooks from other machines</strong> is off. A request from a public address is always refused.
			</p>
			<h3>The widget waits for a value</h3>
			<p>
				The key in the widget doesn't match the one in the address. Keys are case sensitive: <code>Temperature</code> and <code>temperature</code> are two keys.
			</p>
			<h3>Still stuck?</h3>
			<p>
				Look at the other <Link to="/docs/faq">questions and answers</Link>, or <a href="https://github.com/alexistb2904/DashHub/issues">open an issue on GitHub</a>{" "}
				with the request you send (without your key) and what DashHub answers.
			</p>
		</DocPage>
	);
}
