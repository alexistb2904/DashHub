import { effect, signal } from "@preact/signals";
import type { ComponentChildren } from "preact";
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "preact/hooks";
import { autoAccent, ink, legible, light, photoUrl, textInk } from "../core/appearance";
import { lang, locale, t } from "../core/i18n";
import { Icon } from "../core/icons";
import { lookIndex, lookOf, lookup, pathOf, render, resolve, test, testAll, withDefaults } from "../core/logic";
import { askConfirm, numpad } from "../core/numpad";
import { registerWidget, type WidgetProps } from "../core/registry";
import {
	askKeyboard,
	actionMeta,
	aimOf,
	aimedId,
	ambient,
	api,
	now as clockNow,
	controlMeta,
	covered,
	deck,
	desktopOptions,
	everyPage,
	editing,
	guess,
	playSound,
	say,
	send,
	live as state,
	type Rule,
	enabledPlugins,
	hostPlatform,
	plugins,
} from "../core/store";
import { keepPages, pagePlaying, pageVolume, playPage, stopPage } from "../core/sound";
import { plainColor } from "../core/theme";
import { swipeFrom } from "../hub/Deck";
import { inWords, wallTime, zoneOk, ZONES } from "./clocks";
import { cpuTemperatureSetup } from "./cpuTemperature";
import { TEXT_SIZES } from "./definitions";
import { neededBy, readManifest, settingValues, sharedPaths, systemNames, systemsOf, wrongSystem } from "./htmlManifest";
import { keyLabels, LABEL_SIZES } from "./labels";
import { chosen, DEFAULT_METRICS, stats } from "./measures";
import { ringPlan } from "./ringPlan";

const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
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
				(w.iconSize === "fill" && icon.startsWith("img:") ? (
					<img class="key-fill" style={w.iconFit === "contain" ? { objectFit: "contain" } : undefined} src={`/icons/${encodeURIComponent(icon.slice(4))}`} alt="" />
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
				<button type="submit" aria-label={t("editor.close")}>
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
			? (Array.isArray(params.apps) ? params.apps : [])
			: ((lookup(s, meta!.pool!, params) as string[] | undefined) ?? []).filter((a) => !skip.includes(a));
	const levels = members.map((m) => of(meta?.value, m)).filter((v): v is number => typeof v === "number");
	const level = brightness
		? s.brightness?.levels?.[display]
		: many
			? levels.length
				? Math.max(...levels)
				: null
			: meta?.value
				? lookup(s, meta.value, params)
				: 0;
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
	const flight = useRef<{ busy: boolean; next: number | null }>({ busy: false, next: null });
	const hold = useRef(0);
	const knob = w.design === "knob";
	const vertical = knob || w.direction === "v" || (w.direction !== "h" && w.h >= w.w);
	const swipes = vertical && w.swipePages !== false;
	const value = local ?? remote;

	// One request at a time, the latest value wins: a slow device never gets an older value after the last one.
	const push = (v: number) => {
		const f = flight.current;
		if (f.busy) {
			f.next = v;
			return;
		}
		f.busy = true;
		api("POST", `/api/control/${w.id}${popup ? "?hold=1" : ""}`, { value: v })
			.catch((e) => {
				say(e.message);
				setLocal(null);
			})
			.finally(() => {
				f.busy = false;
				const next = f.next;
				f.next = null;
				if (next !== null) push(next);
			});
	};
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

function useNow(fast: boolean) {
	const [now, setNow] = useState(new Date());
	useEffect(() => {
		const id = setInterval(() => setNow(new Date()), fast ? 1000 : 5000);
		return () => clearInterval(id);
	}, [fast]);
	return now;
}

const cityOf = (zone: string) => t(ZONES.find(([z]) => z === zone)?.[1] ?? zone.split("/").pop()!.replace(/_/g, " "));

function Clock({ w }: WidgetProps) {
	const design = w.design || "digital";
	const now = useNow(Boolean(w.seconds) && ["digital", "analog", "binary"].includes(design));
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
	const now = useNow(false);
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
				{over
					? time
					: time.split(":").map((part, i) => (
							<span key={i}>
								{i > 0 && <span class="timer-colon">:</span>}
								{part}
							</span>
						))}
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
				{over || days
					? time
					: time.split(":").map((part, i) => (
							<span key={i}>
								{i > 0 && <span class="timer-colon">:</span>}
								{part}
							</span>
						))}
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
				{time.split(":").map((part, i) => (
					<span key={i}>
						{i > 0 && <span class="timer-colon">:</span>}
						{part}
					</span>
				))}
			</span>
		</Key>
	);
}

function Value({ w, data }: WidgetProps) {
	const text = render(w.text ?? "", data ?? state.value) || "…";
	return (
		<div class="value">
			<span class="value-head">
				{w.icon && <Icon name={w.icon} size={18} />}
				<span>{w.label}</span>
			</span>
			<span class="value-text" data-fit={w.fit === false ? undefined : ""}>
				{text}
			</span>
		</div>
	);
}

export function Bar({ label, text, short, ratio, alert = 0.85 }: { label: string; text: string; short?: string; ratio: number; alert?: number }) {
	const r = Math.min(1, Math.max(0, ratio || 0));
	return (
		<div class={`bar${r >= alert ? " high" : ""}`}>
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
	return (
		<div class="bars">
			<Bar
				label={w.label || w.path}
				text={missingCpuTemp ? t("hub.cpu_temperature_unavailable") : unavailable ? "—" : `${Math.round(raw * 10) / 10} ${w.unit ?? ""}`.trim()}
				ratio={unavailable || missingCpuTemp ? 0 : raw / max}
				alert={(Number(w.alert) || 85) / 100}
			/>
		</div>
	);
}

function Graph({ w, data }: WidgetProps) {
	const [points, setPoints] = useState<number[]>([]);
	const max = Number(w.max) || 100;
	const from = useRef(data);
	from.current = data;
	useEffect(() => {
		const read = () => Number(resolve(from.current ?? state.peek(), w.path ?? "")) || 0;
		// The catalogue shows what the graph becomes after two minutes on a page.
		setPoints(w.example ? Array.from({ length: 59 }, (_, i) => (read() || max / 3) * (0.8 + 0.3 * Math.sin(i / 5) * Math.cos(i / 11))) : []);
		const sample = () => setPoints((p) => [...p.slice(-59), read()]);
		sample();
		const id = setInterval(sample, 2000);
		return () => clearInterval(id);
	}, [w.path]);
	const last = points[points.length - 1] ?? 0;
	const xy = points.map((v, i) => `${(i / 59) * 100},${40 - Math.min(1, Math.max(0, v / max)) * 38}`);
	return (
		<div class="graph">
			<span class="value-head">
				<span>{w.label || w.path}</span>
			</span>
			<span class="graph-now">{`${Math.round(last * 10) / 10} ${w.unit ?? ""}`.trim()}</span>
			<svg class="graph-plot" viewBox="0 0 100 40" preserveAspectRatio="none" role="img" aria-label={t("hub.name_over_time", { name: w.label || w.path })}>
				{xy.length > 1 && <polygon class="graph-area" points={`0,40 ${xy.join(" ")} ${((points.length - 1) / 59) * 100},40`} />}
				{xy.length > 1 && <polyline class="graph-line" points={xy.join(" ")} />}
			</svg>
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

// The page gets `dashhub.state` (the values it may read), `dashhub.settings` (the values of the settings its code declares),
// `dashhub.theme` (the tile's colours and whether it is in light or dark mode), `dashhub.tile` (how the owner dressed the tile),
// `dashhub.on(fn)`, called with all four at once and on every change, `dashhub.press()`, which runs the actions set on the widget
// (all of them, or the one whose number it gives), and `dashhub.now()`, the PC's clock in milliseconds, which the times in the
// state are measured on. `dashhub.play()` hands a sound over, which goes on when a change of profile unloads the page and comes out
// where the owner chose, and `dashhub.save()` keeps something for the next time it is loaded. The frame is sandboxed without same-origin, so it can't reach DashHub itself.
const bridge = (settings: string, theme: string, tile: string, up: string, now: string) => `<script>
  (function () {
    var l = [],
      o = 0,
      d = window.dashhub = {
        state: {},
        settings: ${settings},
        theme: ${theme},
        tile: ${tile},
        ${now},

        on: function (f) {
          l.push(f);
          run(f);
        },

        press: function (n, value) {
          ${up}.postMessage({ dashhub: "press", only: n, value: value }, "*");
        },

        now: function () {
          return Date.now() + o;
        },

        play: function (b, how) {
          how = how || {};
          var delay = how.in > 0 ? +how.in : 0;
          d.playing = { name: String(how.name || ""), at: d.now() + delay * 1000, until: null };
          tellHub("play", {
            samples: b.getChannelData(0).slice(0, 1e6),
            rate: b.sampleRate,
            name: d.playing.name,
            loop: !!how.loop,
            volume: how.volume == null ? 1 : +how.volume,
            delay: delay
          });
        },

        stop: function (how) {
          how = how || {};
          if (!(how.in > 0)) d.playing = null;
          else if (d.playing) d.playing.until = how.in === Infinity ? null : d.now() + how.in * 1000;
          tellHub("stop", { delay: +how.in || 0, fade: +how.fade || 0 });
        },

        volume: function (v) {
          tellHub("volume", { volume: +v });
        },

        save: function (v) {
          d.saved = v;
          tellHub("save", { data: v });
        }
      };

    // A page that draws without end follows the hub's pace, not a fast monitor's. A pace of 0 waits, as in a hidden tab.
    var next = requestAnimationFrame.bind(window), frames = new Map(), turn = 0, due = 0, asked = false, pace = 60;

    function ask() {
      if (asked || !pace || !frames.size) return;
      asked = true;
      next(function (at) {
        asked = false;
        if (!pace || at < due - 1) return ask();
        // At 30 or less a frame never comes early: a page that counts 33 ms by itself would skip it.
        due = (pace > 30 ? Math.max(due, at - 1000 / pace) : at) + 1000 / pace;
        var list = Array.from(frames.values());
        frames.clear();
        list.forEach(function (f) {
          try {
            f(at);
          } catch (e) {
            console.error(e);
          }
        });
      });
    }

    window.requestAnimationFrame = function (f) {
      frames.set(++turn, f);
      ask();
      return turn;
    };

    window.cancelAnimationFrame = function (id) {
      frames.delete(id);
    };

    function tellHub(what, more) {
      more.dashhub = what;
      ${up}.postMessage(more, "*");
    }

    function run(f) {
      try {
        f(d.state, d.settings, d.theme, d.tile);
      } catch (e) {
        console.error(e);
      }
    }

    function tell() {
      l.forEach(run);
    }

    addEventListener("message", function (e) {
      var m = e.data;
      if (!m) return;

      if (m.dashhub === "theme") {
        document.documentElement.style.cssText = m.css;
        if (m.theme) {
          d.theme = m.theme;
          tell();
        }
        return;
      }

      if (m.dashhub === "pace") {
        pace = m.fps;
        return ask();
      }

      if (m.dashhub !== "state") return;

      o = m.now - Date.now();
      d.state = m.state;
      d.settings = m.settings;
      d.tile = m.tile;
      tell();
    });

    // The deck never sees a touch made in this frame, so a swipe nothing here uses is passed on to change the page.
    var from = null;

    addEventListener("touchstart", function (e) {
      var t = e.touches[0];
      from = e.touches.length > 1 ? null : { x: t.clientX, y: t.clientY, el: e.target };
    }, { passive: true });

    addEventListener("touchmove", function (e) {
      if (e.defaultPrevented) from = null;
    }, { passive: true });

    addEventListener("touchend", function (e) {
      var s = from, t = e.changedTouches[0];
      from = null;
      if (!s || e.defaultPrevented) return;

      var x = t.clientX - s.x, y = t.clientY - s.y, tall = Math.abs(y) > Math.abs(x);
      for (var n = s.el; n && n.nodeType === 1; n = n.parentElement) {
        var c = getComputedStyle(n), flow = tall ? c.overflowY : c.overflowX;
        if (c.touchAction === "none" || n.matches("input[type=range]")) return;
        if ((n === document.documentElement ? flow !== "hidden" : /auto|scroll/.test(flow)) &&
          (tall ? n.scrollHeight > n.clientHeight + 1 : n.scrollWidth > n.clientWidth + 1)) return;
      }
      ${up}.postMessage({ dashhub: "swipe", x: x, y: y }, "*");
    }, { passive: true });

    addEventListener("focusin", function (e) {
      if (e.target.isContentEditable || (e.target.matches && e.target.matches("input,textarea"))) ${up}.postMessage({ dashhub: "typing" }, "*");
    });

    ${up}.postMessage({ dashhub: "ready" }, "*");
  })();
</script>`;

// The tile's colours as CSS variables, each resolved to a plain colour first (the deck's own variables refer to others the
// page doesn't have). Only plain colour text is copied, so nothing can break out of the style block.
// Read inside the tile, so the text, icon and background colours the owner picked, or a matching look, reach the page.
const THEME = ["--accent", "--accent-hi", "--on-accent", "--ground", "--tile", "--tile-bg", "--raise", "--line", "--text", "--text-2", "--icon"];
const FALLBACK: Record<string, string> = { "--tile-bg": "var(--tile)", "--icon": "var(--text)" };
// Whatever form the browser computes (oklch, color()), the page reads plain rgb() it can parse.
let pixel: CanvasRenderingContext2D | null = null;
function asRgb(value: string) {
	pixel ??= document.createElement("canvas").getContext("2d", { willReadFrequently: true });
	if (!pixel) return value;
	pixel.clearRect(0, 0, 1, 1);
	pixel.fillStyle = value;
	pixel.fillRect(0, 0, 1, 1);
	const [r, g, b, a] = pixel.getImageData(0, 0, 1, 1).data;
	return a === 255 ? `rgb(${r}, ${g}, ${b})` : `rgba(${r}, ${g}, ${b}, ${Math.round((a / 255) * 100) / 100})`;
}

function palette(at?: Element | null) {
	// One probe for each colour: on a page that isn't shown, Chromium can keep answering with the first colour of a reused one.
	const probes = THEME.map((name) => {
		const probe = document.createElement("i");
		probe.style.display = "none";
		probe.style.color = `var(${name}${FALLBACK[name] ? `, ${FALLBACK[name]}` : ""})`;
		return probe;
	});
	(at ?? document.body).append(...probes);
	const colours = probes
		.map((probe, i) => [THEME[i], getComputedStyle(probe).color])
		.filter(([, value]) => /^[a-z]+\([\d\s.,%/a-z-]*\)$/i.test(value));
	probes.forEach((probe) => probe.remove());
	const look = getComputedStyle(at ?? document.documentElement);
	const ts = Math.min(3, Math.max(0.5, parseFloat(look.getPropertyValue("--ts")) || 1));
	const out = colours.map(([name, value]) => `${name}:${value};`).join("") + `--ts:${ts};`;
	// A frame whose colour scheme differs from the deck's gets an opaque white backdrop, so the page takes the deck's.
	const scheme = look.colorScheme;
	const css = /^[a-z ]+$/.test(scheme) ? `${out}color-scheme:${scheme};` : out;
	const info = { mode: light.peek() ? "light" : "dark", ...Object.fromEntries(colours.map(([name, value]) => [name.slice(2).replace("-", "_"), asRgb(value)])) };
	return { css, info };
}

// Code pasted from someone else reaches only the origins its owner approved, none at first. The browser holds that line, so an
// address the code hides or builds later is refused all the same. The policy comes first, before the code can act.
export const ORIGIN = /^(?:https?|wss?):\/\/[a-z0-9.-]+(?::\d{1,5})?$/i;
const portOf = (u: { port: string; protocol: string }) => u.port || (/^(?:https|wss):$/.test(u.protocol) ? "443" : "80");
// Never DashHub's own server: shared code would read it with the hub's address.
const ownServer = (origin: string) => {
	const u = new URL(origin);
	return portOf(u) === portOf(location) && (u.hostname === location.hostname || /^(?:localhost|127(?:\.\d+){3}|0\.0\.0\.0)$/.test(u.hostname));
};
const sharedPolicy = (allow?: unknown, locked = false) => {
	const o = (Array.isArray(allow) ? allow : []).filter((x): x is string => typeof x === "string" && ORIGIN.test(x) && !ownServer(x)).join(" ");
	const plus = o ? ` ${o}` : "";
	// Without 'unsafe-inline' for script elements, a javascript: address runs nowhere. In WebKit one would replace the page with a new one, where the lock below never ran.
	const scripts = locked ? `; script-src-elem 'nonce-dashhub'${plus}; script-src-attr 'unsafe-inline'; worker-src 'none'` : "";
	return `<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'${plus}${scripts}; style-src 'unsafe-inline'${plus}; img-src data: blob:${plus}; font-src data:${plus}; media-src data: blob:${plus}${o ? `; connect-src ${o}` : ""}">`;
};
// What the browser refused, sent up before the code runs: the owner sees what a shared widget tried to reach.
const reporter = (up: string) =>
	`<script>(function(){var to=${up},post=to.postMessage.bind(to);addEventListener("securitypolicyviolation",function(e){post({dashhub:"blocked",url:String(e.blockedURI||"")},"*")},true)})()</script>`;
export const blockedBy = signal<Record<string, string[]>>({});

// No policy covers WebRTC, which sends data to any address. Shared code that the owner did not allow to use it runs after this lock.
// 1. The WebRTC constructors of the page are gone for good.
// 2. A frame the code adds is taken out before its page loads, also inside a shadow root: a frame is another page, whose constructors are intact.
//    Every shadow root is watched from its creation, so the declarative kind, which the lock would never see, is switched off wherever HTML is parsed.
// The code may change any built-in afterwards, so the lock keeps its own copies and never looks one up again.
const RTC_LOCK = `<script>
(function () {
  var W = window,
    D = document,
    O = Object,
    F = Function.prototype,
    U = F.bind.bind(F.call),
    app = U(F.apply),
    def = O.defineProperty,
    desc = O.getOwnPropertyDescriptor,
    none = function () {},
    gone = { value: void 0, writable: false, configurable: false };

  O.getOwnPropertyNames(W)
    .concat(
      "RTCPeerConnection",
      "webkitRTCPeerConnection",
      "mozRTCPeerConnection",
      "RTCDataChannel"
    )
    .forEach(function (k) {
      if (/RTC/.test(k) && (desc(W, k) || { configurable: true }).configurable) {
        def(W, k, { get: none, set: none, configurable: false });
      }
    });

  var qs = U(Document.prototype.querySelector),
    fq = U(DocumentFragment.prototype.querySelector),
    rm = U(Element.prototype.remove),
    MO = MutationObserver,
    watch = U(MO.prototype.observe),
    mk = O.create,
    opt = mk(null),
    rt = Node.prototype.getRootNode
      ? U(Node.prototype.getRootNode)
      : function () {
          return D;
        },
    tg = desc(MutationRecord.prototype, "target"),
    SEL = "iframe,frame,object,embed,fencedframe,portal";

  tg = tg && tg.get
    ? U(tg.get)
    : function (r) {
        return r.target;
      };

  var mo = new MO(function (rs) {
    for (var i = 0, t, p, e; i < rs.length; i++) {
      t = rt(tg(rs[i]));
      if (t !== p) {
        p = t;
        try {
          for (; (e = (t === D ? qs : fq)(t, SEL)); ) rm(e);
        } catch (x) {}
      }
    }

    if (W[0] !== void 0 && (e = qs(D, "*"))) rm(e);
  });

  opt.childList = opt.subtree = true;
  watch(mo, D, opt);

  var E = Element.prototype,
    at = E.attachShadow && U(E.attachShadow);

  if (at) {
    def(E, "attachShadow", {
      value: function (i) {
        var o = mk(null), r;
        o.mode = i.mode;
        o.delegatesFocus = !!i.delegatesFocus;
        if (i.slotAssignment) o.slotAssignment = i.slotAssignment;
        r = at(this, o);
        watch(mo, r, opt);
        return r;
      },
      writable: false,
      configurable: false
    });
  }

  ["createShadowRoot", "webkitCreateShadowRoot"].forEach(function (k) {
    if (k in E) def(E, k, gone);
  });

  var S = String,
    cc = U(S.prototype.charCodeAt),
    cut = U(S.prototype.slice),
    T = "shadowroot",
    tail = "",
    clean = function (s) {
      s = S(s);
      for (var i = 0, j; i + 10 <= s.length; i++) {
        for (j = 0; j < 10 && (cc(s, i + j) | 32) === cc(T, j); j++);
        if (j === 10) s = cut(s, 0, i + 6) + "-" + cut(s, i + 6);
      }
      return s;
    },
    wr = function (f, nl) {
      return function () {
        for (var s = "", i = 0; i < arguments.length; i++) s += S(arguments[i]);
        s = clean(s);
        if (clean(tail + s) !== tail + s) s = "-" + s;
        tail = nl ? "" : cut(tail + s, -9);
        return f(this, s);
      };
    };

  [
    E,
    W.ShadowRoot && ShadowRoot.prototype,
    Document,
    Document.prototype,
    W.DOMParser && DOMParser.prototype
  ].forEach(function (P) {
    P && O.getOwnPropertyNames(P).forEach(function (k) {
      var f = desc(P, k).value;

      if (
        typeof f !== "function" ||
        !/HTML|^write|^parseFromString$/.test(k) ||
        k === "insertAdjacentHTML" ||
        k === "getHTML"
      ) return;

      def(P, k, /^stream/.test(k) ? gone : {
        value: /^write/.test(k)
          ? wr(U(f), k !== "write")
          : function () {
              for (var i = 0; i < arguments.length; i++) {
                if (!i || typeof arguments[i] === "string") {
                  arguments[i] = clean(arguments[i]);
                }
              }
              return app(f, this, arguments);
            },
        writable: false,
        configurable: false
      });
    });
  });

  var ce = Document.prototype.createElement;

  Document.prototype.createElement = function () {
    var e = app(ce, this, arguments);
    try {
      if (e.localName === "script") e.nonce = "dashhub";
    } catch (x) {}
    return e;
  };
})();
</script>`;
const nonced = (page: string) => page.replace(/<script(?=[\s/>])/gi, "<script nonce=dashhub");
// The attribute keeps its name and loses its value, so no root is made, and a script that names a variable shadowRoot still runs.
const noDeclarativeRoots = (code: string) => code.replace(/shadowroot(?:mode)?(?=\s*=)/gi, "$&/**/");

// Shared code runs one frame deeper. Its own policy does not stop it from opening an address in its frame, with what it read in
// that address. The policy of the frame around it does: that shell only holds the page and follows the deck's colours.
// The page inherits the shell's policy on top of its own, so both carry the approved origins. Neither names a frame source: a page
// framed from an approved origin would run under no policy at all and reach any address from there.
const sharedShell = (page: string, colours: string, policy: string) => `<!doctype html>
<html>
  <head>
    ${policy}
    ${reporter("parent")}

    <style>
      :root {
        ${colours}
      }

      html, body {
        margin: 0;
        height: 100%;
        background: transparent;
      }

      iframe {
        display: block;
        width: 100%;
        height: 100%;
        border: 0;
      }
    </style>

    <script>
      addEventListener("message", function (e) {
        var d = e.data;

        if (e.source === parent && d && d.dashhub === "theme") {
          document.documentElement.style.cssText = d.css;
        }
      });
    </script>
  </head>
  <body>
    <iframe
      sandbox="allow-scripts"
      srcdoc="${page.replace(/&/g, "&amp;").replace(/"/g, "&quot;")}"
    ></iframe>
  </body>
</html>`;

const MAX_SAVED = 20_000;
const savedKey = (id: string) => `dashhub.html.${id}`;

function savedBy(id: string) {
	try {
		return (localStorage.getItem(savedKey(id)) ?? "null").replace(/</g, "\\u003c");
	} catch {
		return "null";
	}
}

function keepSaved(id: string, data: unknown) {
	try {
		const text = JSON.stringify(data) ?? "null";
		if (text.length <= MAX_SAVED) localStorage.setItem(savedKey(id), text);
		else console.error(`dashhub.save: over ${MAX_SAVED} characters`);
	} catch {
		// Private browsing or a full storage: the page goes on without it.
	}
}

const level = (v: unknown, or = 1) => (typeof v === "number" && v >= 0 ? Math.min(v, 1) : or);
const seconds = (v: unknown) => (typeof v === "number" && v > 0 ? v : 0);

function soundAsked(id: string, m: any, elsewhere: boolean) {
	if (m?.dashhub === "play" && m.samples instanceof Float32Array && m.samples.length && m.rate >= 8000 && m.rate <= 96000)
		playPage(id, m.samples, m.rate, { name: String(m.name).slice(0, 500), loop: m.loop === true, volume: level(m.volume), delay: Math.min(seconds(m.delay), 86400) }, clockNow() * 1000, elsewhere);
	else if (m?.dashhub === "stop") stopPage(id, seconds(m.delay), Math.min(seconds(m.fade), 30), clockNow() * 1000);
	else if (m?.dashhub === "volume") pageVolume(id, level(m.volume));
	else return false;
	return true;
}

// A sound outlives its page, not its widget.
effect(() => {
	if (deck.value) keepPages(new Set(everyPage().flatMap((p) => p.widgets.flatMap((w) => [w.id, ...((w.children as { id: string }[] | undefined) ?? []).map((c) => c.id)]))));
});

function HtmlTile(props: WidgetProps) {
	const { w, data } = props;
	const platform = ((data ?? state.value).system as { platform?: string } | undefined)?.platform ?? (aimOf(w.machine) ? undefined : hostPlatform.value);
	const wrong = useMemo(() => wrongSystem(w, platform), [w.html, JSON.stringify(w.os), platform]);
	const needs = useMemo(() => neededBy(w), [w.html, JSON.stringify(w.needs)]);
	// The list of extensions arrives after the deck: an empty one says nothing yet.
	const lacks = w.anyway || !plugins.value.length ? [] : needs.filter((id) => !enabledPlugins.value.has(id));
	if (w.anyway || (!wrong && !lacks.length)) return <CustomHtml {...props} />;
	return (
		<div class="missing">
			<Icon name={wrong ? "computer" : "puzzle"} size={22} />
			<span>
				{wrong
					? t("hub.html_os_tile", { list: systemNames(systemsOf(w)) })
					: t("hub.html_needs_tile", { list: lacks.map((id) => plugins.value.find((p) => p.id === id)?.name ?? id).join(", ") })}
			</span>
		</div>
	);
}

// The picture of the current track, for a page that names `media.cover`. A frame without an origin can't load it from DashHub, so it gets a small copy.
function useCover(wanted: boolean) {
	const media = (state.value as any).media;
	const url = wanted && media?.has && media.title ? `/p/media/art?t=${encodeURIComponent(`${media.title}|${media.artist ?? ""}`)}` : "";
	const [cover, setCover] = useState<string>();
	useEffect(() => {
		if (!url) return setCover(undefined);
		let left = false;
		const img = new Image();
		img.src = url;
		img.decode()
			.then(() => {
				const scale = Math.min(1, 480 / Math.max(img.width, img.height));
				const canvas = Object.assign(document.createElement("canvas"), { width: Math.round(img.width * scale), height: Math.round(img.height * scale) });
				canvas.getContext("2d")!.drawImage(img, 0, 0, canvas.width, canvas.height);
				return canvas.toDataURL("image/jpeg", 0.85);
			})
			.catch(() => undefined)
			.then((data) => !left && setCover(data));
		return () => void (left = true);
	}, [url]);
	return cover;
}

function CustomHtml({ w }: WidgetProps) {
	const frame = useRef<HTMLIFrameElement>(null);
	// Read once for the page itself: a new value there would reload it. Later colours (the accent follows the album cover) are sent to it.
	const { css: colours, info: firstTheme } = useMemo(palette, []);
	const inner = () => {
		const win = frame.current?.contentWindow;
		return w.shared ? (win?.length ? win[0] : undefined) : win;
	};
	const paint = () => {
		const { css, info } = palette(frame.current?.parentElement);
		new Set([frame.current?.contentWindow, inner()]).forEach((win) => win?.postMessage({ dashhub: "theme", css, theme: win === inner() ? info : undefined }, "*"));
	};
	const tint = ambient.value ?? autoAccent.value;
	const look = JSON.stringify(deck.value?.theme ?? null);
	const mode = light.value;
	const at = lookIndex(w.looks, state.value);
	const dress = at < 0 ? w : lookOf(w, state.value);
	const picked = (c: unknown) => typeof c === "string" && !!plainColor(c);
	// Which colours the owner picked. The colours as drawn are in `theme`, measured inside the tile.
	const tile = {
		transparent: !!w.transparent,
		own_background: !w.transparent && picked(dress.bg),
		own_text_color: picked(dress.textColor),
		own_icon_color: picked(dress.iconColor),
		photo: !w.transparent && !!photoUrl(w.bgImage),
		text_size: TEXT_SIZES[w.textSize] ?? 1,
		opacity: Number(dress.opacity) > 0 ? Math.min(1, Number(dress.opacity)) : null,
		corners: dress.corners !== undefined && dress.corners !== "" && Number(dress.corners) >= 0 ? Math.min(40, Number(dress.corners)) : null,
		look: at < 0 ? null : at + 1,
		look_name: at < 0 ? null : String(w.looks[at]?.name ?? "") || null,
	};
	const dressed = JSON.stringify(tile);
	const drawn = JSON.stringify([dress.bg, dress.textColor, dress.iconColor, w.textSize, w.transparent, w.bgImage]);
	useEffect(() => {
		const later = requestAnimationFrame(paint);
		return () => cancelAnimationFrame(later);
	}, [tint, look, mode, drawn]);
	// The accent glides to its new colour (styles/deck/tokens.css), so the colours read when it starts are still the old ones.
	useEffect(() => {
		const settled = (e: TransitionEvent) => e.propertyName === "--accent-raw" && paint();
		document.addEventListener("transitionend", settled);
		return () => document.removeEventListener("transitionend", settled);
	}, [w.shared]);
	const code: string = w.html ?? "";
	const own = JSON.stringify([w.paths, w.settings, w.denied]);
	const { paths, settings, asks } = useMemo(() => {
		const manifest = readManifest(code);
		return { paths: sharedPaths(w).shared, settings: settingValues(manifest.settings, w.settings), asks: manifest.permissions };
	}, [code, own]);
	// Only the first settings are written in the page, so a new value reaches it as a message instead of a reload.
	const first = useMemo(() => JSON.stringify(settings).replace(/</g, "\\u003c"), [code]);
	const firstTile = useMemo(() => dressed.replace(/</g, "\\u003c"), [code]);
	const cover = useCover(paths.includes("media.cover"));
	const values = Object.fromEntries(paths.map((p) => [p, p === "media.cover" ? cover : resolve(state.value, p)]));
	const json = JSON.stringify([values, settings, tile]);
	const post = () => inner()?.postMessage({ dashhub: "state", state: values, settings, tile, now: clockNow() * 1000 }, "*");
	useEffect(post, [json]);
	// The editor only previews the page, and nobody sees it behind the screen saver.
	const pace = covered.value && frame.current?.closest(".pages") ? 0 : editing.value ? 30 : desktopOptions.value?.fps || 60;
	const slow = () => inner()?.postMessage({ dashhub: "pace", fps: pace }, "*");
	useEffect(slow, [pace]);
	const greet = useRef(post);
	greet.current = () => {
		slow();
		paint();
		post();
	};
	const pressable = (w.actions ?? []).length > 0;
	// Before the frame loads: shared code can be refused something in its first instant, and that report must not be lost.
	useLayoutEffect(() => {
		const onMessage = (e: MessageEvent) => {
			if (w.shared && e.data?.dashhub === "blocked" && (e.source === inner() || e.source === frame.current?.contentWindow)) {
				const url = String(e.data.url).slice(0, 300);
				const seen = blockedBy.peek()[w.id] ?? [];
				if (/^(?:https?|wss?):/i.test(url) && !seen.includes(url) && seen.length < 50) blockedBy.value = { ...blockedBy.peek(), [w.id]: [...seen, url] };
				return;
			}
			// The load event waits for every image and script of the page, so the page asks for its values as soon as it can take them.
			if (e.source === inner() && e.data?.dashhub === "ready") return greet.current();
			if (e.source === inner() && e.data?.dashhub === "swipe") return swipeFrom(frame.current!, e.data.x, e.data.y);
			if (e.source === inner() && e.data?.dashhub === "typing") return askKeyboard();
			if (e.source === inner() && e.data?.dashhub === "save") return keepSaved(w.id, e.data.data);
			if (e.source === inner() && !editing.value && soundAsked(w.id, e.data, !!w.soundWhere)) return;
			if (e.source !== inner() || e.data?.dashhub !== "press" || editing.value || !pressable) return;
			const only = Number.isInteger(e.data.only) && e.data.only > 0 ? `?only=${e.data.only}` : "";
			const { value } = e.data;
			void send(`/api/press/${encodeURIComponent(w.id)}${only}`, typeof value === "number" || typeof value === "boolean" ? { value } : undefined, w.label || t("hub.custom_html"));
		};
		addEventListener("message", onMessage);
		return () => removeEventListener("message", onMessage);
	}, [w.id, pressable, w.shared]);
	// A changed list of approved origins is a new policy: the page reloads under it.
	const allowKey = Array.isArray(w.allow) ? w.allow.join(" ") : "";
	const lock = !!w.shared && !(asks.includes("webrtc") && Array.isArray(w.grants) && w.grants.includes("webrtc"));
	const language = `lang: ${JSON.stringify(lang.value)}, locale: ${JSON.stringify(locale())}`;
	const doc = useMemo(() => {
		const now = `${language}, saved: ${savedBy(w.id)}, playing: ${JSON.stringify(pagePlaying(w.id)).replace(/</g, "\\u003c")}`;
		const plain = `<!doctype html><html lang="${lang.value}"><head>${w.shared ? sharedPolicy(w.allow, lock) + reporter("parent.parent") + (lock ? RTC_LOCK : "") : ""}<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<style>:root{${colours}}html,body{margin:0;height:100%;background:transparent;color:var(--text);font-family:system-ui,sans-serif}</style>${bridge(first, JSON.stringify(firstTheme).replace(/</g, "\\u003c"), firstTile, w.shared ? "parent.parent" : "parent", now)}</head><body>${lock ? noDeclarativeRoots(code) : code}</body></html>`;
		const page = lock ? nonced(plain) : plain;
		return w.shared ? sharedShell(page, colours, sharedPolicy(w.allow)) : page;
	}, [code, first, firstTile, allowKey, lock, w.shared, language]);
	if (!code.trim()) return <Empty icon="window" title={t("hub.custom_html")} hint={t("hub.write_some_html")} />;
	return (
		<iframe
			ref={frame}
			class="html-frame"
			key={`${allowKey}|${lock}`}
			srcdoc={doc}
			title={w.label || t("hub.custom_html")}
			sandbox="allow-scripts"
			onLoad={() => greet.current()}
		/>
	);
}

function SystemStats({ w, data }: WidgetProps) {
	const all = stats(data ?? state.value);
	const keys: string[] = w.metrics?.length ? w.metrics : ["cpu", "ram", "vram"];
	return (
		<div class="bars">
			{keys.map((k) => {
				const m = all.find((x) => x.key === k);
				return m && <Bar key={k} label={m.name} text={m.text} short={m.short} ratio={m.ratio} alert={m.alert} />;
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
	const [box, size] = useBox(rings.length > 0);
	if (!rings.length) {
		return (
			<Empty
				icon="battery"
				title={w.device ? t("hub.name_isnt_connected", { name: w.device }) : t("hub.no_wireless_device")}
				hint={t("hub.connected_wireless_devices_show_up_here")}
			/>
		);
	}
	const card = w.design === "card";
	const plan = size && ringPlan(size.width, size.height, rings.length, card, size.ts);
	return (
		<div
			ref={box}
			class={`rings${card ? " cards" : ""}${plan?.side ? " side" : ""}${plan?.big ? " big" : ""}`}
			style={plan ? { "--cols": plan.cols, "--rows": plan.rows, "--d": `${plan.dial}px` } : undefined}>
			{plan && plan.shown < rings.length && <span class="rings-more">+{rings.length - plan.shown}</span>}
			{plan &&
				rings.slice(0, plan.shown).map((r) => {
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
						<div key={r.key} class={`rc${r.high ? " high" : ""}${r.off ? " off" : ""}`} role="img" aria-label={label}>
							<span class="rc-head" aria-hidden="true">
								<Icon name={r.icon} size={18} />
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
						<div key={r.key} class={`ring${r.high ? " high" : ""}${r.off ? " off" : ""}`} role="img" aria-label={label}>
							<span class="ring-dial">
								{arc(RING, "ring-arc")}
								<Icon name={r.icon} size={20} />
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
registerWidget("graph", Graph);
registerWidget("text", Text);
registerWidget("web", Web);
registerWidget("html", HtmlTile);
registerWidget("system.stats", SystemStats);
registerWidget("rings", Rings);

export function Empty({ icon, title, hint }: { icon: string; title: string; hint?: string }) {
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
	const hour = useMemo(() => new Date(item.time * 1000).toLocaleTimeString(lang, { hour: "2-digit", minute: "2-digit" }), [item.time, lang]);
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

Object.assign((window as any).DashHub, { Key, Bar, Empty, Feed });
