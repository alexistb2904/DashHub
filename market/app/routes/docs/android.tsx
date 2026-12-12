import { Link } from "react-router";
import { env } from "../../../server/env";
import { DocPage } from "../../components/DocPage";
import { article, crumbs, seo } from "../../seo";
import type { Route } from "./+types/android";

const PATH = "/docs/android";
const TITLE = "DashHub Companion for Android";
const DESCRIPTION = "Use an Android phone or tablet as a DashHub control deck. Pair over Wi-Fi, set up a dedicated screen, and manage its display from your PC.";
const CONTENTS: [string, string][] = [
	["install", "What you need"],
	["pair", "Pair over Wi-Fi"],
	["dedicated", "Set up a dedicated screen"],
	["manage", "Manage the screen from your PC"],
	["troubleshoot", "Troubleshooting"],
];

export const loader = () => ({ origin: env.publicUrl });

export function meta({ loaderData }: Route.MetaArgs) {
	const origin = loaderData?.origin ?? env.publicUrl;
	return seo({
		title: TITLE,
		description: DESCRIPTION,
		origin,
		path: PATH,
		jsonLd: [
			article(origin, { title: TITLE, description: DESCRIPTION, path: PATH }),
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
			actions={<Link className="button" to="/download#android-companion">Android download</Link>}>
			<h2 id="install">What you need</h2>
			<p>
				Use a phone or tablet running Android 8 or later and a desktop version of DashHub that has <strong>Settings → Companion apps</strong>.
				Keep DashHub running on the PC: it still handles your profiles, widgets and actions.
			</p>
			<p>
				Look for the APK under <Link to="/download#android-companion">Android Companion</Link> on the download page.
				If there is no public APK yet, you can still <Link to="/docs/faq#tablet">open the dashboard in your browser</Link>.
			</p>

			<h2 id="pair">Pair over Wi-Fi</h2>
			<ol>
				<li>Connect the phone and PC to the same local network. You do not need USB debugging for Wi-Fi pairing.</li>
				<li>On the PC, go to <strong>Settings → Companion apps</strong> and choose <strong>Pair an Android device</strong>.</li>
				<li>In the Android app, scan the QR code or paste the pairing link. Confirm pairing on the phone. The QR code is single-use and expires after two minutes.</li>
				<li>If you want to press buttons on the deck, grant <strong>Control</strong> to the device under <strong>Settings → Devices → Browsers</strong> on the PC. Pairing alone gives the dashboard view access.</li>
			</ol>

			<h2 id="dedicated">Set up a dedicated screen</h2>
			<p>
				Choose <strong>Occasional use</strong> if you want Android to handle the screen timeout as usual.
				Choose <strong>Dedicated screen</strong> for a tablet that lives on your desk: it can open the saved dashboard on launch,
				stay awake while charging and dim to a black standby screen. You can change that choice later.
			</p>
			<p>
				Android can use DashHub as its Home app if you select it in system settings. This is optional.
				It does not unlock Android or wake a fully powered-off display.
			</p>

			<h2 id="manage">Manage the screen from your PC</h2>
			<p>
				Pick the device in <strong>Companion apps</strong> to see its battery level, charging status and network connection.
				You can also adjust the companion's brightness, standby and OLED options, and change media volume or ringer mode where Android allows it.
				The brightness setting affects DashHub, not the whole phone.
			</p>
			<p>
				To disconnect a device permanently, forget it in <strong>Companion apps</strong>.
				If you granted it browser control separately, remove that permission under <strong>Devices → Browsers</strong> as well.
			</p>

			<h2 id="troubleshoot">Troubleshooting</h2>
			<ul>
				<li><strong>The QR code will not scan.</strong> Paste the pairing link instead. If it has expired, create a new code on the PC.</li>
				<li><strong>The dashboard will not connect.</strong> Check that DashHub is running and both devices are on the same local network. A guest Wi-Fi network may block access to the PC.</li>
				<li><strong>You can see the deck but cannot use its buttons.</strong> Check the device's <strong>Control</strong> permission in <strong>Devices → Browsers</strong>.</li>
			</ul>
			<p>
				For a dedicated device, <strong>Companion apps</strong> also offers optional USB and wireless ADB connections.
				Wireless debugging requires Android 11 or later and <a href="https://developer.android.com/tools/releases/platform-tools">Android SDK Platform Tools</a> on the PC.
				Use Wi-Fi pairing unless you specifically need ADB, and disable debugging when you no longer need it.
			</p>
		</DocPage>
	);
}
