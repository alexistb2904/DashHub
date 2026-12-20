import { useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import { type Asset, dashhub } from "../../../server/dashhub";
import { androidDownload } from "../../../server/android-download";
import { env } from "../../../server/env";
import { Icon, type IconName } from "../../components/Icon";
import { NEST_GUIDE, PHONE_GUIDE } from "../../content/discover";
import { crumbs, DISCORD, seo, webPage } from "../../seo";
import type { Route } from "./+types/download";

type Desktop = "windows" | "mac" | "linux";
type Os = Desktop | "android";

export async function loader() {
	const { versions, assets } = await dashhub();
	const find = (re: RegExp) => assets.find((a) => re.test(a.name)) ?? null;
	return {
		version: versions[0] ?? null,
		android: androidDownload(assets),
		windows: find(/_x64-setup\.exe$/),
		windows32: find(/_x86-setup\.exe$/),
		mac: find(/_aarch64\.dmg$/),
		appimage: find(/\.AppImage$/),
		deb: find(/_amd64\.deb$/),
		rpm: find(/\.x86_64\.rpm$/),
		releases: `https://github.com/${env.dashhubRepo}/releases/latest`,
		source: `https://github.com/${env.dashhubRepo}`,
		issues: `https://github.com/${env.dashhubRepo}/issues`,
		rules: `https://raw.githubusercontent.com/${env.dashhubRepo}/main/packaging/linux/70-dashhub.rules`,
		compose: `https://raw.githubusercontent.com/${env.dashhubRepo}/main/packaging/docker/compose.yaml`,
		serverReleases: `https://github.com/${env.dashhubRepo}/releases?q=server-v&expanded=true`,
		image: `ghcr.io/${env.dashhubRepo.split("/")[0].toLowerCase()}/dashhub-server`,
		imagePage: `https://github.com/${env.dashhubRepo}/pkgs/container/dashhub-server`,
		origin: env.publicUrl,
	};
}

export function meta({ loaderData: d }: Route.MetaArgs) {
	if (!d) return [];
	const title = "Download DashHub for Windows, macOS, Linux and Android";
	const description = "Free DashHub installers for Windows, Linux and macOS on Apple silicon, plus the Android Companion app that turns a phone or tablet into your deck.";
	return seo({
		title,
		description,
		origin: d.origin,
		path: "/download",
		jsonLd: [
			webPage(d.origin, { name: title, description, path: "/download" }),
			crumbs(d.origin, [
				["DashHub", "/"],
				["Download", "/download"],
			]),
		],
	});
}

function detect(): Os | null {
	const nav = navigator as Navigator & { userAgentData?: { platform?: string } };
	const p = `${nav.userAgentData?.platform ?? ""} ${navigator.userAgent}`.toLowerCase();
	if (p.includes("android")) return "android";
	if (/iphone|ipad/.test(p)) return null;
	if (p.includes("win")) return "windows";
	if (p.includes("mac")) return "mac";
	if (p.includes("linux") || p.includes("x11")) return "linux";
	return null;
}

const mb = (a: Asset) => `${Math.round(a.size / 1e6)} MB`;
const smooth = () => (matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth");
type Screen = "cast" | "android" | "browser";
const SCREENS: { id: Screen; name: string; sub: string; icon: IconName }[] = [
	{ id: "android", name: "Android app", sub: "A phone or tablet with the Companion app", icon: "phone" },
	{ id: "browser", name: "Web browser", sub: "Tablet, iPad, Echo Show, second monitor", icon: "computer" },
	{ id: "cast", name: "Cast display", sub: "Nest Hub, Chromecast, TV with Chromecast", icon: "broadcast" },
];

export default function Download({ loaderData: d }: Route.ComponentProps) {
	const [mine, setMine] = useState<Os | null>(null);
	const [picked, setPicked] = useState<Os | null>(null);
	useEffect(() => setMine(detect()), []);
	useEffect(() => {
		if (picked === "linux") document.getElementById("linux-steps")?.scrollIntoView({ behavior: smooth(), block: "nearest" });
	}, [picked]);

	const tiles: { os: Desktop; name: string; icon: IconName; file: Asset | null; note: string }[] = [
		{ os: "windows", name: "Windows", icon: "windows", file: d.windows, note: "Windows 10 and 11, 64-bit" },
		{ os: "mac", name: "macOS", icon: "apple", file: d.mac, note: "Apple silicon (M1 and later)" },
		{ os: "linux", name: "Linux", icon: "linux", file: d.appimage ?? d.deb, note: "AppImage, .deb or .rpm" },
	];
	const phone = mine === "android";
	const [screen, setScreen] = useState<Screen>("android");
	const tabs = useRef<HTMLDivElement>(null);
	const [litAndroid, setLitAndroid] = useState(false);
	// The screen tabs sit below the fold on a phone, so the Android tab switches on when it scrolls into view.
	useEffect(() => {
		if (!phone || !tabs.current) return;
		const io = new IntersectionObserver(([e]) => e.isIntersecting && (setLitAndroid(true), io.disconnect()), { threshold: 0.6 });
		io.observe(tabs.current);
		return () => io.disconnect();
	}, [phone]);

	return (
		<main id="main" className="download-page">
			<section className="dl-hero">
				<span className="dl-orb" aria-hidden="true" />
				<img className="dl-logo" src="/logo.svg" width="80" height="80" alt="" />
				<h1>Get DashHub</h1>
				<p className="lede">
					Free and open source, with no account needed. Install it on your computer, then choose the screen that shows your deck.
					{d.version && <span className="ver">Version {d.version}</span>}
				</p>
				{phone &&
					(d.android ? (
						<a className="button primary dl-jump" href={d.android.url} data-track="download_click" data-track-os="android">
							<Icon name="download" size={18} />
							Get the Android app · {mb(d.android)}
						</a>
					) : (
						<a
							className="button primary dl-jump"
							href="#android-companion"
							onClick={(e) => {
								e.preventDefault();
								document.getElementById("android-companion")?.scrollIntoView({ behavior: smooth() });
							}}>
							<Icon name="phone" size={18} />
							Set up your phone
						</a>
					))}
			</section>

			<section className="dl-step" aria-labelledby="step-pc">
				<header className="dl-step-head">
					<span className="dl-num" aria-hidden="true">
						1
					</span>
					<div>
						<h2 id="step-pc">Install it on your computer</h2>
						<p>DashHub runs in the tray and serves your pages to every screen you connect.</p>
					</div>
				</header>

				<div className="os-grid">
					{tiles.map((t, i) => {
						const linux = t.os === "linux";
						const body = (
							<>
								{mine === t.os && <span className="os-badge">Your computer</span>}
								<span className="os-glyph">
									<Icon name={t.icon} size={40} />
								</span>
								<strong>{t.name}</strong>
								<span className="os-note">{t.note}</span>
								<span className="os-cta">
									<Icon name={linux ? "terminal" : "download"} size={18} />
									{linux ? "See the options" : t.file ? `Download · ${mb(t.file)}` : "Open the releases"}
								</span>
							</>
						);
						const cls = `os-tile${mine === t.os ? " mine" : ""}${picked === t.os ? " picked" : ""}`;
						const style = { "--i": i } as React.CSSProperties;
						return (
							<div key={t.os} className="os-cell">
								{linux ? (
									<button
										type="button"
										className={cls}
										style={style}
										aria-expanded={picked === "linux"}
										aria-controls="linux-steps"
										onClick={() => setPicked(picked === "linux" ? null : "linux")}>
										{body}
									</button>
								) : (
									<a
										className={cls}
										style={style}
										href={t.file?.url ?? d.releases}
										onClick={() => setPicked(t.os)}
										data-track="download_click"
										data-track-os={t.os}>
										{body}
									</a>
								)}
								{t.os === "windows" && d.windows32 && (
									<p className="os-alt">
										Older 32-bit PC?{" "}
										<a href={d.windows32.url} onClick={() => setPicked("windows")}>
											Get the x86 version
										</a>
									</p>
								)}
								{t.os === "mac" && (
									<p className="os-alt">
										Nobody has tested this build on a real Mac yet. If you try it, <a href={d.issues}>tell us what works and what doesn't</a>.
									</p>
								)}
							</div>
						);
					})}
				</div>

				{picked === "windows" && (
					<Thanks>
						Open the installer once it's downloaded. Windows may show a blue SmartScreen box the first time: click <b>More info</b>, then <b>Run anyway</b>.
					</Thanks>
				)}
				{picked === "mac" && (
					<Thanks>
						Open the .dmg, drag DashHub into Applications and open it from there. The first time, macOS blocks it: open <b>System Settings</b>, then{" "}
						<b>Privacy and Security</b>, and click <b>Open Anyway</b>. If macOS asks whether DashHub can find devices on your local network, allow it, or DashHub can't
						show your pages on a Cast device.
					</Thanks>
				)}

				{picked === "linux" && (
					<section className="linux" id="linux-steps" aria-labelledby="linux-title">
						<h3 id="linux-title">Pick the package for your system</h3>
						<div className="linux-grid">
							<Pkg title="Debian, Ubuntu, Mint, Pop!_OS" file={d.deb} cmd={d.deb && `sudo apt install ./${d.deb.name}`} />
							<Pkg title="Fedora, openSUSE" file={d.rpm} cmd={d.rpm && `sudo dnf install ./${d.rpm.name}`} />
							<Pkg title="Arch, Manjaro and the rest" file={d.appimage} cmd={d.appimage && `chmod +x ${d.appimage.name}\n./${d.appimage.name}`} />
						</div>
						<div className="linux-note">
							<Icon name="info" />
							<p>
								The .deb and .rpm set up device access for you. With the AppImage, do it once yourself so DashHub can press keys and read your headset: download{" "}
								<a href={d.rules}>70-dashhub.rules</a>, then run the commands below. If your keyboard keys already work, skip it.
							</p>
						</div>
						<Cmd text={"sudo install -m 644 70-dashhub.rules /etc/udev/rules.d/\nsudo udevadm control --reload-rules && sudo udevadm trigger"} />
						<JoinDiscord />
					</section>
				)}

				<p className="os-alt dl-server-hint">
					Want DashHub on all the time, even with every PC off? <a href="#server">Run it on a Pi or a NAS</a>.
				</p>

				<div className="dl-av">
					<Icon name="info" />
					<p>
						<strong>About antivirus warnings.</strong> A few antivirus engines on VirusTotal may flag the installers. These are false positives. DashHub presses keys,
						opens and closes apps and runs commands on your computer, and automated scanners can read that as suspicious. The installers also aren't signed with a
						certificate Windows recognizes, which makes them more likely to be flagged. All the code is on <a href={d.source}>GitHub</a> if you want to check what it
						does.
					</p>
				</div>
			</section>

			<section className="dl-step" id="android-companion" aria-labelledby="step-screen">
				<header className="dl-step-head">
					<span className="dl-num" aria-hidden="true">
						2
					</span>
					<div>
						<h2 id="step-screen">Pick a screen</h2>
						<p>An old phone or tablet is the easiest start. You can use several screens at the same time.</p>
					</div>
				</header>

				<div className="screen-tabs" role="tablist" aria-label="Screen types" ref={tabs}>
					{SCREENS.map((t, i) => {
						const lit = t.id === "android" && litAndroid;
						return (
							<button
								key={t.id}
								type="button"
								role="tab"
								id={`tab-${t.id}`}
								aria-selected={screen === t.id}
								aria-controls={screen === t.id ? `panel-${t.id}` : undefined}
								tabIndex={screen === t.id ? 0 : -1}
								className={`screen-tab${lit ? " mine" : ""}`}
								onClick={() => setScreen(t.id)}
								onKeyDown={(e) => {
									const n = SCREENS.length;
									const to = { ArrowRight: (i + 1) % n, ArrowLeft: (i + n - 1) % n, Home: 0, End: n - 1 }[e.key];
									if (to === undefined) return;
									e.preventDefault();
									const next = SCREENS[to].id;
									setScreen(next);
									document.getElementById(`tab-${next}`)?.focus();
								}}>
								{lit && <span className="os-badge">Your device</span>}
								<span className="screen-glyph">
									<Icon name={t.icon} size={24} />
								</span>
								<strong>{t.name}</strong>
								<span className="screen-sub">{t.sub}</span>
							</button>
						);
					})}
				</div>

				<div className="screen-panel" role="tabpanel" id={`panel-${screen}`} aria-labelledby={`tab-${screen}`} key={screen}>
					{screen === "cast" && (
						<>
							<div className="screen-copy">
								<h3>Google Cast devices</h3>
								<p>
									A Nest Hub, a Chromecast or a TV with Chromecast built in shows your deck with nothing to install on it. DashHub finds the device on your
									network and casts the dashboard from your computer. On a Nest Hub, you tap the keys right on the screen.
								</p>
								<div className="screen-actions">
									<Link className="button primary" to="/docs/cast">
										Cast setup guide
										<Icon name="arrow" size={18} />
									</Link>
									<Link className="button" to={NEST_GUIDE.path}>
										What a Nest Hub can do
									</Link>
								</div>
							</div>
							<ul className="screen-facts">
								<li>Touch on a Nest Hub, Nest Hub Max or smart display</li>
								<li>Chromecast and TVs show the deck without touch</li>
								<li>Same network as your computer</li>
							</ul>
						</>
					)}
					{screen === "android" && (
						<>
							<div className="screen-copy">
								<h3>Android Companion</h3>
								<p>
									The app turns a phone or tablet into a DashHub screen. You pair it over Wi-Fi by scanning a code, then manage its brightness and standby from
									your computer.
								</p>
								{phone && <p className="screen-tip">DashHub itself runs on your computer, so install it there too (step 1).</p>}
								{!d.android && <p className="screen-tip">This release has no APK yet. Until the next one, open your deck in the phone's browser.</p>}
								<div className="screen-actions">
									{d.android && (
										<a className="button primary" href={d.android.url} data-track="download_click" data-track-os="android">
											<Icon name="download" size={18} />
											Download the APK · {mb(d.android)}
										</a>
									)}
									<Link className={`button${d.android ? "" : " primary"}`} to="/docs/android">
										Android setup guide
										<Icon name="arrow" size={18} />
									</Link>
									<Link className="button" to={PHONE_GUIDE.path}>
										What an old phone can do
									</Link>
								</div>
							</div>
							<ul className="screen-facts">
								<li>Android 5 or later, phone or tablet</li>
								<li>Stays on while plugged in, dims when idle</li>
								{d.android && (
									<li>
										<span>
											Phone plugged into your computer? DashHub can install it from <strong>Settings → Companion Apps</strong>
										</span>
									</li>
								)}
							</ul>
						</>
					)}
					{screen === "browser" && (
						<>
							<div className="screen-copy">
								<h3>Any web browser</h3>
								<p>
									A tablet, an iPad, an old phone, an Echo Show or a second monitor can open your deck in its browser. Open the address DashHub shows, then allow
									the device in DashHub.
								</p>
								<div className="screen-actions">
									<Link className="button primary" to="/docs/browser">
										Browser setup guide
										<Icon name="arrow" size={18} />
									</Link>
									<a className="button" href="/demo/hub.html">
										Try the dashboard
									</a>
								</div>
							</div>
							<ul className="screen-facts">
								<li>Safari, Chrome, Firefox or Edge</li>
								<li>Same network as your computer</li>
								<li>Nothing to install on the device</li>
							</ul>
						</>
					)}
				</div>
			</section>

			<section className="dl-next reveal" aria-labelledby="next-title">
				<h2 id="next-title">After that</h2>
				<ol>
					<li>
						<strong>Open DashHub</strong>
						<p>It lives in your tray and opens the editor on your computer.</p>
					</li>
					<li>
						<strong>Connect your screen</strong>
						<p>Scan the pairing code with the Android app, open the dashboard address in a browser, or cast to your display.</p>
					</li>
					<li>
						<strong>Fill your deck</strong>
						<p>
							Drag keys and widgets in, then grab more from the <Link to="/extensions">store</Link>.
						</p>
					</li>
				</ol>
			</section>

			<section className="dl-server reveal" id="server" aria-labelledby="server-title">
				<div className="screen-copy">
					<h2 id="server-title">Or run it on a server</h2>
					<p>
						DashHub Server runs with Docker on a Raspberry Pi, a NAS or a Linux box that stays on. Your screens, Cast and automations keep going while every PC is off,
						and the PCs you link to it run their own actions.
					</p>
					<Cmd text={`mkdir dashhub && cd dashhub\ncurl -O ${d.compose}\ndocker compose up -d`} />
					<div className="screen-actions">
						<Link className="button primary" to="/docs/server">
							Server setup guide
							<Icon name="arrow" size={18} />
						</Link>
						<a className="button" href={d.compose}>
							<Icon name="download" size={18} />
							compose.yaml
						</a>
					</div>
				</div>
				<ul className="screen-facts">
					<li>
						<span>
							Docker image <a href={d.imagePage}>{d.image}</a>
						</span>
					</li>
					<li>amd64 and arm64, so a Raspberry Pi 4 or 5 works</li>
					<li>
						<span>
							Its own version and <a href={d.serverReleases}>releases</a>, apart from the desktop app
						</span>
					</li>
					<li>
						<span>
							No Docker, a VPS or Coolify? <Link to="/docs/server/hosting">See the other setups</Link>
						</span>
					</li>
				</ul>
			</section>

			<section className="dl-faq reveal" aria-labelledby="faq-title">
				<div>
					<h2 id="faq-title">Still have a question?</h2>
					<p>The FAQ covers which screens work, why an antivirus might flag the installer, what leaves your computer and what each version can do.</p>
				</div>
				<Link className="button" to="/docs/faq">
					Read the FAQ
					<Icon name="arrow" size={18} />
				</Link>
			</section>

			<p className="dl-foot">
				Looking for an older version or the source? Everything is on <a href={d.releases}>GitHub</a>.
			</p>
		</main>
	);
}

function Thanks({ children }: { children: React.ReactNode }) {
	return (
		<div className="thanks" role="status">
			<span className="thanks-glyph" aria-hidden="true">
				<Icon name="check" size={22} />
			</span>
			<div>
				<strong>Your download is on its way</strong>
				<p>{children}</p>
				<JoinDiscord />
			</div>
		</div>
	);
}

function JoinDiscord() {
	return (
		<div className="join-discord">
			<p>Stuck during setup, or want to show off your deck? Come ask on the DashHub Discord.</p>
			<a className="button small discord" href={DISCORD} target="_blank" rel="noopener noreferrer" data-track="discord_click" data-track-from="download">
				<Icon name="discord" size={18} />
				Join the Discord
			</a>
		</div>
	);
}

function Pkg({ title, file, cmd }: { title: string; file: Asset | null; cmd: string | null }) {
	if (!file || !cmd) return null;
	return (
		<div className="pkg">
			<strong>{title}</strong>
			<a className="btn" href={file.url}>
				<Icon name="download" size={18} />.{file.name.split(".").pop()} · {mb(file)}
			</a>
			<Cmd text={cmd} />
		</div>
	);
}

function Cmd({ text }: { text: string }) {
	const [copied, setCopied] = useState(false);
	return (
		<div className="cmd">
			<pre>
				<code>{text}</code>
			</pre>
			<button
				type="button"
				className="round"
				aria-label={copied ? "Copied" : "Copy the command"}
				onClick={() =>
					navigator.clipboard.writeText(text).then(() => {
						setCopied(true);
						setTimeout(() => setCopied(false), 1600);
					})
				}>
				<Icon name={copied ? "check" : "copy"} size={18} />
			</button>
		</div>
	);
}
