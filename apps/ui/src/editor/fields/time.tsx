import { useState } from "preact/hooks";
import { clockTime, locale, t } from "../../core/i18n";
import { say } from "../../core/store";
import { Select } from "../ui";

export function ago(at: number) {
	const s = Math.round(at - Date.now() / 1000);
	const rtf = new Intl.RelativeTimeFormat(locale(), { numeric: "auto" });
	const abs = Math.abs(s);
	if (abs < 45) return rtf.format(0, "second");
	if (abs < 3600) return rtf.format(Math.round(s / 60), "minute");
	if (abs < 86400) return rtf.format(Math.round(s / 3600), "hour");
	return rtf.format(Math.round(s / 86400), "day");
}

export function duration(seconds: number) {
	const s = Math.round(seconds),
		h = Math.floor(s / 3600),
		m = Math.floor((s % 3600) / 60);
	return h ? `${h} h ${String(m).padStart(2, "0")}` : m ? `${m} min ${String(s % 60).padStart(2, "0")} s` : `${s} s`;
}

// Epoch seconds between 2001 and 2096: what the extensions write for "when".
export const isMoment = (v: number) => v > 1e9 && v < 4e9;
export const DURATION = /(^|_)(seconds|dur|pos|daylight)$/i;

// "7", "7h30", "730" or "07:30" read as 07:30, in 24 h. Undefined when it is not a time.
export function readTime(text: string): string | undefined {
	const half = /\s*([ap])\.?(?:m\.?)?$/i.exec(text.trim());
	const m = /^(\d{1,2})(?:\s*[:hH.]\s*|(?=\d{2}$))?(\d{2})?\s*$/.exec(text.trim().slice(0, half?.index));
	if (!m || Number(m[1]) > (half ? 12 : 23) || (half && !Number(m[1])) || Number(m[2] ?? 0) > 59) return undefined;
	const hour = half ? (Number(m[1]) % 12) + (half[1].toLowerCase() === "p" ? 12 : 0) : Number(m[1]);
	return `${String(hour).padStart(2, "0")}:${m[2] ?? "00"}`;
}

const QUARTERS = Array.from({ length: 96 }, (_, i) => `${String(Math.floor(i / 4)).padStart(2, "0")}:${String((i % 4) * 15).padStart(2, "0")}`);

export function TimeSelect({ id, value, label, onChange }: { id?: string; value: string; label?: string; onChange: (time: string) => void }) {
	const options = (QUARTERS.includes(value) || !value ? QUARTERS : [...QUARTERS, value].sort()).map((x) => ({ value: x, label: clockTime(x) }));
	return (
		<Select
			id={id}
			value={value}
			label={label}
			custom
			options={options}
			onChange={(v) => {
				const time = readTime(v);
				if (time) onChange(time);
				else say(t("logic.not_a_time"));
			}}
		/>
	);
}

export const dayName = (d: number, style: "long" | "short" | "narrow") => new Date(2026, 0, 4 + d).toLocaleDateString(locale(), { weekday: style });

/** Days of the week, 1 Monday to 7 Sunday, none stored as every day. The last day on stays on. */
export function DayChips({ days, onChange }: { days?: number[]; onChange: (days: number[]) => void }) {
	return (
		<span class="chips">
			{[1, 2, 3, 4, 5, 6, 7].map((d) => {
				const on = !days?.length || days.includes(d);
				return (
					<button
						type="button"
						key={d}
						class={`chip day${on ? " on" : ""}`}
						aria-pressed={on}
						aria-label={dayName(d, "long")}
						title={dayName(d, "long")}
						onClick={() => {
							const all = days?.length ? days : [1, 2, 3, 4, 5, 6, 7];
							const next = on ? all.filter((x) => x !== d) : [...all, d].sort();
							if (!next.length) return say(t("logic.keep_one_day"));
							onChange(next.length === 7 ? [] : next);
						}}>
						{dayName(d, "narrow")}
					</button>
				);
			})}
		</span>
	);
}

/** A length of time kept in seconds, typed in seconds or minutes. */
export function Duration({ value, label, max = 86400, onChange }: { value: number; label: string; max?: number; onChange: (seconds: number) => void }) {
	const [unit, setUnit] = useState(value >= 60 && value % 60 === 0 ? 60 : 1);
	return (
		<span class="act-inline">
			<input
				key={unit}
				type="text"
				inputMode="decimal"
				defaultValue={(value / unit).toLocaleString(locale(), { maximumFractionDigits: 2, useGrouping: false })}
				aria-label={label}
				onInput={(e) => onChange(Math.min(max, Math.max(0, (Number(e.currentTarget.value.replace(",", ".")) || 0) * unit)))}
			/>
			<Select
				value={String(unit)}
				label={t("automate.unit")}
				options={[
					{ value: "1", label: t("automate.seconds") },
					{ value: "60", label: t("automate.minutes") },
				]}
				onChange={(u) => {
					onChange(Math.min(max, (value / unit) * Number(u)));
					setUnit(Number(u));
				}}
			/>
		</span>
	);
}
