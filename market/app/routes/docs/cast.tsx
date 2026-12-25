import { Link } from "react-router";
import { env } from "../../../server/env";
import { DocPage } from "../../components/DocPage";
import { NEST_GUIDE } from "../../content/discover";
import { article, crumbs, seo } from "../../seo";
import type { Route } from "./+types/cast";

const PATH = "/docs/cast";
const TITLE = "Cast DashHub to a Chromecast, TV or Nest Hub";
const DESCRIPTION = "Show your DashHub deck on a Google Nest Hub, a Chromecast or a TV with Chromecast built in. There is nothing to install on the device.";

const CONTENTS: [string, string][] = [
	["devices", "Devices that work"],
	["first", "Set it up the first time"],
	["add", "Add a device later"],
	["each", "Choose what each device shows"],
	["stops", "When the cast stops"],
	["troubleshoot", "Troubleshooting"],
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
			crumbs(origin, [
				["DashHub", "/"],
				["Docs", "/docs"],
				["Cast to a display", PATH],
			]),
		],
	});
}

export default function CastGuide() {
	return (
		<DocPage
			crumb="Cast to a display"
			title={TITLE}
			lede={DESCRIPTION}
			toc={CONTENTS}
			actions={
				<>
					<Link className="button primary" to="/download">
						Download DashHub
					</Link>
					<Link className="button" to={NEST_GUIDE.path}>
						What a Nest Hub can do
					</Link>
				</>
			}>
			<h2 id="devices">Devices that work</h2>
			<p>
				DashHub runs on your computer and sends the dashboard to the device over Google Cast. The device only shows it, so you install nothing on it and you
				don't need developer mode.
			</p>
			<ul>
				<li>
					<strong>With touch:</strong> Nest Hub (1st and 2nd generation) and Nest Hub Max. People also report touch working on the Lenovo Smart Display 7 and 10.
					You tap the keys right on the screen.
				</li>
				<li>
					<strong>Without touch:</strong> a Chromecast plugged into a screen, Chromecast with Google TV, the Google TV Streamer and TVs with Chromecast built in.
					They show your deck, but you can't tap it.
				</li>
				<li>
					<strong>Won't work:</strong> Nest Mini, Nest Audio and Google Home have no screen. The Lenovo Smart Clock can't show cast web pages.
				</li>
			</ul>
			<p>
				The deck is designed for the Nest Hub's 1024 × 600 screen and stretches to fill bigger ones. Landscape works best. The device and your computer must be on
				the same network. On a Mac, allow DashHub when macOS asks to find devices on your local network.
			</p>

			<h2 id="first">Set it up the first time</h2>
			<ol>
				<li>
					<Link to="/download">Install DashHub</Link> on your computer and open it. Its setup starts the first time.
				</li>
				<li>
					At <strong>Your screen</strong>, choose <strong>Cast device</strong>.
				</li>
				<li>
					DashHub searches your network for a few seconds. Pick your device under <strong>Devices found</strong>. If it isn't listed, choose{" "}
					<strong>Enter an address</strong> and type its IP address, such as 192.168.1.20. Your router's list of connected devices shows it.
				</li>
				<li>
					Choose <strong>Show it on the device</strong>. Your deck appears on the screen.
				</li>
			</ol>
			<p>
				Give the device a fixed address in your router (often called a DHCP reservation), and the same for your computer. DashHub then finds them every time.
			</p>

			<h2 id="add">Add a device later</h2>
			<ol>
				<li>
					In the DashHub editor, open <strong>Settings</strong>, then <strong>Devices</strong>. Go to <strong>Nest Hub or Chromecast</strong>.
				</li>
				<li>
					Choose <strong>Search the network</strong>, then pick the device under <strong>Found on the network</strong>. You can also type its address in{" "}
					<strong>Cast device address</strong> and choose <strong>Add</strong>.
				</li>
			</ol>
			<p>You can add up to 16 Cast devices. They appear under <strong>Your screens</strong>, and each row shows whether the device is connected.</p>

			<h2 id="each">Choose what each device shows</h2>
			<p>Choose <strong>Settings</strong> next to a device to open its settings.</p>
			<ul>
				<li>
					<strong>What this screen shows:</strong> <strong>Automatic profile</strong> switches profile based on what you do on the PC. <strong>A profile</strong> keeps it on
					one profile. <strong>Some pages</strong> limits it to the pages you pick.
				</li>
				<li>
					<strong>Don't interrupt what's playing:</strong> when this is on, DashHub waits until Spotify, YouTube or another app has finished with the device before
					taking it back.
				</li>
				<li>
					<strong>Navigation bar:</strong> where the bar sits and how thick it is.
				</li>
			</ul>
			<p>
				<strong>Remove this screen</strong> at the bottom stops DashHub from using the device.
			</p>

			<h2 id="stops">When the cast stops</h2>
			<p>
				A cast has no time limit. DashHub checks the device every 30 seconds and puts your deck back if something else took over the screen. If you turned on{" "}
				<strong>Don't interrupt what's playing</strong>, it waits for the other app to finish. <strong>Cast again</strong> in the device's settings takes the screen
				back right away.
			</p>
			<p>
				DashHub needs your computer awake. While it sleeps, the device shows a dim clock, and your deck comes back when the computer wakes up. 
			</p>
			<p>
				To stop casting for a while, choose <strong>Stop casting</strong> next to the device in <strong>Settings</strong>, <strong>Devices</strong>. DashHub leaves
				that screen alone, even after a restart, until you choose <strong>Start casting</strong>. Its settings stay as they are and your other screens keep going.
				The tray menu can do the same: it lists each Cast device when you have several, along with a way to start or stop them all.
			</p>

			<h2 id="troubleshoot">Troubleshooting</h2>
			<ul>
				<li>
					<strong>DashHub doesn't find the device.</strong> Check that it's on and on the same network as your computer, then choose <strong>Search</strong> again,
					or type its address instead.
				</li>
				<li>
					<strong>The device shows DashHub but the page never loads.</strong> Your computer's firewall is probably blocking DashHub. Let DashHub's port in. You
					find the port in <strong>Settings</strong>, <strong>Devices</strong>, <strong>Network settings</strong>.
				</li>
				<li>
					<strong>The device says Not connected.</strong> Open its settings. <strong>Cast status</strong> lists each step and shows a button next to the one that
					failed. <strong>Reconnect</strong> in the list also casts it again.
				</li>
				<li>
					<strong>Taps do nothing.</strong> Chromecast and TVs only show the deck. Use a Nest Hub or another touch display to tap keys.
				</li>
				<li>
					<strong>Casting still fails.</strong> <Link to="/docs/browser">Open your deck in a browser</Link> instead. Cast status shows a QR code for it.
				</li>
			</ul>
		</DocPage>
	);
}
