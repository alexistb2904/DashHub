import { t } from "../../core/i18n";
import { type Field } from "../../core/store";
import { useRemote } from "./Fields";
import type { Option } from "../controls/ui";

type Screen = Option & { number: number; note: string; primary: boolean; width: number; height: number; area?: [number, number, number, number] | null };
const TALLEST = 180;

// An empty value follows the main screen, whichever it is that day.
export function ScreensField({ field: f, value, values, set }: { field: Field; value: string[]; values: Record<string, any>; set: (v: string[]) => void }) {
	const remote = useRemote(f, values);
	const screens = remote.options as Screen[];
	const main = (screens.find((s) => s.primary) ?? screens[0])?.value;
	const picked = screens.filter((s) => value.includes(s.value)).map((s) => s.value);
	const on = picked.length ? picked : [main];
	const toggle = (id: string) => {
		const next = on.includes(id) ? on.filter((v) => v !== id) : [...on, id];
		// A chosen screen that is unplugged is not on the map, and stays chosen for its return.
		const away = value.filter((v) => !screens.some((s) => s.value === v));
		if (next.length) set(!away.length && next.length === 1 && next[0] === main ? [] : [...next, ...away]);
	};
	let end = 0;
	const placed = screens.every((s) => s.area);
	const areas = screens.map((s) => {
		const [x, y, w, h] = placed ? s.area! : [end, 0, s.width, s.height];
		end += w;
		return { x, y, w, h };
	});
	const left = Math.min(...areas.map((a) => a.x));
	const top = Math.min(...areas.map((a) => a.y));
	const wide = Math.max(...areas.map((a) => a.x + a.w)) - left;
	const tall = Math.max(...areas.map((a) => a.y + a.h)) - top;
	return (
		<div class="field" role="group" aria-label={f.label}>
			<span class="label">{f.label}</span>
			{remote.loading && <span class="hint">{t("editor.loading")}</span>}
			{screens.length > 0 && (
				<div class="screens-pick">
					<div class="screens-map" style={{ aspectRatio: `${wide} / ${tall}`, maxWidth: `${(TALLEST * wide) / tall}px` }}>
						{screens.map((s, i) => {
							const a = areas[i];
							return (
								<button
									type="button"
									key={s.value}
									class={`screens-one${on.includes(s.value) ? " on" : ""}`}
									aria-pressed={on.includes(s.value)}
									aria-label={`${s.number}, ${s.label}`}
									title={s.label}
									style={{
										left: `${((a.x - left) / wide) * 100}%`,
										top: `${((a.y - top) / tall) * 100}%`,
										width: `${(a.w / wide) * 100}%`,
										height: `${(a.h / tall) * 100}%`,
									}}
									onClick={() => toggle(s.value)}>
									<span>{s.number}</span>
								</button>
							);
						})}
					</div>
					<ul class="screens-list">
						{screens.map((s) => (
							<li key={s.value} class={on.includes(s.value) ? "on" : ""}>
								<b>{s.number}</b>
								<span class="picker-text">
									<span>{s.label}</span>
									<span class="picker-sub">{s.note}</span>
								</span>
							</li>
						))}
					</ul>
				</div>
			)}
			{remote.error && <span class="hint warn">{remote.error}</span>}
			{f.help && <span class="hint">{f.help}</span>}
		</div>
	);
}
