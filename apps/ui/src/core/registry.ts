import { effect, signal } from "@preact/signals";
import htm from "htm";
import { h, type ComponentChildren, type ComponentType } from "preact";
import * as hooks from "preact/hooks";
import { Approval } from "../widgets/Approval";
import { Markdown } from "../widgets/Markdown";
import { locale, t } from "./i18n";
import { Icon } from "./icons";
import { useCoverGrid } from "./covers";
import { keyboard, TextField } from "./keyboard";
import { lookup, render, resolve, test } from "./logic";
import { numpad } from "./numpad";
import "./vnodes";
import {
	access,
	ambient,
	closeSheet,
	online as connected,
	deck,
	editing,
	goToPage,
	guess,
	hearSound,
	hearSpectrum,
	lent,
	live,
	now,
	openSheet,
	playSound,
	plugins,
	send,
	state,
	wakePlugin,
	type Notif,
	type Widget,
} from "./store";

export type WidgetProps = { w: Widget; data?: Record<string, unknown> };

const registry = new Map<string, ComponentType<WidgetProps>>();
export const registered = signal(0);

function guard(Widget: ComponentType<WidgetProps>): ComponentType<WidgetProps> {
	return (props) => {
		const [error] = hooks.useErrorBoundary((e) => console.error(`DashHub: the ${props.w.type} widget failed`, e));
		return error ? h("div", { class: "missing" }, h(Icon, { name: "alert", size: 22 }), h("span", null, t("hub.widget_failed"))) : h(Widget, props);
	};
}

export function registerWidget(type: string, component: ComponentType<WidgetProps>) {
	registry.set(type, guard(component));
	registered.value++;
}

export type FaceProps = {
	/** "idle" when nobody touches the screen, "lost" while the PC does not answer. */
	mode: "idle" | "lost";
	awake?: boolean;
	weather?: Record<string, any> | null;
	/** Pixels kept free at the top. */
	top?: number;
	/** While the pages come back in from the right: where their left side is, from 1 (still out) to 0. */
	edge?: () => number;
	/** What the screensaver shows too: the time, then the cards of the song and of the last notification. */
	time?: boolean;
	cards?: ComponentChildren[];
};
const faces = new Map<string, ComponentType<FaceProps>>();

/** What an extension shows on the whole screen, as a screensaver or while the PC does not answer. */
export function registerFace(plugin: string, component: ComponentType<FaceProps>) {
	faces.set(plugin, component);
	registered.value++;
}

export function faceFor(plugin: string) {
	registered.value;
	if (!faces.has(plugin)) void wakePlugin(plugin);
	return plugins.value.some((p) => p.id === plugin && p.enabled) ? faces.get(plugin) : undefined;
}

const openers = new Map<string, (params: any) => void>();

export function registerOpener(plugin: string, open: (params: any) => void) {
	openers.set(plugin, open);
}

export function openWith(plugin: string, params: any) {
	const open = openers.get(plugin);
	if (open) open(params);
	const waking = !open && wakePlugin(plugin);
	if (waking) void waking.then(() => openers.get(plugin)?.(params));
	return Boolean(open || waking);
}

export function openNotification(n: Notif) {
	if (n.page) {
		closeSheet();
		goToPage(n.page);
	}
	const open = Boolean(n.open && openWith(n.open.plugin, n.open.params));
	if (n.tap) void send(`/api/tap/${encodeURIComponent(String(n.id))}`);
	return Boolean(open || n.page || n.tap);
}

/** Its code stays loaded once an extension is turned off, but no longer its texts: only the catalogue may still draw it. */
export function widgetFor(type: string) {
	registered.value;
	const info = plugins.value.find((p) => p.id === String(type).split(".")[0]);
	if (info?.asleep && !registry.has(type)) void wakePlugin(info.id);
	return info && !info.enabled && !lent.value.includes(info.id) ? undefined : registry.get(type);
}

export const html = htm.bind(h);

// The public API of the extensions, described in docs/PLUGIN_API.md. A name in it is never removed.
(window as any).DashHub = {
	h,
	html,
	hooks,
	effect,
	Icon,
	Approval,
	Markdown,
	registerWidget,
	registerFace,
	state,
	live,
	deck,
	editing,
	ambient,
	resolve,
	render,
	test,
	lookup,
	t,
	locale,
	now,
	run: (w: Widget, action: string, params: Record<string, unknown> = {}) => send(`/api/do/${w.id}`, { do: action, ...params }),
	openSheet,
	closeSheet,
	keyboard,
	TextField,
	useCoverGrid,
	numpad,
	sound: playSound,
	registerOpener,
	openNotification,
	hearSound,
	hearSpectrum,
	guess,
	widgetFor,
	plugins,
	access,
	online: connected,
};
