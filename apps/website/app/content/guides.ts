import type { IconName } from "../components/ui/Icon";
import { APPLE_MODELS } from "./apple";
import { COMPARISONS, NEST_GUIDE, PHONE_GUIDE } from "./discover";

export type Group = "start" | "apps" | "build" | "ideas";
export type Card = { to: string; icon: IconName; title: string; text: string; group?: Group; words?: string };

export const GUIDES: Card[] = [
	{ to: "/docs/connect", icon: "wifi", title: "docs.connect_a_device", text: "docs.connect_text", group: "start" },
	{ to: "/docs/android", icon: "phone", title: "docs.android_companion", text: "docs.pair_a_phone_or_tablet_over", group: "start" },
	{
		to: "/docs/iphone-ipad",
		icon: "phone",
		title: "docs.popular_ipad",
		text: "docs.iphone_ipad_text",
		group: "start",
		words: APPLE_MODELS.flatMap(([, models]) => models).join(" "),
	},
	{ to: "/docs/browser", icon: "computer", title: "docs.open_it_in_a_browser", text: "docs.use_a_tablet_an_ipad_an", group: "start" },
	{ to: "/docs/cast", icon: "broadcast", title: "docs.cast_to_a_display", text: "docs.show_your_deck_on_a_nest", group: "start" },
	{
		to: "/docs/server",
		icon: "house",
		title: "docs.dashhub_server",
		text: "docs.run_dashhub_on_a_pi_or",
	},
	{ to: "/docs/faq", icon: "question", title: "docs.questions_and_answers", text: "docs.screens_that_work_antivirus_warnings_privacy" },
	{ to: "/docs/troubleshooting", icon: "pulse", title: "common.fix_a_problem", text: "docs.troubleshooting_text" },
	{ to: "/docs/discord", icon: "discord", title: "docs.link_discord", text: "docs.create_the_small_discord_app_dashhub", group: "apps" },
	{
		to: "/docs/api-requests",
		icon: "terminal",
		title: "docs.show_any_web_api",
		text: "docs.call_an_api_from_your_pc",
		group: "apps",
	},
	{
		to: "/docs/webhooks",
		icon: "broadcast",
		title: "docs.webhooks",
		text: "docs.send_a_value_a_banner_or",
		group: "apps",
	},
	{
		to: "/docs/mcp",
		icon: "robot",
		title: "docs.ai_assistants_mcp",
		text: "docs.let_claude_or_another_ai_app",
		group: "apps",
	},
	{
		to: "/docs/custom-html",
		icon: "apps",
		title: "docs.custom_html_widgets",
		text: "docs.write_your_own_widget_in_html",
		group: "build",
	},
	{ to: "/docs/themes", icon: "sparkle", title: "common.themes", text: "docs.change_the_colors_font_and_corners", group: "build" },
	{ to: "/docs/profiles", icon: "dashboard", title: "common.profiles", text: "docs.export_a_whole_setup_import_one", group: "build" },
	{ to: "/docs/widgets", icon: "copy", title: "docs.copy_and_share_widgets", text: "docs.copy_a_widget_as_code_paste", group: "build" },
	{ to: "/publishing", icon: "puzzle", title: "common.publish_an_extension", text: "docs.put_a_plugin_in_a_public", group: "build" },
	{ to: "/developers", icon: "terminal", title: "common.developer_docs", text: "docs.developer_docs_text" },
	{ to: PHONE_GUIDE.path, icon: "phone", title: PHONE_GUIDE.linkText, text: "docs.turn_the_phone_or_tablet_in", group: "ideas" },
	{
		to: NEST_GUIDE.path,
		icon: "dashboard",
		title: NEST_GUIDE.linkText,
		text: "docs.what_a_nest_hub_on_your",
		group: "ideas",
	},
];

export const COMPARE: Card[] = COMPARISONS.map((c) => ({ to: c.path, icon: "gamepad", title: `DashHub vs ${c.name}`, text: c.description }));
