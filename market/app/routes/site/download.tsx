import { useEffect, useState } from "react";
import { Link } from "react-router";
import { type Asset, dashhub } from "../../../server/dashhub";
import { androidDownload } from "../../../server/android-download";
import { env } from "../../../server/env";
import { Icon, type IconName } from "../../components/Icon";
import { crumbs, DISCORD, seo, webPage } from "../../seo";
import type { Route } from "./+types/download";

type Os = "windows" | "mac" | "linux";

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
		origin: env.publicUrl,
	};
}

export function meta({ loaderData: d }: Route.MetaArgs) {
	if (!d) return [];
	const title = "Download DashHub for Windows, macOS and Linux";
	const description = `Get DashHub${d.version ? ` ${d.version}` : ""}, the free touch control deck for your PC. Installers for Windows, macOS on Apple silicon and Linux. See also the Android companion for phones and tablets.`;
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
	if (/android|iphone|ipad/.test(p)) return null;
	if (p.includes("win")) return "windows";
	if (p.includes("mac")) return "mac";
	if (p.includes("linux") || p.includes("x11")) return "linux";
	return null;
}

const mb = (a: Asset) => `${Math.round(a.size / 1e6)} MB`;

export default function Download({ loaderData: d }: Route.ComponentProps) {
	const [mine, setMine] = useState<Os | null>(null);
	const [picked, setPicked] = useState<Os | null>(null);
	useEffect(() => setMine(detect()), []);
	useEffect(() => {
		if (picked === "linux")
			document.getElementById("linux-steps")?.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "nearest" });
	}, [picked]);

	const tiles: { os: Os; name: string; icon: IconName; file: Asset | null; note: string }[] = [
		{ os: "windows", name: "Windows", icon: "windows", file: d.windows, note: "Windows 10 and 11, 64-bit" },
		{ os: "mac", name: "macOS", icon: "apple", file: d.mac, note: "Apple silicon (M1 and later)" },
		{ os: "linux", name: "Linux", icon: "linux", file: d.appimage ?? d.deb, note: "AppImage, .deb or .rpm" },
	];

	return (
		<main id="main" className="download-page">
			<section className="dl-hero">
				<span className="dl-orb" aria-hidden="true" />
				<img className="dl-logo" src="/logo.svg" width="88" height="88" alt="" />
				<h1>Get DashHub</h1>
				<p className="lede">
					Free, open source, and no account needed.
					{d.version && <span className="ver">Version {d.version}</span>}
				</p>
			</section>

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
								<a className={cls} style={style} href={t.file?.url ?? d.releases} onClick={() => setPicked(t.os)} data-track="download_click" data-track-os={t.os}>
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

			<section className="dl-faq dl-companion" id="android-companion" aria-labelledby="android-title">
				<div>
					<h2 id="android-title"><Icon name="phone" size={23} /> Android Companion</h2>
					<p>Use a phone or tablet as a DashHub screen. Requires Android 8 or later and DashHub running on your computer. With a USB cable, DashHub can also install it for you from <strong>Settings → Companion Apps</strong>.</p>
					{!d.android && <p>No public APK is available for this release. You can still <Link to="/docs/faq#tablet">use a browser</Link>.</p>}
				</div>
				<div className="dl-companion-actions">
					{d.android && (
						<a className="button primary" href={d.android.url} data-track="download_click" data-track-os="android">
							<Icon name="download" size={18} />
							Download APK · {mb(d.android)}
						</a>
					)}
					<Link className="button" to="/docs/android">
						{d.android ? "Setup guide" : "Read the setup guide"}
						<Icon name="arrow" size={18} />
					</Link>
				</div>
			</section>

			<div className="dl-av">
				<Icon name="info" />
				<p>
					<strong>About antivirus warnings.</strong> A few antivirus engines on VirusTotal may flag the installers. These are false positives. DashHub presses keys, opens
					and closes apps and runs commands on your computer, and automated scanners can read that as suspicious. The installers also aren't signed with a certificate
					Windows recognizes, which makes them more likely to be flagged. All the code is on <a href={d.source}>GitHub</a> if you want to check what it does.
				</p>
			</div>

			{picked === "windows" && (
				<Thanks>
					Open the installer once it's downloaded. Windows may show a blue SmartScreen box the first time: click <b>More info</b>, then <b>Run anyway</b>.
				</Thanks>
			)}
			{picked === "mac" && (
				<Thanks>
					Open the .dmg, drag DashHub into Applications and open it from there. The first time, macOS blocks it: open <b>System Settings</b>, then{" "}
					<b>Privacy and Security</b>, and click <b>Open Anyway</b>. If macOS asks whether DashHub can find devices on your local network, allow it, or
					DashHub can't show your pages on a Cast device.
				</Thanks>
			)}

			{picked === "linux" && (
				<section className="linux" id="linux-steps" aria-labelledby="linux-title">
					<h2 id="linux-title">Pick the package for your system</h2>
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

			<section className="dl-next reveal" aria-labelledby="next-title">
				<h2 id="next-title">Then, three steps</h2>
				<ol>
					<li>
						<span>1</span>
						<strong>Open DashHub</strong>
						It lives in your tray and opens the editor on your PC.
					</li>
					<li>
						<span>2</span>
						<strong>Pick your screen</strong>A Nest Hub, a tablet, an Echo Show, an old phone. Anything with a browser on your network.
					</li>
					<li>
						<span>3</span>
						<strong>Fill your deck</strong>
						Drag keys and widgets in, then grab more from the <Link to="/extensions">store</Link>.
					</li>
				</ol>
			</section>

			<section className="dl-faq reveal" aria-labelledby="faq-title">
				<div>
					<h2 id="faq-title">Want to know more, or have a question?</h2>
					<p>Which screens work, why an antivirus might flag the installer, what leaves your PC, and what each version can do. The FAQ covers it.</p>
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
