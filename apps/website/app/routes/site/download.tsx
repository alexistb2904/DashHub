import { useEffect, useRef, useState } from "react";
import { type Asset, dashhub } from "../../../server/releases/dashhub";
import { androidDownload } from "../../../server/releases/android-download";
import { env } from "../../../server/env";
import { Icon, type IconName } from "../../components/ui/Icon";
import { SendLink } from "../../components/site/SendLink";
import { deviceOs, inAndroidApp, isPhone, type Os, osOf } from "../../device";
import { NEST_GUIDE, PHONE_GUIDE } from "../../content/discover";
import { crumbs, DISCORD, seo, webPage } from "../../seo";
import type { Route } from "./+types/download";
import { localPath, rich, t, demoUrl } from "../../i18n";
import { Link } from "../../link";
import { track } from "../../track";

type Desktop = "windows" | "mac" | "linux";
type Chip = "arm" | "intel";

export async function loader({ request }: Route.LoaderArgs) {
	const ua = request.headers.get("user-agent") ?? "";
	const { versions, assets } = await dashhub();
	const find = (re: RegExp) => assets.find((a) => re.test(a.name)) ?? null;
	return {
		os: osOf(ua),
		inApp: inAndroidApp(ua),
		version: versions[0] ?? null,
		android: androidDownload(assets),
		windows: find(/_x64-setup\.exe$/),
		mac: find(/_aarch64\.dmg$/),
		macIntel: find(/_x64\.dmg$/),
		appimage: find(/\.AppImage$/),
		deb: find(/_amd64\.deb$/),
		rpm: find(/\.x86_64\.rpm$/),
		releases: `https://github.com/${env.dashhubRepo}/releases/latest`,
		source: `https://github.com/${env.dashhubRepo}`,
		issues: `https://github.com/${env.dashhubRepo}/issues`,
		rules: `https://raw.githubusercontent.com/${env.dashhubRepo}/main/deploy/linux/70-dashhub.rules`,
		installSh: `https://raw.githubusercontent.com/${env.dashhubRepo}/main/install.sh`,
		installPs1: `https://raw.githubusercontent.com/${env.dashhubRepo}/main/install.ps1`,
		compose: `https://raw.githubusercontent.com/${env.dashhubRepo}/main/deploy/docker/compose.yaml`,
		serverReleases: `https://github.com/${env.dashhubRepo}/releases?q=server-v&expanded=true`,
		image: `ghcr.io/${env.dashhubRepo.split("/")[0].toLowerCase()}/dashhub-server`,
		imagePage: `https://github.com/${env.dashhubRepo}/pkgs/container/dashhub-server`,
		origin: env.publicUrl,
	};
}

export function meta({ loaderData: d }: Route.MetaArgs) {
	if (!d) return [];
	const title = t("download.download_dashhub_for_windows_macos_linux");
	const description = t("download.free_dashhub_installers_for_windows_linux");
	return seo({
		title,
		description,
		origin: d.origin,
		path: "/download",
		jsonLd: [
			webPage(d.origin, { name: title, description, path: "/download" }),
			crumbs(d.origin, [
				["DashHub", "/"],
				[t("common.download"), "/download"],
			]),
		],
	});
}

// Only Chromium tells the chip. Safari and Firefox say Intel on every Mac.
async function macChip(): Promise<Chip | null> {
	const { userAgentData } = navigator as Navigator & {
		userAgentData?: { getHighEntropyValues?: (hints: string[]) => Promise<{ platform?: string; architecture?: string }> };
	};
	const ua = await userAgentData?.getHighEntropyValues?.(["architecture"]).catch(() => null);
	if (ua?.platform !== "macOS") return null;
	return ua.architecture === "arm" ? "arm" : ua.architecture === "x86" ? "intel" : null;
}

const mb = (a: Asset) => `${Math.round(a.size / 1e6)} MB`;
const smooth = () => (matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth");
type Screen = "cast" | "android" | "browser";
const SCREENS: { id: Screen; name: string; sub: string; icon: IconName }[] = [
	{ id: "android", name: "common.android_app", sub: "download.a_phone_or_tablet_with_the", icon: "phone" },
	{ id: "browser", name: "download.web_browser", sub: "download.tablet_ipad_echo_show_second_monitor", icon: "computer" },
	{ id: "cast", name: "download.cast_display", sub: "download.nest_hub_chromecast_tv_with_chromecast", icon: "broadcast" },
];

const BROWSER = { to: "/docs/browser", label: "download.browser_setup_guide" };
const APPLE = { to: "/docs/iphone-ipad", label: "docs.popular_ipad" };

export default function Download({ loaderData: d }: Route.ComponentProps) {
	const [mine, setMine] = useState<Os | null>(d.os);
	const [picked, setPicked] = useState<Os | null>(null);
	const [chip, setChip] = useState<Chip | null>(null);
	const [askMac, setAskMac] = useState(false);
	useEffect(() => {
		setMine(deviceOs());
		macChip().then(setChip);
	}, []);
	useEffect(() => {
		const panel = askMac ? "mac-chips" : picked === "linux" ? "linux-steps" : null;
		if (panel) document.getElementById(panel)?.scrollIntoView({ behavior: smooth(), block: "nearest" });
	}, [picked, askMac]);

	const bothMacs = d.mac && d.macIntel;
	const mac = !d.macIntel || (d.mac && chip !== "intel") ? d.mac : d.macIntel;
	const macNote = bothMacs && !chip ? t("download.apple_silicon_or_intel") : mac === d.macIntel && mac ? t("download.intel_processor") : t("download.apple_silicon_m1_and_later");

	const tiles: { os: Desktop; name: string; icon: IconName; file: Asset | null; note: string }[] = [
		{ os: "windows", name: t("download.windows"), icon: "windows", file: d.windows, note: t("download.windows_10_and_11_64_bit") },
		{ os: "mac", name: "macOS", icon: "apple", file: mac, note: macNote },
		{ os: "linux", name: t("download.linux"), icon: "linux", file: d.appimage ?? d.deb, note: t("download.appimage_deb_or_rpm") },
	];
	const phone = isPhone(mine);
	const own: Screen = mine === "ios" ? "browser" : "android";
	const [chosen, setScreen] = useState<Screen | null>(null);
	const screen = chosen ?? own;
	const tabs = useRef<HTMLDivElement>(null);
	const [litOwn, setLitOwn] = useState(false);
	// The screen tabs sit below the fold on a phone, so its own tab switches on when it scrolls into view.
	useEffect(() => {
		if (!phone || !tabs.current) return;
		const io = new IntersectionObserver(([e]) => e.isIntersecting && (setLitOwn(true), io.disconnect()), { threshold: 0.6 });
		io.observe(tabs.current);
		return () => io.disconnect();
	}, [phone]);

	const installers = (
		<>
			<div className="os-grid">
				{tiles.map((tile, i) => {
					const linux = tile.os === "linux";
					const ask = tile.os === "mac" && bothMacs && !chip;
					const open = linux ? picked === "linux" : askMac;
					const body = (
						<>
							{mine === tile.os && <span className="os-badge">{t("download.your_computer")}</span>}
							<span className="os-glyph">
								<Icon name={tile.icon} size={40} />
							</span>
							<strong>{tile.name}</strong>
							<span className="os-note">{tile.note}</span>
							<span className="os-cta">
								<Icon name={linux ? "terminal" : "download"} size={18} />
								{linux
									? t("download.see_the_options")
									: ask
										? t("download.choose_your_mac")
										: tile.file
											? t("download.download_size", mb(tile.file))
											: t("download.open_the_releases")}
							</span>
						</>
					);
					const cls = `os-tile${mine === tile.os ? " mine" : ""}${picked === tile.os ? " picked" : ""}`;
					const style = { "--i": i } as React.CSSProperties;
					return (
						<div key={tile.os} className="os-cell">
							{linux || ask ? (
								<button
									type="button"
									className={cls}
									style={style}
									aria-expanded={open}
									aria-controls={linux ? "linux-steps" : "mac-chips"}
									onClick={() => {
										setAskMac(!linux && !open);
										setPicked(linux && !open ? "linux" : null);
									}}>
									{body}
								</button>
							) : (
								<a
									className={cls}
									style={style}
									href={tile.file?.url ?? d.releases}
									onClick={() => {
										setAskMac(false);
										setPicked(tile.os);
									}}
									data-track={tile.file ? "download_click" : undefined}
									data-track-os={tile.os}
									data-track-file={tile.os === "mac" ? (mac === d.mac ? "arm" : "intel") : undefined}>
									{body}
								</a>
							)}
							{ask && d.mac && d.macIntel && (
								<noscript>
									<p className="os-alt">{rich("download.apple_silicon_or_intel_2", [<a key={0} href={d.mac.url} />, <a key={1} href={d.macIntel.url} />])}</p>
								</noscript>
							)}
							{tile.os === "mac" && bothMacs && chip && (
								<p className="os-alt">
									{rich("download.for_another_mac_choose_the_version", [
										<button key={0} type="button" aria-expanded={askMac} aria-controls="mac-chips" onClick={() => setAskMac(!askMac)} />,
									])}
								</p>
							)}
							{tile.os === "mac" && <p className="os-alt">{rich("download.the_mac_version_is_new_and", [<a key={0} href={d.issues} />])}.</p>}
						</div>
					);
				})}
			</div>

			{askMac && d.mac && d.macIntel && (
				<section className="linux" id="mac-chips" aria-labelledby="mac-title">
					<h3 id="mac-title">{t("download.which_mac_do_you_have")}</h3>
					<div className="linux-grid two">
						{[
							{ name: t("download.apple_silicon"), hint: t("download.m1_and_later"), file: d.mac },
							{ name: t("download.intel"), hint: t("download.most_macs_from_before_late_2020"), file: d.macIntel },
						].map((m) => (
							<a
								key={m.name}
								className="pkg"
								href={m.file.url}
								onClick={() => {
									setAskMac(false);
									setPicked("mac");
								}}
								data-track="download_click"
								data-track-os="mac"
								data-track-file={m.file === d.mac ? "arm" : "intel"}>
								<strong>{m.name}</strong>
								<span className="os-note">{m.hint}</span>
								<span className="btn">
									<Icon name="download" size={18} />
									{`.dmg · ${mb(m.file)}`}
								</span>
							</a>
						))}
					</div>
					<p className="os-note">{rich("download.not_sure_open_the_apple_menu", [<b key={0} />])}</p>
				</section>
			)}

			{picked === "windows" && <Thanks>{rich("download.open_the_installer_once_its_downloaded", [<b key={0} />, <b key={1} />])}.</Thanks>}
			{picked === "mac" && <Thanks>{rich("download.open_the_dmg_drag_dashhub_into", [<b key={0} />, <b key={1} />, <b key={2} />])}</Thanks>}

			{picked === "linux" && (
				<section className="linux" id="linux-steps" aria-labelledby="linux-title">
					<h3 id="linux-title">{t("download.pick_the_package_for_your_system")}</h3>
					<div className="linux-grid">
						<Pkg title={t("download.debian_ubuntu_mint_pop_os")} file={d.deb} cmd={d.deb && `sudo apt install ./${d.deb.name}`} />
						<Pkg title={t("download.fedora_opensuse")} file={d.rpm} cmd={d.rpm && `sudo dnf install ./${d.rpm.name}`} />
						<Pkg title={t("download.arch_manjaro_and_the_rest")} file={d.appimage} cmd={d.appimage && `chmod +x ${d.appimage.name}\n./${d.appimage.name}`} />
					</div>
					<div className="linux-note">
						<Icon name="info" />
						<p>{rich("download.the_deb_and_rpm_set_up", [<a key={0} href={d.rules} />])}</p>
					</div>
					<Cmd text={"sudo install -m 644 70-dashhub.rules /etc/udev/rules.d/\nsudo udevadm control --reload-rules && sudo udevadm trigger"} />
					<JoinDiscord />
				</section>
			)}

			<section className="linux" aria-labelledby="command-title">
				<h3 id="command-title">{t("download.or_install_it_with_one_command")}</h3>
				<div className="linux-grid two">
					<div className="pkg">
						<strong>{t("download.windows_in_powershell")}</strong>
						<Cmd text={`irm ${d.installPs1} | iex`} installs="windows" />
					</div>
					<div className="pkg">
						<strong>{t("download.linux_or_macos_in_a_terminal")}</strong>
						<Cmd text={`curl -fsSL ${d.installSh} | bash`} installs="linux_or_mac" />
					</div>
				</div>
				<p className="os-note">{rich("download.the_command_picks_the_right_version", [<a key={0} href={d.installPs1} />, <a key={1} href={d.installSh} />])}</p>
			</section>

			<p className="os-alt dl-server-hint">{rich("download.want_dashhub_on_all_the_time", [<a key={0} href="#server" />])}.</p>

			<div className="dl-av">
				<Icon name="info" />
				<p>{rich("download.about_antivirus_warnings_a_few_antivirus", [<strong key={0} />, <a key={1} href={d.source} />])}</p>
			</div>
		</>
	);

	return (
		<main id="main" className="download-page">
			<section className="dl-hero">
				<span className="dl-orb" aria-hidden="true" />
				<img className="dl-logo" src="/logo.svg" width="80" height="80" alt="" />
				<h1>{t("download.get_dashhub")}</h1>
				<p className="lede">
					{t("download.free_and_open_source_with_no")}
					{d.version && !phone && <span className="ver">{t("download.version", d.version)}</span>}
				</p>
				<p className="dl-have">{rich("download.already_have_it", [<Link key={0} to="/docs/connect" />, <Link key={1} to="/extensions" />, <Link key={2} to="/docs" />])}</p>
			</section>

			<section className="dl-step" aria-labelledby="step-pc">
				<header className="dl-step-head">
					<span className="dl-num" aria-hidden="true">
						1
					</span>
					<div>
						<h2 id="step-pc">{t(phone ? "download.first_your_pc" : "download.install_it_on_your_computer")}</h2>
						{!phone && <p>{t("download.dashhub_runs_in_the_tray_and")}</p>}
					</div>
				</header>

				{phone ? (
					<>
						<div className="dl-send">
							<p>{rich("download.open_this_on_your_pc", [<strong key={0} />], `${new URL(d.origin).host}${localPath("/download")}`)}</p>
							<SendLink primary />
						</div>
						<details className="dl-files">
							<summary>{t("download.see_the_installers")}</summary>
							{installers}
						</details>
					</>
				) : (
					installers
				)}
			</section>

			<section className="dl-step" id="android-companion" aria-labelledby="step-screen">
				<header className="dl-step-head">
					<span className="dl-num" aria-hidden="true">
						2
					</span>
					<div>
						<h2 id="step-screen">{t(phone ? "download.then_this_device" : "download.pick_a_screen")}</h2>
						<p>{t("download.an_old_phone_or_tablet_is")}</p>
					</div>
				</header>

				<div className="screen-tabs" role="tablist" aria-label={t("download.screen_types")} ref={tabs}>
					{SCREENS.map((tile, i) => {
						const lit = tile.id === own && litOwn;
						return (
							<button
								key={tile.id}
								type="button"
								role="tab"
								id={`tab-${tile.id}`}
								aria-selected={screen === tile.id}
								aria-controls={screen === tile.id ? `panel-${tile.id}` : undefined}
								tabIndex={screen === tile.id ? 0 : -1}
								className={`screen-tab${lit ? " mine" : ""}`}
								onClick={() => setScreen(tile.id)}
								onKeyDown={(e) => {
									const n = SCREENS.length;
									const to = { ArrowRight: (i + 1) % n, ArrowLeft: (i + n - 1) % n, Home: 0, End: n - 1 }[e.key];
									if (to === undefined) return;
									e.preventDefault();
									const next = SCREENS[to].id;
									setScreen(next);
									document.getElementById(`tab-${next}`)?.focus();
								}}>
								{lit && <span className="os-badge">{t("download.your_device")}</span>}
								<span className="screen-glyph">
									<Icon name={tile.icon} size={24} />
								</span>
								<strong>{t(tile.name)}</strong>
								<span className="screen-sub">{t(tile.sub)}</span>
							</button>
						);
					})}
				</div>

				<div className="screen-panel" role="tabpanel" id={`panel-${screen}`} aria-labelledby={`tab-${screen}`} key={screen}>
					{screen === "cast" && (
						<>
							<div className="screen-copy">
								<h3>{t("download.google_cast_devices")}</h3>
								<p>{t("download.a_nest_hub_a_chromecast_or")}</p>
								<div className="screen-actions">
									<Link className="button primary" to="/docs/cast">
										{t("download.cast_setup_guide")}
										<Icon name="arrow" size={18} />
									</Link>
									<Link className="button" to={NEST_GUIDE.path}>
										{t("download.what_a_nest_hub_can_do")}
									</Link>
								</div>
							</div>
							<ul className="screen-facts">
								<li>{t("download.touch_on_a_nest_hub_nest")}</li>
								<li>{t("download.chromecast_and_tvs_show_the_deck")}</li>
								<li>{t("download.same_network_as_your_computer")}</li>
							</ul>
						</>
					)}
					{screen === "android" && (
						<>
							<div className="screen-copy">
								<h3>{t("download.android_companion")}</h3>
								<p>{t("download.the_app_turns_a_phone_or")}</p>
								{phone && <p className="screen-tip">{t("download.dashhub_itself_runs_on_your_computer")}</p>}
								{d.inApp && d.android && <p className="screen-tip">{t("download.open_in_your_browser")}</p>}
								{!d.android && <p className="screen-tip">{t("download.this_release_has_no_apk_yet")}</p>}
								<div className="screen-actions">
									{d.android && (
										<a className="button primary" href={d.android.url} data-track="download_click" data-track-os="android">
											<Icon name="download" size={18} />
											{t("download.download_the_apk", mb(d.android))}
										</a>
									)}
									<Link className={`button${d.android ? "" : " primary"}`} to="/docs/android">
										{t("download.android_setup_guide")}
										<Icon name="arrow" size={18} />
									</Link>
									<Link className="button" to={PHONE_GUIDE.path}>
										{t("download.what_an_old_phone_can_do")}
									</Link>
								</div>
							</div>
							<ul className="screen-facts">
								<li>{t("download.android_5_or_later_phone_or")}</li>
								<li>
									<span>{rich("download.android_2_3_to_4_4", [<Link key={0} to="/docs/android#android-23-to-44" />])}</span>
								</li>
								<li>{t("download.stays_on_while_plugged_in_dims")}</li>
								{d.android && (
									<li>
										<span>{rich("download.phone_plugged_into_your_computer_dashhub", [<strong key={0} />])}</span>
									</li>
								)}
							</ul>
						</>
					)}
					{screen === "browser" && (
						<>
							<div className="screen-copy">
								<h3>{t(mine === "ios" ? "download.on_your_iphone_or_ipad" : "download.any_web_browser")}</h3>
								<p>{t(mine === "ios" ? "download.no_app_to_install_on_ios" : "download.a_tablet_an_ipad_an_old")}</p>
								<div className="screen-actions">
									{(mine === "ios" ? [APPLE, BROWSER] : [BROWSER, APPLE]).map((g, i) => (
										<Link key={g.to} className={i ? "button" : "button primary"} to={g.to}>
											{t(g.label)}
											{!i && <Icon name="arrow" size={18} />}
										</Link>
									))}
									<a className="button" href={demoUrl()}>
										{t("download.try_the_dashboard")}
									</a>
								</div>
							</div>
							<ul className="screen-facts">
								<li>{t("download.safari_chrome_firefox_or_edge")}</li>
								<li>
									<span>{rich("download.same_network_or_hotspot", [<Link key={0} to="/docs/connect#pc-hotspot" />])}</span>
								</li>
								<li>{t("download.nothing_to_install_on_the_device")}</li>
							</ul>
						</>
					)}
				</div>
			</section>

			<section className="dl-next reveal" aria-labelledby="next-title">
				<h2 id="next-title">{t("download.after_that")}</h2>
				<ol>
					<li>
						<strong>{t("download.open_dashhub")}</strong>
						<p>{t("download.it_lives_in_your_tray_and")}</p>
					</li>
					<li>
						<strong>{t("download.connect_your_screen")}</strong>
						<p>{t("download.scan_the_pairing_code_with_the")}</p>
					</li>
					<li>
						<strong>{t("download.fill_your_deck")}</strong>
						<p>{rich("download.drag_keys_and_widgets_in_then", [<Link key={0} to="/extensions" />])}.</p>
					</li>
				</ol>
			</section>

			<section className="dl-server reveal" id="server" aria-labelledby="server-title">
				<div className="screen-copy">
					<h2 id="server-title">{t("download.or_run_it_on_a_server")}</h2>
					<p>{t("download.dashhub_server_runs_with_docker_on")}</p>
					<Cmd text={`mkdir dashhub && cd dashhub\ncurl -O ${d.compose}\ndocker compose up -d`} installs="server" />
					<div className="screen-actions">
						<Link className="button primary" to="/docs/server">
							{t("download.server_setup_guide")}
							<Icon name="arrow" size={18} />
						</Link>
						<a className="button" href={d.compose}>
							<Icon name="download" size={18} />
							{"compose.yaml"}
						</a>
					</div>
				</div>
				<ul className="screen-facts">
					<li>
						<span>
							{rich("download.docker_image", [
								<a key={0} href={d.imagePage}>
									{d.image}
								</a>,
							])}
						</span>
					</li>
					<li>{t("download.amd64_and_arm64_so_a_raspberry")}</li>
					<li>
						<span>{rich("download.its_own_version_and_releases_apart", [<a key={0} href={d.serverReleases} />])}</span>
					</li>
					<li>
						<span>{rich("download.no_docker_a_vps_or_coolify", [<Link key={0} to="/docs/server/hosting" />])}</span>
					</li>
				</ul>
			</section>

			<section className="dl-faq reveal" aria-labelledby="faq-title">
				<div>
					<h2 id="faq-title">{t("download.still_have_a_question")}</h2>
					<p>{t("download.the_faq_covers_which_screens_work")}</p>
				</div>
				<Link className="button" to="/docs/faq">
					{t("download.read_the_faq")}
					<Icon name="arrow" size={18} />
				</Link>
			</section>

			<p className="dl-foot">{rich("download.looking_for_an_older_version_or", [<a key={0} href={d.releases} />])}.</p>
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
				<strong>{t("download.your_download_is_on_its_way")}</strong>
				<p>{children}</p>
				<JoinDiscord />
			</div>
		</div>
	);
}

function JoinDiscord() {
	return (
		<div className="join-discord">
			<p>{t("download.stuck_during_setup_or_want_to")}</p>
			<a className="button small discord" href={DISCORD} target="_blank" rel="noopener noreferrer" data-track="discord_click" data-track-from="download">
				<Icon name="discord" size={18} />
				{t("download.join_the_discord")}
			</a>
		</div>
	);
}

function Pkg({ title, file, cmd }: { title: string; file: Asset | null; cmd: string | null }) {
	if (!file || !cmd) return null;
	return (
		<div className="pkg">
			<strong>{title}</strong>
			<a className="btn" href={file.url} data-track="download_click" data-track-os="linux" data-track-file={file.name.split(".").pop()!.toLowerCase()}>
				<Icon name="download" size={18} />.{file.name.split(".").pop()} · {mb(file)}
			</a>
			<Cmd text={cmd} />
		</div>
	);
}

function Cmd({ text, installs }: { text: string; installs?: string }) {
	const [copied, setCopied] = useState(false);
	return (
		<div className="cmd">
			<pre>
				<code>{text}</code>
			</pre>
			<button
				type="button"
				className="round"
				aria-label={copied ? t("common.copied") : t("download.copy_the_command")}
				data-rybbit-event={installs && ""}
				onClick={() =>
					navigator.clipboard.writeText(text).then(() => {
						setCopied(true);
						if (installs) track("install_command", { os: installs });
						setTimeout(() => setCopied(false), 1600);
					})
				}>
				<Icon name={copied ? "check" : "copy"} size={18} />
			</button>
		</div>
	);
}
