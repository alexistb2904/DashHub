import { signal } from "@preact/signals";
import { t } from "../../core/i18n";
import { deck, pageIndex, plugins, type Deck, type Widget } from "../../core/store";
import { studioStart } from "../automations/AutomationStudio";
import { guide, type Automation } from "../automations/Automations";
import { closePalette, paletteKeys } from "../CommandPalette";
import { addPage, addPreset, dialog, mutate, newWidget, panels, patchWidget, selected, steps as history, uid } from "../model";
import { settingsJump } from "../settings/Settings";
import { freshTrigger, type Trigger } from "../automations/Triggers";
import type { TourId } from "./tours";

export type Side = "right" | "left" | "below" | "above";
export type Point = [number, number];
type Hand = { from: string; to?: (from: DOMRect, frame: DOMRect) => Point; corner?: boolean; carry?: boolean };
export type Step = {
	id: string;
	/** What stays lit, one list of selectors per hole: the first one on screen is used. */
	lit: string[][];
	/** Lit once the task is done, to look at and not to click. */
	shown?: string;
	/** Clickable without a hole of its own: a menu opens above the shade. */
	also?: string;
	hand?: Hand;
	prepare?: () => void;
	/** The task is done when this number goes up, */
	count?: () => number;
	/** when this value is no longer the one the step started with, */
	changed?: () => unknown;
	/** or when this is true. */
	done?: () => boolean;
	/** The task only opens the place of the next step: it follows at once. */
	opens?: boolean;
	/** The result is worth a look before the next step. */
	long?: boolean;
	sides?: Side[];
	words?: () => Record<string, string>;
	needsClock?: boolean;
};

export const FRAME = ".hub-frame";
// The clock, selected or not: every other practice item has an id of its own.
const CLOCK = '.ed-tile:not([data-widget^="tour-"])';
const PICKER = "dialog.modal";
const BUTTON = "tour-music";

export const visible = (selector: string) => [...document.querySelectorAll<HTMLElement>(selector)].find((el) => el.getBoundingClientRect().width > 0);
export const at = (r: DOMRect, x: number, y: number): Point => [r.left + r.width * x, r.top + r.height * y];
// The studio, the panels and the dialogs draw a frame later than the step that opens them.
const soon = (run: () => void) => void setTimeout(run, 80);
const press = (selector: string) => soon(() => visible(selector)?.click());

const key = (id: string, x: number, y: number, label: string, icon: string): Widget => ({
	id,
	type: "button",
	x,
	y,
	w: 2,
	h: 2,
	label: t(label),
	icon,
	iconSize: "l",
	actions: [],
});

export const practicePages = (d: Deck): Deck => ({
	theme: d.theme,
	themes: d.themes,
	idle: d.idle,
	screen: d.screen,
	machine: d.machine,
	pages: [
		{
			id: "tour",
			name: t("tour.page"),
			icon: "home",
			cols: 8,
			rows: 5,
			widgets: [
				key(BUTTON, 0, 0, "icons.music", "music"),
				key("tour-mic", 2, 0, "icons.mic", "mic"),
				key("tour-lights", 0, 2, "logic.var_lights", "lightbulb"),
				key("tour-games", 2, 2, "logic.var_games", "gamepad"),
				{ id: "tour-volume", type: "slider", x: 0, y: 8, w: 4, h: 2, label: t("editor.volume"), icon: "volume", control: "windows.volume" },
			],
		},
	],
	profiles: [{ id: "tour", name: t("tour.page"), icon: "home", pages: ["tour"], apps: [], trigger: "manual" }],
	defaultProfile: "tour",
});

// On a narrow window one panel at a time lies over the page.
const show = (side?: "left" | "right") => {
	const wide = innerWidth >= 1180;
	panels.value = { left: wide || side === "left", right: wide || side === "right" };
};
const page = (select: string | null = null, side?: "left" | "right") => {
	closePalette();
	dialog.value = null;
	pageIndex.value = 0;
	selected.value = select;
	show(side);
};

const clock = () => deck.value?.pages[0]?.widgets.find((w) => w.type === "clock");
export const lacksClock = () => !clock();
const onClock = (side?: "left" | "right") => {
	pageIndex.value = 0;
	if (!clock()) addPreset(newWidget("clock")!, { x: 9, y: 3 });
	page(clock()!.id, side);
};
const looks = (w?: Widget) => ({ ...w, x: 0, y: 0, w: 0, h: 0 });
const pages = () => deck.value?.pages.length ?? 0;
const secondPage = () => {
	if (pages() < 2) addPage(undefined, "tour");
};

const music = () => deck.value?.pages[0]?.widgets.find((w) => w.id === BUTTON);
const closePicker = () => soon(() => document.querySelector<HTMLDialogElement>(PICKER)?.close());
const onMusic = () => {
	page(BUTTON, "right");
	closePicker();
};

const studio = (tab: typeof studioStart.tab) => {
	closePalette();
	if (dialog.peek() === "automations") return press(`.studio-tab[data-tab="${tab}"]:not([aria-current])`);
	studioStart.tab = tab;
	dialog.value = "automations";
};
const own = () => deck.value?.profiles?.at(-1);
const ownProfile = () => {
	secondPage();
	studio("profiles");
	if ((deck.value?.profiles?.length ?? 0) < 2) mutate((d) => d.profiles!.push({ id: uid(), name: t("profiles.new_profile"), icon: "layers", pages: [], apps: [] }));
	press(".prof .auto-side li:last-child button");
};
const auto = () => deck.value?.automations?.[0] as Automation | undefined;
/** The practice automation on one step of the guided creation, with another trigger when the chapter needs one. */
const guided = (step: number, trigger?: Trigger) => {
	studio("automations");
	if (!auto()) mutate((d) => (d.automations = [{ id: uid(), name: "", enabled: false, trigger: trigger ?? { kind: "keys", keys: "ctrl+f9" }, actions: [] }]));
	else if (trigger && auto()!.trigger.kind !== trigger.kind) mutate((d) => (d.automations![0].trigger = trigger));
	const { id } = auto()!;
	soon(() => (guide.value = { id, step }));
};
const sequence = () => {
	studio("sequences");
	if (!deck.value?.sequences?.length) mutate((d) => (d.sequences = [{ id: uid(), name: t("sequences.new_sequence"), actions: [] }]));
};
const request = () => deck.value?.apis?.[0];
const apiRequest = () => {
	studio("apis");
	mutate((d) => {
		d.apis ??= [];
		if (!d.apis.length) d.apis.push({ id: uid(), name: "my_api", method: "GET", every: 300, enabled: true });
		// Sent by hand: the practice answer waits for the owner to press Send.
		Object.assign(d.apis[0], { url: "https://api.example.com/weather/paris", manual: true });
	});
};
const answered = () => {
	apiRequest();
	setTimeout(() => !visible(".jtree") && document.querySelector<HTMLFormElement>(".api-bar")?.requestSubmit(), 160);
};

/** Extensions the tutorial shows on or off, whatever they really are on this PC. */
export const switched = signal<Record<string, boolean>>({});
const extension = plugins.peek().find((p) => p.id === "weather") ?? plugins.peek().find((p) => !p.builtin && !p.system && p.adds.widgets > 0);
const row = `.ext-row[data-ids~="${extension?.id}"]`;
const turn = (on: boolean) => (switched.value = { ...switched.value, [extension?.id ?? ""]: on });
const extensions = () => {
	closePalette();
	dialog.value = "plugins";
};

const devices = () => `${t("editor.settings")} > ${t("settings.devices")}`;
const tool = (n: number) => [`.ed-tools > .btn:nth-child(${n})`, ".ed-more"];
const inMenu = (n: number) => `.ed-menu .select-opt:nth-child(${n})`;

export const STEPS: Record<TourId, Step[]> = {
	start: [
		{
			id: "add",
			lit: [[".lib-add[data-item='clock']"], [FRAME]],
			hand: { from: ".lib-add[data-item='clock']", to: (_, frame) => at(frame, 0.66, 0.4), carry: true },
			prepare: () => page(null, "left"),
			done: () => !!clock(),
		},
		{
			id: "move",
			lit: [[FRAME]],
			hand: { from: CLOCK, to: (from, frame) => at(frame, from.left + from.width / 2 > frame.left + frame.width / 2 ? 0.42 : 0.8, 0.8) },
			prepare: () => onClock(),
			changed: () => [clock()?.x, clock()?.y],
			needsClock: true,
		},
		{
			id: "size",
			lit: [[FRAME]],
			hand: { from: CLOCK, corner: true, to: (from) => [from.right + 70, from.bottom + 50] },
			prepare: () => onClock(),
			changed: () => [clock()?.w, clock()?.h],
			needsClock: true,
		},
		{
			id: "style",
			lit: [[".ed-right"], [FRAME]],
			hand: { from: `.ed-right .variant:nth-child(2), .ed:not(:has(.ed-right .variant)) ${CLOCK}` },
			prepare: () => onClock("right"),
			changed: () => looks(clock()),
			long: true,
			sides: ["left", "right", "below", "above"],
			needsClock: true,
		},
		{
			id: "undo",
			lit: [[".ed-top > .mini"], [FRAME]],
			hand: { from: ".ed-top > .mini" },
			prepare: () => {
				onClock();
				if ((clock()!.design ?? "digital") === "digital") patchWidget(clock()!.id, { design: "analog" });
			},
			count: () => -history.value.undo,
			words: () => ({ keys: "Ctrl+Z" }),
		},
		{
			id: "action",
			lit: [[`[data-widget="${BUTTON}"]`]],
			shown: ".ed-right details:nth-of-type(2)",
			hand: { from: `[data-widget="${BUTTON}"]` },
			prepare: () => page(),
			done: () => selected.value === BUTTON,
			sides: ["below", "right", "left", "above"],
			words: () => ({ name: t("icons.music"), section: t("editor.behavior") }),
		},
		{
			id: "pages",
			lit: [[".ed-new-page"]],
			also: inMenu(1),
			hand: { from: ".ed-new-page" },
			prepare: () => page(),
			count: pages,
			sides: ["left", "above", "below", "right"],
			words: () => ({ name: t("streamdeck.blank_page") }),
		},
		{
			id: "rail",
			opens: true,
			lit: [tool(1), [".hub-frame .rail"]],
			also: inMenu(1),
			hand: { from: tool(1).join() },
			prepare: () => {
				secondPage();
				page();
			},
			done: () => dialog.value === "automations",
			words: () => ({ name: t("profiles.profiles") }),
		},
		{
			id: "hide",
			lit: [[".prof-nav"]],
			hand: { from: ".prof-nav .look-opt:nth-child(2)" },
			prepare: () => studio("profiles"),
			done: () => ["swipe", "button"].includes(deck.value?.profiles?.[0]?.bar ?? ""),
			long: true,
			sides: ["above", "left", "right", "below"],
			words: () => ({ name: t("access.nav_swipe"), path: `${t("editor.settings")} > ${t("editor.appearance")}` }),
		},
		{
			id: "find",
			lit: [[".ed-find", ".ed-more"]],
			shown: ".cmdk",
			also: inMenu(4),
			hand: { from: ".ed-find, .ed-more" },
			prepare: () => page(),
			done: () => !!visible(".cmdk"),
			sides: ["below", "left"],
			words: () => ({ keys: paletteKeys }),
		},
		{
			id: "open",
			lit: [[".ed-open", ".ed-more"], [".ed-settings"]],
			prepare: () => page(),
			sides: ["below", "left"],
			words: () => ({ open: t("editor.open_hub"), path: devices() }),
		},
	],

	buttons: [
		{
			id: "act_first",
			lit: [[PICKER, ".ed-right .gestures"]],
			hand: { from: ".ed-right .acts-foot .btn.dashed" },
			prepare: () => {
				if (music()?.actions?.length) patchWidget(BUTTON, { actions: [] });
				onMusic();
			},
			count: () => music()?.actions?.length ?? 0,
			sides: ["left", "right", "below", "above"],
			words: () => ({ name: t("icons.music"), add: t("editor.add_an_action") }),
		},
		{
			id: "act_more",
			lit: [[PICKER, ".ed-right .gestures"]],
			hand: { from: ".ed-right .acts-foot .btn.dashed" },
			prepare: onMusic,
			count: () => music()?.actions?.length ?? 0,
			long: true,
			sides: ["left", "right", "below", "above"],
		},
		{
			id: "act_hold",
			opens: true,
			lit: [[".ed-right .gestures"]],
			hand: { from: ".gestures [role=tab]:nth-child(2)" },
			prepare: () => {
				onMusic();
				press(".gestures [role=tab]:first-child");
			},
			done: () => !!visible(".gestures [role=tab]:nth-child(2)[aria-selected=true]"),
			sides: ["left", "right", "below", "above"],
			words: () => ({ name: t("logic.long_press") }),
		},
		{
			id: "act_state",
			lit: [[".ed-right .states"]],
			hand: { from: ".states > .btn.dashed" },
			prepare: () => {
				onMusic();
				soon(() => document.querySelector(".ed-right .states")?.closest("details")?.setAttribute("open", ""));
			},
			count: () => music()?.rules?.length ?? 0,
			long: true,
			sides: ["left", "right", "below", "above"],
			words: () => ({ name: t("logic.add_a_state") }),
		},
	],

	profiles: [
		{
			id: "prof_new",
			opens: true,
			lit: [[".prof .auto-side > .btn.dashed"]],
			hand: { from: ".prof .auto-side > .btn.dashed" },
			prepare: () => {
				secondPage();
				studio("profiles");
			},
			count: () => deck.value?.profiles?.length ?? 0,
			words: () => ({ name: t("profiles.new_profile") }),
		},
		{
			id: "prof_pages",
			lit: [[".prof-pages"]],
			hand: { from: ".prof-shot.off:last-child" },
			prepare: ownProfile,
			count: () => own()?.pages.length ?? 0,
			long: true,
			sides: ["below", "left", "right", "above"],
		},
		{
			id: "prof_when",
			lit: [[PICKER, ".prof-when .prof-sub", ".prof-when"]],
			hand: { from: ".prof-when .prof-sub :is(button, input), .prof-triggers:not(:has(~ .prof-sub)) > :nth-child(2)" },
			prepare: ownProfile,
			count: () => own()?.apps.length ?? 0,
			long: true,
			sides: ["above", "left", "right", "below"],
		},
	],

	look: [
		{
			id: "look_open",
			opens: true,
			lit: [[".ed-theme"]],
			hand: { from: ".ed-theme" },
			prepare: () => page(),
			done: () => !!visible(".look-pop"),
			sides: ["left", "below"],
		},
		{
			id: "look_pick",
			lit: [[".look-pop", ".ed-theme"], [FRAME]],
			also: ".look-font-ask",
			prepare: () => {
				page();
				soon(() => !visible(".look-pop") && visible(".ed-theme")?.click());
			},
			changed: () => deck.value?.theme.look?.id,
			long: true,
			sides: ["left", "below"],
		},
		{
			id: "look_saver",
			lit: [["#set-saver"]],
			hand: { from: "#set-saver .set-control button" },
			prepare: () => {
				page();
				settingsJump.value = { tab: "appearance", id: "saver" };
				dialog.value = "settings";
			},
			changed: () => deck.value?.idle.mode,
			long: true,
			sides: ["above", "below", "left", "right"],
		},
	],

	extensions: [
		{
			id: "ext_open",
			opens: true,
			lit: [tool(3)],
			also: inMenu(3),
			hand: { from: tool(3).join() },
			prepare: () => {
				turn(false);
				page();
			},
			done: () => dialog.value === "plugins",
			words: () => ({ name: t("editor.extensions") }),
		},
		{
			id: "ext_pick",
			opens: true,
			lit: [[row]],
			hand: { from: row },
			prepare: () => {
				turn(false);
				extensions();
				soon(() => visible(`${row}[aria-current]`) && visible(`.ext-row:not(${row})`)?.click());
			},
			done: () => !!visible(`${row}[aria-current]`),
			sides: ["right", "below", "above", "left"],
			words: () => ({ name: extension?.name ?? "" }),
		},
		{
			id: "ext_on",
			lit: [[".ext-detail .ext-head"]],
			shown: ".ext-detail",
			hand: { from: ".ext-detail .ext-head .switch" },
			prepare: () => {
				turn(false);
				extensions();
				press(row);
			},
			done: () => !!plugins.value.find((p) => p.id === extension?.id)?.enabled,
			long: true,
			sides: ["below", "left", "right", "above"],
			words: () => ({ name: extension?.name ?? "" }),
		},
		{
			id: "ext_store",
			lit: [["#ext-tab-store"]],
			shown: ".ext-pane",
			hand: { from: "#ext-tab-store" },
			prepare: () => {
				extensions();
				press("#ext-tab-installed");
			},
			done: () => !!visible(".ext-pane"),
			sides: ["right", "left", "below", "above"],
			words: () => ({ name: t("editor.ext_tab_store") }),
		},
		{
			id: "ext_use",
			lit: [[".lib-items"], [FRAME]],
			hand: { from: ".lib-items .lib-add", to: (_, frame) => at(frame, 0.66, 0.4), carry: true },
			prepare: () => {
				turn(true);
				page(null, "left");
				press(`.lib-cat[data-cat="${extension?.category}"]`);
			},
			count: () => deck.value?.pages[0]?.widgets.length ?? 0,
			words: () => ({ name: extension?.name ?? "" }),
		},
	],

	automations: [
		{
			id: "auto_open",
			opens: true,
			lit: [tool(2)],
			also: inMenu(2),
			hand: { from: tool(2).join() },
			prepare: () => page(),
			done: () => dialog.value === "automations",
			words: () => ({ name: t("automate.studio_title") }),
		},
		{
			id: "auto_new",
			lit: [[".starts"]],
			hand: { from: '.kind[data-card="time"]' },
			prepare: () => {
				studio("automations");
				if (auto()) soon(() => (guide.value = { step: 0 }));
			},
			count: () => deck.value?.automations?.length ?? 0,
			opens: true,
			sides: ["below", "right", "left", "above"],
			words: () => ({ name: t("automate.kind_time") }),
		},
		{
			id: "auto_when",
			lit: [[".flow-step:nth-child(1) .flow-card"], [".recap"]],
			hand: { from: ".trigger .chip.day" },
			prepare: () => guided(1, freshTrigger("time")),
			changed: () => auto()?.trigger,
			long: true,
			sides: ["below", "left", "right", "above"],
		},
		{
			id: "auto_then",
			lit: [[PICKER, ".flow-step:nth-child(1) .flow-card"]],
			hand: { from: ".flow-step:nth-child(1) .acts-foot .btn.dashed" },
			prepare: () => guided(2),
			count: () => auto()?.actions.length ?? 0,
			long: true,
			sides: ["left", "above", "below", "right"],
			words: () => ({ add: t("editor.add_an_action") }),
		},
		{
			id: "auto_on",
			lit: [[".guide-foot"]],
			shown: ".flow-head",
			hand: { from: ".guide-on" },
			prepare: () => {
				closePicker();
				guided(3);
				mutate((d) => {
					const a = d.automations![0];
					a.enabled = false;
					if (!a.actions.length) a.actions = [{ do: "media.toggle" }];
				});
			},
			done: () => !!auto()?.enabled,
			long: true,
			sides: ["above", "left", "right", "below"],
			words: () => ({ run: t("automate.run_now"), name: t("automate.guide_turn_on") }),
		},
		{
			id: "auto_tpl",
			lit: [[".studio-tab[data-tab=templates]"]],
			shown: ".tpl-page",
			hand: { from: ".studio-tab[data-tab=templates]" },
			prepare: () => studio("automations"),
			done: () => !!visible(".tpl-page"),
			words: () => ({ name: t("automate.templates") }),
		},
	],

	macros: [
		{
			id: "macro_keys",
			lit: [[".flow-step:nth-child(1) .flow-card"]],
			hand: { from: ".keys-record" },
			prepare: () => guided(1, { kind: "keys" }),
			changed: () => auto()?.trigger.keys || auto()?.trigger.button,
			long: true,
			sides: ["below", "left", "right", "above"],
			words: () => ({ name: t("automate.press_it") }),
		},
		{
			id: "macro_limit",
			lit: [[".flow-step:nth-child(2) .flow-card"]],
			hand: { from: '.btn[data-quick="hours"]' },
			prepare: () => guided(1),
			count: () => auto()?.only?.conds.length ?? 0,
			long: true,
			sides: ["above", "left", "right", "below"],
			words: () => ({ name: t("logic.quick_hours") }),
		},
		{
			id: "macro_record",
			lit: [[".flow-step:nth-child(1) .flow-card"]],
			hand: { from: ".rec .btn.primary, .acts-record" },
			prepare: () => guided(2),
			count: () => auto()?.actions.length ?? 0,
			long: true,
			sides: ["left", "right", "below", "above"],
			words: () => ({ name: t("automate.rec_add") }),
		},
		{
			id: "macro_repeat",
			lit: [[".flow-step:nth-child(2) .flow-card"]],
			hand: { from: '.kind[data-mode="again"]' },
			prepare: () => {
				guided(2);
				mutate((d) => delete d.automations![0].repeat);
			},
			done: () => auto()?.repeat?.mode === "again",
			long: true,
			sides: ["above", "left", "right", "below"],
			words: () => ({ name: t("automate.repeat_again") }),
		},
	],

	sequences: [
		{
			id: "seq_open",
			opens: true,
			lit: [[".studio-tab[data-tab=sequences]"]],
			hand: { from: ".studio-tab[data-tab=sequences]" },
			prepare: () => studio("automations"),
			done: () => !!visible(".studio-tab[data-tab=sequences].on"),
			words: () => ({ name: t("automate.tab_sequences") }),
		},
		{
			id: "seq_new",
			opens: true,
			lit: [[".start .kinds", ".studio-list .btn.dashed"]],
			hand: { from: '.kind[data-card="pick"], .studio-list .btn.dashed' },
			prepare: () => studio("sequences"),
			count: () => deck.value?.sequences?.length ?? 0,
			words: () => ({ name: t("sequences.start_pick") }),
		},
		{
			id: "seq_fill",
			lit: [[PICKER, ".flow-step:nth-child(1) .flow-card"], [".studio-palette"]],
			hand: { from: ".flow-step:nth-child(1) .acts-foot .btn.dashed" },
			prepare: sequence,
			count: () => deck.value?.sequences?.[0]?.actions.length ?? 0,
			long: true,
			sides: ["left", "above", "below", "right"],
			words: () => ({ add: t("editor.add_an_action") }),
		},
		{
			id: "seq_use",
			lit: [[".flow-step:nth-child(2) .flow-card"]],
			hand: { from: '.kind[data-card="button"]' },
			prepare: () => {
				closePicker();
				sequence();
			},
			count: () => deck.value?.pages.reduce((n, p) => n + p.widgets.length, 0) ?? 0,
			sides: ["above", "left", "right", "below"],
			words: () => ({ name: t("sequences.start_button") }),
		},
	],

	apis: [
		{
			id: "api_open",
			opens: true,
			lit: [[".studio-tab[data-tab=apis]"]],
			hand: { from: ".studio-tab[data-tab=apis]" },
			prepare: () => studio("automations"),
			done: () => !!visible(".api-examples"),
			words: () => ({ name: t("automate.tab_apis") }),
		},
		{
			id: "api_new",
			opens: true,
			lit: [[".studio-empty .btn.primary", ".apis .studio-list > .btn.dashed"]],
			hand: { from: ".studio-empty .btn.primary, .apis .studio-list > .btn.dashed" },
			prepare: () => studio("apis"),
			count: () => deck.value?.apis?.length ?? 0,
			words: () => ({ name: t("automate.api_create") }),
		},
		{
			id: "api_send",
			lit: [[".api-bar"]],
			shown: ".api-answer",
			hand: { from: ".api-bar .btn.primary" },
			prepare: apiRequest,
			done: () => !!visible(".jtree"),
			long: true,
			sides: ["below", "above", "left", "right"],
			words: () => ({ name: t("automate.api_send"), section: t("automate.api_headers") }),
		},
		{
			id: "api_pick",
			lit: [[".api-answer"]],
			shown: ".api-kept",
			hand: { from: ".jtree .jkids > :nth-child(2) .jk" },
			prepare: () => {
				answered();
				if (request()?.path) mutate((d) => (d.apis![0].path = ""));
			},
			done: () => !!request()?.path,
			long: true,
			sides: ["left", "above", "below", "right"],
		},
		{
			id: "api_show",
			lit: [[".api-head > .btn:not(.ghost)"]],
			hand: { from: ".api-head > .btn:not(.ghost)" },
			prepare: answered,
			count: () => deck.value?.pages.reduce((n, p) => n + p.widgets.length, 0) ?? 0,
			sides: ["below", "left"],
			words: () => ({ name: t("automate.show_in_widget") }),
		},
	],
};
