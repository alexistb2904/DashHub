import { Link } from "react-router";
import { env } from "../../../server/env";
import { DocCodeBlock } from "../../components/DocCodeBlock";
import { DocPage, DocTable } from "../../components/DocPage";
import { article, crumbs, howTo, seo } from "../../seo";
import type { Route } from "./+types/api-requests";

const WEATHER = "https://api.open-meteo.com/v1/forecast?latitude=48.85&longitude=2.35&current=temperature_2m";
const HOURS = "https://api.open-meteo.com/v1/forecast?latitude=48.85&longitude=2.35&hourly=temperature_2m&forecast_days=1";
const HOURS_JS = `return data.hourly.time.map((time, i) => ({
  hour: time.slice(11),
  temp: data.hourly.temperature_2m[i],
}));`;
const RELEASES_JS = `return data.reverse().map((release) => ({
  version: release.tag_name,
  downloads: release.assets
    .filter((a) => !/\\.(sig|json)$/.test(a.name))
    .reduce((sum, a) => sum + a.download_count, 0),
}));`;

const TITLE = "Show any web API on your DashHub deck";
const DESCRIPTION =
	"Call a web API from your PC and show the answer on your deck, from the weather to site visitors or GitHub downloads. You don't need an extension, and JavaScript is optional.";

const STEPS = [
	{ name: "Open the API requests tab", text: "In the DashHub editor, click Automations and APIs in the top bar, then API requests on the left." },
	{ name: "Create and name the request", text: "Click Create a request and rename it weather. Widgets will read it as api.weather." },
	{ name: "Paste the address", text: `Leave the method on GET and paste ${WEATHER}, with the latitude and longitude of your town.` },
	{ name: "Send it", text: "Click Send. The answer shows on the right as a tree, with the status and the time it took." },
	{ name: "Keep the temperature", text: "Open current in the tree and click temperature_2m. The path fills in and the value appears under Value your widgets get." },
	{ name: "Show it on a page", text: "Add a Key figure widget to a page and type api.weather in its Variable field." },
];

export const loader = () => ({ origin: env.publicUrl });

export function meta({ loaderData: data }: Route.MetaArgs) {
	const origin = data?.origin ?? "";
	return seo({
		title: TITLE,
		description: DESCRIPTION,
		origin,
		path: "/docs/api-requests",
		type: "article",
		jsonLd: [
			article(origin, { title: TITLE, description: DESCRIPTION, path: "/docs/api-requests" }),
			howTo("Show a web API on a DashHub page", STEPS, "PT5M"),
			crumbs(origin, [
				["DashHub", "/"],
				["Docs", "/docs"],
				["API requests", "/docs/api-requests"],
			]),
		],
	});
}

export default function ApiGuide() {
	return (
		<DocPage
			crumb="API requests"
			title="Show any web API on your deck"
			lede="DashHub can call a web API from your PC and put the answer on a tile: the temperature outside, visitors on your site, downloads of a release. You don't need an extension, and you only write code if you want to."
			toc={[
				["how", "How it works"],
				["first", "Your first request"],
				["keep", "Choose what to keep"],
				["widgets", "Show it on a page"],
				["refresh", "When it refreshes"],
				["send", "Send a request from a key"],
				["address", "Keys, dates and variables"],
				["examples", "Examples"],
				["limits", "Limits"],
				["privacy", "Keys and privacy"],
				["trouble", "If something goes wrong"],
			]}
		>
					<h2 id="how">How it works</h2>
					<ol className="api-flow" aria-label="From the API to a tile">
						<li>
							<strong>Request</strong>
							<span>Your PC sends it, with your key if the API needs one.</span>
						</li>
						<li>
							<strong>Answer</strong>
							<span>Usually JSON. The editor shows it as a tree.</span>
						</li>
						<li>
							<strong>Kept value</strong>
							<span>
								The part you keep, named <code>api.name</code>.
							</span>
						</li>
						<li>
							<strong>Widget</strong>
							<span>A figure, a chart or a key label reads it.</span>
						</li>
					</ol>
					<p>
						Requests live in the editor under <strong>Automations and APIs</strong>, on the <strong>API requests</strong> tab. Each one has a name. What you keep from its
						answer becomes a variable called <code>api.</code> followed by that name, and widgets read it like any other DashHub variable.
					</p>

					<h2 id="first">Your first request</h2>
					<p>This one asks Open-Meteo for the current temperature. It needs no account and no key, so it's a good way to see each part.</p>
					<ol>
						<li>
							Open the editor and click <strong>Automations and APIs</strong> in the top bar, then <strong>API requests</strong> on the left.
						</li>
						<li>
							Click <strong>Create a request</strong> and rename it <code>weather</code> in the title field at the top. The button next to the title now reads{" "}
							<code>api.weather</code>: that's the name your widgets will use. Click it to copy it.
						</li>
						<li>
							Leave the method on <strong>GET</strong> and paste this address in the long field. Change the latitude and longitude to your town.
							<DocCodeBlock language="URL">{WEATHER}</DocCodeBlock>
						</li>
						<li>
							Click <strong>Send</strong>. The right side shows the status (200 means it worked), how long the API took to answer, and the answer itself as a tree you can
							open.
						</li>
						<li>
							In the tree, open <code>current</code> and click <code>temperature_2m</code>. The <strong>Path</strong> field fills in with{" "}
							<code>current.temperature_2m</code>, and <strong>Value your widgets get</strong>, at the bottom right, shows the number.
						</li>
						<li>
							Under <strong>When to run</strong>, set <strong>Every (seconds)</strong> to <code>900</code>. Open-Meteo updates every 15 minutes, so asking more often
							gets you nothing new.
						</li>
						<li>
							Click <strong>Back to the editor</strong>, add a <strong>Key figure</strong> widget to a page, type <code>api.weather</code> in its{" "}
							<strong>Variable</strong> field and <code>°C</code> as the unit.
						</li>
					</ol>
					<figure className="api-shot">
						<img
							src="/shots/api-requests.jpg"
							width={1440}
							height={900}
							loading="lazy"
							alt="The API requests tab: a request list on the left, the address bar with Send, the headers and processing settings in the middle, the answer as a tree and the value widgets get on the right."
						/>
						<figcaption>The request list, the settings, then the answer and the value your widgets get, side by side.</figcaption>
					</figure>

					<h2 id="keep">Choose what to keep</h2>
					<p>
						An answer is often far bigger than what you want on a tile. Under <strong>What DashHub keeps</strong>, choose <strong>Path</strong> to pick a field or a
						list, or <strong>JavaScript</strong> to reshape the data. Either way, <strong>Value your widgets get</strong> updates as you type, using the last answer, so
						you don't need to press Send again.
					</p>

					<h3 id="path">With a path</h3>
					<p>Click a field in the tree to fill in its path, or type one. Leave the path empty to keep the whole answer.</p>
					<DocTable label="Field paths">
						<thead>
							<tr>
								<th>You write</th>
								<th>You get</th>
							</tr>
						</thead>
						<tbody>
							<tr>
								<td>
									<code>data.users</code>
								</td>
								<td>
									The field <code>users</code> inside <code>data</code>
								</td>
							</tr>
							<tr>
								<td>
									<code>items.0</code>
								</td>
								<td>
									The first item of the list <code>items</code> (<code>items.-1</code> for the last one)
								</td>
							</tr>
							<tr>
								<td>
									<code>items.*.price</code>
								</td>
								<td>The price of every item, as a list</td>
							</tr>
							<tr>
								<td>
									<code>items[status=open]</code>
								</td>
								<td>
									The items whose <code>status</code> is <code>open</code>
								</td>
							</tr>
							<tr>
								<td>
									<code>items[price&gt;10].name</code>
								</td>
								<td>The names of the items that cost more than 10</td>
							</tr>
							<tr>
								<td>
									<code>items.*.price | sum</code>
								</td>
								<td>The total of every price</td>
							</tr>
						</tbody>
					</DocTable>
					<p>
						Filters compare with <code>=</code>, <code>!=</code>, <code>&gt;</code>, <code>&lt;</code>, <code>&gt;=</code> and <code>&lt;=</code>. <code>~</code>{" "}
						keeps the items whose field contains a text (a regular expression, case ignored) and <code>!~</code> the items whose field doesn't. A path can end with{" "}
						<code>| sum</code>, <code>avg</code>, <code>min</code>, <code>max</code>, <code>count</code>, <code>first</code>, <code>last</code> or{" "}
						<code>reverse</code>.
					</p>

					<h3 id="fields">With fields</h3>
					<p>
						Open <strong>Fields to keep</strong> to build new fields, one per line, as <code>name = path</code>. When the path gives a list, each line runs on every item,
						so you get a list of smaller objects. On GitHub's list of releases, this keeps the version and the downloads of each one:
					</p>
					<DocCodeBlock language="Field map">{"version = tag_name\ndownloads = assets.*.download_count | sum"}</DocCodeBlock>
					<p>
						Turn on <strong>Read the fields from the whole value</strong> when each line should look at the whole list, for example to add up downloads per system across
						every release:
					</p>
					<DocCodeBlock language="Field map">{"windows = *.assets[name~\\.exe$].download_count | sum\nlinux = *.assets[name~AppImage].download_count | sum"}</DocCodeBlock>

					<h3 id="js">With JavaScript</h3>
					<p>
						Switch to <strong>JavaScript</strong> and write a few lines that receive the answer as <code>data</code> and return what your widgets should show. A single
						expression works too, such as <code>data.items.length</code>.
					</p>
					<p>Open-Meteo sends the hours and the temperatures of the day as two separate lists. With this address:</p>
					<DocCodeBlock language="URL">{HOURS}</DocCodeBlock>
					<p>this script pairs them into one list that a line chart can draw:</p>
					<DocCodeBlock language="JavaScript">{HOURS_JS}</DocCodeBlock>
					<p>
						In JavaScript mode, clicking a field in the tree writes the line that returns it, such as <code>return data.hourly.time;</code>, as a starting point.
					</p>
					<p>
						The script runs on your PC in a sandbox, with no network or file access, and DashHub stops it after one second (a <a href="#limits">limit</a> you can raise). When it fails, the error shows under{" "}
						<strong>Value your widgets get</strong> and your widgets keep their last value.
					</p>

					<h2 id="widgets">Show it on a page</h2>
					<p>Every widget that shows data has a field for the variable. Type the name of the request there, with the path to a field when you need one.</p>
					<DocTable label="Widgets that display API data">
						<thead>
							<tr>
								<th>Widget</th>
								<th>What it needs</th>
								<th>Example</th>
							</tr>
						</thead>
						<tbody>
							<tr>
								<td>Key figure, Goal</td>
								<td>A number, in the Variable field</td>
								<td>
									<code>api.weather</code>, <code>api.github_repo.stars</code>
								</td>
							</tr>
							<tr>
								<td>Line chart, Bar chart</td>
								<td>
									A list, in the List field. <strong>Label field</strong> names each item and <strong>Value field</strong> holds its number.
								</td>
								<td>
									<code>api.weather_hours</code>, label <code>hour</code>, value <code>temp</code>
								</td>
							</tr>
							<tr>
								<td>Pie chart, Ranking, Funnel</td>
								<td>
									A list, or an object such as <code>{'{"windows": 83, "linux": 50}'}</code>
								</td>
								<td>
									<code>api.systems</code>
								</td>
							</tr>
							<tr>
								<td>Activity calendar</td>
								<td>A list with one date per item, such as 2026-12-06, in the Date field</td>
								<td>
									<code>api.commits</code>, date <code>day</code>
								</td>
							</tr>
							<tr>
								<td>Key label, Text</td>
								<td>Anything, between braces</td>
								<td>
									<code>{"{api.weather} °C"}</code>
								</td>
							</tr>
						</tbody>
					</DocTable>
					<p>
						Leave <strong>Label field</strong> empty to number the items, and <strong>Value field</strong> empty to take the first number of each item. A line chart
						draws one line per value field when you separate several with commas.
					</p>

					<h2 id="refresh">When it refreshes</h2>
					<ul>
						<li>
							<strong>Every (seconds)</strong> runs the request again after that many seconds. The shortest is 5 by default. With <code>0</code>, it runs only when DashHub starts,
							when a page opens (below) or from a key.
						</li>
						<li>
							<strong>When a page that shows it opens</strong> runs it each time a screen shows a page with a widget that reads it, at most once every 10 seconds by default.
						</li>
						<li>
							Any key can run it with the action <strong>Refresh API data</strong>. Type the name of a request to refresh that one, or leave it empty to refresh them
							all.
						</li>
						<li>A request also runs a moment after you change it in the editor.</li>
					</ul>
					<p>
						Most APIs limit how often you can call them. GitHub, for instance, allows 60 calls an hour without a key, shared by everything on your network. Every five
						minutes (<code>300</code>) suits most APIs.
					</p>

					<h2 id="send">Send a request from a key</h2>
					<p>
						A request can also do something instead of fetching data: post a message to a Discord webhook, turn on a scene, start a build. For those, under{" "}
						<strong>When to run</strong>, choose <strong>From a key or an automation</strong>. The request then never runs by itself, not even when DashHub starts
						or when you edit it.
					</p>
					<ol>
						<li>
							Set it up like any other request. For a Discord webhook: method <strong>POST</strong>, the webhook address, the header <code>Content-Type</code> with{" "}
							<code>application/json</code>, and the body <code>{'{"content": "The stream is live"}'}</code>.
						</li>
						<li>
							On a key, add the action <strong>Send an API request</strong> and pick the request. The library has a ready-made key for it under{" "}
							<strong>API requests</strong>.
						</li>
						<li>
							Press the key. If the API answers with an error, the key shows it. Click <strong>Send</strong> in the editor to test the request without a key.
						</li>
					</ol>
					<p>
						The answer is kept as <code>api.</code> followed by the name, like any request, and <code>api_status.</code> followed by the name tells how it went:{" "}
						<code>ok</code>, <code>status</code> (the response code), <code>error</code> and <code>at</code> (when the answer came). An automation can send one
						request, check <code>api_status.login.ok</code> in an <strong>If</strong>, then send a second request that uses <code>{"{api.login.token}"}</code> in its
						address or its body.
					</p>
					<p>
						Before DashHub 0.3.1, the HTTP extension did this. DashHub turns its actions into requests like these on its own, and your keys keep working.
					</p>

					<h2 id="address">Keys, dates and variables</h2>
					<p>
						Most APIs want a key. Put it under <strong>Headers</strong>: <code>Authorization</code> as the name and <code>Bearer</code> followed by your key as the
						value, or whatever header the API's documentation asks for (<code>X-API-Key</code> is common too). Some APIs take the key in the address instead, which works
						as well. For an API that expects a POST, pick it in the method menu: a <strong>Body</strong> field appears for what to send.
					</p>
					<p>The address, the headers and the body can hold these, which DashHub fills in each time the request runs:</p>
					<DocTable label="Request placeholders">
						<tbody>
							<tr>
								<td>
									<code>{"{today}"}</code>
								</td>
								<td>Today's date, as 2026-12-06</td>
							</tr>
							<tr>
								<td>
									<code>{"{today-30}"}</code>
								</td>
								<td>
									The date 30 days ago (<code>{"{today+7}"}</code> for a week from now)
								</td>
							</tr>
							<tr>
								<td>
									<code>{"{now}"}</code>
								</td>
								<td>The current time, in seconds since 1970</td>
							</tr>
							<tr>
								<td>
									<code>{"{vars.city}"}</code>
								</td>
								<td>
									Any DashHub variable, including the value of another request, such as <code>{"{api.login.token}"}</code>
								</td>
							</tr>
						</tbody>
					</DocTable>
					<p>
						That last one lets you chain requests. Some services, Google's among them, hand out access tokens that expire after an hour. A first request can fetch a fresh
						token every 50 minutes, and the second one sends it in its header as <code>{"Bearer {api.login.access_token}"}</code>.
					</p>

					<h2 id="examples">Examples</h2>
					<p>
						The editor offers these three under the request list, in <strong>Examples</strong>. Replace <code>OWNER</code>, <code>REPO</code>, <code>SITE_ID</code> and
						the key with yours.
					</p>
					<h3>Downloads of each GitHub release</h3>
					<DocCodeBlock language="URL">{"https://api.github.com/repos/OWNER/REPO/releases?per_page=100"}</DocCodeBlock>
					<p>Kept with JavaScript, leaving out signature and update files:</p>
					<DocCodeBlock language="JavaScript">{RELEASES_JS}</DocCodeBlock>
					<p>
						Show it in a bar chart with <code>version</code> as the label field and <code>downloads</code> as the value field.
					</p>
					<h3>Stars of a GitHub repository</h3>
					<DocCodeBlock language="URL">{"https://api.github.com/repos/OWNER/REPO"}</DocCodeBlock>
					<p>Kept with fields:</p>
					<DocCodeBlock language="Field map">{"stars = stargazers_count\nforks = forks_count\nissues = open_issues_count"}</DocCodeBlock>
					<p>
						A key figure on <code>api.github_repo.stars</code> shows the count.
					</p>
					<h3>Visitors on a site, with Rybbit</h3>
					<DocCodeBlock language="URL">{"https://app.rybbit.io/api/sites/SITE_ID/overview?start_date={today-29}&end_date={today}&time_zone=UTC"}</DocCodeBlock>
					<p>
						Add the header <code>Authorization</code> with <code>Bearer</code> and your Rybbit API key, and set the path to <code>data</code>. Your widgets then read
						fields such as <code>api.rybbit.users</code> or <code>api.rybbit.pageviews</code> for the last 30 days.
					</p>
					<p>
						Any service with a documented web API works the same way. Look in its documentation for three things: the address, the header that carries the key, and an
						example of the answer.
					</p>

					<h2 id="limits">Limits</h2>
					<p>
						Limits keep an API that sends too much, or a script that never ends, from slowing down your PC. These are the defaults. Change them in DashHub's 
						<strong>Settings</strong>, on the <strong>API requests</strong> tab.
					</p>
					<DocTable label="API request limits">
						<thead>
							<tr>
								<th>Limit</th>
								<th>Default</th>
							</tr>
						</thead>
						<tbody>
							<tr>
								<td>Largest answer</td>
								<td>4 MB</td>
							</tr>
							<tr>
								<td>Largest value kept</td>
								<td>150 KB</td>
							</tr>
							<tr>
								<td>Wait for an answer</td>
								<td>15 seconds</td>
							</tr>
							<tr>
								<td>Script run time</td>
								<td>1 second</td>
							</tr>
							<tr>
								<td>Script memory</td>
								<td>64 MB</td>
							</tr>
							<tr>
								<td>Shortest interval</td>
								<td>5 seconds</td>
							</tr>
							<tr>
								<td>Pause when a page opens</td>
								<td>10 seconds</td>
							</tr>
						</tbody>
					</DocTable>

					<h2 id="privacy">Keys and privacy</h2>
					<ul>
						<li>Requests leave from your PC. The screens that show your pages never receive the address, headers or body of a request, only the values you keep.</li>
						<li>Everything is saved in DashHub's settings on your PC, never on this site.</li>
						<li>In the editor, a header value that looks like a key stays hidden until you click it.</li>
						<li>
							When you export a profile, the requests its pages use go with it, but DashHub empties header values and address parameters whose name looks like a key or a
							password (auth, token, key, secret and so on). Read the file before you share it anyway.
						</li>
						<li>
							A request that comes with an imported profile stays off until you turn it on, so a profile you download can't call an address until you allow it.
						</li>
					</ul>

					<h2 id="trouble">If something goes wrong</h2>
					<h3>The API answered with status 401 or 403</h3>
					<p>
						The key is missing, wrong, or doesn't give access to that data. Check the header name and that <code>Bearer</code> is followed by a space. On GitHub, a 403
						that mentions a rate limit means too many calls without a key: wait an hour, or add a token from your GitHub settings as{" "}
						<code>Authorization: Bearer</code> plus the token.
					</p>
					<h3>A widget says the API request failed</h3>
					<p>
						It shows the last error of that request. Open the request in the editor and click <strong>Send</strong> to see the full answer. The list on the left also
						shows when each request last worked.
					</p>
					<h3>A widget shows three dots</h3>
					<p>
						It has no value yet, or its variable doesn't match. Check that the name after <code>api.</code> is the name of the request, and that the field you typed
						exists under <strong>Value your widgets get</strong>.
					</p>
					<h3>The value to keep is too large</h3>
					<p>
						Keep less of the answer with a path, fields or a script, since widgets only need the few values they show. You can also raise{" "}
						<strong>Largest value kept</strong> in the <a href="#limits">settings</a>.
					</p>
					<h3>The answer is too large</h3>
					<p>
						Ask the API for less. Most accept a parameter such as <code>limit</code> or <code>per_page</code>, or a narrower date range. Otherwise, raise{" "}
						<strong>Largest answer</strong> in the <a href="#limits">settings</a>.
					</p>
					<h3>Your script took too long</h3>
					<p>
						A loop in the script runs too long, or never ends: check its exit condition. A script that has a lot to go through may just need more{" "}
						<strong>Script run time</strong>.
					</p>
					<h3>Nothing happens</h3>
					<p>
						The request may be turned off: its name looks dimmed in the list and the switch next to its title is off. Turn it on, or check that it has an address.
					</p>
					<h3>Still stuck?</h3>
					<p>
						Look at the other <Link to="/docs/faq">questions and answers</Link>, or <a href="https://github.com/alexistb2904/DashHub/issues">open an issue on GitHub</a>{" "}
						with the address (without your key) and the error DashHub shows.
					</p>
		</DocPage>
	);
}
