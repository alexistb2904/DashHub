import { locale, t } from "./i18n";
import { effect, signal } from "@preact/signals";
import htm from "htm";
import { h, type ComponentType } from "preact";
import * as hooks from "preact/hooks";
import { Icon } from "./icons";
import { Approval, Markdown } from "../widgets/Approval";
import { keyboard, TextField } from "./keyboard";
import { numpad } from "./numpad";
import { lookup, render, resolve, test } from "./logic";
import { choices, DEFAULT_METRICS, statChoices } from "../widgets/measures";
import { ZONES } from "../widgets/clocks";
import { access, ambient, closeSheet, deck, editing, online as connected, goToPage, guess, now, openSheet, playSound, plugins, send, state, type Field, type Notif, type Widget, type WidgetMeta } from "./store";

export type WidgetProps = { w: Widget; data?: Record<string, unknown> };

const registry = new Map<string, ComponentType<WidgetProps>>();
export const registered = signal(0); 

// One widget that throws must not take the whole page down with it.
function guard(Widget: ComponentType<WidgetProps>): ComponentType<WidgetProps> {
  return (props) => {
    const [error] = hooks.useErrorBoundary((e) => console.error(`DashHub: the ${props.w.type} widget failed`, e));
    return error
      ? h("div", { class: "missing" }, h(Icon, { name: "alert", size: 22 }), h("span", null, t("editor.widget_failed")))
      : h(Widget, props);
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

export function openNotification(n: Notif) {
  const open = n.open && openers.get(n.open.plugin);
  if (n.page) {
    closeSheet();
    goToPage(n.page);
  }
  if (open) open(n.open!.params);
  if (n.tap) void send(`/api/tap/${encodeURIComponent(String(n.id))}`);
  return Boolean(open || n.page || n.tap);
}

export function widgetFor(type: string) {
  registered.value; 
  return registry.get(type);
}

const text = (key: string, label: string, extra: Partial<Field> = {}): Field => ({ key, label, kind: "text", ...extra });
const bool = (key: string, label: string, value: boolean): Field => ({ key, label, kind: "bool", default: value });
const choice = (key: string, label: string, choices: [string, string][], value: string): Field => ({ key, label, kind: "select", choices, default: value });
const variant = (key: string, label: string, choices: [string, string][], value: string): Field => ({ key, label, kind: "variant", choices, default: value });

export const BACKGROUND: Field = { key: "bg", get label() { return t("editor.background_color"); }, kind: "bgcolor" };

export const TEXT_SIZES: Record<string, number> = { s: 0.85, m: 1, l: 1.2, xl: 1.45 };
export const TEXT_SIZE: Field = {
  key: "textSize", get label() { return t("hub.text_size"); }, kind: "select", default: "m",
  get choices(): [string, string][] { return [["s", t("hub.small_2")], ["m", t("hub.normal")], ["l", t("hub.large_2")], ["xl", t("hub.extra_large")]]; },
};

const LIST: Field = { key: "path", label: "hub.list_variable", kind: "path", help: "hub.list_variable_help" };
const LABEL_KEY = text("labelKey", "hub.label_field", { help: "hub.label_field_help" });
const VALUE_KEY = text("valueKey", "hub.value_field", { help: "hub.value_field_help" });
const FORMAT = choice("format", "hub.number_format", [["compact", "hub.format_compact"], ["full", "hub.format_full"],
  ["percent", "hub.format_percent"], ["duration", "hub.format_duration"]], "compact");
const UNIT = text("unit", "hub.unit");

export const SHOW_WHEN: Field = { key: "showWhen", get label() { return t("hub.show_only_if"); }, kind: "condition" };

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
    type: "button", label: "hub.empty_button", icon: "app", w: 2, h: 2,
    fields: [
      { key: "labels", label: "hub.text", kind: "labels", help: "hub.you_can_add_a_variable_for" },
      bool("showLabel", "hub.show_text", true),
      { key: "icon", label: "editor.icon", kind: "icon" },
      { key: "iconOn", label: "hub.icon_when_on", kind: "icon" },
      choice("iconSize", "hub.icon_size", [["s", "hub.small"], ["m", "hub.medium"], ["l", "hub.large"], ["fill", "hub.image_fills_the_key"]], "m"),
      { key: "bgOn", label: "hub.background_color_when_on", kind: "bgcolor", source: "on" },
      { key: "actions", label: "hub.on_tap", kind: "actions" },
      { key: "holdActions", label: "hub.on_long_press", kind: "actions" },
      { key: "holdTime", label: "hub.long_press_duration", kind: "range", default: 0.6, min: 0.3, max: 3, step: 0.1, plus: "s",
        help: "hub.how_long_to_keep_your_finger" } as Field,
      { key: "doubleActions", label: "hub.on_double_tap", kind: "actions" },
      { key: "rules", label: "hub.states", kind: "rules" },
      bool("cycle", "hub.next_state_on_each_tap", false),
    ],
  },
  {
    type: "slider", label: "editor.slider", icon: "sliders", w: 2, h: 6,
    fields: [
      { key: "control", label: "hub.setting", kind: "control" },
      text("label", "hub.text"),
      { key: "icon", label: "editor.icon", kind: "icon" },
      variant("design", "hub.style", [["fill", "hub.fill_the_tile_fills_up"], ["glass", "hub.glass_graduated_rail_and_value_bubble"],
        ["rail", "hub.thin_rail_a_line_and_a"], ["seg", "hub.segments_level_bars"]], "fill"),
      choice("direction", "hub.direction", [["auto", "hub.based_on_tile_shape"], ["v", "hub.vertical"], ["h", "hub.horizontal"]], "auto"),
      bool("showValue", "hub.show_percentage", true),
    ],
  },
  {
    type: "clock", label: "hub.clock", icon: "clock", w: 4, h: 2,
    fields: [
      variant("design", "hub.style", [["digital", "hub.clock_digital"], ["analog", "hub.clock_analog"], ["hour", "hub.clock_hour"],
        ["words", "hub.clock_words"], ["binary", "hub.clock_binary"]], "digital"),
      choice("zone", "hub.time_zone", [["", "hub.local_time"], ...ZONES], ""),
      text("label", "hub.place_name", { help: "hub.place_name_help" }),
      bool("seconds", "hub.show_seconds", false),
      bool("date", "hub.show_date", true),
      choice("hours", "hub.format", [["24", "hub.24_hour"], ["12", "hub.12_hour"]], "24"),
    ],
  },
  {
    type: "worldclock", label: "hub.world_clock", icon: "globe", w: 4, h: 4,
    fields: [
      { key: "zones", label: "hub.cities", kind: "multi", choices: ZONES, default: ["Europe/London", "America/New_York", "Asia/Tokyo"] },
      choice("hours", "hub.format", [["24", "hub.24_hour"], ["12", "hub.12_hour"]], "24"),
    ],
  },
  {
    type: "timer", label: "hub.timer", icon: "clock", w: 4, h: 2,
    fields: [
      text("label", "hub.title"),
      choice("mode", "hub.mode", [["down", "hub.countdown"], ["up", "hub.stopwatch"]], "down"),
      { key: "minutes", label: "hub.duration_in_minutes", kind: "number", default: 5, help: "hub.timer_hold_help" },
      { key: "startSound", label: "hub.sound_at_the_start", kind: "sound", default: "" },
      { key: "sound", label: "hub.sound_at_the_end", kind: "sound", default: "" },
      { key: "soundWhere", label: "hub.sound_plays_on", kind: "remote", url: "/api/admin/speakers", default: "screens" },
    ],
  },
  {
    type: "pomodoro", label: "hub.pomodoro", icon: "timer", w: 4, h: 2,
    fields: [
      { key: "work", label: "hub.focus_length", kind: "number", default: 25, help: "hub.pomodoro_hold_help" },
      { key: "rest", label: "hub.break_length", kind: "number", default: 5 },
      { key: "long", label: "hub.long_break_length", kind: "number", default: 15 },
      { key: "rounds", label: "hub.rounds_before_a_long_break", kind: "number", default: 4 },
      { key: "sound", label: "hub.sound_at_each_switch", kind: "sound", default: "chime" },
    ],
  },
  {
    type: "value", label: "editor.value_2", icon: "type", w: 2, h: 2,
    fields: [
      text("label", "hub.title"),
      { key: "icon", label: "editor.icon", kind: "icon" },
      text("text", "hub.text", { default: "{system.cpu} %", help: "hub.put_a_variable_in_curly_braces" }),
      bool("fit", "hub.fit_the_text_to_the_tile", true),
    ],
  },
  {
    type: "gauge", label: "hub.gauge", icon: "battery", w: 4, h: 2,
    fields: [
      text("label", "hub.title"),
      { key: "path", label: "hub.variable", kind: "path", default: "system.cpu" },
      { key: "max", label: "hub.maximum_value", kind: "number", default: 100 },
      text("unit", "hub.unit", { default: "%" }),
      { key: "alert", label: "hub.turn_red_at_of_maximum", kind: "number", default: 85 },
    ],
  },
  {
    type: "graph", label: "hub.graph", icon: "sliders", w: 4, h: 2,
    fields: [
      text("label", "hub.title"),
      { key: "path", label: "hub.tracked_variable", kind: "path", default: "system.cpu" },
      { key: "max", label: "hub.maximum_value", kind: "number", default: 100 },
      text("unit", "hub.unit", { default: "%" }),
    ],
  },
  {
    type: "stat", label: "hub.stat", icon: "pulse", w: 4, h: 2,
    fields: [
      text("label", "hub.title"),
      { key: "icon", label: "editor.icon", kind: "icon" },
      { key: "path", label: "hub.variable", kind: "path", help: "hub.stat_path_help" },
      FORMAT, UNIT,
      { key: "compare", label: "hub.compare_with", kind: "path", help: "hub.compare_with_help" },
      bool("invert", "hub.lower_is_better", false),
      { key: "trend", label: "hub.trend_list", kind: "path", help: "hub.trend_list_help" },
      text("trendKey", "hub.trend_value_field"),
    ],
  },
  {
    type: "linechart", label: "hub.line_chart", icon: "line-chart", w: 8, h: 4,
    fields: [
      text("label", "hub.title"),
      { key: "icon", label: "editor.icon", kind: "icon" },
      { ...LIST, default: "weather.hours" },
      { ...LABEL_KEY, default: "time" },
      text("valueKey", "hub.value_fields", { default: "temp", help: "hub.value_fields_help" }),
      text("names", "hub.series_names", { help: "hub.series_names_help" }),
      bool("area", "hub.fill_under_the_line", true),
      FORMAT, UNIT,
    ],
  },
  {
    type: "barchart", label: "hub.bar_chart", icon: "chart", w: 6, h: 4,
    fields: [
      text("label", "hub.title"),
      { key: "icon", label: "editor.icon", kind: "icon" },
      { ...LIST, default: "weather.days" },
      { ...LABEL_KEY, default: "date" },
      { ...VALUE_KEY, default: "high" },
      { key: "max", label: "hub.bars_shown", kind: "number", default: 30, help: "hub.bars_shown_help" },
      FORMAT, UNIT,
    ],
  },
  {
    type: "piechart", label: "hub.pie_chart", icon: "pie-chart", w: 6, h: 4,
    fields: [text("label", "hub.title"), LIST, LABEL_KEY, VALUE_KEY,
      { key: "max", label: "hub.slices_shown", kind: "number", default: 5, help: "hub.slices_shown_help" },
      bool("donut", "hub.donut", true), FORMAT],
  },
  {
    type: "ranking", label: "hub.ranking", icon: "ranking", w: 4, h: 4,
    fields: [text("label", "hub.title"), LIST, LABEL_KEY, VALUE_KEY,
      { key: "max", label: "hub.rows_shown", kind: "number", default: 5 },
      bool("share", "hub.show_the_share", true), FORMAT, UNIT],
  },
  {
    type: "funnel", label: "hub.funnel", icon: "funnel", w: 4, h: 4,
    fields: [text("label", "hub.title"), { ...LIST, help: "hub.funnel_help" }, LABEL_KEY, VALUE_KEY,
      { key: "max", label: "hub.steps_shown", kind: "number", default: 8 },
      bool("share", "hub.show_the_share", true), FORMAT, UNIT],
  },
  {
    type: "heatmap", label: "editor.calendar_heatmap", icon: "calendar", w: 8, h: 3,
    fields: [
      text("label", "hub.title"),
      { key: "icon", label: "editor.icon", kind: "icon" },
      { ...LIST, help: "hub.heatmap_help" },
      { ...LABEL_KEY, label: "hub.date_field", default: "day" },
      VALUE_KEY,
      { key: "weeks", label: "hub.weeks_shown", kind: "number", default: 16 },
      FORMAT, UNIT,
    ],
  },
  {
    type: "goal", label: "hub.goal", icon: "target", w: 4, h: 2,
    fields: [
      text("label", "hub.title"),
      { key: "icon", label: "editor.icon", kind: "icon" },
      { key: "path", label: "hub.variable", kind: "path" },
      { key: "goal", label: "hub.goal_value", kind: "number", default: 1000 },
      FORMAT, UNIT,
    ],
  },
  {
    type: "rings", label: "editor.pc_load_rings", icon: "cpu", w: 4, h: 2,
    fields: [
      { key: "metrics", label: "hub.metrics_shown", kind: "multi", default: DEFAULT_METRICS, choicesFrom: choices,
        help: "hub.each_graphics_card_each_disk_and" },
      variant("design", "hub.layout", [["ring", "hub.compact_ring"], ["card", "hub.card_title_large_ring_and_number"]], "ring"),
    ],
  },
  {
    type: "text", label: "hub.text", icon: "type", w: 4, h: 2,
    fields: [
      text("text", "hub.text", { kind: "textarea", help: "hub.a_note_a_title_or_variables" }),
      choice("size", "hub.size", [["s", "hub.small_2"], ["m", "hub.medium_2"], ["l", "hub.large_2"]], "m"),
      choice("align", "hub.alignment", [["left", "hub.left"], ["center", "hub.centered"]], "left"),
    ],
  },
  {
    type: "web", label: "hub.web_page", icon: "globe", w: 6, h: 4,
    fields: [
      text("url", "hub.web_address", { help: "hub.web_address_help" }),
      { key: "zoom", label: "hub.zoom_percent", kind: "number", default: 100 },
      { key: "reload", label: "hub.reload_every_minutes", kind: "number", default: 0, help: "hub.reload_help" },
      bool("interactive", "hub.touch_the_page", true),
    ],
  },
  {
    type: "html", label: "hub.custom_html", icon: "window", w: 4, h: 4,
    fields: [
      text("html", "hub.html_code", { kind: "code", default: HTML_EXAMPLE, help: "hub.html_code_help" }),
      { key: "paths", label: "hub.html_paths", kind: "paths", default: [], help: "hub.html_paths_help" },
      { key: "actions", label: "hub.html_actions", kind: "actions", help: "hub.html_actions_help" },
      bool("transparent", "hub.html_transparent", false),
    ],
  },
];

const translateField = (f: Field): Field => ({
  ...f,
  label: t(f.label),
  ...(f.help && { help: t(f.help) }),
  ...(f.choices && { choices: f.choices.map(([value, label]): [any, string] => [value, t(label)]) }),
});

// The server only knows the fixed list, the hub lists each disk, graphics card and network card it sees.
const liveStats = (m: WidgetMeta): WidgetMeta => m.type !== "system.stats" ? m : {
  ...m, fields: m.fields.map((f) => f.key === "metrics" ? { ...f, choicesFrom: statChoices, help: t("hub.each_disk_graphics_card_and_network") } : f),
};

export function allWidgets(): WidgetMeta[] {
  const core = CORE_WIDGETS.map((m) => ({ ...m, label: t(m.label), fields: m.fields.map(translateField) }));
  return [...core, ...plugins.value.flatMap((p) => p.widgets).map(liveStats)];
}

export const html = htm.bind(h);

(window as any).DashHub = {
  h, html, hooks, effect, Icon, Approval, Markdown, registerWidget, state, deck, editing, ambient, resolve, render, test, lookup,
  t, locale,
  now,
  run: (w: Widget, action: string, params: Record<string, unknown> = {}) => send(`/api/do/${w.id}`, { do: action, ...params }),
  openSheet, closeSheet,
  keyboard, TextField, numpad, sound: playSound,
  registerOpener, openNotification, guess, widgetFor, plugins, access, online: connected,
};
