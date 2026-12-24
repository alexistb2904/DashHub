import { useLayoutEffect, useRef, useState } from "preact/hooks";
import { locale, t } from "../core/i18n";
import { Icon } from "../core/icons";
import { registerWidget, type WidgetProps } from "../core/registry";
import { live as state } from "../core/store";
import { Bar, Empty } from "./core";

type App = { name: string; cpu: number; ram_mb: number; count: number };

const number = (n: number, digits = 0) => n.toLocaleString(locale(), { minimumFractionDigits: digits, maximumFractionDigits: digits });
export const megabytes = (n: number) => (n >= 1024 ? t("hub.n_gb", { n: number(n / 1024, 1) }) : t("hub.n_mb", { n: number(n) }));
const percent = (n?: number) => t("hub.n", { n: n === undefined || n === null ? "…" : number(n, n < 10 && !Number.isInteger(n) ? 1 : 0) });
const appName = (name: string) => name.replace(/\.exe$/i, "");

function useSize() {
	const ref = useRef<HTMLSpanElement>(null);
	const [size, setSize] = useState({ width: 0, height: 0 });
	useLayoutEffect(() => {
		const el = ref.current;
		if (!el) return;
		const watch = new ResizeObserver(([entry]) => {
			const { width, height } = entry.contentRect;
			setSize((old) => (old.width === width && old.height === height ? old : { width, height }));
		});
		watch.observe(el);
		return () => watch.disconnect();
	}, []);
	return [ref, size] as const;
}

function Head({ icon, title, value }: { icon: string; title: string; value?: string }) {
	return (
		<span class="chart-head">
			<span class="value-head">
				<Icon name={icon} size={18} />
				<span>{title}</span>
			</span>
			{value && <span class="chart-now">{value}</span>}
		</span>
	);
}

function SystemTop({ w, data }: WidgetProps) {
	const sys = (data ?? state.value).system ?? {};
	const memory = w.sort === "ram";
	const list: App[] = (memory ? sys.top_ram : sys.top_cpu) ?? [];
	const shown = list.slice(0, Math.min(10, Math.max(1, Number(w.rows) || 5)));
	const title = w.label || t(memory ? "hub.apps_by_memory" : "hub.apps_by_cpu");
	if (!shown.length) return <Empty icon="app" title={title} hint={t("hub.looking_at_running_apps")} />;
	const size = (a: App) => (memory ? a.ram_mb : a.cpu);
	const top = Math.max(...shown.map(size), memory ? 1 : 0.1);
	return (
		<div class="ranks apps">
			<Head icon={w.icon || "app"} title={title} value={percent(memory ? sys.ram : sys.cpu)} />
			<div class="bars">
				{shown.map((a) => (
					<Bar
						key={a.name}
						label={a.count > 1 ? `${appName(a.name)} ×${a.count}` : appName(a.name)}
						alert={2}
						ratio={size(a) / top}
						text={memory ? `${megabytes(a.ram_mb)} · ${percent(a.cpu)}` : `${percent(a.cpu)} · ${megabytes(a.ram_mb)}`}
						short={memory ? megabytes(a.ram_mb) : percent(a.cpu)}
					/>
				))}
			</div>
		</div>
	);
}

export function corePlan(count: number, width: number, height: number) {
	let best = { rows: 1, cols: Math.max(1, count), score: -1 };
	for (let rows = 1; rows <= Math.min(count, 8); rows++) {
		const cols = Math.ceil(count / rows);
		const score = Math.min(width / cols, height / rows / 1.6) * (count / (rows * cols));
		if (score > best.score + 0.5) best = { rows, cols, score };
	}
	return best;
}

function SystemCores({ w, data }: WidgetProps) {
	const sys = (data ?? state.value).system ?? {};
	const loads: number[] = sys.cores_load?.length ? sys.cores_load : Array.from({ length: Math.max(1, Number(sys.cores) || 1) }, () => 0);
	const [box, size] = useSize();
	const plan = corePlan(loads.length, size.width, size.height);
	const busiest = sys.core_max ?? Math.max(...loads);
	const title = w.label || t("hub.cpu_cores");
	return (
		<div class="ranks cores">
			<Head icon={w.icon || "cpu"} title={title} value={percent(sys.cpu)} />
			<span
				class="core-grid"
				ref={box}
				style={{ "--cols": plan.cols, "--rows": plan.rows }}
				role="img"
				aria-label={t("hub.cores_busiest_n", { count: loads.length, n: percent(busiest) })}>
				{loads.map((v, i) => (
					<span
						key={i}
						class={`core${v >= 85 ? " high" : ""}`}
						title={`${t("hub.core_n", { n: i + 1 })}, ${percent(v)}`}
						style={{ "--v": Math.min(100, Math.max(0, v)) / 100 }}
					/>
				))}
			</span>
		</div>
	);
}

registerWidget("system.top", SystemTop);
registerWidget("system.cores", SystemCores);
