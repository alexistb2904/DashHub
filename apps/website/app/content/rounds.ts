import type { IconName } from "../components/ui/Icon";

export type Rival = "deck" | "macro" | "phonebox";
export type RoundId = "look" | "space" | "price" | "editor" | "desktop" | "connect" | "screens" | "store";
export type Cell = { mark: "yes" | "part" | "none"; text: string };

export const yes = (text = "versus.yes"): Cell => ({ mark: "yes", text });
export const part = (text: string): Cell => ({ mark: "part", text });
export const none = (text = "versus.no"): Cell => ({ mark: "none", text });

/* The first round of each one is the best reason to pick DashHub over it. */
export const OTHERS: Record<Rival, { name: string; path: string; rounds: RoundId[] }> = {
	deck: { name: "Stream Deck", path: "/compare/stream-deck", rounds: ["space", "price", "desktop", "screens", "connect", "store"] },
	macro: { name: "Macro Deck", path: "/compare/macro-deck", rounds: ["desktop", "editor", "connect", "screens", "price", "store"] },
	phonebox: { name: "PhoneBox", path: "/compare/phonebox", rounds: ["look", "editor", "desktop", "connect", "screens", "store"] },
};
export const RIVAL_IDS = Object.keys(OTHERS) as Rival[];

export const RIVAL_PICTURES = ["/compare/rivals/", "/shots/phonebox-"];

/* The two pictures of a round, in /compare. `start` is where the line waits, when their part of the picture is further right. */
export const WIPES: Partial<Record<RoundId, { alt: string; them: Partial<Record<Rival, { ours: string; theirs: string; alt: string; start?: number }>> }>> = {
	space: { alt: "versus.space_alt", them: { deck: { ours: "space-dashhub", theirs: "rivals/space-streamdeck", alt: "versus.space_alt_deck", start: 48 } } },
	editor: {
		alt: "versus.editor_alt",
		them: {
			macro: { ours: "editor-dashhub", theirs: "rivals/editor-macrodeck", alt: "versus.editor_alt_macro" },
			phonebox: { ours: "editor-panel", theirs: "rivals/editor-phonebox", alt: "versus.editor_alt_phonebox", start: 45 },
		},
	},
};
export const DESKS: Record<Rival, string> = { deck: "desk-violet", macro: "desk-day", phonebox: "desk-calm" };

/* The pages of the style round: each one is there as `rivals/phonebox-`, and twice for DashHub, `panel-` for the same page and `panel-…-rich` for a fuller one. */
export const LOOKS = ["home", "keys", "music"];

/* What a rival answers in the rounds whose picture doesn't say it. */
export const ANSWERS: Partial<Record<RoundId, Partial<Record<Rival, Cell>>>> = {
	look: { phonebox: part("versus.look_phonebox") },
	space: { deck: part("versus.space_deck") },
	editor: { macro: part("versus.editor_macro"), phonebox: part("versus.editor_phonebox") },
	desktop: { deck: part("versus.desktop_deck"), macro: part("versus.desktop_macro"), phonebox: none() },
	store: { deck: part("versus.store_deck"), macro: yes("versus.store_macro"), phonebox: none("versus.store_phonebox") },
};

/* Where the phone is, and what links it to the PC there. */
const noBluetooth = none("versus.link_no_bluetooth");
export const LINKS: { id: string; icon: IconName; them: Record<Rival, Cell> }[] = [
	{ id: "home", icon: "wifi", them: { deck: yes("versus.link_wifi"), macro: yes("versus.link_wifi"), phonebox: yes("versus.link_wifi") } },
	{ id: "hotel", icon: "broadcast", them: { deck: none(), macro: none(), phonebox: none() } },
	{ id: "nowhere", icon: "bluetooth", them: { deck: noBluetooth, macro: noBluetooth, phonebox: noBluetooth } },
	{ id: "cable", icon: "plug", them: { deck: part("versus.link_cable_deck"), macro: yes("versus.link_usb"), phonebox: yes("versus.link_usb") } },
];

export const DEVICES: { name: string; icon: IconName; ours: string; them: Record<Rival, Cell> }[] = [
	{
		name: "versus.old_android",
		icon: "phone",
		ours: "versus.from_android_2_3",
		them: { deck: part("versus.from_android_9"), macro: part("versus.from_android_6"), phonebox: yes("versus.from_android_5") },
	},
	{
		name: "versus.iphone_and_ipad",
		icon: "apple",
		ours: "versus.free_in_the_browser",
		them: { deck: part("versus.ios_app_6_free_keys"), macro: yes("versus.free_in_the_browser"), phonebox: yes("versus.free_in_the_browser") },
	},
	{ name: "versus.any_browser", icon: "globe", ours: "versus.yes", them: { deck: none(), macro: yes(), phonebox: yes() } },
	{ name: "versus.google_nest_hub", icon: "house", ours: "versus.cast_from_your_pc", them: { deck: none(), macro: none(), phonebox: none() } },
	{ name: "versus.stream_deck_keys", icon: "apps", ours: "versus.included", them: { deck: yes(), macro: part("versus.with_a_plugin_no_dials"), phonebox: none() } },
	{
		name: "versus.pc_desktop",
		icon: "computer",
		ours: "versus.included",
		them: { deck: part("versus.a_grid_of_keys"), macro: part("versus.with_a_third_party_plugin"), phonebox: none() },
	},
];

/* Widgets that are in the store. */
export const SHOP = [
	{ slug: "living-sky", title: "Living Sky" },
	{ slug: "turntable", title: "Turntable" },
	{ slug: "pc-pet", title: "PC Pet" },
	{ slug: "volume-knob", title: "Volume Knob" },
	{ slug: "pc-cockpit", title: "PC Cockpit" },
	{ slug: "weather-in-a-jar", title: "Weather in a Jar" },
];

/* What a number of keys costs, from the fewest to the most. Regular prices, without the sales. */
export const PRICES: Partial<Record<Rival, { keys?: number; price: number; currency: string; what: string; model?: string }[]>> = {
	deck: [
		{ keys: 6, price: 59.99, currency: "USD", what: "versus.price_deck", model: "Stream Deck Mini" },
		{ keys: 8, price: 99.99, currency: "USD", what: "versus.price_deck", model: "Stream Deck Neo" },
		{ keys: 15, price: 149.99, currency: "USD", what: "versus.price_deck", model: "Stream Deck MK.2" },
		{ keys: 32, price: 249.99, currency: "USD", what: "versus.price_deck", model: "Stream Deck XL" },
	],
	macro: [{ price: 8.99, currency: "EUR", what: "versus.price_macro" }],
};
