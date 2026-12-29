import { effect, signal } from "@preact/signals";
import htm from "htm";
import { h, type ComponentType } from "preact";
import * as hooks from "preact/hooks";
import { Approval } from "../widgets/Approval";
import { Markdown } from "../widgets/Markdown";
import { ZONES } from "../widgets/clocks";
import { choices, DEFAULT_METRICS, statChoices } from "../widgets/measures";
import { locale, t } from "./i18n";
import { Icon } from "./icons";
import { useCoverGrid } from "./covers";
import { keyboard, TextField } from "./keyboard";
import { lookup, render, resolve, test } from "./logic";
import { numpad } from "./numpad";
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
	type Field,
	type Notif,
	type Widget,
	type WidgetMeta,
} from "./store";

export type WidgetProps = { w: Widget; data?: Record<string, unknown> };

const registry = new Map<string, ComponentType<WidgetProps>>();
export const registered = signal(0);

function guard(Widget: ComponentType<WidgetProps>): ComponentType<WidgetProps> {
	return (props) => {
		const [error] = hooks.useErrorBoundary((e) => console.error(`DashHub: the ${props.w.type} widget failed`, e));
		return error ? h("div", { class: "missing" }, h(Icon, { name: "alert", size: 22 }), h("span", null, t("editor.widget_failed"))) : h(Widget, props);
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

const text = (key: string, label: string, extra: Partial<Field> = {}): Field => ({ key, label, kind: "text", ...extra });
const bool = (key: string, label: string, value: boolean): Field => ({ key, label, kind: "bool", default: value });
const choice = (key: string, label: string, choices: [string, string][], value: string): Field => ({ key, label, kind: "select", choices, default: value });
const variant = (key: string, label: string, choices: [string, string][], value: string): Field => ({ key, label, kind: "variant", choices, default: value });

export const BACKGROUND: Field = {
	key: "bg",
	get label() {
		return t("editor.background_color");
	},
	kind: "bgcolor",
};

export const TILE_STYLE: Field[] = [
	{
		key: "opacity",
		get label() {
			return t("editor.tile_opacity");
		},
		kind: "select",
		default: "",
		get choices(): [string, string][] {
			return [
				["", t("editor.style_like_theme")],
				["1", t("editor.tile_opacity_solid")],
				["0.85", "85 %"],
				["0.7", "70 %"],
				["0.5", "50 %"],
				["0.3", "30 %"],
				["0.15", "15 %"],
				["0", t("editor.tile_opacity_none")],
			];
		},
	} as Field,
	{
		key: "corners",
		get label() {
			return t("editor.tile_corners");
		},
		kind: "select",
		default: "",
		get choices(): [string, string][] {
			return [
				["", t("editor.style_like_theme")],
				["0", t("editor.corners_square")],
				["6", t("editor.corners_small")],
				["14", t("editor.corners_medium")],
				["24", t("editor.corners_large")],
			];
		},
	} as Field,
];

export const INK: Field[] = [
	{
		key: "textColor",
		get label() {
			return t("editor.text_color");
		},
		kind: "inkcolor",
	},
	{
		key: "iconColor",
		get label() {
			return t("editor.icon_color");
		},
		kind: "inkcolor",
	},
];

export const PHOTO_DIM = 0.35;
export const BACKGROUND_PHOTO: Field[] = [
	{
		key: "bgImage",
		get label() {
			return t("editor.background_photo");
		},
		kind: "image",
	},
	{
		key: "bgDim",
		get label() {
			return t("editor.photo_dim");
		},
		kind: "range",
		default: PHOTO_DIM,
		min: 0,
		max: 0.8,
		step: 0.05,
		percent: true,
		when: "bgImage",
	} as Field,
];

export const TEXT_SIZES: Record<string, number> = { s: 0.85, m: 1, l: 1.2, xl: 1.45 };
export const TEXT_SIZE: Field = {
	key: "textSize",
	get label() {
		return t("hub.text_size");
	},
	kind: "select",
	default: "m",
	get choices(): [string, string][] {
		return [
			["s", t("hub.small_2")],
			["m", t("hub.normal")],
			["l", t("hub.large_2")],
			["xl", t("hub.extra_large")],
		];
	},
};

export const TEXT_FIT: Field = {
	key: "textFit",
	get label() {
		return t("hub.text_fit");
	},
	get help() {
		return t("hub.text_fit_help");
	},
	kind: "bool",
	default: true,
} as Field;

const LIST: Field = { key: "path", label: "hub.list_variable", kind: "path", help: "hub.list_variable_help" };
const LABEL_KEY = text("labelKey", "hub.label_field", { help: "hub.label_field_help" });
const VALUE_KEY = text("valueKey", "hub.value_field", { help: "hub.value_field_help" });
const FORMAT = choice(
	"format",
	"hub.number_format",
	[
		["compact", "hub.format_compact"],
		["full", "hub.format_full"],
		["percent", "hub.format_percent"],
		["duration", "hub.format_duration"],
	],
	"compact"
);
const UNIT = text("unit", "hub.unit");

export const SHOW_WHEN: Field = {
	key: "showWhen",
	get label() {
		return t("hub.show_only_if");
	},
	kind: "condition",
};

export const GIVE_TO = {
	...choice(
		"giveTo",
		"editor.space_goes_to",
		[
			["", "editor.space_auto"],
			["left", "editor.space_left"],
			["right", "editor.space_right"],
			["above", "editor.space_above"],
			["below", "editor.space_below"],
		],
		""
	),
	help: "editor.space_goes_to_help",
};

const HTML_EXAMPLE = `<div style="display:grid;place-content:center;height:100%;text-align:center">
  <b id="time" style="font:500 40px system-ui"></b>
  <span id="song" style="color:var(--text-2)"></span>
</div>
<script>
  const tick = () => time.textContent = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  tick();
  setInterval(tick, 1000);
  dashhub.on((s) => song.textContent = s["media.title"] ?? "");
</script>
`;

export const CORE_WIDGETS: WidgetMeta[] = [
	{
		type: "button",
		label: "hub.empty_button",
		icon: "app",
		w: 2,
		h: 2,
		fields: [
			{ key: "labels", label: "hub.text", kind: "labels", help: "hub.you_can_add_a_variable_for" },
			bool("showLabel", "hub.show_text", true),
			{ key: "icon", label: "editor.icon", kind: "icon" },
			{ key: "iconOn", label: "hub.icon_when_on", kind: "icon" },
			choice(
				"iconSize",
				"hub.icon_size",
				[
					["s", "hub.small"],
					["m", "hub.medium"],
					["l", "hub.large"],
					["fill", "hub.image_fills_the_key"],
				],
				"m"
			),
			{
				...choice(
					"iconFit",
					"hub.image_fit",
					[
						["cover", "hub.image_fit_cover"],
						["contain", "hub.image_fit_contain"],
					],
					"cover"
				),
				when: "iconSize=fill",
			},
			{ key: "bgOn", label: "hub.background_color_when_on", kind: "bgcolor", source: "on" },
			{ key: "textColorOn", label: "hub.text_color_when_on", kind: "inkcolor" },
			{ key: "iconColorOn", label: "hub.icon_color_when_on", kind: "inkcolor" },
			{ key: "actions", label: "hub.on_tap", kind: "actions" },
			{ key: "holdActions", label: "hub.on_long_press", kind: "actions" },
			{
				key: "holdTime",
				label: "hub.long_press_duration",
				kind: "range",
				default: 0.6,
				min: 0.3,
				max: 3,
				step: 0.1,
				plus: "s",
				help: "hub.how_long_to_keep_your_finger",
			} as Field,
			{ key: "doubleActions", label: "hub.on_double_tap", kind: "actions" },
			...(["confirm", "holdConfirm", "doubleConfirm"] as const).map((key) =>
				choice(
					key,
					"hub.before_it_runs",
					[
						["none", "hub.confirm_none"],
						["tap", "hub.confirm_tap"],
						["pin", "hub.confirm_pin"],
					],
					"none"
				)
			),
			{ key: "rules", label: "hub.states", kind: "rules" },
			bool("cycle", "hub.next_state_on_each_tap", false),
		],
	},
	{
		type: "slider",
		label: "editor.slider",
		icon: "sliders",
		w: 2,
		h: 6,
		fields: [
			{ key: "control", label: "hub.setting", kind: "control" },
			text("label", "hub.text"),
			{ key: "icon", label: "editor.icon", kind: "icon" },
			variant(
				"design",
				"hub.style",
				[
					["fill", "hub.fill_the_tile_fills_up"],
					["glass", "hub.glass_graduated_rail_and_value_bubble"],
					["rail", "hub.thin_rail_a_line_and_a"],
					["seg", "hub.segments_level_bars"],
					["knob", "hub.knob"],
				],
				"fill"
			),
			{
				...choice(
					"direction",
					"hub.direction",
					[
						["auto", "hub.based_on_tile_shape"],
						["v", "hub.vertical"],
						["h", "hub.horizontal"],
					],
					"auto"
				),
				when: "design=fill|glass|rail|seg",
			},
			bool("showValue", "hub.show_percentage", true),
			{ ...bool("swipePages", "hub.swipe_sideways_changes_page", true), when: "direction=auto|v" },
		],
	},
	{
		type: "clock",
		label: "hub.clock",
		icon: "clock",
		w: 4,
		h: 2,
		fields: [
			variant(
				"design",
				"hub.style",
				[
					["digital", "hub.clock_digital"],
					["analog", "hub.clock_analog"],
					["hour", "hub.clock_hour"],
					["words", "hub.clock_words"],
					["binary", "hub.clock_binary"],
				],
				"digital"
			),
			choice("zone", "hub.time_zone", [["", "hub.local_time"], ...ZONES], ""),
			text("label", "hub.place_name", { help: "hub.place_name_help" }),
			bool("seconds", "hub.show_seconds", false),
			bool("date", "hub.show_date", true),
			choice(
				"hours",
				"hub.format",
				[
					["", "hub.format_general"],
					["24", "hub.24_hour"],
					["12", "hub.12_hour"],
				],
				""
			),
		],
	},
	{
		type: "worldclock",
		label: "hub.world_clock",
		icon: "globe",
		w: 4,
		h: 4,
		fields: [
			{ key: "zones", label: "hub.cities", kind: "multi", choices: ZONES, default: ["Europe/London", "America/New_York", "Asia/Tokyo"] },
			choice(
				"hours",
				"hub.format",
				[
					["", "hub.format_general"],
					["24", "hub.24_hour"],
					["12", "hub.12_hour"],
				],
				""
			),
		],
	},
	{
		type: "gallery",
		label: "hub.gallery",
		icon: "image",
		w: 4,
		h: 4,
		keywords: ["hub.gallery_keywords"],
		fields: [
			choice(
				"source",
				"hub.gallery_source",
				[
					["photos", "hub.gallery_source_photos"],
					["folder", "hub.gallery_source_folder"],
				],
				"photos"
			),
			{ key: "photos", label: "hub.gallery_photos", kind: "images", default: [], when: "source=photos" },
			{ key: "folder", label: "hub.gallery_folder", kind: "folder", help: "hub.gallery_folder_help", when: "source=folder" },
			variant(
				"design",
				"hub.style",
				[
					["slideshow", "hub.gallery_slideshow"],
					["single", "hub.gallery_single"],
					["grid", "hub.gallery_grid"],
					["carousel", "hub.gallery_carousel"],
				],
				"slideshow"
			),
			{
				key: "every",
				label: "hub.gallery_every",
				kind: "range",
				default: 10,
				min: 3,
				max: 120,
				step: 1,
				plus: "s",
				when: "design=slideshow|grid",
			} as Field,
			{
				...choice(
					"effect",
					"hub.gallery_effect",
					[
						["fade", "hub.gallery_fade"],
						["slide", "hub.gallery_slide"],
						["zoom", "hub.gallery_zoom"],
					],
					"fade"
				),
				when: "design=slideshow",
			},
			choice(
				"fit",
				"hub.gallery_fit",
				[
					["cover", "hub.gallery_fill"],
					["contain", "hub.gallery_whole"],
				],
				"cover"
			),
			{ ...bool("shuffle", "hub.gallery_shuffle", false), help: "hub.gallery_shuffle_help" },
		],
	},
	{
		type: "stack",
		label: "hub.stack",
		icon: "layers",
		w: 4,
		h: 4,
		keywords: ["hub.stack_keywords"],
		fields: [
			variant(
				"mode",
				"hub.stack_mode",
				[
					["swipe", "hub.stack_swipe"],
					["rotate", "hub.stack_rotate"],
					["first", "hub.stack_first"],
				],
				"swipe"
			),
			{ key: "every", label: "hub.stack_every", kind: "range", default: 8, min: 2, max: 120, step: 1, plus: "s", when: "mode=rotate" } as Field,
		],
	},
	{
		type: "video",
		label: "hub.video",
		icon: "video",
		w: 4,
		h: 3,
		keywords: ["hub.video_keywords"],
		fields: [
			{ key: "ffmpeg", label: "hub.video", kind: "videostatus" },
			choice(
				"source",
				"hub.gallery_source",
				[
					["videos", "hub.video_source_videos"],
					["folder", "hub.gallery_source_folder"],
				],
				"videos"
			),
			{ key: "videos", label: "hub.video_videos", kind: "videos", default: [], when: "source=videos" },
			{ key: "folder", label: "hub.gallery_folder", kind: "folder", help: "hub.video_folder_help", when: "source=folder" },
			variant(
				"design",
				"hub.style",
				[
					["one", "hub.video_one"],
					["playlist", "hub.video_playlist"],
				],
				"one"
			),
			choice(
				"fit",
				"hub.gallery_fit",
				[
					["cover", "hub.gallery_fill"],
					["contain", "hub.video_whole"],
				],
				"cover"
			),
			{ ...bool("shuffle", "hub.gallery_shuffle", false), help: "hub.video_shuffle_help" },
			{ ...bool("sound", "hub.video_sound", false), help: "hub.video_sound_help" },
		],
	},
	{
		type: "timer",
		label: "hub.timer",
		icon: "clock",
		w: 4,
		h: 2,
		fields: [
			text("label", "hub.title"),
			choice(
				"mode",
				"hub.mode",
				[
					["down", "hub.countdown"],
					["up", "hub.stopwatch"],
					["date", "hub.until_a_date"],
				],
				"down"
			),
			{ key: "minutes", label: "hub.duration_in_minutes", kind: "number", default: 5, help: "hub.timer_hold_help", when: "mode=down|up" },
			{ key: "until", label: "hub.date_and_time", kind: "datetime", help: "hub.until_help", when: "mode=date" },
			{ key: "startSound", label: "hub.sound_at_the_start", kind: "sound", default: "", when: "mode=down|up" },
			{ key: "sound", label: "hub.sound_at_the_end", kind: "sound", default: "", when: "mode=down|up" },
			{ key: "soundWhere", label: "hub.sound_plays_on", kind: "remote", url: "/api/admin/speakers", default: "screens", when: "mode=down|up" },
		],
	},
	{
		type: "pomodoro",
		label: "hub.pomodoro",
		icon: "timer",
		w: 4,
		h: 2,
		fields: [
			{ key: "work", label: "hub.focus_length", kind: "number", default: 25, help: "hub.pomodoro_hold_help" },
			{ key: "rest", label: "hub.break_length", kind: "number", default: 5 },
			{ key: "long", label: "hub.long_break_length", kind: "number", default: 15 },
			{ key: "rounds", label: "hub.rounds_before_a_long_break", kind: "number", default: 4 },
			{ key: "sound", label: "hub.sound_at_each_switch", kind: "sound", default: "chime" },
		],
	},
	{
		type: "value",
		label: "editor.value_2",
		icon: "type",
		w: 2,
		h: 2,
		fields: [
			text("label", "hub.title"),
			{ key: "icon", label: "editor.icon", kind: "icon" },
			text("text", "hub.text", { default: "{system.cpu} %", help: "hub.put_a_variable_in_curly_braces" }),
			bool("fit", "hub.fit_the_text_to_the_tile", true),
		],
	},
	{
		type: "gauge",
		label: "hub.gauge",
		icon: "battery",
		w: 4,
		h: 2,
		fields: [
			text("label", "hub.title"),
			{ key: "path", label: "hub.variable", kind: "path", default: "system.cpu" },
			{ key: "max", label: "hub.maximum_value", kind: "number", default: 100 },
			text("unit", "hub.unit", { default: "%" }),
			{ key: "alert", label: "hub.turn_red_at_of_maximum", kind: "number", default: 85 },
		],
	},
	{
		type: "graph",
		label: "hub.graph",
		icon: "sliders",
		w: 4,
		h: 2,
		fields: [
			text("label", "hub.title"),
			{ key: "path", label: "hub.tracked_variable", kind: "path", default: "system.cpu" },
			{ key: "max", label: "hub.maximum_value", kind: "number", default: 100 },
			text("unit", "hub.unit", { default: "%" }),
		],
	},
	{
		type: "stat",
		label: "hub.stat",
		icon: "pulse",
		w: 4,
		h: 2,
		fields: [
			text("label", "hub.title"),
			{ key: "icon", label: "editor.icon", kind: "icon" },
			{ key: "path", label: "hub.variable", kind: "path", help: "hub.stat_path_help" },
			FORMAT,
			UNIT,
			{ key: "compare", label: "hub.compare_with", kind: "path", help: "hub.compare_with_help" },
			bool("invert", "hub.lower_is_better", false),
			{ key: "trend", label: "hub.trend_list", kind: "path", help: "hub.trend_list_help" },
			text("trendKey", "hub.trend_value_field"),
		],
	},
	{
		type: "linechart",
		label: "hub.line_chart",
		icon: "line-chart",
		w: 8,
		h: 4,
		fields: [
			text("label", "hub.title"),
			{ key: "icon", label: "editor.icon", kind: "icon" },
			{ ...LIST, default: "weather.hours" },
			{ ...LABEL_KEY, default: "time" },
			text("valueKey", "hub.value_fields", { default: "temp", help: "hub.value_fields_help" }),
			text("names", "hub.series_names", { help: "hub.series_names_help" }),
			bool("area", "hub.fill_under_the_line", true),
			FORMAT,
			UNIT,
		],
	},
	{
		type: "barchart",
		label: "hub.bar_chart",
		icon: "chart",
		w: 6,
		h: 4,
		fields: [
			text("label", "hub.title"),
			{ key: "icon", label: "editor.icon", kind: "icon" },
			{ ...LIST, default: "weather.days" },
			{ ...LABEL_KEY, default: "date" },
			{ ...VALUE_KEY, default: "high" },
			{ key: "max", label: "hub.bars_shown", kind: "number", default: 30, help: "hub.bars_shown_help" },
			FORMAT,
			UNIT,
		],
	},
	{
		type: "piechart",
		label: "hub.pie_chart",
		icon: "pie-chart",
		w: 6,
		h: 4,
		fields: [
			text("label", "hub.title"),
			LIST,
			LABEL_KEY,
			VALUE_KEY,
			{ key: "max", label: "hub.slices_shown", kind: "number", default: 5, help: "hub.slices_shown_help" },
			bool("donut", "hub.donut", true),
			FORMAT,
		],
	},
	{
		type: "ranking",
		label: "hub.ranking",
		icon: "ranking",
		w: 4,
		h: 4,
		fields: [
			text("label", "hub.title"),
			LIST,
			LABEL_KEY,
			VALUE_KEY,
			{ key: "max", label: "hub.rows_shown", kind: "number", default: 5 },
			bool("share", "hub.show_the_share", true),
			FORMAT,
			UNIT,
		],
	},
	{
		type: "funnel",
		label: "hub.funnel",
		icon: "funnel",
		w: 4,
		h: 4,
		fields: [
			text("label", "hub.title"),
			{ ...LIST, help: "hub.funnel_help" },
			LABEL_KEY,
			VALUE_KEY,
			{ key: "max", label: "hub.steps_shown", kind: "number", default: 8 },
			bool("share", "hub.show_the_share", true),
			FORMAT,
			UNIT,
		],
	},
	{
		type: "heatmap",
		label: "editor.calendar_heatmap",
		icon: "calendar",
		w: 8,
		h: 3,
		fields: [
			text("label", "hub.title"),
			{ key: "icon", label: "editor.icon", kind: "icon" },
			{ ...LIST, help: "hub.heatmap_help" },
			{ ...LABEL_KEY, label: "hub.date_field", default: "day" },
			VALUE_KEY,
			{ key: "weeks", label: "hub.weeks_shown", kind: "number", default: 16 },
			FORMAT,
			UNIT,
		],
	},
	{
		type: "goal",
		label: "hub.goal",
		icon: "target",
		w: 4,
		h: 2,
		fields: [
			text("label", "hub.title"),
			{ key: "icon", label: "editor.icon", kind: "icon" },
			{ key: "path", label: "hub.variable", kind: "path" },
			{ key: "goal", label: "hub.goal_value", kind: "number", default: 1000 },
			FORMAT,
			UNIT,
		],
	},
	{
		type: "rings",
		label: "editor.pc_load_rings",
		icon: "cpu",
		w: 4,
		h: 2,
		fields: [
			{ key: "metrics", label: "hub.metrics_shown", kind: "multi", default: DEFAULT_METRICS, choicesFrom: choices, help: "hub.each_graphics_card_each_disk_and" },
			variant(
				"design",
				"hub.layout",
				[
					["ring", "hub.compact_ring"],
					["card", "hub.card_title_large_ring_and_number"],
				],
				"ring"
			),
		],
	},
	{
		type: "text",
		label: "hub.text",
		icon: "type",
		w: 4,
		h: 2,
		fields: [
			text("text", "hub.text", { kind: "textarea", help: "hub.a_note_a_title_or_variables" }),
			choice(
				"size",
				"hub.size",
				[
					["s", "hub.small_2"],
					["m", "hub.medium_2"],
					["l", "hub.large_2"],
				],
				"m"
			),
			choice(
				"align",
				"hub.alignment",
				[
					["left", "hub.left"],
					["center", "hub.centered"],
				],
				"left"
			),
		],
	},
	{
		type: "web",
		label: "hub.web_page",
		icon: "globe",
		w: 6,
		h: 4,
		fields: [
			text("url", "hub.web_address", { help: "hub.web_address_help" }),
			{ key: "zoom", label: "hub.zoom_percent", kind: "number", default: 100 },
			{ key: "reload", label: "hub.reload_every_minutes", kind: "number", default: 0, help: "hub.reload_help" },
			bool("interactive", "hub.touch_the_page", true),
		],
	},
	{
		type: "html",
		label: "hub.custom_html",
		icon: "window",
		w: 4,
		h: 4,
		fields: [
			text("html", "hub.html_code", { kind: "code", default: HTML_EXAMPLE, help: "hub.html_code_help" }),
			{ key: "settings", label: "hub.html_settings", kind: "htmlsettings" },
			{ key: "paths", label: "hub.html_paths", kind: "htmlpaths", help: "hub.html_paths_help" },
			{ key: "needs", label: "hub.html_needs", kind: "htmlneeds", help: "hub.html_needs_help" },
			{ key: "os", label: "hub.html_os", kind: "htmlos", help: "hub.html_os_help" },
			{ key: "summary", label: "hub.html_summary", kind: "htmllisting", help: "hub.html_listing_help" },
			{ key: "actions", label: "hub.html_actions", kind: "htmlactions", help: "hub.html_actions_help" },
			bool("transparent", "hub.html_transparent", false),
		],
	},
];

export const translateField = (f: Field): Field => ({
	...f,
	label: t(f.label),
	...(f.help && { help: t(f.help) }),
	...(f.choices && { choices: f.choices.map(([value, label]): [any, string] => [value, t(label)]) }),
});

// The server only knows the fixed list, the hub lists each disk, graphics card and network card it sees.
const liveStats = (m: WidgetMeta): WidgetMeta =>
	m.type !== "system.stats"
		? m
		: {
				...m,
				fields: m.fields.map((f) => (f.key === "metrics" ? { ...f, choicesFrom: statChoices, help: t("hub.each_disk_graphics_card_and_network") } : f)),
			};

// A dial of a Stream Deck. Every page holds one per dial, so the library never offers it.
const DIAL: WidgetMeta = {
	type: "dial",
	label: "streamdeck.dial",
	icon: "sliders",
	w: 2,
	h: 1,
	fields: [
		choice(
			"mode",
			"streamdeck.dial_job",
			[
				["follow", "streamdeck.dial_follow"],
				["control", "streamdeck.dial_control"],
				["media", "streamdeck.dial_media"],
				["pages", "streamdeck.dial_pages"],
				["actions", "streamdeck.dial_actions"],
			],
			"follow"
		),
		{ key: "control", label: "hub.setting", kind: "control", when: "mode=control" },
		text("label", "hub.text", { when: "mode=control|actions" }),
		{ key: "icon", label: "editor.icon", kind: "icon", when: "mode=control|actions" },
	],
};

export function allWidgets(): WidgetMeta[] {
	const core = [...CORE_WIDGETS, DIAL].map((m) => ({ ...m, label: t(m.label), fields: m.fields.map(translateField) }));
	return [...core, ...plugins.value.flatMap((p) => p.widgets).map(liveStats)];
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
