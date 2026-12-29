import { env } from "../../../server/env";
import { DocCodeBlock } from "../../components/docs/DocCodeBlock";
import { DocPage, DocTable } from "../../components/docs/DocPage";
import { article, crumbs, howTo, seo } from "../../seo";
import type { Route } from "./+types/api-requests";
import { rich, t } from "../../i18n";
import { Link } from "../../link";

const WEATHER = "https://api.open-meteo.com/v1/forecast?latitude=48.85&longitude=2.35&current=temperature_2m";
const HOURS = "https://api.open-meteo.com/v1/forecast?latitude=48.85&longitude=2.35&hourly=temperature_2m&forecast_days=1";
const HOURS_JS = `return data.hourly.time.map((time, i) => ({
  hour: time.slice(11),
  temp: data.hourly.temperature_2m[i],
}));`;
const RELEASES_JS = `return data.reverse().map((release) => ({
  version: release.tag_name,
  downloads: release.assets
    .filter((a) => !/\\.(sig|json)$/.test(a.name))
    .reduce((sum, a) => sum + a.download_count, 0),
}));`;

const TITLE = "docs-api-requests.show_any_web_api_on_your";
const DESCRIPTION = "docs-api-requests.call_a_web_api_from_your";

const STEPS = [
	{ name: "docs-api-requests.open_the_api_requests_tab", text: "docs-api-requests.in_the_dashhub_editor_click_automations" },
	{ name: "docs-api-requests.create_and_name_the_request", text: "docs-api-requests.click_create_a_request_and_rename" },
	{ name: "docs-api-requests.paste_the_address", text: "docs-api-requests.leave_the_method_on_get_and" },
	{ name: "docs-api-requests.send_it", text: "docs-api-requests.click_send_the_answer_shows_on" },
	{ name: "docs-api-requests.keep_the_temperature", text: "docs-api-requests.open_current_in_the_tree_and" },
	{ name: "docs-api-requests.show_it_on_a_page", text: "docs-api-requests.add_a_key_figure_widget_to" },
];

export const loader = () => ({ origin: env.publicUrl });

export function meta({ loaderData: data }: Route.MetaArgs) {
	const origin = data?.origin ?? "";
	return seo({
		title: TITLE,
		description: DESCRIPTION,
		origin,
		path: "/docs/api-requests",
		type: "article",
		jsonLd: [
			article(origin, { title: TITLE, description: DESCRIPTION, path: "/docs/api-requests" }),
			howTo(t("docs-api-requests.show_a_web_api_on_a"), STEPS, "PT5M"),
			crumbs(origin, [
				["DashHub", "/"],
				[t("common.docs"), "/docs"],
				[t("docs-api-requests.api_requests"), "/docs/api-requests"],
			]),
		],
	});
}

export default function ApiGuide() {
	return (
		<DocPage
			crumb={t("docs-api-requests.api_requests")}
			title={t("docs-api-requests.show_any_web_api_on_your_2")}
			lede={t("docs-api-requests.dashhub_can_call_a_web_api")}
			toc={[
				["how", t("docs-api-requests.how_it_works")],
				["first", t("docs-api-requests.your_first_request")],
				["keep", t("docs-api-requests.choose_what_to_keep")],
				["widgets", t("docs-api-requests.show_it_on_a_page")],
				["refresh", t("docs-api-requests.when_it_refreshes")],
				["send", t("docs-api-requests.send_a_request_from_a_key")],
				["address", t("docs-api-requests.keys_dates_and_variables")],
				["examples", t("docs-api-requests.examples")],
				["limits", t("docs-api-requests.limits")],
				["privacy", t("docs-api-requests.keys_and_privacy")],
				["trouble", t("docs-api-requests.if_something_goes_wrong")],
			]}>
			<h2 id="how">{t("docs-api-requests.how_it_works")}</h2>
			<ol className="api-flow" aria-label={t("docs-api-requests.from_the_api_to_a_tile")}>
				<li>
					<strong>{t("docs-api-requests.request")}</strong>
					<span>{t("docs-api-requests.your_pc_sends_it_with_your")}</span>
				</li>
				<li>
					<strong>{t("docs-api-requests.answer")}</strong>
					<span>{t("docs-api-requests.usually_json_the_editor_shows_it")}</span>
				</li>
				<li>
					<strong>{t("docs-api-requests.kept_value")}</strong>
					<span>{rich("docs-api-requests.the_part_you_keep_named_api", [<code key={0} />])}.</span>
				</li>
				<li>
					<strong>{t("docs-api-requests.widget")}</strong>
					<span>{t("docs-api-requests.a_figure_a_chart_or_a")}</span>
				</li>
			</ol>
			<p>{rich("docs-api-requests.requests_live_in_the_editor_under", [<strong key={0} />, <strong key={1} />, <code key={2} />])}</p>

			<h2 id="first">{t("docs-api-requests.your_first_request")}</h2>
			<p>{t("docs-api-requests.this_one_asks_open_meteo_for")}</p>
			<ol>
				<li>{rich("docs-api-requests.open_the_editor_and_click_automations", [<strong key={0} />, <strong key={1} />])}</li>
				<li>{rich("docs-api-requests.click_create_a_request_and_rename_2", [<strong key={0} />, <code key={1} />, <code key={2} />])}</li>
				<li>
					{rich("docs-api-requests.leave_the_method_on_get_and_2", [
						<strong key={0} />,
						<DocCodeBlock key={1} language="URL">
							{WEATHER}
						</DocCodeBlock>,
					])}
				</li>
				<li>{rich("docs-api-requests.click_send_the_right_side_shows", [<strong key={0} />])}</li>
				<li>{rich("docs-api-requests.in_the_tree_open_current_and", [<code key={0} />, <code key={1} />, <strong key={2} />, <code key={3} />, <strong key={4} />])}</li>
				<li>{rich("docs-api-requests.under_when_to_run_set_every", [<strong key={0} />, <strong key={1} />, <code key={2} />])}</li>
				<li>{rich("docs-api-requests.click_back_to_the_editor_add", [<strong key={0} />, <strong key={1} />, <code key={2} />, <strong key={3} />, <code key={4} />])}</li>
			</ol>
			<figure className="api-shot">
				<img src="/shots/api-requests.jpg" width={1440} height={900} loading="lazy" alt={t("docs-api-requests.the_api_requests_tab_a_request")} />
				<figcaption>{t("docs-api-requests.the_request_list_the_settings_then")}</figcaption>
			</figure>

			<h2 id="keep">{t("docs-api-requests.choose_what_to_keep")}</h2>
			<p>{rich("docs-api-requests.an_answer_is_often_far_bigger", [<strong key={0} />, <strong key={1} />, <strong key={2} />, <strong key={3} />])}</p>

			<h3 id="path">{t("docs-api-requests.with_a_path")}</h3>
			<p>{t("docs-api-requests.click_a_field_in_the_tree")}</p>
			<DocTable label={t("docs-api-requests.field_paths")}>
				<thead>
					<tr>
						<th>{t("docs-api-requests.you_write")}</th>
						<th>{t("docs-api-requests.you_get")}</th>
					</tr>
				</thead>
				<tbody>
					<tr>
						<td>
							<code>data.users</code>
						</td>
						<td>{rich("docs-api-requests.the_field_users_inside_data", [<code key={0} />, <code key={1} />])}</td>
					</tr>
					<tr>
						<td>
							<code>items.0</code>
						</td>
						<td>{rich("docs-api-requests.the_first_item_of_the_list", [<code key={0} />, <code key={1} />])}</td>
					</tr>
					<tr>
						<td>
							<code>items.*.price</code>
						</td>
						<td>{t("docs-api-requests.the_price_of_every_item_as")}</td>
					</tr>
					<tr>
						<td>
							<code>items[status=open]</code>
						</td>
						<td>{rich("docs-api-requests.the_items_whose_status_is_open", [<code key={0} />, <code key={1} />])}</td>
					</tr>
					<tr>
						<td>
							<code>items[price&gt;10].name</code>
						</td>
						<td>{t("docs-api-requests.the_names_of_the_items_that")}</td>
					</tr>
					<tr>
						<td>
							<code>items.*.price | sum</code>
						</td>
						<td>{t("docs-api-requests.the_total_of_every_price")}</td>
					</tr>
				</tbody>
			</DocTable>
			<p>
				{rich("docs-api-requests.filters_compare_with_and_keeps_the", [
					<code key={0} />,
					<code key={1} />,
					<code key={2} />,
					<code key={3} />,
					<code key={4} />,
					<code key={5} />,
					<code key={6} />,
					<code key={7} />,
					<code key={8} />,
					<code key={9} />,
					<code key={10} />,
					<code key={11} />,
					<code key={12} />,
					<code key={13} />,
					<code key={14} />,
					<code key={15} />,
				])}
				.
			</p>

			<h3 id="fields">{t("docs-api-requests.with_fields")}</h3>
			<p>{rich("docs-api-requests.open_fields_to_keep_to_build", [<strong key={0} />, <code key={1} />])}</p>
			<DocCodeBlock language="Field map">{"version = tag_name\ndownloads = assets.*.download_count | sum"}</DocCodeBlock>
			<p>{rich("docs-api-requests.turn_on_read_the_fields_from", [<strong key={0} />])}</p>
			<DocCodeBlock language="Field map">{"windows = *.assets[name~\\.exe$].download_count | sum\nlinux = *.assets[name~AppImage].download_count | sum"}</DocCodeBlock>

			<h3 id="js">{t("docs-api-requests.with_javascript")}</h3>
			<p>{rich("docs-api-requests.switch_to_javascript_and_write_a", [<strong key={0} />, <code key={1} />, <code key={2} />])}.</p>
			<p>{t("docs-api-requests.open_meteo_sends_the_hours_and")}</p>
			<DocCodeBlock language="URL">{HOURS}</DocCodeBlock>
			<p>{t("docs-api-requests.this_script_pairs_them_into_one")}</p>
			<DocCodeBlock language="JavaScript">{HOURS_JS}</DocCodeBlock>
			<p>{rich("docs-api-requests.in_javascript_mode_clicking_a_field", [<code key={0} />])}</p>
			<p>{rich("docs-api-requests.the_script_runs_on_your_pc", [<a key={0} href="#limits" />, <strong key={1} />])}</p>

			<h2 id="widgets">{t("docs-api-requests.show_it_on_a_page")}</h2>
			<p>{t("docs-api-requests.every_widget_that_shows_data_has")}</p>
			<DocTable label={t("docs-api-requests.widgets_that_display_api_data")}>
				<thead>
					<tr>
						<th>{t("docs-api-requests.widget")}</th>
						<th>{t("docs-api-requests.what_it_needs")}</th>
						<th>{t("docs-api-requests.example")}</th>
					</tr>
				</thead>
				<tbody>
					<tr>
						<td>{t("docs-api-requests.key_figure_goal")}</td>
						<td>{t("docs-api-requests.a_number_in_the_variable_field")}</td>
						<td>
							<code>api.weather</code>, <code>api.github_repo.stars</code>
						</td>
					</tr>
					<tr>
						<td>{t("docs-api-requests.line_chart_bar_chart")}</td>
						<td>{rich("docs-api-requests.a_list_in_the_list_field", [<strong key={0} />, <strong key={1} />])}</td>
						<td>{rich("docs-api-requests.api_weather_hours_label_hour_value", [<code key={0} />, <code key={1} />, <code key={2} />])}</td>
					</tr>
					<tr>
						<td>{t("docs-api-requests.pie_chart_ranking_funnel")}</td>
						<td>{rich("docs-api-requests.a_list_or_an_object_such", [<code key={0} />])}</td>
						<td>
							<code>api.systems</code>
						</td>
					</tr>
					<tr>
						<td>{t("docs-api-requests.activity_calendar")}</td>
						<td>{t("docs-api-requests.a_list_with_one_date_per")}</td>
						<td>{rich("docs-api-requests.api_commits_date_day", [<code key={0} />, <code key={1} />])}</td>
					</tr>
					<tr>
						<td>{t("docs-api-requests.key_label_text")}</td>
						<td>{t("docs-api-requests.anything_between_braces")}</td>
						<td>
							<code>{"{api.weather} °C"}</code>
						</td>
					</tr>
				</tbody>
			</DocTable>
			<p>{rich("docs-api-requests.leave_label_field_empty_to_number", [<strong key={0} />, <strong key={1} />])}</p>

			<h2 id="refresh">{t("docs-api-requests.when_it_refreshes")}</h2>
			<ul>
				<li>{rich("docs-api-requests.every_seconds_runs_the_request_again", [<strong key={0} />, <code key={1} />])}</li>
				<li>{rich("docs-api-requests.when_a_page_that_shows_it", [<strong key={0} />])}</li>
				<li>{rich("docs-api-requests.any_key_can_run_it_with", [<strong key={0} />])}</li>
				<li>{t("docs-api-requests.a_request_also_runs_a_moment")}</li>
			</ul>
			<p>{rich("docs-api-requests.most_apis_limit_how_often_you", [<code key={0} />])}</p>

			<h2 id="send">{t("docs-api-requests.send_a_request_from_a_key")}</h2>
			<p>{rich("docs-api-requests.a_request_can_also_do_something", [<strong key={0} />, <strong key={1} />])}</p>
			<ol>
				<li>{rich("docs-api-requests.set_it_up_like_any_other", [<strong key={0} />, <code key={1} />, <code key={2} />, <code key={3} />])}.</li>
				<li>{rich("docs-api-requests.on_a_key_add_the_action", [<strong key={0} />, <strong key={1} />])}.</li>
				<li>{rich("docs-api-requests.press_the_key_if_the_api", [<strong key={0} />])}</li>
			</ol>
			<p>
				{rich("docs-api-requests.the_answer_is_kept_as_api", [
					<code key={0} />,
					<code key={1} />,
					<code key={2} />,
					<code key={3} />,
					<code key={4} />,
					<code key={5} />,
					<code key={6} />,
					<strong key={7} />,
					<code key={8} />,
				])}
			</p>
			<p>{t("docs-api-requests.before_dashhub_0_3_1_the")}</p>

			<h2 id="address">{t("docs-api-requests.keys_dates_and_variables")}</h2>
			<p>{rich("docs-api-requests.most_apis_want_a_key_put", [<strong key={0} />, <code key={1} />, <code key={2} />, <code key={3} />, <strong key={4} />])}</p>
			<p>{t("docs-api-requests.the_address_the_headers_and_the")}</p>
			<DocTable label={t("docs-api-requests.request_placeholders")}>
				<tbody>
					<tr>
						<td>
							<code>{"{today}"}</code>
						</td>
						<td>{t("docs-api-requests.todays_date_as_2026_12_06")}</td>
					</tr>
					<tr>
						<td>
							<code>{"{today-30}"}</code>
						</td>
						<td>{rich("docs-api-requests.the_date_30_days_ago_today", [<code key={0} />])}</td>
					</tr>
					<tr>
						<td>
							<code>{"{now}"}</code>
						</td>
						<td>{t("docs-api-requests.the_current_time_in_seconds_since")}</td>
					</tr>
					<tr>
						<td>
							<code>{"{vars.city}"}</code>
						</td>
						<td>{rich("docs-api-requests.any_dashhub_variable_including_the_value", [<code key={0} />])}</td>
					</tr>
				</tbody>
			</DocTable>
			<p>{rich("docs-api-requests.that_last_one_lets_you_chain", [<code key={0} />])}.</p>

			<h2 id="examples">{t("docs-api-requests.examples")}</h2>
			<p>{rich("docs-api-requests.the_editor_offers_these_three_under", [<strong key={0} />, <code key={1} />, <code key={2} />, <code key={3} />])}</p>
			<h3 id="downloads-of-each-github-release">{t("docs-api-requests.downloads_of_each_github_release")}</h3>
			<DocCodeBlock language="URL">{"https://api.github.com/repos/OWNER/REPO/releases?per_page=100"}</DocCodeBlock>
			<p>{t("docs-api-requests.kept_with_javascript_leaving_out_signature")}</p>
			<DocCodeBlock language="JavaScript">{RELEASES_JS}</DocCodeBlock>
			<p>{rich("docs-api-requests.show_it_in_a_bar_chart", [<code key={0} />, <code key={1} />])}</p>
			<h3 id="stars-of-a-github-repository">{t("docs-api-requests.stars_of_a_github_repository")}</h3>
			<DocCodeBlock language="URL">{"https://api.github.com/repos/OWNER/REPO"}</DocCodeBlock>
			<p>{t("docs-api-requests.kept_with_fields")}</p>
			<DocCodeBlock language="Field map">{"stars = stargazers_count\nforks = forks_count\nissues = open_issues_count"}</DocCodeBlock>
			<p>{rich("docs-api-requests.a_key_figure_on_api_github", [<code key={0} />])}</p>
			<h3 id="visitors-on-a-site-with-rybbit">{t("docs-api-requests.visitors_on_a_site_with_rybbit")}</h3>
			<DocCodeBlock language="URL">{"https://app.rybbit.io/api/sites/SITE_ID/overview?start_date={today-29}&end_date={today}&time_zone=UTC"}</DocCodeBlock>
			<p>{rich("docs-api-requests.add_the_header_authorization_with_bearer", [<code key={0} />, <code key={1} />, <code key={2} />, <code key={3} />, <code key={4} />])}</p>
			<p>{t("docs-api-requests.any_service_with_a_documented_web")}</p>

			<h2 id="limits">{t("docs-api-requests.limits")}</h2>
			<p>{rich("docs-api-requests.limits_keep_an_api_that_sends", [<strong key={0} />, <strong key={1} />])}</p>
			<DocTable label={t("docs-api-requests.api_request_limits")}>
				<thead>
					<tr>
						<th>{t("docs-api-requests.limit")}</th>
						<th>{t("docs-api-requests.default")}</th>
					</tr>
				</thead>
				<tbody>
					<tr>
						<td>{t("docs-api-requests.largest_answer")}</td>
						<td>{t("docs-api-requests.4_mb")}</td>
					</tr>
					<tr>
						<td>{t("docs-api-requests.largest_value_kept")}</td>
						<td>{t("docs-api-requests.150_kb")}</td>
					</tr>
					<tr>
						<td>{t("docs-api-requests.wait_for_an_answer")}</td>
						<td>{t("docs-api-requests.15_seconds")}</td>
					</tr>
					<tr>
						<td>{t("docs-api-requests.script_run_time")}</td>
						<td>{t("docs-api-requests.1_second")}</td>
					</tr>
					<tr>
						<td>{t("docs-api-requests.script_memory")}</td>
						<td>{t("docs-api-requests.64_mb")}</td>
					</tr>
					<tr>
						<td>{t("docs-api-requests.shortest_interval")}</td>
						<td>{t("docs-api-requests.5_seconds")}</td>
					</tr>
					<tr>
						<td>{t("docs-api-requests.pause_when_a_page_opens")}</td>
						<td>{t("docs-api-requests.10_seconds")}</td>
					</tr>
				</tbody>
			</DocTable>

			<h2 id="privacy">{t("docs-api-requests.keys_and_privacy")}</h2>
			<ul>
				<li>{t("docs-api-requests.requests_leave_from_your_pc_the")}</li>
				<li>{t("docs-api-requests.everything_is_saved_in_dashhubs_settings")}</li>
				<li>{t("docs-api-requests.in_the_editor_a_header_value")}</li>
				<li>{t("docs-api-requests.when_you_export_a_profile_the")}</li>
				<li>{t("docs-api-requests.a_request_that_comes_with_an")}</li>
			</ul>

			<h2 id="trouble">{t("docs-api-requests.if_something_goes_wrong")}</h2>
			<h3 id="the-api-answered-with-status-401">{t("docs-api-requests.the_api_answered_with_status_401")}</h3>
			<p>{rich("docs-api-requests.the_key_is_missing_wrong_or", [<code key={0} />, <code key={1} />])}</p>
			<h3 id="a-widget-says-the-api-request">{t("docs-api-requests.a_widget_says_the_api_request")}</h3>
			<p>{rich("docs-api-requests.it_shows_the_last_error_of", [<strong key={0} />])}</p>
			<h3 id="a-widget-shows-three-dots">{t("docs-api-requests.a_widget_shows_three_dots")}</h3>
			<p>{rich("docs-api-requests.it_has_no_value_yet_or", [<code key={0} />, <strong key={1} />])}.</p>
			<h3 id="the-value-to-keep-is-too">{t("docs-api-requests.the_value_to_keep_is_too")}</h3>
			<p>{rich("docs-api-requests.keep_less_of_the_answer_with", [<strong key={0} />, <a key={1} href="#limits" />])}.</p>
			<h3 id="the-answer-is-too-large">{t("docs-api-requests.the_answer_is_too_large")}</h3>
			<p>{rich("docs-api-requests.ask_the_api_for_less_most", [<code key={0} />, <code key={1} />, <strong key={2} />, <a key={3} href="#limits" />])}.</p>
			<h3 id="your-script-took-too-long">{t("docs-api-requests.your_script_took_too_long")}</h3>
			<p>{rich("docs-api-requests.a_loop_in_the_script_runs", [<strong key={0} />])}.</p>
			<h3 id="nothing-happens">{t("docs-api-requests.nothing_happens")}</h3>
			<p>{t("docs-api-requests.the_request_may_be_turned_off")}</p>
			<h3 id="still-stuck">{t("docs-api-requests.still_stuck")}</h3>
			<p>
				{rich("docs-api-requests.look_at_the_other_questions_and", [<Link key={0} to="/docs/faq" />, <a key={1} href="https://github.com/alexistb2904/DashHub/issues" />])}
			</p>
		</DocPage>
	);
}
