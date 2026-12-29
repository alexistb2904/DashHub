import { signal } from "@preact/signals";
import { useId, useRef, useState } from "preact/hooks";
import { accentOf, day, DEFAULT_ACCENT } from "../../core/appearance";
import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { deck } from "../../core/store";
import { contrast, deskOf, legible, FONTS, type Look, type Palette } from "../../core/theme";
import { NavField, putNav } from "./NavField";
import { LookThumb } from "./Themes";
import { applyLook, BASE, currentLook, draft, editingLook, exportLook, fontAsk, keepImported, lookAsk, lookName, savedLooks, tuneLook, updateLook } from "./themeState";
import { editorColor } from "../../core/server";
import { systemFonts, uploadFont, useFont } from "../model";
import { CssField } from "../code/Code";
import { ColorPop, Modal, Select, Switch, Track } from "../ui";

function FontAsk() {
	const asking = fontAsk.value;
	if (!asking) return null;
	const close = (e: Event) => (e.currentTarget as HTMLElement).closest("dialog")?.close();
	return (
		<Modal
			class="look-font-ask"
			title={t("settings.theme_font_missing_title")}
			onClose={() => (fontAsk.value = null)}
			footer={
				<>
					<button type="button" class="btn" onClick={close}>
						{t("setup.cancel")}
					</button>
					<button
						type="button"
						class="btn primary"
						onClick={(e) => {
							keepImported(asking.look, asking.apply);
							close(e);
						}}>
						{t("hub.continue")}
					</button>
				</>
			}>
			<p class="look-font-ask-text">{t("settings.theme_font_missing_text", { name: asking.missing })}</p>
		</Modal>
	);
}

export function LookAsk() {
	const ask = lookAsk.value;
	if (!ask) return null;
	const { look, about, answers } = ask;
	const pick = (e: Event, answer: "theirs" | "mine") => {
		const box = (e.currentTarget as HTMLElement).closest("dialog");
		applyLook(look, { ...answers, [about]: answer });
		if (lookAsk.value === ask) box?.close();
	};
	return (
		<Modal
			key={about}
			class="look-font-ask"
			title={t(`settings.theme_${about}_ask_title`)}
			onClose={() => (lookAsk.value = null)}
			footer={
				<>
					<button type="button" class="btn" onClick={(e) => pick(e, "mine")}>
						{t(`settings.theme_${about}_keep`)}
					</button>
					<button type="button" class="btn primary" onClick={(e) => pick(e, "theirs")}>
						{t(`settings.theme_${about}_replace`)}
					</button>
				</>
			}>
			<p class="look-font-ask-text">{t(`settings.theme_${about}_ask_text`, { name: lookName(look) })}</p>
		</Modal>
	);
}

const pcFonts = signal<string[] | null>(null);
let fontsAsked = false;
function loadFonts() {
	if (fontsAsked) return;
	fontsAsked = true;
	systemFonts().then((list) => (pcFonts.value = list));
}

// A preset is a font stack every screen has. A font of the PC, or an uploaded file, is copied so the screens can load it.
function FontField({ look, set }: { look: Look; set: (patch: Partial<Look>) => void }) {
	loadFonts();
	const picker = useRef<HTMLInputElement>(null);
	const [error, setError] = useState("");
	const [busy, setBusy] = useState(false);
	const take = async (ask: Promise<{ name: string; family: string } | { error: string }>, name: string) => {
		setBusy(true);
		const got = await ask;
		setBusy(false);
		if ("error" in got) return setError(t(got.error, { name }));
		setError("");
		set({ font: got.family, fontFile: got.name, fontName: got.family });
	};
	const value = look.fontFile ? (look.fontName ?? look.font ?? "") : (look.font ?? "sans");
	const own = !Object.hasOwn(FONTS, value) && !pcFonts.value?.includes(value);
	const options = [
		...Object.keys(FONTS).map((f) => ({ value: f, label: t(`settings.theme_font_${f}`), group: t("settings.theme_font_styles") })),
		...(own && value ? [{ value, label: value, group: t("settings.theme_font_styles") }] : []),
		...(pcFonts.value ?? []).map((f) => ({ value: f, label: f, group: t("settings.theme_font_on_pc") })),
	];
	return (
		<div class="look-font">
			<Select
				label={t("settings.theme_font")}
				value={value}
				search
				custom
				loading={!pcFonts.value || busy}
				options={options}
				onChange={(v) => {
					if (v === value) return;
					if (Object.hasOwn(FONTS, v)) {
						setError("");
						set({ font: v, fontFile: undefined, fontName: undefined });
					} else take(useFont(v), v);
				}}
			/>
			<button type="button" class="btn small look-font-upload" disabled={busy} onClick={() => picker.current?.click()}>
				<Icon name="upload" size={14} />
				{t("settings.theme_font_upload")}
			</button>
			<input
				ref={picker}
				type="file"
				accept=".woff2,.woff,.ttf,.otf"
				hidden
				onChange={(e) => {
					const file = e.currentTarget.files?.[0];
					e.currentTarget.value = "";
					if (file) take(uploadFont(file), file.name);
				}}
			/>
			{error ? (
				<p class="hint warn" role="alert">
					{error}
				</p>
			) : (
				<p class="hint">{t("settings.theme_font_file_hint")}</p>
			)}
		</div>
	);
}

function Slider({ label, text, ...rest }: { label: string; text: string; value: number; min: number; max: number; step: number; onChange: (v: number) => void }) {
	return (
		<div class="look-slider">
			<span class="look-label">
				<span>{label}</span>
				<span class="range-value">{text}</span>
			</span>
			<Track label={label} {...rest} />
		</div>
	);
}

function LookChoice<T extends string>({ label, value, options, name, set }: { label: string; value: T | ""; options: (T | "")[]; name: (v: T | "") => string; set: (v: T | "") => void }) {
	return (
		<div class="look-field">
			<span class="look-label">{label}</span>
			<div class="segmented small" role="group" aria-label={label}>
				{options.map((v) => (
					<button type="button" key={v} class={value === v ? "on" : ""} aria-pressed={value === v} onClick={() => set(v)}>
						{name(v)}
					</button>
				))}
			</div>
		</div>
	);
}

export function ThemeEditor() {
	const look = draft.value?.id === editingLook.value ? draft.value : savedLooks().find((l) => l.id === editingLook.value);
	return (
		<>
			{look && <LookDialog key={look.id} look={look} />}
			<FontAsk />
			<LookAsk />
		</>
	);
}

const CORNERS = { square: 0, soft: 14, round: 28 };

/** Every colour of a theme for one mode. `accent` adds its two accents, which the setup picks apart. The text has no transparent: nothing could be read. */
function LookColors({ look, mode, change, accent }: { look?: Look; mode: "dark" | "light"; change: (edit: (look: Look) => Look) => void; accent?: boolean }) {
	const p = look?.[mode] ?? BASE[mode];
	const paint = (patch: Partial<Palette>, rest: Partial<Look> = {}) => change((l) => ({ ...l, ...rest, [mode]: { ...(l[mode] ?? BASE[mode]), ...patch } }));
	const none = t("editor.color_transparent");
	return (
		<div class="look-colors">
			<div class="look-color-set" role="group" aria-label={t("settings.theme_colors_screens")}>
				<span class="look-label">{t("settings.theme_colors_screens")}</span>
				{accent && look && <ColorPop card active value={look.accent} label={t("settings.theme_color_accent")} onChange={(c) => c && change((l) => ({ ...l, accent: c }))} />}
				<ColorPop
					key={`${mode}-ground`}
					card
					active
					value={p.ground}
					label={t("settings.theme_color_ground")}
					none={{ label: none, on: !!look?.clear, pick: () => change((l) => ({ ...l, clear: true })) }}
					onChange={(c) => c && paint({ ground: c }, { clear: undefined })}
				/>
				<ColorPop
					key={`${mode}-tile`}
					card
					active
					value={p.tile}
					label={t("settings.theme_color_tile")}
					none={{ label: none, on: look?.opacity === 0, pick: () => change((l) => ({ ...l, opacity: 0 })) }}
					onChange={(c) => c && paint({ tile: c }, look?.opacity === 0 ? { opacity: undefined } : {})}
				/>
				<ColorPop key={`${mode}-text`} card active value={p.text} label={t("settings.theme_color_text")} onChange={(c) => c && paint({ text: c })} />
			</div>
			<div class="look-color-set" role="group" aria-label={t("settings.theme_colors_editor")}>
				<span class="look-label">{t("settings.theme_colors_editor")}</span>
				{accent && (
					<ColorPop
						card
						active
						value={look?.editor ?? editorColor(accentOf(deck.value?.theme)) ?? DEFAULT_ACCENT}
						label={t("settings.theme_color_editor")}
						none={{ label: t("settings.theme_color_editor_clear"), icon: "monitor", on: !look?.editor, pick: () => look?.editor && change(({ editor: _, ...l }) => l) }}
						onChange={(c) => c && change((l) => ({ ...l, editor: c }))}
					/>
				)}
				<ColorPop
					key={`${mode}-desk`}
					card
					active
					value={deskOf(p)}
					label={t("settings.theme_color_desk")}
					none={{ label: t("settings.theme_color_desk_clear"), icon: "tv", on: !p.desk, pick: () => p.desk && paint({ desk: undefined }) }}
					onChange={(c) => c && paint({ desk: c })}
				/>
			</div>
		</div>
	);
}

/** How much of the tiles shows over what is behind them. */
function GlassSliders({ look, set }: { look?: Look; set: (patch: Partial<Look>) => void }) {
	const opacity = look?.opacity ?? 1;
	return (
		<>
			<Slider
				label={t("settings.theme_opacity")}
				text={`${Math.round(opacity * 100)} %`}
				value={opacity}
				min={0}
				max={1}
				step={0.05}
				onChange={(v) => set({ opacity: Math.round(v * 20) / 20 })}
			/>
			<Slider
				label={t("settings.theme_blur")}
				text={look?.blur ? `${look.blur} px` : t("settings.theme_blur_off")}
				value={look?.blur ?? 0}
				min={0}
				max={24}
				step={1}
				onChange={(v) => set({ blur: Math.round(v) })}
			/>
		</>
	);
}

/** The theme editor in small: what changes the look the most, on the theme in use. */
export function QuickLook() {
	const look = currentLook();
	const radius = look?.radius ?? CORNERS.soft;
	const set = (patch: Partial<Look>) => tuneLook((l) => ({ ...l, ...patch }));
	return (
		<>
			<LookColors look={look} mode={day.value ? "light" : "dark"} change={tuneLook} />
			<ReadableSwitch look={look} set={set} />
			<div class="look-choices">
				<LookChoice
					label={t("settings.theme_corners")}
					value={(Object.keys(CORNERS) as (keyof typeof CORNERS)[]).find((key) => CORNERS[key] === radius) ?? ""}
					options={["square", "soft", "round"]}
					name={(v) => t(`setup.corners_${v}`)}
					set={(v) => v && set({ radius: CORNERS[v] })}
				/>
				<LookChoice label={t("settings.theme_keys")} value={look?.keys ?? ""} options={["", "badge"]} name={(v) => t(v ? "settings.theme_keys_badge" : "settings.theme_keys_plain")} set={(v) => set({ keys: v || undefined })} />
			</div>
			<div class="look-sliders">
				<GlassSliders look={look} set={set} />
			</div>
			<p class="hint">{t("settings.theme_blur_hint")}</p>
		</>
	);
}

function ReadableSwitch({ look, set }: { look?: Look; set: (patch: Partial<Look>) => void }) {
	const id = useId();
	return (
		<div class="look-readable">
			<span>
				<span class="look-label" id={id}>
					{t("settings.theme_exact")}
				</span>
				<span class="hint">{t("settings.theme_exact_hint")}</span>
			</span>
			<Switch checked={!look?.exact} label={t("settings.theme_exact")} onChange={(on) => set({ exact: on ? undefined : true })} />
		</div>
	);
}

function LookDialog({ look }: { look: Look }) {
	const [mode, setMode] = useState<"dark" | "light">(() => (day.peek() ? "light" : "dark"));
	const set = (patch: Partial<Look>) => updateLook(look.id, (l) => ({ ...l, ...patch }));
	const p = look[mode] ?? BASE[mode];
	const hard = !!look.exact && Math.min(contrast(p.text, p.tile), contrast(p.text, p.ground)) < 4.5;
	const helped = !look.exact && JSON.stringify(legible(p)) !== JSON.stringify(p);
	const close = (e: Event) => (e.currentTarget as HTMLElement).closest("dialog")?.close();
	return (
		<Modal
			wide
			class="look-dialog"
			title={t("settings.theme_edit_title")}
			onClose={() => {
				editingLook.value = null;
				draft.value = null;
			}}
			footer={
				<>
					<button type="button" class="btn" onClick={() => exportLook(look)}>
						<Icon name="download" size={16} />
						{t("settings.theme_export")}
					</button>
					<span class="look-foot-gap" />
					<button type="button" class="btn primary" onClick={close}>
						{t("settings.theme_done")}
					</button>
				</>
			}>
			<div class="look-edit">
				<div class="look-stage">
					<div class="segmented small look-mode" role="group" aria-label={t("settings.theme_mode")}>
						{(["dark", "light"] as const).map((m) => (
							<button type="button" key={m} class={mode === m ? "on" : ""} aria-pressed={mode === m} onClick={() => setMode(m)}>
								<Icon name={m === "dark" ? "moon" : "sun"} size={14} />
								<span>{t(m === "dark" ? "settings.theme_dark_colors" : "settings.theme_light_colors")}</span>
							</button>
						))}
					</div>
					<LookThumb look={look} mode={mode} big />
					{hard ? (
						<p class="hint warn" role="status">
							{t("settings.theme_hard_to_read")}
						</p>
					) : (
						<p class="hint">{t(helped ? "settings.theme_exact_helped" : "settings.theme_live_hint")}</p>
					)}
				</div>
				<div class="look-controls">
					<label class="look-field">
						<span class="look-label">{t("settings.theme_name")}</span>
						<input type="text" maxLength={40} value={look.name} onChange={(e) => e.currentTarget.value.trim() && set({ name: e.currentTarget.value })} />
					</label>
					<div class="look-group" role="group" aria-label={t("settings.theme_group_colors")}>
						<h4 aria-hidden="true">{t("settings.theme_group_colors")}</h4>
						<LookColors look={look} mode={mode} change={(edit) => updateLook(look.id, edit)} accent />
						<ReadableSwitch look={look} set={set} />
					</div>
					<div class="look-group" role="group" aria-label={t("settings.theme_group_text")}>
						<h4 aria-hidden="true">{t("settings.theme_group_text")}</h4>
						<FontField look={look} set={set} />
					</div>
					<div class="look-group" role="group" aria-label={t("settings.theme_group_shape")}>
						<h4 aria-hidden="true">{t("settings.theme_group_shape")}</h4>
						<div class="look-sliders">
							<Slider
								label={t("settings.theme_corners")}
								text={`${look.radius ?? 14} px`}
								value={look.radius ?? 14}
								min={0}
								max={28}
								step={1}
								onChange={(v) => set({ radius: Math.round(v) })}
							/>
							<GlassSliders look={look} set={set} />
						</div>
						<p class="hint">{t("settings.theme_blur_hint")}</p>
						<div class="look-choices">
							<LookChoice label={t("settings.theme_keys")} value={look.keys ?? ""} options={["", "badge"]} name={(v) => t(v ? "settings.theme_keys_badge" : "settings.theme_keys_plain")} set={(v) => set({ keys: v || undefined })} />
						</div>
					</div>
					<div class="look-group" role="group" aria-label={t("access.rail")}>
						<h4 aria-hidden="true">{t("access.rail")}</h4>
						<NavField
							value={look}
							look={look}
							auto
							onChange={(patch) =>
								updateLook(look.id, (l) => {
									putNav(l, patch);
									return l;
								})
							}
						/>
					</div>
					<details class="advanced look-group look-css-fold" open={!!look.css}>
						<summary>
							{t("settings.theme_css")}
							<Icon name="chevron-down" size={14} />
						</summary>
						<p class="hint">{t("settings.theme_css_hint")}</p>
						<CssField id={`look-css-${look.id}`} label={t("settings.theme_css")} value={look.css ?? ""} set={(v) => updateLook(look.id, (l) => ({ ...l, css: v }))} />
					</details>
				</div>
			</div>
		</Modal>
	);
}
