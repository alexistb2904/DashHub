import { signal } from "@preact/signals";
import { useEffect, useRef, useState } from "preact/hooks";
import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { api, deck, pageIndex, say, type Deck, type Page, type Widget } from "../../core/store";
import { addPage, dialTop, gridRows, isDial, mutate, saving, surface } from "../model/model";
import { Fields } from "../fields/Fields";
import { Select, Switch, Track } from "../controls/ui";

type Model = { id: string; name: string; cols: number; rows: number; px: number; dials: number };
type Level = "full" | "simple" | "timer" | "slider" | "keys" | "static";
type Status = {
	state: "absent" | "on" | "elgato" | "kept" | "busy" | "idle";
	device: { name: string; cols: number; rows: number; dials: number; px: number; model: string; simulated: boolean; serial?: string; firmware?: string } | null;
	elgato: boolean;
	access: "ok" | "refused" | null;
	why: string | null;
	page: string | null;
	error: string | null;
	sim: { plugged: boolean; busy: boolean; elgato: boolean; model: string } | null;
	// What takes all the keys for a moment (a number pad, a level), and a key with no item when the theme colours it.
	panel: Record<string, string> | null;
	blank: string | null;
};

const models = signal<Model[]>([]);
export const presets = signal<{ id: string; name: string; icon: string }[]>([]);
const support = signal<Record<string, Level>>({});
export const status = signal<Status | null>(null);
export const marks = signal<Record<string, string>>({});
// The page those marks are for. A page the Stream Deck does not show (it shows the server's pages) gets none.
export const marksOf = signal<string | null>(null);
export const pressing = signal(false);

export const levelOf = (type: string): Level => support.value[type] ?? "static";
export const badgeOf = (type: string) => (levelOf(type) === "full" ? "" : t(levelOf(type) === "static" ? "streamdeck.not_interactive" : "streamdeck.simplified"));
export const noteOf = (type: string) => t(`streamdeck.note_${levelOf(type)}`);
export const shot = (query: string) => `/api/admin/streamdeck/render.png?${query}`;
export const streamdeckPages = () => (deck.value?.pages ?? []).filter((p) => p.target === "streamdeck");

async function ask(path: string, body?: unknown) {
	try {
		const out = await api(body === undefined ? "GET" : "POST", `/api/admin/streamdeck${path}`, body);
		status.value = out.status;
		return out;
	} catch (e) {
		say(String((e as Error).message || e));
		return null;
	}
}

export function openStreamDeck() {
	surface.value = "streamdeck";
	const first = deck.value?.pages.findIndex((p) => p.target === "streamdeck") ?? -1;
	if (first >= 0) pageIndex.value = first;
}

export function openScreens() {
	surface.value = "screens";
	pressing.value = false;
	pageIndex.value = Math.max(0, deck.value?.pages.findIndex((p) => !p.target) ?? 0);
}

export function useStreamDeck(page: string | undefined) {
	useEffect(() => {
		void ask("").then((out) => {
			if (!out) return;
			models.value = out.models;
			support.value = out.support;
			presets.value = out.presets;
		});
	}, []);
	useEffect(() => {
		if (page) void ask("/page", { id: page });
	}, [page]);
	const saved = saving.value === "saved",
		quick = pressing.value;
	useEffect(() => {
		let live = true;
		const read = async () => {
			if (document.hidden) return;
			const out = await api("GET", `/api/admin/streamdeck/marks?page=${encodeURIComponent(page ?? "")}`).catch(() => null);
			if (!live || !out) return;
			status.value = out.status;
			if (JSON.stringify(out.marks) !== JSON.stringify(marks.peek())) marks.value = out.marks;
			marksOf.value = page ?? null;
		};
		void read();
		const timer = setInterval(read, quick ? 250 : 1000);
		return () => {
			live = false;
			clearInterval(timer);
		};
	}, [page, saved, quick]);
}

function Facts({ s }: { s: Status }) {
	if (!s.device) return null;
	return (
		<p class="sd-facts">
			<span class={`sd-fact${s.elgato ? " warn" : ""}`}>{t(s.elgato ? "streamdeck.elgato_running" : "streamdeck.elgato_closed")}</span>
			<span class={`sd-fact${s.access === "refused" ? " warn" : ""}`} title={s.why ?? undefined}>
				{t(s.access === "ok" ? "streamdeck.usb_ok" : s.access === "refused" ? "streamdeck.usb_refused" : "streamdeck.usb_unknown")}
			</span>
		</p>
	);
}

export function DeckStatus() {
	const s = status.value;
	const grid = deck.value?.streamdeck;
	if (!s) return null;
	const d = s.device;
	const name = d?.name ?? "";
	const text = {
		absent: t("streamdeck.state_absent"),
		on: t("streamdeck.state_on", { name }),
		elgato: t("streamdeck.state_elgato", { name }),
		kept: t("streamdeck.state_kept", { name }),
		busy: t("streamdeck.state_busy", { name }),
		idle: t("streamdeck.state_idle", { name }),
	}[s.state];
	const other = d && grid && (d.cols !== grid.cols || d.rows !== grid.rows || d.dials !== (grid.dials ?? 0));
	if (s.state === "on" && !other && !s.error) return null;
	const stuck = s.state === "elgato" || s.state === "busy" || s.state === "kept";
	return (
		<div class={`sd-status ${s.state}`} role="status">
			<p class="sd-line">
				<Icon name={s.state === "on" ? "check" : s.state === "absent" || s.state === "idle" ? "plug" : "alert"} size={16} />
				<span>
					{text}
					{d?.simulated ? ` ${t("streamdeck.simulated_tag")}` : ""}
				</span>
			</p>
			{stuck && <Facts s={s} />}
			{s.state === "elgato" && <p class="hint">{t(s.access === "refused" ? "streamdeck.elgato_holds_it" : "streamdeck.elgato_would_fight")}</p>}
			{s.state === "busy" && <p class="hint">{t("streamdeck.busy_help", { why: s.why ?? "" })}</p>}
			{(s.state === "elgato" || s.state === "kept" || s.state === "busy") && (
				<div class="row wrap">
					{s.state === "elgato" && (
						<button type="button" class="btn" onClick={() => void ask("/choice", { keep: true })}>
							{t("streamdeck.keep_elgato")}
						</button>
					)}
					{s.state === "elgato" && (
						<button
							type="button"
							class="btn primary"
							onClick={async () => {
								const out = await ask("/quit-elgato", {});
								if (out?.status.elgato) say(t("streamdeck.quit_failed"));
							}}>
							{t("streamdeck.quit_elgato")}
						</button>
					)}
					<button
						type="button"
						class={`btn${s.state === "elgato" ? "" : " primary"}`}
						onClick={async () => {
							const out = await ask("/choice", { keep: false });
							if (out?.status.elgato) say(t("streamdeck.still_running"));
						}}>
						{t(s.state === "kept" ? "streamdeck.use_dashhub" : s.state === "elgato" ? "streamdeck.closed_retry" : "streamdeck.retry")}
					</button>
				</div>
			)}
			{other && d && grid && (
				<p class="sd-line warn">
					<Icon name="alert" size={16} />
					<span>{t("streamdeck.other_grid", { cols: grid.cols, rows: grid.rows, dcols: d.cols, drows: d.rows })}</span>
					<button type="button" class="btn" onClick={() => setGrid({ model: d.model, cols: d.cols, rows: d.rows, dials: d.dials })}>
						{t("streamdeck.fit_device")}
					</button>
				</p>
			)}
			{s.error && (
				<p class="sd-line warn">
					<Icon name="alert" size={16} />
					<span>{s.error}</span>
				</p>
			)}
		</div>
	);
}

export function setGrid(next: Partial<NonNullable<Deck["streamdeck"]>>) {
	const now = deck.value?.streamdeck;
	if (!now) return;
	const grid = { ...now, ...next, dials: Math.min(next.dials ?? now.dials ?? 0, next.cols ?? now.cols) };
	const was = now.dials ? now.rows * 2 : Infinity,
		top = grid.dials ? grid.rows * 2 : Infinity;
	const moved = (w: Widget) => (w.y >= was ? { ...w, y: top } : w);
	const stays = (w: Widget) => isDial(w) || (w.y >= top ? w.y === top && w.x + w.w <= grid.dials * 2 : w.x + w.w <= grid.cols * 2 && w.y + w.h <= grid.rows * 2);
	if (streamdeckPages().some((p) => p.widgets.some((w) => !stays(moved(w))))) return say(t("editor.some_items_wouldnt_fit_move_them"));
	mutate((d) => {
		d.streamdeck = grid;
		for (const p of d.pages) if (p.target === "streamdeck") Object.assign(p, { cols: grid.cols, rows: gridRows(grid), widgets: p.widgets.map(moved) });
	});
}

function Count({ label, value, min, max, onChange }: { label: string; value: number; min: number; max: number; onChange: (v: number) => void }) {
	return (
		<div class="stepper">
			<span class="label">{label}</span>
			<button type="button" class="mini" aria-label={t("editor.decrease_label", { label })} disabled={value <= min} onClick={() => onChange(value - 1)}>
				<Icon name="minus" size={14} />
			</button>
			<output>{value}</output>
			<button type="button" class="mini" aria-label={t("editor.increase_label", { label })} disabled={value >= max} onClick={() => onChange(value + 1)}>
				<Icon name="plus" size={14} />
			</button>
		</div>
	);
}

export type Grid = { model: string; cols: number; rows: number; dials?: number };

function GridFields({ value, onChange }: { value: Grid; onChange: (next: Partial<Grid>) => void }) {
	const options = [
		...models.value.map((m) => ({ value: m.id, label: `${m.name} · ${m.cols} × ${m.rows}${m.dials ? ` · ${t("streamdeck.n_dials", { n: m.dials })}` : ""}`, icon: "grid" })),
		{ value: "custom", label: t("streamdeck.other_model"), icon: "sliders" },
	];
	return (
		<>
			<div class="field">
				<span class="label">{t("streamdeck.model")}</span>
				<Select
					value={value.model}
					options={options}
					label={t("streamdeck.model")}
					onChange={(id) => {
						const m = models.value.find((x) => x.id === id);
						onChange(m ? { model: id, cols: m.cols, rows: m.rows, dials: m.dials } : { model: id });
					}}
				/>
			</div>
			<div class="steppers">
				<Count label={t("editor.columns")} value={value.cols} min={1} max={16} onChange={(cols) => onChange({ cols, model: "custom" })} />
				<Count label={t("editor.rows")} value={value.rows} min={1} max={8} onChange={(rows) => onChange({ rows, model: "custom" })} />
				<Count label={t("streamdeck.dials")} value={value.dials ?? 0} min={0} max={value.cols} onChange={(dials) => onChange({ dials, model: "custom" })} />
			</div>
		</>
	);
}

function Simulator() {
	const s = status.value;
	const sim = s?.sim;
	const set = (patch: Record<string, boolean>) => void ask("/sim", patch);
	const row = (label: string, checked: boolean, change: (v: boolean) => void) => (
		<label class="sd-switch">
			<span>{label}</span>
			<Switch label={label} checked={checked} onChange={change} />
		</label>
	);
	return (
		<div class="sd-sim">
			{row(t("streamdeck.sim_on"), !!sim, (on) => {
				if (!on) pressing.value = false;
				set({ on });
			})}
			<span class="hint">{t("streamdeck.sim_help")}</span>
			{sim && (
				<>
					<div class="field">
						<span class="label">{t("streamdeck.sim_model")}</span>
						<Select
							value={sim.model}
							label={t("streamdeck.sim_model")}
							onChange={(model) => void ask("/sim", { model })}
							options={models.value.filter((m) => m.id === "mk2" || m.id === "plus").map((m) => ({ value: m.id, label: m.name, icon: "grid" }))}
						/>
					</div>
					{row(t("streamdeck.sim_plugged"), sim.plugged, (plugged) => set({ plugged }))}
					{row(t("streamdeck.sim_elgato"), sim.elgato, (elgato) => set({ elgato }))}
					{row(t("streamdeck.sim_busy"), sim.busy, (busy) => set({ busy }))}
					{row(t("streamdeck.sim_press"), pressing.value, (on) => (pressing.value = on))}
				</>
			)}
		</div>
	);
}

export async function firstPage(id: string, grid?: Grid) {
	const out = id ? await ask("/presets", { id, grid }) : null;
	addPage(out?.page);
}

export function DeckGrid({ onGrid }: { onGrid: (grid: Grid, first: string) => void }) {
	useStreamDeck(undefined);
	const found = status.value?.device;
	const [grid, setGridDraft] = useState<Grid | null>(null);
	const [first, setFirst] = useState("pc");
	const mk2 = models.value.find((m) => m.id === "mk2") ?? models.value[0];
	const value =
		grid ??
		(found ? { model: found.model, cols: found.cols, rows: found.rows, dials: found.dials } : mk2 ? { model: mk2.id, cols: mk2.cols, rows: mk2.rows, dials: mk2.dials } : null);
	useEffect(() => {
		if (value) onGrid(value, first);
	}, [JSON.stringify(value), first]);
	return (
		<>
			<DeckStatus />
			{value && (
				<>
					<h3>{t(found ? "streamdeck.detected_grid" : "editor.grid")}</h3>
					<GridFields value={value} onChange={(next) => setGridDraft({ ...value, ...next })} />
					<div class="field">
						<span class="label">{t("streamdeck.first_page")}</span>
						<Select
							value={first}
							label={t("streamdeck.first_page")}
							onChange={setFirst}
							options={[...presets.value.map((p) => ({ value: p.id, label: p.name, icon: p.icon })), { value: "", label: t("streamdeck.blank_page"), icon: "plus" }]}
						/>
					</div>
				</>
			)}
		</>
	);
}

export function DeckSetup() {
	const picked = useRef<{ grid: Grid; first: string } | null>(null);
	const create = () => {
		const now = picked.current;
		if (!now) return;
		mutate((d) => (d.streamdeck = { ...now.grid, brightness: 70 }), true);
		void firstPage(now.first, now.grid);
	};
	return (
		<div class="stage">
			<div class="sd-setup">
				<h2>
					<Icon name="grid" size={20} />
					{t("streamdeck.title")}
				</h2>
				<p class="hint">{t("streamdeck.intro")}</p>
				<DeckGrid onGrid={(grid, first) => (picked.current = { grid, first })} />
				<button type="button" class="btn primary" onClick={create}>
					{t("streamdeck.create_grid")}
				</button>
				<details class="section">
					<summary>
						{t("streamdeck.no_hardware")}
						<Icon name="chevron-down" size={14} />
					</summary>
					<div class="section-body">
						<Simulator />
					</div>
				</details>
			</div>
		</div>
	);
}

export function DeckPanel() {
	const grid = deck.value?.streamdeck;
	if (!grid) return null;
	return (
		<>
			<details class="section" open>
				<summary>
					{t("streamdeck.title")}
					<Icon name="chevron-down" size={14} />
				</summary>
				<div class="section-body">
					<GridFields value={grid} onChange={setGrid} />
					<span class="hint">{t("streamdeck.grid_help")}</span>
					<span class="label">{t("streamdeck.brightness")}</span>
					<Track label={t("streamdeck.brightness")} value={grid.brightness} min={0} max={100} step={5} onChange={(v) => setGrid({ brightness: Math.round(v / 5) * 5 })} />
					<Fields
						fields={[
							{ key: "theme", label: t("streamdeck.theme"), kind: "remote", url: "/api/admin/theme-choices", default: "usual", help: t("streamdeck.theme_help") },
							{
								key: "pin",
								label: t("streamdeck.pin"),
								kind: "select",
								default: "",
								help: t("streamdeck.pin_help"),
								choices: [
									["", t("streamdeck.pin_type")],
									["hold", t("streamdeck.pin_hold")],
								],
							},
							{
								key: "sleep",
								label: t("streamdeck.sleep"),
								kind: "select",
								default: "0",
								help: grid.sleep ? t("streamdeck.sleep_help") : undefined,
								choices: [["0", t("streamdeck.sleep_never")], ...["5", "10", "30", "60"].map((n): [string, string] => [n, t("streamdeck.sleep_after", { n })])],
							},
						]}
						values={{ ...grid, sleep: String(grid.sleep ?? 0) }}
						onChange={(patch) => setGrid("sleep" in patch ? { sleep: Number(patch.sleep) } : patch)}
					/>
				</div>
			</details>
			{presets.value.length > 0 && (
				<details class="section" open>
					<summary>
						{t("streamdeck.ready_pages")}
						<Icon name="chevron-down" size={14} />
					</summary>
					<div class="section-body">
						<span class="hint">{t("streamdeck.ready_pages_help")}</span>
						<span class="chips">
							{presets.value.map((p) => (
								<button type="button" key={p.id} class="chip" onClick={() => void firstPage(p.id, grid)}>
									<Icon name={p.icon} size={14} />
									{p.name}
								</button>
							))}
						</span>
					</div>
				</details>
			)}
			<details class="section">
				<summary>
					{t("streamdeck.no_hardware")}
					<Icon name="chevron-down" size={14} />
				</summary>
				<div class="section-body">
					<Simulator />
				</div>
			</details>
		</>
	);
}

export function DeckLink({ page }: { page: string }) {
	useStreamDeck(page);
	return null;
}

const KNOB: Record<string, string> = { follow: "chevron-up", control: "sliders", media: "music", pages: "layers", actions: "bolt" };

const hold = (e: PointerEvent) => {
	e.stopPropagation();
	(e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
};

const pressed = (key: number) => ({
	class: "press",
	onPointerDown: (e: PointerEvent) => {
		hold(e);
		void ask("/sim/key", { key, down: true });
		// The key may be gone by the time it is let go: closing a panel removes it.
		window.addEventListener("pointerup", () => void ask("/sim/key", { key, down: false }), { once: true });
	},
});

export const blankKey = (key: number) => {
	const mark = status.value?.blank;
	return mark ? { backgroundImage: `url("/api/admin/streamdeck/key.png?blank&key=${key}&v=${mark}")` } : undefined;
};

/** What takes over the keys for a moment, over the items of the page. */
export function KeyPanel({ page }: { page: Page }) {
	const s = status.value;
	if (!pressing.value || !s?.panel || !s.device || s.page !== page.id) return null;
	return (
		<div class="sd-keys sd-panel" style={{ "--cols": page.cols, "--rows": page.rows }}>
			{Array.from({ length: s.device.cols * s.device.rows }, (_, key) => (
				<i key={key} style={s.panel![key] ? { backgroundImage: `url("/api/admin/streamdeck/key.png?key=${key}&v=${s.panel![key]}")` } : undefined} {...pressed(key)} />
			))}
		</div>
	);
}

export function KeyShots({ page, w }: { page: Page; w: Widget }) {
	const dial = isDial(w),
		strip = !dial && w.y >= dialTop(page);
	const wide = Math.max(1, w.w >> 1),
		high = strip ? 1 : Math.max(1, w.h >> 1);
	const known = marksOf.value === page.id;
	const mark = known ? marks.value[w.id] : undefined;
	// A key the Stream Deck does not show is drawn from the widget itself: the picture is right, only its live values wait.
	const drawn = encodeURIComponent(JSON.stringify(w));
	// shortcut: a widget too long for a URL is drawn as last saved, send it in a POST body if that shows up stale.
	const picture = mark
		? shot(`id=${w.id}&v=${mark}`)
		: !known || mark !== undefined || dial
			? ""
			: drawn.length < 6000
				? shot(`w=${drawn}`)
				: shot(`id=${w.id}&v=${drawn.length}`);
	const live = pressing.value;
	const from = useRef({ x: 0, at: 0 });
	const [turned, setTurned] = useState(0);
	const cut = (dx: number, dy: number) =>
		picture
			? {
					backgroundImage: `url("${picture}")`,
					backgroundSize: `${wide * 100}% ${high * 100}%`,
					backgroundPosition: `${wide > 1 ? (dx / (wide - 1)) * 100 : 0}% ${high > 1 ? (dy / (high - 1)) * 100 : 0}%`,
				}
			: undefined;
	// The strip is 200 pixels per dial: a touch, a long touch or a swipe at the pointer.
	const along = (e: PointerEvent, cell: number) => {
		const box = (e.currentTarget as HTMLElement).getBoundingClientRect();
		return Math.round(((w.x >> 1) + cell + Math.min(Math.max((e.clientX - box.left) / box.width, 0), 0.99)) * 200);
	};
	const touch = (cell: number) =>
		live
			? {
					onPointerDown: (e: PointerEvent) => {
						hold(e);
						from.current = { x: along(e, cell), at: Date.now() };
					},
					onPointerUp: (e: PointerEvent) => {
						const x = along(e, cell),
							swiped = Math.abs(x - from.current.x) > 60;
						void ask("/sim/touch", swiped ? { x: from.current.x, to: x } : { x, long: Date.now() - from.current.at > 500 });
					},
				}
			: {};
	if (dial) {
		const cell = w.x >> 1,
			mode = w.mode ?? "follow";
		const covered = page.widgets.some((o) => !isDial(o) && o.y === w.y - 1 && o.x <= w.x && w.x < o.x + o.w);
		return (
			<div class="sd-knob" data-mode={mode}>
				{mark && !covered && <i class={live ? "press" : ""} style={cut(0, 0)} {...touch(0)} />}
				<b
					class={live ? "press" : ""}
					style={{ "--turn": `${turned * 16}deg` }}
					title={live ? t("streamdeck.sim_dial") : t(`streamdeck.dial_${mode}`)}
					onPointerDown={
						live
							? (e) => {
									hold(e);
									void ask("/sim/dial", { dial: cell, down: true });
								}
							: undefined
					}
					onPointerUp={live ? () => void ask("/sim/dial", { dial: cell, down: false }) : undefined}
					onWheel={
						live
							? (e) => {
									const turn = e.deltaY < 0 ? 1 : -1;
									setTurned((n) => n + turn);
									void ask("/sim/dial", { dial: cell, turn });
								}
							: undefined
					}>
					<Icon name={(mode === "control" || mode === "actions") && w.icon ? w.icon : KNOB[mode]} size={18} />
				</b>
			</div>
		);
	}
	return (
		<div class={`sd-shots${picture ? "" : " blank"}${strip ? " strip" : ""}`} style={{ "--kw": wide, "--kh": high }}>
			{Array.from({ length: wide * high }, (_, i) => {
				const dx = i % wide,
					dy = Math.floor(i / wide);
				const key = ((w.y >> 1) + dy) * page.cols + (w.x >> 1) + dx;
				return strip ? (
					<i key={i} class={live ? "press" : ""} style={cut(dx, 0)} {...touch(dx)} />
				) : (
					<i key={i} style={cut(dx, dy)} {...(live ? pressed(key) : {})} />
				);
			})}
		</div>
	);
}
