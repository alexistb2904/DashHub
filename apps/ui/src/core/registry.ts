import { effect, signal } from "@preact/signals";
import htm from "htm";
import { h, type ComponentType } from "preact";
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
	lent,
	live,
	now,
	openSheet,
	playSound,
	plugins,
	send,
	state,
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

const openers = new Map<string, (params: any) => void>();

export function registerOpener(plugin: string, open: (params: any) => void) {
	openers.set(plugin, open);
}

export function openWith(plugin: string, params: any) {
	const open = openers.get(plugin);
	open?.(params);
	return Boolean(open);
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
	guess,
	widgetFor,
	plugins,
	access,
	online: connected,
};
