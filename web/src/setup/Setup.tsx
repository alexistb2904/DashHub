import type { ComponentChildren } from "preact";
import { useEffect, useId, useRef, useState } from "preact/hooks";
import { OldEngine } from "../core/engine";
import { lang, locale, t } from "../core/i18n";
import { Icon } from "../core/icons";
import { Boot, Logo } from "../core/logo";
import {
	castTo,
	checkPort,
	deviceAddress,
	deviceLabel,
	discoverDevices,
	editorColor,
	getNetwork,
	getSettings,
	restartAndOpen,
	saveSettings,
	type AccessState,
	type Can,
	type CastDevice,
	type Network,
	type SettingsView,
} from "../core/server";
import { accentOf, api, applyAccent, deck, enabledPlugins, hosting, loadPlugins, plugins, type Deck, type PluginInfo } from "../core/store";
import { AccessList, Allow, connections, useAccess, usePhoneAddress, WebAddress } from "../edit/Access";
import { AgentHooks } from "../edit/AgentHooks";
import { PageCode, useCast } from "../edit/Cast";
import { CatalogueState, forYou, PagePreview, PageStage, pickedLine, useCatalogue, type CatalogueData, type Pack, type Template } from "../edit/Catalogue";
import { WayBody, Ways, type Way } from "../edit/CompanionApps";
import { QuickSettings } from "../edit/Extensions";
import { gridRows, mutate, saving, uid } from "../edit/model";
import { NavField, putNav } from "../edit/NavField";
import { ScreenAccent } from "../edit/Settings";
import { AiProfile } from "../edit/Profiles";
import { AiLook, applyLook, builtinLooks, currentLook, editLook, loadLooks, lookName, LookThumb, QuickLook, savedLooks, ThemeEditor } from "../edit/Themes";
import { DiscordGuide, Link } from "../edit/DiscordGuide";
import { ReportProblem } from "../edit/ReportProblem";
import { DeckGrid, type Grid } from "../edit/StreamDeck";
import { ACCENTS, PathStep, Modal, Switch, ThemeField, Toast } from "../edit/ui";
import { ember } from "../widgets/core";

const STEPS = ["welcome", "look", "linux", "macos", "device", "apps", "profiles", "pages", "connect"] as const;
type Step = (typeof STEPS)[number];
// The steps whose choices build the deck.
const BUILDS: Step[] = ["profiles", "pages"];
const LABELS: Record<Step, string> = {
	welcome: "setup.language",
	linux: "setup.linux",
	macos: "setup.mac_title",
	device: "setup.step_device",
	apps: "setup.step_apps",
	profiles: "profiles.profiles",
	pages: "editor.pages",
	look: "setup.step_look",
	connect: "setup.step_connect",
};
const sv = () => (hosting.value === "server" ? "_server" : "");

type Mode = "phone" | "iphone" | "cast" | "web" | "deck";
const BROWSER: Mode[] = ["phone", "iphone", "web"];
type Ctx = {
	view: SettingsView;
	setView: (v: SettingsView) => void;
	hubLit: boolean;
	setHubLit: (v: boolean) => void;
	seen: string | null;
	setSeen: (ip: string | null) => void;
	mode: Mode | null;
	setMode: (m: Mode) => void;
	macos: boolean;
};
type Ready = (save: () => Promise<void>) => void;
type Savers = Record<string, () => Promise<void>>;

function Choice(props: { on?: boolean; icon?: string; image?: string; mark?: string; title: string; hint?: string; disabled?: boolean; onClick: () => void }) {
	const [failed, setFailed] = useState(false);
	return (
		<button
			type="button"
			class={`su-key${props.on ? " on" : ""}`}
			aria-pressed={props.on}
			disabled={props.disabled}
			onPointerDown={(e) => ember(e.currentTarget, e)}
			onClick={props.onClick}>
			<span class="ember" />
			{props.on && (
				<span class="su-check" aria-hidden="true">
					<Icon name="check" size={14} />
				</span>
			)}
			{props.mark ? (
				<span class="su-mark">{props.mark}</span>
			) : props.image && !failed ? (
				<img class="su-app-icon" src={props.image} width={28} height={28} alt="" onError={() => setFailed(true)} />
			) : (
				<Icon name={props.icon ?? "grid"} size={28} />
			)}
			<span class="su-key-title">{props.title}</span>
			{props.hint && <span class="su-key-hint">{props.hint}</span>}
		</button>
	);
}

function FixedNote({ text }: { text: string }) {
	return (
		<p class="su-note">
			<Icon name="wifi" size={16} />
			<span>{text}</span>
		</p>
	);
}

const glide = (): ScrollBehavior => (matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth");

async function save(patch: Parameters<typeof saveSettings>[0], ctx: Ctx) {
	const v = await saveSettings(patch);
	ctx.setView({ ...v, restart: v.restart || ctx.view.restart });
	return v;
}

function Welcome({ ctx }: { ctx: Ctx }) {
	const s = ctx.view.settings;
	const pick = async (language: string) => {
		await save({ language }, ctx);
		await loadPlugins();
	};
	return (
		<>
			<h1>{t("setup.welcome_to_dashhub")}</h1>
			<p class="su-lead">{t("setup.welcome_lead")}</p>
			<OldEngine />
			<h2>{t("setup.language")}</h2>
			<div class="su-keys">
				<Choice on={s.language === "auto"} icon="globe" title={t("setup.system")} hint={ctx.view.languages[ctx.view.system_language]} onClick={() => void pick("auto")} />
				{Object.entries(ctx.view.languages).map(([code, name]) => (
					<Choice key={code} on={s.language === code} mark={code.toUpperCase()} title={name} onClick={() => void pick(code)} />
				))}
			</div>
		</>
	);
}

type LinuxDeps = {
	linux: boolean;
	distro?: string;
	family?: string | null;
	command?: string;
	can_install?: boolean;
	missing: { id: string; tool: string; package: string | null }[];
	ok?: boolean;
	error?: string;
};

const LINUX_ITEMS: Record<string, [icon: string, title: string, hint: string]> = {
	audio: ["volume", "setup.linux_audio", "setup.linux_audio_hint"],
	clipboard: ["copy", "setup.linux_clipboard", "setup.linux_clipboard_hint"],
	focus: ["monitor", "setup.linux_focus", "setup.linux_focus_hint"],
	screen: ["mouse", "setup.linux_screen", "setup.linux_screen_hint"],
	links: ["external", "setup.linux_links", "setup.linux_links_hint"],
	dialog: ["folder", "setup.linux_dialog", "setup.linux_dialog_hint"],
	ping: ["wifi", "setup.linux_ping", "setup.linux_ping_hint"],
	uinput: ["keyboard", "setup.linux_uinput", "setup.linux_uinput_hint"],
};

function LinuxStep({ deps, setDeps }: { deps: LinuxDeps; setDeps: (d: LinuxDeps) => void }) {
	const [busy, setBusy] = useState(false);
	const [copied, setCopied] = useState(false);
	const install = async () => {
		setBusy(true);
		try {
			setDeps(await api<LinuxDeps>("POST", "/api/admin/linux/install"));
		} catch (e) {
			setDeps({ ...deps, ok: false, error: (e as Error).message });
		} finally {
			setBusy(false);
		}
	};
	const copy = async () => {
		await navigator.clipboard.writeText(deps.command ?? "");
		setCopied(true);
		setTimeout(() => setCopied(false), 1600);
	};
	const tools = deps.missing.filter((m) => !m.package && m.id !== "uinput").map((m) => m.tool);
	return (
		<>
			<h1>{t("setup.linux_title")}</h1>
			{deps.missing.length ? (
				<>
					<p class="su-lead">{t("setup.linux_lead", { distro: deps.distro ?? "Linux" })}</p>
					<ul class="su-deps">
						{deps.missing.map((m) => {
							const [icon, title, hint] = LINUX_ITEMS[m.id] ?? ["settings", m.tool, ""];
							return (
								<li key={m.id}>
									<Icon name={icon} size={20} />
									<span>
										<strong>{t(title)}</strong>
										{hint && t(hint)}
									</span>
									<code dir="ltr">{m.package ?? m.tool}</code>
								</li>
							);
						})}
					</ul>
					{deps.can_install && (
						<div class="su-row">
							<button type="button" class="btn primary" disabled={busy} onClick={() => void install()}>
								<Icon name="download" size={16} />
								{busy ? t("setup.linux_installing") : t("setup.linux_install")}
							</button>
						</div>
					)}
					{busy && (
						<p class="su-hint" role="status">
							{t("setup.linux_password")}
						</p>
					)}
					{deps.ok === false && (
						<p class="su-hint warn" role="alert">
							{deps.error === "cancelled" ? t("setup.linux_cancelled") : t("setup.linux_failed")}
						</p>
					)}
					{deps.ok && (
						<p class="su-hint" role="status">
							{t("setup.linux_partial")}
						</p>
					)}
					{deps.ok === false && deps.error && deps.error !== "cancelled" && (
						<pre class="su-cmd su-cmd-log" dir="ltr">
							{deps.error}
						</pre>
					)}
					{deps.command && (
						<>
							<h2>{t("setup.linux_or_run")}</h2>
							<div class="su-cmd-box">
								<pre class="su-cmd" dir="ltr">
									{deps.command}
								</pre>
								<button type="button" class="btn ghost" onClick={() => void copy()}>
									<Icon name={copied ? "check" : "copy"} size={16} />
									{copied ? t("setup.linux_copied") : t("setup.linux_copy")}
								</button>
							</div>
						</>
					)}
					{tools.length > 0 && !deps.family && <p class="su-hint">{t("setup.linux_unknown", { tools: tools.join(", ") })}</p>}
					<p class="su-note">
						<Icon name="alert" size={16} />
						<span>{t("setup.linux_skip_note")}</span>
					</p>
				</>
			) : (
				<p class="su-ok">
					<Icon name="check" size={16} />
					{t("setup.linux_all_set")}
				</p>
			)}
		</>
	);
}

type MacPermissions = { macos: boolean; arch?: string; accessibility?: boolean; screen?: boolean | null };
type AutomationResult = { automation: "granted" | "denied" | "unknown" | "not_running" };

function MacStep({ status, setStatus }: { status: MacPermissions; setStatus: (value: MacPermissions) => void }) {
	const [busy, setBusy] = useState("");
	const [error, setError] = useState("");
	const [media, setMedia] = useState<Record<string, AutomationResult["automation"]>>({});
	const refresh = async () => {
		try {
			setStatus(await api<MacPermissions>("GET", "/api/admin/macos/permissions"));
		} catch {
			setError(t("setup.mac_check_failed"));
		}
	};
	useEffect(() => {
		const onFocus = () => {
			void refresh();
		};
		window.addEventListener("focus", onFocus);
		const timer = window.setInterval(onFocus, 3000);
		return () => {
			window.removeEventListener("focus", onFocus);
			window.clearInterval(timer);
		};
	}, []);
	const act = async (action: string, target?: string) => {
		setBusy(target ?? action);
		setError("");
		try {
			if (action === "automation") {
				const result = await api<AutomationResult>("POST", "/api/admin/macos/permissions", { action, target });
				if (target) setMedia((old) => ({ ...old, [target]: result.automation }));
			} else {
				setStatus(await api<MacPermissions>("POST", "/api/admin/macos/permissions", { action, target }));
			}
		} catch {
			setError(t("setup.mac_check_failed"));
		} finally {
			setBusy("");
		}
	};
	const chip = status.arch === "arm64" ? "Apple Silicon" : status.arch === "x86_64" ? "Intel" : (status.arch ?? "macOS");
	const automationLabels = { granted: "setup.mac_granted", denied: "setup.mac_denied", unknown: "setup.mac_unknown", not_running: "setup.mac_not_running" } as const;
	const button = (label: string, action: string, target?: string) => (
		<button type="button" class="btn" disabled={!!busy} onClick={() => void act(action, target)}>
			{t(label)}
		</button>
	);
	return (
		<>
			<h1>{t("setup.mac_title")}</h1>
			<p class="su-lead">{t("setup.mac_intro")}</p>
			<p class="su-hint">{t("setup.mac_chip", { chip })}</p>
			<section class="su-app-config">
				<header>
					<Icon name="keyboard" size={23} />
					<h2>{t("setup.mac_accessibility")}</h2>
				</header>
				<p class="su-hint">{t("setup.mac_accessibility_hint")}</p>
				<p class={status.accessibility ? "su-ok" : "su-hint warn"} role="status">
					{t(status.accessibility ? "setup.mac_granted" : "setup.mac_not_granted")}
				</p>
				<div class="su-row">
					{button("setup.mac_request", "accessibility")}
					{button("setup.mac_open_settings", "open", "accessibility")}
				</div>
			</section>
			<section class="su-app-config">
				<header>
					<Icon name="wifi" size={23} />
					<h2>{t("setup.mac_network")}</h2>
				</header>
				<p class="su-hint">{t("setup.mac_network_hint")}</p>
				<div class="su-row">{button("setup.mac_open_settings", "open", "network")}</div>
			</section>
			<section class="su-app-config">
				<header>
					<Icon name="music" size={23} />
					<h2>{t("setup.mac_automation")}</h2>
				</header>
				<p class="su-hint">{t("setup.mac_automation_hint")}</p>
				{(["music", "spotify"] as const).map((id) => (
					<div key={id} class="su-row">
						{button(id === "music" ? "setup.mac_allow_music" : "setup.mac_allow_spotify", "automation", id)}
						{media[id] && (
							<span class="su-hint" role="status">
								{t(automationLabels[media[id]])}
							</span>
						)}
					</div>
				))}
				<div class="su-row">{button("setup.mac_open_settings", "open", "automation")}</div>
			</section>
			<section class="su-app-config">
				<header>
					<Icon name="monitor" size={23} />
					<h2>{t("setup.mac_screen")}</h2>
				</header>
				<p class="su-hint">{t("setup.mac_screen_hint")}</p>
				{status.screen !== null && status.screen !== undefined && (
					<p class="su-hint" role="status">
						{t(status.screen ? "setup.mac_granted" : "setup.mac_not_granted")}
					</p>
				)}
				<div class="su-row">{button("setup.mac_open_settings", "open", "screen")}</div>
			</section>
			<section class="su-app-config">
				<header>
					<Icon name="folder" size={23} />
					<h2>{t("setup.mac_files")}</h2>
				</header>
				<p class="su-hint">{t("setup.mac_files_hint")}</p>
				<div class="su-row">{button("setup.mac_open_settings", "open", "files")}</div>
			</section>
			<section class="su-app-config">
				<header>
					<Icon name="settings" size={23} />
					<h2>{t("setup.mac_login")}</h2>
				</header>
				<p class="su-hint">{t("setup.mac_login_hint")}</p>
				<div class="su-row">{button("setup.mac_open_settings", "open", "login")}</div>
			</section>
			<p class="su-note">
				<Icon name="alert" size={16} />
				<span>{t("setup.mac_skip_note")}</span>
			</p>
			<div class="su-row">
				<button type="button" class="btn" disabled={!!busy} onClick={() => void refresh()}>
					{t("setup.mac_refresh")}
				</button>
			</div>
			{busy && (
				<p class="su-hint" role="status">
					{t("setup.mac_wait_for_system")}
				</p>
			)}
			{error && (
				<p class="su-error" role="alert">
					{error}
				</p>
			)}
		</>
	);
}

function NetworkSettings({ ctx, savers }: { ctx: Ctx; savers: Savers }) {
	const s = ctx.view.settings;
	const [net, setNet] = useState<Network | null>(null);
	const [picked, setPicked] = useState<string[] | null>(null);
	const [port, setPort] = useState(String(s.port));
	const [free, setFree] = useState<boolean | null>(null);
	const [open, setOpen] = useState(false);
	useEffect(() => void getNetwork().then(setNet), []);
	useEffect(() => {
		const id = setTimeout(() => void checkPort(Number(port) || 0).then((r) => setFree(r.free)), 250);
		return () => clearTimeout(id);
	}, [port]);
	savers.network = async () => {
		const n = Number(port);
		if (!Number.isInteger(n) || n < 1024 || n > 65535 || free === false) {
			throw new Error(t("setup.this_port_cant_be_used_pick"));
		}
		if (picked || n !== s.port) await save({ ...(picked && { interfaces: picked, pc_ip: "auto" }), port: n }, ctx);
	};
	const { list, chosen: saved } = connections(net, s);
	const chosen = picked ?? saved;
	const toggle = (name: string) => setPicked(chosen.includes(name) ? chosen.filter((n) => n !== name) : [...chosen, name]);
	const detected = net?.interfaces.find((i) => i.ip === net.detected);
	const unreachable =
		!!net &&
		(!net.detected ||
			/^(127|0|169\.254)\./.test(net.detected) ||
			(net.interfaces.length > 0 && !detected) ||
			(saved.length > 0 && list.every((c) => !saved.includes(c.name) || !c.ips.length)));
	const needed = free === false || unreachable;
	useEffect(() => {
		if (needed) setOpen(true);
	}, [needed]);
	return (
		<details class="advanced su-more" open={open}>
			<summary>
				<Icon name="chevron-down" size={14} />
				{t("setup.network_settings")}
			</summary>
			<p class="su-hint">{t(`setup.the_screen_loads_its_pages_from${sv()}`)}</p>
			<h2>{t(`setup.this_pcs_address${sv()}`)}</h2>
			<div class="su-keys">
				<Choice on={!chosen.length} icon="monitor" title={t("setup.automatic")} hint={detected?.name ?? net?.detected ?? "…"} onClick={() => setPicked([])} />
				{list.map((c) => (
					<Choice
						key={c.name}
						on={chosen.includes(c.name)}
						icon="plug"
						title={[...new Set(c.ips)].join(", ") || t("settings.disconnected")}
						hint={c.name}
						onClick={() => toggle(c.name)}
					/>
				))}
			</div>
			{list.length > 1 && <p class="su-hint">{t(`setup.several_networks_hint${sv()}`)}</p>}
			<FixedNote text={ctx.mode === "cast" ? `${t(`setup.if_you_can_give_this_pc${sv()}`)} ${t("setup.do_the_same_for_the_cast")}` : t(`setup.if_you_can_give_this_pc${sv()}`)} />
			<h2>{t("setup.port")}</h2>
			<div class="su-row">
				<input class="su-port" inputMode="numeric" aria-label={t("setup.port")} value={port} onInput={(e) => setPort(e.currentTarget.value.replace(/\D/g, ""))} />
				<button type="button" class="btn" onClick={() => void checkPort("random").then((r) => setPort(String(r.port)))}>
					{t("setup.random")}
				</button>
			</div>
			<p class={`su-hint${free === false ? " warn" : ""}`}>{free === false ? t("setup.another_app_already_uses_this_port") : t("setup.only_change_the_port_if_it")}</p>
		</details>
	);
}

function saveScreens(ips: string[], ctx: Ctx, names: Record<string, string>) {
	const before = ctx.view.settings.casts;
	const casts = ips.map((ip) => before.find((c) => c.ip === ip) ?? { ip, name: names[ip] ?? "", show: "" });
	const same = casts.length === before.length && casts.every((c, i) => c.ip === before[i].ip);
	return same ? Promise.resolve() : save({ casts }, ctx);
}

function useDevices(onFound?: (found: CastDevice[]) => void) {
	const [devices, setDevices] = useState<CastDevice[] | null>(null);
	const [scanning, setScanning] = useState(false);
	const scan = async () => {
		setScanning(true);
		try {
			const found = (await discoverDevices()).devices;
			setDevices(found);
			onFound?.(found);
		} finally {
			setScanning(false);
		}
	};
	useEffect(() => void scan(), []);
	return { devices, scanning, scan };
}

function Scanning() {
	return (
		<div class="su-key su-scan" role="status">
			<span class="su-radar" aria-hidden="true">
				<i />
				<i />
				<i />
				<Icon name="monitor" size={24} />
			</span>
			<span class="su-key-title">{t("setup.searching")}</span>
			<span class="su-key-hint">{t("setup.this_takes_a_few_seconds")}</span>
		</div>
	);
}

function NoneFound({ ctx, scan }: { ctx: Ctx; scan: () => unknown }) {
	return (
		<div class="su-row">
			<button type="button" class="btn primary" onClick={() => void scan()}>
				<Icon name="refresh" size={16} />
				{t("setup.search_again")}
			</button>
			<button type="button" class="btn" onClick={() => ctx.setMode("web")}>
				<Icon name="globe" size={16} />
				{t("setup.use_a_browser_instead")}
			</button>
		</div>
	);
}

function SearchAgain({ scanning, scan }: { scanning: boolean; scan: () => unknown }) {
	return (
		<div class="su-row">
			<button type="button" class="btn ghost" disabled={scanning} onClick={() => void scan()}>
				<Icon name="refresh" size={16} />
				{scanning ? t("setup.searching") : t("setup.search_again")}
			</button>
		</div>
	);
}

function CastPick({ ctx, ip, setIp, names }: { ctx: Ctx; ip: string; setIp: (ip: string) => void; names: Record<string, string> }) {
	const [manual, setManual] = useState(false);
	const [test, setTest] = useState<"idle" | "busy" | "ok" | "fail">("idle");
	const { devices, scanning, scan } = useDevices((found) => {
		for (const d of found) names[d.ip] = d.name;
		const touch = found.filter((d) => d.touch);
		if (!ip && touch.length === 1) setIp(touch[0].ip);
	});
	const show = async () => {
		setTest("busy");
		try {
			await saveScreens([ip], ctx, names);
			const r = await castTo(ip);
			setTest(r.ok ? "ok" : "fail");
			if (r.ok) ctx.setHubLit(true);
		} catch {
			setTest("fail");
		}
	};
	const known = devices?.some((d) => d.ip === ip);
	const typed = manual || (!!ip && devices !== null && !known);
	return (
		<>
			<PathStep title={t("setup.flow_pick")} hint={t("setup.dashhub_looks_for_cast_devices")} state={ip ? "done" : "now"}>
				<div class="su-keys" aria-busy={scanning}>
					{scanning && <Scanning />}
					{(devices ?? []).map((d) => (
						<Choice
							key={d.ip}
							on={ip === d.ip}
							icon={d.screen ? "monitor" : "volume"}
							title={d.name}
							disabled={!d.screen}
							hint={!d.screen ? t("setup.no_screen") : d.touch ? d.ip : t("setup.display_only_ip", { ip: d.ip })}
							onClick={() => {
								setIp(d.ip);
								setManual(false);
								setTest("idle");
							}}
						/>
					))}
					<Choice on={typed} icon="plus" title={t("setup.enter_an_address")} hint={t("setup.if_yours_isnt_listed")} onClick={() => setManual(true)} />
				</div>
				{devices?.length === 0 && !scanning && <p class="su-hint">{t("setup.no_device_found_check_that_the")}</p>}
				{typed && (
					<div class="su-row">
						<input
							class="su-port"
							placeholder="192.168.1.20"
							aria-label={t("setup.cast_device_address")}
							value={ip}
							onInput={(e) => {
								setIp(e.currentTarget.value.trim().toLowerCase());
								setTest("idle");
							}}
						/>
					</div>
				)}
				{devices?.length === 0 && !scanning && !typed ? <NoneFound ctx={ctx} scan={scan} /> : <SearchAgain scanning={scanning} scan={scan} />}
			</PathStep>
			<PathStep title={t("setup.flow_show")} state={test === "ok" ? "done" : ip ? "now" : undefined}>
				<div class="su-row">
					<button type="button" class={`btn${ctx.hubLit ? "" : " primary"}`} disabled={!ip || test === "busy"} onClick={() => void show()}>
						<Icon name="play" size={16} />
						{test === "busy" ? t("setup.showing") : t("setup.show_it_on_the_device")}
					</button>
				</div>
				{test === "ok" && (
					<p class="su-ok">
						<Icon name="check" size={16} />
						{t("setup.the_page_is_showing_on_your")}
					</p>
				)}
				{test === "fail" && <CastFailed ip={ip} />}
			</PathStep>
		</>
	);
}

function CastPickMany({ ctx, ips, setIps, names }: { ctx: Ctx; ips: string[]; setIps: (ips: string[]) => void; names: Record<string, string> }) {
	const [manual, setManual] = useState(false);
	const [draft, setDraft] = useState("");
	const [test, setTest] = useState<Record<string, "busy" | "ok" | "fail">>({});
	const { devices, scanning, scan } = useDevices((found) => found.forEach((d) => (names[d.ip] = d.name)));
	const toggle = (ip: string) => {
		setIps(ips.includes(ip) ? ips.filter((x) => x !== ip) : [...ips, ip]);
		setTest(({ [ip]: _, ...rest }) => rest);
	};
	const add = () => {
		const ip = draft.trim().toLowerCase();
		if (!deviceAddress(ip)) return;
		if (!ips.includes(ip)) setIps([...ips, ip]);
		setDraft("");
	};
	const show = async () => {
		setTest(Object.fromEntries(ips.map((ip) => [ip, "busy"])));
		try {
			await saveScreens(ips, ctx, names);
		} catch {
			return setTest(Object.fromEntries(ips.map((ip) => [ip, "fail"])));
		}
		await Promise.all(
			ips.map(async (ip) => {
				const r = await castTo(ip).catch(() => ({ ok: false }));
				setTest((now) => ({ ...now, [ip]: r.ok ? "ok" : "fail" }));
				if (r.ok) ctx.setHubLit(true);
			})
		);
	};
	const state = (ip: string) =>
		test[ip] === "ok" ? t("setup.cast_phase_showing") : test[ip] === "fail" ? t("setup.no_answer") : test[ip] === "busy" ? t("setup.showing") : undefined;
	const typed = ips.filter((ip) => !devices?.some((d) => d.ip === ip));
	const failed = ips.find((ip) => test[ip] === "fail");
	const busy = Object.values(test).includes("busy");
	return (
		<>
			<PathStep title={t("setup.flow_pick")} hint={t("setup.tick_every_screen")} state={ips.length ? "done" : "now"}>
				<div class="su-keys" aria-busy={scanning}>
					{scanning && <Scanning />}
					{(devices ?? []).map((d) => (
						<Choice
							key={d.ip}
							on={ips.includes(d.ip)}
							icon={d.screen ? "monitor" : "volume"}
							title={d.name}
							disabled={!d.screen}
							hint={!d.screen ? t("setup.no_screen") : (state(d.ip) ?? d.ip)}
							onClick={() => toggle(d.ip)}
						/>
					))}
					{typed.map((ip) => (
						<Choice key={ip} on icon="monitor" title={ip} hint={state(ip) ?? t("setup.typed_address")} onClick={() => toggle(ip)} />
					))}
					<Choice on={manual} icon="plus" title={t("setup.enter_an_address")} hint={t("setup.if_yours_isnt_listed")} onClick={() => setManual(true)} />
				</div>
				{devices?.length === 0 && !scanning && <p class="su-hint">{t("setup.no_device_found_check_that_the")}</p>}
				{manual && (
					<div class="su-row">
						<input
							class="su-port"
							placeholder="192.168.1.20"
							aria-label={t("setup.cast_device_address")}
							value={draft}
							onInput={(e) => setDraft(e.currentTarget.value)}
							onKeyDown={(e) => e.key === "Enter" && add()}
						/>
						<button type="button" class="btn" onClick={add}>
							<Icon name="plus" size={16} />
							{t("setup.add_screen")}
						</button>
					</div>
				)}
				{devices?.length === 0 && !scanning && !ips.length && !manual ? <NoneFound ctx={ctx} scan={scan} /> : <SearchAgain scanning={scanning} scan={scan} />}
			</PathStep>
			<PathStep title={t("setup.flow_show")} state={ips.some((ip) => test[ip] === "ok") ? "done" : ips.length ? "now" : undefined}>
				<div class="su-row">
					<button type="button" class={`btn${ctx.hubLit ? "" : " primary"}`} disabled={!ips.length || busy} onClick={() => void show()}>
						<Icon name="play" size={16} />
						{busy ? t("setup.showing") : t("setup.show_it_on_n_screens", { n: ips.length })}
					</button>
				</div>
				{failed && <CastFailed ip={failed} />}
				<p class="su-note">
					<Icon name="layers" size={16} />
					<span>{t("setup.each_screen_follows_the_pc_for_now")}</span>
				</p>
			</PathStep>
		</>
	);
}

function CastFailed({ ip }: { ip: string }) {
	const { cast } = useCast(5000);
	const screen = cast?.casts.find((c) => c.ip === ip);
	const why =
		screen?.reachable === false
			? t("setup.the_device_doesnt_answer_at_ip", { ip })
			: screen?.reachable
				? t("setup.the_device_answers_but_refused_the_cast")
				: t("setup.the_device_didnt_answer_check_that");
	return (
		<>
			<p class="su-hint warn" role="alert">
				{why}
			</p>
			{cast && <PageCode url={cast.url} />}
			<ReportProblem
				what="the page did not open on a Cast device"
				facts={[
					`Reachable: ${screen?.reachable ?? "unknown"}`,
					screen?.phase && `Phase: ${screen.phase}`,
					screen?.reason && `Reason: ${screen.reason}`,
					screen?.error && `Error: ${screen.error}`,
				]}
			/>
		</>
	);
}

function SeenDevice({ ctx, live, ip, networks, refresh }: { ctx: Ctx; live: AccessState; ip?: string; networks: number; refresh: () => void }) {
	const s = ctx.view.settings;
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState("");
	const clients = live.clients ?? s.clients;
	const [granted, setGranted] = useState<string>();
	const shown =
		live.connected.find((x) => clients.some((c) => c.ip === x)) ??
		(s.others !== "none" ? live.connected[0] : undefined) ??
		(granted && clients.some((c) => c.ip === granted) ? granted : undefined);
	const allow = async (can: Can) => {
		if (!ip) return;
		setBusy(true);
		setError("");
		try {
			const { settings } = await getSettings();
			await save({ clients: [...settings.clients.filter((c) => c.ip !== ip), { ip, can }] }, ctx);
			setGranted(ip);
			refresh();
		} catch (e) {
			setError((e as Error).message);
		} finally {
			setBusy(false);
		}
	};
	if (ip) {
		const name = deviceLabel(ip, live.names?.[ip]);
		return (
			<section class="su-seen asks" aria-live="polite">
				<div class="su-seen-head">
					<Icon name="smartphone" size={24} />
					<span class="su-seen-text">
						<strong>{t("setup.seen_asks", { name })}</strong>
						<span>{t("setup.seen_asks_hint")}</span>
					</span>
				</div>
				{ip === live.shared && (
					<p class="su-hint warn" role="note">
						{t("access.shared_address", { ip })}
					</p>
				)}
				<div class="su-row">
					<Allow label={name} busy={busy} onAllow={(can) => void allow(can)} />
					{error && (
						<span class="su-error" role="alert">
							{error}
						</span>
					)}
				</div>
			</section>
		);
	}
	if (shown) {
		return (
			<section class="su-seen ok" aria-live="polite">
				<div class="su-seen-head">
					<Icon name="check" size={24} />
					<span class="su-seen-text">
						<strong>{t("setup.seen_allowed", { name: deviceLabel(shown, live.names?.[shown]) })}</strong>
					</span>
				</div>
			</section>
		);
	}
	return <Waiting networks={networks} />;
}

function Waiting({ networks }: { networks: number }) {
	const [long, setLong] = useState(false);
	useEffect(() => {
		const timer = window.setTimeout(() => setLong(true), 20000);
		return () => window.clearTimeout(timer);
	}, []);
	return (
		<section class="su-seen" aria-live="polite">
			<div class="su-seen-head">
				<span class="su-radar" aria-hidden="true">
					<i />
					<i />
					<i />
					<Icon name="smartphone" size={20} />
				</span>
				<span class="su-seen-text">
					<strong>{t("setup.seen_waiting")}</strong>
					<span>{t("setup.seen_waiting_hint")}</span>
				</span>
			</div>
			{long && (
				<>
					<ul class="su-checks">
						<li>{t("setup.seen_slow_wifi")}</li>
						<li>{t("setup.seen_slow_address")}</li>
						<li>{t("setup.seen_slow_firewall")}</li>
					</ul>
					<ReportProblem what="no device opened the page in a browser" facts={[`Networks on this PC: ${networks}`]} />
				</>
			)}
		</section>
	);
}

function BrowserPick({ ctx }: { ctx: Ctx }) {
	const s = ctx.view.settings;
	const [live, refreshAccess] = useAccess();
	const [net, setNet] = useState<Network | null>(null);
	useEffect(() => void getNetwork().then(setNet), []);
	const phone = usePhoneAddress(net);
	const clients = live.clients ?? s.clients;
	const allowed = live.connected.find((ip) => clients.some((c) => c.ip === ip)) ?? (s.others !== "none" ? live.connected[0] : undefined);
	useEffect(() => ctx.setSeen(allowed ?? null), [allowed]);
	const asking = live.refused.find((ip) => !s.casts.some((c) => c.ip === ip) && !clients.some((c) => c.ip === ip));
	const reached = !!asking || !!allowed;
	return (
		<>
			<div class="su-connect">
				<ol class="path">
					<PathStep title={t("setup.flow_wifi")} hint={t("setup.flow_wifi_hint")} state={reached ? "done" : undefined} />
					<PathStep title={t(ctx.mode === "web" ? "setup.flow_type" : "setup.flow_scan")} state={reached ? "done" : "now"}>
						<div class="su-qr">
							<img src={phone.qr} width={184} height={184} alt={t("setup.qr_code_of_the_page_address")} />
							<div class="su-qr-text">
								<h2>{t("access.address_to_open")}</h2>
								{phone.picker}
								<WebAddress view={ctx.view} detected={phone.ip ?? net?.detected} bare />
							</div>
						</div>
					</PathStep>
					<PathStep title={t("setup.flow_allow")} state={asking ? "now" : allowed ? "done" : undefined}>
						<SeenDevice ctx={ctx} live={live} ip={asking} networks={net?.interfaces.length ?? 0} refresh={refreshAccess} />
					</PathStep>
				</ol>
				<aside class="su-tips">
					{ctx.mode === "iphone" && (
						<p class="su-note">
							<Icon name="plus" size={16} />
							<span>{t("setup.iphone_home_screen")}</span>
						</p>
					)}
					{(ctx.mode === "iphone" || ctx.mode === "phone") && (
						<p class="su-note">
							<Icon name="sun" size={16} />
							<span>{t(ctx.mode === "iphone" ? "setup.stay_awake_ios" : "setup.stay_awake_android")}</span>
						</p>
					)}
					{ctx.mode === "web" && (
						<p class="su-note">
							<Icon name="monitor" size={16} />
							<span>{t("setup.echo_show_hint")}</span>
						</p>
					)}
				</aside>
			</div>
			<details class="advanced su-more">
				<summary>
					<Icon name="chevron-down" size={14} />
					{t("access.who_can_use_it")}
				</summary>
				<p class="su-hint su-hint-top">{t("access.only_devices_you_allow")}</p>
				<AccessList settings={s} live={{ ...live, refused: live.refused.filter((ip) => ip !== asking) }} onSave={(patch) => save(patch, ctx)} refresh={refreshAccess} />
				<FixedNote text={t("access.dashhub_recognizes_devices_by_their_ip")} />
			</details>
		</>
	);
}

function AndroidPick({ ctx }: { ctx: Ctx }) {
	const [way, setWay] = useState<Way>("browser");
	return (
		<>
			<Ways value={way} onChange={setWay} />
			{way === "browser" ? <BrowserPick ctx={ctx} /> : <WayBody way={way} onLinked={ctx.setSeen} />}
		</>
	);
}

function CastScreens({ ctx, savers }: { ctx: Ctx; savers: Savers }) {
	const s = ctx.view.settings;
	const [ip, setIp] = useState(s.hub_ip);
	const [many, setMany] = useState(s.casts.length > 1);
	const [ips, setIps] = useState(s.casts.map((c) => c.ip));
	const names = useRef<Record<string, string>>({});
	savers.screens = async () => {
		if (many) await saveScreens(ips, ctx, names.current);
		else if (ip) await saveScreens([ip], ctx, names.current);
	};
	return (
		<ol class="path">
			<PathStep title={t("setup.how_many_screens")} state="done">
				<div class="su-keys">
					<Choice on={!many} icon="monitor" title={t("setup.one_screen")} hint={t("setup.one_screen_hint")} onClick={() => setMany(false)} />
					<Choice on={many} icon="layers" title={t("setup.several_screens")} hint={t("setup.several_screens_hint")} onClick={() => setMany(true)} />
				</div>
			</PathStep>
			{many ? <CastPickMany ctx={ctx} ips={ips} setIps={setIps} names={names.current} /> : <CastPick ctx={ctx} ip={ip} setIp={setIp} names={names.current} />}
		</ol>
	);
}

const DEVICES: [Mode, string, string, string][] = [
	["phone", "smartphone", "setup.device_android", "setup.device_phone_hint"],
	["iphone", "tablet", "setup.device_iphone", "setup.device_iphone_hint"],
	["cast", "tv", "setup.device_cast", "setup.nest_hub_chromecast_tv"],
	["web", "devices", "setup.device_other", "setup.device_other_hint"],
	["deck", "grid", "streamdeck.title", "streamdeck.setup_hint"],
];

function DeviceKeys({ ctx }: { ctx: Ctx }) {
	return (
		<div class="su-keys su-devices">
			{DEVICES.map(([mode, icon, title, hint]) => (
				<Choice key={mode} on={ctx.mode === mode} icon={icon} title={t(title)} hint={t(hint)} onClick={() => ctx.setMode(mode)} />
			))}
		</div>
	);
}

function DeviceStep({ ctx }: { ctx: Ctx }) {
	return (
		<>
			<h1>{t("setup.device_title")}</h1>
			<p class="su-lead">{t("setup.device_lead")}</p>
			<DeviceKeys ctx={ctx} />
		</>
	);
}

const CONNECT: Record<Mode, [title: string, lead?: string]> = {
	phone: ["setup.connect_android", "setup.way_ask"],
	iphone: ["setup.connect_iphone"],
	web: ["setup.connect_web"],
	cast: ["setup.connect_cast"],
	deck: ["setup.connect_deck"],
};

function Connect({ ctx, onReady, onGrid }: { ctx: Ctx; onReady: Ready; onGrid: (grid: Grid, first: string) => void }) {
	const savers = useRef<Savers>({}).current;
	onReady(async () => {
		for (const run of Object.values(savers)) await run();
	});
	const [title, lead] = ctx.mode ? CONNECT[ctx.mode] : ["setup.connect_title", "setup.connect_title_lead"];
	if (ctx.mode !== "cast") delete savers.screens;
	if (ctx.mode === "deck") delete savers.network;
	return (
		<>
			<h1>{t(title)}</h1>
			{lead && <p class="su-lead">{t(lead)}</p>}
			{!ctx.mode && <DeviceKeys ctx={ctx} />}
			{ctx.mode === "deck" && (
				<div class="sd-setup su-deck">
					<p class="hint">{t("streamdeck.intro")}</p>
					<DeckGrid onGrid={onGrid} />
					<p class="hint">{t("streamdeck.setup_next")}</p>
				</div>
			)}
			{ctx.mode === "phone" && <AndroidPick ctx={ctx} />}
			{(ctx.mode === "iphone" || ctx.mode === "web") && <BrowserPick ctx={ctx} />}
			{ctx.mode === "cast" && <CastScreens ctx={ctx} savers={savers} />}
			{ctx.mode && ctx.mode !== "deck" && <NetworkSettings ctx={ctx} savers={savers} />}
			{ctx.view.managed && (
				<label class="su-switch">
					<Switch checked={ctx.view.settings.autostart} label={t("setup.start_dashhub_when_you_sign_in")} onChange={(autostart) => void save({ autostart }, ctx)} />
					<span>{t("setup.start_dashhub_when_you_sign_in_2")}</span>
				</label>
			)}
		</>
	);
}

const APPS: Record<string, string> = {
	discord: "discord",
	agents: "bot",
	obs: "record",
	streamlabs: "video",
	twitch: "twitch",
	youtube: "youtube",
	media: "music",
	spotify: "spotify",
	sonar: "headphones",
	homeassistant: "home",
	elgato: "sun",
	hue: "lightbulb",
	weather: "cloud-sun",
};
type Detection = Record<string, { detected: boolean; configured: boolean; app?: { path: string; process: string } }>;

function iconFor(p: PluginInfo) {
	return APPS[p.id] ?? p.icon;
}

function useDetection() {
	const [results, setResults] = useState<Detection | null>(null);
	useEffect(() => {
		if (hosting.value === "server") {
			setResults({});
			return;
		}
		let live = true;
		api<Detection>("GET", "/api/admin/setup/apps").then(
			(found) => {
				if (live) setResults(found);
			},
			() => {
				if (live) setResults({});
			}
		);
		return () => {
			live = false;
		};
	}, []);
	return results;
}

type Picks = { packs: string[]; pages: string[] };
const NO_PICKS: Picks = { packs: [], pages: [] };
const DEFAULT_ON = ["discord", "websites"];
const FIRST_PROFILE = ["calm"];
const FIRST_PROFILES = 6;

const packsOf = (picks: Picks, data: CatalogueData | null) => {
	const packs = picks.packs.map((id) => data?.profiles.find((p) => p.id === id)).filter((p): p is Pack => !!p);
	// The first one is the default. A profile that opens by itself needs no such help.
	const first = packs.find((p) => !p.opens) ?? packs[0];
	return packs.sort((a, b) => Number(b === first) - Number(a === first));
};
const templatesOf = (picks: Picks, data: CatalogueData | null) => [...new Set([...packsOf(picks, data).flatMap((p) => p.pages), ...picks.pages])];

function needsOf(picks: Picks, data: CatalogueData | null) {
	const ids = templatesOf(picks, data);
	const needs = (data?.templates ?? []).filter((x) => ids.includes(x.id)).flatMap((x) => x.needs);
	return [...new Set(needs.filter((n) => n.installed).map((n) => n.id))];
}

const turned = (ids: string[], id: string) => (ids.includes(id) ? ids.filter((x) => x !== id) : [...ids, id]);

function picksLine(picks: Picks, data: CatalogueData | null) {
	const packs = packsOf(picks, data);
	const line = pickedLine({ templates: templatesOf(picks, data), pack: packs.length === 1 ? packs[0].id : undefined }, data);
	return packs.length > 1 ? `${line} · ${t("setup.want_n_profiles", { n: packs.length, name: packs[0].name })}` : line;
}

// Now playing works with no settings: on a Mac it only needs the system's permission.
const neededFields = (p: PluginInfo) => (p.id === "media" ? [] : (p.settings ?? []).filter((f) => f.quick || f.required).map((f) => f.key));

const filled = (p: PluginInfo, key: string) => {
	const v = p.config?.[key];
	return !!p.secrets_set?.includes(key) || !(v == null || (typeof v === "string" && !v.trim()) || (Array.isArray(v) && !v.length));
};
const toFill = (p: PluginInfo) => (neededFields(p).length ? neededFields(p).filter((k) => !filled(p, k)).length : Number(p.status_level === "warn" || p.status_level === "error"));

const needsSetup = (ids: string[], macos: boolean) =>
	plugins.value.filter((p) => ids.includes(p.id) && (p.id === "agents" || p.id === "discord" || p.id === "spotify" || (p.id === "media" && macos) || neededFields(p).length));
const chosenApps = (w: Wants) => Object.keys(w.selections).filter((id) => w.selections[id] && !w.quiet.has(id));

type Start = "keep" | "blank" | null;
/** What the deck was built from: `current` tells whether to build it again, the picks come back when a change is skipped. */
type Applied = { current: string; picks: Picks; start: Start };
/** `ask` is for pages that arrived after the last build, `needs` for the extensions they use. */
type Owned = { current: boolean; ask: boolean; needs: string[] };
type Wants = {
	picks: Picks;
	start: Start;
	choose: (picks: Picks, start: Start) => void;
	sync: () => Promise<void>;
	/** The extensions changed: the profiles that suit them may not be the same. */
	refresh: () => void;
	selections: Record<string, boolean>;
	setSelection: (id: string, on: boolean) => void;
	applied: Applied;
	preset: { current: boolean };
	/** The first profile was offered once: taking it off keeps it off. */
	offered: { current: boolean };
	/** The pages on the deck are the owner's own, from an earlier setup or from their AI: they stay unless something else is picked. */
	owned: Owned;
	quiet: Set<string>;
};

function effectiveStart(w: Pick<Wants, "picks" | "start">) {
	return w.picks.packs.length || w.picks.pages.length ? "catalogue" : (w.start ?? "keep");
}

type Program = { name: string; path: string; process: string; icon: string; known: boolean; plugin?: string };

function usePrograms() {
	const [programs, setPrograms] = useState<Program[] | null>(null);
	useEffect(() => {
		let live = true;
		// A server has no programs of its own to open.
		if (hosting.value === "server") setPrograms([]);
		else
			api<Program[]>("GET", "/api/admin/setup/programs").then(
				(list) => live && setPrograms(list),
				() => live && setPrograms([])
			);
		return () => {
			live = false;
		};
	}, []);
	return programs;
}

const FIRST_PROGRAMS = 24;
// What most people have at home or online, and that no program of the PC stands for.
const SERVICES = ["weather", "spotify", "youtube", "twitch", "homeassistant", "googlehome", "hue", "elgato", "wled", "lights", "sonar", "calendar", "mail"];

function AppCard({ name, image, icon, hint, on, onClick }: { name: string; image?: string; icon: string; hint?: string; on: boolean; onClick: () => void }) {
	const [failed, setFailed] = useState(false);
	return (
		<button type="button" class={`su-app${on ? " on" : ""}`} aria-pressed={on} title={name} onPointerDown={(e) => ember(e.currentTarget, e)} onClick={onClick}>
			<span class="ember" />
			{image && !failed ? <img src={image} width={40} height={40} alt="" loading="lazy" onError={() => setFailed(true)} /> : <Icon name={icon} size={32} />}
			<span class="su-app-name">{name}</span>
			{hint && <span class="su-app-hint">{hint}</span>}
			{on && (
				<span class="su-check" aria-hidden="true">
					<Icon name="check" size={14} />
				</span>
			)}
		</button>
	);
}

function AppsStep({ ctx, w, onReady }: { ctx: Ctx; w: Wants; onReady: Ready }) {
	const results = useDetection();
	const programs = usePrograms();
	const [query, setQuery] = useState("");
	const [all, setAll] = useState(false);
	const [apps, setApps] = useState(ctx.view.settings.apps ?? []);
	useEffect(() => {
		if (w.preset.current || ctx.view.settings.onboarded || !results || !plugins.value.length) return;
		w.preset.current = true;
		for (const id of DEFAULT_ON) {
			if (w.selections[id] !== undefined || !plugins.value.some((p) => p.id === id && !p.load_error)) continue;
			if (id === "discord" && !results.discord?.detected) continue;
			w.setSelection(id, true);
			// Turned on without being asked for, so its setup waits until a pick needs it.
			w.quiet.add(id);
		}
	}, [results, plugins.value]);
	onReady(async () => {
		if (programs && JSON.stringify(apps) !== JSON.stringify(ctx.view.settings.apps ?? [])) await save({ apps }, ctx);
		const changed = Object.entries(w.selections).filter(([id, on]) => plugins.value.some((p) => p.id === id && p.enabled !== on));
		for (const [id, on] of changed) await api("PUT", `/api/admin/plugin/${id}`, { enabled: on });
		if (changed.length) await loadPlugins();
		w.refresh();
	});
	const usable = plugins.value.filter((p) => !p.builtin && !p.removable && !p.load_error);
	const turn = (app: Program) => {
		const next = turned(apps, app.path);
		setApps(next);
		if (!app.plugin || !usable.some((p) => p.id === app.plugin)) return;
		// Two launchers share one extension: it stays on as long as one of them is picked.
		const picked = (programs ?? []).some((x) => x.plugin === app.plugin && next.includes(x.path));
		// Running the setup again never turns off what was already in use.
		const on = picked || (ctx.view.settings.onboarded && usable.some((p) => p.id === app.plugin && p.enabled));
		w.setSelection(app.plugin, on);
	};
	const needle = query.trim().toLocaleLowerCase(locale());
	const says = (text: string) => text.toLocaleLowerCase(locale()).includes(needle);
	const listed = (programs ?? []).filter((p) => (needle ? says(p.name) : all || p.known || apps.includes(p.path)));
	const shown = needle || all ? listed : listed.filter((p, i) => i < FIRST_PROGRAMS || apps.includes(p.path));
	const covered = new Set((programs ?? []).filter((p) => p.known).map((p) => p.plugin));
	const extensions = usable
		.filter((p) => (needle ? says(`${p.name} ${p.description}`) : !covered.has(p.id)))
		.sort((a, b) => a.name.localeCompare(b.name, locale()));
	const first = extensions.filter((p) => SERVICES.includes(p.id) || results?.[p.id]?.detected).sort((a, b) => Number(!!results?.[b.id]?.detected) - Number(!!results?.[a.id]?.detected));
	const others = extensions.filter((p) => !first.includes(p));
	const cards = (list: PluginInfo[]) => (
		<div class="su-apps">
			{list.map((p) => {
				const result = results?.[p.id];
				const on = w.selections[p.id] ?? (p.enabled && !p.missing?.length);
				return (
					<AppCard
						key={p.id}
						on={on}
						icon={iconFor(p)}
						image={result?.app && `/api/admin/app-icon?${new URLSearchParams(result.app)}`}
						name={p.id === "media" ? t(ctx.macos ? "setup.mac_media" : "setup.media_any_app") : p.name}
						hint={result?.detected ? t("setup.detected") : undefined}
						onClick={() => w.setSelection(p.id, !on)}
					/>
				);
			})}
		</div>
	);
	const waiting = !results || !programs;
	return (
		<>
			<h1>{t("setup.which_apps")}</h1>
			<p class="su-lead">{t("setup.apps_lead")}</p>
			<input type="search" class="search" value={query} aria-label={t("setup.find_app")} placeholder={t("setup.find_app")} onInput={(e) => setQuery(e.currentTarget.value)} />
			{waiting && (
				<p class="su-hint" role="status">
					{t("setup.detecting_apps")}
				</p>
			)}
			{shown.length > 0 && (
				<section>
					<h2>{t("setup.on_this_pc")}</h2>
					<div class="su-apps">
						{shown.map((app) => (
							<AppCard
								key={app.path}
								on={apps.includes(app.path)}
								icon="app"
								image={`/api/admin/app-icon?${new URLSearchParams({ path: app.icon, process: app.process })}`}
								name={app.name}
								onClick={() => turn(app)}
							/>
						))}
					</div>
					{!needle && !all && programs!.length > shown.length && (
						<button type="button" class="btn small ghost su-all" onClick={() => setAll(true)}>
							<Icon name="chevron-down" size={14} />
							{t("setup.show_all_programs", { n: programs!.length })}
						</button>
					)}
				</section>
			)}
			{!waiting && first.length > 0 && (
				<section>
					<h2>{t("setup.services")}</h2>
					{cards(first)}
				</section>
			)}
			{!waiting &&
				others.length > 0 &&
				(needle ? (
					<section>
						<h2>{t("setup.want_more")}</h2>
						{cards(others)}
					</section>
				) : (
					<details class="advanced su-more-apps">
						<summary>
							<Icon name="chevron-down" size={14} />
							{t("setup.want_more")}
							<span class="count">{others.length}</span>
						</summary>
						{cards(others)}
					</details>
				))}
			{!waiting && !shown.length && !extensions.length && <p class="su-hint">{t("editor.nothing_matches_query", { query })}</p>}
			<SetupApps list={needsSetup(chosenApps(w), ctx.macos)} macos={ctx.macos} />
		</>
	);
}

function SetupApps({ list, macos }: { list: PluginInfo[]; macos: boolean }) {
	useEffect(() => {
		const timer = window.setInterval(() => {
			void loadPlugins().catch(() => {});
		}, 3000);
		return () => window.clearInterval(timer);
	}, []);
	if (!list.length) return null;
	return (
		<div class="su-setup">
			<h2>{t("setup.want_setup")}</h2>
			{list.map((p) => (
				<section class="su-app-config" key={p.id} data-todo={toFill(p) > 0 || undefined}>
					<header>
						<Icon name={iconFor(p)} size={23} />
						<h2>{p.id === "media" ? t(macos ? "setup.mac_media" : "setup.media_any_app") : p.name}</h2>
					</header>
					{p.id === "agents" && <AgentHooks />}
					{p.id === "discord" && <DiscordGuide />}
					{p.id === "media" && macos && <p class="su-hint">{t("setup.mac_automation_hint")}</p>}
					{p.setup_help && p.id !== "discord" && <p class="su-hint">{p.setup_help}</p>}
					{neededFields(p).length > 0 && <QuickSettings p={p} only={neededFields(p)} bare={p.id === "discord"} />}
					{p.id === "spotify" && p.config?.connection !== "desktop" && (
						<div class="su-row">
							<Link href="/p/spotify/setup">{t("setup.sign_in_spotify")}</Link>
						</div>
					)}
					{p.status && !(p.status_level && p.status_level !== "ok" && p.status_field && neededFields(p).includes(p.status_field)) && (
						<p class="su-hint" role="status">
							{p.status}
						</p>
					)}
				</section>
			))}
		</div>
	);
}

type Card = { big?: boolean; icon: string; name: string; text: string; meta?: ComponentChildren; page: Template["page"]; on: boolean; onClick: () => void };

function PickCard({ big, icon, name, text, meta, page, on, onClick }: Card) {
	const about = useId();
	return (
		<button type="button" class={`su-pick${big ? " big" : ""}${on ? " on" : ""}`} aria-pressed={on} aria-label={name} aria-describedby={about} onClick={onClick}>
			<PagePreview page={page} icons />
			<span class="su-pick-name">
				<Icon name={icon} size={18} />
				<span>{name}</span>
			</span>
			<span class="su-pick-check">
				<Icon name={on ? "check" : "plus"} size={14} />
			</span>
			<span class="su-pick-text" id={about}>
				<span>{text}</span>
				{meta && <span class="su-pick-meta">{meta}</span>}
			</span>
		</button>
	);
}

function ProfilePicker({ data, picks, onPick }: { data: CatalogueData; picks: Picks; onPick: (picks: Picks) => void }) {
	const byId = new Map(data.templates.map((x) => [x.id, x]));
	// Those that suit this PC, then the others in the order of the catalogue.
	const profiles = [...new Set([...forYou(data), ...[...data.profiles].sort((a, b) => b.match - a.match)])].filter(
		// Discord runs on a PC only: a server has no Discord to talk to.
		(p) => byId.has(p.pages[0]) && (p.id !== "discord" || plugins.value.some((x) => x.id === p.id))
	);
	const simple = data.profiles.filter((p) => p.minimal && byId.has(p.pages[0]));
	const activities = profiles.filter((p) => !p.program && !p.minimal);
	const programs = profiles.filter((p) => p.program);
	const turn = (id: string) => onPick({ ...picks, packs: turned(picks.packs, id) });
	const cards = (list: Pack[], big = false) => (
		<div class={`su-picks${big ? " big" : ""}`}>
			{list.map((p) => (
				<PickCard
					key={p.id}
					big={big}
					icon={p.icon}
					name={p.name}
					text={p.description}
					page={byId.get(p.pages[0])!.page}
					on={picks.packs.includes(p.id)}
					onClick={() => turn(p.id)}
					meta={
						<>
							{t(p.pages.length === 1 ? "profiles.one_page" : "profiles.n_pages", { n: p.pages.length })}
							{p.opens && (
								<span>
									<Icon name="bolt" size={12} />
									{t("setup.want_opens")}
								</span>
							)}
							{!!p.found?.length && (
								<span>
									<Icon name="gamepad" size={12} />
									{p.found.join(", ")}
								</span>
							)}
						</>
					}
				/>
			))}
		</div>
	);
	const chips = (list: Pack[]) => (
		<div class="su-programs">
			{list.map((p) => {
				const on = picks.packs.includes(p.id);
				return (
					<button key={p.id} type="button" class={`su-alt${on ? " on" : ""}`} aria-pressed={on} title={p.description} onClick={() => turn(p.id)}>
						<Icon name={p.icon} size={18} />
						{p.name}
						<Icon name={on ? "check" : "plus"} size={14} />
					</button>
				);
			})}
		</div>
	);
	return (
		<>
			{[
				{ id: "su-simple", name: t("setup.want_simple"), list: simple, draw: (list: Pack[]) => cards(list, true) },
				{ id: "su-for-you", name: t("setup.want_full"), list: activities.slice(0, FIRST_PROFILES), draw: (list: Pack[]) => cards(list) },
				{ id: "su-found", name: t("setup.want_programs"), list: programs.filter((p) => p.match > 0), draw: chips },
				{ id: "su-activities", name: t("setup.other_activities"), list: activities.slice(FIRST_PROFILES), draw: (list: Pack[]) => cards(list) },
				{ id: "su-others", name: t("setup.other_programs"), list: programs.filter((p) => !p.match), draw: chips },
			]
				.filter((g) => g.list.length)
				.map((g) => (
					<section key={g.id} aria-labelledby={g.id}>
						<h2 id={g.id}>{g.name}</h2>
						{g.draw(g.list)}
					</section>
				))}
		</>
	);
}

/** Every page of the catalogue, one theme at a time. Those the chosen profiles already have are left out. */
function PagePicker({ data, picks, onPick }: { data: CatalogueData; picks: Picks; onPick: (picks: Picks) => void }) {
	const [query, setQuery] = useState("");
	const [at, setAt] = useState("");
	const packs = packsOf(picks, data);
	const left = new Set(data.templates.filter((x) => !packs.some((p) => p.pages.includes(x.id))));
	const ordered = [...new Set([...packs, ...forYou(data), ...data.profiles])];
	const take = (id: string, name: string, icon: string, ids: string[]) => ({ id, name, icon, pages: [...left].filter((x) => ids.includes(x.id) && left.delete(x)) });
	const groups = [
		...ordered.filter((p) => !p.program).map((p) => take(p.id, p.name, p.icon, [...p.pages, ...p.more])),
		take(
			"programs",
			t("editor.catalogue_programs"),
			"app",
			ordered.filter((p) => p.program).flatMap((p) => p.pages)
		),
		take(
			"other",
			t("editor.catalogue_other"),
			"grid",
			data.templates.map((x) => x.id)
		),
	].filter((g) => g.pages.length);
	const words = query.trim().toLocaleLowerCase(locale()).split(/\s+/);
	const group = groups.find((g) => g.id === at) ?? groups[0];
	const shown = query.trim()
		? groups
				.flatMap((g) => g.pages)
				.filter((x) => words.every((word) => `${x.name} ${x.description} ${x.needs.map((n) => n.name).join(" ")}`.toLocaleLowerCase(locale()).includes(word)))
		: (group?.pages ?? []);
	return (
		<>
			<input
				type="search"
				class="search"
				value={query}
				aria-label={t("editor.catalogue_find")}
				placeholder={t("editor.catalogue_find")}
				onInput={(e) => setQuery(e.currentTarget.value)}
			/>
			{!query.trim() && (
				<div class="su-programs su-themes" role="group" aria-label={t("editor.catalogue")}>
					{groups.map((g) => {
						const n = g.pages.filter((x) => picks.pages.includes(x.id)).length;
						return (
							<button key={g.id} type="button" class={`su-alt${g === group ? " on" : ""}`} aria-pressed={g === group} onClick={() => setAt(g.id)}>
								<Icon name={g.icon} size={18} />
								{g.name}
								{n > 0 && <span class="su-theme-n">{n}</span>}
							</button>
						);
					})}
				</div>
			)}
			<div class="su-picks">
				{shown.map((x) => (
					<PickCard
						key={x.id}
						icon={x.icon}
						name={x.name}
						text={x.description}
						page={x.page}
						on={picks.pages.includes(x.id)}
						onClick={() => onPick({ ...picks, pages: turned(picks.pages, x.id) })}
					/>
				))}
			</div>
			{!shown.length && <p class="su-hint">{t("editor.nothing_matches_query", { query: query.trim() })}</p>}
		</>
	);
}

function PickerGhost() {
	return (
		<div class="su-picks ghost" role="status" aria-label={t("editor.loading")}>
			{Array.from({ length: FIRST_PROFILES }, (_, i) => (
				<i key={i} />
			))}
		</div>
	);
}

type BuildStep = { ctx: Ctx; w: Wants; known: CatalogueData | null; onReady: Ready; onData: (data: CatalogueData) => void };

/** The catalogue, and what puts the picks of these steps on the deck. */
function useBuild({ ctx, w, known, onReady, onData }: BuildStep) {
	const { data: fresh, error, retry } = useCatalogue();
	// Coming back to the step shows the choices at once.
	const data = known ?? fresh;
	useEffect(() => void (fresh && onData(fresh)), [fresh]);
	const onboarded = ctx.view.settings.onboarded || w.owned.current;
	const start = effectiveStart(w);
	onReady(async () => {
		await w.sync();
		const packs = !onboarded && start === "keep" ? FIRST_PROFILE : packsOf(w.picks, data).map((p) => p.id);
		const templates = start === "catalogue" ? w.picks.pages : [];
		const choice = JSON.stringify([start, start === "catalogue" ? templatesOf(w.picks, data) : templates, packs, w.picks.pages, ctx.view.settings.apps]);
		if (w.applied.current !== choice && (start === "blank" || templates.length || packs.length)) {
			deck.value = (
				start === "blank"
					? await api<{ deck: Deck }>("POST", "/api/admin/starter", { kind: "blank" })
					: await api<{ deck: Deck }>("POST", "/api/admin/catalogue/apply", { templates, packs, mode: "replace" })
			).deck;
			Object.assign(w.applied, { current: choice, picks: w.picks, start: w.start });
			w.owned.ask = false;
		}
		await w.sync();
	});
	return { data, start, onboarded, wait: error ? <CatalogueState error={error} retry={retry} /> : <PickerGhost /> };
}

function ProfilesStep(props: BuildStep) {
	const { w } = props;
	const { data, start, onboarded, wait } = useBuild(props);
	useEffect(() => {
		if (!data || onboarded || w.offered.current) return;
		w.offered.current = true;
		if (w.start === null && !w.picks.packs.length && !w.picks.pages.length) w.choose({ packs: FIRST_PROFILE, pages: [] }, null);
	}, [data]);
	return (
		<>
			<h1>{t("setup.want_title")}</h1>
			<p class="su-lead">{t("setup.want_profiles_lead")}</p>
			<div class="su-alts" role="group" aria-label={t("setup.other_starts")}>
				{onboarded && (
					<button type="button" class={`su-alt${start === "keep" ? " on" : ""}`} aria-pressed={start === "keep"} onClick={() => w.choose(NO_PICKS, "keep")}>
						<Icon name="grid" size={18} />
						{t("setup.keep_my_pages")}
					</button>
				)}
				<button type="button" class={`su-alt${start === "blank" ? " on" : ""}`} aria-pressed={start === "blank"} onClick={() => w.choose(NO_PICKS, "blank")}>
					<Icon name="plus" size={18} />
					{t("setup.blank_page")}
				</button>
			</div>
			{onboarded && start !== "keep" && <p class="su-hint">{t("setup.replace_note")}</p>}
			<AiProfile
				onDone={(_, needs) => {
					// The empty pages DashHub starts with.
					if (!onboarded) {
						const kept = new Set(deck.value!.profiles?.flatMap((p) => p.pages));
						mutate((x) => (x.pages = x.pages.filter((p) => kept.has(p.id) || p.widgets.length || p.target)));
					}
					Object.assign(w.owned, { current: true, ask: true, needs: [...w.owned.needs, ...needs] });
					Object.assign(w.applied, { picks: NO_PICKS, start: "keep" });
					w.choose(NO_PICKS, "keep");
				}}
			/>
			{data ? <ProfilePicker data={data} picks={w.picks} onPick={(picks) => w.choose(picks, null)} /> : wait}
		</>
	);
}

function PagesStep(props: BuildStep) {
	const { ctx, w } = props;
	const { data, wait } = useBuild(props);
	// What the step of the extensions already set up does not come back here.
	const [done] = useState(() => new Set(plugins.value.filter((p) => p.enabled && w.selections[p.id] && !w.quiet.has(p.id) && !toFill(p)).map((p) => p.id)));
	return (
		<>
			<h1>{t("setup.pages_title")}</h1>
			<p class="su-lead">{t("setup.pages_lead")}</p>
			{data ? <PagePicker data={data} picks={w.picks} onPick={(picks) => w.choose(picks, w.start)} /> : wait}
			<SetupApps
				list={needsSetup(
					needsOf(w.picks, data).filter((id) => !done.has(id)),
					ctx.macos
				)}
				macos={ctx.macos}
			/>
		</>
	);
}

const SHOWN_PAGES = ["calm_home", "calm_music", "calm_focus"];

function LookStep({ onReady }: { onReady: Ready }) {
	const { data } = useCatalogue();
	const [at, setAt] = useState(0);
	useEffect(() => {
		loadLooks();
		// The next step reads the deck from the server: the choice has to be there first.
		onReady(async () => {
			while (saving.peek() === "saving") await new Promise((done) => setTimeout(done, 100));
			if (saving.peek() === "error") throw new Error(t("editor.not_saved"));
		});
	}, []);
	const look = currentLook();
	const theme = deck.value?.theme;
	const pages = SHOWN_PAGES.map((id) => data?.templates.find((x) => x.id === id)).filter((x): x is Template => !!x);
	const group = (icon: string, title: string, children: ComponentChildren) => (
		<section class="su-look-group">
			<h2>
				<Icon name={icon} size={18} />
				{title}
			</h2>
			{children}
		</section>
	);
	return (
		<>
			<h1>{t("setup.look_title")}</h1>
			<p class="su-lead">{t("setup.look_lead")}</p>
			<div class="su-look">
				<div class="su-look-stage">
					{pages.length > 0 ? (
						<PageStage item={pages[at]} pages={pages} caption={false} />
					) : (
						<div class="cat-stage">
							<LookThumb look={look} big />
						</div>
					)}
					{pages.length > 1 && (
						<div class="segmented small su-look-pages" role="group" aria-label={t("editor.pages")}>
							{pages.map((p, i) => (
								<button type="button" key={p.id} class={i === at ? "on" : ""} aria-pressed={i === at} onClick={() => setAt(i)}>
									<Icon name={p.icon} size={16} />
									{p.name}
								</button>
							))}
						</div>
					)}
					<AiLook />
				</div>
				<div class="su-look-controls">
					<div class="su-looks" role="group" aria-label={t("settings.theme_look")}>
						{[undefined, ...(builtinLooks.value ?? []), ...savedLooks()].map((l) => {
							const on = (l?.id ?? "") === (look?.id ?? "");
							return (
								<button type="button" key={l?.id ?? ""} class={`look-opt${on ? " on" : ""}`} aria-pressed={on} onClick={() => applyLook(l, "mine")}>
									<LookThumb look={l} />
									<span class="look-name">{lookName(l)}</span>
								</button>
							);
						})}
					</div>
					{theme && (
						<>
							{group("menu", t("access.rail"), <NavField value={theme} under={[look]} look={look} auto onChange={(patch) => mutate((x) => putNav(x.theme, patch))} />)}
							{group(
								"palette",
								t("setup.look_yours"),
								<>
									<ThemeField theme={theme} set={(next) => mutate((x) => (x.theme = next))} />
									<div class="su-look-accent">
										<span class="look-label">{t("settings.theme_color_accent")}</span>
										<ScreenAccent value={theme.accent} onChange={(c) => mutate((x) => (x.theme.accent = c))} />
									</div>
									<QuickLook />
									<button type="button" class="btn small ghost su-look-more" onClick={() => editLook(look)}>
										<Icon name="sliders" size={14} />
										{t("setup.look_more")}
									</button>
								</>
							)}
						</>
					)}
				</div>
			</div>
			<ThemeEditor />
		</>
	);
}

function HubPreview({ ctx, step }: { ctx: Ctx; step: Step }) {
	const s = ctx.view.settings;
	const lit = ctx.hubLit || !!ctx.seen;
	const tips: Partial<Record<Step, string>> = {
		profiles: t("setup.the_deck_you_pick_shows_here"),
		pages: t("setup.the_deck_you_pick_shows_here"),
		connect: ctx.mode === "cast" ? t("setup.once_the_page_shows_on_a") : ctx.mode && BROWSER.includes(ctx.mode) ? t("setup.seen_tip") : undefined,
	};
	return (
		<aside class="su-hub" aria-label={t("setup.screen_preview")}>
			<div class={`su-device${lit ? " lit" : ""}`}>
				<div class="su-screen">
					{lit ? (
						<iframe src="/" title={t("setup.screen_preview")} tabIndex={-1} aria-hidden="true" />
					) : (
						<span class="su-screen-empty">{t("setup.your_pages_will_show_up_here")}</span>
					)}
				</div>
			</div>
			<p class="su-device-state">
				<span class={`su-dot${lit ? " on" : ""}`} />
				{ctx.hubLit
					? s.casts.length > 1
						? t("setup.showing_on_n_screens", { n: s.casts.length })
						: t("setup.showing_on_ip", { ip: s.hub_ip })
					: ctx.seen
						? t("setup.open_on_ip", { ip: ctx.seen })
						: s.hub_ip
							? t("setup.device_selected_ip", { ip: s.hub_ip })
							: t("setup.no_screen_yet")}
			</p>
			{tips[step] && <p class="su-tip">{tips[step]}</p>}
		</aside>
	);
}

export function Setup() {
	const [view, setView] = useState<SettingsView | null>(null);
	const [index, setIndex] = useState(0);
	const [reached, setReached] = useState(0);
	const [hubLit, setHubLit] = useState(false);
	const [seen, setSeen] = useState<string | null>(null);
	const [mode, setMode] = useState<Mode | null>(null);
	const [picks, setPicks] = useState(NO_PICKS);
	const [start, setStart] = useState<Start>(null);
	const [selections, setSelections] = useState<Record<string, boolean>>({});
	const preset = useRef({ current: false }).current;
	const offered = useRef({ current: false }).current;
	const owned = useRef<Owned>({ current: false, ask: false, needs: [] }).current;
	const quiet = useRef(new Set<string>()).current;
	const turnedOn = useRef(new Set<string>()).current;
	const applied = useRef<Applied>({ current: "", picks: NO_PICKS, start: null }).current;
	const latest = useRef({ picks: NO_PICKS, selections: {} as Record<string, boolean> }).current;
	const syncing = useRef(Promise.resolve());
	const [catalogue, setCatalogue] = useState<CatalogueData | null>(null);
	const stale = useRef(false);
	const [asking, setAsking] = useState(false);
	const confirmed = useRef(false);
	useEffect(() => {
		confirmed.current = false;
	}, [picks, start]);
	const theme = deck.value?.theme;
	const chrome = editorColor(accentOf({ accent: theme?.accent ?? ACCENTS[0] })) ?? theme?.accent ?? ACCENTS[0];
	useEffect(() => void (theme && applyAccent(chrome)), [chrome, !!theme]);
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);
	const [linux, setLinux] = useState<LinuxDeps | null>(null);
	const [mac, setMac] = useState<MacPermissions | null>(null);
	const pending = useRef<(() => Promise<void>) | null>(null);
	const keys = useRef<{ grid: Grid; first: string } | null>(null);
	const rail = useRef<HTMLOListElement>(null);
	const onReady = (fn: () => Promise<void>) => (pending.current = fn);

	useEffect(() => {
		void api<LinuxDeps>("GET", "/api/admin/linux").then(setLinux, () => {});
		void api<MacPermissions>("GET", "/api/admin/macos/permissions").then(setMac, () => setMac({ macos: false }));
		void getSettings().then((v) => {
			setView(v);
			if (v.settings.onboarded) {
				setStart("keep");
				if (new URLSearchParams(location.search).get("step") === "apps") {
					setIndex(STEPS.indexOf("apps"));
					setReached(STEPS.indexOf("apps"));
				}
			}
			setHubLit(!!v.settings.hub_ip && v.settings.onboarded);
			if (v.settings.hub_ip || v.settings.casts.length) setMode("cast");
			else if (v.settings.clients.length || v.settings.others !== "none") setMode("phone");
		});
	}, []);
	const ready = view !== null;
	useEffect(() => {
		rail.current?.querySelector('[aria-current="step"]')?.scrollIntoView({ block: "nearest", inline: "nearest" });
	}, [index, ready]);
	const deckOn = useRef(false);
	const finished = useRef(false);
	const leaving = useRef(() => {});
	useEffect(() => {
		const run = () => leaving.current();
		window.addEventListener("pagehide", run);
		return () => window.removeEventListener("pagehide", run);
	}, []);
	void lang.value;
	document.title = t("setup.welcome_to_dashhub");
	if (!view || !mac) return <Boot text={t("editor.loading")} />;

	if (view.settings.onboarded && mac.macos && new URLSearchParams(location.search).get("step") === "macos") {
		return (
			<div class="ed su">
				<main class="su-main">
					<div class="su-step">
						<MacStep status={mac} setStatus={setMac} />
					</div>
					<footer class="su-foot">
						<button
							class="btn primary"
							type="button"
							onClick={() => {
								location.href = "/edit";
							}}>
							{t("setup.open_the_editor")}
						</button>
					</footer>
				</main>
			</div>
		);
	}
	const step = STEPS[index];
	const showLinux = !!linux?.linux && (linux.missing.length > 0 || linux.ok !== undefined);
	const mine = view.settings.onboarded || owned.current;
	// Pages kept as they are leave nothing to add to.
	const stepsFor = (start: ReturnType<typeof effectiveStart>) =>
		STEPS.filter((s) => (s !== "linux" || showLinux) && (s !== "macos" || mac.macos) && (s !== "pages" || !mine || start !== "keep"));
	const visibleSteps = stepsFor(effectiveStart({ picks, start }));
	const onScreen = hubLit || !!seen;
	const setPlugin = (id: string, enabled: boolean) => api("PUT", `/api/admin/plugin/${id}`, { enabled });
	// Turned on for a pick, and used neither by the pages already built nor by the owner's own choice.
	const unneeded = () => {
		const built = needsOf({ packs: [], pages: applied.current ? JSON.parse(applied.current)[1] : [] }, catalogue);
		return [...turnedOn].filter((id) => latest.selections[id] !== true && !built.includes(id) && !owned.needs.includes(id));
	};
	// One change at a time, each worked out from the picks of that moment: the requests of quick clicks would cross.
	const sync = () =>
		(syncing.current = syncing.current
			.then(async () => {
				await loadPlugins();
				const needs = needsOf(latest.picks, catalogue);
				const on = needs.filter((id) => !enabledPlugins.peek().has(id) && latest.selections[id] !== false);
				const off = unneeded().filter((id) => !needs.includes(id));
				if (!on.length && !off.length) return;
				for (const id of on) turnedOn.add(id);
				await Promise.all([...on.map((id) => setPlugin(id, true)), ...off.map((id) => setPlugin(id, false).then(() => turnedOn.delete(id)))]);
				await loadPlugins();
			})
			.catch(() => {}));
	// What the picks turned on counts as a match: the cards would change places under the pointer when coming back.
	const learn = (data: CatalogueData) => {
		const again = stale.current;
		stale.current = false;
		setCatalogue((old) => ({ ...data, profiles: data.profiles.map((p) => ({ ...p, match: (!again && old?.profiles.find((x) => x.id === p.id)?.match) || p.match })) }));
	};
	const choose = (picks: Picks, start: Start) => {
		latest.picks = picks;
		setPicks(picks);
		setStart(start);
		void sync();
	};
	const release = () => {
		const start = applied.current ? applied.start : mine ? ("keep" as const) : null;
		if (BUILDS.includes(step)) choose(applied.picks, start);
		return effectiveStart({ picks: applied.picks, start });
	};
	leaving.current = () => {
		if (finished.current || !BUILDS.includes(step)) return;
		for (const id of unneeded()) {
			void fetch(`/api/admin/plugin/${id}`, {
				method: "PUT",
				keepalive: true,
				headers: { "Content-Type": "application/json" },
				body: JSON.stringify({ enabled: false }),
			});
		}
	};
	const go = (s: Step) => {
		if (STEPS.indexOf(s) > index) release();
		setError(null);
		pending.current = null;
		setIndex(STEPS.indexOf(s));
	};
	const pickMode = (m: Mode) => {
		setMode(m);
		const on = m === "deck";
		if (on === deckOn.current || (on && enabledPlugins.peek().has("streamdeck"))) return;
		deckOn.current = on;
		void api("PUT", "/api/admin/plugin/streamdeck", { enabled: on }).then(loadPlugins);
	};
	const ctx: Ctx = { view, setView, hubLit, setHubLit, seen, setSeen, mode, setMode: pickMode, macos: mac.macos };
	const wants: Wants = {
		picks,
		start,
		choose,
		sync,
		refresh: () => (stale.current = true),
		applied,
		preset,
		offered,
		owned,
		quiet,
		selections,
		setSelection: (id, on) => {
			quiet.delete(id);
			latest.selections = { ...latest.selections, [id]: on };
			setSelections(latest.selections);
		},
	};
	const starts = effectiveStart(wants);
	const finish = async (keep: boolean) => {
		setBusy(true);
		setError(null);
		try {
			if (keep && pending.current) await pending.current();
			pending.current = null;
			await syncing.current;
			let d = deck.value;
			if (!view.settings.onboarded && starts !== "blank" && d && !d.pages.some((p) => p.widgets.length)) {
				d = (await api<{ deck: Deck }>("POST", "/api/admin/catalogue/apply", { templates: [], packs: FIRST_PROFILE, mode: "replace" })).deck;
				deck.value = d;
			}
			const grid = mode === "deck" ? keys.current?.grid : null;
			if (d && grid && !d.pages.some((p) => p.target)) {
				const first = keys.current!.first;
				const made = first ? await api<{ page: Deck["pages"][number] }>("POST", "/api/admin/streamdeck/presets", { id: first, grid }).catch(() => null) : null;
				d = {
					...d,
					streamdeck: { ...grid, brightness: 70 },
					pages: [
						...d.pages,
						made
							? { ...made.page, id: uid() }
							: { id: uid(), name: t("editor.page_n", { n: 1 }), icon: "grid", cols: grid.cols, rows: gridRows(grid), widgets: [], target: "streamdeck" },
					],
				};
				await api("PUT", "/api/admin/deck", { ...d, rev: null });
				deck.value = d;
			}
			const query = [mode === "deck" && "surface=streamdeck", !view.settings.onboarded && "tour=start"].filter(Boolean).join("&");
			const editor = `/edit${query && `?${query}`}`;
			const v = await saveSettings({ onboarded: true });
			finished.current = true;
			if (v.restart || view.restart) await restartAndOpen(editor);
			else location.href = editor;
		} catch (e) {
			setError((e as Error).message);
			setBusy(false);
		}
	};
	const next = async (keep: boolean) => {
		if (keep && BUILDS.includes(step) && mine && starts !== "keep" && (!applied.current || owned.ask) && !confirmed.current) return setAsking(true);
		setBusy(true);
		setError(null);
		try {
			let after: ReturnType<typeof effectiveStart> = starts;
			if (keep && pending.current) await pending.current();
			else if (BUILDS.includes(step)) after = release();
			pending.current = null;
			const steps = stepsFor(after);
			const nextIndex = STEPS.indexOf(steps[steps.indexOf(step) + 1]);
			setIndex(nextIndex);
			setReached(Math.max(reached, nextIndex));
		} catch (e) {
			setError((e as Error).message);
		} finally {
			setBusy(false);
		}
	};
	const last = step === "connect";
	const asked = step === "apps" ? chosenApps(wants) : step === "pages" ? needsOf(picks, catalogue) : [];
	const todo = needsSetup(asked, mac.macos).reduce((n, p) => n + toFill(p), 0);
	return (
		<div class={`ed su${onScreen ? "" : " no-hub"}`}>
			<nav class="su-rail" aria-label={t("setup.steps")}>
				<div class="su-brand">
					<Logo size={30} intro />
					DashHub
				</div>
				<ol ref={rail}>
					{visibleSteps.map((s, n) => {
						const i = STEPS.indexOf(s);
						return (
							<li key={s}>
								<button
									type="button"
									class={`su-stepbtn${i === index ? " on" : ""}`}
									aria-current={i === index ? "step" : undefined}
									disabled={busy || i > reached}
									onClick={() => go(s)}>
									<span class="su-num">{i < index ? <Icon name="check" size={14} /> : n + 1}</span>
									{t(LABELS[s])}
								</button>
							</li>
						);
					})}
				</ol>
				<a class="btn ghost su-help" href="https://discord.gg/M5Wr5Np6JK" target="_blank" rel="noreferrer" title={t("setup.help_on_discord")}>
					<Icon name="discord" size={16} />
					<span>{t("setup.help_on_discord")}</span>
				</a>
				{!last && (
					<button
						type="button"
						class="btn ghost su-skipall"
						disabled={busy}
						onClick={() => {
							go("connect");
							setReached(STEPS.indexOf("connect"));
						}}>
						{t("setup.skip_setup")}
					</button>
				)}
			</nav>

			<main class="su-main">
				<div class="su-step" key={`${step}-${lang.value}`} inert={busy}>
					{step === "welcome" && <Welcome ctx={ctx} />}
					{step === "linux" && linux && <LinuxStep deps={linux} setDeps={setLinux} />}
					{step === "macos" && mac.macos && <MacStep status={mac} setStatus={setMac} />}
					{step === "device" && <DeviceStep ctx={ctx} />}
					{step === "apps" && <AppsStep ctx={ctx} w={wants} onReady={onReady} />}
					{step === "profiles" && <ProfilesStep ctx={ctx} w={wants} known={catalogue} onReady={onReady} onData={learn} />}
					{step === "pages" && <PagesStep ctx={ctx} w={wants} known={catalogue} onReady={onReady} onData={learn} />}
					{step === "look" && <LookStep onReady={onReady} />}
					{step === "connect" && <Connect ctx={ctx} onReady={onReady} onGrid={(grid, first) => (keys.current = { grid, first })} />}
				</div>
				<footer class="su-foot">
					{BUILDS.includes(step) ? (
						<span class={`su-count su-picked${starts === "catalogue" ? " on" : ""}`} role="status">
							<Icon name={starts === "keep" ? "grid" : starts === "blank" ? "plus" : "layers"} size={16} />
							{starts === "catalogue"
								? picksLine(picks, catalogue)
								: starts === "blank"
									? t("setup.starts_blank")
									: mine
										? t("setup.starts_keep")
										: t("setup.want_none")}
						</span>
					) : (
						<span class="su-count">{t("setup.step_n_of_total", { n: visibleSteps.indexOf(step) + 1, total: visibleSteps.length })}</span>
					)}
					{todo > 0 && (
						<button type="button" class="su-todo" onClick={() => document.querySelector("[data-todo]")?.scrollIntoView({ behavior: glide(), block: "start" })}>
							<Icon name="settings" size={16} />
							{t(todo === 1 ? "setup.settings_to_do_one" : "setup.settings_to_do_n", { n: todo })}
						</button>
					)}
					{error && (
						<span class="su-error" role="alert">
							{error}
						</span>
					)}
					{step !== "welcome" && !last && (
						<button type="button" class="btn su-next" disabled={busy} onClick={() => void next(false)}>
							{t("setup.skip")}
						</button>
					)}
					{last ? (
						<button type="button" class={`btn${onScreen || mode === "deck" ? " primary" : ""}`} disabled={busy} onClick={() => void finish(true)}>
							{busy ? t("setup.opening") : t("setup.open_the_editor")}
							<Icon name="chevron-right" size={16} />
						</button>
					) : (
						<button type="button" class={`btn su-next${step === "device" && !mode ? "" : " primary"}`} disabled={busy} onClick={() => void next(true)}>
							{step === "welcome" ? t("setup.get_started") : t("hub.continue")}
							<Icon name="chevron-right" size={16} />
						</button>
					)}
				</footer>
			</main>

			{onScreen && <HubPreview ctx={ctx} step={step} />}
			{asking && (
				<Modal
					title={t("setup.replace_title")}
					onClose={() => setAsking(false)}
					footer={
						<>
							<button type="button" class="btn ghost" onClick={() => setAsking(false)}>
								{t("setup.cancel")}
							</button>
							<button
								type="button"
								class="btn primary"
								onClick={() => {
									confirmed.current = true;
									setAsking(false);
									void next(true);
								}}>
								{t("setup.replace_confirm")}
							</button>
						</>
					}>
					<p class="su-hint su-replace">{t(starts === "blank" ? "setup.replace_copy_blank" : "setup.replace_copy")}</p>
				</Modal>
			)}
			<Toast />
		</div>
	);
}
