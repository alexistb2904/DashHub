import { signal } from "@preact/signals";
import { useEffect, useMemo, useState } from "preact/hooks";
import { OldEngine } from "../../core/engine";
import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { glide } from "../../core/motion";
import { actionMeta, api, deck, desktopOptions, editingServer, hosting, linkInfo, plugins } from "../../core/store";
import { useAccess } from "../screens/Access";
import { AssistantSettings } from "../assistant/AssistantSettings";
import { Devices } from "../screens/Connection";
import { CompanionApps } from "../screens/CompanionApps";
import { DesktopSettings } from "../Desktop";
import { Hosting, hostingTab } from "../hosting/Hosting";
import { ManageSounds, QuickSettings } from "../extensions/ExtensionDetail";
import { LAST_EXTENSION } from "../extensions/Extensions";
import { editorPlugins } from "../catalog";
import { Fields } from "../fields/Fields";
import { clipsHere, dialog, mutate, openTour } from "../model";
import { rank } from "../search";
import { Group, Modal, Select, Setting } from "../ui";
import { Appearance } from "./Appearance";
import { ClipsSettings, clipsField } from "./Clips";
import { General } from "./General";
import { Performance } from "./Performance";
import { StandbySettings } from "./Standby";
import { Updates } from "./Updates";
import { Vision } from "../vision/Vision";
import { TOURS } from "../help/tours";
import { StarProject, Suggest } from "../help/WhatsNew";
import { deviceLabel } from "../../core/server";

const TABS = [
	{ id: "general", icon: "settings", label: "editor.general", part: "settings.nav_start" },
	{ id: "tutorials", icon: "play", label: "tour.title", part: "settings.nav_start" },
	{ id: "devices", icon: "devices", label: "settings.devices", part: "settings.nav_start" },
	{ id: "companions", icon: "smartphone", label: "android.apps_title", part: "settings.nav_start" },
	{ id: "appearance", icon: "palette", label: "editor.appearance", part: "settings.nav_look" },
	{ id: "standby", icon: "moon", label: "settings.standby", part: "settings.nav_look" },
	{ id: "sounds", icon: "volume", label: "editor.sounds", part: "settings.nav_look" },
	{ id: "clips", icon: "film", label: "settings.clips", part: "settings.nav_advanced" },
	{ id: "assistant", icon: "sparkle", label: "assistant.title", part: "settings.nav_advanced" },
	{ id: "hosting", icon: "cloud", label: "hosting.tab_linked", part: "settings.nav_advanced" },
	{ id: "performance", icon: "speed", label: "settings.performance", part: "settings.nav_advanced" },
	{ id: "desktop", icon: "computer", label: "desktop.widgets", part: "settings.nav_advanced" },
	{ id: "vision", icon: "eye", label: "vision.title", part: "settings.nav_advanced" },
	{ id: "updates", icon: "download", label: "updates.title", part: "settings.nav_about" },
	{ id: "suggest", icon: "send", label: "settings.suggest", part: "settings.nav_about" },
	{ id: "help", icon: "help", label: "settings.help", part: "settings.nav_about" },
] as const;
type Tab = (typeof TABS)[number]["id"];
const DECK_TABS: Tab[] = ["appearance", "standby", "sounds", "performance"];
const NO_SAVE_TABS: Tab[] = ["tutorials", "suggest", "help"];
const onServer = () => hosting.value === "server";
const shownTabs = () => TABS.filter((x) => (x.id !== "vision" || !onServer()) && (x.id !== "desktop" || desktopOptions.value) && (x.id !== "clips" || clipsHere()));
const labelOf = (s: (typeof TABS)[number]) => t(s.id === "hosting" ? hostingTab() : s.label);

// Every setting the search can land on: its tab, the id of its row and its label. Its other names live in settings.kw_<id>.
const INDEX: [tab: Tab, id: string, label: string][] = [
	["general", "language", "setup.language"],
	["general", "time-format", "setup.time_format"],
	["general", "keyboard", "setup.screen_keyboard"],
	["general", "autostart", "setup.start_dashhub_when_you_sign_in"],
	["general", "pin", "settings.pin_code"],
	["general", "setup-again", "setup.run_setup_again"],
	["general", "restore", "editor.restore_default_layout"],
	["appearance", "look", "settings.theme_look"],
	["appearance", "theme", "settings.theme_mode"],
	["appearance", "nav-side", "access.rail"],
	["appearance", "accent", "settings.screen_accent"],
	["appearance", "auto-accent", "settings.auto_accent"],
	["appearance", "custom-css", "settings.custom_css"],
	["appearance", "editor-accent", "settings.editor_accent"],
	["appearance", "photo", "settings.background_photo"],
	["appearance", "transition", "editor.page_transition"],
	["standby", "saver", "settings.saver"],
	["standby", "dim", "settings.dim_after"],
	["standby", "brightness", "editor.brightness_when_dimmed"],
	["standby", "saver-night", "settings.saver_night"],
	["standby", "saver-wake", "settings.saver_wake"],
	["standby", "wake", "editor.first_tap_only_wakes"],
	["standby", "lost", "settings.lost_group"],
	["standby", "sleep", "settings.saver_clock_shows"],
	["sounds", "sound-where", "editor.where_sounds_play"],
	["sounds", "sound-notify", "editor.sound_for_notifications"],
	["sounds", "sound-attention", "editor.sound_when_an_agent_needs_you"],
	["sounds", "sound-done", "editor.sound_when_an_agent_is_done"],
	["sounds", "sound-error", "editor.sound_when_an_agent_hits_an_error"],
	["sounds", "soundboard", "sounds.manager"],
	["devices", "screens", "settings.connect_cast"],
	["devices", "browsers", "settings.who_title"],
	["devices", "address", "access.address_to_open"],
	["companions", "android-companion", "android.pair_device"],
	["companions", "old-tablets", "android.old_title"],
	["devices", "connect", "setup.way_usb"],
	["devices", "direct", "setup.way_direct"],
	["companions", "android-debug", "android.wireless"],
	["devices", "others", "access.every_other_device_on_the_network"],
	["devices", "network", "settings.network"],
	["assistant", "assistant-provider", "assistant.provider"],
	["assistant", "assistant-may", "assistant.access_label"],
	["assistant", "assistant-dictation", "assistant.dictation"],
	["performance", "speed", "setup.check_speed"],
	["performance", "limits", "settings.api_limits"],
	["desktop", "desktop-on", "desktop.show"],
	["desktop", "desktop-accent", "desktop.accent"],
	["desktop", "desktop-grid", "desktop.grid"],
	["desktop", "desktop-speed", "desktop.performance_open"],
	["vision", "vision", "vision.title"],
	["updates", "updates", "updates.title"],
	["suggest", "suggest", "updates.suggest_label"],
	["tutorials", "tour", "tour.all_name"],
	["help", "discord", "setup.help_on_discord"],
	["help", "star", "updates.star"],
	["help", "logs", "editor.app_logs"],
	["help", "macos", "setup.mac_title"],
];

export type SettingEntry = { id: string; name: string; where: string; icon: string; text: string; tab?: Tab; plugin?: string; field?: string; off?: boolean };

export function settingEntries(mac: boolean): SettingEntry[] {
	const tabs = shownTabs();
	const rows = INDEX.filter(
		([at, id]) =>
			(id !== "macos" || mac) &&
			(at !== "desktop" || desktopOptions.value) &&
			!(onServer() && (at === "vision" || id === "android-debug" || id === "connect" || id === "old-tablets" || id === "setup-again"))
	).map(([at, id, label]): SettingEntry => {
		const tab = TABS.find((x) => x.id === at)!,
			name = t(label),
			where = labelOf(tab);
		return { id, name, where, icon: tab.icon, tab: at, text: `${name} ${where} ${t(`settings.kw_${id.replace(/-/g, "_")}`)}` };
	});
	const clips = clipsHere();
	const pages = tabs.map((x): SettingEntry => ({
		id: "",
		name: labelOf(x),
		where: t("editor.settings"),
		icon: x.icon,
		tab: x.id,
		text: `${labelOf(x)} ${t("editor.settings")} ${x.id === "clips" ? clips?.description : ""}`,
	}));
	const clipsRows = (clips?.settings ?? []).map((f): SettingEntry => ({
		id: clipsField(f.key),
		name: f.label,
		where: t("settings.clips"),
		icon: "film",
		tab: "clips",
		text: `${f.label} ${t("settings.clips")}`,
	}));
	const others = editorPlugins.value.filter((p) => p.id !== clips?.id);
	const extensions = others.flatMap((p) => [
		{
			id: `ext-${p.id}`,
			name: p.name,
			where: p.enabled ? t("editor.extensions") : `${t("editor.extensions")} · ${t("editor.off_2")}`,
			icon: p.icon,
			plugin: p.id,
			off: !p.enabled,
			text: `${p.name} ${p.id} ${p.keywords?.join(" ") ?? ""} ${p.description ?? ""}`,
		},
		...(p.settings ?? [])
			.filter((f) => f.label)
			.map((f): SettingEntry => ({
				id: `ext-${p.id}-${f.key}`,
				name: f.label,
				where: p.enabled ? p.name : `${p.name} · ${t("editor.off_2")}`,
				icon: p.icon,
				plugin: p.id,
				field: f.label,
				off: !p.enabled,
				text: `${f.label} ${p.name} ${p.id}`,
			})),
	]);
	return [...rows, ...pages, ...clipsRows, ...extensions];
}

export const settingsJump = signal<{ tab: Tab; id: string } | null>(null);

export function reopen(name: NonNullable<typeof dialog.value>) {
	dialog.value = null;
	queueMicrotask(() => (dialog.value = name));
}

// A panel may still be loading when a search lands on it, so the row is looked for until it shows up. Returns the cleanup.
export function reveal(find: () => HTMLElement | null | undefined, done?: () => void) {
	let tries = 0;
	const id = setInterval(() => {
		const el = find();
		if (!el && ++tries < 30) return;
		clearInterval(id);
		done?.();
		if (!el) return;
		const fold = el.closest("details");
		if (fold) fold.open = true;
		el.scrollIntoView({ block: "center", behavior: glide() });
		el.querySelector<HTMLElement>(
			".set-control input, .set-control select, .set-control textarea, .set-control button, .field input, .field select, .field textarea, .field button"
		)?.focus({ preventScroll: true });
		el.classList.remove("found");
		void el.offsetWidth;
		el.classList.add("found");
	}, 60);
	return () => clearInterval(id);
}

export function openSetting(e: SettingEntry) {
	if (e.tab) {
		settingsJump.value = { tab: e.tab, id: e.id };
		return reopen("settings");
	}
	try {
		localStorage.setItem(LAST_EXTENSION, e.plugin!);
	} catch {
		/* Storage may be unavailable. */
	}
	reopen("plugins");
	if (e.field) reveal(() => [...document.querySelectorAll<HTMLElement>("#ext-panel .field")].find((x) => x.querySelector(".label")?.textContent === e.field));
}

const SOUND_EVENTS = [
	["notify", "editor.sound_for_notifications"],
	["attention", "editor.sound_when_an_agent_needs_you"],
	["done", "editor.sound_when_an_agent_is_done"],
	["error", "editor.sound_when_an_agent_hits_an_error"],
] as const;

function Sounds() {
	const sounds = deck.value!.sounds ?? {};
	const choices = (actionMeta.value.get("sound.play")?.fields.find((f) => f.key === "sound")?.choices ?? [])
		.filter(([v]) => v !== "url")
		.map(([value, label]) => ({ value, label }));
	const set = (key: string, value: string) => mutate((x) => (x.sounds = { ...x.sounds, [key]: value }));
	return (
		<Group>
			<Setting id="sound-where" label={t("editor.where_sounds_play")}>
				<Fields
					fields={[{ key: "where", label: "", kind: "remote", url: "/api/admin/speakers" }]}
					values={{ where: sounds.where || "screens" }}
					onChange={(patch) => set("where", patch.where)}
				/>
			</Setting>
			{SOUND_EVENTS.map(([key, label]) => {
				const heard = sounds[key] || (key === "notify" ? "" : sounds.notify);
				return (
					<Setting key={key} id={`sound-${key}`} for={`sound-${key}`} label={t(label)}>
						<div class="row">
							<Select
								id={`sound-${key}`}
								value={sounds[key] ?? ""}
								onChange={(v) => set(key, v)}
								options={[
									...(key === "notify" ? [] : [{ value: "", label: t("editor.same_as_notifications") }]),
									{ value: key === "notify" ? "" : "none", label: t("editor.no_sound") },
									...choices,
								]}
							/>
							<button
								type="button"
								class="mini"
								title={t("editor.listen")}
								aria-label={t("editor.listen")}
								disabled={!heard || heard === "none"}
								onClick={() => void new Audio(`/sounds/${heard}.wav`).play().catch(() => {})}>
								<Icon name="play" size={16} />
							</button>
						</div>
					</Setting>
				);
			})}
		</Group>
	);
}

function Soundboard() {
	const board = plugins.value.find((p) => p.id === "soundboard" && p.enabled);
	if (!board) return null;
	return (
		<Group id="soundboard" icon="megaphone" title={board.name} hint={t("sounds.manage_hint")}>
			<QuickSettings p={board} only={["device", "monitor"]} />
			<div class="row">
				<ManageSounds />
			</div>
		</Group>
	);
}

function Tutorials() {
	const line = (id: string, icon: string, primary?: boolean) => (
		<Setting key={id} id={primary ? "tour" : undefined} label={t(`tour.${id}_name`)} hint={t(`tour.${id}_hint`)}>
			<button type="button" class={`btn${primary ? " primary" : ""}`} aria-label={`${t("tour.play")}: ${t(`tour.${id}_name`)}`} onClick={() => void openTour(id)}>
				<Icon name={icon} size={16} />
				{t("tour.play")}
			</button>
		</Setting>
	);
	return (
		<>
			<Group>{line("all", "play", true)}</Group>
			<Group icon="list" title={t("tour.chapters")}>
				{TOURS.map((x) => line(x.id, x.icon))}
			</Group>
			<Group>
				<Setting label={t("tour.docs")} hint={t("tour.docs_text")}>
					<a class="btn" href={TOURS[0].docs} target="_blank" rel="noreferrer">
						{t("tour.docs_open")}
						<Icon name="external" size={14} />
					</a>
				</Setting>
			</Group>
		</>
	);
}

function Help({ mac }: { mac: boolean }) {
	const [open, setOpen] = useState(false);
	const [content, setContent] = useState("");
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState(false);
	const refresh = async (clear = false) => {
		setBusy(true);
		setError(false);
		try {
			if (clear) await api("DELETE", "/api/admin/logs");
			setContent((await api<{ content: string }>("GET", "/api/admin/logs")).content);
		} catch {
			setError(true);
		} finally {
			setBusy(false);
		}
	};
	return (
		<>
			<Group>
				<Setting id="discord" label={t("setup.help_on_discord")} hint={t("settings.discord_hint")}>
					<a class="btn" href="https://discord.gg/M5Wr5Np6JK" target="_blank" rel="noreferrer">
						<Icon name="discord" size={16} />
						{t("settings.open_discord")}
						<Icon name="external" size={14} />
					</a>
				</Setting>
				{mac && (
					<Setting id="macos" label={t("setup.mac_title")} hint={t("setup.mac_intro")}>
						<a class="btn" href="/setup?step=macos">
							{t("setup.mac_review")}
						</a>
					</Setting>
				)}
			</Group>
			<StarProject />
			<Group>
				<Setting id="logs" label={t("editor.app_logs")} hint={t("settings.logs_hint")}>
					<button
						type="button"
						class="btn"
						aria-expanded={open}
						aria-controls="app-logs"
						onClick={() => {
							setOpen(!open);
							if (!open) void refresh();
						}}>
						<Icon name={open ? "eye-off" : "eye"} size={16} />
						{t(open ? "settings.logs_hide" : "settings.logs_show")}
					</button>
				</Setting>
				<div id="app-logs" class="logs-open" hidden={!open}>
					<div class="row">
						<button type="button" class="btn" disabled={busy} onClick={() => void refresh()}>
							<Icon name="refresh" size={16} />
							{t("editor.app_logs_refresh")}
						</button>
						<button type="button" class="btn ghost" disabled={!content} onClick={() => void navigator.clipboard.writeText(content)}>
							<Icon name="copy" size={16} />
							{t("access.copy")}
						</button>
						<button type="button" class="btn ghost" disabled={busy || !content} onClick={() => void refresh(true)}>
							<Icon name="trash" size={16} />
							{t("settings.logs_clear")}
						</button>
					</div>
					{error && (
						<p class="hint warn" role="alert">
							{t("editor.app_logs_failed")}
						</p>
					)}
					{content ? (
						<pre class="app-logs" tabIndex={0} aria-label={t("editor.app_logs")}>
							{content}
						</pre>
					) : (
						!busy &&
						!error && (
							<p class="hint" role="status">
								{t("editor.app_logs_empty")}
							</p>
						)
					)}
				</div>
			</Group>
		</>
	);
}

function SettingsBody() {
	const [jump] = useState(() => {
		const j = settingsJump.peek();
		settingsJump.value = null;
		return j;
	});
	const [tab, setTab] = useState<Tab>(jump?.tab ?? "general");
	const [mac, setMac] = useState(false);
	const [query, setQuery] = useState("");
	const [active, setActive] = useState(0);
	const [target, setTarget] = useState<string | null>(jump?.id || null);
	const searching = query.trim() !== "";
	const [live, refreshAccess] = useAccess(3000, tab === "devices" || searching);
	useEffect(() => {
		void api<{ macos: boolean }>("GET", "/api/admin/macos/permissions").then(
			(v) => setMac(v.macos),
			() => {}
		);
	}, []);
	useEffect(
		() =>
			target
				? reveal(
						() => document.getElementById(`set-${target}`),
						() => setTarget(null)
					)
				: undefined,
		[target]
	);

	const found = useMemo(() => {
		if (!searching) return [];
		const casts = new Set(live.casts ?? []);
		const ips = new Set([...(live.clients ?? []).map((c) => c.ip), ...live.refused, ...casts]);
		const devices = [...ips].map((ip): SettingEntry => {
			const name = deviceLabel(ip, live.names?.[ip]);
			return { tab: "devices", id: `${casts.has(ip) ? "cast" : "device"}-${ip}`, name, icon: "devices", where: t("settings.devices"), text: name };
		});
		return rank(query, [...settingEntries(mac), ...devices]).slice(0, 8);
	}, [query, mac, live, searching, editorPlugins.value]);
	const go = (r: SettingEntry) => {
		setQuery("");
		if (!r.tab) return openSetting(r);
		setTab(r.tab);
		setTarget(r.id || null);
	};
	const current = TABS.find((x) => x.id === tab)!;
	const tabs = shownTabs();
	const clips = clipsHere();
	const sv = onServer() ? "_server" : "";
	const at = tabs.findIndex((x) => x.id === tab);
	const opens = (i: number) => tabs[i].part !== tabs[i - 1]?.part;

	return (
		<div class={`ext settings${tab === "vision" && !searching ? " vision-settings" : ""}`}>
			<div class="settings-side">
				<label class="settings-search">
					<Icon name="search" size={16} />
					<input
						type="search"
						value={query}
						placeholder={t("settings.search")}
						aria-label={t("settings.search")}
						aria-controls="settings-panel"
						onInput={(e) => {
							setQuery(e.currentTarget.value);
							setActive(0);
						}}
						onKeyDown={(e) => {
							if (e.key === "ArrowDown") {
								e.preventDefault();
								setActive(Math.min(active + 1, found.length - 1));
							} else if (e.key === "ArrowUp") {
								e.preventDefault();
								setActive(Math.max(active - 1, 0));
							} else if (e.key === "Enter" && found[active]) go(found[active]);
							else if (e.key === "Escape" && query) {
								e.preventDefault();
								setQuery("");
							}
						}}
					/>
				</label>
				<ul
					class={`ext-list${searching ? " quiet" : ""}`}
					role="tablist"
					aria-label={t("editor.settings")}
					style={{ "--at": at, "--parts": tabs.filter((_, i) => i <= at && opens(i)).length }}>
					{tabs.map((s, i) => (
						<li key={s.id} role="presentation">
							{opens(i) && (
								<span class="settings-part" aria-hidden="true">
									{t(s.part)}
								</span>
							)}
							<button
								type="button"
								role="tab"
								aria-selected={tab === s.id}
								aria-controls="settings-panel"
								class={`ext-row${tab === s.id ? " on" : ""}`}
								onClick={() => {
									setTab(s.id);
									setQuery("");
								}}>
								<Icon name={s.icon} size={18} />
								<span class="ext-name">{labelOf(s)}</span>
								{s.id === "clips" && clips?.enabled && clips.status_level && clips.status_level !== "ok" && (
									<span class={`st-dot st-${clips.status_level}`} role="img" aria-label={clips.status ?? ""} />
								)}
							</button>
						</li>
					))}
				</ul>
			</div>
			<div class="ext-detail" id="settings-panel" role="tabpanel" key={searching ? "search" : tab}>
				{searching ? (
					<>
						<header class="settings-head">
							<h3>{t("settings.results")}</h3>
							<p role="status">{found.length ? t("settings.results_hint") : t("settings.no_result")}</p>
						</header>
						<ul class="settings-found">
							{found.map((r, i) => (
								<li key={`${r.tab ?? ""}${r.id}`}>
									<button type="button" class={i === active ? "active" : ""} onPointerMove={() => i !== active && setActive(i)} onClick={() => go(r)}>
										<Icon name={r.icon} size={18} />
										<span class="settings-found-name">{r.name}</span>
										<span class="settings-found-where">{r.where}</span>
										<Icon name="chevron-right" size={16} />
									</button>
								</li>
							))}
						</ul>
						{!found.length && (
							<a class="btn" href="https://discord.gg/M5Wr5Np6JK" target="_blank" rel="noreferrer">
								<Icon name="discord" size={16} />
								{t("setup.help_on_discord")}
							</a>
						)}
					</>
				) : (
					<>
						<header class="settings-head">
							<h3>
								{labelOf(current)}
								{tab === "clips" && <span class="tag ext-experimental">{t("editor.experimental")}</span>}
							</h3>
							<p>
								{t(
									tab === "companions"
										? `android.about${sv}`
										: tab === "hosting"
											? sv
												? "hosting.about_server"
												: "hosting.about_linked"
											: tab === "performance"
												? `settings.about_performance${sv}`
												: `settings.about_${tab}`
								)}
							</p>
							{editingServer && linkInfo.value && !NO_SAVE_TABS.includes(tab) && (
								<p class="hint">{DECK_TABS.includes(tab) ? t("settings.saved_on_server", { server: linkInfo.value.server }) : t("settings.saved_on_this_pc")}</p>
							)}
						</header>
						{tab === "general" ? (
							<General onTutorials={() => setTab("tutorials")} />
						) : tab === "appearance" ? (
							<Appearance />
						) : tab === "standby" ? (
							<StandbySettings />
						) : tab === "sounds" ? (
							<>
								<Sounds />
								<Soundboard />
							</>
						) : tab === "devices" ? (
							<Devices live={live} refresh={refreshAccess} go={setTab} />
						) : tab === "companions" ? (
							<CompanionApps />
						) : tab === "clips" ? (
							<ClipsSettings at={target} />
						) : tab === "assistant" ? (
							<AssistantSettings />
						) : tab === "hosting" ? (
							<Hosting onScreens={(to) => setTab(to ?? "devices")} />
						) : tab === "performance" ? (
							<Performance />
						) : tab === "desktop" ? (
							<DesktopSettings />
						) : tab === "vision" ? (
							<Vision />
						) : tab === "updates" ? (
							<>
								<OldEngine />
								<Updates />
							</>
						) : tab === "tutorials" ? (
							<Tutorials />
						) : tab === "suggest" ? (
							<Group id="suggest">
								<Suggest />
							</Group>
						) : (
							<Help mac={mac} />
						)}
					</>
				)}
			</div>
		</div>
	);
}

export function Settings({ onClose }: { onClose: () => void }) {
	return (
		<Modal title={t("editor.settings")} wide onClose={onClose}>
			<SettingsBody />
		</Modal>
	);
}
