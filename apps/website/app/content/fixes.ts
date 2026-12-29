import type { IconName } from "../components/ui/Icon";

export type Place = "android" | "apple" | "cast" | "browser";
/* `steps` go from the most likely cause to the least likely one. The ones the FAQ already explains come from it. */
type Fix = { id: string; q: string; steps: string[]; on?: Place[]; guide?: [to: string, title: string] };

export const PLACES: { id: Place; icon: IconName; label: string }[] = [
	{ id: "android", icon: "phone", label: "docs.on_android" },
	{ id: "apple", icon: "apple", label: "docs.popular_ipad" },
	{ id: "cast", icon: "broadcast", label: "docs.on_cast" },
	{ id: "browser", icon: "window", label: "docs.on_browser" },
];

const CONNECT: [string, string] = ["/docs/connect", "docs.connect_a_device"];
const ANDROID: [string, string] = ["/docs/android", "docs.android_companion"];
const CAST: [string, string] = ["/docs/cast", "docs.cast_to_a_display"];

export const FIXES: { id: string; title: string; fixes: Fix[] }[] = [
	{
		id: "connect",
		title: "docs-troubleshooting.connect",
		fixes: [
			{
				id: "refused",
				q: "docs-troubleshooting.refused",
				steps: ["docs-faq.allow_it_on_the_pc_its", "docs-faq.if_it_worked_before_its_address"],
				on: ["android", "apple", "browser"],
				guide: CONNECT,
			},
			{
				id: "page",
				q: "docs-troubleshooting.page",
				steps: [
					"docs-troubleshooting.page_running",
					"docs-troubleshooting.page_code",
					"docs-troubleshooting.page_wifi",
					"docs-troubleshooting.page_vpn",
					"docs-faq.on_windows_open_windows_security_then",
					"docs-troubleshooting.page_iphone",
				],
				on: ["android", "apple", "browser"],
				guide: CONNECT,
			},
			{
				id: "stuck",
				q: "docs-troubleshooting.stuck",
				steps: ["docs-faq.your_pcs_firewall_is_probably_blocking", "docs-faq.on_windows_open_windows_security_then", "docs-faq.check_that_the_screen_and_the"],
				on: ["android", "apple", "cast", "browser"],
			},
			{
				id: "same-wifi",
				q: "docs-troubleshooting.same_wifi",
				steps: ["docs-faq.same_wifi_why", "docs-faq.same_wifi_more", "docs-faq.same_wifi_firewall"],
				on: ["android", "apple", "browser"],
			},
			{
				id: "find-cast",
				q: "docs-troubleshooting.find_cast",
				steps: ["docs-troubleshooting.find_cast_on", "docs-troubleshooting.find_cast_address"],
				on: ["cast"],
				guide: CAST,
			},
			{
				id: "code",
				q: "docs-troubleshooting.code",
				steps: ["docs-troubleshooting.code_fresh", "docs-troubleshooting.code_link"],
				on: ["android"],
				guide: ANDROID,
			},
			{ id: "bluetooth", q: "docs-troubleshooting.bluetooth", steps: ["docs-faq.bluetooth_unpair", "docs-faq.bluetooth_unpair_more"], on: ["android"] },
			{
				id: "usb",
				q: "docs-troubleshooting.usb",
				steps: ["docs-troubleshooting.usb_cable", "docs-troubleshooting.usb_mode", "docs-troubleshooting.usb_prompt"],
				on: ["android"],
				guide: ["/docs/android#usb", "docs.android_companion"],
			},
			{
				id: "old-browser",
				q: "docs-troubleshooting.old_browser",
				steps: ["docs-faq.update_its_browser_dashhub_needs_safari", "docs-faq.if_an_android_tablet_cant_get", "docs-faq.on_android_2_3_to_4"],
				on: ["android", "apple", "browser"],
			},
		],
	},
	{
		id: "connected",
		title: "docs-troubleshooting.connected",
		fixes: [
			{
				id: "taps",
				q: "docs-troubleshooting.taps",
				steps: ["docs-troubleshooting.taps_control", "docs-troubleshooting.taps_cast"],
				on: ["android", "apple", "cast", "browser"],
			},
			{
				id: "unreachable",
				q: "docs-troubleshooting.unreachable",
				steps: ["docs-troubleshooting.unreachable_wake", "docs-troubleshooting.unreachable_wait", "docs-troubleshooting.unreachable_server"],
				on: ["android", "apple", "cast", "browser"],
			},
			{
				id: "again",
				q: "docs-troubleshooting.again",
				steps: ["docs-troubleshooting.again_reserve", "docs-troubleshooting.again_iphone"],
				on: ["apple", "browser"],
				guide: ["/docs/iphone-ipad#troubleshoot", "docs.popular_ipad"],
			},
			{
				id: "cast-stops",
				q: "docs-troubleshooting.cast_stops",
				steps: ["docs-faq.wait_two_minutes_dashhub_notices_and", "docs-faq.if_it_doesnt_come_back_settings"],
				on: ["cast"],
			},
		],
	},
	{
		id: "install",
		title: "docs-troubleshooting.install",
		fixes: [
			{ id: "antivirus", q: "docs-troubleshooting.antivirus", steps: ["docs-troubleshooting.antivirus_false"] },
			{ id: "smartscreen", q: "docs-troubleshooting.smartscreen", steps: ["docs-faq.click_more_info_then_run_anyway"] },
			{ id: "mac", q: "docs-troubleshooting.mac", steps: ["docs-faq.open_system_settings_then_privacy_security"] },
		],
	},
	{
		id: "apps",
		title: "docs-troubleshooting.apps",
		fixes: [
			{
				id: "discord",
				q: "docs-troubleshooting.discord",
				steps: ["docs-troubleshooting.discord_app", "docs-troubleshooting.discord_window"],
				guide: ["/docs/discord#trouble", "docs.link_discord"],
			},
			{ id: "spotify", q: "docs-troubleshooting.spotify", steps: ["docs-troubleshooting.spotify_premium"] },
			{ id: "linux-keys", q: "docs-troubleshooting.linux_keys", steps: ["docs-faq.with_the_appimage_do_the_one"] },
		],
	},
];

/** The ones the documentation shows first. */
export const COMMON_FIXES = ["refused", "page", "same-wifi", "taps", "find-cast", "antivirus"].map((id) => FIXES.flatMap((g) => g.fixes).find((f) => f.id === id)!);
