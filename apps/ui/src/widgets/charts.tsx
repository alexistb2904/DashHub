import { useLayoutEffect, useRef, useState } from "preact/hooks";
import { clockTime, locale, t } from "../core/i18n";
import { Icon } from "../core/icons";
import { resolve } from "../core/logic";
import { registerWidget, type WidgetProps } from "../core/registry";
import { live as state } from "../core/store";
import { Bar, Empty } from "./core";

export type Row = { label: string; value: number };

const read = (path?: string, data?: WidgetProps["data"]) => (path ? resolve(data ?? state.value, path) : undefined);
const pick = (item: any, key?: string) => (key ? resolve(item, key) : item);
const firstNumber = (item: object) => Object.values(item).find((v) => typeof v === "number");

// A list of numbers, a list of objects (label key x, value key y) or an object of label: value all become rows.
export function rowsOf(data: unknown, x = "", y = ""): Row[] {
	if (Array.isArray(data)) {
		return data.map((item, i) => {
			if (item === null || typeof item !== "object") return { label: String(i + 1), value: Number(item) || 0 };
			return { label: String(x ? (pick(item, x) ?? "") : i + 1), value: Number(y ? pick(item, y) : firstNumber(item)) || 0 };
		});
	}
	if (data && typeof data === "object") {
		return Object.entries(data).map(([label, v]) => ({ label, value: Number(v && typeof v === "object" ? pick(v, y) : v) || 0 }));
	}
	return [];
}

export function format(n: number | null | undefined, how = "compact", unit = "") {
	if (n === null || n === undefined || Number.isNaN(n)) return "…";
	const loc = locale();
	let text: string;
	if (how === "percent") text = (n / 100).toLocaleString(loc, { style: "percent", maximumFractionDigits: 1 });
	else if (how === "duration") {
		const s = Math.round(n),
			h = Math.floor(s / 3600),
			m = Math.floor((s % 3600) / 60);
		text = h ? t("hub.n_h_m", { h, m }) : m ? t("hub.n_min_s", { m, s: s % 60 }) : t("hub.n_s", { s });
	} else if (how === "minutes") {
		const m = Math.floor(Math.round(n) / 60),
			h = Math.floor(m / 60);
		text = h ? (m % 60 ? t("hub.n_h_m", { h, m: m % 60 }) : t("hub.n_h", { h })) : m || n <= 0 ? t("hub.n_min", { m }) : t("hub.under_a_minute");
	} else if (how === "full") text = n.toLocaleString(loc, { maximumFractionDigits: 2 });
	else text = n.toLocaleString(loc, { notation: "compact", maximumFractionDigits: Math.abs(n) < 1000 ? 2 : 1 });
	if (how === "duration" || how === "minutes") text = text.replace(/(\d) /g, "$1\u00a0");
	return unit ? `${text}\u00a0${unit}` : text;
}

export function nice(label: string) {
	if (/^([01]\d|2[0-3]):[0-5]\d$/.test(label)) return clockTime(label);
	if (!/^\d{4}-\d{2}-\d{2}/.test(label)) return label;
	const d = new Date(`${label.slice(0, 10)}T12:00:00`);
	return Number.isNaN(d.getTime()) ? label : d.toLocaleDateString(locale(), { day: "numeric", month: "short" });
}

const keysOf = (text?: string) =>
	(text ?? "")
		.split(",")
		.map((k) => k.trim())
		.filter(Boolean);

function Head({ w, value }: { w: WidgetProps["w"]; value?: string }) {
	return (
		<span class="chart-head">
			<span class="value-head">
				{w.icon && <Icon name={w.icon} size={18} />}
				<span>{w.label}</span>
			</span>
			{value && <span class="chart-now">{value}</span>}
		</span>
	);
}

function noData(w: WidgetProps["w"]) {
	const failed = w.path?.startsWith("api.") && state.value.api_status?.[w.path.split(".")[1]];
	if (failed && !failed.ok) return <Empty icon="alert" title={t("hub.api_request_failed")} hint={failed.error} />;
	return <Empty icon="chart" title={t("hub.no_data_yet")} hint={t("hub.choose_a_list_variable")} />;
}

function useWidth() {
	const ref = useRef<HTMLSpanElement>(null);
	const [width, setWidth] = useState(0);
	useLayoutEffect(() => {
		if (!ref.current) return;
		const watch = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width));
		watch.observe(ref.current);
		return () => watch.disconnect();
	}, []);
	return [ref, width] as const;
}

function line(values: number[], max: number, h = 40) {
	return values.map((v, i) => `${values.length > 1 ? (i / (values.length - 1)) * 100 : 50},${h - (Math.max(0, v) / max) * (h - 3)}`);
}

function Spark({ values, label }: { values: number[]; label: string }) {
	if (values.length < 2) return null;
	const xy = line(values, Math.max(...values) || 1, 24);
	return (
		<svg class="stat-spark" viewBox="0 0 100 24" preserveAspectRatio="none" role="img" aria-label={label}>
			<polygon class="graph-area" points={`0,24 ${xy.join(" ")} 100,24`} />
			<polyline class="graph-line" points={xy.join(" ")} />
		</svg>
	);
}

function Stat({ w, data }: WidgetProps) {
	const raw = read(w.path, data);
	const value = raw === undefined || raw === null || raw === "" ? null : Number(raw);
	const before = w.compare ? Number(read(w.compare, data)) : NaN;
	const delta = value !== null && before > 0 ? (value - before) / before : null;
	const good = delta !== null && (w.invert ? delta < 0 : delta > 0);
	const text = format(value, w.format, w.unit);
	const trend = w.trend ? rowsOf(read(w.trend, data), "", w.trendKey).map((r) => r.value) : [];
	return (
		<div class="stat">
			<span class="value-head">
				{w.icon && <Icon name={w.icon} size={18} />}
				<span>{w.label}</span>
			</span>
			<span class="stat-line">
				<span class="stat-value" data-fit>
					{text}
				</span>
				{delta !== null && Math.abs(delta) >= 0.0005 && (
					<span class={`stat-delta${w.neutral ? "" : good ? " up" : " down"}`} data-fit="0.75" title={t("hub.compared_with_the_period_before")}>
						<Icon name={delta > 0 ? "arrow-up" : "arrow-down"} size={14} />
						{Math.abs(delta).toLocaleString(locale(), { style: "percent", maximumFractionDigits: 0 })}
					</span>
				)}
			</span>
			<Spark values={trend} label={t("hub.name_over_time", { name: w.label || w.path })} />
		</div>
	);
}

function LineChart({ w, data }: WidgetProps) {
	const chartData = read(w.path, data);
	const keys = keysOf(w.valueKey);
	const series = (keys.length ? keys : [""]).map((k) => rowsOf(chartData, w.labelKey, k));
	const rows = series[0];
	if (!rows.length) return noData(w);
	const max = Math.max(...series.flat().map((r) => r.value), 0) || 1;
	const names = keysOf(w.names);
	const last = rows[rows.length - 1].value;
	return (
		<div class="chart">
			<Head w={w} value={format(last, w.format, w.unit)} />
			{series.length > 1 && (
				<span class="chart-legend">
					{series.map((_, i) => (
						<span key={i} class={`chart-key s${i}`}>
							{names[i] ?? keys[i]}
						</span>
					))}
				</span>
			)}
			<span class="chart-plot">
				<span class="chart-max">{format(max, w.format)}</span>
				<svg viewBox="0 0 100 40" preserveAspectRatio="none" role="img" aria-label={t("hub.name_over_time", { name: w.label || w.path })}>
					{series.map((s, i) => {
						const xy = line(
							s.map((r) => r.value),
							max
						);
						return (
							<g key={i} class={`s${i}`}>
								{w.area !== false && i === 0 && <polygon class="graph-area" points={`0,40 ${xy.join(" ")} 100,40`} />}
								<polyline class="graph-line" points={xy.join(" ")} />
							</g>
						);
					})}
				</svg>
			</span>
			<span class="chart-axis">
				<span>{nice(rows[0].label)}</span>
				<span>{nice(rows[rows.length - 1].label)}</span>
			</span>
		</div>
	);
}

function BarChart({ w, data }: WidgetProps) {
	const [box, width] = useWidth();
	const rows = rowsOf(read(w.path, data), w.labelKey, w.valueKey).slice(-Math.min(Number(w.max) || 30, width ? Math.max(1, Math.floor((width + 2) / 5)) : 99));
	if (!rows.length) return noData(w);
	const step = Math.ceil(rows.length / Math.max(1, Math.floor(width / 52)));
	const max = Math.max(...rows.map((r) => r.value), 0) || 1;
	const total = rows.reduce((n, r) => n + r.value, 0);
	return (
		<div class="chart">
			<Head w={w} value={w.hideTotal ? undefined : format(total, w.format, w.unit)} />
			<span class={`chart-bars${step === 1 ? " dense" : ""}`} ref={box} role="list" aria-label={w.label || w.path}>
				{rows.map((r, i) => (
					<span key={i} class="chart-col" role="listitem" aria-label={`${nice(r.label)}: ${format(r.value, w.format, w.unit)}`}>
						<span class="chart-col-value">{format(r.value, w.format)}</span>
						<span class="chart-col-bar" style={{ height: `${(Math.max(0, r.value) / max) * 100}%` }} />
						<span class="chart-col-label">{(rows.length - 1 - i) % step ? "\u00a0" : nice(r.label)}</span>
					</span>
				))}
			</span>
		</div>
	);
}

function top(rows: Row[], count: number) {
	const sorted = [...rows].filter((r) => r.value > 0).sort((a, b) => b.value - a.value);
	if (sorted.length <= count) return sorted;
	const rest = sorted.slice(count - 1).reduce((n, r) => n + r.value, 0);
	return [...sorted.slice(0, count - 1), { label: t("hub.others"), value: rest }];
}

function PieChart({ w, data }: WidgetProps) {
	const rows = top(rowsOf(read(w.path, data), w.labelKey, w.valueKey), Math.max(2, Number(w.max) || 5));
	const total = rows.reduce((n, r) => n + r.value, 0);
	if (!total) return noData(w);
	const donut = w.donut !== false;
	const colorAt = (label: string, index: number) => {
		const colorKey = (data?.categoryKeys as Record<string, string> | undefined)?.[label];
		if (!colorKey) return index;
		let hash = 0;
		for (const char of colorKey) hash = (hash * 31 + char.charCodeAt(0)) >>> 0;
		return hash % 6;
	};
	const r = donut ? 40 : 25;
	let at = 0;
	return (
		<div class="pie">
			{w.label && <Head w={w} />}
			<span class="pie-body">
				<span class="pie-dial">
					<svg viewBox="0 0 100 100" role="img" aria-label={rows.map((x) => `${x.label} ${format((x.value / total) * 100, "percent")}`).join(", ")}>
						{rows.map((x, i) => {
							const share = (x.value / total) * 100;
							const slice = (
								<circle
									key={i}
									class={`pie-slice s${colorAt(x.label, i)}`}
									cx="50"
									cy="50"
									r={r}
									pathLength="100"
									stroke-width={donut ? 16 : 50}
									stroke-dasharray={`${share} ${100 - share}`}
									stroke-dashoffset={-at}
								/>
							);
							at += share;
							return slice;
						})}
					</svg>
					{donut && <span class="pie-total">{format(total, w.format)}</span>}
				</span>
				<span class="pie-legend">
					{rows.map((x, i) => (
						<span key={i} class={`chart-key s${colorAt(x.label, i)}`}>
							<span class="pie-name">{nice(x.label)}</span>
							<span class="pie-share">{format((x.value / total) * 100, "percent")}</span>
						</span>
					))}
				</span>
			</span>
		</div>
	);
}

function Ranks({ w, data, funnel }: WidgetProps & { funnel?: boolean }) {
	let rows = rowsOf(read(w.path, data), w.labelKey, w.valueKey);
	if (!funnel) rows = rows.sort((a, b) => b.value - a.value);
	rows = rows.slice(0, Number(w.max) || (funnel ? 8 : 5));
	if (!rows.length) return noData(w);
	const base = funnel ? rows[0].value : Math.max(...rows.map((r) => r.value));
	const total = rows.reduce((n, r) => n + r.value, 0);
	const share = (v: number) => format((funnel ? v / (base || 1) : v / (total || 1)) * 100, "percent");
	return (
		<div class="ranks">
			{w.label && <Head w={w} />}
			<div class="bars">
				{rows.map((r, i) => (
					<Bar
						key={i}
						label={nice(r.label) || "…"}
						alert={2}
						ratio={base ? r.value / base : 0}
						text={w.share === false ? format(r.value, w.format, w.unit) : `${format(r.value, w.format, w.unit)} · ${share(r.value)}`}
						short={format(r.value, w.format)}
					/>
				))}
			</div>
		</div>
	);
}

const moveDays = (date: Date, count: number) => new Date(date.getFullYear(), date.getMonth(), date.getDate() + count, 12);
const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

function Heatmap({ w, data }: WidgetProps) {
	const rows = rowsOf(read(w.path, data), w.labelKey || "day", w.valueKey);
	const byDay = new Map(rows.map((r) => [r.label.slice(0, 10), r.value]));
	const [box, width] = useWidth();
	const weeks = Math.min(53, Math.max(4, Number(w.weeks) || 16));
	const today = typeof data?.today === "string" && /^\d{4}-\d{2}-\d{2}$/.test(data.today) ? new Date(`${data.today}T12:00:00`) : moveDays(new Date(), 0);
	const start = moveDays(today, -((weeks - 1) * 7 + ((today.getDay() + 6) % 7)));
	const cells = Array.from({ length: weeks * 7 }, (_, i) => {
		const d = moveDays(start, i);
		return { day: iso(d), value: byDay.get(iso(d)) ?? 0, future: d > today };
	});
	const max = Math.max(...cells.map((c) => c.value), 0);
	const total = cells.reduce((n, c) => n + c.value, 0);
	const shown = width ? Math.min(weeks, Math.max(1, Math.floor((width + 3) / 9))) : weeks;
	return (
		<div class="heat">
			<Head w={w} value={format(total, w.format, w.unit)} />
			<span class="heat-grid" ref={box} style={{ "--weeks": shown }} role="img" aria-label={t("hub.name_over_time", { name: w.label || w.path })}>
				{cells.slice((weeks - shown) * 7).map((c) => (
					<span
						key={c.day}
						class={`heat-cell${c.future ? " future" : ""}`}
						title={`${nice(c.day)}: ${format(c.value, w.format, w.unit)}`}
						style={{ "--v": max ? Math.ceil((c.value / max) * 4) / 4 : 0 }}
					/>
				))}
			</span>
		</div>
	);
}

function Goal({ w, data }: WidgetProps) {
	const raw = read(w.path, data);
	const value = raw === undefined || raw === null ? null : Number(raw);
	const goal = Number(w.goal) || 100;
	const ratio = value === null ? 0 : Math.min(1, Math.max(0, value / goal));
	return (
		<div class={`goal${ratio >= 1 ? " done" : ""}`} role="img" aria-label={`${w.label || w.path}: ${format(value, w.format, w.unit)} / ${format(goal, w.format, w.unit)}`}>
			<span class="goal-dial" aria-hidden="true">
				<svg viewBox="0 0 100 100">
					<circle cx="50" cy="50" r="42" pathLength="100" />
					{ratio > 0 && <circle class="goal-fill" cx="50" cy="50" r="42" pathLength="100" stroke-dasharray={`${ratio * 100} 100`} />}
				</svg>
				<span class="goal-pct" data-fit>
					{format(ratio * 100, "percent")}
				</span>
			</span>
			<span class="goal-text" aria-hidden="true">
				<span class="value-head">
					{w.icon && <Icon name={w.icon} size={18} />}
					<span>{w.label}</span>
				</span>
				<span class="goal-value" data-fit>
					{format(value, w.format, w.unit)}
				</span>
				<span class="goal-of">{t("hub.of_goal", { goal: format(goal, w.format, w.unit) })}</span>
			</span>
		</div>
	);
}

registerWidget("stat", Stat);
registerWidget("linechart", LineChart);
registerWidget("barchart", BarChart);
registerWidget("piechart", PieChart);
registerWidget("ranking", (p) => <Ranks {...p} />);
registerWidget("funnel", (p) => <Ranks {...p} funnel />);
registerWidget("heatmap", Heatmap);
registerWidget("goal", Goal);

(window as any).DashHub.formatMetric = format;
