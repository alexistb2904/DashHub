import { useLayoutEffect, useRef, useState } from "preact/hooks";
import { t } from "../core/i18n";
import { Icon } from "../core/icons";
import { DEVICE_ART } from "./deviceArt";
import { batteryPlan, meterPlan } from "./meterPlan";

export type Meter = {
	key: string;
	name: string;
	icon: string;
	level?: number;
	battery?: boolean;
	charging?: boolean;
	kind?: string;
	high?: boolean;
	off?: boolean;
	note?: string;
	color?: string;
};

type Props = { items: Meter[]; large?: boolean; lowestFirst?: boolean };

const urgent = (a: Meter, b: Meter) => Number(!!a.off) - Number(!!b.off) || (a.level ?? 0) - (b.level ?? 0);

export function Meters({ items, large, lowestFirst }: Props) {
	const box = useRef<HTMLDivElement>(null);
	const [size, setSize] = useState<{ width: number; height: number; ts: number } | null>(null);
	useLayoutEffect(() => {
		const el = box.current;
		if (!el) return;
		const watch = new ResizeObserver(([entry]) => {
			const { width, height } = entry.contentRect;
			const ts = parseFloat(getComputedStyle(el).getPropertyValue("--ts")) || 1;
			setSize((old) => (old && old.width === width && old.height === height && old.ts === ts ? old : { width, height, ts }));
		});
		watch.observe(el);
		return () => watch.disconnect();
	}, []);
	const plan = size && (items.some((m) => m.battery) ? batteryPlan : meterPlan)(size.width, size.height, items.length, size.ts);
	const hidden = plan ? items.length - plan.shown : 0;
	const shown = plan ? (hidden && lowestFirst ? [...items].sort(urgent) : items).slice(0, plan.shown) : [];
	const [before, after] = t("hub.n", { n: "|" }).split("|");
	return (
		<div
			ref={box}
			class={`meters is-${plan?.kind ?? "stack"}${large ? " large" : ""}${shown.some((m) => m.charging) ? " charging" : ""}${shown.some((m) => m.battery) ? " batteries" : ""}`}
			style={plan ? { "--cols": plan.cols, "--rows": plan.rows } : undefined}>
			{hidden > 0 && <span class="meters-more">+{hidden}</span>}
			{shown.map((m) => {
				const v = m.level === undefined || m.level === null ? null : Math.round(Math.min(100, Math.max(0, m.level)));
				const art = m.battery && plan?.kind === "stack" && DEVICE_ART[m.kind ?? ""];
				return (
					<div
						key={m.key}
						class={`meter${m.battery ? " battery" : ""}${art ? " drawn" : ""}${m.high ? " high" : ""}${m.off ? " off" : ""}${m.color ? " own" : ""}`}
						style={m.color && { "--c": m.color }}
						role="img"
						title={m.name}
						aria-label={`${m.name}, ${m.note ?? ""}${v === null ? "…" : t("hub.n", { n: v })}`}>
						{art && (
							<svg class="meter-art" viewBox="0 0 64 64" aria-hidden="true">
								{art}
							</svg>
						)}
						<span class="meter-head" aria-hidden="true">
							<Icon name={m.icon} size={18} />
							<span class="meter-name">{m.name}</span>
						</span>
						<span class="meter-value" data-fit aria-hidden="true">
							{v !== null && before && <small>{before}</small>}
							{v ?? "…"}
							{v !== null && after && <small>{after}</small>}
						</span>
						<span class="meter-track" aria-hidden="true">
							<span class="meter-well">
								<span class="meter-fill" style={{ transform: `translateX(${(v ?? 0) - 100}%)` }} />
							</span>
							{m.charging && <Icon name="bolt" size={14} />}
						</span>
					</div>
				);
			})}
		</div>
	);
}
