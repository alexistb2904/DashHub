import { useEffect } from "react";
import { Link } from "react-router";
import { env } from "../../../server/env";
import { Icon } from "../../components/Icon";
import { Rich } from "../../components/Rich";
import { crumbs, faqPage, plain, seo } from "../../seo";
import faqCss from "../../styles/faq.css?url";
import type { Route } from "./+types/faq";

type Question = { id: string; q: string; a: string[] };
type Group = { id: string; title: string; questions: Question[] };

const REPO = "https://github.com/alexistb2904/DashHub";

const GROUPS: Group[] = [
	{
		id: "start",
		title: "Getting started",
		questions: [
			{
				id: "what",
				q: "What is DashHub?",
				a: [
					"An app for your PC that puts a grid of keys and widgets on another screen: a Nest Hub, a tablet, an old phone or any browser on your network. You tap that screen to run your music, Discord, your stream, your lights, your apps and your AI agents.",
					"You build every page yourself in an editor on the PC, and the screen updates while you work.",
				],
			},
			{
				id: "free",
				q: "Is it free?",
				a: [
					`Yes. DashHub is free and open source under the MIT licence. There's no paid edition, no subscription and no account to create. The code is on [GitHub](${REPO}).`,
				],
			},
			{
				id: "need",
				q: "What do I need?",
				a: [
					"A PC running Windows 10 or 11, Linux, or macOS on Apple silicon. Then a second screen on the same local network: an Android phone or tablet with the DashHub Companion app, anything with a web browser (an iPad, a laptop or an Amazon Echo Show), or a Google Nest Hub or another Google Cast display.",
				],
			},
			{
				id: "stream-deck",
				q: "Do I need a Stream Deck?",
				a: [
					"No. DashHub puts shortcut keys, sliders and live widgets on a screen you already own. If you already have a Stream Deck, DashHub can drive its keys too. See how it compares with [Stream Deck and Stream Deck Mobile](/compare/stream-deck) or [Macro Deck](/compare/macro-deck).",
				],
			},
			{
				id: "account",
				q: "Do I need an account or admin rights?",
				a: [
					"No account. On Windows the installer sets DashHub up for your user only, without admin rights. On Linux, the .deb and .rpm packages install with sudo like any other package.",
					"Some extensions ask you to sign in to your own Twitch, YouTube or Spotify account, and only once you turn them on.",
				],
			},
			{
				id: "setup",
				q: "How long does setup take?",
				a: [
					"A few minutes. On first launch an assistant picks the language, finds your screen on the network, spots the apps installed on your PC, connects the ones you pick and builds your first profiles. You can skip any step and finish it later in the editor.",
				],
			},
			{
				id: "languages",
				q: "Which languages does the app speak?",
				a: ["English and French. You choose during setup, or let DashHub follow your system's language."],
			},
		],
	},
	{
		id: "screens",
		title: "Screens and devices",
		questions: [
			{
				id: "which-screens",
				q: "Which screens work?",
				a: [
					"Anything that can open a web page. DashHub was designed on a first-generation Google Nest Hub (a 1024 × 600 touch screen) and is tested on one every day. The second-generation Nest Hub has been tested too and works the same. The grid stretches to fill other screens, and landscape works best.",
					"The Nest Hub Max and the Lenovo Smart Display 7 and 10 should work with touch, going by what other people report, but they aren't tested here. A Chromecast, a Google TV Streamer or a TV with Chromecast built in shows the page without touch, so it's a screen to look at. Speakers like the Nest Mini have no screen, and the Lenovo Smart Clock can't show cast pages.",
						"An Amazon Echo Show opens the page in its Silk browser, with one catch: Silk can drop back to the home screen, so you may have to open the page again ([more below](#echo-show)).",
				],
			},
			{
				id: "without-nest",
				q: "Can I use DashHub without a Nest Hub?",
				a: [
					"Yes. Reuse an old phone or tablet, an iPad, a spare laptop, or a second monitor attached to your PC. You can [try the web editor](/demo/editor.html) without installing DashHub or pairing a screen.",
					"For live controls, run DashHub on your PC. On a separate device on the same local network, open the address shown in DashHub, then allow that device in DashHub under Settings, Devices. For a second monitor on the same PC, open the panel in a browser and move the window over.",
				],
			},
			{
				id: "tablet",
				q: "Does it work on an iPad, an iPhone or an Android tablet?",
				a: [
					"Yes, in the browser. Open the address DashHub shows you (http://your PC's address:port/) in Safari, Chrome, Firefox or Edge. Allow it in DashHub first, since only the screens you pick may connect.",
					"On Android, you can also use the optional [companion app](/docs/android) to pair over Wi-Fi and manage the screen from your PC.",
				],
			},
			{
				id: "echo-show",
				q: "Can I use DashHub on an Amazon Echo Show?",
				a: [
					"Yes, in its Silk browser. Start DashHub on your PC and connect the Echo Show to the same local network. Then open Silk on the Echo Show and go to the page address DashHub shows you (http://your PC's address:port/). Allow the Echo Show in DashHub first, like any other device.",
					"You don't need Google Cast, an Alexa skill or Home Assistant, and nothing changes on the Echo. Silk opens the same web page as any other browser. There's no native Echo integration, and DashHub hasn't been tested on every Echo Show model.",
					"Silk can go back to the Echo's home screen after a while without use, or after a restart. When that happens, open the page again in Silk.",
				],
			},
			{
				id: "how-many",
				q: "How many screens can I use at once?",
				a: [
					"Several. DashHub keeps up to 16 Cast displays showing its page, and you can allow up to 64 other devices by address, or open the pages to your whole local network. Every screen shows the same live state.",
					"Each Cast display can open its own profile or its own set of pages, so the one by the keyboard can show the stream deck while the one on the shelf shows music.",
				],
			},
			{
				id: "nest-install",
				q: "Do I need a jailbreak or custom OS to use a Google Nest Hub as a dashboard?",
				a: ["No. DashHub runs on your PC and sends its dashboard to the Nest Hub over Google Cast. You don’t install anything on the Hub or turn on developer mode. Follow the [Google Nest Hub dashboard guide](/guides/google-nest-hub-dashboard) to set it up."],
			},
			{
				id: "view-only",
				q: "Can a screen just watch, without pressing keys?",
				a: [
					"Yes. Every device you allow is either view only or control. A view-only screen shows your pages but its taps do nothing. When an agent waits for an answer, it sees that one is waiting and for how long, but not the command, the files or the session log.",
				],
			},
		],
	},
	{
		id: "antivirus",
		title: "Antivirus and security warnings",
		questions: [
			{
				id: "virus",
				q: "My antivirus flags the installer. Is DashHub a virus?",
				a: [
					"No. A few engines on VirusTotal flag the Windows installers, and these are false positives. DashHub presses keys, opens and closes apps and runs commands on your PC, and automated scanners can read that as suspicious.",
					`The installers also aren't signed with a certificate Windows recognizes, which makes a flag more likely. Every line of code is on [GitHub](${REPO}) if you want to check what it does.`,
				],
			},
			{
				id: "smartscreen",
				q: 'Windows shows a blue "Windows protected your PC" box. What do I do?',
				a: ["That's SmartScreen, which warns about apps it hasn't seen much yet. Click More info, then Run anyway. It only shows the first time."],
			},
			{
				id: "mac-blocked",
				q: "macOS won't open DashHub.",
				a: ["The macOS build isn't signed either, so macOS blocks it the first time. Open System Settings, then Privacy and Security, and click Open Anyway."],
			},
			{
				id: "changes",
				q: "What does DashHub change on my computer?",
				a: [
					"It installs for your user and keeps its settings and pages in one folder: %APPDATA%\\com.dashhub.desktop on Windows, ~/.local/share/com.dashhub.desktop on Linux, and ~/Library/Application Support/com.dashhub.desktop on macOS. It starts when you sign in, which you can turn off in Settings, General.",
					"When you link an AI agent, DashHub adds its hooks to that agent's settings file and backs the file up first. Removing the hooks puts it back.",
				],
			},
		],
	},
	{
		id: "privacy",
		title: "Privacy and your network",
		questions: [
			{
				id: "data",
				q: "What data leaves my PC?",
				a: [
					"Only what an extension needs to work. Your city name goes to Open-Meteo for the weather, the song title and artist go to the lyrics sites (LRCLIB, Unison, lrc.red and lrcmux), and Discord runs its own sign-in. Twitch, YouTube and Spotify talk to those services with your own account once you sign in.",
					"The app has no analytics. It checks GitHub for new versions at startup and every six hours, and you can turn that off.",
				],
			},
			{
				id: "internet",
				q: "Does it need the internet?",
				a: [
					"Your PC and your screens talk over your local network. The extensions that rely on an online service need the internet for that part: the weather, lyrics, Twitch, YouTube, Spotify and Streamlabs alerts.",
				],
			},
			{
				id: "wifi",
				q: "Can someone else on my Wi-Fi control my PC?",
				a: [
					"Not unless you let them. By default only the PC itself and the Cast display you picked can connect, and every other device is refused. You allow others one at a time, as view only or control. Opening the pages to the whole network is off by default, and full control asks you to confirm.",
					"The editor, and anything that changes your setup, only answers on the PC itself. A screen can only run the keys you set up, never a command of its own.",
				],
			},
			{
				id: "remote",
				q: "Can I use it away from home?",
				a: [
					"Yes, if you set it up. By default DashHub only answers on your home network, and there's no cloud service or relay in between. Connect the remote device through a VPN that reaches your home network (WireGuard on your router or a Tailscale subnet router, for example), open your PC's local address on it, and allow the device's VPN address in DashHub.",
					"Forwarding the port on your router doesn't work: DashHub refuses requests sent to anything but the PC's own address, to keep malicious web pages out. The pages are plain HTTP, so keep them behind a VPN.",
				],
			},
			{
				id: "secrets",
				q: "Where are my passwords and tokens kept?",
				a: ["On your PC. They never reach a screen, an exported profile or the log."],
			},
		],
	},
	{
		id: "versions",
		title: "Windows, Linux and macOS",
		questions: [
			{
				id: "which-download",
				q: "Which version should I download?",
				a: [
					"On Windows, the 64-bit installer for Windows 10 and 11, or the 32-bit one for an older PC. On Linux, the .deb for Debian, Ubuntu, Mint or Pop!_OS, the .rpm for Fedora or openSUSE, and the AppImage for everything else. On a Mac, the .dmg for Apple silicon (M1 and later). The [download page](/download) picks your system for you.",
				],
			},
			{
				id: "mac",
				q: "Is the macOS version complete?",
				a: [
					"No. It runs the Hub, the editor, casting, your AI agents, Discord and the extensions that talk over the network, but it can't press keys, control apps, read what's playing, show notifications or read batteries. Nobody has tested it on a real Mac yet. If you try it, [tell us how it went](" +
						REPO +
						"/issues).",
				],
			},
			{
				id: "linux",
				q: "Does Linux get the same features as Windows?",
				a: [
					"Nearly all of them. DashHub was tested on Manjaro with KDE Plasma 6, Wayland and PipeWire, and is built to work on GNOME and X11 too. It uses your desktop's own services for sound, media, batteries and power.",
					"Two things differ: Logitech G HUB doesn't exist on Linux, and SteelSeries support covers Arctis headsets instead of Sonar. With the AppImage, a one-time step lets DashHub press keys and read your headset. The .deb and .rpm do it for you.",
				],
			},
			{
				id: "updates",
				q: "Does it update itself?",
				a: [
					"Yes, on all three. DashHub downloads a new version in the background, checks its signature, and installs it when you click Restart to update in Settings or in the tray menu.",
				],
			},
		],
	},
	{
		id: "extensions",
		title: "Extensions",
		questions: [
			{
				id: "apps",
				q: "Which apps does it work with?",
				a: [
					"Out of the box: OBS Studio, Streamlabs Desktop, Twitch, YouTube Live, Spotify, Discord, SteelSeries Sonar, Home Assistant, Philips Hue, Elgato lights and AI agents such as Claude Code, Codex, Copilot CLI, Gemini CLI, Cursor and OpenCode. There's also the weather, desktop notifications, batteries, network checks with Wake-on-LAN, the clipboard, habit streaks, and API requests that put any web API on a tile or send a webhook from a key.",
					"The [catalog](/extensions) lists those plus the ones other people write, and the app installs them in one click.",
				],
			},
			{
				id: "agents",
				q: "Which AI agents can I answer from the screen?",
				a: [
					"Claude Code, Codex, GitHub Copilot CLI, Muse Code and OpenCode can ask for permission on the screen, and you allow or deny from there. Gemini CLI, Cursor, Antigravity, Amp and Hermes Agent show what they're doing, but their permission requests stay on the PC.",
					"A request that runs out of time goes back to the agent's own dialog. DashHub never allows anything by default.",
				],
			},
			{
				id: "import",
				q: "Is it safe to import someone else's profile?",
				a: [
					"DashHub shows what the file holds before anything changes, and nothing runs during the import. Actions that run commands, open apps, put the PC to sleep, type text, call the network or act on Home Assistant devices arrive switched off, along with every imported automation, until you turn each one on.",
				],
			},
			{
				id: "custom-html",
				q: "Can I build my own widget without writing an extension?",
				a: [
					"Yes. Add Custom HTML from the Essentials section of the editor and paste your HTML, CSS and JavaScript into the widget settings. The widget can read the DashHub variables you share with it and run configured actions when tapped.",
					"The [Custom HTML guide](/docs/custom-html) has copyable examples for a media player and a gauge, plus a reference for adding your own settings.",
				],
			},
			{
				id: "write",
				q: "Can I write my own extension?",
				a: [
					"Yes. A simple one is a Python file of about thirty lines, plus a widget if you want one. Start from the template in the repository, then follow the [publishing guide](/publishing) to list it in the catalog.",
				],
			},
		],
	},
	{
		id: "trouble",
		title: "Troubleshooting",
		questions: [
			{
				id: "cast-drops",
				q: "My Nest Hub stops showing DashHub after a while.",
				a: [
					"Nest Hubs sometimes drop a cast. DashHub notices and puts the page back by itself, waiting a little longer after each failure, two minutes at most. After a minute without news from the screen, DashHub marks it as not connected. Settings, Devices shows where it's stuck, with a Reconnect button that takes the screen back and a QR code to open the page in a browser instead.",
				],
			},
			{
				id: "blank",
				q: "The page shows on the screen but never connects.",
				a: ["The screen reached the page but not your PC. Check that your firewall lets DashHub's port in, and that the screen and the PC are on the same network."],
			},
			{
				id: "refused",
				q: "My tablet or phone gets refused.",
				a: ["It has to be allowed first. A device that was refused shows up in DashHub's access settings, so you can allow it in one click, as view only or control."],
			},
			{
				id: "linux-keys",
				q: "Keys don't type anything on Linux.",
				a: ["With the AppImage, do the one-time device step from the [download page](/download) so DashHub can press keys. The .deb and .rpm already handle it."],
			},
			{
				id: "spotify",
				q: "The Spotify keys don't do anything.",
				a: [
					"Playback commands go through Spotify, which only accepts them from Premium accounts. DashHub tells you when Spotify refuses. The Now playing widget still plays and pauses without the extension.",
				],
			},
			{
				id: "bug",
				q: "Where do I report a bug?",
				a: [`Open an issue on [GitHub](${REPO}/issues). Say which system you're on and which screen you use.`],
			},
		],
	},
];

type Cell = boolean | string;
const COMPARE: { feature: string; cells: [Cell, Cell, Cell] }[] = [
	{ feature: "Package", cells: ["Installer, 64-bit and 32-bit", ".deb, .rpm and AppImage", ".dmg for Apple silicon"] },
	{ feature: "Tested", cells: ["Every day", "On KDE Plasma", "Not on a real Mac yet"] },
	{ feature: "Hub, editor, profiles and automations", cells: [true, true, true] },
	{ feature: "Cast to a Nest Hub, or any browser as a screen", cells: [true, true, true] },
	{ feature: "AI agents and Discord", cells: [true, true, true] },
	{ feature: "OBS, Streamlabs, Twitch, YouTube, Spotify, Home Assistant, Hue, Elgato, weather", cells: [true, true, true] },
	{ feature: "Profiles that follow the app in front", cells: [true, "X11, KDE, Hyprland and Sway", true] },
	{ feature: "Keyboard, mouse, apps, lock and sleep", cells: [true, true, false] },
	{ feature: "PC volume and now playing", cells: [true, true, false] },
	{ feature: "Desktop notifications", cells: [true, true, false] },
	{ feature: "Clipboard", cells: [true, true, false] },
	{ feature: "Batteries", cells: ["Bluetooth, Logitech G HUB, Xbox and PS5 controllers", "Devices your system reports, SteelSeries headsets", false] },
	{ feature: "SteelSeries", cells: ["Sonar, through SteelSeries GG", "Arctis headsets", false] },
	{ feature: "Updates itself", cells: [true, true, true] },
];

export const loader = () => ({ origin: env.publicUrl });

export const links: Route.LinksFunction = () => [{ rel: "stylesheet", href: faqCss }];

export function meta({ loaderData: data }: Route.MetaArgs) {
	const origin = data?.origin ?? "";
	return seo({
		title: "DashHub FAQ: Phones, Tablets, Nest Hub and Setup",
		description: "Which phones, tablets and screens work with DashHub, how to set them up, what it needs from your PC, antivirus warnings and privacy.",
		origin,
		path: "/docs/faq",
		jsonLd: [
			faqPage(GROUPS.flatMap((g) => g.questions).map((item) => ({ q: item.q, a: item.a.map(plain).join("\n\n") }))),
			crumbs(origin, [
				["DashHub", "/"],
				["Docs", "/docs"],
				["FAQ", "/docs/faq"],
			]),
		],
	});
}

function useOpenFromHash() {
	useEffect(() => {
		const open = () => {
			const target = location.hash && document.getElementById(decodeURIComponent(location.hash.slice(1)));
			if (target instanceof HTMLDetailsElement) target.open = true;
		};
		open();
		addEventListener("hashchange", open);
		return () => removeEventListener("hashchange", open);
	}, []);
}

function Mark({ cell }: { cell: Cell }) {
	if (cell === true) return <Icon name="check" size={20} label="Yes" />;
	if (cell === false) return <span className="no">No</span>;
	return <>{cell}</>;
}

export default function Faq() {
	useOpenFromHash();
	return (
		<main id="main" className="page faq-page">
			<header className="faq-head">
				<p className="crumbs">
					<Link to="/docs">Docs</Link> / FAQ
				</p>
				<h1>Questions and answers</h1>
				<p className="lede">What people ask before they install DashHub, and after.</p>
			</header>

			<div className="faq-layout">
				<nav className="faq-toc" aria-label="Topics">
					<ul>
						{GROUPS.map((g) => (
							<li key={g.id}>
								<a href={`#${g.id}`}>{g.title}</a>
							</li>
						))}
						<li>
							<a href="#compare">Compare the versions</a>
						</li>
					</ul>
				</nav>

				<div className="faq-body">
					{GROUPS.map((g) => (
						<section key={g.id} id={g.id} className="faq-group" aria-labelledby={`${g.id}-title`}>
							<h2 id={`${g.id}-title`}>{g.title}</h2>
							{g.questions.map((item) => (
								<details key={item.id} id={item.id} className="faq-item">
									<summary>
										<span>{item.q}</span>
										<svg className="faq-sign" viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">
											<rect x="4" y="11" width="16" height="2" rx="1" />
											<rect className="faq-bar" x="11" y="4" width="2" height="16" rx="1" />
										</svg>
									</summary>
									<div className="faq-answer">
										{item.a.map((p, i) => (
											<p key={i}>
												<Rich text={p} />
											</p>
										))}
									</div>
								</details>
							))}
							{g.id === "versions" && (
								<div id="compare" className="compare">
									<h3>What each version can do</h3>
									<div className="compare-scroll" role="region" aria-labelledby="compare-caption" tabIndex={0}>
										<table>
											<caption id="compare-caption" className="sr">
												DashHub on Windows, Linux and macOS, feature by feature
											</caption>
											<thead>
												<tr>
													<td />
													<th scope="col">
														<Icon name="windows" size={18} />
														Windows
													</th>
													<th scope="col">
														<Icon name="linux" size={18} />
														Linux
													</th>
													<th scope="col">
														<Icon name="apple" size={18} />
														macOS
													</th>
												</tr>
											</thead>
											<tbody>
												{COMPARE.map((row) => (
													<tr key={row.feature}>
														<th scope="row">{row.feature}</th>
														{row.cells.map((cell, i) => (
															<td key={i} className={typeof cell === "string" ? "text" : undefined}>
																<Mark cell={cell} />
															</td>
														))}
													</tr>
												))}
											</tbody>
										</table>
									</div>
									<p className="fine">
										Every version is free and comes from the same code. The macOS build has fewer integrations: the parts that drive the PC itself only exist
										for Windows and Linux so far.
									</p>
								</div>
							)}
						</section>
					))}

					<aside className="faq-more">
						<h2>Still stuck?</h2>
						<p>Open an issue and describe what you see. Say which system and which screen you use, so the first reply can already help.</p>
						<div className="actions">
							<a className="btn primary" href={`${REPO}/issues`}>
								Open an issue on GitHub
							</a>
							<Link className="btn" to="/download">
								Download DashHub
							</Link>
						</div>
					</aside>
				</div>
			</div>
		</main>
	);
}
