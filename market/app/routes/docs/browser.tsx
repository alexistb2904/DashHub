import { Link } from "react-router";
import { env } from "../../../server/env";
import { DocPage } from "../../components/DocPage";
import { article, crumbs, howTo, seo } from "../../seo";
import type { Route } from "./+types/browser";

const PATH = "/docs/browser";
const TITLE = "Open DashHub in a web browser";
const SEO_TITLE = "Use an iPad or Tablet as a PC Control Panel | DashHub";
const DESCRIPTION = "Use a tablet, an iPad, an old phone, an Echo Show or a second monitor as a DashHub screen. You open an address and allow the device once.";

const CONTENTS: [string, string][] = [
	["open", "Open the address"],
	["allow", "Allow the device"],
	["control", "View or control"],
	["fullscreen", "Full screen and staying on"],
	["echo", "Amazon Echo Show"],
	["monitor", "A second monitor on the same computer"],
	["handheld", "Steam Deck and other handheld PCs"],
	["troubleshoot", "Troubleshooting"],
];

export const loader = () => ({ origin: env.publicUrl });

export function meta({ loaderData }: Route.MetaArgs) {
	const origin = loaderData?.origin ?? "";
	return seo({
		title: SEO_TITLE,
		description: DESCRIPTION,
		origin,
		path: PATH,
		type: "article",
		jsonLd: [
			article(origin, { title: SEO_TITLE, description: DESCRIPTION, path: PATH }),
			howTo("Open DashHub in a web browser", [
				{ name: "Find the address", text: "In the DashHub editor, open Settings, then Devices. The address is at the top, under Connect a screen, with a QR code." },
				{ name: "Open it on the device", text: "Scan the QR code or type the address in Safari, Chrome, Firefox or Edge on the same network." },
				{ name: "Allow the device", text: "On the PC, choose Allow (view) or Allow (control) in the banner that appears." },
			]),
			crumbs(origin, [
				["DashHub", "/"],
				["Docs", "/docs"],
				["Open it in a browser", PATH],
			]),
		],
	});
}

export default function BrowserGuide() {
	return (
		<DocPage
			crumb="Open it in a browser"
			title={TITLE}
			lede={DESCRIPTION}
			toc={CONTENTS}
			actions={
				<>
					<Link className="button primary" to="/download">
						Download DashHub
					</Link>
					<a className="button" href="/demo/hub.html">
						Try the dashboard
					</a>
				</>
			}>
			<h2 id="open">Open the address</h2>
			<p>
				Any device with Safari, Chrome, Firefox or Edge works, as long as it's on the same network as your computer. There is nothing to install on it.
			</p>
			<ol>
				<li>
					In the DashHub editor on your computer, open <strong>Settings</strong>, then <strong>Devices</strong>.
				</li>
				<li>
					At the top, under <strong>Connect a screen</strong>, find the address. It looks like http://192.168.1.20:48213/.
				</li>
				<li>Scan the QR code with the device, or type the address in its browser.</li>
			</ol>
			<p>
				During DashHub's first setup, choosing <strong>Browser</strong> at <strong>Your screen</strong> shows the same address.
			</p>

			<h2 id="allow">Allow the device</h2>
			<p>
				DashHub only lets in the devices you pick. The first time, the device shows <strong>This device doesn't have access yet</strong> with its address. On your
				computer, the editor shows a banner saying the device wants to connect.
			</p>
			<ul>
				<li>
					Choose <strong>Allow (view)</strong> or <strong>Allow (control)</strong> in the banner.
				</li>
				<li>
					Missed it? In <strong>Settings</strong>, <strong>Devices</strong>, the device waits under <strong>Tried to connect</strong>. Choose it to allow it.
				</li>
			</ul>
			<p>The device checks again every few seconds and opens your deck on its own once you allow it.</p>
			<p>
				DashHub recognizes devices by their IP address. Give the device a fixed address in your router (often called a DHCP reservation). If its address changes,
				you have to allow it again.
			</p>

			<h2 id="control">View or control</h2>
			<ul>
				<li>
					<strong>View</strong> shows your pages, but taps do nothing. A lock button on the screen tells you so.
				</li>
				<li>
					<strong>Control</strong> lets the device do everything, including starting apps and commands on your computer.
				</li>
			</ul>
			<p>
				To change it later, choose <strong>Settings</strong> next to the device and pick under <strong>What it can do</strong>. The same window sets{" "}
				<strong>What this screen shows</strong>: the same page as your computer, one profile, or only some pages.
			</p>

			<h2 id="fullscreen">Full screen and staying on</h2>
			<ul>
				<li>
					The <strong>Full screen</strong> button in the side bar hides the browser's address bar.
				</li>
				<li>
					On an iPhone or iPad, in Safari, tap Share, then <strong>Add to Home Screen</strong>. The deck then opens without the address bar.
				</li>
				<li>
					On Android, in Chrome, open the menu, then <strong>Add to home screen</strong>. Depending on the Chrome version, it opens full screen or in a tab.
				</li>
			</ul>
			<p>
				A browser can't keep the screen on for a local address, so set the device itself. On Android, turn on <strong>Stay awake</strong> in Developer options (it
				works while charging). On an iPad, set <strong>Auto-Lock</strong> to Never in Display and Brightness. DashHub can still dim the deck after a while: open{" "}
				<strong>Settings</strong>, <strong>Appearance</strong>, then <strong>Dim the screen after</strong>.
			</p>
			<p>
				On an Android phone or tablet, the <Link to="/docs/android">Companion app</Link> handles full screen, brightness and standby for you.
			</p>

			<h2 id="echo">Amazon Echo Show</h2>
			<p>
				Open the address in the Silk browser and allow the Echo Show like any other device. You don't need Cast, an Alexa skill or Home Assistant. Silk can go back
				to the home screen after a while without use or after a restart. When that happens, open the page again. We haven't tested every Echo Show model.
			</p>

			<h2 id="monitor">A second monitor on the same computer</h2>
			<p>
				Open http://localhost: followed by DashHub's port in a browser on the computer that runs DashHub, then move the window to the other monitor. You find the
				port in <strong>Settings</strong>, <strong>Devices</strong>, <strong>Network settings</strong>. This computer doesn't need to be allowed.
			</p>

			<h2 id="handheld">Steam Deck and other handheld PCs</h2>
			<p>On a Steam Deck, or another handheld running SteamOS or Bazzite, you can open your deck from Game Mode with Chrome.</p>
			<ol>
				<li>
					In Desktop Mode, install Google Chrome from Discover. In Steam, choose <strong>Games</strong>, then <strong>Add a Non-Steam Game to My Library</strong>,
					and pick Chrome.
				</li>
				<li>
					Open the Chrome shortcut's <strong>Properties</strong>. At the end of <strong>Launch Options</strong>, add a space, then{" "}
					<code>--start-fullscreen --app=http://192.168.1.20:48213/</code> with your own address.
				</li>
				<li>Go back to Game Mode and start the shortcut. You can rename it DashHub.</li>
			</ol>
			<p>
				If the deck doesn't fill the screen, Game Mode kept Chrome's window at its default size. Add your screen's resolution to the launch options, width first,
				for example <code>--window-size=1280,800</code>.
			</p>
			<ul>
				<li>Steam Deck, LCD and OLED: 1280,800</li>
				<li>ASUS ROG Ally and Ally X: 1920,1080</li>
				<li>Lenovo Legion Go S: 1920,1200</li>
				<li>Lenovo Legion Go: 2560,1600</li>
			</ul>
			<p>On another device, use the resolution shown in its display settings.</p>

			<h2 id="troubleshoot">Troubleshooting</h2>
			<ul>
				<li>
					<strong>The page doesn't load.</strong> Check that both devices are on the same network and that your computer's firewall lets DashHub's port in.
				</li>
				<li>
					<strong>The device says it doesn't have access.</strong> Allow its address in <strong>Settings</strong>, <strong>Devices</strong>. If you allowed it
					before, its address probably changed.
				</li>
				<li>
					<strong>The deck says PC not reachable.</strong> DashHub isn't running or your computer is asleep. The page tries again every 10 seconds and comes back on
					its own.
				</li>
				<li>
					<strong>The deck doesn't fill the screen on a Steam Deck.</strong> Add your screen's resolution to Chrome's launch options, as shown in{" "}
					<a href="#handheld">Steam Deck and other handheld PCs</a>.
				</li>
				<li>
					<strong>It doesn't work away from home.</strong> DashHub only answers on your local network. Opening a port on your router doesn't help. A VPN that
					connects you to your home network does.
				</li>
			</ul>
		</DocPage>
	);
}
