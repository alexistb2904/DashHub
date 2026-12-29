import { useEffect, useMemo, useRef, useState } from "react";
import { env } from "../../../server/env";
import { Anchor } from "../../components/ui/Anchor";
import { Icon } from "../../components/ui/Icon";
import { Rich } from "../../components/ui/Rich";
import { DISCORD, crumbs, faqPage, plain, seo } from "../../seo";
import faqCss from "../../styles/faq.css?url";
import type { Route } from "./+types/faq";
import { lang, rich, t } from "../../i18n";
import { Link } from "../../link";
import { fold } from "../../search";

type Part = string | [label: string, text: string][];
type Question = { id: string; q: string; a: string; more?: Part[]; also?: string };
type Group = { id: string; title: string; questions: Question[] };

const REPO = "https://github.com/alexistb2904/DashHub";
const DOCS = `${REPO}/blob/main/docs`;

const COMMON: [id: string, label: string][] = [
	["free", "docs-faq.is_it_free"],
	["which-screens", "docs-faq.which_screens_work"],
	["apps", "docs-faq.which_apps"],
	["data", "common.privacy"],
	["virus", "docs-faq.antivirus"],
	["refused", "docs-faq.my_phone_is_refused"],
];

export const GROUPS: Group[] = [
	{
		id: "start",
		title: "docs-faq.before_you_install",
		questions: [
			{
				id: "what",
				q: "docs-faq.what_is_dashhub",
				a: "docs-faq.an_app_for_your_pc_that",
				more: ["docs-faq.you_tap_that_screen_to_run", "docs-faq.you_can_try_the_editor_in"],
			},
			{
				id: "free",
				q: "docs-faq.is_it_free",
				a: "docs-faq.yes_all_of_it_with_no",
				also: "docs-faq.price_cost_pay_premium_trial_open",
			},
			{
				id: "need",
				q: "docs-faq.what_do_i_need",
				a: "docs-faq.a_pc_with_windows_10_or",
				more: ["docs-faq.the_screen_can_be_an_android"],
				also: "requirements",
			},
			{
				id: "pc-on",
				q: "docs-faq.does_my_pc_have_to_stay",
				a: "docs-faq.yes_dashhub_runs_on_it_when",
				more: ["docs-faq.if_you_want_your_screens_on"],
				also: "docs-faq.sleep_off_shutdown_standby_always",
			},
			{
				id: "account",
				q: "docs-faq.do_i_need_an_account_or",
				a: "docs-faq.no_account_and_no_admin_rights",
				more: ["docs-faq.on_windows_the_installer_sets_dashhub", "docs-faq.some_extensions_ask_you_to_sign"],
				also: "docs-faq.administrator_sudo_login_register",
			},
			{
				id: "setup",
				q: "docs-faq.how_long_does_setup_take",
				a: "docs-faq.a_few_minutes_an_assistant_connects",
				more: ["docs-faq.you_pick_the_language_the_screen"],
			},
			{
				id: "stream-deck",
				q: "docs-faq.do_i_need_a_stream_deck",
				a: "docs-faq.no_dashhub_puts_keys_sliders_and",
				more: ["docs-faq.if_you_have_a_stream_deck", "docs-faq.see_how_dashhub_compares_with_stream"],
				also: "docs-faq.elgato_alternative_macro_pad",
			},
			{
				id: "languages",
				q: "docs-faq.which_languages_does_the_app_speak",
				a: "docs-faq.sixteen_dashhub_follows_your_systems_language",
				more: ["docs-faq.chinese_dutch_english_french_german_indonesian"],
				also: "translation",
			},
			{
				id: "performance",
				q: "docs-faq.will_it_slow_my_pc_down",
				a: "docs-faq.it_shouldnt_dashhubs_server_uses_about",
				also: "docs-faq.performance_fps_ram_cpu_games_resources",
			},
		],
	},
	{
		id: "screens",
		title: "docs-faq.screens_and_devices",
		questions: [
			{
				id: "which-screens",
				q: "docs-faq.which_screens_work",
				a: "docs-faq.almost_anything_that_opens_a_web",
				more: [
					[
						["docs-faq.android_phone_or_tablet", "docs-faq.yes_with_the_companion_app_on"],
						["docs-faq.ipad_iphone_laptop_second_monitor", "docs-faq.yes_in_safari_17_chrome_or"],
						["docs-faq.google_nest_hub", "docs-faq.yes_with_touch_the_1st_generation"],
						["docs-faq.nest_hub_max_lenovo_smart_display", "docs-faq.should_work_with_touch_going_by"],
						["docs-faq.chromecast_google_tv_tvs_with_cast", "docs-faq.shows_your_pages_but_you_cant"],
						["docs-faq.amazon_echo_show", "docs-faq.yes_in_its_silk_browser_with"],
						["docs-faq.nest_mini_nest_audio_lenovo_smart", "docs-faq.no_they_have_no_screen_or"],
					],
				],
				also: "docs-faq.compatible_compatibility_supported_devices_raspb",
			},
			{
				id: "tablet",
				q: "docs-faq.does_it_work_on_an_ipad",
				a: "docs-faq.yes_open_the_address_dashhub_shows",
				more: ["docs-faq.the_address_and_its_qr_code", "docs-faq.on_android_the_free_companion_app"],
				also: "docs-faq.ios_safari",
			},
			{
				id: "android-app",
				q: "docs-faq.what_does_the_android_app_add",
				a: "docs-faq.full_screen_brightness_a_standby_clock",
				more: ["docs-faq.the_pc_shows_the_phones_battery", "docs-faq.it_connects_over_wi_fi_a"],
				also: "docs-faq.companion_apk_usb_cable_wired_adb",
			},
			{
				id: "no-wifi",
				q: "docs-faq.no_wifi",
				a: "docs-faq.no_wifi_yes",
				more: ["docs-faq.no_wifi_limits"],
				also: "docs-faq.no_wifi_also",
			},
			{
				id: "bluetooth",
				q: "docs-faq.bluetooth",
				a: "docs-faq.bluetooth_yes",
				more: ["docs-faq.bluetooth_slow", "docs-faq.bluetooth_switch"],
			},
			{
				id: "without-nest",
				q: "docs-faq.can_i_use_dashhub_without_a",
				a: "docs-faq.yes_an_old_phone_a_tablet",
				more: ["docs-faq.for_a_second_monitor_on_the"],
			},
			{
				id: "nest-install",
				q: "docs-faq.do_i_need_a_jailbreak_or",
				a: "docs-faq.no_dashhub_sends_its_pages_over",
				more: ["docs-faq.you_dont_turn_on_developer_mode"],
				also: "docs-faq.root_firmware_chromecast",
			},
			{
				id: "echo-show",
				q: "docs-faq.can_i_use_dashhub_on_an",
				a: "docs-faq.yes_in_its_silk_browser_you",
				more: ["docs-faq.connect_the_echo_show_to_the", "docs-faq.silk_can_go_back_to_the"],
				also: "alexa",
			},
			{
				id: "how-many",
				q: "docs-faq.how_many_screens_can_i_use",
				a: "docs-faq.up_to_16_cast_displays_and",
				more: ["docs-faq.each_screen_can_show_its_own"],
				also: "docs-faq.multiple_several",
			},
			{
				id: "view-only",
				q: "docs-faq.can_a_screen_just_watch_without",
				a: "docs-faq.yes_you_set_each_device_to",
				more: ["docs-faq.on_a_view_only_screen_taps"],
				also: "docs-faq.lock_kids_guest_read_only_permission",
			},
		],
	},
	{
		id: "extensions",
		title: "docs-faq.apps_widgets_and_extensions",
		questions: [
			{
				id: "apps",
				q: "docs-faq.which_apps_does_it_work_with",
				a: "docs-faq.more_than_50_extensions_come_with",
				more: [
					[
						["docs-faq.music_and_sound", "docs-faq.spotify_media_keys_synced_lyrics_sonos"],
						["docs-faq.streaming", "docs-faq.obs_studio_streamlabs_streamer_bot_twitch"],
						["docs-faq.chat_and_calls", "docs-faq.discord_slack_microsoft_teams_zoom_google"],
						["docs-faq.work", "docs-faq.mail_calendars_reminders_notes_github_trello"],
						["docs-faq.ai_agents", "docs-faq.claude_code_codex_github_copilot_cursor"],
						["docs-faq.home", "docs-faq.home_assistant_google_home_philips_hue"],
						["docs-faq.games", "docs-faq.steam_epic_games_gog_xbox_live"],
						["docs-faq.films_and_series", "docs-faq.plex_jellyfin_kodi"],
						["docs-faq.your_pc", "docs-faq.apps_power_volume_clipboard_notifications_batter"],
						["docs-faq.servers_and_network", "docs-faq.docker_proxmox_tailscale_uptime_kuma_pi"],
						["docs-faq.feeds_and_data", "docs-faq.weather_rss_stocks_and_crypto_website"],
					],
					"docs-faq.the_store_has_more_made_by",
				],
				also: "docs-faq.integrations_plugins_compatible_supported",
			},
			{
				id: "agents",
				q: "docs-faq.which_ai_agents_can_i_answer",
				a: "docs-faq.claude_code_codex_github_copilot_cli",
				more: [
					[
						["docs-faq.allow_or_deny_from_the_screen", "docs-faq.claude_code_codex_github_copilot_cli_2"],
						["docs-faq.the_same_once_you_turn_it", "docs-faq.cursor_and_terminal_commands_in_antigravity"],
						["docs-faq.you_only_see_what_they_do", "docs-faq.gemini_cli_amp_hermes_agent_grok"],
					],
					"docs-faq.if_you_dont_answer_in_time",
				],
				also: "docs-faq.permission_approve",
			},
			{
				id: "automations",
				q: "docs-faq.can_it_do_things_on_its",
				a: "docs-faq.yes_an_automation_runs_your_actions",
				more: ["docs-faq.for_example_one_shortcut_can_turn"],
				also: "docs-faq.automate_schedule_macro_trigger_routine_sequence",
			},
			{
				id: "themes",
				q: "docs-faq.can_i_change_how_it_looks",
				a: "docs-faq.yes_pick_a_theme_or_change",
				more: ["docs-faq.dashhub_comes_with_six_themes_each"],
				also: "docs-faq.color_colour_dark_light_mode_customize",
			},
			{
				id: "custom-html",
				q: "docs-faq.can_i_build_my_own_widget",
				a: "docs-faq.yes_add_a_custom_html_widget",
				more: ["docs-faq.it_can_read_the_dashhub_values"],
			},
			{
				id: "write",
				q: "docs-faq.can_i_write_my_own_extension",
				a: "docs-faq.yes_a_simple_one_is_a",
				more: ["docs-faq.start_with_writing_a_plugin_then"],
				also: "docs-faq.plugin_developer_api_python",
			},
			{
				id: "store",
				q: "docs-faq.is_whats_in_the_store_safe",
				a: "docs-faq.not_automatically_install_only_what_you",
				more: ["docs-faq.the_first_submission_of_every_extension", "docs-faq.the_extensions_that_come_with_dashhub"],
				also: "docs-faq.review_reviewed_malware_security_community_trust",
			},
			{
				id: "import",
				q: "docs-faq.is_it_safe_to_import_someone",
				a: "docs-faq.mostly_nothing_runs_during_the_import",
				more: ["docs-faq.dashhub_first_shows_what_the_file", "docs-faq.custom_html_widgets_are_real_code"],
			},
		],
	},
	{
		id: "privacy",
		title: "docs-faq.privacy_and_your_network",
		questions: [
			{
				id: "data",
				q: "docs-faq.what_data_leaves_my_pc",
				a: "docs-faq.only_what_a_feature_needs_to",
				more: [
					[
						["docs-faq.updates", "docs-faq.dashhub_asks_github_for_its_latest"],
						["docs-faq.the_store", "docs-faq.if_you_installed_something_from_it"],
						["common.extensions", "docs-faq.each_one_contacts_its_own_service"],
						["docs-faq.suggestions", "docs-faq.your_message_the_app_version_your"],
					],
					"docs-faq.your_pages_keys_activity_history_and",
				],
				also: "docs-faq.telemetry_tracking_gdpr_collect_personal_analyti",
			},
			{
				id: "internet",
				q: "docs-faq.does_it_need_the_internet",
				a: "docs-faq.not_between_your_pc_and_your",
				more: ["docs-faq.the_extensions_that_use_an_online"],
				also: "docs-faq.offline_cloud",
			},
			{
				id: "wifi",
				q: "docs-faq.can_someone_else_on_my_wi",
				a: "docs-faq.not_unless_you_let_them_dashhub",
				more: ["docs-faq.you_allow_devices_one_at_a", "docs-faq.a_screen_can_only_run_the"],
				also: "docs-faq.security_hack_network",
			},
			{
				id: "remote",
				q: "docs-faq.can_i_use_it_away_from",
				a: "docs-faq.yes_through_a_vpn_such_as",
				more: ["docs-faq.install_the_vpn_on_the_pc", "docs-faq.forwarding_a_port_on_your_router"],
				also: "docs-faq.outside_internet_port_forward_4g",
			},
			{
				id: "secrets",
				q: "docs-faq.where_are_my_passwords_and_tokens",
				a: "docs-faq.on_your_pc_in_dashhubs_own",
				also: "docs-faq.credentials_keys",
			},
		],
	},
	{
		id: "antivirus",
		title: "docs-faq.antivirus_and_security_warnings",
		questions: [
			{
				id: "virus",
				q: "docs-faq.my_antivirus_flags_the_installer_is",
				a: "docs-faq.no_its_a_false_positive_from",
				more: ["docs-faq.dashhub_presses_keys_opens_and_closes", "docs-faq.all_the_code_is_on_github"],
				also: "docs-faq.malware_trojan_virustotal_defender",
			},
			{
				id: "smartscreen",
				q: "docs-faq.windows_shows_a_blue_windows_protected",
				a: "docs-faq.click_more_info_then_run_anyway",
				also: "docs-faq.unknown_publisher_blocked",
			},
			{
				id: "mac-blocked",
				q: "docs-faq.macos_wont_open_dashhub",
				a: "docs-faq.open_system_settings_then_privacy_security",
				more: ["docs-faq.macos_blocks_the_first_launch_because"],
				also: "docs-faq.gatekeeper_damaged_notarized",
			},
		],
	},
	{
		id: "versions",
		title: "docs-faq.install_update_and_move",
		questions: [
			{
				id: "which-download",
				q: "docs-faq.which_version_should_i_download",
				a: "docs-faq.the_download_page_picks_the_right",
				more: [
					[
						["docs-faq.windows_10_and_11", "docs-faq.the_64_bit_installer_setup_exe"],
						["docs-faq.mac_with_apple_silicon", "docs-faq.the_dmg_that_ends_in_aarch64"],
						["docs-faq.mac_with_an_intel_processor", "docs-faq.the_dmg_that_ends_in_x64"],
						["docs-faq.debian_ubuntu_mint_pop_os", "docs-faq.the_deb"],
						["docs-faq.fedora_opensuse", "docs-faq.the_rpm"],
						["docs-faq.arch_manjaro_and_other_linux", "docs-faq.the_appimage"],
					],
				],
				also: "docs-faq.installer_32_bit_m1_exe_dmg",
			},
			{
				id: "updates",
				q: "docs-faq.does_it_update_itself",
				a: "docs-faq.yes_it_downloads_the_new_version",
				more: ["docs-faq.the_button_is_in_settings_updates", "docs-faq.dashhub_server_doesnt_update_itself_it"],
				also: "docs-faq.upgrade_version",
			},
			{
				id: "mac",
				q: "docs-faq.is_the_macos_version_complete",
				a: "docs-faq.nearly_its_newer_than_the_others",
				more: ["docs-faq.macos_asks_you_to_allow_dashhub", "docs-faq.if_something_doesnt_work_on_yours"],
				also: "docs-faq.apple_macbook",
			},
			{
				id: "linux",
				q: "docs-faq.does_linux_get_the_same_features",
				a: "docs-faq.nearly_all_of_them_it_was",
				more: ["docs-faq.logitech_g_hub_and_steelseries_sonar"],
				also: "docs-faq.ubuntu_arch_fedora",
			},
			{
				id: "server",
				q: "docs-faq.can_it_run_without_a_pc",
				a: "docs-faq.yes_dashhub_server_runs_on_a",
				more: ["docs-faq.it_keeps_your_screens_and_automations", "docs-faq.media_keys_volume_discord_and_the"],
				also: "docker nas synology home lab headless self-host",
			},
			{
				id: "several-pcs",
				q: "docs-faq.can_i_control_several_pcs_from",
				a: "docs-faq.yes_by_linking_each_pc_to",
				more: ["docs-faq.their_actions_then_appear_under_each"],
				also: "docs-faq.multiple_computers_laptop_work",
			},
			{
				id: "backup",
				q: "docs-faq.how_do_i_back_up_my",
				a: "docs-faq.in_the_editor_open_profiles_and",
				more: ["docs-faq.the_file_leaves_out_passwords_tokens", "docs-faq.to_get_your_earlier_pages_back"],
				also: "docs-faq.transfer_restore_new_computer_export_import",
			},
			{
				id: "changes",
				q: "docs-faq.what_does_dashhub_change_on_my",
				a: "docs-faq.it_installs_for_your_user_keeps",
				more: [
					[
						["docs-faq.windows", "%APPDATA%\\com.dashhub.desktop"],
						["macOS", "~/Library/Application Support/com.dashhub.desktop"],
						["docs-faq.linux", "~/.local/share/com.dashhub.desktop"],
					],
					"docs-faq.you_can_turn_off_the_start",
				],
				also: "docs-faq.startup_autostart_files_folder_data_location",
			},
			{
				id: "uninstall",
				q: "docs-faq.how_do_i_uninstall_it_and",
				a: "docs-faq.remove_it_like_any_other_app",
				more: [
					"docs-faq.if_you_connected_ai_agents_remove",
					[
						["docs-faq.windows", "docs-faq.settings_apps_installed_apps"],
						["macOS", "docs-faq.turn_off_the_start_at_sign"],
						["docs-faq.linux", "docs-faq.your_package_manager_or_delete_the"],
					],
					"docs-faq.the_folders_location_is_under_what",
				],
				also: "docs-faq.remove_delete",
			},
		],
	},
	{
		id: "trouble",
		title: "docs-faq.something_isnt_working",
		questions: [
			{
				id: "refused",
				q: "docs-faq.my_tablet_or_phone_gets_refused",
				a: "docs-faq.allow_it_on_the_pc_its",
				more: ["docs-faq.if_it_worked_before_its_address"],
				also: "docs-faq.access_denied_blocked_doesnt_have_access",
			},
			{
				id: "same-wifi",
				q: "docs-faq.same_wifi",
				a: "docs-faq.same_wifi_why",
				more: ["docs-faq.same_wifi_more", "docs-faq.same_wifi_firewall"],
				also: "docs-faq.same_wifi_also",
			},
			{
				id: "bluetooth-no-answer",
				q: "docs-faq.bluetooth_no_answer",
				a: "docs-faq.bluetooth_unpair",
				more: ["docs-faq.bluetooth_unpair_more"],
				also: "docs-faq.bluetooth_unpair_also",
			},
			{
				id: "blank",
				q: "docs-faq.the_page_shows_on_the_screen",
				a: "docs-faq.your_pcs_firewall_is_probably_blocking",
				more: ["docs-faq.on_windows_open_windows_security_then", "docs-faq.check_that_the_screen_and_the"],
				also: "docs-faq.firewall_white_black_loading_connecting_stuck",
			},
			{
				id: "old-browser",
				q: "docs-faq.my_old_tablet_says_its_browser",
				a: "docs-faq.update_its_browser_dashhub_needs_safari",
				more: ["docs-faq.if_an_android_tablet_cant_get", "docs-faq.on_android_2_3_to_4"],
				also: "docs-faq.webview_outdated_blank",
			},
			{
				id: "cast-drops",
				q: "docs-faq.my_nest_hub_stops_showing_dashhub",
				a: "docs-faq.wait_two_minutes_dashhub_notices_and",
				more: ["docs-faq.if_it_doesnt_come_back_settings"],
				also: "docs-faq.chromecast_disconnect_drops_cast",
			},
			{
				id: "spotify",
				q: "docs-faq.the_spotify_keys_dont_do_anything",
				a: "docs-faq.they_need_spotify_premium_spotify_refuses",
				more: ["docs-faq.the_now_playing_widget_still_plays"],
			},
			{
				id: "linux-keys",
				q: "docs-faq.keys_dont_type_anything_on_linux",
				a: "docs-faq.with_the_appimage_do_the_one",
				also: "docs-faq.uinput_udev",
			},
			{
				id: "bug",
				q: "docs-faq.where_do_i_report_a_bug",
				a: "docs-faq.on_github_say_which_system_youre",
				also: "docs-faq.issue_crash_contact_support_help_discord",
			},
			{
				id: "suggest",
				q: "docs-faq.how_do_i_suggest_a_feature",
				a: "docs-faq.in_the_app_open_settings_updates",
				more: ["docs-faq.its_anonymous_our_replies_show_up"],
				also: "docs-faq.idea_request_feedback",
			},
		],
	},
	{
		id: "site",
		title: "docs-faq.this_website_and_your_account",
		questions: [
			{
				id: "site-account",
				q: "docs-faq.when_do_i_need_an_account",
				a: "docs-faq.only_to_publish_like_rate_or",
				more: ["docs-faq.you_sign_in_with_github_or"],
				also: "docs-faq.sign_in_login_register",
			},
			{
				id: "delete-account",
				q: "docs-faq.how_do_i_delete_my_account",
				a: "docs-faq.use_delete_my_account_at_the",
				more: ["docs-faq.this_deletes_everything_you_published_your", "docs-faq.you_can_download_a_copy_of"],
				also: "docs-faq.gdpr_remove_erase_export",
			},
			{
				id: "report",
				q: "docs-faq.how_do_i_report_something_in",
				a: "docs-faq.write_to_us_with_the_link",
				also: "docs-faq.copyright_dmca_abuse_illegal_malware_comment",
			},
		],
	},
];

type Cell = boolean | string;
const COMPARE: { feature: string; cells: [Cell, Cell, Cell] }[] = [
	{ feature: "docs-faq.package", cells: ["docs-faq.64_bit_installer", "docs-faq.linux_packages", "docs-faq.macos_package"] },
	{ feature: "docs-faq.tested", cells: ["docs-faq.every_day", "docs-faq.on_kde_plasma", "docs-faq.on_a_few_macs"] },
	{ feature: "docs-faq.pages_editor_profiles_and_automations", cells: [true, true, true] },
	{ feature: "docs-faq.cast_to_a_nest_hub_or", cells: [true, true, true] },
	{ feature: "docs-faq.ai_agents_discord_and_online_services", cells: [true, true, true] },
	{ feature: "docs-faq.profiles_that_follow_the_app_in", cells: [true, "docs-faq.x11_kde_hyprland_and_sway", true] },
	{ feature: "docs-faq.keyboard_mouse_apps_lock_and_sleep", cells: [true, true, "docs-faq.with_accessibility_allowed"] },
	{ feature: "docs-faq.volume_and_clipboard", cells: [true, true, true] },
	{ feature: "docs-faq.now_playing", cells: [true, true, "docs-faq.off_until_you_turn_it_on"] },
	{ feature: "docs-faq.desktop_notifications", cells: [true, true, "docs-faq.with_full_disk_access"] },
	{
		feature: "docs-faq.batteries",
		cells: ["docs-faq.bluetooth_logitech_g_hub_xbox_and", "docs-faq.devices_your_system_reports_steelseries_headsets", "docs-faq.the_mac_bluetooth_airpods_game_controllers"],
	},
	{ feature: "SteelSeries", cells: ["docs-faq.sonar_through_steelseries_gg", "docs-faq.arctis_headsets", false] },
	{ feature: "docs-faq.updates_itself", cells: [true, true, true] },
];

const flat = (part: Part) => (typeof part === "string" ? plain(part) : part.map(([label, text]) => `${t(label)}: ${plain(text)}`).join("\n"));
const index = () =>
	GROUPS.map((group) => ({
		...group,
		questions: group.questions.map((item) => {
			const front = fold(`${t(item.q)} ${plain(item.a)} ${t(item.also ?? "")}`);
			return { ...item, front, all: `${front} ${fold((item.more ?? []).map(flat).join(" "))}` };
		}),
	}));

export const loader = () => ({ origin: env.publicUrl });

export const links: Route.LinksFunction = () => [{ rel: "stylesheet", href: faqCss }];

export function meta({ loaderData: data }: Route.MetaArgs) {
	const origin = data?.origin ?? "";
	return seo({
		title: t("docs-faq.dashhub_faq_phones_tablets_nest_hub"),
		description: t("docs-faq.which_phones_tablets_screens_and_apps"),
		origin,
		path: "/docs/faq",
		jsonLd: [
			faqPage(GROUPS.flatMap((g) => g.questions).map((item) => ({ q: item.q, a: [item.a, ...(item.more ?? [])].map(flat).join("\n\n") }))),
			crumbs(origin, [
				["DashHub", "/"],
				[t("common.docs"), "/docs"],
				["FAQ", "/docs/faq"],
			]),
		],
	});
}

function openAnswer(hash: string) {
	const target = hash.length > 1 && document.getElementById(decodeURIComponent(hash.slice(1)));
	if (target instanceof HTMLDetailsElement) target.open = true;
}

function Mark({ cell }: { cell: Cell }) {
	if (cell === true) return <Icon name="check" size={20} label={t("docs-faq.yes")} />;
	if (cell === false) return <span className="no">{t("docs-faq.no")}</span>;
	return <>{t(cell)}</>;
}

function Row({ item, open, hidden }: { item: Question; open?: boolean; hidden: boolean }) {
	if (!item.more)
		return (
			<div id={item.id} className="faq-item" hidden={hidden}>
				<div className="faq-line">
					<strong>
						{t(item.q)}
						<Anchor id={item.id} />
					</strong>
					<p>
						<Rich text={item.a} />
					</p>
				</div>
			</div>
		);
	return (
		<details id={item.id} className="faq-item" open={open} hidden={hidden}>
			<summary className="faq-line">
				<strong>
					{t(item.q)}
					<Anchor id={item.id} />
				</strong>
				<span>{plain(item.a)}</span>
				<Icon name="chevron" size={20} />
			</summary>
			<div className="faq-answer">
				{item.more.map((part, i) =>
					typeof part === "string" ? (
						<p key={i}>
							<Rich text={part} />
						</p>
					) : (
						<dl key={i}>
							{part.map(([label, text]) => (
								<div key={label}>
									<dt>{t(label)}</dt>
									<dd>
										<Rich text={text} />
									</dd>
								</div>
							))}
						</dl>
					)
				)}
			</div>
		</details>
	);
}

function Compare() {
	return (
		<div id="compare" className="compare">
			<h3>
				{t("docs-faq.what_each_version_can_do")}
				<Anchor id="compare" />
			</h3>
			<div className="compare-scroll" role="region" aria-labelledby="compare-caption" tabIndex={0}>
				<table>
					<caption id="compare-caption" className="sr">
						{t("docs-faq.dashhub_on_windows_linux_and_macos")}
					</caption>
					<thead>
						<tr>
							<td />
							<th scope="col">
								<Icon name="windows" size={18} />
								{t("docs-faq.windows")}
							</th>
							<th scope="col">
								<Icon name="linux" size={18} />
								{t("docs-faq.linux")}
							</th>
							<th scope="col">
								<Icon name="apple" size={18} />
								{t("docs-faq.macos")}
							</th>
						</tr>
					</thead>
					<tbody>
						{COMPARE.map((row) => (
							<tr key={row.feature}>
								<th scope="row">{t(row.feature)}</th>
								{row.cells.map((cell, i) => (
									<td key={i} className={typeof cell === "string" ? "text" : undefined}>
										<Mark cell={cell} />
									</td>
								))}
							</tr>
						))}
					</tbody>
				</table>
			</div>
		</div>
	);
}

export default function Faq() {
	const [query, setQuery] = useState("");
	const search = useRef<HTMLInputElement>(null);
	const words = fold(query).split(/\s+/).filter(Boolean);
	const searching = words.length > 0;
	const language = lang();
	const all = useMemo(index, [language]);
	const groups = all.map((g) => ({ ...g, matches: g.questions.filter((item) => words.every((w) => item.all.includes(w))) }));
	const found = groups.reduce((n, g) => n + g.matches.length, 0);

	useEffect(() => {
		const sync = () => openAnswer(location.hash);
		sync();
		addEventListener("hashchange", sync);
		return () => removeEventListener("hashchange", sync);
	}, []);

	const jump = (e: React.MouseEvent) => {
		const link = (e.target as HTMLElement).closest<HTMLAnchorElement>('a[href^="#"]');
		if (!link) return;
		setQuery("");
		openAnswer(link.hash);
	};
	const clear = () => {
		setQuery("");
		search.current?.focus();
	};

	return (
		<main id="main" className="page faq-page" onClick={jump}>
			<header className="faq-head">
				<div>
					<p className="crumbs">{rich("docs-faq.docs_faq", [<Link key={0} to="/docs" />])}</p>
					<h1>{t("docs-faq.questions_and_answers")}</h1>
				</div>
				<div className="faq-find">
					<search className="search">
						<Icon name="search" size={22} />
						<label className="sr" htmlFor="faq-q">
							{t("docs-faq.search_the_questions")}
						</label>
						<input
							ref={search}
							id="faq-q"
							type="search"
							placeholder={t("docs-faq.ipad_antivirus_backup")}
							autoComplete="off"
							value={query}
							onChange={(e) => setQuery(e.target.value)}
						/>
					</search>
					<ul className="chips" aria-label={t("docs-faq.common_questions")}>
						{COMMON.map(([id, label]) => (
							<li key={id}>
								<a className="chip" href={`#${id}`}>
									{t(label)}
								</a>
							</li>
						))}
					</ul>
				</div>
			</header>

			<div className="faq-layout">
				<nav className={searching ? "faq-toc searching" : "faq-toc"} aria-label={t("docs-faq.topics")}>
					<ul>
						{GROUPS.map((g) => (
							<li key={g.id}>
								<a href={`#${g.id}`}>{t(g.title)}</a>
							</li>
						))}
						<li>
							<a href="#compare">{t("docs-faq.windows_linux_and_macos_compared")}</a>
						</li>
					</ul>
				</nav>

				<div className="faq-body">
					<p className={searching && found ? "faq-count" : "sr"} role="status">
						{searching && (found ? t(found === 1 ? "docs-faq.one_answer" : "docs-faq.n_answers", found) : t("docs-faq.no_answers"))}
					</p>
					{groups.map((g) => (
						<section key={g.id} id={g.id} hidden={!g.matches.length} className="faq-group" aria-labelledby={`${g.id}-title`}>
							<h2 id={`${g.id}-title`}>
								{t(g.title)}
								<Anchor id={g.id} />
							</h2>
							{g.questions.map((item) => (
								<Row
									key={item.id}
									item={item}
									hidden={!g.matches.includes(item)}
									open={searching && !words.every((w) => item.front.includes(w)) ? true : undefined}
								/>
							))}
							{g.id === "versions" && !searching && <Compare />}
						</section>
					))}

					{searching && !found && (
						<div className="faq-none">
							<h2>{t("docs-faq.nothing_here_about", query.trim())}</h2>
							<p>{t("docs-faq.try_one_word_such_as_the")}</p>
							<button type="button" className="btn" onClick={clear}>
								{t("docs-faq.clear_the_search")}
							</button>
						</div>
					)}

					<aside className="faq-more">
						<div>
							<h2>{t("docs-faq.didnt_find_it")}</h2>
							<p>{t("docs-faq.ask_on_discord_or_open_an")}</p>
						</div>
						<div className="actions">
							<a className="btn primary" href={DISCORD} target="_blank" rel="noopener">
								<Icon name="discord" size={18} />
								{t("docs-faq.ask_on_discord")}
							</a>
							<a className="btn" href={`${REPO}/issues`}>
								<Icon name="github" size={18} />
								{t("docs-faq.open_an_issue")}
							</a>
						</div>
					</aside>
				</div>
			</div>
		</main>
	);
}
