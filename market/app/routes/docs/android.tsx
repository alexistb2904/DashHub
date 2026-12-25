import { Link } from "react-router";
import { env } from "../../../server/env";
import { DocPage } from "../../components/DocPage";
import { article, crumbs, howTo, seo } from "../../seo";
import type { Route } from "./+types/android";

const PATH = "/docs/android";
const TITLE = "Control your PC from an Android phone or tablet";
const SEO_TITLE = "Android App to Control Your PC | DashHub Companion";
const DESCRIPTION = "The free DashHub Companion turns an Android 5 or later phone or tablet into a touch control panel for your PC. Pair it over Wi-Fi by scanning a code.";
const CONTENTS: [string, string][] = [
	["install", "Get the app"],
	["pair", "Pair over Wi-Fi"],
	["usb", "Install it with a USB cable"],
	["android-23-to-44", "Android 2.3 to 4.4"],
	["dedicated", "Set up a dedicated screen"],
	["manage", "Manage the screen from your PC"],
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
			howTo("Pair an Android phone or tablet with DashHub", [
				{ name: "Install the app", text: "Download the APK from the DashHub download page and open it on the phone or tablet, which needs Android 5 or later." },
				{ name: "Show a pairing code on the PC", text: "In DashHub, open Settings, Companion Apps and choose Pair an Android device." },
				{ name: "Scan the code", text: "In the app, tap Scan the code and point the camera at the code on the PC, then confirm." },
				{ name: "Choose what the screen can do", text: "Back on the PC, choose View to show your pages or Control to also make taps work on the PC." },
			]),
			crumbs(origin, [["DashHub", "/"], ["Docs", "/docs"], ["Android Companion", PATH]]),
		],
	});
}

export default function AndroidGuide() {
	return (
		<DocPage
			crumb="Android Companion"
			title={TITLE}
			lede={DESCRIPTION}
			toc={CONTENTS}
			actions={<Link className="button primary" to="/download#android-companion">Android download</Link>}>
			<h2 id="install">Get the app</h2>
			<p>
				You need a phone or tablet running Android 5 or later, and DashHub running on your PC. The PC still holds your pages,
				widgets and actions. The phone only shows them. For an older device, see <a href="#android-23-to-44">Android 2.3 to 4.4</a>.
			</p>
			<p>
				On Android 5, update <strong>Android System WebView</strong> from the Play Store first. The dashboard needs version 95 or later.
			</p>
			<p>
				Download the APK from <Link to="/download#android-companion">Android Companion</Link> on the download page, then open it on the phone.
				Android may ask you to allow installs from your browser. If you would rather use a cable, DashHub can <a href="#usb">install it for you</a>.
				You can also skip the app and <Link to="/docs/browser">open the dashboard in the phone's browser</Link>.
			</p>

			<h2 id="pair">Pair over Wi-Fi</h2>
			<p>Put the phone and the PC on the same Wi-Fi network first. A guest network often blocks devices from seeing each other.</p>
			<ol>
				<li>
					On the PC, open <strong>Settings → Companion Apps</strong> and choose <strong>Pair an Android device</strong>.
					During DashHub's first setup, choosing <strong>Android app</strong> as your screen opens the same place.
				</li>
				<li>
					Say whether the app is already on the phone. If it isn't, scan the <strong>download code</strong> with the phone's own camera, install the app,
					then choose <strong>The app is installed</strong>.
				</li>
				<li>
					In the app, tap <strong>Scan the code</strong> and point the camera at the <strong>pairing code</strong> on the PC, then confirm.
					No camera? Tap <strong>Enter a link or address</strong> and paste the pairing link instead.
					Each code works once and expires after two minutes.
				</li>
				<li>
					Back on the PC, choose what the screen can do. <strong>View</strong> shows your pages. <strong>Control</strong> also makes
					its taps work on the PC. You can change this later.
				</li>
			</ol>

			<h2 id="usb">Install it with a USB cable</h2>
			<p>
				If the phone doesn't have the app yet, DashHub can download it and install it over USB. This needs Android SDK Platform Tools on the PC
				and USB debugging turned on in the phone's developer options.
			</p>
			<ol>
				<li>Plug the phone into the PC with a data cable and approve the PC when the phone asks.</li>
				<li>On the PC, open <strong>Settings → Companion Apps</strong>, expand <strong>USB</strong> and choose <strong>Find devices</strong>.</li>
				<li>Next to the phone, choose <strong>Install</strong>. DashHub downloads the latest release and shows its progress until the app is on the phone.</li>
			</ol>
			<p>
				Wireless debugging (Android 11 or later) works the same way from <strong>ADB over Wi-Fi</strong>. Turn debugging off again once you no longer need it.
			</p>

			<h2 id="android-23-to-44">Android 2.3 to 4.4</h2>
			<p>
				The Companion app doesn't install on these versions. They can still show your dashboard with a small separate app, DashHub Viewer,
				which the device downloads from your PC. You need DashHub 0.5.0 or later, and Google Chrome, Microsoft Edge, Brave or Chromium on the PC.
				On Linux, the snap version of Chromium doesn't work.
			</p>
			<ol>
				<li>
					On the PC, open <strong>Settings → Companion Apps</strong> and turn on <strong>Show the dashboard on old tablets</strong>.
					An address appears below the switch.
				</li>
				<li>On the phone or tablet, open that address in the browser. It says it doesn't have access yet.</li>
				<li>On the PC, allow the device in <strong>Settings → Devices</strong>. Its page continues by itself.</li>
				<li>
					On the device, tap <strong>Download the app</strong> and install it. If Android refuses, turn on <strong>Unknown sources</strong> in
					its security settings.
				</li>
				<li>Go back to the page in the browser and tap <strong>Open the app</strong>. Your dashboard appears.</li>
			</ol>
			<p>
				Your PC draws the pages for the device, so the option is off by default. Expect about 500 MB of memory while a device is connected, and more
				processor time on animated pages. Sounds play on the PC. To change the address or quit, press the device's Back button. This doesn't work with a
				DashHub server.
			</p>

			<h2 id="dedicated">Set up a dedicated screen</h2>
			<p>
				Once paired, the app opens straight to your dashboard. It then asks how you use the device. With <strong>Now and then</strong>, Android
				turns the screen off as usual. With <strong>Dedicated screen</strong>, the screen stays on while plugged in and dims to black when
				nobody touches it. You can switch later in the app, or turn off <strong>Open the dashboard at launch</strong>.
			</p>
			<p>
				A dedicated device can also use DashHub as its Home app, so pressing Home brings the dashboard back. This is optional and Android asks you to confirm it.
				It doesn't unlock the device or wake a screen that is fully off.
			</p>

			<h2 id="manage">Manage the screen from your PC</h2>
			<p>
				Pick the device in <strong>Companion Apps</strong> to see its battery, charging state and network. From there you can change
				its brightness, standby, OLED protection and battery protection, switch between View and Control, and change media volume or
				ringer mode where Android allows it. While the app is open, changes reach the phone within a second or two.
			</p>
			<ul>
				<li>Brightness only applies to the dashboard. The phone's own brightness setting stays as it is.</li>
				<li>OLED protection is on by default. It moves the whole screen by a few pixels every minute so nothing burns in.</li>
				<li>
					Battery protection keeps the screen on while on battery, down to the level you pick (30% by default).
					Below it, Android turns the screen off as usual. It doesn't stop the phone from charging past a level.
				</li>
			</ul>
			<p>
				To disconnect a device for good, choose <strong>Forget device</strong> in its settings on the PC. It loses access right away and has to be paired again.
			</p>

			<h2 id="troubleshoot">Troubleshooting</h2>
			<ul>
				<li><strong>The code will not scan.</strong> Paste the pairing link instead. If two minutes have passed, show a new code on the PC.</li>
				<li><strong>The dashboard will not connect.</strong> Check that DashHub is running on the PC and that both devices are on the same network.</li>
				<li><strong>The buttons do nothing when tapped.</strong> Open the device in <strong>Companion Apps</strong> and switch it to <strong>Control</strong>.</li>
				<li><strong>DashHub can't install the app over USB.</strong> Check that the phone approved the PC and shows up under <strong>Find devices</strong>, or download the APK on the phone instead.</li>
			</ul>
		</DocPage>
	);
}
