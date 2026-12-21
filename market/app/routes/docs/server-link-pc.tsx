import { Link } from "react-router";
import { env } from "../../../server/env";
import { DocPage, DocTable } from "../../components/DocPage";
import { Icon } from "../../components/Icon";
import { ServerCrumb, ServerLinks } from "../../components/ServerDocs";
import { article, crumbs, howTo, seo } from "../../seo";
import type { Route } from "./+types/server-link-pc";

const PATH = "/docs/server/link-pc";
const TITLE = "Link a PC to your DashHub server";
const DESCRIPTION =
	"Link a Windows, macOS or Linux PC to a DashHub server. Copy its pages, run its actions from the server's screens, edit the server's pages from the PC, and choose what each side may do.";

const STEPS = [
	{ name: "Create a link on the server", text: "In the server's editor, open Settings, Server, then Link a PC. Choose a role, create the link and copy it." },
	{ name: "Paste it on the PC", text: "In DashHub on the PC, open Settings, Linked server, choose DashHub server and paste the link." },
	{ name: "Name the PC and choose its rights", text: "Give the PC a name, keep Recommended or pick other rights, then press Link this PC." },
	{ name: "Choose what its screens show", text: "Keep the PC's pages, or show the server's. On an empty server, DashHub offers to copy the PC's pages." },
];

const CONTENTS: [string, string][] = [
	["why", "Why link a PC"],
	["link", "Link a PC"],
	["pages", "Send your pages to the server"],
	["screens", "What a PC's screens show"],
	["edit", "Edit the server's pages from a PC"],
	["acts", "Which computer a page acts on"],
	["profiles", "Profiles across machines"],
	["automations", "Automations"],
	["offline", "When a PC is offline"],
	["server-rights", "What the server lets a PC do"],
	["pc-rights", "What a PC lets the server do"],
	["again", "Link a PC again"],
	["move", "Move a screen to the server"],
];

export const loader = () => ({ origin: env.publicUrl });

export function meta({ loaderData }: Route.MetaArgs) {
	const origin = loaderData?.origin ?? "";
	return seo({
		title: TITLE,
		description: DESCRIPTION,
		origin,
		path: PATH,
		type: "article",
		jsonLd: [
			article(origin, { title: TITLE, description: DESCRIPTION, path: PATH }),
			howTo("Link a PC to a DashHub server", STEPS, "PT3M"),
			crumbs(origin, [
				["DashHub", "/"],
				["Docs", "/docs"],
				["DashHub Server", "/docs/server"],
				["Link a PC", PATH],
			]),
		],
	});
}

export default function ServerLinkGuide() {
	return (
		<DocPage crumb={<ServerCrumb page="Link a PC" />} title={TITLE} lede={DESCRIPTION} toc={CONTENTS} actions={<ServerLinks current={PATH} />}>
			<h2 id="why">Why link a PC</h2>
			<p>
				The server can't press your media keys, change your PC's volume or shut it down. A linked PC can, so the server sends it those actions and gets the result back.
				Linking also lets you copy the PC's pages to the server, show the server's pages on the PC's screens, and edit them from the PC's editor.
			</p>
			<p>The link is encrypted and each side proves who it is with a certificate. Both sides choose what the other may do, and each PC checks every request itself.</p>

			<h2 id="link">Link a PC</h2>
			<ol>
				<li>
					In the server's editor, open <strong>Settings</strong>, then <strong>Server</strong>, and press <strong>Link a PC</strong>. Choose what this PC may do with the
					server (the first PC starts on <em>Editor</em>), press <strong>Create the link</strong> and copy it. The link works once and for 10 minutes.
				</li>
				<li>
					On the PC, open DashHub, then <strong>Settings</strong>, <strong>Linked server</strong>. Choose <strong>DashHub server</strong> and paste the link.
				</li>
				<li>
					Give the PC a name, such as <em>Office PC</em>. Choose what the server may do on it. <em>Recommended</em> is already selected. Press{" "}
					<strong>Link this PC</strong>.
				</li>
				<li>
					DashHub asks what the PC's screens should show. On an empty server they keep the PC's pages and DashHub offers to copy them to the server. If the server already
					has pages, you pick between the PC's and the server's.
				</li>
			</ol>
			<p>
				The rights apply from the first second and both sides can change them later. You can rename the server in <strong>Settings</strong>, <strong>Server</strong>. Every
				linked PC shows that name.
			</p>

			<h2 id="pages">Send your pages to the server</h2>
			<p>
				On the linked PC, open <strong>Settings</strong>, <strong>Linked server</strong> and press <strong>Send my pages to the server</strong>. DashHub copies each profile
				of the PC, with its pages and the sequences they use, the way a profile import does.
			</p>
			<ul>
				<li>An action only this PC can run, such as its volume or its apps, is saved under the PC's name. The server's screens then run it on that PC.</li>
				<li>
					An action that would run something by itself, such as a command, a keyboard shortcut or an extension the server lacks, is turned off and marked for review. The
					message after the copy says how many wait, with a button that opens them. Check each one in the server's editor and turn it back on.
				</li>
				<li>
					From the first linked PC, the copied pages follow the screen, which controls that PC by default. From any other PC, the pages are pinned to it (
					<em>Always Living room PC</em>) and its profiles follow its apps, so they keep acting on it from every screen.
				</li>
				<li>
					On a fresh server, the copy replaces its single empty page, so the screens open on your pages. Pages that weren't in a profile arrive in one profile named after
					the PC, for example <em>Pages from Office PC</em>.
				</li>
			</ul>
			<p>
				Automations and settings are not copied. Pressing the button again adds a second copy. The button needs the <em>Edit the server's pages</em> right.
			</p>

			<h2 id="screens">What a PC's screens show</h2>
			<p>
				In DashHub on the PC, <strong>Settings</strong>, <strong>Linked server</strong>, the section <strong>Pages on this PC's screens</strong> sets this once for every
				screen (<em>By default</em>, which includes DashHub's own window), then for each screen on its own. A tablet can show the server's pages while the Stream Deck keeps
				the PC's.
			</p>
			<ul>
				<li>
					<strong>The server's pages.</strong> The PC relays them. A press runs on the server, except what only this PC can do (its media keys, volume, apps and own
					extensions), which runs on the PC. Widgets show the server's lights, timers and linked PCs. If the PC loses the server, it keeps the server's pages and shows
					them again at the next start.
				</li>
				<li>
					<strong>This PC's pages.</strong> The pages you made on the PC. They stay untouched while the server's pages show, and come back as they were.
				</li>
			</ul>
			<p>
				The PC's own automations keep running on the PC either way. A PC only shares its readings while one of the setup's screens is open, so it does no work for the
				server when nobody looks.
			</p>

			<h2 id="edit">Edit the server's pages from a PC</h2>
			<p>
				When the server gives a PC the <em>Edit the server's pages</em> right, the PC's editor shows a switch next to the DashHub name: <em>This PC</em> or the server's
				name. Pick the server and its pages open in the same editor. Each change is saved on the server and reaches every screen showing its pages. An action only this PC
				can run is saved under the PC's name, so the server's screens run it on this PC too.
			</p>
			<p>
				Every open editor picks up changes saved elsewhere as soon as it has nothing left to save. If two editors save over each other, the second one is told the pages
				changed and chooses between reloading and keeping its own version.
			</p>

			<h2 id="acts">Which computer a page acts on</h2>
			<p>
				Each screen controls one computer. A PC's own screens control that PC. A screen of the server controls the computer set in its <strong>Controls</strong> column, in{" "}
				<strong>Settings</strong>, <strong>Devices</strong>. Without a choice it controls the first linked PC, so linking a second PC moves no screen. Pick the server there
				for a screen that should act on the server itself.
			</p>
			<p>
				A page follows its screen by default (<em>The computer the screen controls</em>, under <strong>Acts on</strong> in the page's panel). One page can then drive the
				office PC from the office tablet and the living room PC from the living room screen. You can also pin a page to the server or to one PC (<em>Always Office PC</em>),
				and pin a single tile apart from its page. A pinned tile shows the computer's name as a badge in the preview. These choices only appear once a PC is linked.
			</p>
			<ul>
				<li>
					What follows the computer: sound, microphone, media, keyboard and mouse, apps, power, brightness, system actions, and the readings a PC shares (system, media,
					volume). Page changes, sequences, timers, API requests and extensions such as Home Assistant run where they always did.
				</li>
				<li>
					Nothing falls back to another machine. If the computer is offline, doesn't share its readings or lacks the action, the tile says so and a press fails with that
					message. The one exception is a tile that only shows CPU, memory or disks: it shows the server's values with a <em>Server</em> badge.
				</li>
				<li>
					An action saved with a PC's name, such as <code>pc-&lt;id&gt;.windows.mute</code>, always goes to that PC, whatever the page says.
				</li>
			</ul>
			<p>A Stream Deck follows the same rules.</p>

			<h2 id="profiles">Profiles across machines</h2>
			<p>
				A profile that switches on when an app opens watches the apps of one computer. Set it under <strong>Follows the apps of</strong> in the profile's editor:
			</p>
			<ul>
				<li>
					<em>The computer the screen controls</em>, the default.
				</li>
				<li>
					<em>A PC</em> or <em>the server</em>: that machine only.
				</li>
				<li>
					<em>Any PC</em>: every machine in sight, and the latest app change wins.
				</li>
			</ul>
			<p>
				While a profile chosen by an app is on screen, the pages that follow the screen act on the computer running that app. If that computer goes offline, the screen
				keeps the profile for 15 seconds, then goes back to the default profile.
			</p>

			<h2 id="automations">Automations</h2>
			<p>
				Each automation shows where it starts and where each action runs. On a server, the trigger always comes from the server. An action of a linked PC shows which PC and
				whether it's online. Triggers that need a keyboard, a mouse or a screen (keys, clicks, screen reading) aren't offered on a server.
			</p>
			<p>
				A typical case: at noon, the server turns off the lights through Home Assistant, then asks Office PC to shut down. If Office PC is off, the lights still go off and
				the history says the PC was offline. If it's on, it shows a notification and shuts down after its delay, unless someone cancels.
			</p>

			<h2 id="offline">When a PC is offline</h2>
			<p>
				The editor says so, and an action for that PC fails at once with <em>Office PC is offline, so the action did not run. It will not be run later.</em> The action
				history keeps that line. Nothing is queued, so a shutdown asked at noon never happens at 6 pm because the PC came back.
			</p>

			<h2 id="server-rights">What the server lets a PC do</h2>
			<p>
				You choose a role in <strong>Link a PC</strong>, and you can change it later with the <strong>Rights</strong> button on the PC's row in <strong>Settings</strong>,{" "}
				<strong>Server</strong>. The first PC starts on <em>Editor</em>, the next ones on <em>Screens only</em>.
			</p>
			<DocTable label="Linked PC roles">
				<thead>
					<tr>
						<th>Role</th>
						<th>Rights it turns on</th>
					</tr>
				</thead>
				<tbody>
					<tr>
						<td>Screens only</td>
						<td>Show the server's pages, Control from its screens</td>
					</tr>
					<tr>
						<td>Editor</td>
						<td>The same, plus Edit the server's pages and See every device</td>
					</tr>
					<tr>
						<td>Admin</td>
						<td>Every right</td>
					</tr>
				</tbody>
			</DocTable>
			<p>
				<strong>Details</strong>, under the roles, shows each right as a switch. A mix that matches no role shows as <em>Custom</em>.
			</p>
			<DocTable label="Linked PC rights">
				<thead>
					<tr>
						<th>Right</th>
						<th>Editor role</th>
						<th>What it allows</th>
					</tr>
				</thead>
				<tbody>
					<tr>
						<td>Show the server's pages</td>
						<td>on</td>
						<td>The PC's screens can show the server's pages.</td>
					</tr>
					<tr>
						<td>Edit the server's pages</td>
						<td>on</td>
						<td>The PC's editor can change the server's pages.</td>
					</tr>
					<tr>
						<td>Control from its screens</td>
						<td>on</td>
						<td>A press on the PC's screens can run the server's actions and those of the other PCs.</td>
					</tr>
					<tr>
						<td>See every device</td>
						<td>on</td>
						<td>The PC lists the devices of the server and of the other PCs.</td>
					</tr>
					<tr>
						<td>Manage the devices</td>
						<td>off</td>
						<td>The PC can change what the server's screens may do and which PCs each may control.</td>
					</tr>
					<tr>
						<td>Manage the linked PCs</td>
						<td>off</td>
						<td>The PC can rename or remove the other PCs and change their rights, never its own.</td>
					</tr>
				</tbody>
			</DocTable>
			<p>
				A PC that may edit the server's pages but not control the PCs can't add or change an automation or a sequence that starts a PC's action. A PC without the edit right
				gets the server's pages without the URL, headers and body of their API requests, like a screen does.
			</p>

			<h2 id="pc-rights">What a PC lets the server do</h2>
			<p>
				Each PC keeps its own rights in its own data folder and checks every request. The server only sees a copy and can't change it. In DashHub on the PC,{" "}
				<strong>Settings</strong>, <strong>Linked server</strong> offers three presets:
			</p>
			<DocTable label="Local permission presets">
				<thead>
					<tr>
						<th>Right</th>
						<th>Recommended</th>
						<th>Refuse everything</th>
						<th>Allow everything</th>
					</tr>
				</thead>
				<tbody>
					<tr>
						<td>Everyday actions (media, volume, apps, links)</td>
						<td>on</td>
						<td>off</td>
						<td>on</td>
					</tr>
					<tr>
						<td>Share the status (CPU, memory, volume, song)</td>
						<td>on</td>
						<td>off</td>
						<td>on</td>
					</tr>
					<tr>
						<td>Share this PC's extensions</td>
						<td>on</td>
						<td>off</td>
						<td>on</td>
					</tr>
					<tr>
						<td>Sleep</td>
						<td>on</td>
						<td>off</td>
						<td>on</td>
					</tr>
					<tr>
						<td>Keyboard, mouse and clipboard</td>
						<td>off</td>
						<td>off</td>
						<td>on</td>
					</tr>
					<tr>
						<td>Shut down</td>
						<td>off</td>
						<td>off</td>
						<td>on</td>
					</tr>
					<tr>
						<td>Restart</td>
						<td>off</td>
						<td>off</td>
						<td>on</td>
					</tr>
					<tr>
						<td>Approved commands</td>
						<td>off</td>
						<td>off</td>
						<td>on</td>
					</tr>
				</tbody>
			</DocTable>
			<p>
				Sleep, shutdown, restart and approved commands can each be changed on their own. <em>Allow everything</em> asks for confirmation and lists what it allows. A shared
				extension runs on the PC: its widgets show on the server's pages and its settings stay on the PC.
			</p>
			<p className="note">
				<Icon name="shield" size={18} />
				<span>
					<strong>Shutdown and restart are never forced.</strong> The PC waits for its delay (60 seconds by default, up to 10 minutes) and shows a notification. You can
					cancel from <strong>Settings</strong>, <strong>Linked server</strong>, and an automation can cancel with <em>Cancel shutdown</em>. The server can never send a
					command line: it can only ask for a command the PC approved by name, such as <em>Backup</em>.
				</span>
			</p>

			<h2 id="again">Link a PC again</h2>
			<p>
				A reinstalled PC, or one whose certificate changed, keeps its place with <strong>Link again</strong> on its row in <strong>Settings</strong>,{" "}
				<strong>Server</strong>. On the PC, unlink it if it's still linked, choose <strong>DashHub server</strong> and paste the new link. It comes back under the same id,
				so pages pinned to it keep working, and it keeps its rights, its rules and its screens. Each row also shows the PC's DashHub version and flags a PC older than the
				server.
			</p>
			<p>Removing a PC on the server revokes its certificate, and the PC stops at once.</p>

			<h2 id="move">Move a screen to the server</h2>
			<p>
				DashHub can't move a screen from a PC to the server by itself yet. To keep a screen on while the PC is off, pair it to the server, then remove it from the PC's{" "}
				<strong>Devices</strong>:
			</p>
			<ul>
				<li>
					<strong>Phone, tablet or browser:</strong> open the server's screens address on it, or scan the QR code in <strong>Settings</strong>, <strong>Server</strong>.
					Then allow it in the server's <strong>Settings</strong>, <strong>Devices</strong>.
				</li>
				<li>
					<strong>Android app:</strong> add the server's address in the app. See <Link to="/docs/android">Android Companion</Link>.
				</li>
				<li>
					<strong>Cast:</strong> add the TV in the server's <strong>Settings</strong>, <strong>Devices</strong> and remove it from the PC. The server needs host
					networking for this, see <Link to="/docs/server/hosting#cast">Docker networking and Cast</Link>.
				</li>
				<li>
					<strong>Stream Deck:</strong> plug it into the server, see <Link to="/docs/server/hosting#streamdeck">Stream Deck on the server</Link>.
				</li>
			</ul>
		</DocPage>
	);
}
