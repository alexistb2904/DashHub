import type { ComponentChildren } from "preact";
import { createPortal } from "preact/compat";
import { useEffect, useId, useLayoutEffect, useMemo, useRef, useState } from "preact/hooks";
import { ANCHORS, POPOVERS } from "../core/engine";
import { t } from "../core/i18n";
import { Icon } from "../core/icons";
import { hush, practicing, toast, toastActions } from "../core/store";

export function Toast() {
	const said = toast.value;
	const actions = said ? toastActions.value : [];
	return (
		<div class={`toast${said ? " show" : ""}${actions.length ? " acts-on" : ""}`} role="status">
			{said}
			{actions.map((a) => (
				<button
					type="button"
					key={a.label}
					class="toast-act"
					onClick={() => {
						hush();
						a.run();
					}}>
					{a.label}
				</button>
			))}
		</div>
	);
}

export type Option = { value: string; label: string; group?: string; icon?: string; hint?: string; full?: string; sub?: string; sets?: Record<string, unknown> };

type SelectProps = {
	value: string;
	/** A function makes the list only while it is open. `selected` then names the current value. */
	options: Option[] | (() => Option[]);
	onChange: (value: string) => void;
	placeholder?: string;
	label?: string;
	id?: string;
	search?: boolean;
	fold?: boolean;
	custom?: boolean;
	adder?: boolean;
	loading?: boolean;
	onQuery?: (query: string) => void;
	note?: string;
	selected?: Option;
	icon?: string;
	title?: string;
};

const EDGE = 12,
	GAP = 6;
const anchorOf = (pop: HTMLElement) => document.querySelector<HTMLElement>(`[popovertarget="${pop.id}"]`)?.getBoundingClientRect();

function room(pop: HTMLElement, b: DOMRect) {
	const below = innerHeight - EDGE - GAP - b.bottom;
	pop.style.setProperty("--room", `${Math.floor(Math.max(below, b.top - GAP - EDGE))}px`);
	return below;
}

const across = (b: DOMRect, w: number) => Math.max(EDGE, Math.min(b.left + w > innerWidth - EDGE ? b.right - w : b.left, innerWidth - EDGE - w));

export function keepOnScreen(el: HTMLElement) {
	const b = anchorOf(el);
	if (!b) return;
	el.style.setProperty("--shift", "0px");
	const below = room(el, b);
	const r = el.getBoundingClientRect();
	el.classList.toggle("up", r.height > below);
	const shift = across(b, r.width) - r.left;
	if (shift) el.style.setProperty("--shift", `${Math.round(shift)}px`);
}

// The Linux app runs on the WebKitGTK it was packaged with. Before 2.50 that engine opens a popover but cannot anchor it to its button,
// so the list lands in a corner of the window or off it. There the place is worked out by hand.

function place(pop: HTMLElement) {
	const b = anchorOf(pop);
	if (!b) return;
	const fit = pop.classList.contains("fit");
	const own = pop.classList.contains("info-pop") || pop.classList.contains("color-pop");
	const wide = `${Math.round(Math.max(b.width, 240))}px`;
	if (fit) pop.style.minWidth = wide;
	else if (!own) pop.style.width = wide;
	pop.style.translate = "none";
	const below = room(pop, b);
	const r = pop.getBoundingClientRect();
	const top = Math.round(Math.max(EDGE, r.height > below ? b.top - GAP - r.height : b.bottom + GAP)),
		left = Math.round(across(b, r.width));
	pop.style.top = `${top}px`;
	pop.style.left = `${left}px`;
	// Outside the top layer an ancestor with container-type holds a fixed popover, so its offset is taken back.
	const got = pop.getBoundingClientRect();
	if (POPOVERS || !got.height) return;
	const move = new DOMMatrixReadOnly(getComputedStyle(pop).transform);
	pop.style.top = `${2 * top - Math.round(got.top - move.m42)}px`;
	pop.style.left = `${2 * left - Math.round(got.left - move.m41)}px`;
}

if (!ANCHORS && typeof document !== "undefined") {
	const watch = (e: Event) => {
		const pop = e.target as HTMLElement;
		if (!(pop instanceof HTMLElement) || !pop.classList.contains("select-pop") || (e as ToggleEvent).newState !== "open") return;
		place(pop);
		// The list is drawn once the popover is open, so its real size comes a frame later.
		if (e.type === "toggle") requestAnimationFrame(() => pop.matches(POPOVERS ? ":popover-open" : ".popover-open") && place(pop));
	};
	document.addEventListener("beforetoggle", watch, true);
	document.addEventListener("toggle", watch, true);
}

// Chromium 95, the last WebView on Android 5, has no popovers. There an open one wears the popover-open class and is opened,
// light dismissed and announced (beforetoggle, toggle) here.
if (!POPOVERS && typeof document !== "undefined") {
	const opened = () => Array.from(document.querySelectorAll<HTMLElement>("[popover].popover-open"));
	const set = (el: HTMLElement, on: boolean) => {
		if (el.classList.contains("popover-open") === on) return;
		const state = (type: string) => Object.assign(new Event(type), { oldState: on ? "closed" : "open", newState: on ? "open" : "closed" });
		el.dispatchEvent(state("beforetoggle"));
		if (on) for (const other of opened()) if (!other.contains(el)) set(other, false);
		el.classList.toggle("popover-open", on);
		el.dispatchEvent(state("toggle"));
	};
	Object.assign(HTMLElement.prototype, {
		showPopover(this: HTMLElement) {
			set(this, true);
		},
		hidePopover(this: HTMLElement) {
			set(this, false);
		},
		togglePopover(this: HTMLElement) {
			set(this, !this.classList.contains("popover-open"));
		},
	});
	document.addEventListener("click", (e) => {
		const id = (e.target as Element).closest?.("[popovertarget]")?.getAttribute("popovertarget");
		const pop = id && document.getElementById(id);
		if (pop) set(pop, !pop.classList.contains("popover-open"));
	});
	document.addEventListener(
		"pointerdown",
		(e) => {
			const at = e.target as Element;
			for (const pop of opened()) if (!pop.contains(at) && !at.closest?.(`[popovertarget="${pop.id}"]`)) set(pop, false);
		},
		true
	);
	document.addEventListener("keydown", (e) => {
		const top = e.key === "Escape" && opened().pop();
		if (!top) return;
		set(top, false);
		// The default would close the dialog the popover sits in too.
		e.preventDefault();
		e.stopPropagation();
	});
}

const NONE: Option[] = [];

export function Select(props: SelectProps) {
	const { value, onChange } = props;
	const uid = useId().replace(/[^a-z0-9]/gi, "");
	const pop = useRef<HTMLDivElement>(null);
	const search = useRef<HTMLInputElement>(null);
	const list = useRef<HTMLDivElement>(null);
	const [open, setOpen] = useState(false);
	const [query, setQuery] = useState("");
	const [active, setActive] = useState(0);
	const [unfolded, setUnfolded] = useState<string[]>([]);
	const options = typeof props.options !== "function" ? props.options : open ? props.options() : NONE;
	const searchable = props.search ?? (props.custom || options.length > 8);
	const current = options.find((o) => o.value === value) ?? (value ? props.selected : undefined);
	const shown = useMemo(() => {
		const q = query.trim().toLowerCase();
		if (!q || props.onQuery) return options;
		const found = options.filter((o) => `${o.label} ${o.group ?? ""} ${o.value}`.toLowerCase().includes(q));
		const starts = (o: Option) => Number(o.label.toLowerCase().startsWith(q));
		return found.some((o) => o.group) ? found : found.sort((a, b) => starts(b) - starts(a));
	}, [options, query]);
	const folds = !!props.fold && !query.trim() && new Set(shown.map((o) => o.group)).size > 1;
	const rows = useMemo<(Option & { count?: number })[]>(() => {
		if (!folds) return shown;
		const groups = new Map<string, Option[]>();
		for (const o of shown) {
			const name = o.group ?? "";
			if (!groups.has(name)) groups.set(name, []);
			groups.get(name)!.push(o);
		}
		return [...groups].flatMap(([name, all]) =>
			name ? [{ value: "", label: name, icon: all[0].icon ?? "variable", count: all.length }, ...(unfolded.includes(name) ? all : [])] : all
		);
	}, [shown, folds, unfolded]);
	const extra = props.custom && query.trim() && !options.some((o) => o.value === query.trim()) ? query.trim() : null;

	const ask = (q: string) => {
		setQuery(q);
		props.onQuery?.(q);
	};
	const pick = (v: string) => {
		onChange(v);
		pop.current?.hidePopover();
	};
	const fold = (group: string) => setUnfolded(unfolded.includes(group) ? unfolded.filter((g) => g !== group) : [...unfolded, group]);
	useEffect(() => {
		setActive(
			Math.max(
				0,
				rows.findIndex((o) => o.value === value && !o.count)
			)
		);
		if (open) search.current?.focus();
	}, [open]);
	useEffect(() => setActive(0), [query]);
	useLayoutEffect(() => {
		if (!open || !pop.current) return;
		if (ANCHORS) keepOnScreen(pop.current);
		else place(pop.current);
	}, [open, rows]);
	useEffect(() => {
		list.current?.querySelector(".active")?.scrollIntoView({ block: "nearest" });
	}, [active, open]);

	let lastGroup: string | undefined;
	return (
		<div
			class="select"
			onKeyDown={(e) => {
				if (!open) return;
				if (e.key === "ArrowDown") {
					e.preventDefault();
					setActive(Math.min(active + 1, rows.length - 1));
				} else if (e.key === "ArrowUp") {
					e.preventDefault();
					setActive(Math.max(active - 1, 0));
				} else if (e.key === "Enter") {
					e.preventDefault();
					if (rows[active]?.count) fold(rows[active].label);
					else if (rows[active]) pick(rows[active].value);
					else if (extra) pick(extra);
				} else if (rows[active]?.count && e.key === (unfolded.includes(rows[active].label) ? "ArrowLeft" : "ArrowRight")) {
					e.preventDefault();
					fold(rows[active].label);
				}
			}}>
			<button
				type="button"
				id={props.id}
				class={`select-btn${props.adder ? " adder" : ""}`}
				aria-haspopup="listbox"
				aria-expanded={open}
				aria-label={props.label}
				title={props.title}
				popovertarget={`pop-${uid}`}
				style={{ anchorName: `--sel-${uid}` }}>
				{props.adder ? <Icon name="plus" size={16} /> : (props.icon ?? current?.icon) && <Icon name={props.icon ?? current?.icon} size={16} />}
				<span class={`select-text${current || props.adder || value ? "" : " none"}`}>
					{props.adder ? props.placeholder : (current?.full ?? current?.label ?? (value || props.placeholder || t("editor.choose")))}
				</span>
				{!props.adder && <Icon name="chevron-down" size={14} />}
			</button>
			<div
				ref={pop}
				id={`pop-${uid}`}
				popover="auto"
				class="select-pop fit"
				style={{ positionAnchor: `--sel-${uid}` }}
				onToggle={(e) => {
					const on = e.newState === "open";
					setOpen(on);
					if (on) setUnfolded(props.selected?.group ? [props.selected.group] : []);
					else ask("");
				}}>
				{open && searchable && (
					<input
						ref={search}
						class="select-search"
						placeholder={props.custom ? t("editor.search_or_type") : t("editor.search")}
						value={query}
						aria-label={t("editor.search_the_list")}
						onInput={(e) => ask(e.currentTarget.value)}
					/>
				)}
				{open && (
					<div class="select-list" role="listbox" ref={list}>
						{props.loading && <p class="select-empty">{t("editor.loading")}</p>}
						{rows.map((o, i) => {
							if (o.count)
								return (
									<button
										type="button"
										key={`g-${o.label}`}
										tabIndex={-1}
										aria-expanded={unfolded.includes(o.label)}
										class={`select-opt select-fold${i === active ? " active" : ""}`}
										onPointerMove={() => i !== active && setActive(i)}
										onClick={() => {
											setActive(i);
											fold(o.label);
										}}>
										<Icon name={o.icon} size={16} />
										<span class="select-text">{o.label}</span>
										<span class="select-hint">{o.count}</span>
										<Icon name="chevron-down" size={14} />
									</button>
								);
							const head = !folds && o.group !== lastGroup ? o.group : undefined;
							lastGroup = o.group;
							return (
								<>
									{head && (
										<p class="select-group" key={`g-${head}`}>
											{head}
										</p>
									)}
									<button
										type="button"
										key={o.value}
										role="option"
										aria-selected={o.value === value}
										tabIndex={-1}
										class={`select-opt${i === active ? " active" : ""}${o.value === value ? " on" : ""}${folds && o.group ? " folded" : ""}`}
										onPointerMove={() => i !== active && setActive(i)}
										onClick={() => pick(o.value)}>
										{o.icon && !folds && <Icon name={o.icon} size={16} />}
										{o.sub ? (
											<span class="select-text select-two">
												{o.label}
												<small class="select-sub">{o.sub}</small>
											</span>
										) : (
											<span class="select-text">{o.label}</span>
										)}
										{o.hint && <span class="select-hint">{o.hint}</span>}
									</button>
								</>
							);
						})}
						{extra && (
							<button type="button" class="select-opt" tabIndex={-1} onClick={() => pick(extra)}>
								<Icon name="plus" size={16} />
								<span class="select-text">{t("editor.use_value", { value: extra })}</span>
							</button>
						)}
						{!props.loading && !shown.length && !extra && <p class="select-empty">{props.note ?? t("editor.nothing_matches")}</p>}
					</div>
				)}
			</div>
		</div>
	);
}

/** One line of a menu. It does not close the menu. */
export function MenuButton({
	icon,
	label,
	hint,
	danger,
	disabled,
	onClick,
}: {
	icon: string;
	label: string;
	hint?: string;
	danger?: boolean;
	disabled?: boolean;
	onClick: () => void;
}) {
	return (
		<button type="button" role="menuitem" class={`select-opt${danger ? " danger" : ""}`} disabled={disabled} onClick={onClick}>
			<Icon name={icon} size={16} />
			<span class="select-text">{label}</span>
			{hint && <span class="select-hint">{hint}</span>}
		</button>
	);
}

function arrowKeys(e: KeyboardEvent, menu: HTMLElement | null) {
	const step = { ArrowDown: 1, ArrowUp: -1 }[e.key];
	if (!step || !menu) return;
	e.preventDefault();
	const all = Array.from(menu.querySelectorAll<HTMLButtonElement>("button:not(:disabled)"));
	all[(all.indexOf(document.activeElement as HTMLButtonElement) + step + all.length) % all.length]?.focus();
}

export type MenuItem = { icon: string; label: string; run: () => void; hint?: string };

export function Menu({ label, icon, text, items, class: extra }: { label: string; icon: string; text?: string; items: MenuItem[]; class?: string }) {
	const uid = useId().replace(/[^a-z0-9]/gi, "");
	const pop = useRef<HTMLDivElement>(null);
	return (
		<>
			<button
				type="button"
				class={`btn${extra ? ` ${extra}` : ""}`}
				aria-haspopup="menu"
				aria-label={text ? undefined : label}
				title={label}
				popovertarget={`menu-${uid}`}
				style={{ anchorName: `--menu-${uid}` }}>
				<Icon name={icon} size={16} />
				{text && <span>{text}</span>}
			</button>
			<div
				ref={pop}
				id={`menu-${uid}`}
				popover="auto"
				role="menu"
				aria-label={label}
				class="select-pop fit tile-menu ed-menu"
				style={{ positionAnchor: `--menu-${uid}` }}
				onToggle={(e) => {
					if (e.newState !== "open" || !pop.current) return;
					if (ANCHORS) keepOnScreen(pop.current);
					pop.current.querySelector("button")?.focus();
				}}
				onKeyDown={(e) => arrowKeys(e, pop.current)}>
				{items.map((item) => (
					<MenuButton
						key={item.label}
						icon={item.icon}
						label={item.label}
						hint={item.hint}
						onClick={() => {
							pop.current?.hidePopover();
							item.run();
						}}
					/>
				))}
			</div>
		</>
	);
}

/** A small menu opened at a point, by a right click or a "more" button. */
export function PointMenu({
	at,
	label,
	class: cls,
	onClose,
	children,
}: {
	at: { x: number; y: number };
	label: string;
	class?: string;
	onClose: () => void;
	children: (close: () => void) => ComponentChildren;
}) {
	const el = useRef<HTMLDivElement>(null);
	useLayoutEffect(() => {
		const pop = el.current!;
		pop.showPopover();
		const r = pop.getBoundingClientRect();
		pop.style.left = `${Math.max(8, Math.min(at.x, innerWidth - r.width - 8))}px`;
		pop.style.top = `${Math.max(8, Math.min(at.y, innerHeight - r.height - 8))}px`;
		pop.querySelector("button")?.focus();
	}, [at]);
	return (
		<div
			ref={el}
			popover="auto"
			role="menu"
			class={`select-pop tile-menu${cls ? ` ${cls}` : ""}`}
			aria-label={label}
			onToggle={(e) => e.newState === "closed" && onClose()}
			onContextMenu={(e) => e.preventDefault()}
			onKeyDown={(e) => arrowKeys(e, el.current)}>
			{children(() => el.current?.hidePopover())}
		</div>
	);
}

export function Modal(props: {
	title: string;
	onClose: () => void;
	wide?: boolean;
	locked?: boolean;
	class?: string;
	children: ComponentChildren;
	footer?: ComponentChildren;
	actions?: ComponentChildren;
}) {
	const ref = useRef<HTMLDialogElement>(null);
	useLayoutEffect(() => {
		const el = ref.current;
		if (!el || el.open) return;
		try {
			if (practicing) el.show();
			else el.showModal();
		} catch {
			el.setAttribute("open", "");
		}
	}, []);
	const box = (
		<dialog
			ref={ref}
			class={`modal${props.wide ? " wide" : ""}${props.class ? ` ${props.class}` : ""}`}
			aria-label={props.title}
			onClose={props.onClose}
			onCancel={(e) => {
				if (props.locked) e.preventDefault();
			}}
			onClick={(e) => !props.locked && e.target === ref.current && ref.current?.close()}>
			<header class="modal-head">
				<h2>{props.title}</h2>
				{props.actions}
				<button type="button" class="mini" disabled={props.locked} aria-label={t("hub.close")} onClick={() => ref.current?.close()}>
					<Icon name="x" size={16} />
				</button>
			</header>
			<div class="modal-body">{props.children}</div>
			{props.footer && <footer class="modal-foot">{props.footer}</footer>}
		</dialog>
	);
	// A modal dialog would freeze the tutorial, so there it is a plain box laid over the editor.
	return practicing ? createPortal(box, document.querySelector(".ed, .studio") ?? document.body) : box;
}

export function Info({ text }: { text: string }) {
	const uid = useId().replace(/[^a-z0-9]/gi, "");
	return (
		<>
			<button type="button" class="info" aria-label={t("settings.more_about_this")} popovertarget={`info-${uid}`} style={{ anchorName: `--info-${uid}` }}>
				<Icon name="info" size={14} />
			</button>
			<div id={`info-${uid}`} popover="auto" class="select-pop info-pop" style={{ positionAnchor: `--info-${uid}` }}>
				{text}
			</div>
		</>
	);
}

type RadioBarProps<T extends string> = {
	label: string;
	value: T | undefined;
	options: { value: T; label: string; icon?: string }[];
	onChange: (value: T) => void;
	small?: boolean;
};

/** One choice among a few, side by side. A click on the chosen one also calls `onChange`. */
export function RadioBar<T extends string>({ label, value, options, onChange, small }: RadioBarProps<T>) {
	return (
		<div class={`segmented${small ? " small" : ""}`} role="radiogroup" aria-label={label}>
			{options.map((o) => (
				<button type="button" key={o.value} role="radio" aria-checked={o.value === value} class={o.value === value ? "on" : ""} onClick={() => onChange(o.value)}>
					{o.icon && <Icon name={o.icon} size={small ? 14 : 16} />}
					{o.label}
				</button>
			))}
		</div>
	);
}

/** An address or a command to take elsewhere, with its Copy button. */
export function CopyField({ value, label, buttonLabel }: { value: string; label: string; buttonLabel?: string }) {
	const [copied, setCopied] = useState(false);
	const copy = async () => {
		await navigator.clipboard.writeText(value);
		setCopied(true);
		setTimeout(() => setCopied(false), 1600);
	};
	return (
		<div class="row access-url">
			<input readOnly dir="ltr" value={value} aria-label={label} onFocus={(e) => e.currentTarget.select()} />
			<button type="button" class="btn" aria-label={buttonLabel} onClick={() => void copy()}>
				<Icon name={copied ? "check" : "copy"} size={16} />
				{t(copied ? "access.copied" : "access.copy")}
			</button>
		</div>
	);
}

/** Opens under the mouse, and with a click or a key like any other. A click under the mouse keeps it open. */
export function HoverInfo({ label, children }: { label: string; children: ComponentChildren }) {
	const uid = useId().replace(/[^a-z0-9]/gi, "");
	const pop = useRef<HTMLDivElement>(null);
	const shown = useRef(false);
	const hovered = useRef(false);
	const leaving = useRef(0);
	useEffect(() => () => clearTimeout(leaving.current), []);
	return (
		<span
			class="hover-info"
			onPointerEnter={(e) => {
				clearTimeout(leaving.current);
				if (e.pointerType !== "mouse" || shown.current) return;
				hovered.current = true;
				pop.current?.showPopover();
			}}
			onPointerLeave={() => {
				// Time to cross the gap between the button and the text.
				if (hovered.current) leaving.current = window.setTimeout(() => shown.current && pop.current?.hidePopover(), 150);
			}}>
			<button
				type="button"
				class="mini"
				aria-label={label}
				popovertarget={`info-${uid}`}
				style={{ anchorName: `--info-${uid}` }}
				onClick={(e) => {
					if (hovered.current && shown.current) e.preventDefault();
					hovered.current = false;
				}}>
				<Icon name="info" size={16} />
			</button>
			<div
				ref={pop}
				id={`info-${uid}`}
				popover="auto"
				class="select-pop info-pop"
				style={{ positionAnchor: `--info-${uid}` }}
				onToggle={(e) => {
					shown.current = e.newState === "open";
					if (!shown.current) hovered.current = false;
				}}>
				{children}
			</div>
		</span>
	);
}

type SettingProps = { id?: string; label: string; hint?: ComponentChildren; info?: string; for?: string; stack?: boolean; children: ComponentChildren };

export function Setting({ id, label, hint, info, for: target, stack, children }: SettingProps) {
	return (
		<div class={`set${stack ? " stack" : ""}`} id={id && `set-${id}`}>
			<div class="set-text">
				<span class="set-label">
					{target ? <label for={target}>{label}</label> : label}
					{info && <Info text={info} />}
				</span>
				{hint && <span class="hint">{hint}</span>}
			</div>
			<div class="set-control">{children}</div>
		</div>
	);
}

export function Group({ id, icon, title, hint, children }: { id?: string; icon?: string; title?: string; hint?: string; children: ComponentChildren }) {
	return (
		<section class="set-group" id={id && `set-${id}`}>
			{title && (
				<header>
					<h4>
						{icon && <Icon name={icon} size={18} />}
						{title}
					</h4>
					{hint && <p class="hint">{hint}</p>}
				</header>
			)}
			{children}
		</section>
	);
}

export function PathStep({ title, hint, state, children }: { title: string; hint?: string; state?: "done" | "now"; children?: ComponentChildren }) {
	return (
		<li class={`path-step${state ? ` ${state}` : ""}`} aria-current={state === "now" ? "step" : undefined}>
			<span class="path-mark" aria-hidden="true">
				{state === "done" && <Icon name="check" size={16} />}
			</span>
			<div class="path-body">
				<strong class="path-title">{title}</strong>
				{hint && <span class="hint">{hint}</span>}
				{children}
			</div>
		</li>
	);
}

export function Waiting({ title, hint }: { title: string; hint: string }) {
	return (
		<div class="waiting-slot">
			<span class="waiting-radar" aria-hidden="true">
				<i />
				<i />
				<Icon name="smartphone" size={20} />
			</span>
			<span class="waiting-text">
				<strong role="status">{title}</strong>
				<span>{hint}</span>
			</span>
		</div>
	);
}

export function Switch({ checked, onChange, label, disabled }: { checked: boolean; onChange: (v: boolean) => void; label: string; disabled?: boolean }) {
	return (
		<label class="switch">
			<input type="checkbox" checked={checked} aria-label={label} disabled={disabled} onChange={(e) => onChange(e.currentTarget.checked)} />
			<span />
		</label>
	);
}

type TrackProps = { value: number; min: number; max: number; step?: number; onChange: (v: number) => void; label: string; text?: string; background?: string; origin?: number };

export function Track({ value, min, max, step = (max - min) / 20, onChange, label, text, background, origin = min }: TrackProps) {
	const at = (e: PointerEvent) => {
		const r = (e.currentTarget as HTMLElement).getBoundingClientRect();
		return min + Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)) * (max - min);
	};
	const place = (v: number) => ((Math.min(max, Math.max(min, v)) - min) / (max - min)) * 100;
	const [ratio, zero] = [place(value), place(origin)];
	return (
		<div
			class={`ed-track${background ? " strip" : ""}`}
			role="slider"
			tabIndex={0}
			aria-label={label}
			aria-valuemin={min}
			aria-valuemax={max}
			aria-valuenow={Math.round(value * 100) / 100}
			aria-valuetext={text}
			style={background ? { background } : undefined}
			onPointerDown={(e) => {
				e.currentTarget.setPointerCapture(e.pointerId);
				onChange(at(e));
			}}
			onPointerMove={(e) => e.buttons === 1 && onChange(at(e))}
			onKeyDown={(e) => {
				const dir = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1 }[e.key];
				if (dir) {
					e.preventDefault();
					onChange(Math.min(max, Math.max(min, value + dir * step)));
				}
			}}>
			{!background && <span class={`track-fill${zero ? " from-zero" : ""}`} style={{ left: `${Math.min(ratio, zero)}%`, width: `${Math.abs(ratio - zero)}%` }} />}
			{zero > 0 && <span class="track-zero" style={{ left: `${zero}%` }} />}
			<span class="track-thumb" style={{ left: `${ratio}%` }} />
		</div>
	);
}

export const ACCENTS = ["#86393f", "#6b1a22", "#6b3413", "#5c4a12", "#1c5133", "#145055", "#1c3f6e", "#2f2f7a", "#4c2470", "#6b1d4d"];

export function AccentPicker({
	value,
	onChange,
	autos = [],
}: {
	value: string;
	onChange: (c: string) => void;
	autos?: { value: string; color: string; label: string; icon: string }[];
}) {
	const custom = !ACCENTS.includes(value) && !autos.some((a) => a.value === value);
	return (
		<span class="swatches accents">
			{autos.map((a) => (
				<button
					type="button"
					key={a.value}
					class={`swatch auto${value === a.value ? " on" : ""}`}
					style={{ "--c": a.color }}
					aria-label={a.label}
					title={a.label}
					aria-pressed={value === a.value}
					onClick={() => onChange(a.value)}>
					<Icon name={a.icon} size={16} />
				</button>
			))}
			{ACCENTS.map((c) => (
				<button
					type="button"
					key={c}
					class={`swatch${value === c ? " on" : ""}`}
					style={{ "--c": c }}
					aria-label={t("editor.color_c", { c })}
					aria-pressed={value === c}
					onClick={() => onChange(c)}
				/>
			))}
			<ColorPop value={custom ? value : ""} active={custom} label={t("editor.other_accent_color")} onChange={(c) => c && onChange(c)} />
		</span>
	);
}

type Hsv = [number, number, number];

function toHsv(css: string): Hsv {
	const c = document.createElement("canvas").getContext("2d")!;
	c.fillStyle = css;
	c.fillRect(0, 0, 1, 1);
	const [r, g, b] = [...c.getImageData(0, 0, 1, 1).data].map((n) => n / 255);
	const max = Math.max(r, g, b),
		d = max - Math.min(r, g, b);
	const h = !d ? 0 : max === r ? ((g - b) / d + 6) % 6 : max === g ? (b - r) / d + 2 : (r - g) / d + 4;
	return [h * 60, max ? d / max : 0, max];
}

function toHex([h, s, v]: Hsv) {
	const f = (n: number) => {
		const k = (n + h / 60) % 6;
		return Math.round((v - v * s * Math.max(0, Math.min(k, 4 - k, 1))) * 255)
			.toString(16)
			.padStart(2, "0");
	};
	return `#${f(5)}${f(3)}${f(1)}`;
}

/** `none` is the way to have no colour of its own, under the code: transparent, or the colour of something else. `card` shows the name and the colour next to the swatch. */
type ColorProps = {
	value: string;
	onChange: (v: string) => void;
	active: boolean;
	label: string;
	card?: boolean;
	none?: { label: string; icon?: string; on: boolean; pick: () => void };
};

export function ColorPop({ value, onChange, active, label, card, none }: ColorProps) {
	const uid = useId().replace(/[^a-z0-9]/gi, "");
	const [hsv, setHsv] = useState<Hsv>(() => toHsv(value || "#c0392b"));
	const [text, setText] = useState(value);
	const sent = useRef(value);
	useEffect(() => {
		if (value === sent.current) return;
		sent.current = value;
		setText(value);
		if (value) setHsv(toHsv(value));
	}, [value]);
	const emit = (next: Hsv) => {
		const hex = toHex(next);
		setHsv(next);
		setText(hex);
		sent.current = hex;
		onChange(hex);
	};
	const [h, s, v] = hsv;
	const at = (e: PointerEvent) => {
		const r = (e.currentTarget as HTMLElement).getBoundingClientRect();
		const unit = (n: number) => Math.min(1, Math.max(0, n));
		emit([h, unit((e.clientX - r.left) / r.width), 1 - unit((e.clientY - r.top) / r.height)]);
	};
	const clear = none?.on && !none.icon;
	const fill = clear ? undefined : { background: value, "--c": value };
	return (
		<>
			{card ? (
				<button type="button" class="color-card" popovertarget={`col-${uid}`} style={{ anchorName: `--col-${uid}` }}>
					<span class={`swatch${clear ? " clear" : ""}`} style={fill} />
					<span class="color-card-text">
						<span>{label}</span>
						<span class="color-card-value">{none?.on ? none.label : value}</span>
					</span>
				</button>
			) : (
				<button
					type="button"
					class={`swatch pick${active ? " on" : ""}${clear ? " clear" : ""}`}
					title={label}
					aria-label={label}
					popovertarget={`col-${uid}`}
					style={{ anchorName: `--col-${uid}`, ...(active ? fill : {}) }}>
					{!active && <Icon name="plus" size={14} />}
				</button>
			)}
			<div id={`col-${uid}`} popover="auto" class="select-pop color-pop" style={{ positionAnchor: `--col-${uid}` }}>
				<div
					class="color-area"
					role="slider"
					tabIndex={0}
					aria-label={`${t("editor.saturation")}, ${t("editor.brightness")}`}
					aria-valuetext={toHex(hsv)}
					style={{ "--hue": `hsl(${h} 100% 50%)` }}
					onPointerDown={(e) => {
						e.currentTarget.setPointerCapture(e.pointerId);
						at(e);
					}}
					onPointerMove={(e) => e.buttons === 1 && at(e)}
					onKeyDown={(e) => {
						const move = ({ ArrowRight: [0.02, 0], ArrowLeft: [-0.02, 0], ArrowUp: [0, 0.02], ArrowDown: [0, -0.02] } as Record<string, number[]>)[e.key];
						if (move) {
							e.preventDefault();
							emit([h, Math.min(1, Math.max(0, s + move[0])), Math.min(1, Math.max(0, v + move[1]))]);
						}
					}}>
					<span class="color-dot" style={{ left: `${s * 100}%`, top: `${(1 - v) * 100}%`, background: toHex(hsv) }} />
				</div>
				<Track
					label={t("editor.hue")}
					value={h}
					min={0}
					max={359}
					step={4}
					onChange={(n) => emit([n, s, v])}
					background="linear-gradient(to right, #f00, #ff0, #0f0, #0ff, #00f, #f0f, #f00)"
				/>
				<input
					value={text}
					placeholder="#ffffff"
					spellcheck={false}
					aria-label={t("editor.color_code")}
					onInput={(e) => {
						const next = e.currentTarget.value.trim();
						setText(next);
						if (!next || !CSS.supports("color", next)) return;
						setHsv(toHsv(next));
						sent.current = next;
						onChange(next);
					}}
				/>
				{none && (
					<button type="button" class={`btn small color-none${none.on ? " on" : ""}`} aria-pressed={none.on} onClick={none.pick}>
						{none.icon ? <Icon name={none.icon} size={14} /> : <span class="swatch clear" />}
						{none.label}
					</button>
				)}
			</div>
		</>
	);
}
