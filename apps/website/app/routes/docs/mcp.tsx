import { env } from "../../../server/env";
import { DocCodeBlock } from "../../components/docs/DocCodeBlock";
import { Anchor } from "../../components/ui/Anchor";
import { DocPage, DocTable } from "../../components/docs/DocPage";
import { article, crumbs, howTo, seo } from "../../seo";
import type { Route } from "./+types/mcp";
import { rich, t } from "../../i18n";
import { Link } from "../../link";

const ADDRESS = "http://127.0.0.1:PORT/p/mcp/rpc?key=YOUR-KEY";
const LEVELS = [
	["docs-mcp.look", "docs-mcp.only_look"],
	["docs-mcp.use", "docs-mcp.look_press_your_buttons_and_show"],
	["docs-mcp.change", "docs-mcp.all_of_that_plus_change_the"],
];

const TITLE = "docs-mcp.connect_claude_or_another_ai_app";
const DESCRIPTION = "docs-mcp.turn_on_dashhubs_mcp_server_and";

const STEPS = [
	{ name: "docs-mcp.turn_the_extension_on", text: "docs-mcp.in_the_dashhub_editor_open_extensions" },
	{ name: "docs-mcp.choose_what_the_ai_may_do", text: "docs-mcp.pick_one_of_the_three_levels" },
	{ name: "docs-mcp.copy_the_address", text: "docs-mcp.the_extension_shows_an_address_that" },
	{ name: "docs-mcp.add_it_to_your_ai_app", text: "docs-mcp.give_the_address_to_your_ai" },
	{ name: "docs-mcp.ask_for_something", text: "docs-mcp.ask_the_ai_what_is_on" },
];

const CLAUDE_CODE = 'claude mcp add --transport http dashhub "http://127.0.0.1:PORT/p/mcp/rpc?key=YOUR-KEY"';

const CLAUDE_DESKTOP = `{
  "mcpServers": {
    "dashhub": {
      "command": "npx",
      "args": ["mcp-remote", "${ADDRESS}", "--allow-http"]
    }
  }
}`;

const OTHER = `{
  "mcpServers": {
    "dashhub": {
      "type": "http",
      "url": "${ADDRESS}"
    }
  }
}`;

const TOOLS: [level: string, tool: string, does: string][] = [
	["docs-mcp.look", "get_deck", "docs-mcp.every_page_and_the_widgets_on"],
	["docs-mcp.look", "get_page", "docs-mcp.one_page_with_every_field_of"],
	["docs-mcp.look", "get_state", "docs-mcp.what_the_deck_shows_right_now"],
	["docs-mcp.look", "list_actions", "docs-mcp.the_actions_a_button_can_run"],
	["docs-mcp.look", "list_widget_types", "docs-mcp.the_widgets_a_page_can_hold"],
	["docs-mcp.look", "get_examples", "docs-mcp.ready_made_pages_to_learn_from"],
	["docs-mcp.look", "get_html_guide", "docs-mcp.how_to_write_a_custom_html"],
	["docs-mcp.look", "get_logic", "docs-mcp.the_sequences_automations_and_profiles_in"],
	["docs-mcp.look", "get_options", "docs-mcp.the_real_values_a_setting_accepts"],
	["docs-mcp.look", "list_extensions", "docs-mcp.every_extension_whether_it_is_on"],
	["docs-mcp.look", "get_extension", "docs-mcp.one_extensions_settings_passwords_and_tokens"],
	["docs-mcp.use", "press_button", "docs-mcp.press_a_button_as_a_finger"],
	["docs-mcp.use", "set_slider", "docs-mcp.move_a_slider"],
	["docs-mcp.use", "set_variable", "docs-mcp.set_a_deck_variable"],
	["docs-mcp.use", "show_message", "docs-mcp.show_a_banner_on_your_screens"],
	["docs-mcp.change", "run_actions", "docs-mcp.run_actions_without_a_button"],
	["docs-mcp.change", "add_widgets", "docs-mcp.add_one_or_several_widgets_to"],
	["docs-mcp.change", "update_widget", "docs-mcp.edit_a_widget_move_it_resize"],
	["docs-mcp.change", "remove_widget", "docs-mcp.remove_a_widget"],
	["docs-mcp.change", "add_page", "docs-mcp.add_an_empty_page"],
	["docs-mcp.change", "update_page", "docs-mcp.rename_a_page_change_its_icon"],
	["docs-mcp.change", "remove_page", "docs-mcp.remove_a_page_and_what_is"],
	["docs-mcp.change", "save_sequence", "docs-mcp.create_or_change_a_sequence"],
	["docs-mcp.change", "save_automation", "docs-mcp.create_or_change_an_automation"],
	["docs-mcp.change", "save_profile", "docs-mcp.create_or_change_a_profile"],
	["docs-mcp.change", "remove_saved", "docs-mcp.remove_a_sequence_an_automation_or"],
	["docs-mcp.change", "configure_extension", "docs-mcp.turn_an_extension_on_or_off"],
	["docs-mcp.change", "undo", "docs-mcp.put_the_deck_back_as_it"],
];

export const loader = () => ({ origin: env.publicUrl });

export function meta({ loaderData: data }: Route.MetaArgs) {
	const origin = data?.origin ?? "";
	return seo({
		title: TITLE,
		description: DESCRIPTION,
		origin,
		path: "/docs/mcp",
		type: "article",
		jsonLd: [
			article(origin, { title: TITLE, description: DESCRIPTION, path: "/docs/mcp" }),
			howTo(t("docs-mcp.connect_an_ai_app_to_dashhub"), STEPS, "PT3M"),
			crumbs(origin, [
				["DashHub", "/"],
				[t("common.docs"), "/docs"],
				[t("docs-mcp.ai_assistants_mcp"), "/docs/mcp"],
			]),
		],
	});
}

export default function McpGuide() {
	return (
		<DocPage
			crumb={t("docs-mcp.ai_assistants_mcp")}
			title={t("docs-mcp.ai_assistants_mcp")}
			lede={t("docs-mcp.dashhub_has_a_built_in_mcp")}
			toc={[
				["what", t("docs-mcp.what_you_can_ask")],
				["on", t("docs-mcp.turn_it_on")],
				["connect", t("docs-mcp.connect_your_ai_app")],
				["levels", t("docs-mcp.what_the_ai_may_do")],
				["tools", t("docs-mcp.everything_the_ai_can_do")],
				["safe", t("docs-mcp.what_keeps_it_safe")],
				["limits", t("docs-mcp.what_it_cant_do")],
				["trouble", t("docs-mcp.if_something_goes_wrong")],
			]}>
			<h2 id="what">{t("docs-mcp.what_you_can_ask")}</h2>
			<p>{t("docs-mcp.once_the_ai_app_is_connected")}</p>
			<ul>
				<li>{t("docs-mcp.make_me_a_stream_page_with")}</li>
				<li>{t("docs-mcp.add_a_button_that_switches_the")}</li>
				<li>{t("docs-mcp.what_is_on_my_music_page")}</li>
				<li>{t("docs-mcp.show_a_banner_on_my_screens")}</li>
				<li>{t("docs-mcp.undo_that")}</li>
			</ul>
			<p>{t("docs-mcp.the_ai_reads_the_real_values")}</p>

			<h2 id="on">{t("docs-mcp.turn_it_on")}</h2>
			<ol>
				<li>{rich("docs-mcp.open_the_dashhub_editor_and_click", [<strong key={0} />])}.</li>
				<li>{rich("docs-mcp.find_ai_assistants_mcp_and_turn", [<strong key={0} />])}</li>
				<li>{rich("docs-mcp.under_what_the_ai_may_do", [<strong key={0} />, <a key={1} href="#levels" />])}</li>
				<li>{rich("docs-mcp.the_extension_now_shows_an_address", [<DocCodeBlock key={0}>{ADDRESS}</DocCodeBlock>])}</li>
			</ol>
			<p>{t("docs-mcp.the_address_is_a_password_an")}</p>

			<h2 id="connect">{t("docs-mcp.connect_your_ai_app")}</h2>
			<p>{t("docs-mcp.the_ai_app_has_to_run")}</p>

			<h3 id="claude-code">{t("docs-mcp.claude_code")}</h3>
			<p>{t("docs-mcp.run_this_once_in_a_terminal")}</p>
			<DocCodeBlock>{CLAUDE_CODE}</DocCodeBlock>
			<p>{rich("docs-mcp.add_scope_user_to_have_it", [<code key={0} />, <code key={1} />, <code key={2} />])}</p>

			<h3 id="claude-desktop">{t("docs-mcp.claude_desktop")}</h3>
			<p>
				{rich("docs-mcp.claude_desktop_starts_local_servers_as", [
					<a key={0} href="https://github.com/geelen/mcp-remote" />,
					<a key={1} href="https://nodejs.org" />,
					<strong key={2} />,
					<strong key={3} />,
					<strong key={4} />,
					<code key={5} />,
				])}
			</p>
			<DocCodeBlock>{CLAUDE_DESKTOP}</DocCodeBlock>
			<p>{t("docs-mcp.a_connector_added_from_claudes_website")}</p>

			<h3 id="other-apps">{t("docs-mcp.other_apps")}</h3>
			<p>{t("docs-mcp.any_app_that_takes_an_mcp")}</p>
			<DocCodeBlock>{OTHER}</DocCodeBlock>
			<p>{rich("docs-mcp.if_your_app_has_no_place", [<code key={0} />])}</p>

			<h2 id="levels">{t("docs-mcp.what_the_ai_may_do")}</h2>
			<DocTable label={t("docs-mcp.ai_permission_levels")}>
				<thead>
					<tr>
						<th>{t("docs-mcp.level")}</th>
						<th>{t("docs-mcp.the_ai_can")}</th>
					</tr>
				</thead>
				<tbody>
					<tr>
						<td>{t("docs-mcp.only_look")}</td>
						<td>{t("docs-mcp.read_your_deck_your_extensions_and")}</td>
					</tr>
					<tr>
						<td>{t("docs-mcp.look_press_your_buttons_and_show")}</td>
						<td>{t("docs-mcp.all_of_the_above_plus_press")}</td>
					</tr>
					<tr>
						<td>{t("docs-mcp.all_of_that_plus_change_the")}</td>
						<td>{t("docs-mcp.all_of_the_above_plus_add")}</td>
					</tr>
				</tbody>
			</DocTable>
			<p>{t("docs-mcp.at_the_last_level_the_ai")}</p>

			<h2 id="tools">{t("docs-mcp.everything_the_ai_can_do")}</h2>
			<p>{t("docs-mcp.each_level_can_do_everything_the")}</p>
			{LEVELS.map(([level, name]) => (
				<div key={level}>
					<h3 id={`tools-${level}`}>
						{t(name)}
						<Anchor id={`tools-${level}`} />
					</h3>
					<ul>
						{TOOLS.filter(([of]) => of === level).map(([, tool, does]) => (
							<li key={tool}>{t(does)}</li>
						))}
					</ul>
				</div>
			))}

			<h2 id="safe">{t("docs-mcp.what_keeps_it_safe")}</h2>
			<ul>
				<li>{t("docs-mcp.the_extension_is_off_until_you")}</li>
				<li>{t("docs-mcp.only_apps_on_the_pc_that")}</li>
				<li>{t("docs-mcp.the_address_holds_a_key_that")}</li>
				<li>{t("docs-mcp.web_pages_are_refused_even_ones")}</li>
				<li>{t("docs-mcp.the_ai_never_gets_the_passwords")}</li>
				<li>{t("docs-mcp.every_change_the_ai_makes_to")}</li>
			</ul>
			<p>{t("docs-mcp.nothing_goes_through_this_site_the")}</p>

			<h2 id="limits">{t("docs-mcp.what_it_cant_do")}</h2>
			<ul>
				<li>{t("docs-mcp.it_cant_change_which_page_a")}</li>
				<li>{t("docs-mcp.it_cant_sign_in_to_an")}</li>
				<li>{t("docs-mcp.live_values_such_as_the_song")}</li>
			</ul>

			<h2 id="trouble">{t("docs-mcp.if_something_goes_wrong")}</h2>
			<h3 id="the-ai-app-says-dashhub-refused">{t("docs-mcp.the_ai_app_says_dashhub_refused")}</h3>
			<p>{rich("docs-mcp.the_address_is_incomplete_or_out", [<strong key={0} />, <code key={1} />])}</p>
			<h3 id="the-ai-app-cant-reach-the">{t("docs-mcp.the_ai_app_cant_reach_the")}</h3>
			<p>{t("docs-mcp.check_that_dashhub_is_running_that")}</p>
			<h3 id="the-ai-says-an-action-or">{t("docs-mcp.the_ai_says_an_action_or")}</h3>
			<p>{rich("docs-mcp.its_extension_is_probably_off_turn", [<strong key={0} />])}</p>
			<h3 id="the-ai-says-it-is-not">{t("docs-mcp.the_ai_says_it_is_not")}</h3>
			<p>{rich("docs-mcp.the_level_you_picked_doesnt_cover", [<strong key={0} />, <strong key={1} />])}</p>
			<h3 id="my-changes-in-the-editor-disappeared">{t("docs-mcp.my_changes_in_the_editor_disappeared")}</h3>
			<p>{t("docs-mcp.the_editor_and_the_ai_both")}</p>
			<h3 id="still-stuck">{t("docs-mcp.still_stuck")}</h3>
			<p>{rich("docs-mcp.look_at_the_other_questions_and", [<Link key={0} to="/docs/faq" />, <a key={1} href="https://github.com/alexistb2904/DashHub/issues" />])}</p>
		</DocPage>
	);
}
