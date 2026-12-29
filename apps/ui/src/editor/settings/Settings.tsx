import { signal } from "@preact/signals";
import { useEffect, useMemo, useState } from "preact/hooks";
import { accentOf, appearance, systemAccent } from "../../core/appearance";
import { OldEngine } from "../../core/engine";
import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { asLook, LOOK_BYTES, type Theme } from "../../core/theme";
import { actionMeta, api, deck, desktopOptions, editingServer, hosting, linkInfo, plugins, state, type Idle, type Saver, type Side } from "../../core/store";
import { OVERLAYS, SAVERS } from "../../hub/idle";
import { SLEEP_SHOWS, SleepFace, sleepShows } from "../../hub/SleepFace";
import { SaverFace, saverLabel } from "../../hub/Saver";
import { useAccess } from "../screens/Access";
import { ApiLimits } from "../automations/Apis";
import { AssistantSettings } from "../assistant/AssistantSettings";
import { CheckSpeed, Devices, General } from "../screens/Connection";
import { CompanionApps } from "../screens/CompanionApps";
import { DesktopSettings } from "../Desktop";
import { Hosting, hostingTab } from "../hosting/Hosting";
import { LAST_EXTENSION, ManageSounds, QuickSettings } from "../extensions/Extensions";
import { editorPlugins } from "../catalog";
import { Fields } from "../fields/Fields";
import { PhotoField } from "../fields/PhotoField";
import { TimeSelect } from "../fields/time";
import { dialog, mutate, openTour } from "../model";
import { rank } from "../search";
import { AccentPicker, Group, Modal, Select, Setting, Switch, ThemeField, Track } from "../ui";
import { Updates } from "./Updates";
import { Vision } from "../vision/Vision";
import { CssField } from "../code/Code";
import { NavField, putNav } from "../themes/NavField";
import { LookSettings } from "../themes/Themes";
import { TOURS } from "../help/tours";
import { StarProject, Suggest } from "../help/WhatsNew";
import { deviceLabel, editorAccent, setEditorAccent } from "../../core/server";
import { PHOTO_DIM } from "../../widgets/definitions";

const TABS = [
	{ id: "general", icon: "settings", label: "editor.general", part: "settings.nav_start" },
	{ id: "tutorials", icon: "play", label: "tour.title", part: "settings.nav_start" },
	{ id: "devices", icon: "devices", label: "settings.devices", part: "settings.nav_start" },
	{ id: "companions", icon: "smartphone", label: "android.apps_title", part: "settings.nav_start" },
	{ id: "appearance", icon: "palette", label: "editor.appearance", part: "settings.nav_look" },
	{ id: "sounds", icon: "volume", label: "editor.sounds", part: "settings.nav_look" },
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
const DECK_TABS: Tab[] = ["appearance", "sounds", "performance"];
const NO_SAVE_TABS: Tab[] = ["tutorials", "suggest", "help"];
const onServer = () => hosting.value === "server";
const shownTabs = () => TABS.filter((x) => (x.id !== "vision" || !onServer()) && (x.id !== "desktop" || desktopOptions.value));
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
	["appearance", "saver", "settings.saver"],
	["appearance", "dim", "settings.dim_after"],
	["appearance", "brightness", "editor.brightness_when_dimmed"],
	["appearance", "saver-night", "settings.saver_night"],
	["appearance", "saver-wake", "settings.saver_wake"],
	["appearance", "wake", "editor.first_tap_only_wakes"],
	["appearance", "sleep", "editor.sleep_screen_shows"],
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
	const rows = INDEX.filter(([at, id]) => (id !== "macos" || mac) && (at !== "desktop" || desktopOptions.value) && !(onServer() && (at === "vision" || id === "android-debug" || id === "connect" || id === "old-tablets" || id === "setup-again"))).map(
		([at, id, label]): SettingEntry => {
			const tab = TABS.find((x) => x.id === at)!,
				name = t(label),
				where = labelOf(tab);
			return { id, name, where, icon: tab.icon, tab: at, text: `${name} ${where} ${t(`settings.kw_${id.replace(/-/g, "_")}`)}` };
		}
	);
	const pages = tabs.map((x): SettingEntry => ({
		id: "",
		name: labelOf(x),
		where: t("editor.settings"),
		icon: x.icon,
		tab: x.id,
		text: `${labelOf(x)} ${t("editor.settings")}`,
	}));
	const extensions = editorPlugins.value.flatMap((p) => [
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
	return [...rows, ...pages, ...extensions];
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
		el.scrollIntoView({ block: "center", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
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

const SLEEP_LABELS: Record<string, string> = { date: "editor.sleep_show_date", weather: "editor.sleep_show_weather", hours: "editor.sleep_show_hours" };

const systemLabel = () => t("settings.accent_system", { os: appearance.value?.os ?? "Windows" });

export function ScreenAccent({ value, onChange }: { value: string; onChange: (c: string) => void }) {
	const autos = systemAccent.value || value === "system" ? [{ value: "system", color: accentOf({ accent: "system" })!, label: systemLabel(), icon: "computer" }] : [];
	return <AccentPicker value={value} autos={autos} onChange={onChange} />;
}

export function EditorAccent({ theme }: { theme: Theme }) {
	const themed = asLook(theme.look)?.editor;
	const os = systemAccent.value;
	const value = editorAccent.value === "os" && !(themed && os) ? "system" : editorAccent.value;
	const autos = [
		...(themed ? [{ value: "system", color: themed, label: t("settings.accent_same_as_theme"), icon: "palette" }] : []),
		...(os ? [{ value: themed ? "os" : "system", color: os, label: systemLabel(), icon: "computer" }] : []),
		...(!themed && !os ? [{ value: "system", color: accentOf(theme)!, label: t("settings.accent_same_as_screens"), icon: "tv" }] : []),
	];
	return <AccentPicker value={value} autos={autos} onChange={setEditorAccent} />;
}

// The owner's own CSS: kept to the screens, never the editor, so a broken rule can always be turned off from here.
function CustomCss() {
	const th = deck.value!.theme;
	const [text, setText] = useState(th.css ?? "");
	useEffect(() => {
		const id = setTimeout(() => {
			if (text === (deck.value!.theme.css ?? "")) return;
			mutate((x) => {
				if (text.trim()) x.theme.css = text.slice(0, LOOK_BYTES);
				else delete x.theme.css;
			});
		}, 600);
		return () => clearTimeout(id);
	}, [text]);
	return (
		<Setting id="custom-css" stack label={t("settings.custom_css")} hint={t("settings.custom_css_hint")}>
			<CssField id="custom-css" label={t("settings.custom_css")} value={text} set={(v) => setText(v.slice(0, LOOK_BYTES))} />
			<div class="look-css-bar">
				<span class="look-css-switch">
					<Switch
						checked={!th.cssOff}
						label={t("settings.custom_css_use")}
						onChange={(v) =>
							mutate((x) => {
								if (v) delete x.theme.cssOff;
								else x.theme.cssOff = true;
							})
						}
					/>
					<span aria-hidden="true">{t("settings.custom_css_use")}</span>
				</span>
				<span class="hint">{t("settings.custom_css_safe")}</span>
			</div>
		</Setting>
	);
}

const SAVER_ICONS: Record<Saver, string> = { dim: "moon", clock: "clock", photos: "image", page: "grid", black: "eye-off" };
const setIdle = (change: (idle: Idle) => void) => mutate((x) => change(x.idle));

function Appearance() {
	const d = deck.value!;
	const shows = sleepShows();
	const weather = state.value.weather;
	const mode = d.idle.mode ?? "dim";
	const night = d.idle.night?.mode;
	const overlays = d.idle.overlays ?? [];
	const uses = (m: Saver) => mode === m || night === m;
	return (
		<>
			<Group icon="palette" title={t("settings.look")}>
				<Setting id="look" stack label={t("settings.theme_look")} hint={t("settings.theme_builtin_hint")}>
					<LookSettings />
				</Setting>
				<Setting id="theme" stack label={t("settings.theme_mode")} hint={t("settings.theme_mode_hint")}>
					<ThemeField theme={d.theme} set={(next) => mutate((x) => (x.theme = next))} />
				</Setting>
				<Setting id="accent" label={t("settings.screen_accent")} hint={t("settings.accent_hint")}>
					<ScreenAccent value={d.theme.accent} onChange={(c) => mutate((x) => (x.theme.accent = c))} />
				</Setting>
				<Setting id="auto-accent" label={t("settings.auto_accent")} hint={t("settings.auto_accent_hint")}>
					<Select
						label={t("settings.auto_accent")}
						value={d.theme.auto ?? ""}
						options={[
							{ value: "", label: t("settings.auto_accent_off") },
							{ value: "photo", label: t("settings.auto_accent_photo"), icon: "image" },
							{ value: "music", label: t("settings.auto_accent_music"), icon: "music" },
						]}
						onChange={(v) =>
							mutate((x) => {
								if (v === "photo" || v === "music") x.theme.auto = v;
								else delete x.theme.auto;
							})
						}
					/>
				</Setting>
				<Setting id="editor-accent" label={t("settings.editor_accent")} hint={t("settings.editor_accent_hint")}>
					<EditorAccent theme={d.theme} />
				</Setting>
				<Setting id="photo" for="theme-photo" label={t("settings.background_photo")} hint={t("settings.background_photo_hint")}>
					<PhotoField
						id="theme-photo"
						value={d.theme.image ?? ""}
						set={(name) =>
							mutate((x) => {
								if (name) x.theme.image = name;
								else delete x.theme.image;
							})
						}
					/>
				</Setting>
				{d.theme.image && (
					<Setting id="photo-dim" label={t("settings.photo_dim_n", { n: Math.round((d.theme.dim ?? 0.3) * 100) })}>
						<Track
							label={t("editor.photo_dim")}
							value={d.theme.dim ?? 0.3}
							min={0}
							max={0.8}
							step={0.05}
							onChange={(v) => mutate((x) => (x.theme.dim = Math.round(v * 20) / 20))}
						/>
					</Setting>
				)}
				<Setting id="transition" label={t("editor.page_transition")} info={t("editor.page_transition_hint")}>
					<Select
						label={t("editor.page_transition")}
						value={d.transition ?? "normal"}
						options={(["normal", "fast", "none"] as const).map((v) => ({ value: v, label: t(`editor.page_transition_${v}`) }))}
						onChange={(v) =>
							mutate((x) => {
								if (v === "fast" || v === "none") x.transition = v;
								else delete x.transition;
							})
						}
					/>
				</Setting>
			</Group>
			<Group icon="menu" title={t("access.rail")}>
				<Setting id="nav-side" stack label={t("settings.nav_all")} hint={t("settings.nav_side_hint")}>
					<NavField value={d.theme} under={[asLook(d.theme.look)]} look={asLook(d.theme.look)} auto reset={t("settings.nav_reset")} onChange={(patch) => mutate((x) => putNav(x.theme, patch))} />
				</Setting>
			</Group>
			<Group icon="moon" title={t("settings.standby")}>
				<Setting id="saver" label={t("settings.saver")} hint={t("settings.saver_hint")}>
					<Select
						label={t("settings.saver")}
						value={mode}
						options={SAVERS.map((v) => ({ value: v, label: saverLabel(v), icon: SAVER_ICONS[v] }))}
						onChange={(v) =>
							setIdle((x) => {
								if (v === "dim") delete x.mode;
								else x.mode = v as Saver;
							})
						}
					/>
				</Setting>
				<Setting id="dim" for="idle-s" label={t(mode === "dim" ? "settings.dim_after" : "settings.saver_after")} hint={t("settings.dim_after_hint")}>
					<div class="row">
						<input
							id="idle-s"
							type="number"
							min={0}
							value={d.idle.seconds}
							onInput={(e) => mutate((x) => (x.idle.seconds = Math.max(0, Number(e.currentTarget.value) || 0)))}
						/>
						<span class="api-unit">{t("editor.api_unit_s")}</span>
					</div>
				</Setting>
				{(mode === "dim" || night === "dim") && (
					<Setting id="brightness" label={t("editor.brightness_when_dimmed_n", { n: Math.round(d.idle.level * 100) })}>
						<Track
							label={t("editor.brightness_when_dimmed")}
							value={d.idle.level}
							min={0}
							max={0.8}
							step={0.05}
							onChange={(v) => mutate((x) => (x.idle.level = Math.round(v * 20) / 20))}
						/>
					</Setting>
				)}
				{uses("clock") && (
					<>
						<Setting id="saver-bg" label={t("settings.saver_background")} hint={t("settings.saver_background_hint")}>
							<Fields
								fields={[
									{ key: "bg", label: t("editor.background_color"), kind: "bgcolor" },
									{ key: "bg2", label: t("settings.saver_gradient"), kind: "bgcolor", when: "bg" },
								]}
								values={{ bg: d.idle.bg ?? "", bg2: d.idle.bg2 ?? "" }}
								onChange={(patch) => setIdle((x) => Object.entries(patch).forEach(([k, v]) => (v ? ((x as any)[k] = v) : delete (x as any)[k])))}
							/>
						</Setting>
						<Setting id="saver-photo" for="saver-photo-pick" label={t("settings.saver_photo")} hint={t("settings.saver_photo_hint")}>
							<PhotoField
								id="saver-photo-pick"
								value={d.idle.image ?? ""}
								set={(name) =>
									setIdle((x) => {
										if (name) x.image = name;
										else delete x.image;
									})
								}
							/>
						</Setting>
						{d.idle.image && (
							<Setting id="saver-photo-dim" label={t("settings.photo_dim_n", { n: Math.round((d.idle.dim ?? PHOTO_DIM) * 100) })}>
								<Track
									label={t("editor.photo_dim")}
									value={d.idle.dim ?? PHOTO_DIM}
									min={0}
									max={0.8}
									step={0.05}
									onChange={(v) => setIdle((x) => (x.dim = Math.round(v * 20) / 20))}
								/>
							</Setting>
						)}
					</>
				)}
				{uses("photos") && (
					<>
						<Setting
							id="saver-photos"
							stack
							label={t("settings.saver_photos_pick")}
							hint={t(d.idle.photos?.length ? "settings.saver_photos_hint" : "settings.saver_photos_empty")}>
							<Fields
								fields={[{ key: "photos", label: t("settings.saver_photos_pick"), kind: "images" }]}
								values={{ photos: d.idle.photos ?? [] }}
								onChange={(patch) =>
									setIdle((x) => {
										if (patch.photos?.length) x.photos = patch.photos;
										else delete x.photos;
									})
								}
							/>
						</Setting>
						<Setting id="saver-every" for="saver-every-s" label={t("settings.saver_every")}>
							<div class="row">
								<input
									id="saver-every-s"
									type="number"
									min={3}
									value={d.idle.every ?? 10}
									onInput={(e) => setIdle((x) => (x.every = Math.max(3, Number(e.currentTarget.value) || 10)))}
								/>
								<span class="api-unit">{t("editor.api_unit_s")}</span>
							</div>
						</Setting>
						<Setting id="saver-shuffle" label={t("settings.saver_shuffle")}>
							<Switch
								checked={Boolean(d.idle.shuffle)}
								label={t("settings.saver_shuffle")}
								onChange={(on) =>
									setIdle((x) => {
										if (on) x.shuffle = true;
										else delete x.shuffle;
									})
								}
							/>
						</Setting>
					</>
				)}
				{uses("page") && (
					<Setting id="saver-page" label={t("settings.saver_page_pick")} hint={t("settings.saver_page_hint")}>
						<Select
							label={t("settings.saver_page_pick")}
							value={d.idle.page ?? ""}
							placeholder={t("editor.choose_a_page")}
							options={d.pages.filter((p) => !p.target).map((p) => ({ value: p.id, label: p.name, icon: p.icon }))}
							onChange={(v) => setIdle((x) => (x.page = v))}
						/>
					</Setting>
				)}
				{(mode !== "dim" || (night && night !== "dim")) && (
					<Setting id="saver-overlays" label={t("settings.saver_overlays")} hint={t("settings.saver_overlays_hint")}>
						<span class="chips">
							{OVERLAYS.map((key) => {
								const on = overlays.includes(key);
								return (
									<button
										type="button"
										key={key}
										class={`chip${on ? " on" : ""}`}
										aria-pressed={on}
										onClick={() => setIdle((x) => (x.overlays = OVERLAYS.filter((k) => (k === key ? !on : overlays.includes(k)))))}>
										{t(`settings.overlay_${key}`)}
									</button>
								);
							})}
						</span>
					</Setting>
				)}
				{mode !== "dim" && mode !== "page" && (
					<Setting id="saver-preview" label={t("settings.saver_preview")}>
						<div class="sleep-preview" aria-hidden="true" inert>
							<SaverFace idle={d.idle} mode={mode} preview />
						</div>
					</Setting>
				)}
				<Setting id="saver-night" label={t("settings.saver_night")} hint={t("settings.saver_night_hint")}>
					<div class="row saver-night">
						<Select
							label={t("settings.saver_night")}
							value={night ?? ""}
							options={[{ value: "", label: t("settings.saver_night_same") }, ...SAVERS.map((v) => ({ value: v, label: saverLabel(v), icon: SAVER_ICONS[v] }))]}
							onChange={(v) =>
								setIdle((x) => {
									if (v) x.night = { from: "23:00", to: "07:00", ...x.night, mode: v as Saver };
									else delete x.night;
								})
							}
						/>
						{d.idle.night && (
							<>
								<label for="saver-from">{t("editor.theme_light_from")}</label>
								<TimeSelect id="saver-from" label={t("editor.theme_light_from")} value={d.idle.night.from} onChange={(from) => setIdle((x) => (x.night!.from = from))} />
								<label for="saver-to">{t("editor.theme_light_to")}</label>
								<TimeSelect id="saver-to" label={t("editor.theme_light_to")} value={d.idle.night.to} onChange={(to) => setIdle((x) => (x.night!.to = to))} />
							</>
						)}
					</div>
				</Setting>
				<Setting id="saver-wake" label={t("settings.saver_wake")}>
					<Select
						label={t("settings.saver_wake")}
						value={d.idle.wake ?? ""}
						options={[
							{ value: "", label: t("settings.saver_wake_back") },
							{ value: "home", label: t("settings.saver_wake_home") },
						]}
						onChange={(v) =>
							setIdle((x) => {
								if (v === "home") x.wake = "home";
								else delete x.wake;
							})
						}
					/>
				</Setting>
				<Setting id="wake" label={t("editor.first_tap_only_wakes")} hint={t("settings.wake_hint")}>
					<Switch checked={Boolean(d.idle.wake_only)} label={t("editor.first_tap_only_wakes")} onChange={(on) => mutate((x) => (x.idle.wake_only = on))} />
				</Setting>
				<Setting
					id="sleep"
					label={t(uses("clock") ? "settings.saver_clock_shows" : "editor.sleep_screen_shows")}
					hint={t(!weather ? "editor.sleep_screen_needs_weather" : uses("clock") ? "settings.saver_clock_shows_hint" : "editor.sleep_screen_hint")}>
					<span class="chips">
						{SLEEP_SHOWS.map((key) => {
							const on = shows.includes(key);
							return (
								<button
									type="button"
									key={key}
									class={`chip${on ? " on" : ""}`}
									aria-pressed={on}
									onClick={() => mutate((x) => (x.idle.sleep = SLEEP_SHOWS.filter((k) => (k === key ? !on : shows.includes(k)))))}>
									{t(SLEEP_LABELS[key])}
								</button>
							);
						})}
					</span>
					{!uses("clock") && (
						<div class="sleep-preview" aria-hidden="true" inert>
							<SleepFace shows={shows} weather={weather && { ...weather, hours: weather.hours?.slice(1, 6) }} />
						</div>
					)}
				</Setting>
			</Group>
			<details class="advanced look-advanced" open={!!d.theme.css || undefined}>
				<summary>
					{t("settings.theme_advanced")}
					<Icon name="chevron-down" size={14} />
				</summary>
				<CustomCss />
			</details>
		</>
	);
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

function Performance() {
	return (
		<>
			<Group>
				<CheckSpeed />
			</Group>
			<Group id="limits" icon="shield" title={t("settings.api_limits")} hint={t("editor.api_limits_hint")}>
				<ApiLimits />
			</Group>
		</>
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
			<Group icon="list" title={t("tour.chapters")}>{TOURS.map((x) => line(x.id, x.icon))}</Group>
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
				<ul class={`ext-list${searching ? " quiet" : ""}`} role="tablist" aria-label={t("editor.settings")} style={{ "--at": at, "--parts": tabs.filter((_, i) => i <= at && opens(i)).length }}>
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
							<h3>{labelOf(current)}</h3>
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
						) : tab === "sounds" ? (
							<>
								<Sounds />
								<Soundboard />
							</>
						) : tab === "devices" ? (
							<Devices live={live} refresh={refreshAccess} go={setTab} />
						) : tab === "companions" ? (
							<CompanionApps />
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
