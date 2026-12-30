import { clockTime, hourMinute, locale, t } from "../core/i18n";
import { resolve } from "../core/logic";
import type { WidgetProps } from "../core/registry";
import { live as state } from "../core/store";
import { Empty } from "./core";

export const read = (path?: string, data?: WidgetProps["data"]) => (path ? resolve(data ?? state.value, path) : undefined);

export function format(n: number | null | undefined, how = "compact", unit = "") {
	if (n === null || n === undefined || Number.isNaN(n)) return "…";
	const loc = locale();
	let text: string;
	if (how === "percent") text = (n / 100).toLocaleString(loc, { style: "percent", maximumFractionDigits: 1 });
	else if (how === "duration") {
		const s = Math.round(n),
			h = Math.floor(s / 3600),
			m = Math.floor((s % 3600) / 60);
		text = h ? t("hub.n_h_m", { h, m }) : m ? t("hub.n_min_s", { m, s: s % 60 }) : t("hub.n_s", { s });
	} else if (how === "minutes") {
		const m = Math.floor(Math.round(n) / 60),
			h = Math.floor(m / 60);
		text = h ? (m % 60 ? t("hub.n_h_m", { h, m: m % 60 }) : t("hub.n_h", { h })) : m || n <= 0 ? t("hub.n_min", { m }) : t("hub.under_a_minute");
	} else if (how === "full") text = n.toLocaleString(loc, { maximumFractionDigits: 2 });
	else text = n.toLocaleString(loc, { notation: "compact", maximumFractionDigits: Math.abs(n) < 1000 ? 2 : 1 });
	if (how === "duration" || how === "minutes") text = text.replace(/(\d) /g, "$1\u00a0");
	return unit ? `${text}\u00a0${unit}` : text;
}

export function nice(label: string): string {
	if (/^([01]\d|2[0-3]):[0-5]\d$/.test(label)) return clockTime(label);
	if (!/^\d{4}-\d{2}-\d{2}/.test(label)) return label;
	const at = /T\d{2}:\d{2}/.test(label) && !label.includes("T00:00") ? new Date(label) : null;
	if (at && !Number.isNaN(at.getTime())) return at.toDateString() === new Date().toDateString() ? hourMinute(at) : `${nice(label.slice(0, 10))} ${hourMinute(at)}`;
	const d = new Date(`${label.slice(0, 10)}T12:00:00`);
	return Number.isNaN(d.getTime()) ? label : d.toLocaleDateString(locale(), { day: "numeric", month: "short" });
}

export function noData(w: WidgetProps["w"]) {
	const failed = w.path?.startsWith("api.") && state.value.api_status?.[w.path.split(".")[1]];
	if (failed && !failed.ok) return <Empty icon="alert" title={t("hub.api_request_failed")} hint={failed.error} />;
	return <Empty icon="chart" title={t("hub.no_data_yet")} hint={t("hub.choose_a_list_variable")} />;
}
