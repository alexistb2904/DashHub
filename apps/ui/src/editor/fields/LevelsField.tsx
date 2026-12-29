import { locale, t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import type { Field } from "../../core/store";
import { useRemote } from "./Fields";
import { Select, Switch, Track } from "../controls/ui";

type Level = { value: string; label: string; level: number; on?: boolean };
const LOUDEST = 200;
const STEP = 5;

export function LevelsField({ field: f, value, values, set }: { field: Field; value: Level[]; values: Record<string, any>; set: (v: Level[]) => void }) {
	const remote = useRemote(f, values);
	const base: Level[] = f.default ?? [];
	const rows = f.single ? (value.length ? value : base).slice(0, 1) : value;
	const labelOf = (v: string) => remote.options.find((o) => o.value === v)?.label;
	const nameOf = (r: Level) => labelOf(r.value) || r.label || (remote.loading ? "" : r.value);
	const free = remote.options.filter((o) => !rows.some((r) => r.value === o.value));
	const change = (i: number, patch: Partial<Level>) => set(rows.map((r, n) => (n === i ? { ...r, ...patch } : r)));
	return (
		<div class="field" role="group" aria-label={f.label}>
			<span class="label">{f.label}</span>
			{rows.length > 0 && (
				<ul class="folders-list">
					{rows.map((r, i) => {
						const on = r.on !== false;
						return (
							<li key={f.single ? f.key : r.value} class={`folders-row level-row${on ? "" : " off"}`}>
								<Icon name={(on ? f.icon : f.icon_off) ?? "volume"} size={18} />
								{f.single ? (
									<Select
										value={r.value}
										label={f.label}
										options={remote.options}
										selected={{ value: r.value, label: nameOf(r) }}
										loading={remote.loading}
										note={remote.note}
										onChange={(v) => change(i, { value: v, label: labelOf(v) ?? v, on: true })}
									/>
								) : (
									<span class="level-name">{nameOf(r)}</span>
								)}
								{!f.single && !base.some((b) => b.value === r.value) && (
									<button
										type="button"
										class="mini danger"
										aria-label={t("editor.remove_name", { name: nameOf(r) })}
										title={t("editor.remove_name", { name: nameOf(r) })}
										onClick={() => set(rows.filter((x) => x !== r))}>
										<Icon name="x" size={14} />
									</button>
								)}
								<Switch checked={on} label={f.single ? f.label : nameOf(r)} onChange={(v) => change(i, { on: v })} />
								{on && (
									<div class="level-volume">
										<Track
											label={t("editor.volume_of", { name: nameOf(r) })}
											value={r.level}
											min={0}
											max={LOUDEST}
											step={STEP}
											onChange={(n) => change(i, { level: Math.round(n / STEP) * STEP })}
										/>
										<span class="range-value">{(r.level / 100).toLocaleString(locale(), { style: "percent" })}</span>
									</div>
								)}
							</li>
						);
					})}
				</ul>
			)}
			{!f.single && (
				<Select
					value=""
					adder
					search
					custom={f.custom}
					options={free}
					loading={remote.loading}
					note={remote.note}
					placeholder={remote.empty ?? f.placeholder ?? t("editor.add")}
					onChange={(v) => {
						if (v && !rows.some((r) => r.value === v)) set([...rows, { value: v, label: labelOf(v) ?? v, level: 100 }]);
					}}
				/>
			)}
			{remote.error && <span class="hint warn">{remote.error}</span>}
			{f.help && <span class="hint">{f.help}</span>}
		</div>
	);
}
