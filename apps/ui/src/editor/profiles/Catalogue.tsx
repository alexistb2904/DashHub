import { signal } from "@preact/signals";
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "preact/hooks";
import { locale, t } from "../../core/i18n";
import { Icon, ICONS } from "../../core/icons";
import { testAll, type State } from "../../core/logic";
import { appName, dotsSide, navOf, type Profile } from "../../core/profiles";
import { accentOf, api, backdrop, borrowWidgets, deck, lent, light, loadPlugins, pageIndex, paint, plugins, sample, say, setIn, shownLook, state, type Page, type Widget } from "../../core/store";
import { NavDots, OPENS, PageGrid } from "../../hub/Deck";
import { LAST_EXTENSION } from "../extensions/Extensions";
import { asGrid } from "../../core/layout/desktop";
import { addBlocks, currentPage, dialog, isDesktop, mutate, selected as selectedTile, tilesOf, undo } from "../model/model";
import { attachAutomations } from "../automations/packAutomations";
import { blocking, TEMPLATES, usesOf } from "../automations/templates";
import { Modal, Switch } from "../controls/ui";

export type Need = { id: string; name: string; installed: boolean; enabled: boolean; setup: boolean };
export type Template = { id: string; name: string; description: string; icon: string; tags: string[]; needs: Need[]; page: Page };
export type Pack = { id: string; name: string; description: string; icon: string; pages: string[]; more: string[]; match: number; found?: string[]; program?: boolean; minimal?: boolean; autos?: string[]; opens?: { text: string; names: string[] } };
export type CatalogueData = { profiles: Pack[]; templates: Template[] };
export type Pick = { templates: string[]; pack?: string };

const HUB = { w: 1024, h: 600 };

export function useCatalogue() {
	const [data, setData] = useState<CatalogueData | null>(null);
	const [error, setError] = useState("");
	const [attempt, setAttempt] = useState(0);
	useEffect(() => {
		const request = new AbortController();
		api<CatalogueData>("GET", "/api/admin/catalogue", undefined, request.signal).then(setData, (e) => {
			if (!request.signal.aborted) setError((e as Error).message);
		});
		return () => request.abort();
	}, [attempt]);
	return {
		data,
		error,
		retry: () => {
			setError("");
			setAttempt(attempt + 1);
		},
	};
}

export function forYou(data: CatalogueData) {
	const everyday = data.profiles.find((p) => p.id === "everyday") ?? data.profiles[0];
	const found = data.profiles.filter((p) => p !== everyday && p.match > 0).sort((a, b) => b.match - a.match);
	return [...[everyday, ...found.filter((p) => !p.program)].filter(Boolean).slice(0, 3), ...found.filter((p) => p.program).slice(0, 2)];
}

/* ---- Drawing of a page */

const W = 940,
	H = 576,
	GAP = 8;

const box = (x: number, y: number, w: number, h: number, round: number) => {
	const r = Math.min(round, w / 2, h / 2);
	return `M${x + r} ${y}h${w - 2 * r}a${r} ${r} 0 0 1 ${r} ${r}v${h - 2 * r}a${r} ${r} 0 0 1 ${-r} ${r}h${2 * r - w}a${r} ${r} 0 0 1 ${-r} ${-r}v${2 * r - h}a${r} ${r} 0 0 1 ${r} ${-r}z`;
};
const GRIDS = new Set(["scenes", "soundboard", "controls", "library", "shelf", "speakers", "rooms"]);
const PICTURES = new Set(["monitor", "camera", "live"]);
const round = (x: number, y: number, r: number) => `M${x - r} ${y}a${r} ${r} 0 1 0 ${2 * r} 0a${r} ${r} 0 1 0 ${-2 * r} 0`;

function draw(page: Page) {
	const stepX = (W + GAP) / (page.cols * 2),
		stepY = (H + GAP) / (page.rows * 2);
	const d = { tile: "", soft: "", bold: "", tint: "", track: "", line: "" };
	const painted: { fill: string; d: string }[] = [];
	const words: { x: number; y: number; size: number; text: string }[] = [];
	const icons: { name: string; x: number; y: number; size: number }[] = [];
	for (const tile of page.widgets) {
		// A stack shows its last widget until something calls for another one.
		const w: Widget = tile.type === "stack" ? { ...tile, ...tile.children?.at(-1) } : tile;
		const x = w.x * stepX,
			y = w.y * stepY,
			wide = w.w * stepX - GAP,
			high = w.h * stepY - GAP;
		const cx = x + wide / 2,
			cy = y + high / 2,
			short = Math.min(wide, high),
			pad = Math.min(24, short * 0.18);
		const kind = w.type.slice(w.type.lastIndexOf(".") + 1);
		const cell = box(x, y, wide, high, 14);
		if (typeof w.bg === "string" && w.bg) painted.push({ fill: paint(w.bg), d: cell });
		else d.tile += cell;
		const word = (text: string) => {
			const size = Math.min(high * 0.5, wide * 0.3);
			words.push({ x: cx, y: cy + size * 0.35, size, text });
		};
		if (w.type === "button") {
			icons.push({ name: w.icon ?? "grid", x: cx, y: cy, size: Math.min(short * 0.42, 60) });
			if (w.labels?.some((l: { text?: string; pos?: string }) => l.pos === "bottom" && l.text)) d.soft += box(cx - wide * 0.22, y + high - 26, wide * 0.44, 10, 5);
		} else if (w.type === "slider") d.tint += high > wide * 1.2 ? box(x, y + high * 0.38, wide, high * 0.62, 14) : box(x, y, wide * 0.62, high, 14);
		else if (kind === "clock" || kind === "worldclock") word("10:24");
		else if (kind === "timer" || kind === "pomodoro") word("25:00");
		else if (kind === "player" || kind === "now") {
			const tall = high > wide * 0.8;
			const art = tall ? Math.min(wide - 2 * pad, high * 0.52) : high - 2 * pad;
			d.tint += box(tall ? cx - art / 2 : x + pad, y + pad, art, art, 12);
			const left = tall ? x + pad : x + 2 * pad + art,
				room = x + wide - pad - left,
				top = tall ? y + 2 * pad + art : y + high * 0.28;
			if (room > 20) d.bold += box(left, top, room * 0.72, 16, 8);
			if (room > 20) d.soft += box(left, top + 32, room * 0.48, 12, 6);
			if (tall && y + high - top > 130) d.bold += round(cx, top + 100, 24);
		} else if (kind === "rings" || kind === "gauge" || kind === "stats") {
			const n = kind === "gauge" ? 1 : Math.min(6, w.metrics?.length || 3);
			const r = Math.min(high * 0.3, (wide / n) * 0.32);
			for (let i = 0; i < n; i++) {
				const at = x + (wide / n) * (i + 0.5);
				d.track += round(at, cy, r);
				d.line += `M${at} ${cy - r}a${r} ${r} 0 ${i % 2 ? "0 1" : "1 1"} ${i % 2 ? r : -r} ${r}`;
			}
		} else if (kind === "graph") {
			const at = (i: number, up: number) => `${x + pad + ((wide - 2 * pad) * i) / 6} ${y + high - pad - (high - 2 * pad) * up}`;
			d.line += `M${[0.2, 0.42, 0.3, 0.62, 0.48, 0.78, 0.6].map((up, i) => at(i, up)).join("L")}`;
		} else if (kind === "dash") {
			const step = (wide - 2 * pad) / 12;
			for (let i = 0; i < 12; i++) d[i < 8 ? "tint" : "track"] += round(x + pad + step * (i + 0.5), y + pad + 12, 11);
			words.push({ x: cx, y: cy + high * 0.18, size: high * 0.46, text: "4" });
			for (const at of [x + pad, x + wide - pad - wide * 0.2]) for (const up of [0.4, 0.62]) d.soft += box(at, y + high * up, wide * 0.2, 20, 9);
		} else if (kind === "map") {
			const at = (a: number, b: number) => `${x + wide * a} ${y + high * b}`;
			d.line += `M${at(0.22, 0.78)}C${at(0.1, 0.4)} ${at(0.2, 0.14)} ${at(0.44, 0.2)}S${at(0.6, 0.44)} ${at(0.76, 0.3)}S${at(0.92, 0.6)} ${at(0.74, 0.74)}S${at(0.32, 0.92)} ${at(0.22, 0.78)}z`;
			d.bold += round(x + wide * 0.44, y + high * 0.2, 15);
		} else if (kind === "month" && high > 150) {
			const [w7, h6] = [(wide - 2 * pad) / 7, (high - 2 * pad) / 6];
			d.bold += box(x + pad, y + pad, wide * 0.36, 16, 8);
			for (let i = 0; i < 33; i++) d[i === 16 ? "tint" : "track"] += round(x + pad + w7 * ((i % 7) + 0.5), y + pad + h6 * (Math.floor(i / 7) + 1.5), Math.min(w7, h6) * (i === 16 ? 0.42 : 0.26));
		} else if (PICTURES.has(kind) && high > 150) {
			d.track += box(x + pad / 2, y + pad / 2, wide - pad, high - pad, 10);
			d.bold += `M${cx - 24} ${cy - 32}l52 32l-52 32z`;
		} else if (GRIDS.has(kind)) {
			const across = Math.max(2, Math.round(wide / 170)),
				down = Math.max(1, Math.round(high / 140));
			const [cw, ch] = [(wide - 2 * pad + GAP) / across, (high - 2 * pad + GAP) / down];
			for (let i = 0; i < across * down; i++) d[i ? "track" : "tint"] += box(x + pad + cw * (i % across), y + pad + ch * Math.floor(i / across), cw - GAP, ch - GAP, 10);
		} else if (high > 150) {
			const rows = Math.floor((high - 2 * pad) / 62);
			for (let i = 0; i < rows; i++) {
				const top = y + pad + i * 62;
				if (i) d.track += round(x + pad + 15, top + 22, 14);
				d.bold += i ? box(x + pad + 46, top + 8, (wide - 2 * pad - 46) * (i % 2 ? 0.7 : 0.5), 13, 6) : box(x + pad, top + 8, wide * 0.36, 16, 8);
				if (i) d.soft += box(x + pad + 46, top + 30, (wide - 2 * pad - 46) * 0.36, 10, 5);
			}
		} else {
			d.bold += box(x + pad, cy - 16, (wide - 2 * pad) * 0.5, 20, 9);
			d.soft += box(x + pad, cy + 16, (wide - 2 * pad) * 0.74, 11, 5);
		}
	}
	return { ...d, painted, words, icons };
}

/** The layout of a page as one small drawing, light enough for a list of a hundred. */
export function PagePreview({ page, icons }: { page: Page; icons?: boolean }) {
	const dark = !light.value;
	const d = useMemo(() => draw(asGrid(page)), [page, dark]);
	return (
		<svg class="page-preview deck-tint" data-light={dark ? undefined : ""} style={{ "--accent-raw": accentOf(deck.value?.theme) }} viewBox={`-12 -12 ${W + 24} ${H + 24}`} aria-hidden="true">
			<path class="pp-tile" d={d.tile} />
			{d.painted.map((p) => (
				<path key={p.d} style={{ fill: p.fill }} d={p.d} />
			))}
			<path class="pp-tint" d={d.tint} />
			<path class="pp-soft" d={d.soft} />
			<path class="pp-bold" d={d.bold} />
			<path class="pp-track" d={d.track} />
			<path class="pp-line" d={d.line} />
			{d.words.map((w) => (
				<text key={`${w.x} ${w.y}`} x={w.x} y={w.y} font-size={w.size}>
					{w.text}
				</text>
			))}
			{icons ? (
				d.icons.map((i) =>
					i.name.startsWith("img:") ? (
						<image key={`${i.x} ${i.y}`} href={`/icons/${encodeURIComponent(i.name.slice(4))}`} x={i.x - i.size / 2} y={i.y - i.size / 2} width={i.size} height={i.size} />
					) : (
					<path key={`${i.x} ${i.y}`} class="pp-icon" transform={`translate(${i.x - i.size / 2} ${i.y - i.size / 2}) scale(${i.size / 24})`} d={ICONS[i.name] ?? ICONS.grid} />
					)
				)
			) : (
				<path class="pp-icon" d={d.icons.map((i) => box(i.x - i.size * 0.38, i.y - i.size * 0.38, i.size * 0.76, i.size * 0.76, 12)).join("")} />
			)}
		</svg>
	);
}

/* ---- The page itself, with the widgets of the screens */

// The moment the examples were taken. Their dates move with the clock, so that they read as today's.
const TAKEN = 1796421240;
const LIVE = new Set(["at", "since", "started", "time", "ts", "last", "updated"]);
const DAILY = new Set(["rise", "set", "next_rise"]);

function today(value: any, key: string, late: number): any {
	if (Array.isArray(value)) return value.map((x) => today(x, "", late));
	if (value && typeof value === "object") return Object.fromEntries(Object.entries(value).map(([k, v]) => [k, today(v, k, late)]));
	const step = LIVE.has(key) ? 1 : DAILY.has(key) ? 86400 : 900;
	if (typeof value === "number" && value > 1.7e9 && value < 1.9e9) return value + Math.round(late / step) * step;
	if (typeof value === "string" && /^\d{4}-\d\d-\d\d$/.test(value)) return new Date(Date.parse(value) + Math.round(late / 86400) * 86400_000).toISOString().slice(0, 10);
	return value;
}

/** The key the notes extension gives a list from its name. */
const listKey = (name: string) =>
	name
		.toLowerCase()
		.replace(/[^\p{L}\p{N}]+/gu, "_")
		.replace(/^_+|_+$/g, "") || "main";

async function examples(ids: string[], item: Template) {
	const { default: all } = await import("./sample.json");
	const mine: State = Object.fromEntries(Object.entries(all).filter(([key]) => ids.some((id) => key === id || key.startsWith(`${id}_`))));
	if (mine.windows) mine.windows = { ...state.peek().windows, ...mine.windows };
	// The name of a list follows the language, so its example goes with the page.
	const list = (all.notes_pages as Record<string, unknown>)[item.id] ?? all.notes.lists.groceries;
	if (mine.notes)
		for (const { type, list: name = "" } of tilesOf(item.page)) if (type === "notes.list") mine.notes = setIn(mine.notes, ["lists", listKey(name)], { ...(list as object), name });
	return today(mine, "", Date.now() / 1000 - TAKEN) as State;
}

/** What only the owner can choose (a room, a camera, a server), with what the preview shows there from the examples. */
const CHOICES: Record<string, Partial<Widget>[]> = {
	"homeassistant.room": [{ area: "living_room" }, { area: "kitchen" }, { area: "bedroom" }, { area: "office" }],
	"homeassistant.camera": [{ entity: "camera.front_porch" }],
	"homeassistant.alarm": [{ entity: "alarm_control_panel.home" }],
	"homeassistant.thermostat": [{ entity: "climate.living" }, { entity: "climate.bedroom" }],
	"homeassistant.player": [{ entity: "media_player.living_speaker" }],
	"homeassistant.remote": [{ entity: "media_player.living_speaker" }],
	"homeassistant.todo": [{ entity: "todo.shopping" }],
	"googlehome.thermostat": [{ nest: "thermo1" }, { nest: "thermo2" }],
	"network.latency": [{ target: "1.1.1.1" }],
	"network.loss": [{ target: "1.1.1.1" }],
	"jira.sprint": [{ board: "7" }],
	"discord.lobby": [{ guild: "g1" }],
	"discord.channel": [{ guild: "g1", channels: [{ value: "c1", label: "squad" }] }],
};
const unset = (w: Widget) => CHOICES[w.type] && !Object.keys(CHOICES[w.type][0]).some((key) => w[key]);

/** The editor draws a stack without checking its conditions, so the preview keeps the widgets a screen would show. */
function up(children: Widget[]) {
	const on = children.filter((c) => !c.showWhen || testAll(state.peek(), [c.showWhen]));
	return on.length ? on : children.slice(-1);
}

function filled(page: Page, from: string[]): Page {
	const used: Record<string, number> = {};
	const fill = (w: Widget): Widget => ({
		...w,
		...(w.type === "graph" && { example: true }),
		...(unset(w) && from.includes(owner(w)) && CHOICES[w.type][(used[w.type] = (used[w.type] ?? -1) + 1) % CHOICES[w.type].length]),
		...(w.children && { children: up(w.children).map(fill) }),
	});
	return { ...page, widgets: page.widgets.map(fill) };
}

const owner = (w: Widget): string => (w.type.includes(".") ? w.type.split(".")[0] : (w.requires ?? (w.control === "brightness.level" ? "brightness" : "media")));
const pause = (ms: number) => new Promise((done) => setTimeout(done, ms));
const NOTHING = { id: "", from: [] as string[] };

/** One page as the screens draw it, with the theme, the navigation bar and real widgets. */
/** The page of a template with something to show in each widget, once what it needs is there. */
export function useExamples(item: Template, stage: { current: HTMLDivElement | null }) {
	// The page on screen, and the extensions that show examples on it.
	const [shown, setShown] = useState(NOTHING);
	useEffect(() => {
		let gone = false;
		const show = async (from: string[]) => {
			const readings = await examples(from, item);
			if (gone) return;
			sample.value = readings;
			setShown({ id: item.id, from });
		};
		const draw = async () => {
			// Holding an arrow key runs through the list: only the page it stops on is worth drawing.
			await pause(120);
			if (gone) return;
			const away = item.needs.filter((n) => n.installed && (!n.enabled || n.setup)).map((n) => n.id);
			const off = item.needs.filter((n) => n.installed && !n.enabled).map((n) => n.id);
			await borrowWidgets(off);
			if (gone) return;
			lent.value = off;
			await show(away);
			// An extension that is on can still be empty, with its program closed or missing. Its examples say more than "nothing to show".
			// It may take a moment to say so: some only wake up once their widget is on screen.
			for (const wait of [60, 200, 400, 800]) {
				await pause(wait);
				if (gone) return;
				const empty = tilesOf(item.page).filter((w) => stage.current?.querySelector(`[data-id="${w.id}"] :is(.empty-state, .sp-gate)`));
				const more = empty.map(owner).filter((id) => !away.includes(id));
				if (!more.length) continue;
				away.push(...new Set(more));
				await show([...away]);
				if (gone) return;
			}
		};
		// Without its examples a page still shows its layout.
		draw().catch(() => gone || setShown({ id: item.id, from: [] }));
		return () => {
			gone = true;
			sample.value = {};
			lent.value = [];
			setShown(NOTHING);
		};
	}, [item]);
	const page = useMemo(() => filled(item.page, shown.from), [item, shown]);
	return { page, ready: shown.id === item.id };
}

export function PageStage({ item, pages, caption }: { item: Template; pages: Template[]; caption: boolean }) {
	const stage = useRef<HTMLDivElement>(null);
	const [scale, setScale] = useState(0);
	useLayoutEffect(() => {
		const el = stage.current!;
		const fit = () => setScale(Math.min(1.1, el.clientWidth / HUB.w, el.clientHeight / HUB.h));
		fit();
		const observer = new ResizeObserver(fit);
		observer.observe(el);
		return () => observer.disconnect();
	}, []);
	const { page, ready } = useExamples(item, stage);
	const theme = deck.value?.theme;
	const nav = navOf({ theme, look: shownLook.value });
	const bare = nav.bar !== "show";
	const side = nav.side ?? "left";
	const at = Math.max(0, pages.indexOf(item));
	const dotsAt = dotsSide(nav, side);
	const apart = nav.dots && dotsAt !== side;
	const invented = ready && (Object.keys(sample.value).length > 0 || tilesOf(page).some((w) => w.example));
	return (
		<>
			<div class="cat-stage" ref={stage}>
				<div
					class="hub-frame deck-tint"
					role="img"
					aria-label={item.name}
					data-light={light.value ? "" : undefined}
					style={{ width: `${HUB.w * scale}px`, height: `${HUB.h * scale}px`, "--accent-raw": accentOf(theme) }}>
					<div
						class={`hub${backdrop(theme) ? " photo" : ""}${bare ? " bare" : ""}${nav.slim ? " slim-nav" : ""}${nav.dots && !apart ? " dot-nav" : ""}`}
						data-side={side}
						style={{ "--rail": `${nav.size}px`, width: `${HUB.w}px`, height: `${HUB.h}px`, transform: `scale(${scale})`, "--k": scale, ...backdrop(theme) }}
						inert>
						{!bare ? (
							<div class="rail">
								{pages.map((p) => (
									<span key={p.id} class={`rail-btn${p === item ? " on" : ""}`}>
										<Icon name={p.icon} size={24} />
									</span>
								))}
							</div>
						) : nav.bar === "button" ? (
							<span class="nav-tab">
								<span>
									{nav.dots && !apart && <NavDots count={pages.length} index={at} />}
									<Icon name={OPENS[side]} size={18} />
								</span>
							</span>
						) : (
							<span class="nav-grip">{nav.dots && !apart && <NavDots count={pages.length} index={at} />}</span>
						)}
						{apart && (
							<span class="nav-spot" data-at={dotsAt}>
								<NavDots count={pages.length} index={at} />
							</span>
						)}
						{ready ? (
							<div class="page" key={item.id}>
								<PageGrid page={page} live={false} />
							</div>
						) : (
							<PagePreview page={item.page} icons />
						)}
					</div>
				</div>
			</div>
			<p class="cat-caption">
				{caption && (
					<span>
						<strong>{item.name}</strong> {item.description}
					</span>
				)}
				<span class={`cat-made${invented ? "" : " off"}`}>{t("editor.catalogue_example")}</span>
			</p>
		</>
	);
}

/* ---- The catalogue */

function Tick({ name, on, icon = "check", tabIndex, onToggle }: { name: string; on: boolean; icon?: string; tabIndex?: number; onToggle: () => void }) {
	return (
		<button type="button" role="checkbox" class="cat-tick" aria-checked={on} aria-label={t("editor.catalogue_select", { name })} tabIndex={tabIndex} onClick={onToggle}>
			<Icon name={on ? "check" : icon} size={16} />
		</button>
	);
}

function needsLine(items: Template[]) {
	const needs = [...new Map(items.flatMap((x) => x.needs).map((n) => [n.id, n])).values()];
	const names = (test: (n: Need) => boolean) =>
		needs
			.filter(test)
			.map((n) => n.name)
			.join(", ");
	const off = names((n) => n.installed && !n.enabled && !n.setup),
		setup = names((n) => n.installed && n.setup),
		missing = names((n) => !n.installed);
	const labels = new Map(plugins.value.flatMap((p) => p.widgets.map((w) => [w.type, w.label])));
	const choose = [...new Set(items.flatMap((x) => tilesOf(x.page).filter(unset)).map((w) => labels.get(w.type)))].filter(Boolean).join(", ");
	return [
		off && t("editor.catalogue_turns_on", { names: off }),
		setup && t("editor.catalogue_needs_setup", { names: setup }),
		missing && t("editor.catalogue_not_installed", { names: missing }),
		choose && t("editor.catalogue_to_choose", { names: choose }),
	]
		.filter(Boolean)
		.join(" · ");
}

type Mode = "profiles" | "pages";
type Row = { id: string; icon: string; name: string; text: string; page?: Page; words: string };
type Group = { name: string; rows: Row[] };

/** What was ticked outlives the window, so closing it by mistake loses nothing. */
const kept = signal<{ pages: string[]; packs: Record<string, string[]> }>({ pages: [], packs: {} });

const focusOn = (find: () => HTMLElement | null | undefined) => requestAnimationFrame(() => find()?.focus());
const firstNames = (items: Template[]) => {
	const names = items.map((x) => x.name);
	return names.length > 3 ? t("editor.catalogue_and_more", { names: names.slice(0, 2).join(", "), n: names.length - 2 }) : names.join(", ");
};

export function Catalogue({
	data,
	start,
	asProfile,
	pagesOnly,
	busy,
	error,
	onUse,
}: {
	data: CatalogueData;
	start: Mode;
	/** Pages picked one by one make a profile too. */
	asProfile?: boolean;
	/** A monitor takes pages, never a profile. */
	pagesOnly?: boolean;
	busy: boolean;
	error: string;
	onUse: (templates: Template[], pack?: string, automate?: boolean) => void;
}) {
	const [automate, setAutomate] = useState(true);
	const [mode, setMode] = useState<Mode>(start);
	const [query, setQuery] = useState("");
	const [at, setAt] = useState<Record<Mode, string>>({ profiles: "", pages: "" });
	const [look, setLook] = useState("");
	const { pages: picked, packs: own } = kept.value;
	const setPicked = (pages: string[]) => (kept.value = { ...kept.peek(), pages });
	// On a narrow window the list and what it opens take turns.
	const [open, setOpen] = useState(false);
	const root = useRef<HTMLDivElement>(null);
	const byId = useMemo(() => new Map(data.templates.map((x) => [x.id, x])), [data]);
	const templates = (ids: string[]) => ids.map((id) => byId.get(id)).filter((x): x is Template => !!x);

	const index = useMemo(() => {
		const mine = forYou(data);
		const rest = data.profiles.filter((p) => !mine.includes(p));
		const low = (...texts: string[]) => texts.join(" ").toLocaleLowerCase(locale());
		const packs = (name: string, list: Pack[]): Group => ({
			name,
			rows: list.map((p) => ({
				id: p.id,
				icon: p.icon,
				name: p.name,
				text: p.description,
				page: byId.get(p.pages[0])?.page,
				words: low(p.name, p.description, ...(p.opens?.names ?? []), ...templates([...p.pages, ...p.more]).flatMap((x) => [x.name, ...x.needs.map((n) => n.name)])),
			})),
		});
		const tags = new Map(data.profiles.map((p) => [p.id, p.name]));
		const left = new Set(data.templates);
		const pages = (name: string, list: Template[]): Group => ({
			name,
			rows: list
				.filter((x) => left.delete(x))
				.map((x) => ({
					id: x.id,
					icon: x.icon,
					name: x.name,
					text: x.description,
					page: x.page,
					words: low(x.name, x.description, ...x.tags.map((id) => tags.get(id) ?? ""), ...x.needs.map((n) => n.name)),
				})),
		});
		return {
			profiles: [
				packs(t("editor.catalogue_for_you"), mine),
				packs(t("editor.catalogue_activities"), rest.filter((p) => !p.program)),
				packs(t("editor.catalogue_programs"), rest.filter((p) => p.program)),
			],
			pages: [...[...mine, ...rest].map((p) => pages(p.name, templates([...p.pages, ...p.more]))), pages(t("editor.catalogue_other"), [...left])],
		};
	}, [data, locale()]);
	const groups = useMemo(() => {
		const words = query.trim().toLocaleLowerCase(locale()).split(/\s+/);
		const hit = (list: Group[]) => list.map((g) => ({ ...g, rows: g.rows.filter((r) => words.every((w) => r.words.includes(w))) })).filter((g) => g.rows.length);
		return { profiles: hit(index.profiles), pages: hit(index.pages) };
	}, [index, query]);
	const count = (m: Mode) => groups[m].reduce((n, g) => n + g.rows.length, 0);
	const rows = groups[mode].flatMap((g) => g.rows);
	// Typing narrows the list and leaves what is open alone.
	const every = index[mode].flatMap((g) => g.rows);
	const current = every.find((r) => r.id === at[mode]) ?? every[0];
	const stop = rows.includes(current) ? current : rows[0];
	const other: Mode = mode === "pages" ? "profiles" : "pages";
	const tabName = (m: Mode) => t(m === "profiles" ? "profiles.profiles" : "editor.pages");

	const pack = mode === "profiles" ? data.profiles.find((p) => p.id === current?.id) : undefined;
	const chosen = pack ? (own[pack.id] ?? pack.pages) : picked;
	const strip = pack ? templates([...new Set([...pack.pages, ...pack.more])]) : [];
	const item = pack ? (strip.find((x) => x.id === look) ?? strip[0]) : byId.get(current?.id ?? "");
	const use = pack || picked.length ? templates(chosen) : item ? [item] : [];
	const toProfile = pack || asProfile;
	// Creating the profile turns on the extensions its pages use, so what only waits for that counts too.
	const turnsOn = new Set(use.flatMap((x) => x.needs).filter((n) => n.installed && !n.enabled).map((n) => n.id));
	const autos = TEMPLATES.filter((x) => pack?.autos?.includes(x.id) && blocking(usesOf(x)).every((p) => turnsOn.has(p.id) && !p.missing?.length));

	const show = (id: string) => {
		setAt({ ...at, [mode]: id });
		setLook("");
	};
	const focusRow = () => focusOn(() => root.current?.querySelector<HTMLElement>('.cat-row[tabindex="0"]'));
	// "Try again" is gone once the list is there, and the keyboard with it.
	useEffect(() => {
		if (document.activeElement === document.body) focusRow();
	}, []);
	const move = (e: KeyboardEvent) => {
		const i = rows.findIndex((r) => r === current);
		const next = { ArrowDown: i + 1, ArrowUp: i - 1, Home: 0, End: rows.length - 1 }[e.key];
		if (next === undefined) return;
		e.preventDefault();
		if (!rows[next]) return;
		show(rows[next].id);
		focusRow();
	};
	const turn = (id: string, ids: string[]) => (ids.includes(id) ? ids.filter((x) => x !== id) : [...ids, id]);
	const turnIn = (id: string) => pack && (kept.value = { ...kept.peek(), packs: { ...own, [pack.id]: turn(id, chosen) } });
	const list = (items: Template[]) => (
		<ul>
			{items.map((x) => (
				<li key={x.id}>
					<button type="button" class="cat-thumb" aria-current={x === item} onClick={() => setLook(x.id)}>
						<PagePreview page={x.page} />
						<span>{x.name}</span>
					</button>
					<Tick name={x.name} icon="plus" on={chosen.includes(x.id)} onToggle={() => turnIn(x.id)} />
				</li>
			))}
		</ul>
	);
	const more = pack ? strip.filter((x) => !pack.pages.includes(x.id)) : [];
	return (
		<div class={`cat${open ? " open" : ""}${mode === "pages" && picked.length ? " picking" : ""}`} ref={root}>
			<div class="cat-side" inert={busy}>
				{!pagesOnly && (
					<div class="segmented cat-modes" role="group" aria-label={t("editor.catalogue")}>
						{(["profiles", "pages"] as Mode[]).map((m) => (
							<button type="button" key={m} class={mode === m ? "on" : ""} aria-pressed={mode === m} onClick={() => setMode(m)}>
								{tabName(m)}
								<span>{count(m)}</span>
							</button>
						))}
					</div>
				)}
				<input
					type="search"
					class="cat-search"
					value={query}
					aria-label={t("editor.catalogue_find")}
					placeholder={t("editor.catalogue_find")}
					onInput={(e) => setQuery(e.currentTarget.value)}
				/>
				<div class="cat-list" key={mode} onKeyDown={move}>
					{groups[mode].map((g) => (
						<section key={g.name} aria-label={g.name}>
							<h4>{g.name}</h4>
							<ul>
								{g.rows.map((r) => (
									<li key={r.id}>
										<button
											type="button"
											class="cat-row"
											aria-current={r === current}
											tabIndex={r === stop ? 0 : -1}
											onClick={() => {
												show(r.id);
												setOpen(true);
												requestAnimationFrame(() => {
													const back = root.current?.querySelector<HTMLElement>(".cat-back");
													if (back?.offsetParent) back.focus();
												});
											}}>
											{r.page && <PagePreview page={r.page} />}
											<span class="cat-row-name">
												<Icon name={r.icon} size={16} />
												<span>{r.name}</span>
											</span>
											<span class="cat-row-text">{r.text}</span>
										</button>
										{mode === "pages" && (
											<Tick name={r.name} on={picked.includes(r.id)} tabIndex={r === stop ? 0 : -1} onToggle={() => setPicked(turn(r.id, picked))} />
										)}
									</li>
								))}
							</ul>
						</section>
					))}
					{!rows.length && (
						<div class="cat-none">
							<p role="status">{t("editor.nothing_matches_query", { query: query.trim() })}</p>
							{!pagesOnly && count(other) > 0 && (
								<button
									type="button"
									class="btn"
									onClick={() => {
										setMode(other);
										focusRow();
									}}>
									{t("editor.catalogue_look_in", { tab: tabName(other), n: count(other) })}
								</button>
							)}
						</div>
					)}
				</div>
			</div>
			{current && item && (
				<section class="cat-main" aria-label={current.name} inert={busy}>
					<header class="cat-head">
						<button
							type="button"
							class="btn ghost cat-back"
							onClick={() => {
								setOpen(false);
								focusRow();
							}}>
							<Icon name="chevron-left" size={16} />
							{t("editor.catalogue_back")}
						</button>
						<span class="cat-icon">
							<Icon name={current.icon} size={22} />
						</span>
						<div>
							<h3>{current.name}</h3>
							<p>{current.text}</p>
							{pack?.opens && (
								<p class="cat-opens">
									<Icon name="bolt" size={14} />
									{pack.opens.text.replace("{name}", new Intl.ListFormat(locale(), { type: "disjunction" }).format(pack.opens.names))}
								</p>
							)}
						</div>
						{!pack && (
							<button type="button" role="checkbox" class="btn cat-pick" aria-checked={picked.includes(item.id)} onClick={() => setPicked(turn(item.id, picked))}>
								<Icon name="check" size={16} />
								{t("editor.catalogue_pick")}
							</button>
						)}
					</header>
					<PageStage item={item} pages={pack ? templates(chosen).concat(chosen.includes(item.id) ? [] : item) : [item]} caption={!!pack} />
					{pack && (
						<div class="cat-strip">
							{list(strip.filter((x) => pack.pages.includes(x.id)))}
							{more.length > 0 && (
								<div>
									<h4>{t("editor.catalogue_more")}</h4>
									{list(more)}
								</div>
							)}
						</div>
					)}
						{autos.length > 0 && (
							<div class="cat-autos">
								<div class="field inline">
									<span class="label">{t("editor.catalogue_autos")}</span>
									<Switch checked={automate} label={t("editor.catalogue_autos")} onChange={setAutomate} />
								</div>
								<ul>
									{autos.map((x) => (
										<li key={x.id} title={t(`automate.tpl_${x.id}_desc`)}>
											<Icon name={x.icon} size={14} />
											<strong>{t(`automate.tpl_${x.id}`)}</strong>
											<span class="hint">{t(`automate.tpl_${x.id}_desc`)}</span>
										</li>
									))}
								</ul>
							</div>
						)}
				</section>
			)}
			{current && (
				<footer class="cat-foot">
					<div class="hint">
						<span role="status">{pack ? t(use.length === 1 ? "profiles.one_page" : "profiles.n_pages", { n: use.length }) : firstNames(use)}</span>
						<span>{needsLine(use)}</span>
						{error && <strong role="alert">{error}</strong>}
					</div>
					{!pack && picked.length > 0 && (
						<button
							type="button"
							class="btn ghost"
							disabled={busy}
							onClick={() => {
								setPicked([]);
								focusRow();
							}}>
							{t("editor.catalogue_clear")}
						</button>
					)}
					<button
						type="button"
						class="btn primary"
						aria-busy={busy}
						disabled={!use.length || (!rows.length && !(picked.length && !pack))}
						onClick={() => busy || onUse(use, pack?.id, automate)}>
						{!busy && <Icon name="plus" size={16} />}
						{busy
							? t("sounds.adding")
							: toProfile
								? t(pack ? "editor.catalogue_create_profile" : "profiles.create_a_profile")
								: t(use.length === 1 ? "editor.catalogue_add_one" : "editor.catalogue_add_n", { n: use.length })}
					</button>
				</footer>
			)}
		</div>
	);
}

/** The shape of the catalogue while the PC looks for its programs, which takes a second the first time. */
export function CatalogueGhost() {
	return (
		<div class="cat ghost" role="status" aria-label={t("editor.loading")}>
			<div class="cat-side">
				{Array.from({ length: 9 }, (_, i) => (
					<i key={i} />
				))}
			</div>
			<div class="cat-main">
				<i />
				<i class="wide" />
			</div>
		</div>
	);
}

export function CatalogueState({ error, retry }: { error: string; retry: () => void }) {
	return error ? (
		<div class="cat-state">
			<h3>{t("editor.catalogue_failed")}</h3>
			<p class="hint" role="alert">
				{error}
			</p>
			<button type="button" class="btn" onClick={retry}>
				{t("editor.market_retry")}
			</button>
		</div>
	) : (
		<p class="cat-state hint" role="status">
			{t("editor.loading")}
		</p>
	);
}

type Built = { pages: Page[]; profile: Profile | null; enabled: string[]; autos?: Record<string, string[]> };

export async function addFromCatalogue(templates: string[], profile?: { pack?: string; name?: string; icon?: string }, automate = true) {
	const out = await api<Built>("POST", "/api/admin/catalogue/apply", { templates, profile, mode: "build" });
	if (out.enabled.length) await loadPlugins();
	mutate((d) => {
		if (!out.profile && isDesktop(d.pages[pageIndex.value])) return addBlocks(d, out.pages);
		if (!out.profile) return void d.pages.push(...out.pages);
		const mine = out.profile;
		// A page the deck already has, untouched since, serves both profiles.
		const text = (page: Page) => JSON.stringify(page, (key, value) => (key === "id" ? undefined : value));
		const had = new Map(d.pages.map((p) => [text(p), p.id]));
		mine.pages = out.pages.map((p) => had.get(text(p)) ?? p.id);
		d.pages.push(...out.pages.filter((p) => mine.pages.includes(p.id)));
		// The first profile that fits wins, so the one just added goes before the older ones that open for the same thing.
		const profiles = [...(d.profiles ?? [])];
		const apps = new Set(mine.apps.map(appName));
		const opens = (p: Profile) => (p.trigger === "state" || p.trigger === "hours" ? JSON.stringify([p.trigger, p.when, p.from, p.to]) : "");
		const at = profiles.findIndex((p) => p.apps.some((app) => apps.has(appName(app))) || (opens(mine) && opens(p) === opens(mine)));
		const names = new Set(profiles.map((p) => p.name));
		for (let n = 2, name = mine.name; names.has(mine.name); n++) mine.name = `${name} ${n}`;
		profiles.splice(at < 0 ? profiles.length : at, 0, mine);
		d.profiles = profiles;
		attachAutomations(d, mine.id, out.autos?.[mine.id] ?? [], automate);
	}, true);
	return out;
}

export function pickedLine(pick: Pick, data: CatalogueData | null) {
	const n = pick.templates.length;
	const count = t(n === 0 ? "editor.catalogue_selected_none" : n === 1 ? "editor.catalogue_selected_one" : "editor.catalogue_selected_n", { n });
	const pack = pick.pack && data?.profiles.find((p) => p.id === pick.pack);
	return pack ? `${count} · ${t("editor.catalogue_with_profile", { name: pack.name })}` : count;
}

/** Adds what was chosen, says so where the owner looks, and offers the way back and the next step. */
export function useAdding(onDone: (out: Built) => void, name?: string) {
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState("");
	const onUse = async (templates: Template[], pack?: string, automate?: boolean) => {
		setBusy(true);
		setError("");
		try {
			const out = await addFromCatalogue(
				templates.map((x) => x.id),
				pack ? { pack } : name ? { name, icon: "layers" } : undefined,
				automate
			);
			const { pages, packs } = kept.peek();
			kept.value = pack ? { pages, packs: { ...packs, [pack]: undefined! } } : { pages: [], packs };
			const next = templates.flatMap((x) => x.needs).find((n) => n.installed && n.setup);
			say(
				out.profile
					? t("profiles.profile_created", { name: out.profile.name })
					: t(templates.length === 1 ? "editor.catalogue_added_one" : "editor.catalogue_added_n", { n: templates.length }),
				...(next
					? [
							{
								label: t("automate.set_up_name", { name: next.name }),
								run: () => {
									try {
										localStorage.setItem(LAST_EXTENSION, next.id);
									} catch {
										/* Storage may be unavailable. */
									}
									dialog.value = "plugins";
								},
							},
						]
					: []),
				{ label: t("editor.undo"), run: undo }
			);
			onDone(out);
		} catch (e) {
			setError((e as Error).message);
			setBusy(false);
		}
	};
	return { busy, error, onUse };
}

export function PagesFromCatalogue({ onClose }: { onClose: () => void }) {
	const { data, error, retry } = useCatalogue();
	const onMonitor = isDesktop(currentPage());
	const adding = useAdding((out) => {
		if (onMonitor) selectedTile.value = out.pages[0]?.widgets[0]?.id ?? null;
		else {
			pageIndex.value = deck.value!.pages.length - out.pages.length;
			selectedTile.value = null;
		}
		onClose();
		focusOn(() => document.querySelector<HTMLElement>(".pagetab.on"));
	});
	return (
		<Modal title={t("editor.catalogue")} wide class="cat-window" locked={adding.busy} onClose={onClose}>
			{data ? <Catalogue data={data} start="pages" pagesOnly={onMonitor} {...adding} /> : error ? <CatalogueState error={error} retry={retry} /> : <CatalogueGhost />}
		</Modal>
	);
}
