// Every widget on mock data, at several sizes, laid out like a page of the real deck. Query: only, skip, variant (full|long|empty), sizes, theme=light, ts=s|l|xl, editing=1.
import { render } from "preact";
import "../src/styles/deck.css";
import "../src/editor/texts";
import "../src/core/fit";
import "../src/widgets/core";
import "../src/widgets/CustomHtml";
import "../src/widgets/Gallery";
import "../src/widgets/Mixer";
import "../src/widgets/OpenWindows";
import "../src/widgets/Video";
import "../src/widgets/Stack";
import "../src/widgets/charts";
import "../src/widgets/plot";
import "../src/widgets/pc";
import { applyAccent } from "../src/core/appearance";
import { Icon } from "../src/core/icons";
import { closeSheet, connect, editing, loadPlugins, sheet, type Page, type Widget, type WidgetMeta } from "../src/core/store";
import { check, summary } from "./checks";
import type { Fixture, MakeFixture } from "./fixture";
import "./debug.css";
import { allWidgets } from "../src/widgets/definitions";
import { PageGrid } from "../src/hub/PageGrid";

const q = new URLSearchParams(location.search);
const list = (key: string) => (q.get(key) ?? "").split(",").filter(Boolean);
const T = Math.floor(Date.now() / 1000);
const variant = q.get("variant") ?? "full";
const COLS = 16,
	ROWS = 10;
const LONG = "A very long name that never seems to end, Supercalifragilisticexpialidocious";

const demo = import.meta.glob("../../website/demo/capture/data.mjs", { eager: true }) as Record<string, { initialState: () => Record<string, unknown> }>;
const shots = import.meta.glob("../../website/demo/shots/*.json", { eager: true, import: "default" }) as Record<
	string,
	{ page: Page; state?: Record<string, unknown>; routes?: Record<string, unknown> }
>;
const made = import.meta.glob("./fixtures/*.ts", { eager: true, import: "default" }) as Record<string, MakeFixture>;
const idOf = (path: string) => path.match(/([\w-]+)\.\w+$/)![1];

const fixtures: Record<string, Fixture> = {};
for (const [path, shot] of Object.entries(shots)) {
	const widgets: Record<string, Record<string, unknown>> = {};
	for (const { id, x, y, w, h, requires, ...rest } of shot.page.widgets) widgets[rest.type] ??= rest;
	fixtures[idOf(path)] = { state: shot.state ?? {}, routes: shot.routes, widgets };
}
for (const [path, make] of Object.entries(made)) {
	const f = make(T),
		old = fixtures[idOf(path)];
	fixtures[idOf(path)] = old ? { ...f, state: { ...old.state, ...f.state }, routes: { ...old.routes, ...f.routes }, widgets: { ...old.widgets, ...f.widgets } } : f;
}

const mock: Record<string, unknown> = { ...(Object.values(demo)[0]?.initialState() ?? {}) };
for (const f of Object.values(fixtures)) Object.assign(mock, f.state);
for (const f of Object.values(fixtures)) {
	if (variant === "long" && f.long) Object.assign(mock, f.long);
	if (variant === "empty") {
		if (f.empty) Object.assign(mock, f.empty);
		else for (const key of Object.keys(f.state)) delete mock[key];
	}
}
const routes: Record<string, unknown> = Object.assign({}, ...Object.values(fixtures).map((f) => f.routes ?? {}));
const missing = new Set<string>();

const real = window.fetch.bind(window);
window.fetch = (input, init) => {
	const url = new URL(input instanceof Request ? input.url : String(input), location.href);
	if (url.origin !== location.origin || url.pathname === "/api/manifest" || !/^\/(p|api)\//.test(url.pathname)) return real(input, init);
	const known = url.pathname in routes;
	if (!known && url.pathname.startsWith("/p/")) missing.add(url.pathname);
	return Promise.resolve(
		new Response(JSON.stringify(known ? routes[url.pathname] : {}), {
			status: known || !url.pathname.startsWith("/p/") ? 200 : 404,
			headers: { "Content-Type": "application/json" },
		})
	);
};

function configOf(m: WidgetMeta): Record<string, unknown> {
	const config: Record<string, unknown> = Object.fromEntries(m.fields.filter((f) => f.default !== undefined).map((f) => [f.key, f.default]));
	for (const f of Object.values(fixtures)) Object.assign(config, f.widgets?.[m.type]);
	if (variant === "long" && typeof config.label === "string") config.label = LONG;
	if (q.get("ts")) config.textSize = q.get("ts");
	return config;
}

type Size = [name: string, w: number, h: number];
function sizesOf(m: WidgetMeta): Size[] {
	const all: Size[] = [
		["default", m.w, m.h],
		["tiny", 2, 2],
		["half", Math.max(2, Math.ceil(m.w / 2)), Math.max(2, Math.ceil(m.h / 2))],
		["wide", Math.min(COLS, m.w * 2), m.h],
		["tall", m.w, Math.min(ROWS, m.h * 2)],
		["full", COLS, ROWS],
	];
	const wanted = list("sizes");
	return all.filter(([name, w, h], i) => (!wanted.length || wanted.includes(name)) && all.findIndex(([, a, b]) => a === w && b === h) === i);
}

function pack(m: WidgetMeta, config: Record<string, unknown>): Page[] {
	const pages: { taken: boolean[][]; widgets: Widget[] }[] = [];
	const fits = (taken: boolean[][], x: number, y: number, w: number, h: number) => {
		if (x + w > COLS || y + h > ROWS) return false;
		for (let r = y; r < y + h; r++) for (let c = x; c < x + w; c++) if (taken[r]?.[c]) return false;
		return true;
	};
	for (const [name, w, h] of sizesOf(m)) {
		let spot: [number, number, (typeof pages)[number]] | null = null;
		for (const p of pages) {
			for (let y = 0; y < ROWS && !spot; y++) for (let x = 0; x < COLS && !spot; x++) if (fits(p.taken, x, y, w, h)) spot = [x, y, p];
			if (spot) break;
		}
		if (!spot) {
			pages.push({ taken: [], widgets: [] });
			spot = [0, 0, pages[pages.length - 1]];
		}
		const [x, y, p] = spot;
		for (let r = y; r < y + h; r++) for (let c = x; c < x + w; c++) (p.taken[r] ??= [])[c] = true;
		p.widgets.push({ ...config, id: `${m.type}~${name} ${w}x${h}`, type: m.type, x, y, w, h });
	}
	return pages.map((p, i) => ({ id: `${m.type}#${i}`, name: m.type, icon: "grid", cols: COLS / 2, rows: ROWS / 2, widgets: p.widgets }));
}

const never = { path: "dbg.never", op: "true" };
const STACK_PAGES: Page[] = [
	{
		id: "stack#empty",
		name: "stack",
		icon: "grid",
		cols: 8,
		rows: 5,
		widgets: [
			{ id: "stack~no children", type: "stack", x: 0, y: 0, w: 8, h: 10, children: [] },
			{ id: "clock~neighbour", type: "clock", x: 8, y: 0, w: 8, h: 5 },
			{ id: "button~below", type: "button", x: 8, y: 5, w: 8, h: 5, label: "Neighbour", icon: "mic" },
		],
	},
	{
		id: "stack#hidden",
		name: "stack",
		icon: "grid",
		cols: 8,
		rows: 5,
		widgets: [
			{ id: "button~left", type: "button", x: 0, y: 0, w: 6, h: 10, label: "Left neighbour", icon: "mic" },
			{ id: "stack~hidden children", type: "stack", x: 6, y: 0, w: 4, h: 10, children: [{ id: "kid", type: "clock", x: 0, y: 0, w: 4, h: 4, showWhen: never }] },
			{ id: "clock~right", type: "clock", x: 10, y: 0, w: 6, h: 10 },
		],
	},
];

function Frame({ page, note }: { page: Page; note?: string }) {
	return (
		<div class="dbg-frame" data-variant={variant} data-expect-empty={note ? "" : undefined}>
			<section class="page">
				<PageGrid page={page} />
			</section>
		</div>
	);
}

function SheetLayer() {
	const s = sheet.value;
	return s ? (
		<div class="sheet show" role="dialog">
			<s.component {...s.props} close={closeSheet} />
			<button class="sheet-close" aria-label="Close" onClick={closeSheet}>
				<Icon name="x" size={24} />
			</button>
		</div>
	) : null;
}

function Harness({ metas }: { metas: WidgetMeta[] }) {
	return (
		<>
			<header class="dbg-top">
				{metas.length} widgets, variant {variant}, {innerWidth}x{innerHeight}
				{q.get("theme") ? `, ${q.get("theme")}` : ""}
				{q.get("ts") ? `, text ${q.get("ts")}` : ""}
			</header>
			{(!list("only").length || list("only").includes("stack")) && (
				<section class="dbg-widget" data-type="stack-rule">
					<h2 class="dbg-head">Deck rule: an empty stack keeps its place</h2>
					{STACK_PAGES.map((p) => (
						<Frame key={p.id} page={p} note="stack" />
					))}
				</section>
			)}
			{metas.map((m) => (
				<section key={m.type} class="dbg-widget" data-type={m.type}>
					<h2 class="dbg-head">
						{m.type} <span>{m.label}</span>{" "}
						<span>
							default {m.w}x{m.h}
						</span>
					</h2>
					{pack(m, configOf(m)).map((p) => (
						<Frame key={p.id} page={p} />
					))}
				</section>
			))}
			<SheetLayer />
		</>
	);
}

await loadPlugins().catch(console.error);
editing.value = q.get("editing") === "1";
const only = list("only"),
	skip = list("skip");
const metas = allWidgets().filter((m) => m.type !== "dial" && (!only.length || only.some((o) => m.type.startsWith(o))) && !skip.some((s) => m.type.startsWith(s)));
const shown = {
	theme: { accent: "#86393f", ...(q.get("theme") === "light" && { mode: "light" }) },
	idle: { seconds: 0, level: 1 },
	pages: [...STACK_PAGES, ...metas.flatMap((m) => pack(m, configOf(m)))],
};
class FakeSource extends EventTarget {
	static CLOSED = 2;
	readyState = 1;
	onopen: (() => void) | null = null;
	onerror: (() => void) | null = null;
	constructor() {
		super();
		setTimeout(() => {
			this.onopen?.();
			for (const [type, data] of Object.entries({ deck: shown, state: mock })) this.dispatchEvent(new MessageEvent(type, { data: JSON.stringify(data) }));
		});
	}
	close() {}
}
Object.assign(window, { EventSource: FakeSource });
connect();
applyAccent("#86393f");
document.documentElement.style.setProperty("--dbg-w", `${innerWidth}px`);
document.documentElement.style.setProperty("--dbg-h", `${innerHeight}px`);
render(<Harness metas={metas} />, document.getElementById("app")!);
setTimeout(() => (document.body.dataset.ready = ""), 2500);
Object.assign(window, { dbg: { check, summary, missing, fixtures: Object.keys(fixtures) } });
