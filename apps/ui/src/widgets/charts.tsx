import { useRef } from "preact/hooks";
import { inkOn } from "../core/appearance";
import { locale, t } from "../core/i18n";
import { Icon } from "../core/icons";
import { registerWidget, type WidgetProps } from "../core/registry";
import { Bar, ChartHead, ValueHead } from "./core";
import { format, nice, noData, read } from "./numbers";
import { colorOf, stepColor, stepsOf } from "./paints";
import { useCursor, useKept, type Past } from "./plot";
import { curve, keysOf, rowsOf, tableOf, ticksOf, type Row, guess } from "./rows";
import { useSize } from "./useSize";

const own = (color?: string) => color && { "--c": color };
const filled = (color?: string) => color && { "--c": color, "--text": inkOn(color), "--text-2": inkOn(color) };

function Spark({ values, label }: { values: number[]; label: string }) {
	if (values.length < 2) return null;
	const least = Math.min(...values, 0),
		span = (Math.max(...values) || 1) - least || 1;
	const xy = values.map((v, i) => `${(i / (values.length - 1)) * 100},${24 - ((v - least) / span) * 21}`);
	return (
		<svg class="stat-spark" viewBox="0 0 100 24" preserveAspectRatio="none" role="img" aria-label={label}>
			<polygon class="graph-area" points={`0,24 ${xy.join(" ")} 100,24`} />
			<polyline class="graph-line" points={xy.join(" ")} />
		</svg>
	);
}

function Stat({ w, data }: WidgetProps) {
	const box = useRef<HTMLDivElement>(null);
	const kept = useKept<Past>(w, "series", w.path && !data ? [w.path] : [], w.period ?? "", box);
	const past = (kept?.series[w.path] ?? []).filter((v): v is number => v !== null);
	const raw = read(w.path, data);
	const value = raw === undefined || raw === null || raw === "" ? null : Number(raw);
	const before = w.compare ? Number(read(w.compare, data)) : (past[0] ?? NaN);
	const delta = value !== null && before > 0 ? (value - before) / before : null;
	const good = delta !== null && (w.invert ? delta < 0 : delta > 0);
	const text = format(value, w.format, w.unit);
	const trend = w.trend ? rowsOf(read(w.trend, data), "", w.trendKey).map((r) => r.value) : past;
	const color = stepColor(w.steps, value);
	const full = !!color && w.paint === "background";
	return (
		<div ref={box} class={`stat${color ? (full ? " filled" : " painted") : ""}`} style={full ? filled(color) : own(color)}>
			<ValueHead icon={w.icon}>{w.label}</ValueHead>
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

function BarChart({ w, data }: WidgetProps) {
	const [box, { width }] = useSize();
	const keys = keysOf(w.valueKey),
		names = keysOf(w.names);
	const list = read(w.path, data);
	const most = -Math.min(Number(w.max) || 30, width ? Math.max(1, Math.floor((width + 2) / 5)) : 99);
	const series = (keys.length ? keys : [""]).map((k) => rowsOf(list, w.labelKey, k).slice(most));
	const rows = series[0];
	const { at, watch } = useCursor(rows.length, true);
	if (!rows.length) return noData(w);
	const many = series.length > 1,
		stacked = many && w.stack;
	const step = Math.ceil(rows.length / Math.max(1, Math.floor(width / 52)));
	const sum = (i: number) => series.reduce((n, s) => n + Math.max(0, s[i]?.value ?? 0), 0);
	const highest = Math.max(...(stacked ? rows.map((_, i) => sum(i)) : series.flat().map((r) => r.value)), 0) || 1;
	const steps = stepsOf(w.steps);
	const ticks = w.grid ? ticksOf(0, highest) : [];
	const max = ticks.length ? ticks[ticks.length - 1] : highest;
	const total = rows.reduce((n, _, i) => n + (many ? sum(i) : rows[i].value), 0);
	const nameOf = (k: number) => names[k] ?? keys[k];
	const paint = (r: Row, i: number, k: number) =>
		many ? colorOf(w, nameOf(k), k) : (stepColor(steps, r.value) ?? colorOf(w, nice(r.label), i) ?? colorOf({ colors: w.colors }, r.label, i));
	const said = (r?: Row) => format(r?.value ?? null, w.format, w.unit);
	const headline = at === null ? (w.hideTotal ? undefined : format(total, w.format, w.unit)) : many ? nice(rows[at].label) : `${nice(rows[at].label)} · ${said(rows[at])}`;
	return (
		<div class="chart">
			<ChartHead icon={w.icon} label={w.label} value={headline} />
			{many && w.legend !== "none" && (
				<span class="chart-legend">
					{series.map((s, k) => (
						<span key={k} class={`chart-key s${k % 9}`} style={own(colorOf(w, nameOf(k), k))}>
							<span class="chart-key-name">{nameOf(k)}</span>
							{at !== null && <b>{said(s[at])}</b>}
						</span>
					))}
				</span>
			)}
			<span
				class={`chart-bars${step === 1 ? " dense" : ""}${w.grid ? " ruled" : ""}${many ? (stacked ? " stacked" : " grouped") : ""}`}
				ref={box}
				role="list"
				aria-label={w.label || w.path}
				style={w.grid && { gridTemplateColumns: `repeat(${rows.length}, minmax(0, 1fr))` }}
				{...watch}>
				{ticks.length > 0 && (
					<span class="chart-rules" aria-hidden="true">
						{ticks.map((v) => (
							<i key={v} class="chart-rule" style={{ bottom: `${(v / max) * 100}%` }}>
								{v > 0 && <span>{format(v, w.format)}</span>}
							</i>
						))}
					</span>
				)}
				{rows.map((r, i) => (
					<span
						key={i}
						class={`chart-col${at === i ? " pointed" : ""}`}
						style={{ "--i": i + 1 }}
						role="listitem"
						aria-label={`${nice(r.label)}: ${series.map((s, k) => `${many ? `${nameOf(k)} ` : ""}${said(s[i])}`).join(", ")}`}>
						<span class="chart-col-value">{format(stacked ? sum(i) : r.value, w.format)}</span>
						{many ? (
							<span class="chart-col-group">
								{series.map((s, k) => (
									<span
										key={k}
										class={`chart-col-bar s${k % 9}`}
										style={{ height: `${(Math.max(0, s[i]?.value ?? 0) / max) * 100}%`, "--c": colorOf(w, nameOf(k), k) }}
									/>
								))}
							</span>
						) : (
							<span class={`chart-col-bar${paint(r, i, 0) ? " own" : ""}`} style={{ height: `${(Math.max(0, r.value) / max) * 100}%`, "--c": paint(r, i, 0) }} />
						)}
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
		if (!colorKey) return index % 9;
		let hash = 0;
		for (const char of colorKey) hash = (hash * 31 + char.charCodeAt(0)) >>> 0;
		return hash % 6;
	};
	const paint = (label: string, i: number) => own(colorOf(w, label, colorAt(label, i)));
	const r = donut ? 40 : 25;
	let at = 0;
	return (
		<div class="pie">
			{w.label && <ChartHead icon={w.icon} label={w.label} />}
			<span class="pie-body">
				<span class={`pie-dial${w.legend === "value" || w.legend === "both" ? " beside" : ""}`}>
					<svg viewBox="0 0 100 100" role="img" aria-label={rows.map((x) => `${x.label} ${format((x.value / total) * 100, "percent")}`).join(", ")}>
						{rows.map((x, i) => {
							const share = (x.value / total) * 100;
							const slice = (
								<circle
									key={i}
									class={`pie-slice s${colorAt(x.label, i)}`}
									style={paint(x.label, i)}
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
					{donut && <span class="pie-total">{format(total, w.format, w.unit)}</span>}
				</span>
				{w.legend !== "none" && (
					<span class="pie-legend">
						{rows.map((x, i) => (
							<span key={i} class={`chart-key s${colorAt(x.label, i)}`} style={paint(x.label, i)}>
								<span class="pie-name">{nice(x.label)}</span>
								<span class="pie-share">
									{w.legend === "value" || w.legend === "both" ? format(x.value, w.format, w.unit) : ""}
									{w.legend === "both" ? " · " : ""}
									{w.legend === "value" ? "" : format((x.value / total) * 100, "percent")}
								</span>
							</span>
						))}
					</span>
				)}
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
			{w.label && <ChartHead icon={w.icon} label={w.label} />}
			<div class="bars">
				{rows.map((r, i) => (
					<Bar
						key={i}
						label={nice(r.label) || "…"}
						alert={2}
						ratio={base ? r.value / base : 0}
						text={w.share === false ? format(r.value, w.format, w.unit) : `${format(r.value, w.format, w.unit)} · ${share(r.value)}`}
						short={format(r.value, w.format)}
						color={stepColor(w.steps, r.value) ?? colorOf(w, r.label, i)}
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
	const [box, { width }] = useSize();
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
			<ChartHead icon={w.icon} label={w.label} value={format(total, w.format, w.unit)} />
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
	const color = stepColor(w.steps, value);
	return (
		<div
			class={`goal${ratio >= 1 ? " done" : ""}${color ? " own" : ""}`}
			style={color && { "--c": color }}
			role="img"
			aria-label={`${w.label || w.path}: ${format(value, w.format, w.unit)} / ${format(goal, w.format, w.unit)}`}>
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
				<ValueHead icon={w.icon}>{w.label}</ValueHead>
				<span class="goal-value" data-fit>
					{format(value, w.format, w.unit)}
				</span>
				<span class="goal-of">{t("hub.of_goal", { goal: format(goal, w.format, w.unit) })}</span>
			</span>
		</div>
	);
}

const cellText = (v: unknown) =>
	v === true
		? "✓"
		: v === false
			? "–"
			: v === null || v === undefined
				? ""
				: typeof v === "number"
					? v.toLocaleString(locale(), { maximumFractionDigits: 2 })
					: typeof v === "object"
						? JSON.stringify(v)
						: nice(String(v));

function Table({ w, data }: WidgetProps) {
	const { columns, rows } = tableOf(read(w.path, data), w.columns, Math.min(Number(w.max) || 20, 200));
	if (!rows.length) return noData(w);
	const isNumber = columns.map((_, k) => rows.some((r) => typeof r[k] === "number") && rows.every((r) => typeof r[k] === "number" || r[k] == null));
	const highest = columns.map((_, k) => (isNumber[k] ? Math.max(...rows.map((r) => Number(r[k]) || 0)) : 0));
	const cell = (v: unknown, k: number) => {
		const color = (typeof v === "number" ? stepColor(w.steps, v) : undefined) ?? colorOf({ colors: w.colors }, String(v ?? ""), 0);
		const bar = w.cells === "bars" && isNumber[k] && highest[k] > 0;
		return (
			<td
				key={k}
				class={`${isNumber[k] ? "number" : ""}${bar ? " bar" : color ? (w.cells === "fill" ? " fill" : " ink") : ""}`}
				style={w.cells === "fill" ? filled(color) : own(color)}>
				{bar && <i style={{ width: `${(Math.max(0, Number(v) || 0) / highest[k]) * 100}%` }} />}
				<span>{cellText(v)}</span>
			</td>
		);
	};
	return (
		<div class="chart">
			{w.label && <ChartHead icon={w.icon} label={w.label} />}
			<div class="data-table">
				<table>
					{w.header !== false && (
						<thead>
							<tr>
								{columns.map((c, k) => (
									<th key={k} scope="col" class={isNumber[k] ? "number" : ""}>
										{c.title}
									</th>
								))}
							</tr>
						</thead>
					)}
					<tbody>
						{rows.map((r, i) => (
							<tr key={i}>{r.map(cell)}</tr>
						))}
					</tbody>
				</table>
			</div>
		</div>
	);
}

function StatusGrid({ w, data }: WidgetProps) {
	const list = read(w.path, data);
	const found = guess(list);
	const { rows } = tableOf(list, [{ key: w.labelKey || found.name }, { key: w.valueKey || found.value }], Math.min(Number(w.max) || 24, 100));
	if (!rows.length) return noData(w);
	return (
		<div class="chart">
			{w.label && <ChartHead icon={w.icon} label={w.label} />}
			<div class="status-grid" role="list">
				{rows.map(([name, v], i) => {
					const text = typeof v === "number" ? format(v, w.format, w.unit) : v === true ? t("hub.state_on") : v === false ? t("hub.state_off") : String(v ?? "–");
					const label = String(name ?? "") || String(i + 1);
					const color = (typeof v === "number" ? stepColor(w.steps, v) : undefined) ?? colorOf({ colors: w.colors }, String(v ?? ""), i) ?? colorOf(w, label, i);
					return (
						<span
							key={i}
							role="listitem"
							class={`status-cell${color ? (w.paint === "text" ? " painted" : " filled") : ""}`}
							style={w.paint === "text" ? own(color) : filled(color)}>
							<span class="status-name">{label}</span>
							<b>{text}</b>
						</span>
					);
				})}
			</div>
		</div>
	);
}

registerWidget("stat", Stat);
registerWidget("barchart", BarChart);
registerWidget("piechart", PieChart);
registerWidget("ranking", (p) => <Ranks {...p} />);
registerWidget("funnel", (p) => <Ranks {...p} funnel />);
registerWidget("heatmap", Heatmap);
registerWidget("goal", Goal);
registerWidget("table", Table);
registerWidget("statusgrid", StatusGrid);

Object.assign((window as any).DashHub, { formatMetric: format, colorOf, curve });
