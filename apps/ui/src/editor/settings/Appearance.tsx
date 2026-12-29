import { useEffect, useState } from "preact/hooks";
import { accentOf, appearance, systemAccent } from "../../core/appearance";
import { t, clockTime } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { asLook, LOOK_BYTES, type Theme } from "../../core/theme";
import { deck } from "../../core/store";
import { Fields } from "../fields/Fields";
import { PhotoField } from "../fields/PhotoField";
import { TimeSelect } from "../fields/time";
import { mutate } from "../model";
import { AccentPicker, Group, RadioBar, Select, Setting, Switch, Track } from "../ui";
import { CssField } from "../code/Code";
import { NavField, putNav } from "../themes/NavField";
import { LookSettings } from "../themes/Themes";
import { editorAccent, setEditorAccent } from "../../core/server";
import { PHOTO_DIM } from "../../widgets/definitions";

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

export function Appearance() {
	const d = deck.value!;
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
					<NavField
						value={d.theme}
						under={[asLook(d.theme.look)]}
						look={asLook(d.theme.look)}
						auto
						reset={t("settings.nav_reset")}
						onChange={(patch) => mutate((x) => putNav(x.theme, patch))}
					/>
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
					<RadioBar
						label={t("editor.theme_auto")}
						value={theme.mode}
						options={(["hours", "sun", "system"] as const).map((by) => ({
							value: by,
							label: t(`editor.theme_by_${by}`),
							icon: { hours: "timer", sun: "sun", system: "monitor" }[by],
						}))}
						onChange={(mode) => set({ ...theme, mode })}
					/>
					{theme.mode === "hours" ? (
						<div class="row mode-hours">
							<label for="light-from">{t("editor.theme_light_from")}</label>
							<TimeSelect id="light-from" label={t("editor.theme_light_from")} value={theme.from ?? "09:00"} onChange={(from) => set({ ...theme, from })} />
							<label for="light-to">{t("editor.theme_light_to")}</label>
							<TimeSelect id="light-to" label={t("editor.theme_light_to")} value={theme.to ?? "18:00"} onChange={(to) => set({ ...theme, to })} />
						</div>
					) : (
						theme.mode === "sun" && (
							<span class="hint">{t("editor.theme_sun_hint", { from: clockTime(theme.from ?? "09:00"), to: clockTime(theme.to ?? "18:00") })}</span>
						)
					)}
				</>
			)}
		</>
	);
}
