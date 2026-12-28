import { signal } from "@preact/signals";
import { useEffect, useLayoutEffect, useRef, useState } from "preact/hooks";
import { t } from "../core/i18n";
import { Icon } from "../core/icons";
import { widgetFor } from "../core/registry";
import { accentOf, api, deck, desktopChanged, desktopOptions, editingServer, light, pageIndex, photoUrl, say, type DesktopOptions, type Page, type Widget } from "../core/store";
import { gridOf, inPixels, inside, LEAST } from "../deck/desktop";
import { isShown, Missing, tileStyle } from "../deck/Deck";
import { nameOf } from "./catalog";
import { Fields } from "./Fields";
import { carried, deskGrid, dialog, menu, monitorOf, monitors, mutate, pageOfMonitor, placeWidget, removePage, seatMonitors, selected, showPanel, spotUnder, surface, workSize, type Monitor } from "./model";
import { reopen, settingsJump } from "./Settings";
import { AccentPicker, Group, Select, Setting, Switch } from "./ui";

type Box = { x: number; y: number; w: number; h: number };

const problem = signal<string | null>(null);
const fullScreen = signal(false);
export const desktopOn = () => !!desktopOptions.value?.on;

const EDGES: Record<string, [number, number, number, number]> = {
	n: [0, 1, 0, 0],
	s: [0, 0, 0, 1],
	w: [1, 0, 0, 0],
	e: [0, 0, 1, 0],
	nw: [1, 1, 0, 0],
	ne: [0, 1, 1, 0],
	sw: [1, 0, 0, 1],
	se: [0, 0, 1, 1],
};

const desktopPages = () => (deck.value?.pages ?? []).map((p, i) => ({ p, i, m: monitorOf(p) })).filter(({ p }) => p.target === "desktop");

export function openDesktop() {
	// The desktop is this computer's, never the linked server's.
	if (editingServer) return location.assign("/edit?deck=pc&surface=desktop");
	surface.value = "desktop";
	if (desktopOn()) seatMonitors();
	const all = desktopPages();
	const first = all.find(({ m }) => m?.primary) ?? all.find(({ m }) => m) ?? all[0];
	if (first) pageIndex.value = first.i;
}

/** Keeps the monitors up to date, and a page ready for each of them while the section is open. */
export function useDesktop() {
	const there = desktopOptions.value !== null && !editingServer;
	useEffect(() => {
		if (!there) return;
		let live = true;
		void api("GET", "/api/admin/desktop").then(
			(now: { problem: string | null; monitors: Monitor[]; full_screen: boolean }) => {
				if (!live) return;
				problem.value = now.problem;
				monitors.value = now.monitors;
				fullScreen.value = now.full_screen;
			},
			() => {}
		);
		return () => {
			live = false;
		};
	}, [there, desktopChanged.value]);
	const on = there && surface.value === "desktop" && desktopOn();
	useEffect(() => {
		if (on) seatMonitors();
	}, [on, monitors.value, deck.value]);
}

async function setOptions(patch: Partial<DesktopOptions>) {
	try {
		desktopOptions.value = await api<DesktopOptions>("PUT", "/api/admin/desktop", patch);
	} catch (e) {
		say((e as Error).message);
	}
}

function Problem() {
	const why = problem.value;
	if (!why) return null;
	return (
		<p class="stage-mirror lost" role="status">
			<Icon name="alert" size={16} />
			<span>{t(["gnome", "layer_shell", "unsupported"].includes(why) ? `desktop.problem_${why}` : "desktop.problem_failed")}</span>
		</p>
	);
}

export function DesktopSetup() {
	const [busy, setBusy] = useState(false);
	return (
		<div class="stage">
			<div class="sd-setup">
				<h2>
					<Icon name="computer" size={20} />
					{t("desktop.title")}
				</h2>
				<p class="hint">{t("desktop.intro")}</p>
				<Problem />
				<MonitorMap />
				<button
					type="button"
					class="btn primary"
					disabled={busy}
					onClick={() => {
						setBusy(true);
						void setOptions({ on: true }).then(() => setBusy(false));
					}}>
					{t("desktop.turn_on")}
				</button>
			</div>
		</div>
	);
}

export function MonitorRow() {
	const all = desktopPages();
	// As they stand on the desk, then the ones that are away.
	const spot = ({ m }: (typeof all)[number]) => (m ? m.area[0] : Infinity);
	return (
		<div class="ed-pages">
			<nav class="pagetabs" aria-label={t("desktop.monitors")}>
				{all
					.sort((a, b) => (spot(a) === spot(b) ? 0 : spot(a) - spot(b)))
					.map(({ p, i, m }) => (
						<button
							type="button"
							key={p.id}
							aria-current={i === pageIndex.value ? "page" : undefined}
							class={`pagetab${i === pageIndex.value ? " on" : ""}`}
							onClick={() => {
								pageIndex.value = i;
								selected.value = null;
							}}>
							<Icon name={m ? "monitor" : "plug"} size={16} />
							<span>{p.name}</span>
							{!m && monitors.value.length > 0 && <span class="desk-away">{t("desktop.disconnected")}</span>}
						</button>
					))}
			</nav>
		</div>
	);
}

/** The monitors as they are arranged in the system's settings. */
function MonitorMap() {
	const all = monitors.value;
	if (!all.length) return null;
	const left = Math.min(...all.map((m) => m.area[0])),
		top = Math.min(...all.map((m) => m.area[1]));
	const wide = Math.max(...all.map((m) => m.area[0] + m.area[2])) - left,
		high = Math.max(...all.map((m) => m.area[1] + m.area[3])) - top;
	const here = deck.value?.pages[pageIndex.value]?.id;
	return (
		<div class="desk-map" style={{ aspectRatio: `${wide} / ${high}`, maxWidth: `${(150 * wide) / high}px` }}>
			{all.map((m) => {
				const [x, y, w, h] = m.area;
				const [cw, ch] = [w / m.scale, h / m.scale].map(Math.round);
				const page = pageOfMonitor(deck.value!, m);
				return (
					<button
						type="button"
						key={m.id}
						class={page && page.id === here ? "on" : ""}
						aria-pressed={!!page && page.id === here}
						disabled={!page}
						title={`${m.name}, ${w} × ${h}${m.scale === 1 ? "" : `, ${Math.round(m.scale * 100)} %`}`}
						style={{ left: `${((x - left) / wide) * 100}%`, top: `${((y - top) / high) * 100}%`, width: `${(w / wide) * 100}%`, height: `${(h / high) * 100}%`, "--shape": cw / ch }}
						onClick={() => {
							pageIndex.value = deck.value!.pages.indexOf(page!);
							selected.value = null;
						}}>
						<span>{m.name}</span>
						{m.primary && <small>{t("desktop.main")}</small>}
					</button>
				);
			})}
		</div>
	);
}

/** The wallpaper as the system lays it out on this monitor, in CSS pixels. */
function wallpaperOf(m: Monitor, image?: string) {
	const { url, size, position, color } = m.wallpaper;
	const own = !url && photoUrl(image);
	const base = { backgroundColor: color ?? undefined };
	if (own) return { ...base, backgroundImage: `url("${own}")`, backgroundSize: "cover", backgroundPosition: "center" };
	if (!url || !size) return base;
	const picture = { ...base, backgroundImage: `url("${url}")`, backgroundRepeat: position === "tile" ? "repeat" : "no-repeat" };
	const px = (n: number) => `${n / m.scale}px`;
	if (position === "center" || position === "tile") return { ...picture, backgroundSize: `${px(size[0])} ${px(size[1])}`, backgroundPosition: position === "tile" ? "0 0" : "center" };
	if (position === "span") {
		const all = monitors.value.map((o) => o.area);
		const x = Math.min(...all.map((a) => a[0])),
			y = Math.min(...all.map((a) => a[1]));
		const w = Math.max(...all.map((a) => a[0] + a[2])) - x,
			h = Math.max(...all.map((a) => a[1] + a[3])) - y;
		const k = Math.max(w / size[0], h / size[1]);
		return {
			...picture,
			backgroundSize: `${px(size[0] * k)} ${px(size[1] * k)}`,
			backgroundPosition: `${px(x + (w - size[0] * k) / 2 - m.area[0])} ${px(y + (h - size[1] * k) / 2 - m.area[1])}`,
		};
	}
	return { ...picture, backgroundSize: { fit: "contain", stretch: "100% 100%" }[position] ?? "cover", backgroundPosition: "center" };
}

export function DesktopStage({ page }: { page: Page }) {
	const m = monitorOf(page);
	const { w: W, h: H } = page.monitor!;
	const [left, top] = m ? [(m.work[0] - m.area[0]) / m.scale, (m.work[1] - m.area[1]) / m.scale] : [0, 0];
	const frame = m ? { w: m.area[2] / m.scale, h: m.area[3] / m.scale } : { w: W, h: H };
	const wrap = useRef<HTMLDivElement>(null);
	const desk = useRef<HTMLDivElement>(null);
	const [scale, setScale] = useState(0);
	const [ghost, setGhost] = useState<(Box & { id: string }) | null>(null);
	const step = deskGrid();
	const accent = desktopOptions.value?.accent || accentOf(deck.value!.theme);
	const [across, down] = [gridOf(W, step), gridOf(H, step)];

	useLayoutEffect(() => {
		const el = wrap.current!;
		const fit = () => setScale(Math.max(0, Math.min(1, (el.clientWidth - 56) / frame.w, (el.clientHeight - 150) / frame.h)));
		fit();
		const observer = new ResizeObserver(fit);
		observer.observe(el);
		return () => observer.disconnect();
	}, [frame.w, frame.h]);

	const spotAt = (px: number, py: number, wide: number, high: number) => {
		const r = desk.current?.getBoundingClientRect();
		if (!r || px < r.left || px > r.right || py < r.top || py > r.bottom) return null;
		const size = inside({ x: 0, y: 0, w: inPixels(wide), h: inPixels(high) }, W, H);
		const box = inside({ ...size, x: across.start((px - r.left) / scale - size.w / 2), y: down.start((py - r.top) / scale - size.h / 2) }, W, H);
		return { x: box.x, y: box.y, ok: true, box };
	};
	spotUnder.find = spotAt;
	useEffect(() => () => void (spotUnder.find = null), []);
	const c = carried.value;
	const landing = c && spotAt(c.x, c.y, c.w, c.h);

	const begin = (e: PointerEvent, w: Widget, edge?: string) => {
		e.stopPropagation();
		if (e.button === 2) return;
		e.preventDefault();
		selected.value = w.id;
		showPanel("right", true);
		const from = { x: e.clientX, y: e.clientY };
		const [l, u, r, b] = edge ? EDGES[edge] : [0, 0, 0, 0];
		let now: Box | null = null;
		const onMove = (ev: PointerEvent) => {
			const [gx, gy] = ev.altKey ? [gridOf(W, 0), gridOf(H, 0)] : [across, down];
			const dx = (ev.clientX - from.x) / scale,
				dy = (ev.clientY - from.y) / scale;
			if (!now && Math.hypot(ev.clientX - from.x, ev.clientY - from.y) < 3) return;
			if (edge) {
				// The side that is pulled lands on the grid, the opposite one does not move.
				const clamp = (n: number, low: number, high: number) => Math.max(low, Math.min(n, high));
				const x1 = l ? clamp(gx.start(w.x + dx), 0, w.x + w.w - LEAST) : w.x,
					y1 = u ? clamp(gy.start(w.y + dy), 0, w.y + w.h - LEAST) : w.y;
				const x2 = r ? clamp(gx.end(w.x + w.w + dx), w.x + LEAST, W) : w.x + w.w,
					y2 = b ? clamp(gy.end(w.y + w.h + dy), w.y + LEAST, H) : w.y + w.h;
				now = { x: x1, y: y1, w: x2 - x1, h: y2 - y1 };
			} else now = inside({ x: gx.start(w.x + dx), y: gy.start(w.y + dy), w: w.w, h: w.h }, W, H);
			setGhost({ id: w.id, ...now });
		};
		const stop = () => {
			window.removeEventListener("pointermove", onMove);
			window.removeEventListener("pointerup", onUp);
			window.removeEventListener("pointercancel", stop);
			setGhost(null);
		};
		const onUp = () => {
			stop();
			if (now && (now.x !== w.x || now.y !== w.y || now.w !== w.w || now.h !== w.h)) placeWidget(w.id, now);
		};
		window.addEventListener("pointermove", onMove);
		window.addEventListener("pointerup", onUp);
		window.addEventListener("pointercancel", stop);
	};

	const at = (b: Box) => ({ left: `${b.x}px`, top: `${b.y}px`, width: `${b.w}px`, height: `${b.h}px` });
	return (
		<div
			class="stage"
			ref={wrap}
			onPointerDown={(e) => {
				if (e.button !== 2) selected.value = null;
			}}>
			<Problem />
			{!m && monitors.value.length > 0 && (
				<p class="stage-mirror" role="status">
					<Icon name="plug" size={16} />
					{t("desktop.disconnected_help")}
				</p>
			)}
			<div
				class="hub-frame deck-tint desk-frame"
				data-light={light.value ? "" : undefined}
				style={{ width: `${frame.w * scale}px`, height: `${frame.h * scale}px`, "--accent-raw": accent }}>
				<div class="desk-screen" style={{ width: `${frame.w}px`, height: `${frame.h}px`, transform: `scale(${scale})`, "--k": scale, ...(m && wallpaperOf(m, page.image)) }}>
					<div
						class="desk ed-desk"
						ref={desk}
						style={at({ x: left, y: top, w: W, h: H })}
						onContextMenu={(e) => {
							e.preventDefault();
							selected.value = null;
							menu.value = { x: e.clientX, y: e.clientY };
						}}>
						{/* Lines closer than this would be a grey veil. */}
						{step * scale >= 5 && (
							<div
								class={`desk-grid${ghost || c ? " on" : ""}`}
								aria-hidden="true"
								style={{ backgroundSize: `${step}px ${step}px`, backgroundPosition: `${across.from - 4}px ${down.from - 4}px`, "--line-w": `${1 / scale}px` }}
							/>
						)}
						{page.widgets.map((w) => {
							const g = ghost?.id === w.id ? ghost : null;
							const box = { ...w, ...g };
							const Component = widgetFor(w.type);
							return (
								<div
									key={w.id}
									data-widget={w.id}
									role="button"
									tabIndex={0}
									aria-label={t("editor.name_w_by_h", { name: nameOf(w), w: w.w, h: w.h })}
									class={`tile ed-tile${selected.value === w.id ? " sel" : ""}${g ? " moving" : ""}${isShown(w) ? "" : " cond-off"}`}
									style={{ ...at(box), ...tileStyle(w) }}
									onPointerDown={(e) => begin(e, w)}
									onContextMenu={(e) => {
										e.preventDefault();
										e.stopPropagation();
										selected.value = w.id;
										showPanel("right", true);
										menu.value = { x: e.clientX, y: e.clientY, id: w.id };
									}}
									onFocus={() => {
										selected.value = w.id;
										showPanel("right", true);
									}}>
									<div class="ed-inner">{Component ? <Component w={w} /> : <Missing type={w.type} />}</div>
									{Object.keys(EDGES).map((edge) => (
										<span key={edge} class={`ed-edge ed-${edge}`} onPointerDown={(e) => begin(e, w, edge)} />
									))}
									{g && (
										<span class="ed-size">
											{g.w} × {g.h}
										</span>
									)}
								</div>
							);
						})}
						{c && landing && (
							<div class="ed-drop" style={at(landing.box)} aria-hidden="true">
								<Icon name={c.icon} size={24} />
							</div>
						)}
						{!page.widgets.length && !c && <p class="ed-blank">{t("desktop.empty")}</p>}
					</div>
				</div>
			</div>
			<p class="stage-note">
				{t("desktop.stage_note")}
				{step > 0 && ` ${t("desktop.snap_help")}`}
			</p>
		</div>
	);
}

const openSettings = () => {
	settingsJump.value = { tab: "desktop", id: "desktop-speed" };
	reopen("settings");
};

type Choice<K extends keyof DesktopOptions> = [value: DesktopOptions[K], label: string][];

function Pick<K extends "grid" | "rate" | "fps" | "pictures">({ name, choices }: { name: K; choices: Choice<K> }) {
	return (
		<Select
			label={t(`desktop.${name}`)}
			value={String(desktopOptions.value![name])}
			options={choices.map(([value, label]) => ({ value: String(value), label }))}
			onChange={(id) => void setOptions({ [name]: choices.find(([value]) => String(value) === id)![0] })}
		/>
	);
}

const pixels = (n: number) => t("desktop.n_pixels", { n });
const GridPick = () => (
	<Pick name="grid" choices={[[0, t("desktop.grid_none")], [8, pixels(8)], [16, pixels(16)], [32, pixels(32)], [64, t("desktop.grid_half", { n: 64 })], [128, t("desktop.grid_button", { n: 128 })]]} />
);

/** The desktop's own colour is kept apart from the theme, so another theme leaves it alone. */
function Accent() {
	const own = desktopOptions.value!.accent;
	return (
		<span class="desk-accent">
			<button type="button" class={`btn small${own ? "" : " on"}`} aria-pressed={!own} onClick={() => void setOptions({ accent: "" })}>
				<i class="desk-dot" style={{ background: accentOf(deck.value?.theme) }} aria-hidden="true" />
				{t("desktop.accent_synced")}
			</button>
			<AccentPicker value={own || accentOf(deck.value?.theme)!} onChange={(accent) => void setOptions({ accent })} />
		</span>
	);
}

export function DesktopSettings() {
	const now = desktopOptions.value;
	if (!now) return null;
	const seconds = (n: number) => t("desktop.every_n_seconds", { n });
	const frames = (n: number) => t("desktop.n_frames", { n });
	const flip = (name: "on" | "motion" | "game") => <Switch label={t(`desktop.${name === "on" ? "show" : name}`)} checked={now[name]} onChange={(on) => void setOptions({ [name]: on })} />;
	return (
		<>
			<Problem />
			<Group>
				<Setting id="desktop-on" label={t("desktop.show")} hint={t("desktop.show_help")}>
					{flip("on")}
				</Setting>
				{now.on && (
					<Setting label={t("desktop.arrange")} hint={t("desktop.arrange_help")}>
						<button
							type="button"
							class="btn"
							onClick={() => {
								dialog.value = null;
								openDesktop();
							}}>
							<Icon name="computer" size={16} />
							{t("desktop.open")}
						</button>
					</Setting>
				)}
			</Group>
			<Group icon="palette" title={t("editor.appearance")}>
				<Setting id="desktop-accent" label={t("desktop.accent")} hint={t("desktop.accent_help")} stack>
					<Accent />
				</Setting>
				<Setting id="desktop-grid" label={t("desktop.grid")} hint={t("desktop.grid_help")}>
					<GridPick />
				</Setting>
			</Group>
			<Group id="desktop-speed" icon="speed" title={t("settings.performance")} hint={t("desktop.performance_help")}>
				<Setting id="desktop-rate" label={t("desktop.rate")} hint={t("desktop.rate_help")}>
					<Pick name="rate" choices={[[0, t("desktop.rate_live")], [1000, t("desktop.every_second")], [2000, seconds(2)], [5000, seconds(5)], [10000, seconds(10)]]} />
				</Setting>
				<Setting id="desktop-motion" label={t("desktop.motion")} hint={t("desktop.motion_help")}>
					{flip("motion")}
				</Setting>
				<Setting id="desktop-fps" label={t("desktop.fps")} hint={t("desktop.fps_help")}>
					<Pick name="fps" choices={[[0, t("desktop.fps_max")], [60, frames(60)], [30, frames(30)], [15, frames(15)]]} />
				</Setting>
				<Setting id="desktop-pictures" label={t("desktop.pictures")} hint={t("desktop.pictures_help")}>
					<Pick name="pictures" choices={[["sharp", t("desktop.pictures_sharp")], ["light", t("desktop.pictures_light")]]} />
				</Setting>
				{fullScreen.value && (
					<Setting id="desktop-game" label={t("desktop.game")} hint={t("desktop.game_help")}>
						{flip("game")}
					</Setting>
				)}
			</Group>
		</>
	);
}

export function DesktopPanel({ page }: { page: Page }) {
	const index = pageIndex.value;
	const m = monitorOf(page);
	const [confirm, setConfirm] = useState(false);
	useEffect(() => setConfirm(false), [page.id]);
	return (
		<>
			<header class="insp-head">
				<span class="lib-icon">
					<Icon name={m ? "monitor" : "plug"} size={20} />
				</span>
				<span class="lib-text">
					<span>{page.name}</span>
					<span class="lib-hint">
						{m ? `${m.area[2]} × ${m.area[3]}, ${Math.round(m.scale * 100)} %` : t("desktop.disconnected")}
					</span>
				</span>
			</header>
			<div class="desk-options">
				<label class="sd-switch">
					<span>{t("desktop.show")}</span>
					<Switch label={t("desktop.show")} checked onChange={() => void setOptions({ on: false })} />
				</label>
				<div class="field">
					<span class="label">{t("desktop.grid")}</span>
					<GridPick />
				</div>
				<div class="field">
					<span class="label">{t("desktop.accent")}</span>
					<Accent />
				</div>
				<button type="button" class="btn" onClick={() => openSettings()}>
					<Icon name="speed" size={16} />
					{t("desktop.performance_open")}
				</button>
				{monitors.value.length > 1 && <MonitorMap />}
				{m && !m.wallpaper.url && (
					<>
						<Fields fields={[{ key: "image", label: t("desktop.picture"), kind: "image" }]} values={page} onChange={(patch) => mutate((d) => Object.assign(d.pages[index], patch))} />
						<span class="hint">{t("desktop.picture_help")}</span>
					</>
				)}
				{!m && monitors.value.length > 0 && (
					<div class="row wrap">
						<button type="button" class="btn danger" onClick={() => (confirm ? removePage(index) : setConfirm(true))}>
							<Icon name="trash" size={14} />
							{t(confirm ? "editor.confirm" : "desktop.forget")}
						</button>
					</div>
				)}
				<span class="hint">{t("desktop.icons_covered")}</span>
			</div>
			<p class="empty">{t("editor.click_an_item_in_the_preview")}</p>
		</>
	);
}

/** Where a widget is, to the pixel. Taken when the field is left, so a half typed number moves nothing. */
export function PixelBox({ page, w }: { page: Page; w: Widget }) {
	const { w: W, h: H } = page.monitor!;
	const field = (key: "x" | "y" | "w" | "h", label: string, max: number) => (
		<label class="field">
			<span class="label">{label}</span>
			<input
				type="number"
				min={key === "w" || key === "h" ? LEAST : 0}
				max={max}
				value={w[key]}
				onChange={(e) => {
					const typed = e.currentTarget.valueAsNumber;
					const box = inside({ x: w.x, y: w.y, w: w.w, h: w.h, ...(Number.isFinite(typed) && { [key]: typed }) }, W, H);
					e.currentTarget.value = String(box[key]);
					placeWidget(w.id, box);
				}}
			/>
		</label>
	);
	return (
		<div class="desk-box">
			{field("w", t("editor.width"), W)}
			{field("h", t("editor.height"), H)}
			{field("x", t("desktop.left"), W - w.w)}
			{field("y", t("desktop.top"), H - w.h)}
		</div>
	);
}
