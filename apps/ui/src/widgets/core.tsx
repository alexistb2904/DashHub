import type { ComponentChildren } from "preact";
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "preact/hooks";
import { ink, legible, textInk } from "../core/appearance";
import { hourMinute, lang, locale, t } from "../core/i18n";
import { Icon, ownIcon, ThemedImage } from "../core/icons";
import { lookOf, lookup, pathOf, render, resolve, test, testAll, withDefaults } from "../core/logic";
import { calm } from "../core/motion";
import { askConfirm, numpad } from "../core/numpad";
import { registerWidget, type WidgetProps } from "../core/registry";
import { actionMeta, aimedId, api, now as clockNow, controlMeta, everyPage, editing, guess, playSound, say, send, live as state, type Rule } from "../core/store";
import { plainColor } from "../core/theme";
import { useClock } from "../core/useClock";
import { inWords, wallTime, zoneOk, ZONES } from "./clocks";
import { cpuTemperatureSetup } from "./cpuTemperature";
import { keyLabels, LABEL_SIZES } from "./labels";
import { chosen, DEFAULT_METRICS, stats } from "./measures";
import { Meters } from "./Meters";
import { colorOf, stepColor, stepsOf } from "./paints";
import { ringPlan } from "./ringPlan";
import { useLatest } from "./useLatest";

const HOLD_MS = 600;
const DOUBLE_MS = 250;

export function ember(el: HTMLElement, e: PointerEvent) {
	const glow = el.querySelector<HTMLElement>(".ember");
	if (!glow || calm()) return;
	const r = el.getBoundingClientRect();
	const x = e.clientX - r.left,
		y = e.clientY - r.top;
	glow.animate(
		[
			{ clipPath: `circle(0px at ${x}px ${y}px)`, opacity: 1 },
			{ clipPath: `circle(${Math.hypot(r.width, r.height)}px at ${x}px ${y}px)`, opacity: 0 },
		],
		{ duration: 420, easing: "cubic-bezier(0.16, 1, 0.3, 1)" }
	);
}

function pop(el: HTMLElement, strong = false) {
	if (calm()) return;
	el.animate([{ transform: "scale(0.94)" }, { transform: `scale(${strong ? 1.07 : 1.035})`, offset: 0.5 }, { transform: "scale(1)" }], {
		duration: strong ? 460 : 340,
		easing: "cubic-bezier(0.22, 1, 0.36, 1)",
	});
}

type KeyProps = {
	active?: boolean;
	background?: string;
	style?: Record<string, string | undefined>;
	label: string;
	class?: string;
	holdMs?: number;
	onPress: () => void;
	onHold?: () => void;
	onOpenSlider?: () => void;
	onDouble?: () => void;
	children: ComponentChildren;
};

export function Key(props: KeyProps) {
	const start = useRef<{ x: number; y: number; held: boolean } | null>(null);
	const timer = useRef(0);
	const pending = useRef(0);
	const ring = useRef<HTMLSpanElement>(null);
	const sweep = useRef<Animation | null>(null);
	const holdMs = Math.min(Math.max(props.holdMs ?? HOLD_MS, 200), 5000);
	useEffect(() => () => clearTimeout(pending.current), []);
	const tap = () => {
		if (!props.onDouble) return props.onPress();
		if (pending.current) {
			clearTimeout(pending.current);
			pending.current = 0;
			return props.onDouble();
		}
		pending.current = window.setTimeout(() => {
			pending.current = 0;
			props.onPress();
		}, DOUBLE_MS);
	};
	const stop = (el: HTMLElement) => {
		clearTimeout(timer.current);
		sweep.current?.cancel();
		sweep.current = null;
		el.classList.remove("down");
		const s = start.current;
		start.current = null;
		return s;
	};
	return (
		<button
			class={`key${props.active ? " on" : ""} ${props.class ?? ""}`}
			style={{ ...ink(props.background, true), ...props.style }}
			aria-label={props.label}
			aria-pressed={props.active}
			aria-keyshortcuts={props.onOpenSlider ? "Shift+Enter" : undefined}
			onKeyDown={(e) => {
				if (!props.onOpenSlider || editing.value || e.key !== "Enter" || e.altKey || e.ctrlKey || e.metaKey) return;
				if (e.shiftKey || e.repeat) e.preventDefault();
				if (e.shiftKey && !e.repeat) props.onOpenSlider();
			}}
			onPointerDown={(e) => {
				if (editing.value) return;
				const el = e.currentTarget;
				start.current = { x: e.clientX, y: e.clientY, held: false };
				el.classList.add("down");
				ember(el, e);
				if (props.onHold) {
					sweep.current =
						ring.current?.animate(
							[
								{ transform: "scaleY(0)", opacity: 0 },
								{ opacity: 0, offset: Math.min(0.2, 100 / holdMs) },
								{ opacity: 1, offset: Math.min(0.35, 220 / holdMs) },
								{ transform: "scaleY(1)", opacity: 1 },
							],
							{ duration: holdMs, easing: "linear", fill: "forwards" }
						) ?? null;
					timer.current = window.setTimeout(() => {
						if (!start.current) return;
						start.current.held = true;
						sweep.current?.cancel();
						sweep.current = null;
						el.classList.remove("down");
						navigator.vibrate?.(18);
						if (!calm()) {
							ring.current?.animate(
								[
									{ transform: "none", opacity: 1, filter: "brightness(1.8)" },
									{ transform: "none", opacity: 0, filter: "brightness(1)" },
								],
								{ duration: 420, easing: "ease-out" }
							);
							pop(el, true);
						}
						props.onHold!();
					}, holdMs);
				}
			}}
			onPointerMove={(e) => {
				const s = start.current;
				if (s && Math.hypot(e.clientX - s.x, e.clientY - s.y) >= 12) stop(e.currentTarget);
			}}
			onPointerUp={(e) => {
				const s = stop(e.currentTarget);
				if (s && !s.held) {
					pop(e.currentTarget);
					tap();
				}
			}}
			onPointerCancel={(e) => stop(e.currentTarget)}
			onPointerLeave={(e) => stop(e.currentTarget)}
			onClick={(e) => {
				if (e.detail !== 0 || editing.value) return;
				pop(e.currentTarget);
				tap();
			}}>
			<span class="ember" />
			{props.onHold && <span class="hold" ref={ring} />}
			{props.children}
		</button>
	);
}

function Button({ w, data }: WidgetProps) {
	const s = data ?? state.value;
	const first = (w.actions ?? [])[0];
	const meta = first && (actionMeta.value.get(aimedId(first.do, w)!) ?? actionMeta.value.get(first.do));
	const args = withDefaults(meta?.fields, first ?? {});
	let active = meta?.active ? Boolean(lookup(s, meta.active, args)) : false;
	const on = active;
	let { icon } = w;
	let background: string | undefined;
	if (active && w.iconOn) icon = w.iconOn;
	const rules = (w.rules ?? []) as Rule[];
	const rule = w.cycle ? rules[(s.states?.[w.id] ?? 0) - 1] : rules.find((r) => (r.conds?.length ? testAll(s, r.conds, r.join) : r.path && test(s, r.path, r.op, r.value)));
	if (rule) {
		icon = rule.icon || icon;
		background = rule.color || undefined;
		if (typeof rule.active === "boolean") active = rule.active;
	}
	if (active && w.bgOn && !rule?.color) background = w.bgOn;
	// A conditional look of the tile goes over the button's own states.
	const dress: Record<string, any> = w.looks?.length ? lookOf({ looks: w.looks }, s) : {};
	if (dress.bg) background = dress.bg;
	const textColor = plainColor(dress.textColor || (active && w.textColorOn) || w.textColor);
	const iconColor = plainColor(dress.iconColor || (active && w.iconColorOn) || w.iconColor);
	const tint = { ...textInk(textColor), ...(textColor ? { "--on-accent": textColor } : {}), ...(iconColor ? { "--icon": iconColor } : {}) };
	const texts = keyLabels(w, rule).map((l) => ({ ...l, text: render(l.text, s) }));
	const shown = w.showLabel === false ? [] : texts.filter((l) => l.text);
	const size = ({ s: 22, m: 30, l: 44 } as Record<string, number>)[w.iconSize ?? "m"] ?? 30;
	const what =
		texts
			.map((l) => l.text)
			.filter(Boolean)
			.join(", ") || w.type;
	const run = async (gesture: string, confirm: unknown) => (confirm !== "tap" || (await askConfirm(what))) && send(`/api/press/${w.id}?gesture=${gesture}`, undefined, what);
	const [showSlider, setShowSlider] = useState(false);
	const control = w.holdSlider?.control;
	const sliderMeta = controlMeta.value.get(aimedId(control, w)!) ?? controlMeta.value.get(control);
	const slider = sliderMeta && !w.review;
	const hasHold = !!w.holdActions?.length;
	const onHold =
		slider || hasHold
			? async () => {
					if ((!hasHold || (await run("hold", w.holdConfirm))) && slider) setShowSlider(true);
				}
			: undefined;
	const own = ownIcon(icon);
	const button = (
		<Key
			class="tile-key"
			active={active}
			background={background}
			style={tint}
			label={what}
			holdMs={(Number(w.holdTime) || HOLD_MS / 1000) * 1000}
			onPress={() => {
				const confirm = rule?.confirm ?? w.confirm ?? "none";
				const done = run("tap", confirm);
				if (meta?.active && meta.guess !== false && !w.cycle && confirm === "none") guess(pathOf(meta.active, args), meta.select || !on, done);
			}}
			onHold={onHold}
			onOpenSlider={slider ? () => setShowSlider(true) : undefined}
			onDouble={w.doubleActions?.length ? () => void run("double", w.doubleConfirm) : undefined}>
			{icon &&
				(w.iconSize === "fill" && own?.themed ? (
					<ThemedImage url={own.url} class="key-fill" cover={w.iconFit !== "contain"} />
				) : w.iconSize === "fill" && own ? (
					<img class="key-fill" style={w.iconFit === "contain" ? { objectFit: "contain" } : undefined} src={own.url} alt="" />
				) : (
					<Icon name={icon} size={size} />
				))}
			{shown.map((l, i) => {
				const at = l.pos && l.pos !== "auto" ? ` at at-${l.pos}` : "";
				return (
					<span key={i} class={`key-label${at}`} style={{ "--ls": LABEL_SIZES[l.size ?? "m"] ?? 1, color: legible(l.color, background ?? (active ? "#6b1a22" : w.bg)) }}>
						{l.text}
					</span>
				);
			})}
		</Key>
	);
	return (
		<>
			{button}
			{showSlider && slider && (
				<HoldSlider
					w={{
						...w.holdSlider,
						id: w.id,
						machine: w.machine,
						direction: w.holdSlider.direction === "v" ? "v" : "h",
						swipePages: false,
						label: sliderMeta.label,
						icon: sliderMeta.icon || "sliders",
					}}
					data={s}
					close={() => setShowSlider(false)}
				/>
			)}
		</>
	);
}

function HoldSlider({ w, data, close }: WidgetProps & { close: () => void }) {
	const dialog = useRef<HTMLDialogElement>(null);
	useLayoutEffect(() => dialog.current?.showModal(), []);
	return (
		<dialog
			class={`hold-slider ${w.direction}`}
			ref={dialog}
			data-noswipe
			aria-label={w.label}
			onClose={close}
			onClick={(e) => {
				if (e.target === e.currentTarget) e.currentTarget.close();
			}}>
			<div class="hold-slider-track">
				<Slider w={w} data={data} popup />
			</div>
			<form method="dialog">
				<button type="submit" aria-label={t("hub.close")}>
					<Icon name="x" size={20} />
				</button>
			</form>
		</dialog>
	);
}

type Mate = Record<string, any>;
const sliderOf = (x: Mate): Mate => (x.type === "slider" ? x : x.type === "button" && x.holdSlider?.control ? x.holdSlider : {});

// The apps a slider set to "others" leaves alone: those the other sliders of its page set with the same control on the same
// machine. Same rule as deck.with_others on the PC.
function othersSkip(wid: string): string[] {
	for (const page of everyPage()) {
		const mates: Mate[] = (page.widgets ?? []).flatMap((x: Mate) => (x.type === "stack" && Array.isArray(x.children) ? [x, ...x.children] : [x]));
		const me = mates.find((x) => x.id === wid);
		if (!me) continue;
		const aim = (x: Mate) => `${sliderOf(x).control}|${x.machine || page.machine || ""}`;
		return mates
			.filter((x) => x !== me && aim(x) === aim(me))
			.flatMap((x) => {
				const s = sliderOf(x);
				return (s.target || "app") === "app" ? [s.app] : s.target === "group" && Array.isArray(s.apps) ? s.apps : [];
			})
			.filter((a): a is string => typeof a === "string");
	}
	return [];
}

// A knob turns with a finger that goes up or down, as in music software: this many pixels take it from one end to the other.
const KNOB_TRAVEL = 180;
// Three quarters of a circle of radius 42, open at the bottom.
const KNOB_ARC = "M-29.7 29.7A42 42 0 1 1 29.7 29.7";

function Slider({ w, data, popup }: WidgetProps & { popup?: boolean }) {
	const meta = controlMeta.value.get(aimedId(w.control, w)!) ?? controlMeta.value.get(w.control);
	const s = data ?? state.value;
	const brightness = w.control === "brightness.level";
	const display = w.display || "all";
	const params = withDefaults(meta?.fields, w);
	// A group or the other apps: the slider shows the loudest of them, and moving it moves them all by the same step.
	const many = !!meta?.pool && !!meta.value && (params.target === "group" || params.target === "others");
	const of = (template: string | undefined, app: string) => (template ? lookup(s, template, { ...params, app }) : undefined);
	const skip = many && params.target === "others" ? othersSkip(w.id) : [];
	const members: string[] = !many
		? []
		: params.target === "group"
			? Array.isArray(params.apps)
				? params.apps
				: []
			: ((lookup(s, meta!.pool!, params) as string[] | undefined) ?? []).filter((a) => !skip.includes(a));
	const levels = members.map((m) => of(meta?.value, m)).filter((v): v is number => typeof v === "number");
	const level = brightness ? s.brightness?.levels?.[display] : many ? (levels.length ? Math.max(...levels) : null) : meta?.value ? lookup(s, meta.value, params) : 0;
	const sent = useRef<number | null>(null);
	// A level the source cannot read keeps the last one set here: shown as 0, the next drag would start from 0.
	const remote = level == null ? (sent.current ?? 0) : Number(level);
	const muted = many
		? levels.length > 0 && members.every((m) => typeof of(meta?.value, m) !== "number" || Boolean(of(meta?.muted, m)))
		: meta?.muted
			? Boolean(lookup(s, meta.muted, params))
			: false;
	const [local, setLocal] = useState<number | null>(null);
	const drag = useRef<{ from: number; value: number; moved: boolean; x: number; y: number } | null>(null);
	const hold = useRef(0);
	const knob = w.design === "knob";
	const vertical = knob || w.direction === "v" || (w.direction !== "h" && w.h >= w.w);
	const swipes = vertical && w.swipePages !== false;
	const value = local ?? remote;

	const push = useLatest((v) =>
		api("POST", `/api/control/${w.id}${popup ? "?hold=1" : ""}`, { value: v }).catch((e) => {
			say(e.message);
			setLocal(null);
		})
	);
	const set = (v: number, final: boolean) => {
		const next = v < 0.01 ? 0 : v > 0.99 ? 1 : v;
		sent.current = next;
		setLocal(next);
		push(next);
		clearTimeout(hold.current);
		if (final) hold.current = window.setTimeout(() => setLocal(null), 6000);
	};
	useEffect(() => {
		if (local !== null && !drag.current && Math.abs(remote - local) < 0.02) setLocal(null);
	}, [remote, local]);
	useEffect(() => () => clearTimeout(hold.current), []);
	if (brightness && level == null) {
		const reason = s.brightness?.displays?.find((item: { id: string }) => item.id === display)?.reason ?? s.brightness?.displays?.[0]?.reason;
		return <Empty icon="sun" title={w.label || meta?.label || ""} hint={reason || s.brightness?.unavailable} />;
	}

	const at = (e: PointerEvent) => (vertical ? -e.clientY : e.clientX);
	const design = w.design || "fill";
	const length = (el: HTMLElement) => {
		if (knob) return KNOB_TRAVEL;
		const rail = el.querySelector<HTMLElement>(".slider-rail");
		if (rail) return Math.max(40, vertical ? rail.clientHeight : rail.clientWidth);
		return Math.max(40, (vertical ? el.clientHeight : el.clientWidth) - 24);
	};
	const pct = t("hub.n", { n: Math.round(value * 100) });

	return (
		<div
			class={`slider ${knob ? "" : vertical ? "v" : "h"}${design === "fill" ? "" : ` rail d-${design}`}${muted ? " muted" : ""}`}
			style={{ "--v": `${value * 100}%` }}
			data-noswipe={!swipes || undefined}
			role="slider"
			tabIndex={0}
			aria-label={w.label}
			aria-orientation={vertical ? "vertical" : "horizontal"}
			aria-valuemin={0}
			aria-valuemax={100}
			aria-valuenow={Math.round(value * 100)}
			onPointerDown={(e) => {
				if (editing.value || (e.target as HTMLElement).closest(".slider-tap")) return;
				e.currentTarget.setPointerCapture(e.pointerId);
				drag.current = { from: at(e), value, moved: false, x: e.clientX, y: e.clientY };
			}}
			onPointerMove={(e) => {
				const d = drag.current;
				if (!d) return;
				if (!d.moved) {
					const dx = Math.abs(e.clientX - d.x);
					if (swipes && dx > 3 && dx > Math.abs(e.clientY - d.y)) {
						drag.current = null;
						return;
					}
					if (Math.abs(at(e) - d.from) <= 3) return;
				}
				// Once the slider owns the drag, the page under it must not start swiping.
				if (swipes) e.stopPropagation();
				d.moved = true;
				const raw = d.value + (at(e) - d.from) / length(e.currentTarget);
				if (raw < 0 || raw > 1) Object.assign(d, { from: at(e), value: Math.min(1, Math.max(0, raw)) });
				set(raw, false);
			}}
			onPointerUp={(e) => {
				const d = drag.current;
				drag.current = null;
				if (d?.moved) set(d.value + (at(e) - d.from) / length(e.currentTarget), true);
			}}
			onPointerCancel={() => {
				if (drag.current?.moved) hold.current = window.setTimeout(() => setLocal(null), 6000);
				drag.current = null;
			}}
			onKeyDown={(e) => {
				const step = { ArrowUp: 0.05, ArrowRight: 0.05, ArrowDown: -0.05, ArrowLeft: -0.05 }[e.key];
				if (e.target !== e.currentTarget || editing.value) return;
				const next = e.key === "Home" ? 0 : e.key === "End" ? 1 : step && value + step;
				if (next === undefined) return;
				e.preventDefault();
				set(next, true);
			}}>
			{design === "fill" ? (
				<div class="slider-fill" style={vertical ? { height: `${value * 100}%` } : { width: `${value * 100}%` }} />
			) : knob ? (
				<svg class="slider-dial" viewBox="-50 -50 100 100" aria-hidden="true">
					<path class="slider-dial-track" d={KNOB_ARC} />
					{value > 0 && <path class="slider-dial-fill" d={KNOB_ARC} pathLength={100} stroke-dasharray={`${value * 100} 200`} />}
					<circle r="31" />
					<line y1="-28" y2={w.showValue !== false || muted ? -24 : -14} transform={`rotate(${value * 270 - 135})`} />
				</svg>
			) : (
				<div class="slider-rail">
					<i class="slider-rail-fill" />
					<i class="slider-knob" />
				</div>
			)}
			{design === "glass" && (
				<span class="slider-ico" aria-hidden="true">
					<Icon name={w.icon || "volume"} size={22} />
				</span>
			)}
			<button
				class="slider-tap"
				aria-label={t(muted ? "hub.unmute_name" : "hub.mute_name", { name: w.label ?? "" })}
				aria-pressed={muted}
				disabled={popup || !meta?.tap || many}
				onClick={() => {
					if (editing.value) return;
					const done = send(`/api/tap/${w.id}`);
					if (meta?.muted) guess(pathOf(meta.muted, params), !muted, done);
				}}>
				<Icon name={muted ? "volume-off" : w.icon || "volume"} size={24} />
			</button>
			{w.label && (
				<span class="slider-label" data-fit="0.8">
					{w.label}
				</span>
			)}
			{(w.showValue !== false || muted) && (
				<span class="slider-pct" data-fit>
					{muted ? t("hub.muted") : pct}
				</span>
			)}
		</div>
	);
}

const cityOf = (zone: string) => t(ZONES.find(([z]) => z === zone)?.[1] ?? zone.split("/").pop()!.replace(/_/g, " "));

function Clock({ w }: WidgetProps) {
	const design = w.design || "digital";
	const now = useClock(true, w.seconds && ["digital", "analog", "binary"].includes(design) ? 1000 : 5000);
	const zone = zoneOk(w.zone);
	const wall = wallTime(now, zone);
	const hour12 = w.hours ? w.hours === "12" : undefined;
	const h12 = hour12 ?? new Intl.DateTimeFormat(locale(), { hour: "numeric" }).resolvedOptions().hour12;
	const time = now.toLocaleTimeString(locale(), { timeZone: zone, hour: "2-digit", minute: "2-digit", second: w.seconds ? "2-digit" : undefined, hour12 });
	const date = (long: boolean) => now.toLocaleDateString(locale(), { timeZone: zone, weekday: long ? "long" : "short", day: "numeric", month: long ? "long" : "short" });
	const place = w.label || (zone ? cityOf(zone) : "");
	const foot = (place || w.date !== false) && (
		<span class="clock-date">
			{place && <b>{place}</b>}
			{w.date !== false && (
				<span>
					<span class="long">{date(true)}</span>
					<span class="short">{date(false)}</span>
				</span>
			)}
		</span>
	);

	if (design === "analog") {
		return (
			<div class="clock analog">
				<svg class="dial" viewBox="-50 -50 100 100" role="img" aria-label={time}>
					<circle class="dial-face" r="48" />
					{Array.from({ length: 12 }, (_, i) => (
						<line key={i} class={i % 3 ? "tick" : "tick major"} y1={-43} y2={i % 3 ? -39 : -35} transform={`rotate(${i * 30})`} />
					))}
					<line class="hand hour" y1="5" y2="-23" transform={`rotate(${(wall.h % 12) * 30 + wall.m / 2})`} />
					<line class="hand minute" y1="7" y2="-36" transform={`rotate(${wall.m * 6 + wall.s / 10})`} />
					{w.seconds && <line class="hand second" y1="9" y2="-40" transform={`rotate(${wall.s * 6})`} />}
					<circle class="pin" r="2.6" />
				</svg>
				{foot}
			</div>
		);
	}
	if (design === "hour") {
		const hour = now.toLocaleTimeString(locale(), { timeZone: zone, hour: "numeric", hour12 });
		return (
			<div class="clock hour">
				<span class="clock-time" aria-label={time} data-fit>
					<span aria-hidden="true">{hour}</span>
				</span>
				<span class="clock-bar" aria-hidden="true">
					<i style={{ width: `${(wall.m / 60) * 100}%` }} />
				</span>
				{foot}
			</div>
		);
	}
	if (design === "words") {
		const [lead, said] = inWords(wall.h, wall.m, lang.value);
		return (
			<div class="clock words">
				<span class="clock-lead">{lead}</span>
				<span class="clock-words" data-fit>
					{said}
				</span>
				{foot}
			</div>
		);
	}
	if (design === "binary") {
		const digits = [two(h12 ? wall.h % 12 || 12 : wall.h), two(wall.m), ...(w.seconds ? [two(wall.s)] : [])].join("");
		return (
			<div class="clock binary">
				<span class="bits" role="img" aria-label={time}>
					{[...digits].map((d, i) => (
						<span key={i} class="bit-col">
							{[8, 4, 2, 1].map((b) => (
								<i key={b} class={Number(d) & b ? "on" : undefined} />
							))}
							<small>{d}</small>
						</span>
					))}
				</span>
				{foot}
			</div>
		);
	}
	const parts = time.split(":");
	return (
		<div class={`clock${w.seconds ? " secs" : ""}`}>
			<span class="clock-time" aria-label={time} data-fit>
				{parts.map((part, i) => (
					<span key={i} class="clock-part" aria-hidden="true">
						{i > 0 && <i>:</i>}
						{part}
					</span>
				))}
			</span>
			{foot}
		</div>
	);
}

function WorldClock({ w }: WidgetProps) {
	const now = useClock(true, 5000);
	const here = wallTime(now);
	const zones = (Array.isArray(w.zones) ? w.zones : []).map(zoneOk).filter((z): z is string => Boolean(z));
	if (!zones.length) return <Empty icon="globe" title={t("hub.no_city_yet")} hint={t("hub.pick_cities_in_the_settings")} />;
	return (
		<div class="world" style={{ "--n": zones.length }}>
			{zones.map((zone) => {
				const at = wallTime(now, zone);
				const days = Math.floor(at.minutes / 1440) - Math.floor(here.minutes / 1440);
				const gap = at.minutes - here.minutes;
				const shift = gap ? `${gap > 0 ? "+" : "-"}${Math.floor(Math.abs(gap) / 60)}${Math.abs(gap) % 60 ? `:${two(Math.abs(gap) % 60)}` : ""}\u00a0h` : "";
				const night = at.h < 7 || at.h >= 20;
				return (
					<div key={zone} class={`world-row${night ? " night" : ""}`}>
						<Icon name={night ? "moon" : "sun"} size={18} />
						<span class="world-city" data-fit="0.75">
							{cityOf(zone)}
							<small>{[days ? t(days > 0 ? "hub.tomorrow" : "hub.yesterday") : "", shift].filter(Boolean).join(", ")}</small>
						</span>
						<span class="world-time" data-fit>
							{now.toLocaleTimeString(locale(), { timeZone: zone, hour: "2-digit", minute: "2-digit", hour12: w.hours ? w.hours === "12" : undefined })}
						</span>
					</div>
				);
			})}
		</div>
	);
}

const two = (n: number) => String(Math.floor(n)).padStart(2, "0");
const span = (s: number) => (s >= 3600 ? `${Math.floor(s / 3600)}:${two((s % 3600) / 60)}:${two(s % 60)}` : `${two(s / 60)}:${two(s % 60)}`);

type Run = { before: number; since: number | null; ends?: number; set?: number[]; was?: string };
const ms = () => clockNow() * 1000;
const rings = new Map<string, number>();
const elapsedOf = (c: Run, at: number) => c.before + (c.since === null ? 0 : Math.max(0, at - c.since) / 1000);

// Kept outside the component so a sound still rings while the widget's page is not shown.
function ring(id: string, ms: number | null, then: () => void = () => {}) {
	clearTimeout(rings.get(id));
	rings.delete(id);
	if (ms !== null)
		rings.set(
			id,
			window.setTimeout(() => {
				rings.delete(id);
				then();
			}, ms)
		);
}

function useRun(w: WidgetProps["w"], was: string) {
	const saved: Run | undefined = state.value.timer?.[w.id];
	const [mine, setMine] = useState<Run | null>(null);
	useEffect(() => setMine(null), [saved]);
	const clock = mine ?? saved ?? { since: null, before: 0 };
	const [now, setNow] = useState(ms);
	const keep = (next: Run) => {
		setMine(next);
		setNow(ms());
		void send(`/api/do/${w.id}`, { do: "timer.set", widget: w.id, run: next });
		return next;
	};
	return { clock, now, setNow, keep, set: clock.was === was ? clock.set : undefined };
}

const askMinutes = (label: string, value: number) => numpad({ value, label, unit: "min", min: 1, max: 999 });

function Digits({ time }: { time: string }) {
	return (
		<>
			{time.split(":").map((part, i) => (
				<span key={i}>
					{i > 0 && <span class="timer-colon">:</span>}
					{part}
				</span>
			))}
		</>
	);
}

function Timer({ w }: WidgetProps) {
	const down = w.mode !== "up";
	const { clock, now, setNow, keep, set } = useRun(w, String(w.minutes));
	const total = Math.max(1, Number(set?.[0] ?? w.minutes) || 5) * 60;
	const run = clock.since !== null;
	const elapsed = elapsedOf(clock, now);
	const over = down && elapsed >= total;
	useEffect(() => {
		if (!run || over) return;
		const id = setInterval(() => setNow(ms()), 250);
		return () => clearInterval(id);
	}, [run, over]);
	const shown = down ? Math.max(0, total - elapsed) : elapsed;
	const name = w.label || (down ? t("hub.timer") : t("hub.stopwatch"));
	const time = over ? t("hub.done") : span(shown);
	const start = (next: Run, seconds = total) => {
		if (next.before === 0) playSound(w.startSound);
		keep({ ...next, ends: down && next.since !== null ? next.since + (seconds - next.before) * 1000 : undefined });
	};
	const reset = () => keep({ before: 0, since: null, set: clock.set, was: clock.was });
	const toggle = () => {
		if (over) return reset();
		const at = ms();
		const next = { ...clock, before: elapsedOf(clock, at), since: run ? null : at };
		if (run) keep({ ...next, ends: undefined });
		else start(next);
	};
	const hold = async () => {
		if (!down) return reset();
		const minutes = await askMinutes(name, total / 60);
		if (minutes !== null) start({ before: 0, since: ms(), set: [minutes], was: String(w.minutes) }, minutes * 60);
	};
	return (
		<Key active={over} label={`${t(run && !over ? "hub.name_running" : "hub.name_stopped", { name })} · ${time}`} class="timer" onPress={toggle} onHold={hold}>
			<span class="value-head">
				<Icon name={over ? "check" : run ? "pause" : "play"} size={16} />
				<span>{name}</span>
			</span>
			<span class="timer-time" data-fit>
				{over ? time : <Digits time={time} />}
			</span>
		</Key>
	);
}

function Until({ w }: WidgetProps) {
	const [now, setNow] = useState(ms);
	const until = Number(w.until) || 0;
	const left = Math.max(0, (until - now) / 1000);
	const days = Math.floor(left / 86400);
	useEffect(() => {
		if (!left) return;
		const id = setInterval(() => setNow(ms()), days ? 20000 : 250);
		return () => clearInterval(id);
	}, [left > 0, days > 0]);
	const name = w.label || t("hub.countdown");
	const over = until > 0 && !left;
	const time = over ? t("hub.done") : days ? t("hub.n_days_short", { n: days }) : span(left);
	const rest = days ? t("hub.n_h_m", { h: Math.floor((left % 86400) / 3600), m: Math.floor((left % 3600) / 60) }) : "";
	if (!until) return <Empty icon="calendar" title={name} hint={t("hub.pick_a_date_in_the_settings")} />;
	return (
		<div class={`key timer${over ? " on" : ""}`} role="timer" aria-label={`${name} · ${[time, rest].filter(Boolean).join(" ")}`}>
			<span class="value-head">
				<Icon name={over ? "check" : "calendar"} size={16} />
				<span>{name}</span>
			</span>
			<span class="timer-time" data-fit>
				{over || days ? time : <Digits time={time} />}
			</span>
			{rest && <span class="timer-rest">{rest}</span>}
		</div>
	);
}

const TimerWidget = (props: WidgetProps) => (props.w.mode === "date" ? <Until {...props} /> : <Timer {...props} />);

type Phase = { kind: "work" | "break" | "long"; seconds: number; round: number };

export function pomodoroPlan(work: number, rest: number, long: number, rounds: number): Phase[] {
	const plan: Phase[] = [];
	for (let round = 1; round <= rounds; round++) {
		plan.push({ kind: "work", seconds: work * 60, round });
		plan.push({ kind: round < rounds ? "break" : "long", seconds: (round < rounds ? rest : long) * 60, round });
	}
	return plan.filter((p) => p.seconds > 0);
}

export function pomodoroAt(plan: Phase[], elapsed: number) {
	let t = elapsed % plan.reduce((sum, p) => sum + p.seconds, 0);
	for (const phase of plan) {
		if (t < phase.seconds) return { phase, left: phase.seconds - t };
		t -= phase.seconds;
	}
	return { phase: plan[0], left: plan[0].seconds };
}

const minutes = (v: unknown, fallback: number, least = 1) => Math.max(least, Number(v ?? fallback) || (least ? fallback : 0));

function Pomodoro({ w }: WidgetProps) {
	const was = `${w.work}/${w.rest}`;
	const { clock, now, setNow, keep, set } = useRun(w, was);
	const planOf = (c: Run) => {
		const own = c.was === was ? c.set : undefined;
		return pomodoroPlan(own?.[0] ?? minutes(w.work, 25), own?.[1] ?? minutes(w.rest, 5, 0), minutes(w.long, 15, 0), Math.min(12, Math.round(minutes(w.rounds, 4))));
	};
	const plan = planOf(clock);
	const run = clock.since !== null;
	const { phase, left } = pomodoroAt(plan, elapsedOf(clock, now));
	useEffect(() => {
		if (!run) return;
		const id = setInterval(() => setNow(ms()), 250);
		return () => clearInterval(id);
	}, [run]);
	const chime = (c: Run) =>
		ring(w.id, c.since === null ? null : pomodoroAt(planOf(c), elapsedOf(c, ms())).left * 1000 + 30, () => {
			playSound(w.sound);
			chime(c);
		});
	useEffect(() => chime(clock), [clock.since, clock.before, String(clock.set), w.sound]);
	const toggle = () => {
		const at = ms();
		keep({ ...clock, before: elapsedOf(clock, at), since: run ? null : at });
	};
	const hold = async () => {
		const work = await askMinutes(t("hub.focus_time"), plan.find((p) => p.kind === "work")!.seconds / 60);
		if (work === null) return;
		const rest = await numpad({ value: set?.[1] ?? minutes(w.rest, 5, 0), label: t("hub.break_time"), unit: "min", min: 0, max: 999 });
		if (rest !== null) keep({ before: 0, since: ms(), set: [work, rest], was });
	};
	const what =
		phase.kind === "work"
			? t("hub.focus_round", { n: phase.round, of: plan.filter((p) => p.kind === "work").length })
			: t(phase.kind === "long" ? "hub.long_break" : "hub.short_break");
	const time = span(left);
	return (
		<Key
			active={run && phase.kind !== "work"}
			label={`${t(run ? "hub.name_running" : "hub.name_stopped", { name: t("hub.pomodoro") })} · ${what} · ${time}`}
			class="timer"
			onPress={toggle}
			onHold={hold}>
			<span class="value-head">
				<Icon name={run ? "pause" : "play"} size={16} />
				<span>{what}</span>
			</span>
			<span class="timer-time" data-fit>
				<Digits time={time} />
			</span>
		</Key>
	);
}

function Value({ w, data }: WidgetProps) {
	const text = render(w.text ?? "", data ?? state.value) || "…";
	return (
		<div class="value">
			<ValueHead icon={w.icon}>{w.label}</ValueHead>
			<span class="value-text" data-fit={w.fit === false ? undefined : ""}>
				{text}
			</span>
		</div>
	);
}

export function ValueHead({ icon, children }: { icon?: string; children: ComponentChildren }) {
	return (
		<span class="value-head">
			{icon && <Icon name={icon} size={18} />}
			<span>{children}</span>
		</span>
	);
}

export function ChartHead({ icon, label, value }: { icon?: string; label?: string; value?: string }) {
	return (
		<span class="chart-head">
			<ValueHead icon={icon}>{label}</ValueHead>
			{value && <span class="chart-now">{value}</span>}
		</span>
	);
}

type BarProps = { label: string; text: string; short?: string; ratio: number; alert?: number; color?: string };

export function Bar({ label, text, short, ratio, alert = 0.85, color }: BarProps) {
	const r = Math.min(1, Math.max(0, ratio || 0));
	return (
		<div class={`bar${r >= alert ? " high" : ""}${color ? " own" : ""}`} style={color && { "--c": color }}>
			<span class="bar-label">{label}</span>
			<span class={`bar-text${short ? " has-short" : ""}`}>
				<span class="long">{text}</span>
				{short && <span class="short">{short}</span>}
			</span>
			<span class="bar-track">
				<span class="bar-fill" style={{ transform: `translateX(${r * 100 - 100}%)` }} />
			</span>
		</div>
	);
}

const GAUGES = new Set(["dial", "blocks", "tank"]);
const DIAL = "M16.08 71.2A40 40 0 1 1 83.92 71.2";
const DIAL_ZONES = "M10.14 74.9A47 47 0 1 1 89.86 74.9";
const BLOCKS = 20;

function Gauge({ w, data }: WidgetProps) {
	const readings = data ?? state.value;
	const value = resolve(readings, w.path ?? "");
	const raw = Number(value ?? 0);
	const max = Number(w.max) || 100;
	const unavailable = w.unit === "°C" && (value == null || !Number.isFinite(raw));
	const cpuTemp = w.path === "system.cpu_temp" || w.path === "hwinfo.cpu_temp";
	const missingCpuTemp = cpuTemp && (value == null || !Number.isFinite(raw));
	const setup = missingCpuTemp ? cpuTemperatureSetup(w, readings.system?.platform) : undefined;
	if (setup) {
		return (
			<div class="cpu-temperature-empty" title={setup.hint}>
				<span class="cpu-temperature-name">{w.label || w.path}</span>
				<span class="cpu-temperature-status">
					<Icon name="alert" size={14} />
					<strong>{t("hub.cpu_temperature_unavailable")}</strong>
				</span>
				<span class="cpu-temperature-sources">{setup.sources.join(" · ")}</span>
			</div>
		);
	}
	const off = unavailable || missingCpuTemp;
	const min = Number(w.min) || 0;
	const share = (v: number) => (v - min) / (max - min || 1);
	const ratio = off ? 0 : Math.min(1, Math.max(0, share(raw)));
	const text = missingCpuTemp ? t("hub.cpu_temperature_unavailable") : unavailable ? "—" : `${Math.round(raw * 10) / 10} ${w.unit ?? ""}`.trim();
	const alert = (Number(w.alert) || 85) / 100;
	const color = off ? undefined : (stepColor(w.steps, raw) ?? (w.accent ? "var(--accent-hi)" : undefined));
	const label = w.label || w.path;
	if (!GAUGES.has(w.design)) {
		return (
			<div class="bars">
				<Bar label={label} text={text} ratio={ratio} alert={alert} color={color} />
			</div>
		);
	}
	const zones = stepsOf(w.steps)
		.map((s) => ({ ...s, at: Math.max(0, share(s.value) * 100) }))
		.filter((s) => s.at < 100);
	return (
		<div class={`gauge is-${w.design}${ratio >= alert ? " high" : ""}${color ? " own" : ""}`} style={color && { "--c": color }} role="img" aria-label={`${label}: ${text}`}>
			{w.design === "dial" ? (
				<span class="gauge-dial" aria-hidden="true">
					<svg viewBox="0 0 100 80">
						<path d={DIAL} pathLength="100" />
						{ratio > 0 && <path class="gauge-fill" d={DIAL} pathLength="100" stroke-dasharray={`${ratio * 100} 200`} />}
						{zones.map((s, i) => (
							<path
								key={s.value}
								class="gauge-zone"
								d={DIAL_ZONES}
								pathLength="100"
								style={{ stroke: s.color }}
								stroke-dasharray={`${(zones[i + 1]?.at ?? 100) - s.at} 200`}
								stroke-dashoffset={-s.at}
							/>
						))}
					</svg>
					<span class="gauge-value" data-fit>
						{text}
					</span>
				</span>
			) : (
				<>
					<span class="gauge-value" data-fit aria-hidden="true">
						{text}
					</span>
					<span class="gauge-track" aria-hidden="true">
						{w.design === "blocks" ? (
							Array.from({ length: BLOCKS }, (_, i) => {
								const at = (i + 0.5) / BLOCKS,
									own = stepColor(w.steps, min + at * (max - min));
								return <i key={i} class={at <= ratio ? "on" : ""} style={own && { "--c": own }} />;
							})
						) : (
							<i class="gauge-level" style={{ height: `${ratio * 100}%` }} />
						)}
					</span>
				</>
			)}
			<span class="gauge-name" aria-hidden="true">
				{label}
			</span>
		</div>
	);
}

function Text({ w, data }: WidgetProps) {
	return (
		<div class={`note note-${w.size ?? "m"} note-${w.align ?? "left"}`} data-fit={w.size === "s" ? undefined : ""}>
			{render(w.text ?? "", data ?? state.value)}
		</div>
	);
}

function Web({ w }: WidgetProps) {
	const url = render(w.url ?? "", state.value).trim();
	const [round, setRound] = useState(0);
	useEffect(() => {
		const every = Number(w.reload) * 60_000;
		if (!every) return;
		const id = window.setInterval(() => setRound((n) => n + 1), Math.max(every, 60_000));
		return () => clearInterval(id);
	}, [w.reload]);
	if (!/^https?:\/\/\S+$/i.test(url)) return <Empty icon="globe" title={t("hub.no_web_page")} hint={t("hub.add_an_address_in_the_editor")} />;
	const zoom = Math.min(Math.max(Number(w.zoom) || 100, 25), 300) / 100;
	return (
		<div class="web">
			<iframe
				key={round}
				src={url}
				title={w.label || url}
				loading="lazy"
				referrerpolicy="no-referrer"
				sandbox="allow-scripts allow-same-origin allow-forms allow-popups"
				style={{
					width: `${100 / zoom}%`,
					height: `${100 / zoom}%`,
					transform: `scale(${zoom})`,
					pointerEvents: editing.value || w.interactive === false ? "none" : undefined,
				}}
			/>
		</div>
	);
}

function SystemStats({ w, data }: WidgetProps) {
	const all = stats(data ?? state.value);
	const keys: string[] = w.metrics?.length ? w.metrics : ["cpu", "ram", "vram"];
	return (
		<div class="bars">
			{keys.map((k, i) => {
				const m = all.find((x) => x.key === k);
				return m && <Bar key={k} label={m.name} text={m.text} short={m.short} ratio={m.ratio} alert={m.alert} color={colorOf(w, m.name, i)} />;
			})}
		</div>
	);
}

const RING = "M29 86.37 A42 42 0 1 1 71 86.37";
const CARD = "M21.72 78.28 A40 40 0 1 1 78.28 78.28";

function useBox(on: boolean) {
	const ref = useRef<HTMLDivElement>(null);
	const [size, setSize] = useState<{ width: number; height: number; ts: number } | null>(null);
	useLayoutEffect(() => {
		const el = ref.current;
		if (!el) return;
		const watch = new ResizeObserver(([entry]) => {
			const { width, height } = entry.contentRect;
			const ts = parseFloat(getComputedStyle(el).getPropertyValue("--ts")) || 1;
			setSize((old) => (old && old.width === width && old.height === height && old.ts === ts ? old : { width, height, ts }));
		});
		watch.observe(el);
		return () => watch.disconnect();
	}, [on]);
	return [ref, size] as const;
}

// Every frame of an arc's glide draws the page again, so its length follows the distance. One still running keeps the time it has left.
function RingFill({ path, v }: { path: string; v: number }) {
	const last = useRef({ v, ms: 0, end: 0 }).current;
	if (v !== last.v) {
		const now = performance.now();
		last.ms = Math.round(Math.max(Math.min(600, Math.abs(v - last.v) * 50), last.end - now));
		last.end = now + last.ms;
		last.v = v;
	}
	return <path class="ring-fill" d={path} pathLength="100" stroke-dasharray={`${v} 100`} style={{ "--glide": `${last.ms}ms` }} />;
}

function Rings({ w, data }: WidgetProps) {
	const rings = chosen(data ?? state.value, w.metrics?.length ? w.metrics : DEFAULT_METRICS, w.device);
	const meters = w.design === "lines" || w.design === "large";
	const [box, size] = useBox(rings.length > 0 && !meters);
	if (!rings.length) {
		return (
			<Empty
				icon="battery"
				title={w.device ? t("hub.name_isnt_connected", { name: w.device }) : t("hub.no_wireless_device")}
				hint={t("hub.connected_wireless_devices_show_up_here")}
			/>
		);
	}
	if (meters) return <Meters items={rings.map((m, i) => ({ ...m, color: colorOf(w, m.name, i) }))} large={w.design === "large"} />;
	const card = w.design === "card";
	const plan = size && ringPlan(size.width, size.height, rings.length, card, size.ts);
	return (
		<div
			ref={box}
			class={`rings${card ? " cards" : ""}${plan?.side ? " side" : ""}${plan?.big ? " big" : ""}`}
			style={plan ? { "--cols": plan.cols, "--rows": plan.rows, "--d": `${plan.dial}px` } : undefined}>
			{plan && plan.shown < rings.length && <span class="rings-more">+{rings.length - plan.shown}</span>}
			{plan &&
				rings.slice(0, plan.shown).map((r, i) => {
					const color = colorOf(w, r.name, i);
					const own = color ? " own" : "",
						paint = color && { "--c": color };
					const v = r.level === undefined || r.level === null ? null : Math.round(Math.min(100, Math.max(0, r.level)));
					const label = `${r.name}, ${v === null ? "…" : t("hub.n", { n: v })}`;
					const [before, after] = t("hub.n", { n: "|" }).split("|");
					const value = (
						<>
							{v !== null && before && <small>{before}</small>}
							{v ?? "…"}
							{v !== null && after && <small>{after}</small>}
						</>
					);
					const arc = (path: string, cls: string) => (
						<svg class={cls} viewBox={card ? "0 0 100 100" : "0 0 100 94"} aria-hidden="true">
							<path d={path} pathLength="100" />
							{!!v && <RingFill path={path} v={v} />}
						</svg>
					);
					return card ? (
						<div key={r.key} class={`rc${r.high ? " high" : ""}${r.off ? " off" : ""}${own}`} style={paint} role="img" aria-label={label}>
							<span class="rc-head" aria-hidden="true">
								<Icon name={r.charging ? "battery-charging" : r.icon} size={18} />
								<span class="rc-title">{r.name}</span>
							</span>
							<span class="rc-dial" aria-hidden="true">
								{arc(CARD, "rc-arc")}
								<span class="rc-value" data-fit>
									{value}
								</span>
								{r.glyph && (
									<span class="rc-glyph">
										<Icon name={r.glyph} size={16} />
									</span>
								)}
							</span>
						</div>
					) : (
						<div key={r.key} class={`ring${r.high ? " high" : ""}${r.off ? " off" : ""}${own}`} style={paint} role="img" aria-label={label}>
							<span class="ring-dial">
								{arc(RING, "ring-arc")}
								<Icon name={r.charging ? "battery-charging" : r.icon} size={20} />
							</span>
							<span class="ring-text" aria-hidden="true">
								<span class="ring-value" data-fit>
									{value}
								</span>
								<span class="ring-name" data-fit="0.85">
									{r.name}
								</span>
							</span>
						</div>
					);
				})}
		</div>
	);
}

registerWidget("button", Button);
registerWidget("slider", Slider);
registerWidget("clock", Clock);
registerWidget("worldclock", WorldClock);
registerWidget("timer", TimerWidget);
registerWidget("pomodoro", Pomodoro);
registerWidget("value", Value);
registerWidget("gauge", Gauge);
registerWidget("text", Text);
registerWidget("web", Web);
registerWidget("system.stats", SystemStats);
registerWidget("rings", Rings);

export function Empty({ icon, title, hint }: { icon: string; title: string; hint?: ComponentChildren }) {
	return (
		<div class="empty-state">
			<span class="es-icon">
				<Icon name={icon} size={26} />
			</span>
			<span class="es-title">{title}</span>
			{hint && <span class="es-hint">{hint}</span>}
		</div>
	);
}

type FeedItem = { id: string; icon: string; title: string; body?: string; time: number };

function FeedRow({ item }: { item: FeedItem }) {
	const lang = locale();
	const hour = useMemo(() => hourMinute(new Date(item.time * 1000)), [item.time, lang]);
	return (
		<li class="feed-item">
			<span class="feed-icon">
				<Icon name={item.icon} size={18} />
			</span>
			<span class="feed-title">{item.title}</span>
			<span class="feed-time">{hour}</span>
			{item.body && <span class="feed-body">{item.body}</span>}
		</li>
	);
}

export function Feed({ items, empty }: { items?: FeedItem[]; empty: { icon: string; title: string; hint?: string } }) {
	if (!items?.length) return <Empty {...empty} />;
	return (
		<ul class="feed">
			{[...items].reverse().map((item) => (
				<FeedRow key={item.id} item={item} />
			))}
		</ul>
	);
}

Object.assign((window as any).DashHub, { Key, Bar, Meters, Empty, Feed });
