import { useEffect, useState } from "preact/hooks";
import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { api, deck, type Field } from "../../core/store";
import { KIND_ICON } from "../screens/DeviceMap";
import { rangeText, type Range } from "./Fields";
import { goneName, type Known } from "../screens/ScreenPick";
import { Select, Track } from "../controls/ui";

type Lead = { all: number; screens?: Record<string, number> };

function LeadRow({ field: f, icon, name, value, set, remove }: { field: Range; icon: string; name: string; value: number; set: (v: number) => void; remove?: () => void }) {
	const { min = 0, max = 1, step = 0.1 } = f;
	const put = (v: number) => set(Number((Math.round(Math.min(max, Math.max(min, v)) / step) * step).toFixed(2)) || 0);
	const label = `${f.label}, ${name}`;
	const nudge = (by: number, glyph: string, key: string) => (
		<button type="button" class="mini" aria-label={t(key, { label })} disabled={by < 0 ? value <= min : value >= max} onClick={() => put(value + by)}>
			<Icon name={glyph} size={14} />
		</button>
	);
	return (
		<li class="folders-row level-row lead-row">
			<Icon name={icon} size={18} />
			<span class="level-name" title={name}>
				{name}
			</span>
			<span class="range-value">{rangeText(f, value)}</span>
			{remove && (
				<button type="button" class="mini danger" aria-label={t("editor.remove_name", { name })} title={t("editor.remove_name", { name })} onClick={remove}>
					<Icon name="x" size={14} />
				</button>
			)}
			<div class="level-volume">
				{nudge(-step, "minus", "editor.decrease_label")}
				<Track label={label} text={rangeText(f, value)} value={value} min={min} max={max} step={step} origin={0} onChange={put} />
				{nudge(step, "plus", "editor.increase_label")}
			</div>
		</li>
	);
}

export function LeadField({ field: f, value, set }: { field: Range; value: Lead; set: (v: Lead) => void }) {
	const [known, setKnown] = useState<Known[] | null>(null);
	const [error, setError] = useState("");
	useEffect(() => {
		// A screen of this PC that shows the pages of the server is listed with those pages, behind this PC's name.
		const mine = `${(deck.peek()?.machine?.me ?? "").replace("pc:", "")}/`;
		Promise.all(["", "?deck=server"].map((q) => api<Known[]>("GET", `/api/admin/canvases${q}`))).then(
			([own, away]) => setKnown([...own, ...away.filter((d) => mine !== "/" && d.id.startsWith(mine)).map((d) => ({ ...d, id: d.id.slice(mine.length) }))]),
			(e: Error) => setError(e.message)
		);
	}, []);
	const all = value.all ?? (f as Field).default.all;
	const screens = value.screens ?? {};
	const nameOf = (id: string) => {
		const found = known?.find((d) => d.id === id);
		return found ? found.name || t("editor.screen_this_pc") : known || error ? goneName(id) : "";
	};
	const put = (next: Record<string, number>) => set({ all, screens: next });
	const free = (known ?? []).filter((d) => !(d.id in screens));
	return (
		<div class="field" role="group" aria-label={f.label}>
			<span class="label">{f.label}</span>
			<ul class="folders-list">
				<LeadRow field={f} icon="devices" name={t("editor.screen_all")} value={all} set={(v) => set({ all: v, screens })} />
				{Object.entries(screens).map(([id, own]) => (
					<LeadRow
						key={id}
						field={f}
						icon={KIND_ICON[known?.find((d) => d.id === id)?.kind ?? ""] ?? "computer"}
						name={nameOf(id)}
						value={own}
						set={(v) => put({ ...screens, [id]: v })}
						remove={() => put(Object.fromEntries(Object.entries(screens).filter(([other]) => other !== id)))}
					/>
				))}
			</ul>
			{free.length > 0 && (
				<Select
					value=""
					adder
					label={t("editor.lead_add")}
					placeholder={t("editor.lead_add")}
					options={free.map((d) => ({ value: d.id, label: nameOf(d.id), sub: d.owner || undefined, icon: KIND_ICON[d.kind] ?? "computer" }))}
					onChange={(id) => put({ ...screens, [id]: all })}
				/>
			)}
			{error && <span class="hint warn">{error}</span>}
			{f.help && <span class="hint">{f.help}</span>}
		</div>
	);
}
