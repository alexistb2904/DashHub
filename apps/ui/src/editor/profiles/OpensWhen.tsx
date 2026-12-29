import { useId } from "preact/hooks";
import { clockTime, locale, t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { appName, STATE_HOLD, type Profile, type Trigger } from "../../core/profiles";
import { editingServer, hosting, state } from "../../core/store";
import { Fields } from "../fields/Fields";
import { DayChips, TimeSelect } from "../fields/time";
import { autoLine, machineOptions } from "../machines";
import { Select } from "../ui";
import { CondList, condsText } from "../logic/Conditions";

type Mode = Trigger | "any";
/** What the seven triggers come down to for whoever reads them: an app, whatever the moment, is a single choice. */
export type When = "manual" | "app" | "hours" | "state";
const WHENS: [When, string][] = [
	["manual", "user"],
	["app", "window"],
	["hours", "clock"],
	["state", "pulse"],
];
const MOMENTS: [Mode, string][] = [
	["foreground", "window"],
	["launch", "rocket"],
	["fullscreen", "monitor"],
	["any", "gamepad"],
];
export const whenOf = (mode: Mode): When => (mode === "manual" || mode === "hours" || mode === "state" ? mode : "app");
export const hoursLine = (p: Profile) => {
	const days = p.days?.length && p.days.length < 7 ? ` · ${p.days.map((d) => new Date(2026, 0, 4 + d).toLocaleDateString(locale(), { weekday: "short" })).join(", ")}` : "";
	return t("profiles.from_to", { from: clockTime(p.from ?? "06:00"), to: clockTime(p.to ?? "09:00") }) + days;
};

function Hours({ p, onChange }: { p: Profile; onChange: (p: Profile) => void }) {
	const clock = state.value.clock as { zone?: string } | undefined;
	const id = useId();
	return (
		<div class="prof-sub prof-hours">
			<div class="row wrap">
				<div class="field">
					<label class="label" for={`${id}-from`}>
						{t("profiles.start_time")}
					</label>
					<TimeSelect id={`${id}-from`} value={p.from ?? "06:00"} onChange={(from) => onChange({ ...p, from })} />
				</div>
				<div class="field">
					<label class="label" for={`${id}-to`}>
						{t("profiles.end_time")}
					</label>
					<TimeSelect id={`${id}-to`} value={p.to ?? "09:00"} onChange={(to) => onChange({ ...p, to })} />
				</div>
			</div>
			<div class="field">
				<span class="label">{t("logic.days")}</span>
				<DayChips days={p.days} onChange={(days) => onChange({ ...p, days })} />
			</div>
			<span class="hint">{t(hosting.value === "server" || editingServer ? "profiles.hours_hint_server" : "profiles.hours_hint", { zone: clock?.zone ?? "" })}</span>
		</div>
	);
}
export const modeOf = (p: Profile): Mode => (p.trigger !== "manual" && p.anyFullscreen ? "any" : (p.trigger ?? "foreground"));

function AppList({ apps, onChange }: { apps: string[]; onChange: (apps: string[]) => void }) {
	return (
		<>
			{apps.length > 0 && (
				<span class="chips">
					{apps.map((app) => (
						<span key={app} class="chip on">
							{app}
							<button type="button" class="chip-x" aria-label={t("profiles.remove_app", { app })} onClick={() => onChange(apps.filter((x) => x !== app))}>
								<Icon name="x" size={12} />
							</button>
						</span>
					))}
				</span>
			)}
			<Fields
				fields={[{ key: "add", label: t("profiles.add_an_app"), kind: "process" }]}
				values={{ add: "" }}
				onChange={({ add }) => add && !apps.some((app) => appName(app) === appName(add)) && onChange([...apps, add])}
			/>
		</>
	);
}

export function appsLine(apps: string[]) {
	const names = [...new Set(apps.map(appName))];
	return names.slice(0, 2).join(", ") + (names.length > 2 ? ` +${names.length - 2}` : "");
}

/** What makes a profile open, in one line. */
export function opensWhen(p: Profile) {
	const mode = modeOf(p);
	if (mode === "hours") return hoursLine(p);
	if (mode === "manual") return t("profiles.when_manual");
	if (mode === "state") return condsText(p.when?.conds ?? [], p.when?.join) || t("profiles.when_state");
	return [t(`profiles.trigger_${mode}`), mode !== "any" && appsLine(p.apps ?? [])].filter(Boolean).join(" · ");
}

export function When({ p, onChange }: { p: Profile; onChange: (p: Profile) => void }) {
	const mode = modeOf(p);
	const when = whenOf(mode);
	const machines = machineOptions();
	const pick = (value: Mode) =>
		onChange({
			...p,
			trigger: value === "any" ? "fullscreen" : value,
			anyFullscreen: value === "any",
			...(value === "hours" ? { from: p.from ?? "06:00", to: p.to ?? "09:00", days: p.days ?? [] } : {}),
			...(value === "state" && !p.when?.conds.length ? { when: { conds: [{ path: "", op: "true" }], join: "and" as const } } : {}),
		});
	return (
		<section class="prof-card prof-when">
			<div class="prof-card-head">
				<h3>{t("profiles.when_title")}</h3>
			</div>
			<div class="prof-triggers" role="radiogroup" aria-label={t("profiles.when_title")}>
				{WHENS.map(([value, icon]) => (
					<button
						type="button"
						key={value}
						role="radio"
						aria-checked={when === value}
						class={`prof-trigger choice${when === value ? " on" : ""}`}
						onClick={() => when !== value && pick(value === "app" ? "foreground" : value)}>
						<Icon name={icon} size={20} />
						<span>
							<strong>{t(`profiles.when_${value}`)}</strong>
							<span class="hint">{t(`profiles.when_${value}_hint`)}</span>
						</span>
					</button>
				))}
			</div>
			{when === "hours" && <Hours p={p} onChange={onChange} />}
			{when === "state" && (
				<div class="prof-sub">
					<h4>{t("profiles.state_that_switches_to_it")}</h4>
					<CondList flat conds={p.when?.conds ?? []} join={p.when?.join} onChange={(conds, join) => onChange({ ...p, when: { conds, join } })} />
					<span class="hint">{t("profiles.state_hint")}</span>
					<div class="field inline">
						<span class="label">{t("profiles.state_hold")}</span>
						<Select
							label={t("profiles.state_hold")}
							custom
							value={String(p.hold ?? STATE_HOLD)}
							options={[0, 2, 5, 10, 30, 60].map((n) => ({ value: String(n), label: t("hosting.seconds", { n }) }))}
							onChange={(v) => onChange({ ...p, hold: Math.min(3600, Math.max(0, Math.round(Number(v)) || 0)) })}
						/>
					</div>
					<span class="hint">{t("profiles.state_hold_hint")}</span>
				</div>
			)}
			{when === "app" && (
				<>
					<div class="prof-sub">
						<h4>{t(mode === "any" ? "profiles.apps_left_out" : "profiles.apps_that_switch_to_it")}</h4>
						{mode === "any" ? (
							<AppList apps={p.exclude ?? []} onChange={(exclude) => onChange({ ...p, exclude })} />
						) : (
							<AppList apps={p.apps} onChange={(apps) => onChange({ ...p, apps })} />
						)}
						<span class="hint">{t(mode === "any" ? "profiles.apps_left_out_hint" : "profiles.apps_hint")}</span>
					</div>
					<div class="prof-sub">
						<h4>{t("profiles.moment")}</h4>
						<Select
							label={t("profiles.moment")}
							value={mode}
							options={MOMENTS.map(([value, icon]) => ({ value, icon, label: t(`profiles.trigger_${value}`) }))}
							onChange={(v) => pick(v as Mode)}
						/>
						<span class="hint">{t(`profiles.trigger_${mode}_hint`)}</span>
					</div>
					<details class="advanced prof-extra" open={!!p.machine || !!p.only?.conds.length || undefined}>
						<summary>
							{t("profiles.more_options")}
							<Icon name="chevron-down" size={14} />
						</summary>
						{machines.length > 0 && (
							<div class="prof-sub">
								<h4>{t("profiles.machine")}</h4>
								<Select
									label={t("profiles.machine")}
									value={p.machine ?? ""}
									options={[
										{ value: "", label: t("editor.machine_each_screen"), icon: "monitor", hint: t("editor.machine_each_screen_hint") },
										{ value: "any", label: t("profiles.machine_any"), icon: "computer" },
										...machines,
									]}
									onChange={(v) => onChange({ ...p, machine: v || undefined })}
								/>
								<span class="hint">{t(p.machine === "any" ? "profiles.machine_any_hint" : "profiles.machine_hint")}</span>
								{!p.machine && <span class="hint">{autoLine()}</span>}
							</div>
						)}
						<div class="prof-sub">
							<h4>{t("profiles.only_if")}</h4>
							<span class="hint">{t("profiles.only_if_hint")}</span>
							{p.only?.conds.length ? (
								<CondList
									flat
									conds={p.only.conds}
									join={p.only.join}
									onChange={(conds, join) => onChange({ ...p, only: conds.length ? { conds, join } : undefined })}
								/>
							) : (
								<button type="button" class="btn dashed small prof-add" onClick={() => onChange({ ...p, only: { conds: [{ path: "", op: "true" }], join: "and" } })}>
									<Icon name="plus" size={14} />
									{t("editor.condition")}
								</button>
							)}
						</div>
					</details>
				</>
			)}
		</section>
	);
}
