import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "preact/hooks";
import { accentOf, backdrop, light, paint, shownLook } from "../../core/appearance";
import { t } from "../../core/i18n";
import { Icon, ICONS, ownIcon } from "../../core/icons";
import { testAll, type State } from "../../core/logic";
import { dotsSide, navOf } from "../../core/profiles";
import { borrowWidgets, deck, lent, sample, setIn, state, type Page, type Widget } from "../../core/store";
import { NavDots, OPENS } from "../../hub/Deck";
import { PageGrid } from "../../hub/PageGrid";
import { asGrid } from "../../core/layout/desktop";
import { HUB, tilesOf } from "../model";
import type { Template } from "./Catalogue";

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
		} else if (kind === "rings" && (w.design === "lines" || w.design === "large")) {
			const n = Math.min(6, w.metrics?.length || 3);
			const step = (wide - pad) / n;
			for (let i = 0; i < n; i++) {
				const left = x + pad + step * i,
					room = step - pad;
				const level = [37, 62, 35, 48, 71, 24][i],
					size = Math.min(high * 0.36, room * 0.5),
					full = (room * level) / 100;
				words.push({ x: left + room / 2, y: cy + size * 0.2, size, text: String(level) });
				d.bold += box(left, cy + size * 0.5, full, 12, 6);
				d.track += box(left + full + 4, cy + size * 0.5, room - full - 4, 12, 6);
			}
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
			for (let i = 0; i < 33; i++)
				d[i === 16 ? "tint" : "track"] += round(x + pad + w7 * ((i % 7) + 0.5), y + pad + h6 * (Math.floor(i / 7) + 1.5), Math.min(w7, h6) * (i === 16 ? 0.42 : 0.26));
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
	const images = icons ? d.icons.map((i) => ownIcon(i.name)) : [];
	return (
		<svg
			class="page-preview deck-tint"
			data-light={dark ? undefined : ""}
			style={{ "--accent-raw": accentOf(deck.value?.theme) }}
			viewBox={`-12 -12 ${W + 24} ${H + 24}`}
			aria-hidden="true">
			{images.some((x) => x?.themed) && (
				<filter id="pp-themed">
					<feFlood style={{ floodColor: "var(--text)" }} />
					<feComposite in2="SourceGraphic" operator="in" />
				</filter>
			)}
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
				d.icons.map((i, n) =>
					images[n] ? (
						<image
							key={`${i.x} ${i.y}`}
							href={images[n]!.url}
							filter={images[n]!.themed ? "url(#pp-themed)" : undefined}
							x={i.x - i.size / 2}
							y={i.y - i.size / 2}
							width={i.size}
							height={i.size}
						/>
					) : (
						<path
							key={`${i.x} ${i.y}`}
							class="pp-icon"
							transform={`translate(${i.x - i.size / 2} ${i.y - i.size / 2}) scale(${i.size / 24})`}
							d={ICONS[i.name] ?? ICONS.grid}
						/>
					)
				)
			) : (
				<path class="pp-icon" d={d.icons.map((i) => box(i.x - i.size * 0.38, i.y - i.size * 0.38, i.size * 0.76, i.size * 0.76, 12)).join("")} />
			)}
		</svg>
	);
}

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
		for (const { type, list: name = "" } of tilesOf(item.page))
			if (type === "notes.list") mine.notes = setIn(mine.notes, ["lists", listKey(name)], { ...(list as object), name });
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
export const unset = (w: Widget) => CHOICES[w.type] && !Object.keys(CHOICES[w.type][0]).some((key) => w[key]);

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

/** One page as the screens draw it, with the theme, the navigation bar and real widgets. */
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
