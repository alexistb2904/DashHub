import { useEffect, useState } from "preact/hooks";
import { accentOf, appearance, systemAccent } from "../../core/appearance";
import { t, clockTime } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { asLook, LOOK_BYTES, type Theme } from "../../core/theme";
import { deck, state, type Idle, type Saver } from "../../core/store";
import { OVERLAYS, SAVERS } from "../../hub/idle";
import { SLEEP_SHOWS, SleepFace, sleepShows } from "../../hub/SleepFace";
import { SaverFace } from "../../hub/Saver";
import { Fields } from "../fields/Fields";
import { PhotoField } from "../fields/PhotoField";
import { TimeSelect } from "../fields/time";
import { mutate } from "../model";
import { AccentPicker, Group, Select, Setting, Switch, Track } from "../ui";
import { CssField } from "../code/Code";
import { NavField, putNav } from "../themes/NavField";
import { LookSettings } from "../themes/Themes";
import { editorAccent, setEditorAccent } from "../../core/server";
import { PHOTO_DIM } from "../../widgets/definitions";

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

export function Appearance() {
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
						options={SAVERS.map((v) => ({ value: v, label: t(`settings.saver_${v}`), icon: SAVER_ICONS[v] }))}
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
							options={[{ value: "", label: t("settings.saver_night_same") }, ...SAVERS.map((v) => ({ value: v, label: t(`settings.saver_${v}`), icon: SAVER_ICONS[v] }))]}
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

const MODES = ["dark", "light", "auto"] as const;

export function ThemeField({ theme, set }: { theme: Theme; set: (next: Theme) => void }) {
	const shown = !theme.mode ? "dark" : theme.mode === "light" ? "light" : "auto";
	const pick = (m: (typeof MODES)[number]) => {
		const { mode: _, ...rest } = theme;
		set(m === "dark" ? rest : { ...rest, mode: m === "auto" ? "hours" : m });
	};
	return (
		<>
			<div class="modes" role="radiogroup" aria-label={t("editor.theme")}>
				{MODES.map((m) => (
					<button type="button" key={m} role="radio" aria-checked={shown === m} class={`mode${shown === m ? " on" : ""}`} onClick={() => pick(m)}>
						<span class={`mode-view ${m}`} aria-hidden="true">
							<i />
							<i />
							<i />
							<i />
							<i />
						</span>
						<span class="mode-name">
							{t(`editor.theme_${m}`)}
							{shown === m && <Icon name="check" size={16} />}
						</span>
					</button>
				))}
			</div>
			{shown === "auto" && (
				<>
					<div class="segmented" role="radiogroup" aria-label={t("editor.theme_auto")}>
						{(["hours", "sun", "system"] as const).map((by) => (
							<button
								type="button"
								key={by}
								role="radio"
								aria-checked={theme.mode === by}
								class={theme.mode === by ? "on" : ""}
								onClick={() => set({ ...theme, mode: by })}>
								<Icon name={{ hours: "timer", sun: "sun", system: "monitor" }[by]} size={16} />
								{t(`editor.theme_by_${by}`)}
							</button>
						))}
					</div>
					{theme.mode === "hours" ? (
						<div class="row mode-hours">
							<label for="light-from">{t("editor.theme_light_from")}</label>
							<TimeSelect id="light-from" label={t("editor.theme_light_from")} value={theme.from ?? "09:00"} onChange={(from) => set({ ...theme, from })} />
							<label for="light-to">{t("editor.theme_light_to")}</label>
							<TimeSelect id="light-to" label={t("editor.theme_light_to")} value={theme.to ?? "18:00"} onChange={(to) => set({ ...theme, to })} />
						</div>
					) : (
						theme.mode === "sun" && <span class="hint">{t("editor.theme_sun_hint", { from: clockTime(theme.from ?? "09:00"), to: clockTime(theme.to ?? "18:00") })}</span>
					)}
				</>
			)}
		</>
	);
}
