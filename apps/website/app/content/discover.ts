import { none, part, yes, type Cell, type Rival } from "./rounds.ts";

export const PHONE_GUIDE = {
	path: "/guides/old-phone-tablet-stream-deck",
	title: "discover.use_an_old_phone_or_tablet",
	seoTitle: "discover.use_an_old_phone_or_tablet_2",
	description: "discover.turn_an_old_android_phone_or",
	linkText: "discover.old_phone_or_tablet_as_a",
} as const;

export const PHONE_STEPS = [
	{ name: "discover.install_dashhub_on_your_pc", text: "discover.it_runs_in_the_tray_and" },
	{
		name: "discover.get_the_android_companion_on_the",
		text: "discover.download_the_apk_from_the_download",
	},
	{
		name: "discover.pair_it_over_wi_fi",
		text: "discover.in_dashhub_open_settings_then_companion",
	},
	{ name: "discover.build_your_first_page", text: "discover.add_a_music_player_an_obs" },
];

export const PHONE_QUESTIONS = [
	{ q: "discover.is_it_free", a: "discover.yes_dashhub_and_its_android_companion" },
	{
		q: "discover.which_phones_and_tablets_work",
		a: "discover.the_companion_app_needs_android_5",
	},
	{
		q: "discover.can_it_stay_on_all_day",
		a: "discover.yes_with_the_companion_app_choose",
	},
	{ q: "discover.does_it_work_on_an_iphone", a: "discover.yes_in_safari_there_is_no" },
	{ q: "discover.shared_wi_fi", a: "discover.shared_wi_fi_yes" },
	{ q: "discover.does_my_pc_need_to_be", a: "discover.yes_dashhub_runs_on_your_pc" },
	{ q: "discover.do_i_need_a_stream_deck", a: "discover.no_dashhub_gives_you_keys_sliders" },
] as const;

export const NEST_GUIDE = {
	path: "/guides/google-nest-hub-dashboard",
	title: "discover.turn_a_google_nest_hub_into",
	description: "discover.give_your_google_nest_hub_a",
	linkText: "discover.google_nest_hub_dashboard_guide",
} as const;

export const NEST_STEPS = [
	{ name: "discover.install_dashhub_on_your_computer", text: "discover.the_download_page_lists_the_available" },
	{ name: "discover.connect_the_pc_and_nest_hub", text: "discover.in_dashhub_setup_pick_your_nest" },
	{ name: "discover.build_the_first_page_in_the", text: "discover.try_a_music_player_an_obs" },
];

export const NEST_QUESTIONS = [
	{ q: "discover.do_i_need_to_jailbreak_my", a: "discover.no_dashhub_uses_google_cast_theres" },
	{
		q: "discover.what_if_i_dont_own_a",
		a: "discover.use_an_old_phone_or_tablet_3",
	},
	{ q: "discover.will_the_dashboard_control_my_pc", a: "discover.no_dashhub_needs_your_pc_awake" },
	{
		q: "discover.is_this_the_same_as_casting",
		a: "discover.home_assistant_cast_is_a_good",
	},
] as const;

export const CHECKED = "versus.december_2026";

export const VERSUS: { topic: string; dashhub: Cell; deck: Cell; macro: Cell; phonebox: Cell }[] = [
	{
		topic: "versus.price",
		dashhub: yes("versus.free_everything_included"),
		deck: part("versus.keys_from_59_99_phone_app"),
		macro: part("versus.free_phone_app_8_99"),
		phonebox: yes("versus.free"),
	},
	{
		topic: "versus.android_phones_and_tablets",
		dashhub: yes("versus.free_app"),
		deck: part("versus.6_free_keys"),
		macro: part("versus.paid_app_or_a_browser"),
		phonebox: yes("versus.free_app"),
	},
	{
		topic: "versus.ipad_iphone_and_any_browser",
		dashhub: yes("versus.free"),
		deck: part("versus.ios_app_6_free_keys"),
		macro: yes("versus.free"),
		phonebox: yes("versus.free"),
	},
	{
		topic: "versus.widgets_on_the_pc_desktop",
		dashhub: yes("versus.included"),
		deck: part("versus.a_grid_of_keys"),
		macro: part("versus.with_a_third_party_plugin"),
		phonebox: none(),
	},
	{
		topic: "versus.ways_to_connect",
		dashhub: yes("versus.connect_dashhub"),
		deck: part("versus.wi_fi_usb_on_iphone"),
		macro: yes("versus.wi_fi_or_usb"),
		phonebox: yes("versus.wi_fi_or_usb"),
	},
	{ topic: "versus.google_nest_hub", dashhub: yes("versus.cast_from_your_pc"), deck: none(), macro: none(), phonebox: none() },
	{ topic: "versus.drives_a_stream_deck", dashhub: yes("versus.included"), deck: yes(), macro: part("versus.with_a_plugin_no_dials"), phonebox: none() },
	{
		topic: "versus.live_match_stats",
		dashhub: yes("versus.cs2_dota_2_league_of_legends"),
		deck: part("versus.with_plugins_some_paid"),
		macro: part("versus.with_plugins_for_a_few_games"),
		phonebox: part("versus.with_a_community_add_on"),
	},
	{
		topic: "versus.answers_claude_code_and_codex",
		dashhub: yes(),
		deck: part("versus.with_a_third_party_plugin"),
		macro: part("versus.in_its_beta"),
		phonebox: yes(),
	},
	{
		topic: "versus.lyrics_in_time_with_the_music",
		dashhub: yes("versus.word_by_word"),
		deck: none(),
		macro: part("versus.with_a_plugin"),
		phonebox: yes("versus.mostly_line_by_line"),
	},
	{ topic: "versus.extension_store", dashhub: yes("versus.directly_in_the_app"), deck: part("versus.free_and_paid"), macro: yes("versus.directly_in_the_app"), phonebox: none() },
	{
		topic: "versus.windows_linux_and_macos",
		dashhub: yes("versus.all_three"),
		deck: part("versus.no_linux_version"),
		macro: yes("versus.all_three"),
		phonebox: yes("versus.all_three"),
	},
	{
		topic: "versus.open_source",
		dashhub: yes("versus.pc_and_phone_apps"),
		deck: part("versus.plugin_sdk_only"),
		macro: part("versus.not_the_phone_apps"),
		phonebox: yes(),
	},
];

export const RIVALS = [
	{ name: "Elgato Stream Deck", url: "https://www.elgato.com/us/en/s/stream-deck-app", os: "Windows, macOS" },
	{ name: "Macro Deck", url: "https://macro-deck.app/", os: "Windows, macOS, Linux" },
	{ name: "PhoneBox", url: "https://github.com/ersinkoc/phonebox", os: "Windows, macOS, Linux" },
] as const;

type Shot = { src: string; small: string; alt: string; credit?: string };

export type Comparison = {
	slug: string;
	path: string;
	rival: Rival;
	name: string;
	title: string;
	description: string;
	intro: string;
	image: string;
	rows: { topic: string; dashhub: string; other: Cell }[];
	well: { title: string; text: string; but: string }[];
	scenes: { title: string; text: string; image: Shot }[];
	moveOver: { from: string; to: string }[];
	faq: { q: string; a: string }[];
	sources: { href: string; label: string }[];
};

const GAMES: Shot = {
	src: "/shots/games.webp",
	small: "/shots/games-800.webp",
	alt: "discover.a_dashhub_page_for_gaming_a",
	credit: "discover.game_covers_belong_to_their_publishers",
};
const HOME: Shot = { src: "/shots/homeassistant.jpg", small: "/shots/homeassistant-800.webp", alt: "discover.a_dashhub_page_for_the_home" };
const HOMELAB: Shot = { src: "/shots/homelab.webp", small: "/shots/homelab-800.webp", alt: "discover.a_dashhub_page_for_a_home" };
const DEVELOPER: Shot = { src: "/shots/developer.webp", small: "/shots/developer-800.webp", alt: "discover.a_dashhub_page_for_developers_github" };
const SECOND: Shot = { src: "/shots/second-screen.webp", small: "/shots/second-screen-800.webp", alt: "discover.a_dashhub_page_for_the_desk" };
const WORK: Shot = { src: "/shots/work.webp", small: "/shots/work-800.webp", alt: "discover.a_dashhub_page_for_work_microsoft" };

export const COMPARISONS: Comparison[] = [
	{
		slug: "stream-deck",
		path: "/compare/stream-deck",
		rival: "deck",
		name: "Stream Deck",
		title: "discover.deck_title",
		description: "discover.dashhub_vs_stream_deck_as_many",
		intro: "discover.deck_intro",
		image: "/home/screens-1600.webp",
		rows: [
			{ topic: "versus.price", dashhub: "versus.free_everything_included", other: part("discover.from_59_99_for_the_6") },
			{ topic: "discover.keys_on_a_phone", dashhub: "discover.as_many_as_you_want", other: part("discover.6_free_up_to_64_with") },
			{ topic: "discover.old_android_phones", dashhub: "discover.android_5_and_later_2_3", other: part("discover.android_9_and_later") },
			{ topic: "versus.ways_to_connect", dashhub: "versus.connect_dashhub", other: part("versus.wi_fi_usb_on_iphone") },
			{ topic: "discover.ipad_laptop_any_browser", dashhub: "versus.yes", other: part("discover.iphone_and_ipad_app_only") },
			{ topic: "versus.google_nest_hub", dashhub: "versus.cast_from_your_pc", other: none() },
			{ topic: "versus.widgets_on_the_pc_desktop", dashhub: "versus.included", other: part("versus.a_grid_of_keys") },
			{ topic: "discover.stream_deck_keys_dials_and_touch", dashhub: "discover.yes_over_usb", other: yes() },
			{ topic: "discover.widgets_of_any_size", dashhub: "discover.chat_lyrics_calendar_cameras_graphs", other: part("discover.one_picture_per_key") },
			{ topic: "versus.answers_claude_code_and_codex", dashhub: "versus.included", other: part("versus.with_a_third_party_plugin") },
			{ topic: "discover.linux", dashhub: "versus.yes", other: none() },
			{ topic: "discover.account", dashhub: "discover.none", other: part("discover.needed_for_the_marketplace") },
			{ topic: "versus.open_source", dashhub: "discover.yes_mit", other: part("versus.plugin_sdk_only") },
		],
		well: [
			{ title: "discover.keys_you_can_feel", text: "discover.keys_you_can_feel_text", but: "discover.keys_you_can_feel_but" },
			{ title: "discover.a_giant_marketplace", text: "discover.a_giant_marketplace_text", but: "discover.a_giant_marketplace_but" },
		],
		scenes: [
			{ title: "discover.for_developers", text: "discover.your_pull_requests_and_their_ci", image: DEVELOPER },
			{ title: "discover.while_you_play", text: "discover.your_game_library_your_discord_friends", image: GAMES },
			{ title: "discover.for_calls", text: "discover.mute_camera_raised_hand_and_leave", image: WORK },
		],
		moveOver: [
			{ from: "discover.a_key", to: "discover.a_button_with_a_label_an" },
			{ from: "discover.multi_action", to: "discover.a_button_that_runs_several_actions" },
			{ from: "discover.key_logic", to: "discover.separate_actions_for_a_tap_a" },
			{ from: "discover.profiles_and_folders", to: "discover.pages_and_profiles_they_can_switch" },
		],
		faq: [
			{ q: "discover.is_there_a_free_alternative_to", a: "discover.yes_dashhub_is_free_and_open" },
			{ q: "discover.can_i_use_my_phone_as", a: "discover.yes_install_the_free_dashhub_companion" },
			{ q: "discover.is_stream_deck_mobile_free", a: "discover.stream_deck_mobile_is_free_for" },
			{ q: "discover.can_dashhub_control_my_stream_deck", a: "discover.yes_turn_on_the_stream_deck" },
			{ q: "discover.stream_deck_alternative_for_linux", a: "discover.yes_dashhub_runs_on_linux" },
		],
		sources: [
			{ href: "https://www.elgato.com/us/en/p/stream-deck-mini", label: "discover.elgato_stream_deck_mini" },
			{ href: "https://www.elgato.com/us/en/p/stream-deck-neo", label: "discover.elgato_stream_deck_neo" },
			{ href: "https://www.elgato.com/us/en/p/stream-deck", label: "discover.elgato_stream_deck_mk2" },
			{ href: "https://www.elgato.com/us/en/p/stream-deck-xl", label: "discover.elgato_stream_deck_xl" },
			{ href: "https://www.elgato.com/us/en/s/stream-deck-mobile", label: "discover.elgato_stream_deck_mobile" },
			{ href: "https://help.elgato.com/hc/en-us/articles/19662381509261-Stream-Deck-Mobile-Pro", label: "discover.elgato_stream_deck_mobile_pro" },
			{ href: "https://help.elgato.com/hc/en-us/articles/28704781966605", label: "discover.elgato_usb" },
			{ href: "https://www.elgato.com/us/en/s/stream-deck-app", label: "discover.elgato_stream_deck_software" },
			{ href: "https://www.elgato.com/us/en/s/virtual-stream-deck", label: "discover.elgato_virtual_stream_deck" },
			{ href: "https://marketplace.elgato.com/", label: "discover.elgato_marketplace" },
			{ href: "https://github.com/paultyng/agentsd", label: "discover.agentsd_a_third_party_claude_code" },
		],
	},
	{
		slug: "macro-deck",
		path: "/compare/macro-deck",
		rival: "macro",
		name: "Macro Deck",
		title: "discover.macro_title",
		description: "discover.macro_description",
		intro: "discover.macro_intro",
		image: "/home/phone-1600.webp",
		rows: [
			{ topic: "common.android_app", dashhub: "versus.free", other: part("discover.8_99_after_a_7_day") },
			{ topic: "versus.ways_to_connect", dashhub: "versus.connect_dashhub", other: yes("versus.wi_fi_or_usb") },
			{ topic: "versus.any_browser", dashhub: "versus.yes", other: yes() },
			{ topic: "versus.google_nest_hub", dashhub: "versus.cast_from_your_pc", other: none() },
			{ topic: "versus.widgets_on_the_pc_desktop", dashhub: "versus.included", other: part("discover.with_a_windows_plugin") },
			{ topic: "versus.stream_deck_keys", dashhub: "versus.included", other: part("versus.with_a_plugin_no_dials") },
			{ topic: "discover.game_library", dashhub: "discover.steam_epic_gog_xbox_and_9", other: part("discover.steam") },
			{ topic: "versus.live_match_stats", dashhub: "versus.cs2_dota_2_league_of_legends", other: part("versus.with_plugins_for_a_few_games") },
			{ topic: "discover.home_lab", dashhub: "discover.docker_proxmox_uptime_kuma_pi_hole_2", other: part("discover.adguard_home_ping_and_wake_on") },
			{ topic: "versus.lyrics_in_time_with_the_music", dashhub: "discover.included_word_by_word", other: part("versus.with_a_plugin") },
			{ topic: "versus.answers_claude_code_and_codex", dashhub: "discover.yes_allow_or_deny_with_a", other: part("versus.in_its_beta") },
			{ topic: "discover.conditions_loops_and_variables", dashhub: "versus.yes", other: yes() },
			{ topic: "versus.extension_store", dashhub: "versus.directly_in_the_app", other: yes("versus.directly_in_the_app") },
			{ topic: "versus.open_source", dashhub: "versus.pc_and_phone_apps", other: part("versus.not_the_phone_apps") },
		],
		well: [
			{ title: "discover.a_real_iphone_app", text: "discover.a_real_iphone_app_text", but: "discover.a_real_iphone_app_but" },
			{ title: "discover.years_behind_it", text: "discover.years_behind_it_text", but: "discover.years_behind_it_but" },
		],
		scenes: [
			{ title: "discover.while_you_play", text: "discover.pick_a_game_from_the_couch", image: GAMES },
			{ title: "discover.for_your_home_lab", text: "discover.see_which_container_stopped_and_restart", image: HOMELAB },
			{ title: "discover.as_a_second_screen", text: "discover.music_with_its_lyrics_the_weather", image: SECOND },
		],
		moveOver: [
			{ from: "discover.an_action_button", to: "discover.a_button_with_one_or_several" },
			{ from: "discover.folders_and_profiles", to: "discover.pages_and_profiles_they_can_switch" },
			{ from: "discover.variables_conditions_and_loops", to: "discover.the_same_in_the_button_editor" },
			{ from: "discover.plugins", to: "discover.extensions_most_of_what_you_need" },
		],
		faq: [
			{ q: "discover.is_dashhub_a_good_alternative_to", a: "discover.yes_you_keep_buttons_sliders_widgets" },
			{ q: "discover.is_macro_deck_free_on_android", a: "discover.macro_deck_on_android_costs" },
			{ q: "discover.does_macro_deck_work_over_bluetooth", a: "discover.macro_deck_lists_wi_fi_and_usb" },
			{ q: "discover.can_i_use_dashhub_on_a", a: "discover.yes_dashhub_casts_your_deck_from" },
			{ q: "discover.can_dashhub_run_on_a_raspberry", a: "discover.yes_dashhub_server_runs_in_docker" },
			{ q: "discover.does_it_work_on_an_iphone", a: "discover.yes_in_safari_for_free_open" },
		],
		sources: [
			{ href: "https://macro-deck.app/integrations", label: "discover.macro_deck_integrations" },
			{ href: "https://macro-deck.app/store", label: "discover.macro_deck_store" },
			{ href: "https://macro-deck.app/compare", label: "discover.macro_deck_prices_and_platforms" },
			{ href: "https://docs.macro-deck.app/guide/usb-connection/", label: "discover.macro_deck_usb" },
			{ href: "https://macro-deck.app/blog/how-to-use-a-stream-deck-with-macro-deck", label: "discover.macro_deck_stream_deck" },
			{ href: "https://macro-deck.app/store/io.github.murciasindicatolibre.desktop-overlay", label: "discover.macro_deck_overlay" },
			{ href: "https://macro-deck.app/roadmap", label: "discover.macro_deck_roadmap" },
		],
	},
	{
		slug: "phonebox",
		path: "/compare/phonebox",
		rival: "phonebox",
		name: "PhoneBox",
		title: "discover.phonebox_title",
		description: "discover.phonebox_description",
		intro: "discover.phonebox_intro",
		image: "/compare/devices-calm-1600.webp",
		rows: [
			{ topic: "versus.price", dashhub: "versus.free", other: yes("versus.free") },
			{ topic: "common.android_app", dashhub: "versus.yes", other: yes() },
			{ topic: "discover.iphone_ipad_and_browsers", dashhub: "versus.yes", other: yes() },
			{ topic: "discover.editing_the_real_page", dashhub: "versus.yes", other: part("discover.in_a_separate_preview") },
			{ topic: "discover.undo_in_the_editor", dashhub: "versus.yes", other: none("discover.planned") },
			{ topic: "versus.widgets_on_the_pc_desktop", dashhub: "versus.included", other: none() },
			{ topic: "versus.ways_to_connect", dashhub: "versus.connect_dashhub", other: yes("versus.wi_fi_or_usb") },
			{ topic: "versus.google_nest_hub", dashhub: "versus.cast_from_your_pc", other: none() },
			{ topic: "versus.stream_deck_keys", dashhub: "discover.yes_over_usb", other: none() },
			{ topic: "discover.store_with_one_click_install", dashhub: "discover.extensions_themes_layouts_widgets", other: none() },
			{ topic: "versus.live_match_stats", dashhub: "versus.cs2_dota_2_league_of_legends", other: part("versus.with_a_community_add_on") },
			{ topic: "discover.lights", dashhub: "discover.lights_dashhub", other: part("discover.lights_phonebox") },
			{ topic: "versus.answers_claude_code_and_codex", dashhub: "versus.yes", other: yes() },
		],
		well: [],
		scenes: [
			{ title: "discover.while_you_play", text: "discover.your_game_library_your_discord_friends", image: GAMES },
			{ title: "discover.at_home", text: "discover.turn_on_the_lamp_warm_up", image: HOME },
			{ title: "discover.for_your_home_lab", text: "discover.containers_virtual_machines_monitors_blocked_que", image: HOMELAB },
		],
		moveOver: [
			{ from: "discover.shortcuts_and_macros", to: "discover.buttons_with_one_or_several_actions" },
			{ from: "discover.pages_and_templates", to: "discover.pages_on_a_free_grid_and" },
			{ from: "discover.rules", to: "discover.automations_that_run_when_something_changes" },
			{ from: "discover.custom_html", to: "discover.the_custom_html_widget_it_reads" },
		],
		faq: [
			{ q: "discover.what_is_the_best_phonebox_alternative", a: "discover.dashhub_does_the_same_job_on" },
			{ q: "discover.does_dashhub_work_over_usb_like", a: "discover.yes_wi_fi_is_the_quick" },
			{ q: "discover.shared_wi_fi", a: "discover.shared_wi_fi_yes" },
			{ q: "discover.can_i_answer_claude_code_from", a: "discover.yes_when_claude_code_codex_github" },
			{ q: "discover.can_i_keep_phonebox_while_i", a: "discover.yes_theyre_separate_programs_so_you" },
		],
		sources: [
			{ href: "https://github.com/ersinkoc/phonebox", label: "discover.phonebox_readme" },
			{ href: "https://github.com/ersinkoc/phonebox/blob/main/docs/GUIDE.md", label: "discover.phonebox_guide" },
			{ href: "https://github.com/ersinkoc/phonebox/blob/main/docs/SETUP.md", label: "discover.phonebox_setup" },
			{ href: "https://github.com/ersinkoc/phonebox/issues/1377", label: "discover.phonebox_bluetooth" },
			{ href: "https://github.com/ersinkoc/phonebox/blob/main/docs/COMMUNITY-ADDONS.md", label: "discover.phonebox_community_add_ons" },
		],
	},
];

export function findComparison(slug: string | undefined) {
	return COMPARISONS.find((comparison) => comparison.slug === slug);
}

export const DISCOVERY_PATHS = [PHONE_GUIDE.path, NEST_GUIDE.path, ...COMPARISONS.map(({ path }) => path)];
