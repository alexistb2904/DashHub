import { useEffect, useLayoutEffect, useRef, useState } from "preact/hooks";
import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { api, type Field } from "../../core/store";
import { useRemote } from "./RemoteField";
import {
	ASPECT,
	arrange,
	autoZone,
	type Box,
	clip,
	dragZone,
	edgeZone,
	past,
	placeLamp,
	placeOf,
	pushLamp,
	REACH,
	type Section,
	type Side,
	settle,
	slide,
	stretch,
	type Zone,
	zonesOf,
} from "./ambient";
import { type Option, Select, Track } from "../ui";

type Margins = Partial<Record<"left" | "top" | "right" | "bottom", number>>;
type Around = { parts?: Section[]; margins?: Margins };
type Lamp = Option & { leds: number };
type View = {
	at: number;
	on: boolean;
	following: boolean;
	testing: boolean;
	step: string;
	error: string;
	slow: string;
	wide: number;
	high: number;
	pixels: string;
	lights: Record<string, { colors: string[]; sent: number }>;
};

const VIEW = "/p/lights/screen";
const SETTINGS = "/api/admin/plugin/lights";
const LIVE = 100;
const CALM = 2000;
const SEND = 90;
// The lights take their own look back 15 seconds after the last word from here, in case the page is closed.
const KEEP = 5000;
const ZOOM = 8;
// How close to an end of the screen, in pixels, a dragged one sticks to it.
const STICK = 5;
const EDGES = ["left", "top", "right", "bottom"] as const;
const BRUSHES: { zone: Zone; color: string }[] = [
	{ zone: "left", color: "#00ff3c" },
	{ zone: "top", color: "#0050ff" },
	{ zone: "right", color: "#ff0000" },
	{ zone: "bottom", color: "#ffa000" },
	{ zone: "all", color: "#b400ff" },
	{ zone: "", color: "#000000" },
];
const colorOf = (zone: Zone) => BRUSHES.find((b) => b.zone === zone)!.color;
const nameOfZone = (zone: Zone) => t(`editor.ambient_${zone || "none"}`);

const run = async (...actions: Record<string, unknown>[]) => (await api<{ errors?: string[] }>("POST", "/api/admin/run", { actions })).errors ?? [];

// The strip laid out flat: press or drag to say where its LEDs are.
function Tape({ name, zones, brush, paint }: { name: string; zones: Zone[]; brush: Zone; paint: (zones: Zone[]) => void }) {
	const last = useRef(-1);
	const shown = useRef(zones);
	shown.current = zones;
	const reach = (i: number) => {
		const from = last.current < 0 ? i : last.current;
		last.current = i;
		const next = shown.current.map((z, n) => (n >= Math.min(from, i) && n <= Math.max(from, i) ? brush : z));
		if (next.some((z, n) => z !== shown.current[n])) paint((shown.current = next));
	};
	const under = (e: PointerEvent) => {
		const led = document.elementFromPoint(e.clientX, e.clientY)?.closest<HTMLElement>("[data-led]");
		return led && (e.currentTarget as HTMLElement).contains(led) ? Number(led.dataset.led) : -1;
	};
	return (
		<div
			class={`ambient-tape${zones.length === 1 ? " lone" : ""}`}
			role="group"
			aria-label={t("editor.ambient_tape", { name })}
			onPointerDown={(e) => {
				const i = under(e);
				if (e.button || i < 0) return;
				e.currentTarget.setPointerCapture(e.pointerId);
				last.current = -1;
				reach(i);
			}}
			onPointerMove={(e) => {
				if (last.current < 0) return;
				const i = under(e);
				if (i >= 0) reach(i);
			}}
			onLostPointerCapture={() => {
				last.current = -1;
			}}>
			{zones.map((zone, i) => (
				<button
					type="button"
					key={i}
					data-led={i}
					class={zone ? "on" : ""}
					style={{ "--zone": colorOf(zone) }}
					aria-label={`${i + 1}, ${nameOfZone(zone)}`}
					title={String(i + 1)}
					onKeyDown={(e) => {
						if (e.key === "Enter" || e.key === " ") {
							e.preventDefault();
							last.current = -1;
							reach(i);
							last.current = -1;
						}
					}}
				/>
			))}
		</div>
	);
}

const ARROWS: Record<string, [number, number]> = { ArrowUp: [0, -0.005], ArrowDown: [0, 0.005], ArrowLeft: [-0.005, 0], ArrowRight: [0.005, 0] };
const CORNERS: [0 | 2, 1 | 3][] = [
	[0, 1],
	[2, 1],
	[0, 3],
	[2, 3],
];
const zoneOf = (row: Section, lone: boolean) => clip(row.zone ?? autoZone(row, lone));
const sideOf = (row: Section): Zone => (row.side === "none" ? "" : row.side);
const keyOf = (row: Section) => `${row.light}.${row.first}`;

function Exact({ label, value, min, max, onChange }: { label: string; value: number; min: number; max: number; onChange: (v: number) => void }) {
	const shown = Math.round(value * 1000) / 10;
	return (
		<label>
			{label}
			<input
				type="number"
				min={Math.round(min * 100)}
				max={Math.round(max * 100)}
				step={0.1}
				value={shown}
				onChange={(e) => {
					const v = e.currentTarget.valueAsNumber;
					e.currentTarget.value = String(shown);
					if (Number.isFinite(v)) onChange(v / 100);
				}}
			/>
		</label>
	);
}

type StageProps = {
	rows: Section[];
	lone: (light: string) => boolean;
	name: (light: string) => string;
	view: View | null;
	picked?: Section;
	pick: (row: Section) => void;
	move: (row: Section, patch: Partial<Section>) => void;
};

function Stage({ rows, lone, name, view, picked, pick, move }: StageProps) {
	const canvas = useRef<HTMLCanvasElement>(null);
	const stage = useRef<HTMLDivElement>(null);
	const held = useRef<{ x: number; y: number; row: Section } | null>(null);
	const room = useRef<HTMLDivElement>(null);
	const hand = useRef<{ x: number; y: number } | null>(null);
	const [zoom, setZoom] = useState(1);
	// The point of the screen that stays where it is while the zoom changes.
	const still = useRef<{ x: number; y: number; u: number; v: number } | null>(null);
	const zoomTo = (next: number, x?: number, y?: number) => {
		const box = stage.current?.getBoundingClientRect();
		const frame = room.current?.getBoundingClientRect();
		if (!box || !frame) return;
		const at = { x: x ?? frame.left + frame.width / 2, y: y ?? frame.top + frame.height / 2 };
		still.current = { ...at, u: (at.x - box.left) / box.width, v: (at.y - box.top) / box.height };
		setZoom(Math.min(ZOOM, Math.max(1, next)));
	};
	useLayoutEffect(() => {
		const box = stage.current?.getBoundingClientRect();
		const at = still.current;
		if (!box || !at || !room.current) return;
		room.current.scrollLeft += box.left + at.u * box.width - at.x;
		room.current.scrollTop += box.top + at.v * box.height - at.y;
		still.current = null;
	}, [zoom]);
	const stick = (v: number, size: number) => [0, 1].find((end) => Math.abs(v - end) * size < STICK) ?? v;
	useEffect(() => {
		const ink = canvas.current?.getContext("2d");
		if (!ink || !view) return;
		ink.clearRect(0, 0, view.wide, view.high);
		if (view.pixels.length !== view.wide * view.high * 6) return;
		const image = ink.createImageData(view.wide, view.high);
		for (let i = 0; i < view.wide * view.high; i++) {
			for (let k = 0; k < 3; k++) image.data[i * 4 + k] = Number.parseInt(view.pixels.slice(i * 6 + k * 2, i * 6 + k * 2 + 2), 16);
			image.data[i * 4 + 3] = 255;
		}
		ink.putImageData(image, 0, 0);
	}, [view?.pixels]);
	// `how` gets the section as it was when grabbed, and how far the pointer went since, in parts of the screen.
	const grab = (row: Section, how: (row: Section, dx: number, dy: number) => void) => ({
		onPointerDown: (e: PointerEvent) => {
			if (e.button) return;
			pick(row);
			(e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
			held.current = { x: e.clientX, y: e.clientY, row };
		},
		onPointerMove: (e: PointerEvent) => {
			const box = stage.current?.getBoundingClientRect();
			const from = held.current;
			if (box && from && (e.clientX !== from.x || e.clientY !== from.y)) how(from.row, (e.clientX - from.x) / box.width, (e.clientY - from.y) / box.height);
		},
		onLostPointerCapture: () => {
			held.current = null;
		},
		onKeyDown: (e: KeyboardEvent) => {
			const step = ARROWS[e.key];
			if (!step) return;
			e.preventDefault();
			how(row, ...(step.map((v) => v * (e.shiftKey ? 5 : 1)) as [number, number]));
		},
		onFocus: () => pick(row),
	});
	const order = [...new Set(rows.map((r) => r.light))];
	const zone = picked && zoneOf(picked, lone(picked.light));
	const spread = (box: Box) => ({ left: `${box[0] * 100}%`, top: `${box[1] * 100}%`, width: `${(box[2] - box[0]) * 100}%`, height: `${(box[3] - box[1]) * 100}%` });
	return (
		<>
			<div
				class="ambient-room"
				ref={room}
				style={{ "--zoom": String(zoom) }}
				onWheel={(e) => {
					if (!e.ctrlKey || document.fullscreenElement) return;
					e.preventDefault();
					zoomTo(zoom * Math.exp(-e.deltaY / 400), e.clientX, e.clientY);
				}}
				onPointerDown={(e) => {
					// A finger already scrolls it.
					if (e.button || e.pointerType !== "mouse" || (e.target as HTMLElement).closest("button")) return;
					e.currentTarget.setPointerCapture(e.pointerId);
					hand.current = { x: e.clientX, y: e.clientY };
				}}
				onPointerMove={(e) => {
					if (!hand.current) return;
					e.currentTarget.scrollBy(hand.current.x - e.clientX, hand.current.y - e.clientY);
					hand.current = { x: e.clientX, y: e.clientY };
				}}
				onLostPointerCapture={() => {
					hand.current = null;
				}}>
				<div class="ambient-stage" ref={stage}>
					<canvas ref={canvas} width={view?.wide ?? 64} height={view?.high ?? 36} aria-hidden="true" />
					{view?.step && <p role="status">{t(`editor.ambient_step_${view.step}`)}</p>}
					{rows
						.filter((r) => r.side !== "none" && r !== picked)
						.map((r) => (
							<i key={`${keyOf(r)}.zone`} class="ambient-zone" aria-hidden="true" style={{ ...spread(zoneOf(r, lone(r.light))), "--lit": colorOf(r.side as Side) }} />
						))}
					{picked && zone && (
						<>
							<button
								type="button"
								key="zone"
								class="ambient-zone on"
								style={{ ...spread(zone), "--lit": colorOf(picked.side as Side) }}
								aria-label={t("editor.ambient_zone")}
								title={t("editor.ambient_zone")}
								{...grab(picked, (row, dx, dy) => move(row, { own: true, zone: dragZone(zoneOf(row, lone(row.light)), dx, dy) }))}
							/>
							{CORNERS.map((corner) => (
								<button
									type="button"
									key={`corner.${corner}`}
									class={`ambient-corner${(corner[0] === 0) === (corner[1] === 1) ? " down" : ""}`}
									style={{ left: `${zone[corner[0]] * 100}%`, top: `${zone[corner[1]] * 100}%`, "--lit": colorOf(picked.side as Side) }}
									aria-label={t("editor.ambient_zone_corner")}
									title={t("editor.ambient_zone_corner")}
									{...grab(picked, (row, dx, dy) => move(row, { own: true, zone: dragZone(zoneOf(row, lone(row.light)), dx, dy, corner) }))}
								/>
							))}
						</>
					)}
					{rows.flatMap((r) => {
						if (r.side === "none") return [];
						const side: Side = r.side;
						const live = view?.lights[r.light]?.colors;
						const { from = 0, to = 1 } = r;
						const leds = r.last - r.first + 1;
						const on = r === picked ? " on" : "";
						if (lone(r.light)) {
							const [x, y] = placeOf(r);
							return (
								<button
									type="button"
									key={keyOf(r)}
									class={`ambient-led lamp${on}`}
									style={{ "--x": `${x * 100}%`, "--y": `${y * 100}%`, "--lit": live?.[r.first - 1] ?? colorOf(side) }}
									aria-label={t("editor.ambient_move", { name: name(r.light) })}
									title={name(r.light)}
									{...grab(r, (row, dx, dy) => {
										const [sx, sy] = placeOf(row);
										move(row, placeLamp(sx + dx, sy + dy));
									})}
								/>
							);
						}
						const place = { "--out": String(order.indexOf(r.light)), "--away": String((r.far ?? 0) * REACH), "--lit": colorOf(side) };
						const whole = side === "all";
						const dots = Array.from({ length: whole ? 1 : leds }, (_, i) => {
							const along = whole ? 0.5 : from + ((r.flip ? leds - i - 0.5 : i + 0.5) / leds) * (to - from);
							return (
								<i
									key={`${r.light}.${r.first + i}.led`}
									aria-hidden="true"
									class={`ambient-led side-${side}`}
									style={{ ...place, "--along": `${along * 100}%`, "--lit": live?.[r.first - 1 + i] ?? colorOf(side) }}
								/>
							);
						});
						const upright = side === "left" || side === "right";
						const bar = (
							<button
								type="button"
								key={keyOf(r)}
								class={`ambient-bar side-${side}${on}`}
								style={{ ...place, "--from": `${from * 100}%`, "--long": `${(to - from) * 100}%` }}
								aria-label={t("editor.ambient_move", { name: `${name(r.light)}, ${nameOfZone(side)}` })}
								title={name(r.light)}
								{...grab(r, (row, dx, dy) => {
									if (whole) return;
									const out = { left: -dx, right: dx, top: -dy / ASPECT, bottom: dy / ASPECT }[side];
									const box = stage.current!.getBoundingClientRect();
									const [by, size] = upright ? [dy, box.height] : [dx, box.width];
									const { from: a = 0, to: b = 1 } = row;
									// Pulling a strip away does not make it slip along its side.
									const stuck = [a, b].map((end) => stick(end + by, size) - end).find((v) => Math.abs(v - by) > 1e-9);
									const along = !held.current ? by : Math.abs(by) * size < STICK * 2 ? 0 : (stuck ?? by);
									move(row, { ...slide(row, along), far: Math.round(Math.min(1, Math.max(0, (row.far ?? 0) + out / REACH)) * 1000) / 1000 });
								})}
							/>
						);
						if (whole || leds < 2 || !on) return [bar, ...dots];
						const set = (key: "from" | "to", at: number) => {
							const next = stretch(r, key, at);
							if (next[key] !== r[key]) move(r, next);
						};
						const grips = (["from", "to"] as const).map((key) => (
							<button
								type="button"
								key={`${keyOf(r)}.${key}`}
								class={`ambient-grip side-${side}`}
								style={{ ...place, "--along": `${(key === "from" ? from : to) * 100}%` }}
								role="slider"
								aria-label={`${nameOfZone(side)}, ${t("editor.ambient_grip")}`}
								aria-orientation={upright ? "vertical" : "horizontal"}
								aria-valuemin={Math.round(-past(side) * 100)}
								aria-valuemax={Math.round((1 + past(side)) * 100)}
								aria-valuenow={Math.round((key === "from" ? from : to) * 100)}
								title={t("editor.ambient_grip")}
								onPointerDown={(e) => e.currentTarget.setPointerCapture(e.pointerId)}
								onPointerMove={(e) => {
									const box = stage.current?.getBoundingClientRect();
									if (box && e.currentTarget.hasPointerCapture(e.pointerId))
										set(key, upright ? stick((e.clientY - box.top) / box.height, box.height) : stick((e.clientX - box.left) / box.width, box.width));
								}}
								onKeyDown={(e) => {
									const step = { ArrowUp: -0.005, ArrowLeft: -0.005, ArrowDown: 0.005, ArrowRight: 0.005 }[e.key];
									if (!step) return;
									e.preventDefault();
									set(key, (key === "from" ? from : to) + step * (e.shiftKey ? 5 : 1));
								}}
							/>
						));
						return [bar, ...dots, ...grips];
					})}
				</div>
			</div>
			<div class="ambient-zoom">
				<button
					type="button"
					class="mini"
					disabled={zoom <= 1}
					aria-label={t("editor.ambient_zoom_out")}
					title={t("editor.ambient_zoom_out")}
					onClick={() => zoomTo(zoom / 1.5)}>
					<Icon name="minus" size={16} />
				</button>
				<button
					type="button"
					class="btn ghost small"
					title={t("editor.ambient_zoom_all")}
					aria-label={`${t("editor.ambient_zoom_all")}, ${Math.round(zoom * 100)} %`}
					onClick={() => zoomTo(1)}>
					{`${Math.round(zoom * 100)} %`}
				</button>
				<button
					type="button"
					class="mini"
					disabled={zoom >= ZOOM}
					aria-label={t("editor.ambient_zoom_in")}
					title={t("editor.ambient_zoom_in")}
					onClick={() => zoomTo(zoom * 1.5)}>
					<Icon name="plus" size={16} />
				</button>
			</div>
		</>
	);
}

function Numbers({ row, lone, move }: { row: Section; lone: boolean; move: StageProps["move"] }) {
	const zone = zoneOf(row, lone);
	const { from = 0, to = 1 } = row;
	const [x, y] = placeOf(row);
	const room = past(row.side);
	return (
		<>
			<div class="ambient-margins">
				{lone ? (
					<>
						<Exact label={t("editor.ambient_across")} value={x} min={-REACH} max={1 + REACH} onChange={(v) => move(row, placeLamp(v, y))} />
						<Exact label={t("editor.ambient_down")} value={y} min={-REACH * ASPECT} max={1 + REACH * ASPECT} onChange={(v) => move(row, placeLamp(x, v))} />
					</>
				) : (
					row.side !== "all" && (
						<>
							<Exact label={t("editor.ambient_start")} value={from} min={-room} max={to} onChange={(v) => move(row, stretch(row, "from", v))} />
							<Exact label={t("editor.ambient_end")} value={to} min={from} max={1 + room} onChange={(v) => move(row, stretch(row, "to", v))} />
						</>
					)
				)}
			</div>
			<div class="ambient-margins" role="group" aria-label={t("editor.ambient_zone")}>
				<span class="hint">{t("editor.ambient_zone")}</span>
				{EDGES.map((edge, i) => (
					<Exact key={edge} label={nameOfZone(edge)} value={zone[i]} min={0} max={1} onChange={(v) => move(row, { own: true, zone: edgeZone(zone, i, v) })} />
				))}
			</div>
			<span class="hint">{t("editor.ambient_exact_hint")}</span>
		</>
	);
}

export function AmbientField({ field: f, value, values, set }: { field: Field; value: Around; values: Record<string, any>; set: (v: Around) => void }) {
	const remote = useRemote(f, values);
	const lamps = remote.options as Lamp[];
	const parts = value.parts ?? [];
	const [view, setView] = useState<View | null>(null);
	const [error, setError] = useState("");
	const [brush, setBrush] = useState<Zone>("top");
	const [chosen, setChosen] = useState("");
	const [round, setRound] = useState(0);
	const [rate, setRate] = useState(0);
	const counted = useRef({ at: 0, sent: 0 });
	const box = useRef<HTMLDivElement>(null);
	const played = useRef(false);
	const latest = useRef(value);
	latest.current = value;
	const [preview, setPreview] = useState(false);
	const declined = useRef(false);
	const taken = useRef(false);
	const soon = useRef(0);
	useEffect(() => {
		const stop = new AbortController();
		let timer = 0;
		const look = () => {
			api<View>("GET", VIEW, undefined, stop.signal)
				.then((v) => {
					setView(v);
					const sent = Math.max(0, ...Object.values(v.lights).map((l) => l.sent));
					const since = v.at - counted.current.at;
					if (since > 1) {
						setRate(Math.max(0, Math.round((sent - counted.current.sent) / since)));
						counted.current = { at: v.at, sent };
					}
					if (played.current && !v.testing) {
						played.current = false;
						if (document.fullscreenElement === box.current) void document.exitFullscreen();
					}
					timer = window.setTimeout(look, document.hidden || !v.on ? CALM : LIVE);
				})
				.catch(() => {
					if (!stop.signal.aborted) timer = window.setTimeout(look, CALM);
				});
		};
		look();
		return () => {
			stop.abort();
			clearTimeout(timer);
		};
	}, [round]);
	const placed = () => [...new Set((latest.current.parts ?? []).map((r) => r.light))];
	const show = async () => {
		const all = placed();
		if (!all.length) return setPreview(false);
		const errors = await run(
			...all.map((light) => ({ do: "lights.screen_paint", light, colors: zonesOf(latest.current.parts ?? [], light, ledsOf(light)).map(colorOf) }))
		).catch((e: Error) => all.map(() => e.message));
		if (errors.length === all.length) {
			setError(errors[0]);
			setPreview(false);
		} else setError("");
	};
	const showing = useRef(show);
	showing.current = show;
	const hide = (all: string[]) => void run(...all.map((light) => ({ do: "lights.screen_paint", light, colors: [] }))).catch(() => {});
	useEffect(() => {
		if (!preview) return;
		taken.current = false;
		const send = () => void showing.current();
		send();
		setRound((n) => n + 1);
		const beat = window.setInterval(send, KEEP);
		return () => {
			clearInterval(beat);
			clearTimeout(soon.current);
			soon.current = 0;
			if (!taken.current) hide(placed());
		};
	}, [preview]);
	// The test and following read the saved layout: what was just painted has to be there first.
	const take = (action: Record<string, unknown>) => {
		taken.current = true;
		setPreview(false);
		return api("PUT", SETTINGS, { config: { [f.key]: latest.current } }).then(
			() => go(action),
			(e: Error) => setError(e.message)
		);
	};
	const go = (action: Record<string, unknown>) =>
		run(action)
			.then((errors) => {
				if (errors.length) throw new Error(errors[0]);
				setError("");
			})
			.catch((e: Error) => {
				setError(e.message);
				if (document.fullscreenElement === box.current) void document.exitFullscreen();
			})
			.finally(() => setRound((n) => n + 1));
	const put = (next: Section[]) => set((latest.current = { ...latest.current, parts: next }));
	const paint = (light: string, zones: Zone[]) => {
		const now = latest.current.parts ?? [];
		const at = now.findIndex((s) => s.light === light);
		const others = now.filter((s) => s.light !== light);
		put([...others.slice(0, at), ...arrange(light, zones, now), ...others.slice(at)]);
		if (!preview) return declined.current || view?.testing ? undefined : setPreview(true);
		soon.current ||= window.setTimeout(() => {
			soon.current = 0;
			void show();
		}, SEND);
	};
	const move = (row: Section, patch: Partial<Section>) =>
		put((latest.current.parts ?? []).map((s) => (keyOf(s) === keyOf(row) ? settle({ ...s, ...patch, hand: true }, lone(s.light)) : s)));
	const play = () => {
		if (view?.testing) return void go({ do: "lights.screen_test", on: false });
		// The colors only make sense with the picture where the lights are: filling the screen.
		box.current?.requestFullscreen?.().catch(() => {});
		void take({ do: "lights.screen_test", on: true }).then(() => {
			played.current = true;
		});
	};
	const lights = [...new Set(parts.map((r) => r.light))];
	const nameOf = (id: string) => lamps.find((l) => l.value === id)?.label ?? (remote.loading ? "" : id);
	const ledsOf = (id: string) => Math.max(lamps.find((l) => l.value === id)?.leds ?? 1, ...parts.filter((r) => r.light === id).map((r) => r.last));
	const lone = (id: string) => ledsOf(id) === 1;
	const shown = parts.filter((r) => r.side !== "none");
	const picked = shown.find((r) => keyOf(r) === chosen) ?? shown.find((r) => r.light === chosen.slice(0, chosen.lastIndexOf("."))) ?? shown[0];
	// Shown before anything is painted, or it would push the LEDs away from under the pointer.
	const panel = picked ?? parts[0];
	const ready = shown.length > 0;
	const following = !!view?.following;
	return (
		<div class="field ambient" role="group" aria-label={f.label}>
			<span class="label">{f.label}</span>
			{f.help && <span class="hint">{f.help}</span>}
			<div class="ambient-box" ref={box}>
				<Stage rows={parts} lone={lone} name={nameOf} view={view} picked={picked} pick={(row) => setChosen(keyOf(row))} move={move} />
			</div>
			{panel && (
				<div class="ambient-picked" inert={!picked} role="group" aria-label={nameOf(panel.light)}>
					<strong>
						<i style={{ background: colorOf(sideOf(panel)) }} aria-hidden="true" />
						{nameOf(panel.light)}
						<span class="hint">{nameOfZone(sideOf(panel)) + (panel.last > panel.first ? ` ${panel.first}–${panel.last}` : "")}</span>
					</strong>
					{panel.side !== "all" && (
						<div class="ambient-far">
							<span>{t("editor.ambient_far")}</span>
							<Track
								label={t("editor.ambient_far")}
								value={Math.round((panel.far ?? 0) * 100)}
								min={0}
								max={100}
								step={5}
								onChange={(v) => move(panel, lone(panel.light) ? pushLamp(panel, v / 100) : { far: Math.round(v) / 100 })}
							/>
							<output>{`${Math.round((panel.far ?? 0) * 100)} %`}</output>
						</div>
					)}
					<Numbers row={panel} lone={lone(panel.light)} move={move} />
					<span class="hint">{t("editor.ambient_far_hint")}</span>
					{panel.own && (
						<button type="button" class="btn ghost" onClick={() => move(panel, { own: false })}>
							<Icon name="refresh" size={15} />
							{t("editor.ambient_zone_auto")}
						</button>
					)}
				</div>
			)}
			{lights.length > 0 && (
				<div class="ambient-brushes" role="radiogroup" aria-label={t("editor.ambient_side")}>
					{BRUSHES.map((b) => (
						<button type="button" key={b.zone} role="radio" aria-checked={brush === b.zone} class={brush === b.zone ? "on" : ""} onClick={() => setBrush(b.zone)}>
							<i style={{ background: b.color }} aria-hidden="true" />
							{nameOfZone(b.zone)}
						</button>
					))}
				</div>
			)}
			{lights.map((light) => {
				const leds = ledsOf(light);
				const zones = zonesOf(parts, light, leds);
				return (
					<div class="ambient-light" role="group" aria-label={nameOf(light)} key={light}>
						<header>
							<Icon name="lightbulb" size={18} />
							<strong>{nameOf(light)}</strong>
							<button
								type="button"
								class="mini danger"
								aria-label={t("editor.remove_name", { name: nameOf(light) })}
								title={t("editor.remove_name", { name: nameOf(light) })}
								onClick={() => {
									if (preview) hide([light]);
									put(parts.filter((r) => r.light !== light));
								}}>
								<Icon name="x" size={15} />
							</button>
						</header>
						<Tape
							name={nameOf(light)}
							zones={zones}
							brush={brush}
							paint={(z) => {
								const led = z.findIndex((side, i) => side !== zones[i]);
								paint(light, z);
								const now = latest.current.parts?.find((r) => r.light === light && r.first <= led + 1 && r.last > led);
								if (now) setChosen(keyOf(now));
							}}
						/>
						{leds > 1 && (
							<div class="ambient-runs">
								{parts
									.filter((r) => r.light === light && r.side !== "none" && r.side !== "all" && r.last > r.first)
									.map((r) => (
										<button type="button" class="btn ghost" key={r.first} title={t("editor.ambient_reverse")} onClick={() => move(r, { flip: !r.flip })}>
											<i style={{ background: colorOf(r.side as Side) }} aria-hidden="true" />
											{`${nameOfZone(r.side as Side)} ${r.first}–${r.last}`}
											<Icon name="refresh" size={13} />
											<span class="sr">{t("editor.ambient_reverse")}</span>
										</button>
									))}
							</div>
						)}
					</div>
				);
			})}
			<span class="hint">{t(lights.length ? "editor.ambient_paint_hint" : "editor.ambient_empty")}</span>
			<Select
				value=""
				adder
				search
				options={lamps.filter((l) => !lights.includes(l.value))}
				loading={remote.loading}
				note={remote.note}
				placeholder={remote.empty ?? t("editor.ambient_add_light")}
				onChange={(v) => {
					const lamp = lamps.find((l) => l.value === v);
					if (!lamp) return;
					// A lamp has a single place: it shows up at once, ready to be moved.
					const added = arrange(v, Array(lamp.leds).fill(lamp.leds === 1 ? "top" : ""));
					put([...parts, ...added]);
					setChosen(keyOf(added[0]));
				}}
			/>
			{remote.error && <span class="hint warn">{remote.error}</span>}
			<div class="ambient-acts">
				<button
					type="button"
					class="btn"
					disabled={!lights.length || view?.testing}
					onClick={() => {
						declined.current = preview;
						setPreview(!preview);
					}}>
					<Icon name={preview ? "stop" : "eye"} size={16} />
					{t(preview ? "editor.ambient_preview_off" : "editor.ambient_preview_on")}
				</button>
				<button type="button" class="btn" disabled={!ready && !view?.testing} onClick={play}>
					<Icon name={view?.testing ? "stop" : "play"} size={16} />
					{t(view?.testing ? "editor.ambient_stop_test" : "editor.ambient_test")}
				</button>
				<button
					type="button"
					class="btn"
					disabled={view?.testing || (!ready && !following)}
					onClick={() => void (following ? go : take)({ do: "lights.screen_follow", light: "all", mode: following ? "off" : "on" })}>
					<Icon name={following ? "stop" : "monitor"} size={16} />
					{t(following ? "editor.ambient_stop" : "editor.ambient_follow")}
				</button>
				{following && <span class="hint">{t("editor.ambient_sent", { n: rate })}</span>}
			</div>
			{(error || view?.error) && (
				<span class="hint warn" role="alert">
					{error || view?.error}
				</span>
			)}
			{view?.slow && (
				<span class="hint warn" role="status">
					{view.slow}
				</span>
			)}
			<div class="ambient-margins" role="group" aria-label={t("editor.ambient_margins")}>
				<span class="hint">{t("editor.ambient_margins")}</span>
				{EDGES.map((edge) => (
					<label key={edge}>
						{nameOfZone(edge)}
						<input
							type="number"
							min={0}
							max={2000}
							value={value.margins?.[edge] ?? 0}
							onChange={(e) => {
								const n = Math.min(2000, Math.max(0, Math.round(Number(e.currentTarget.value)) || 0));
								e.currentTarget.value = String(n);
								set((latest.current = { ...latest.current, margins: { ...latest.current.margins, [edge]: n } }));
							}}
						/>
					</label>
				))}
			</div>
		</div>
	);
}
