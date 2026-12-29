import type { ComponentChildren } from "preact";
import { locale, t } from "../../core/i18n";
import { deck, hosting } from "../../core/store";
import { mutate } from "../model";
import { Setting, Group } from "../ui";
import { ApiLimits } from "../automations/Apis";

type Checks = { automations: number; system: number; focus: number };
type Speed = Checks & { id: "minimal" | "light" | "balanced" | "fast" | "custom"; profile?: string };

// Mirrors CHECKS and CUSTOM_RANGE in apps/server/dashhub/dashboard/deck.py and the screen's own check in hub/Deck.tsx.
const PRESETS: Speed[] = [
	{ id: "minimal", profile: "≈ 5", automations: 3, system: 5, focus: 2 },
	{ id: "light", profile: "≈ 2", automations: 1, system: 2, focus: 1 },
	{ id: "balanced", profile: "< 1", automations: 0.5, system: 1, focus: 0.25 },
	{ id: "fast", profile: "≈ 0.5", automations: 0.25, system: 0.5, focus: 0.1 },
];
const RANGE: Record<keyof Checks, [number, number]> = { automations: [0.1, 60], system: [0.25, 60], focus: [0.05, 60] };

const seconds = (n: number) => `${n.toLocaleString(locale())} s`;
const tick = (s: Checks) => Math.min(Math.max(s.focus * 1.5, 0.25), 3);

function profileTime(s: Speed) {
	if (s.profile) return s.profile.replace(/[\d.]+/, (n) => seconds(Number(n)));
	const guess = tick(s) * 1.5 + s.focus / 2;
	return guess < 1 ? `< ${seconds(1)}` : `≈ ${seconds(Math.round(guess))}`;
}

function load(s: Checks) {
	const busiest = Math.min(s.system, s.automations * 2, s.focus * 4);
	return busiest >= 4 ? 1 : busiest >= 2 ? 2 : busiest >= 1 ? 3 : 4;
}

function Seconds({ field, value, label }: { field: keyof Checks; value: number; label: string }) {
	const save = (input: HTMLInputElement) => {
		const n = Number(input.value.replace(",", "."));
		const [lo, hi] = RANGE[field];
		const next = input.value.trim() && Number.isFinite(n) ? Math.min(Math.max(n, lo), hi) : value;
		input.value = next.toLocaleString(locale());
		if (next !== value)
			mutate((d) => {
				d.checks_custom = { ...d.checks_custom, [field]: next };
			});
	};
	return (
		<label class="speed-input">
			<input
				type="text"
				inputMode="decimal"
				value={value.toLocaleString(locale())}
				aria-label={label}
				onChange={(e) => save(e.currentTarget)}
				onKeyDown={(e) => e.key === "Enter" && e.currentTarget.blur()}
			/>
			<span aria-hidden="true">s</span>
		</label>
	);
}

export function CheckSpeed() {
	const now = deck.value?.checks ?? "balanced";
	const speeds: Speed[] = [...PRESETS, { ...PRESETS[2], ...deck.value?.checks_custom, id: "custom", profile: undefined }];
	const pick = (s: Speed["id"]) => {
		if (s !== now)
			mutate((d) => {
				if (s === "balanced") delete d.checks;
				else d.checks = s;
			});
	};
	const row = (label: string, cell: (s: Speed) => ComponentChildren, cls = "") => (
		<tr class={cls}>
			<th scope="row">{t(label)}</th>
			{speeds.map((s) => (
				<td key={s.id} class={now === s.id ? "on" : ""} onClick={() => pick(s.id)}>
					{cell(s)}
				</td>
			))}
		</tr>
	);
	const value = (field: keyof Checks, label: string) =>
		row(label, (s) => (s.id === "custom" && now === "custom" ? <Seconds field={field} value={s[field]} label={t(label)} /> : seconds(s[field])));
	return (
		<Setting id="speed" stack label={t("setup.check_speed")} hint={t(`setup.check_${now}_hint`)} info={t("setup.speed_events")}>
			<table class="speeds" aria-label={t("setup.check_speed")}>
				<thead>
					<tr>
						<td />
						{speeds.map((s) => (
							<th key={s.id} scope="col" class={now === s.id ? "on" : ""}>
								<button type="button" aria-pressed={now === s.id} onClick={() => pick(s.id)}>
									{t(`setup.check_${s.id}`)}
								</button>
							</th>
						))}
					</tr>
				</thead>
				<tbody>
					{row("setup.speed_profile", profileTime, "lead")}
					{row("setup.speed_checked_every", () => null, "group")}
					{value("automations", "setup.speed_automations")}
					{value("focus", "setup.speed_focus")}
					{value("system", hosting.value === "server" ? "setup.speed_stats_server" : "setup.speed_stats")}
					{row(
						hosting.value === "server" ? "setup.speed_load_server" : "setup.speed_load",
						(s) => (
							<span class="pips" role="img" aria-label={t("setup.speed_load_of", { n: load(s) })}>
								{[1, 2, 3, 4].map((i) => (
									<i key={i} class={i <= load(s) ? "lit" : ""} />
								))}
							</span>
						),
						"load"
					)}
				</tbody>
			</table>
		</Setting>
	);
}

export function Performance() {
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
