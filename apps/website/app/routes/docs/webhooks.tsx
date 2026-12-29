import { env } from "../../../server/env";
import { DocCodeBlock } from "../../components/docs/DocCodeBlock";
import { DocPage, DocTable } from "../../components/docs/DocPage";
import { article, crumbs, howTo, seo } from "../../seo";
import type { Route } from "./+types/webhooks";
import { rich, t } from "../../i18n";
import { Link } from "../../link";

const FIRST = "curl -X POST http://127.0.0.1:PORT/api/push/temperature -d 21.5";
const RICH = `curl -X POST http://127.0.0.1:PORT/api/push/build -H "Content-Type: application/json" \\
     -d '{"value": "passed", "sub": "main · 3m 12s"}'`;
const TTL = `curl -X POST "http://127.0.0.1:PORT/api/push/door?ttl=600" -d open`;
const MANY = `curl -X POST http://127.0.0.1:PORT/api/push -H "Content-Type: application/json" \\
     -d '{"cpu": 41, "ram": {"value": 63, "unit": "%"}, "visitors": {"add": 1}}'`;
const NOTIFY = `curl -X POST http://127.0.0.1:PORT/api/notify -H "Content-Type: application/json" \\
     -d '{"title": "Deploy", "text": "Production is live", "level": "ok", "page": "work"}'`;
const GOTO = `curl -X POST http://127.0.0.1:PORT/api/goto/music   # a page by its id
curl -X POST http://127.0.0.1:PORT/api/goto/2       # by its number, from 1
curl -X POST http://127.0.0.1:PORT/api/goto/next    # or next / prev`;
const RUN = `curl -X POST "http://127.0.0.1:PORT/api/run/Lights off"`;
const REMOTE = `curl -X POST http://192.168.1.10:PORT/api/push/temperature -H "Authorization: Bearer KEY" -d 21.5`;
const PYTHON = `import requests

requests.post("http://127.0.0.1:PORT/api/push/cpu_temp", json={"value": 64, "unit": "°C"})`;
const HOME_ASSISTANT =
	'rest_command:\n  dashhub_push:\n    url: "http://192.168.1.10:PORT/api/push/{{ key }}"\n    method: POST\n    headers:\n      Authorization: "Bearer KEY"\n    content_type: "application/json"\n    payload: \'{"value": "{{ value }}", "unit": "{{ unit }}"}\'';

const TITLE = "docs-webhooks.webhooks_send_values_to_dashhub_from";
const DESCRIPTION = "docs-webhooks.put_a_value_a_banner_or";

const STEPS = [
	{ name: "docs-webhooks.turn_on_the_extension", text: "docs-webhooks.in_the_dashhub_editor_open_extensions" },
	{ name: "docs-webhooks.add_the_widget", text: "docs-webhooks.open_the_library_go_to_webhooks" },
	{ name: "docs-webhooks.send_a_value", text: "docs-webhooks.from_a_terminal_on_the_pc" },
	{ name: "docs-webhooks.pick_the_key", text: "docs-webhooks.in_the_widgets_settings_choose_temperature" },
];

export const loader = () => ({ origin: env.publicUrl });

export function meta({ loaderData: data }: Route.MetaArgs) {
	const origin = data?.origin ?? "";
	return seo({
		title: TITLE,
		description: DESCRIPTION,
		origin,
		path: "/docs/webhooks",
		type: "article",
		jsonLd: [
			article(origin, { title: TITLE, description: DESCRIPTION, path: "/docs/webhooks" }),
			howTo(t("docs-webhooks.show_a_value_from_a_script"), STEPS, "PT2M"),
			crumbs(origin, [
				["DashHub", "/"],
				[t("common.docs"), "/docs"],
				[t("docs-webhooks.webhooks"), "/docs/webhooks"],
			]),
		],
	});
}

export default function WebhooksGuide() {
	return (
		<DocPage
			crumb={t("docs-webhooks.webhooks")}
			title={t("docs-webhooks.send_values_to_your_deck_from")}
			lede={t("docs-webhooks.a_webhook_is_an_http_request")}
			toc={[
				["what", t("docs-webhooks.what_you_can_send")],
				["first", t("docs-webhooks.your_first_value")],
				["value", t("docs-webhooks.what_a_value_can_hold")],
				["many", t("docs-webhooks.several_values_at_once")],
				["use", t("docs-webhooks.use_a_value_elsewhere")],
				["banner", t("docs-webhooks.show_a_banner")],
				["page", t("docs-webhooks.switch_the_page")],
				["run", t("docs-webhooks.run_a_sequence")],
				["remote", t("docs-webhooks.from_another_machine")],
				["examples", t("docs-webhooks.examples")],
				["trouble", t("docs-webhooks.if_something_goes_wrong")],
			]}>
			<h2 id="what">{t("docs-webhooks.what_you_can_send")}</h2>
			<DocTable label={t("docs-webhooks.webhook_types")}>
				<thead>
					<tr>
						<th>{t("docs-webhooks.you_want")}</th>
						<th>{t("docs-webhooks.send")}</th>
					</tr>
				</thead>
				<tbody>
					<tr>
						<td>{t("docs-webhooks.a_number_or_a_word_on")}</td>
						<td>{rich("docs-webhooks.post_api_push_key_and_the", [<code key={0} />, <strong key={1} />])}</td>
					</tr>
					<tr>
						<td>{t("docs-webhooks.several_values_in_one_request")}</td>
						<td>
							<code>POST /api/push</code>
						</td>
					</tr>
					<tr>
						<td>{t("docs-webhooks.a_banner_on_every_screen")}</td>
						<td>
							<code>POST /api/notify</code>
						</td>
					</tr>
					<tr>
						<td>{t("docs-webhooks.the_screens_to_show_a_page")}</td>
						<td>
							<code>POST /api/goto/PAGE</code>
						</td>
					</tr>
					<tr>
						<td>{t("docs-webhooks.a_sequence_to_run_on_the")}</td>
						<td>
							<code>POST /api/run/SEQUENCE</code>
						</td>
					</tr>
					<tr>
						<td>{t("docs-webhooks.another_program_to_read_the_values")}</td>
						<td>
							<code>GET /api/push</code>
						</td>
					</tr>
				</tbody>
			</DocTable>
			<p>{rich("docs-webhooks.turn_on_the_webhooks_extension_first", [<strong key={0} />, <Link key={1} to="/docs/api-requests" />])}</p>

			<h2 id="first">{t("docs-webhooks.your_first_value")}</h2>
			<ol>
				<li>{rich("docs-webhooks.find_dashhubs_port_in_settings_network", [<strong key={0} />, <strong key={1} />, <code key={2} />])}</li>
				<li>
					{rich("docs-webhooks.from_a_terminal_on_the_pc_2", [<code key={0} />])}:<DocCodeBlock>{FIRST}</DocCodeBlock>
				</li>
				<li>{rich("docs-webhooks.in_the_editor_open_the_library", [<strong key={0} />, <strong key={1} />, <code key={2} />, <strong key={3} />])}</li>
			</ol>
			<p>{t("docs-webhooks.send_another_number_to_the_same")}</p>

			<h2 id="value">{t("docs-webhooks.what_a_value_can_hold")}</h2>
			<p>{t("docs-webhooks.plain_text_or_a_number_is")}</p>
			<DocCodeBlock>{RICH}</DocCodeBlock>
			<DocTable label={t("docs-webhooks.webhook_json_fields")}>
				<thead>
					<tr>
						<th>{t("docs-webhooks.field")}</th>
						<th>{t("docs-webhooks.meaning")}</th>
					</tr>
				</thead>
				<tbody>
					<tr>
						<td>
							<code>value</code>
						</td>
						<td>{t("docs-webhooks.what_the_widget_shows_in_large")}</td>
					</tr>
					<tr>
						<td>
							<code>title</code>, <code>sub</code>, <code>unit</code>, <code>icon</code>
						</td>
						<td>{t("docs-webhooks.a_caption_a_line_under_the")}</td>
					</tr>
					<tr>
						<td>
							<code>level</code>
						</td>
						<td>
							<code>ok</code>, <code>warn</code>,{" "}
							{rich("docs-webhooks.error_or_info_a_warn_or", [
								<code key={0} />,
								<code key={1} />,
								<code key={2} />,
								<code key={3} />,
								<code key={4} />,
								<code key={5} />,
								<code key={6} />,
								<code key={7} />,
								<code key={8} />,
							])}
						</td>
					</tr>
					<tr>
						<td>
							<code>progress</code>
						</td>
						<td>{t("docs-webhooks.from_0_to_1_or_0")}</td>
					</tr>
					<tr>
						<td>
							<code>items</code>
						</td>
						<td>{rich("docs-webhooks.a_list_of_texts_or_of", [<code key={0} />])}</td>
					</tr>
					<tr>
						<td>
							<code>add</code>
						</td>
						<td>{rich("docs-webhooks.a_number_to_add_to_the", [<code key={0} />])}</td>
					</tr>
					<tr>
						<td>
							<code>history</code>
						</td>
						<td>{rich("docs-webhooks.false_to_keep_no_graph_for", [<code key={0} />])}</td>
					</tr>
					<tr>
						<td>
							<code>ttl</code>
						</td>
						<td>{rich("docs-webhooks.seconds_until_the_value_goes_away", [<code key={0} />])}.</td>
					</tr>
				</tbody>
			</DocTable>
			<DocCodeBlock>{TTL}</DocCodeBlock>
			<p>{rich("docs-webhooks.a_key_uses_letters_digits_and", [<code key={0} />, <code key={1} />, <code key={2} />])}</p>

			<h2 id="many">{t("docs-webhooks.several_values_at_once")}</h2>
			<DocCodeBlock>{MANY}</DocCodeBlock>
			<p>{t("docs-webhooks.the_body_maps_each_key_to")}</p>

			<h2 id="use">{t("docs-webhooks.use_a_value_elsewhere")}</h2>
			<p>{rich("docs-webhooks.every_value_is_also_a_dashhub", [<code key={0} />, <code key={1} />, <code key={2} />])}</p>
			<ul>
				<li>{rich("docs-webhooks.write_it_in_a_buttons_label", [<code key={0} />])}</li>
				<li>{t("docs-webhooks.light_a_button_up_or_hide")}</li>
				<li>{t("docs-webhooks.start_an_automation_when_it_changes")}</li>
				<li>{rich("docs-webhooks.read_it_in_your_own_custom", [<Link key={0} to="/docs/custom-html" />])}</li>
			</ul>
			<p>{rich("docs-webhooks.buttons_and_automations_can_set_or", [<strong key={0} />, <strong key={1} />])}</p>

			<h2 id="banner">{t("docs-webhooks.show_a_banner")}</h2>
			<DocCodeBlock>{NOTIFY}</DocCodeBlock>
			<p>
				{rich("docs-webhooks.title_and_text_make_the_banner", [
					<code key={0} />,
					<code key={1} />,
					<code key={2} />,
					<code key={3} />,
					<code key={4} />,
					<code key={5} />,
					<strong key={6} />,
					<strong key={7} />,
					<code key={8} />,
					<code key={9} />,
				])}
			</p>

			<h2 id="page">{t("docs-webhooks.switch_the_page")}</h2>
			<DocCodeBlock>{GOTO}</DocCodeBlock>
			<p>{t("docs-webhooks.every_screen_showing_the_deck_switches")}</p>

			<h2 id="run">{t("docs-webhooks.run_a_sequence")}</h2>
			<DocCodeBlock>{RUN}</DocCodeBlock>
			<p>{rich("docs-webhooks.give_the_sequences_name_or_id", [<strong key={0} />])}</p>

			<h2 id="remote">{t("docs-webhooks.from_another_machine")}</h2>
			<p>{t("docs-webhooks.from_the_pc_itself_you_dont")}</p>
			<ol>
				<li>{rich("docs-webhooks.in_the_editor_open_extensions_webhooks", [<strong key={0} />, <strong key={1} />, <strong key={2} />])}.</li>
				<li>{rich("docs-webhooks.copy_one_of_the_two_keys", [<strong key={0} />, <strong key={1} />, <code key={2} />])}</li>
				<li>{rich("docs-webhooks.send_the_key_with_each_request", [<DocCodeBlock key={0}>{REMOTE}</DocCodeBlock>, <p key={1} />, <code key={2} />])}</li>
			</ol>
			<p>{t("docs-webhooks.the_keys_open_the_webhook_addresses")}</p>
			<p>{t("docs-webhooks.to_change_a_key_empty_the")}</p>

			<h2 id="examples">{t("docs-webhooks.examples")}</h2>
			<h3 id="python">{t("docs-webhooks.python")}</h3>
			<DocCodeBlock>{PYTHON}</DocCodeBlock>
			<h3 id="home-assistant">{t("docs-webhooks.home_assistant")}</h3>
			<DocCodeBlock>{HOME_ASSISTANT}</DocCodeBlock>
			<p>{rich("docs-webhooks.then_call_rest_command_dashhub_push", [<code key={0} />, <code key={1} />, <code key={2} />, <code key={3} />])}.</p>
			<h3 id="a-ci-job">{t("docs-webhooks.a_ci_job")}</h3>
			<p>{rich("docs-webhooks.at_the_end_of_a_build", [<code key={0} />, <code key={1} />, <code key={2} />, <strong key={3} />])}</p>

			<h2 id="trouble">{t("docs-webhooks.if_something_goes_wrong")}</h2>
			<h3 id="connection-refused">{t("docs-webhooks.connection_refused")}</h3>
			<p>{t("docs-webhooks.dashhub_isnt_running_or_the_port")}</p>
			<h3 id="503-turn-on-the-webhooks-extension">{t("docs-webhooks.503_turn_on_the_webhooks_extension")}</h3>
			<p>{rich("docs-webhooks.the_extension_is_off_turn_it", [<strong key={0} />])}.</p>
			<h3 id="403-from-another-machine">{t("docs-webhooks.403_from_another_machine")}</h3>
			<p>{rich("docs-webhooks.the_key_is_missing_or_wrong", [<strong key={0} />])}</p>
			<h3 id="the-widget-waits-for-a-value">{t("docs-webhooks.the_widget_waits_for_a_value")}</h3>
			<p>{rich("docs-webhooks.the_key_in_the_widget_doesnt", [<code key={0} />, <code key={1} />])}</p>
			<h3 id="still-stuck">{t("docs-webhooks.still_stuck")}</h3>
			<p>{rich("docs-webhooks.look_at_the_other_questions_and", [<Link key={0} to="/docs/faq" />, <a key={1} href="https://github.com/alexistb2904/DashHub/issues" />])}</p>
		</DocPage>
	);
}
