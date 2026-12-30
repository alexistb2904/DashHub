import { useEffect, useRef, useState } from "preact/hooks";
import { hourMinute, locale, t } from "../core/i18n";
import { resolve } from "../core/logic";
import { registerWidget, type WidgetProps } from "../core/registry";
import { aimOf, api, editing, live as state, pageIndex, shownPages } from "../core/store";
import { ChartHead, Empty } from "./core";
import { format, nice, noData, read } from "./numbers";
import { colorOf, namedColor, stepColor, stepsOf } from "./paints";
import { curve, keysOf, rowsOf, runsOf, ticksOf } from "./rows";
import { useShown } from "./useShown";

type Values = (number | null)[];
export type Line = { name: string; values: Values; color?: string };

const HEIGHT = 40;
const USED = 37;
const WIDTHS: Record<string, number> = { thin: 1, thick: 3 };
const READ_MS = 4000;

const numbers = (values: Values) => values.filter((v): v is number => v !== null);
const latest = (values: Values) => numbers(values).pop() ?? null;

export function useCursor(count: number, centred = false) {
	const [at, setAt] = useState<number | null>(null);
	const timer = useRef(0);
	useEffect(() => () => clearTimeout(timer.current), []);
	const move = (e: MouseEvent) => {
		if (editing.value || count < 2) return;
		const r = (e.currentTarget as HTMLElement).getBoundingClientRect();
		const x = (e.clientX - r.left) / r.width;
		clearTimeout(timer.current);
		setAt(Math.min(count - 1, Math.max(0, centred ? Math.floor(x * count) : Math.round(x * (count - 1)))));
	};
	return {
		at: at !== null && at < count ? at : null,
		watch: {
			onClick: (e: MouseEvent) => {
				move(e);
				timer.current = window.setTimeout(() => setAt(null), READ_MS);
			},
			onPointerMove: (e: PointerEvent) => e.pointerType === "mouse" && move(e),
			onPointerLeave: (e: PointerEvent) => e.pointerType === "mouse" && setAt(null),
		},
	};
}

function Legend({ lines, mode, at, fmt }: { lines: Line[]; mode?: string; at: number | null; fmt: (v: number | null) => string }) {
	const said = (values: Values) => {
		if (at !== null) return [[t("hub.stat_value"), values[at]]] as const;
		if (mode !== "stats") return mode === "last" ? ([["", latest(values)]] as const) : [];
		const seen = numbers(values);
		if (!seen.length) return [];
		return [
			[t("hub.stat_min"), Math.min(...seen)],
			[t("hub.stat_avg"), seen.reduce((a, b) => a + b, 0) / seen.length],
			[t("hub.stat_max"), Math.max(...seen)],
		] as const;
	};
	if (mode === "none" || (lines.length < 2 && !mode)) return null;
	return (
		<span class={`chart-legend${mode === "stats" ? " stats" : ""}`}>
			{lines.map((l, i) => (
				<span key={i} class={`chart-key s${i % 9}`} style={l.color && { "--c": l.color }}>
					<span class="chart-key-name">{l.name}</span>
					{said(l.values).map(([label, v], k) => (
						<b key={k}>
							{label && mode === "stats" && at === null && <small>{label}</small>}
							{fmt(v)}
						</b>
					))}
				</span>
			))}
		</span>
	);
}

export type PlotOptions = Record<string, any> & {
	shape?: string;
	area?: boolean;
	stroke?: string;
	points?: boolean;
	stack?: boolean;
	grid?: boolean;
	legend?: string;
	zero?: boolean;
	steps?: unknown;
};

type LinesProps = {
	w: PlotOptions;
	lines: Line[];
	top?: number;
	labelAt?: (i: number) => string;
	fmt: (v: number | null) => string;
	short: (v: number) => string;
	name: string;
	now?: string;
	bleed?: boolean;
};

export function Lines({ w, lines, top, labelAt, fmt, short, name, now, bleed }: LinesProps) {
	const count = Math.max(...lines.map((l) => l.values.length));
	const bars = w.shape === "bars";
	const { at, watch } = useCursor(count, bars);
	const stacked = w.stack && lines.length > 1;
	const sums = lines.map((l) => l.values);
	if (stacked) for (let i = 1; i < sums.length; i++) sums[i] = sums[i].map((v, k) => (v === null ? null : v + (sums[i - 1][k] ?? 0)));

	const all = numbers(sums.flat());
	const least = Math.min(...all),
		most = Math.max(...all);
	let lo = w.zero === false ? least : Math.min(0, least),
		hi = top || Math.max(most, lo);
	if (!Number.isFinite(lo)) lo = 0;
	if (!Number.isFinite(hi) || hi <= lo) hi = lo + 1;
	const ticks = w.grid ? ticksOf(lo, hi) : [];
	if (ticks.length) {
		lo = ticks[0];
		if (!top) hi = ticks[ticks.length - 1];
	}
	const ratio = (v: number) => Math.min(1, Math.max(0, (v - lo) / (hi - lo)));
	const y = (v: number) => HEIGHT - ratio(v) * USED;
	const up = (v: number) => `${(ratio(v) * USED * 100) / HEIGHT}%`;
	const x = (i: number) => (bars ? ((i + 0.5) / count) * 100 : count > 1 ? (i / (count - 1)) * 100 : 50);
	const floor = y(Math.max(lo, Math.min(0, hi)));

	const steps = stepsOf(w.steps);
	const only = lines.length === 1 ? lines[0] : undefined;
	const shown = only ? [{ ...only, color: stepColor(steps, at === null ? latest(only.values) : only.values[at]) ?? only.color }] : lines;
	const half = 36 / count;

	const draw = (l: Line, i: number) => {
		const values = sums[i],
			under = stacked && i ? sums[i - 1] : null;
		if (bars) {
			const d = values
				.map((v, k) =>
					v === null || l.values[k] === null ? "" : `M${x(k) - half} ${under ? y(under[k] ?? 0) : floor}V${y(v)}H${x(k) + half}V${under ? y(under[k] ?? 0) : floor}Z`
				)
				.join("");
			return <path class="graph-bars" d={d} />;
		}
		const spans = runsOf(values),
			runs = spans.map(([from, to]) => values.slice(from, to + 1).map((v, k): [number, number] => [x(from + k), y(v!)]));
		const path = (p: [number, number][]) => `M${p[0][0]} ${p[0][1]}${p.length > 1 ? curve(p, w.shape) : "h0"}`;
		const filled = w.area !== false && (stacked || i === 0);
		return (
			<>
				{filled &&
					runs.map((p, k) => {
						if (p.length < 2) return null;
						const back = under && p.map(([px], n): [number, number] => [px, y(under[spans[k][0] + n] ?? 0)]).reverse();
						const along = back && (w.shape === "steps" ? back.map(([px, py]) => `V${py}H${px}`).join("") : curve(back, w.shape));
						const close = back ? `L${back[0][0]} ${back[0][1]}${along}Z` : `V${floor}H${p[0][0]}Z`;
						return <path key={k} class="graph-area" d={path(p) + close} />;
					})}
				<path class="graph-line" d={runs.map(path).join("")} />
				{w.points && <path class="graph-points" d={runs.flatMap((p) => p.map(([px, py]) => `M${px} ${py}h0`)).join("")} />}
			</>
		);
	};

	const value = only ? (at === null ? (now ?? fmt(latest(only.values))) : fmt(only.values[at])) : !w.legend || w.legend === "none" ? now : undefined;
	const pointed = at === null ? "" : (labelAt?.(at) ?? "");
	const middle = count > 4 ? Math.floor((count - 1) / 2) : 0;
	return (
		<div class={`chart${bleed ? " bleed" : ""}`}>
			<ChartHead icon={w.icon} label={w.label || (bleed ? name : undefined)} value={value} />
			<Legend lines={shown} mode={w.legend} at={at} fmt={fmt} />
			<span class="chart-plot" style={{ "--sw": WIDTHS[w.stroke ?? ""] }}>
				{ticks.length > 0 ? (
					<span class="chart-ticks" aria-hidden="true">
						<b>{ticks.map(short).reduce((a, b) => (b.length > a.length ? b : a))}</b>
						{ticks
							.filter((v) => v <= hi)
							.map((v) => (
								<span key={v} style={{ bottom: up(v) }}>
									{short(v)}
								</span>
							))}
					</span>
				) : (
					!bleed && <span class="chart-max">{short(hi)}</span>
				)}
				<span class="chart-area" {...watch}>
					{ticks.map((v) => v <= hi && <i key={v} class="chart-rule" style={{ bottom: up(v) }} />)}
					<svg viewBox={`0 0 100 ${HEIGHT}`} preserveAspectRatio="none" role="img" aria-label={t("hub.name_over_time", { name })}>
						{shown.map((l, i) => (
							<g key={i} class={`s${i % 9}${l.color ? " own" : ""}`} style={l.color && { "--c": l.color }}>
								{draw(l, i)}
							</g>
						))}
					</svg>
					{steps.map((s) => s.value > lo && s.value <= hi && <i key={s.value} class="chart-step" style={{ bottom: up(s.value), "--c": s.color }} />)}
					{at !== null && <i class="chart-cursor" style={{ left: `${x(at)}%` }} />}
					{at !== null &&
						!bars &&
						shown.map(
							(l, i) => sums[i][at] !== null && <i key={i} class={`chart-dot s${i % 9}`} style={{ left: `${x(at)}%`, bottom: up(sums[i][at]!), "--c": l.color }} />
						)}
				</span>
			</span>
			{labelAt && (
				<span class={`chart-axis${pointed ? " pointed" : ""}`}>
					{pointed ? (
						<span>{pointed}</span>
					) : (
						<>
							<span>{labelAt(0)}</span>
							{w.grid && middle > 0 && <span class="chart-mid">{labelAt(middle)}</span>}
							{count > 1 && <span>{labelAt(count - 1)}</span>}
						</>
					)}
				</span>
			)}
		</div>
	);
}

function LineChart({ w, data }: WidgetProps) {
	const chartData = read(w.path, data);
	const keys = keysOf(w.valueKey),
		names = keysOf(w.names);
	const series = (keys.length ? keys : [""]).map((k) => rowsOf(chartData, w.labelKey, k));
	const rows = series[0];
	if (!rows.length) return noData(w);
	const lines = series.map((s, i) => {
		const name = names[i] ?? keys[i] ?? w.label ?? "";
		return { name, values: s.map((r) => r.value), color: colorOf(w, name, i) };
	});
	return (
		<Lines
			w={w}
			lines={lines}
			labelAt={(i) => nice(rows[i]?.label ?? "")}
			fmt={(v) => format(v, w.format, w.unit)}
			short={(v) => format(v, w.format)}
			name={w.label || w.path}
			now={format(rows[rows.length - 1].value, w.format, w.unit)}
		/>
	);
}

// ---- Readings the PC kept ----

const REFRESH: Record<string, number> = { "1h": 15, "6h": 60, "24h": 120, "7d": 600, "30d": 1800 };
type Kept = { from: number; to: number; step: number };
export type Past = Kept & { series: Record<string, Values> };
export type Changes = { from: number; to: number; lanes: Record<string, [number, unknown][]> };

/** What the PC kept of these variables. Null when it keeps nothing for this screen: an older server, the demo, a tile pinned to another machine. */
export function useKept<T extends Past | Changes>(w: WidgetProps["w"], route: string, paths: string[], period: string, box: { current: HTMLElement | null }): T | null | undefined {
	const [kept, setKept] = useState<T | null | undefined>(undefined);
	const shown = useShown(box);
	const here = !aimOf(w.machine || shownPages.value[pageIndex.value]?.machine);
	const query = here && REFRESH[period] && paths.length ? `/p/history/${route}?${new URLSearchParams([["period", period], ...paths.map((p) => ["path", p])])}` : "";
	useEffect(() => setKept(undefined), [query]);
	useEffect(() => {
		if (!query) return setKept(null);
		if (!shown) return;
		let on = true;
		let id = 0,
			missed = 0;
		const load = async () => {
			const answer = await api<T>("GET", query).catch(() => null);
			const got = answer && Object.keys("series" in answer ? answer.series : answer.lanes).length ? answer : null;
			if (!on) return;
			setKept((old) => got ?? old ?? null);
			// A tile just added is not in the page the PC knows yet.
			id = window.setTimeout(load, (!got && missed++ < 3 ? 5 : Math.max(REFRESH[period], got ? 0 : 60)) * 1000);
		};
		load();
		return () => {
			on = false;
			clearTimeout(id);
		};
	}, [query, shown]);
	return kept;
}

export function moment(seconds: number, span: number) {
	const date = new Date(seconds * 1000);
	if (span <= 86400) return hourMinute(date);
	const day = date.toLocaleDateString(locale(), { day: "numeric", month: "short" });
	return span <= 8 * 86400 ? `${day} ${hourMinute(date)}` : day;
}

const LIVE = 60;
const LIVE_EVERY = 2000;
const nameOf = (path: string) => path.split(".").pop()!.replace(/_/g, " ");
export const pathsOf = (w: WidgetProps["w"]) => [w.path, ...(Array.isArray(w.also) ? w.also : [])].filter((p, i, all): p is string => !!p && all.indexOf(p) === i).slice(0, 8);

function useLive(paths: string[], on: boolean, example: number, data: WidgetProps["data"]) {
	const [points, setPoints] = useState<number[][]>([]);
	const from = useRef(data);
	from.current = data;
	useEffect(() => {
		if (!on) return;
		const now = (path: string) => Number(resolve(from.current ?? state.peek(), path)) || 0;
		// The catalogue shows what the graph becomes after two minutes on a page.
		setPoints(
			paths.map((p, k) => (example ? Array.from({ length: LIVE - 1 }, (_, i) => (now(p) || example / (3 + k)) * (0.8 + 0.3 * Math.sin(i / 5 + k) * Math.cos(i / 11))) : []))
		);
		const sample = () => setPoints((all) => paths.map((p, k) => [...(all[k] ?? []).slice(1 - LIVE), now(p)]));
		sample();
		const id = setInterval(sample, LIVE_EVERY);
		return () => clearInterval(id);
	}, [paths.join(), on]);
	return points;
}

function Graph({ w, data }: WidgetProps) {
	const box = useRef<HTMLDivElement>(null);
	const paths = pathsOf(w);
	const fit = w.max === 0 || w.max === "0" || w.max === null || w.max === "";
	const top = fit ? undefined : Number(w.max) || 100;
	const kept = useKept<Past>(w, "series", data || w.example ? [] : paths, w.period ?? "", box);
	const points = useLive(paths, kept === null, w.example ? top || 100 : 0, data);
	const names = keysOf(w.names);
	const fmt = (v: number | null) => (v === null ? "…" : `${(Math.round(v * 10) / 10).toLocaleString(locale(), { maximumFractionDigits: 1 })} ${w.unit ?? ""}`.trim());
	const lines = paths.map((path, i) => {
		const name = names[i] ?? (paths.length > 1 ? nameOf(path) : w.label || path);
		const values: Values = kept ? (kept.series[path] ?? []) : [...(points[i] ?? []), ...Array(Math.max(0, LIVE - (points[i]?.length ?? 0))).fill(null)];
		return { name, values, color: colorOf(w, name, i) };
	});
	const now = data || !kept ? undefined : fmt(Number(read(w.path)) || 0);
	return (
		<div ref={box} class="chart-hold">
			{!paths.length ? (
				<Empty icon="chart" title={t("hub.no_data_yet")} hint={t("hub.choose_a_variable")} />
			) : kept !== undefined ? (
				<Lines
					w={w}
					lines={lines}
					top={top}
					labelAt={kept ? (i) => moment(kept.from + (i + 0.5) * kept.step, kept.to - kept.from) : undefined}
					fmt={fmt}
					short={(v) => format(v)}
					name={w.label || w.path}
					now={now}
					bleed={!kept && !w.grid}
				/>
			) : null}
		</div>
	);
}

// ---- States over time ----

const word = (v: unknown) => (v === true ? t("hub.state_on") : v === false ? t("hub.state_off") : v === null || v === undefined || v === "" ? "–" : String(v));

function Timeline({ w, data }: WidgetProps) {
	const box = useRef<HTMLDivElement>(null);
	const paths = (Array.isArray(w.paths) ? (w.paths as string[]) : []).slice(0, 12);
	const period = w.period || "24h";
	const kept = useKept<Changes>(w, "changes", data || w.example ? [] : paths, period, box);
	const names = keysOf(w.names);
	const now = Date.now() / 1000;
	const { from, to } = kept ?? { from: now - 86400, to: now };
	const example = (i: number): [number, unknown][] => Array.from({ length: 5 }, (_, k) => [from + ((to - from) * (k + (i % 3) / 4)) / 5, (k + i) % 2 === 0]);
	const lanes = paths.map((path, i) => {
		const said = kept?.lanes[path] ?? (w.example ? example(i) : [[from, read(path, data)] as [number, unknown]]);
		return { name: names[i] ?? nameOf(path), parts: said.map(([at, v], k) => ({ v, from: Math.max(at, from), to: said[k + 1]?.[0] ?? to })).filter((p) => p.to > p.from) };
	});
	const words = [...new Set(lanes.flatMap((l) => l.parts.map((p) => word(p.v))))];
	const place = (at: number) => ((at - from) / (to - from)) * 100;
	const paint = (v: unknown) => {
		if (v === null || v === undefined || v === "") return { class: "none" };
		const text = word(v),
			index = v === true ? 0 : v === false ? 5 : words.indexOf(text);
		const color = namedColor(w.colors, String(v)) ?? (typeof v === "number" ? stepColor(w.steps, v) : undefined) ?? colorOf(w, text, words.indexOf(text));
		return { class: `s${index % 9}`, style: color && { "--c": color } };
	};
	return (
		<div ref={box} class="chart-hold">
			{!paths.length ? (
				<Empty icon="chart" title={t("hub.no_data_yet")} hint={t("hub.choose_a_variable")} />
			) : kept === null && !data && !w.example ? (
				<Empty icon="chart" title={t("hub.no_data_yet")} hint={t("hub.nothing_kept")} />
			) : kept !== undefined ? (
				<div class="chart">
					{w.label && <ChartHead icon={w.icon} label={w.label} />}
					<span class="lanes">
						{lanes.map((l, i) => (
							<span key={i} class="lane">
								<span class="lane-name">{l.name}</span>
								<span class="lane-now">{word(l.parts[l.parts.length - 1]?.v)}</span>
								<span class="lane-track" role="img" aria-label={`${l.name}: ${l.parts.map((p) => `${moment(p.from, to - from)} ${word(p.v)}`).join(", ")}`}>
									{l.parts.map((p, k) => {
										const dress = paint(p.v),
											wide = place(p.to) - place(p.from);
										return (
											<i
												key={k}
												class={dress.class}
												title={`${word(p.v)}, ${moment(p.from, to - from)}`}
												style={{ ...(dress.style || {}), left: `${place(p.from)}%`, width: `${wide}%` }}
											/>
										);
									})}
								</span>
							</span>
						))}
					</span>
					<span class="chart-axis">
						{[0, 0.5, 1].map((p) => (
							<span key={p} class={p === 0.5 ? "chart-mid" : undefined}>
								{moment(from + (to - from) * p, to - from)}
							</span>
						))}
					</span>
				</div>
			) : null}
		</div>
	);
}

registerWidget("linechart", LineChart);
registerWidget("graph", Graph);
registerWidget("timeline", Timeline);
