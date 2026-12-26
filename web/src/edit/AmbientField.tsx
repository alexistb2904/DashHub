import { useEffect, useRef, useState } from "preact/hooks";
import { t } from "../core/i18n";
import { Icon } from "../core/icons";
import { api, type Field } from "../core/store";
import { arrange, sameSections, type Section, type Side, type Zone, zonesOf } from "./ambient";
import { useRemote } from "./Fields";
import { type Option, Select } from "./ui";

type Margins = Partial<Record<"left" | "top" | "right" | "bottom", number>>;
type Around = { parts?: Section[]; margins?: Margins };
type Lamp = Option & { leds: number };
type View = { at: number; on: boolean; following: boolean; testing: boolean; step: string; error: string; slow: string; wide: number; high: number; pixels: string; lights: Record<string, { colors: string[]; sent: number }> };

const VIEW = "/p/lights/screen";
const SETTINGS = "/api/admin/plugin/lights";
const LIVE = 100;
const CALM = 2000;
const SEND = 90;
// The lights take their own look back 15 seconds after the last word from here, in case the page is closed.
const KEEP = 5000;
const LEAST = 0.03;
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

function Stage({ rows, lone, view, move }: { rows: Section[]; lone: (light: string) => boolean; view: View | null; move: (row: Section, patch: Partial<Section>) => void }) {
	const canvas = useRef<HTMLCanvasElement>(null);
	const stage = useRef<HTMLDivElement>(null);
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
	const order = [...new Set(rows.map((r) => r.light))];
	return (
		<div class="ambient-stage" ref={stage}>
			<canvas ref={canvas} width={view?.wide ?? 64} height={view?.high ?? 36} aria-hidden="true" />
			{view?.step && <p role="status">{t(`editor.ambient_step_${view.step}`)}</p>}
			{rows.flatMap((r) => {
				if (r.side === "none") return [];
				const side: Side = r.side;
				const live = view?.lights[r.light]?.colors;
				const { from = 0, to = 1 } = r;
				const leds = r.last - r.first + 1;
				const whole = side === "all" || lone(r.light);
				const place = { "--out": String(order.indexOf(r.light)) };
				const dots = Array.from({ length: whole ? 1 : leds }, (_, i) => {
					const along = whole ? 0.5 : from + ((r.flip ? leds - i - 0.5 : i + 0.5) / leds) * (to - from);
					return (
						<i
							key={`${r.light}.${r.first + i}`}
							aria-hidden="true"
							class={`ambient-led at-${side}${lone(r.light) ? " lamp" : ""}`}
							style={{ ...place, "--along": `${along * 100}%`, "--lit": live?.[r.first - 1 + i] ?? colorOf(side) }}
						/>
					);
				});
				if (whole || leds < 2) return dots;
				const upright = side === "left" || side === "right";
				const set = (key: "from" | "to", at: number) => {
					const v = Math.round((key === "from" ? Math.min(to - LEAST, Math.max(0, at)) : Math.max(from + LEAST, Math.min(1, at))) * 100) / 100;
					if (v !== r[key]) move(r, { [key]: v });
				};
				const grips = (["from", "to"] as const).map((key) => (
					<button
						type="button"
						key={`${r.light}.${r.first}.${key}`}
						class={`ambient-grip at-${side}`}
						style={{ ...place, "--along": `${(key === "from" ? from : to) * 100}%`, "--lit": colorOf(side) }}
						role="slider"
						aria-label={`${nameOfZone(side)}, ${t("editor.ambient_grip")}`}
						aria-orientation={upright ? "vertical" : "horizontal"}
						aria-valuemin={0}
						aria-valuemax={100}
						aria-valuenow={Math.round((key === "from" ? from : to) * 100)}
						title={t("editor.ambient_grip")}
						onPointerDown={(e) => e.currentTarget.setPointerCapture(e.pointerId)}
						onPointerMove={(e) => {
							const box = stage.current?.getBoundingClientRect();
							if (box && e.currentTarget.hasPointerCapture(e.pointerId)) set(key, upright ? (e.clientY - box.top) / box.height : (e.clientX - box.left) / box.width);
						}}
						onKeyDown={(e) => {
							const step = { ArrowUp: -0.01, ArrowLeft: -0.01, ArrowDown: 0.01, ArrowRight: 0.01 }[e.key];
							if (!step) return;
							e.preventDefault();
							set(key, (key === "from" ? from : to) + step);
						}}
					/>
				));
				return [...dots, ...grips];
			})}
		</div>
	);
}

export function AmbientField({ field: f, value, values, set }: { field: Field; value: Around; values: Record<string, any>; set: (v: Around) => void }) {
	const remote = useRemote(f, values);
	const lamps = remote.options as Lamp[];
	const parts = value.parts ?? [];
	const [view, setView] = useState<View | null>(null);
	const [error, setError] = useState("");
	const [brush, setBrush] = useState<Zone>("top");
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
		const errors = await run(...all.map((light) => ({ do: "lights.screen_paint", light, colors: zonesOf(latest.current.parts ?? [], light, ledsOf(light)).map(colorOf) }))).catch((e: Error) => all.map(() => e.message));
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
		return api("PUT", SETTINGS, { config: { [f.key]: latest.current } }).then(() => go(action), (e: Error) => setError(e.message));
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
	const move = (row: Section, patch: Partial<Section>) => put((latest.current.parts ?? []).map((s) => (s.light === row.light && sameSections(s, row) ? { ...s, ...patch, hand: true } : s)));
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
	const ready = parts.some((r) => r.side !== "none");
	const following = !!view?.following;
	return (
		<div class="field ambient" role="group" aria-label={f.label}>
			<span class="label">{f.label}</span>
			{f.help && <span class="hint">{f.help}</span>}
			<div class="ambient-box" ref={box}>
				<Stage rows={parts} lone={(id) => ledsOf(id) === 1} view={view} move={move} />
			</div>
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
						<Tape name={nameOf(light)} zones={zones} brush={brush} paint={(z) => paint(light, z)} />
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
					if (lamp) put([...parts, ...arrange(v, Array(lamp.leds).fill(""))]);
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
				<button type="button" class="btn" disabled={view?.testing || (!ready && !following)} onClick={() => void (following ? go : take)({ do: "lights.screen_follow", light: "all", mode: following ? "off" : "on" })}>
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
