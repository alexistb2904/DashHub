import { useEffect, useState } from "react";
import { env } from "../../../server/env";
import { crumbs, seo, webPage } from "../../seo";
import type { Route } from "./+types/privacy";
import { Contact, UPDATED } from "./terms";
import { rich, t } from "../../i18n";
import { Link } from "../../link";

export const loader = () => ({ origin: env.publicUrl, operator: env.operator, contact: env.contactEmail, analytics: !!(env.rybbitHost && env.rybbitSiteId) });

export function meta({ loaderData: data }: Route.MetaArgs) {
	const origin = data?.origin ?? "";
	const name = t("legal.privacy_policy");
	const description = t("legal.what_the_dashhub_website_and_app");
	return seo({
		title: name,
		description,
		origin,
		path: "/privacy",
		jsonLd: [
			webPage(origin, { name, description, path: "/privacy" }),
			crumbs(origin, [
				["DashHub", "/"],
				[name, "/privacy"],
			]),
		],
	});
}

const OPT_OUT = "disable-rybbit";

function AnalyticsChoice() {
	const [state, setState] = useState<"on" | "off" | "browser" | null>(null);
	useEffect(() => {
		try {
			setState(window.__RYBBIT_OPTOUT__ ? "browser" : localStorage.getItem(OPT_OUT) !== null ? "off" : "on");
		} catch {}
	}, []);
	if (!state) return null;
	if (state === "browser") return <p>{t("legal.your_browser_asks_sites_not_to")}</p>;
	const change = () => {
		if (state === "on") localStorage.setItem(OPT_OUT, "1");
		else localStorage.removeItem(OPT_OUT);
		location.reload();
	};
	return (
		<p>
			{state === "on" ? t("legal.your_visits_are_measured_in_this") : t("legal.your_visits_arent_measured_in_this")}
			<button type="button" className="btn" onClick={change}>
				{state === "on" ? t("legal.stop_measuring_my_visits") : t("legal.measure_my_visits_again")}
			</button>
		</p>
	);
}

export default function Privacy({ loaderData: d }: Route.ComponentProps) {
	return (
		<main id="main" className="page narrow">
			<h1>{t("legal.privacy_policy")}</h1>
			<p className="hint" style={{ marginTop: 8 }}>
				{t("legal.last_updated", t(UPDATED))}
			</p>
			<article className="prose" style={{ marginTop: 28 }}>
				<p>{t("legal.this_policy_covers_this_website_its")}</p>

				<h2>{t("legal.who_is_responsible")}</h2>
				<p>{rich("legal.the_data_controller_is_in_france", [<Contact key={0} email={d.contact} />], d.operator)}</p>

				<h2>{t("legal.what_we_store_and_why")}</h2>
				<h3>{t("legal.when_you_sign_in")}</h3>
				<p>{rich("legal.you_sign_in_with_github_or", [<Link key={0} to="/terms" />])}</p>
				<p>{t("legal.we_note_when_you_last_used")}</p>
				<h3>{t("legal.what_you_publish")}</h3>
				<p>{t("legal.we_store_the_extensions_profiles_themes")}</p>
				<p>{t("legal.pictures_you_upload_are_converted_to")}</p>
				<h3>{t("legal.review_and_moderation")}</h3>
				<p>{t("legal.when_you_submit_an_extension_we")}</p>
				<h3>{t("legal.downloads_and_request_limits")}</h3>
				<p>{t("legal.we_count_how_many_times_each")}</p>
				<h3>{t("legal.suggestions_from_the_app")}</h3>
				<p>{t("legal.when_you_send_a_suggestion_from")}</p>
				<h3>{t("legal.server_logs")}</h3>
				<p>{t("legal.our_server_and_the_hosting_around")}</p>
				<p>{t("legal.the_software_that_runs_our_server")}</p>
				{d.analytics && (
					<>
						<h3>{t("legal.audience_measurement")}</h3>
						<p>{t("legal.we_measure_visits_with_rybbit_an")}</p>
						<p>{t("legal.it_uses_no_cookies_we_never")}</p>
						<AnalyticsChoice />
					</>
				)}

				<h2>{t("legal.cookies_and_browser_storage")}</h2>
				<p>{t("legal.we_only_use_what_the_site")}</p>
				<ul>
					<li>{rich("legal.sid_a_cookie_that_keeps_you", [<code key={0} />])}</li>
					<li>{rich("legal.oauth_state_and_oauth_next_two", [<code key={0} />, <code key={1} />])}</li>
					<li>{rich("legal.ban_reason_a_cookie_that_shows", [<code key={0} />])}</li>
					<li>{rich("legal.lang_a_cookie", [<code key={0} />])}</li>
					<li>{t("legal.your_browsers_storage_keeps_the_dashhub")}</li>
					{d.analytics && <li>{rich("legal.disable_rybbit_in_your_browsers_storage", [<code key={0} />, <code key={1} />])}</li>}
				</ul>
				<p>{t("legal.the_live_demo_keeps_the_changes")}</p>

				<h2>{t("legal.what_the_dashhub_apps_send")}</h2>
				<p>{t("legal.dashhub_runs_on_your_own_pc")}</p>
				<ul>
					<li>{t("legal.when_you_open_the_store_in")}</li>
					<li>{t("legal.at_startup_and_every_15_minutes")}</li>
					<li>{t("legal.to_look_for_a_new_version")}</li>
					<li>{t("legal.when_you_send_a_suggestion_or")}</li>
				</ul>
				<p>{rich("legal.we_dont_store_those_lists_dashhub", [<a key={0} href="https://github.com/alexistb2904/DashHub/blob/main/docs/using/privacy.md" />])}</p>

				<h2>{t("legal.who_else_receives_data")}</h2>
				<ul>
					<li>{rich("legal.cloudflare_sits_between_you_and_the", [<strong key={0} />])}</li>
					<li>{rich("legal.cloudfive_our_hosting_provider_in_france", [<strong key={0} />])}</li>
					<li>{rich("legal.github_and_discord_handle_the_sign", [<strong key={0} />])}</li>
					<li>{rich("legal.imgur_hosts_most_of_the_pictures", [<strong key={0} />])}</li>
					<li>{rich("legal.picture_hosts_pictures_in_listings_load", [<strong key={0} />])}</li>
					<li>{rich("legal.lrclib_gives_the_lyrics", [<strong key={0} />])}</li>
					<li>{rich("legal.youtube_google_videos_use_the_privacy", [<strong key={0} />])}</li>
					<li>{rich("legal.github_and_gitlab_deliver_the_downloads", [<strong key={0} />])}</li>
				</ul>
				<p>{t("legal.we_dont_sell_your_data_we")}</p>
				<h3>{t("legal.transfers_outside_europe")}</h3>
				<p>{t("legal.cloudflare_github_discord_imgur_and_google")}</p>

				<h2>{t("legal.how_long_we_keep_it")}</h2>
				<ul>
					<li>{t("legal.your_account_what_you_publish_likes")}</li>
					<li>{t("legal.uploaded_pictures_until_you_remove_them")}</li>
					<li>{t("legal.sessions_30_days_or_until_you")}</li>
					<li>{t("legal.review_messages_as_long_as_the")}</li>
					<li>{t("legal.the_moderation_log_as_long_as")}</li>
					<li>{t("legal.private_feedback_tickets_and_replies_90")}</li>
					{d.analytics && <li>{t("legal.audience_measurement_as_long_as_its")}</li>}
					<li>{t("legal.server_logs_30_days_at_most")}</li>
					<li>{t("legal.traffic_statistics_365_days_at_most")}</li>
					<li>{t("legal.database_backups_if_any_deleted_data")}</li>
				</ul>

				<h2>{t("legal.your_rights_in_europe")}</h2>
				<p>{t("legal.under_the_gdpr_and_the_equivalent")}</p>
				<ul>
					<li>{rich("legal.see_your_data_and_take_it", [<Link key={0} to="/account" />])}</li>
					<li>{t("legal.correct_it_change_your_username_on")}</li>
					<li>{t("legal.erase_it_delete_your_account_from")}</li>
					<li>{t("legal.object_to_what_we_do_on")}</li>
					<li>{t("legal.leave_instructions_about_your_data_after")}</li>
				</ul>
				<p>{rich("legal.for_anything_the_account_page_doesnt", [<Contact key={0} email={d.contact} />, <a key={1} href="https://www.cnil.fr/en" />])}.</p>

				<h2 id="us">{t("legal.california_and_other_us_states")}</h2>
				<p>{t("legal.dashhub_is_a_free_project_run")}</p>
				<ul>
					<li>{t("legal.identifiers_github_or_discord_account_id")}</li>
					<li>{t(d.analytics ? "legal.internet_activity_with_pages" : "legal.internet_activity_server_logs_last_visit")}</li>
					{d.analytics && <li>{t("legal.approximate_location_worked_out_from_the")}</li>}
					<li>{t("legal.what_you_write_or_upload_listings")}</li>
				</ul>
				<p>{rich("legal.it_comes_from_you_your_browser", [<strong key={0} />])}</p>
				<p>{rich("legal.you_can_ask_to_know_get", [<Contact key={0} email={d.contact} />])}</p>
				<p>{t("legal.california_residents_can_also_ask_whether")}</p>
				<h3>{t("legal.do_not_track_and_global_privacy")}</h3>
				<p>
					{t("legal.we_dont_let_advertisers_or_other", d.analytics ? t("legal.when_your_browser_sends_either_signal") : t("legal.the_site_has_no_audience_measurement"))}
				</p>

				<h2>{t("legal.children")}</h2>
				<p>{t("legal.the_site_isnt_meant_for_children")}</p>

				<h2>{t("legal.security")}</h2>
				<p>{t("legal.the_site_is_served_over_https")}</p>

				<h2>{t("legal.changes")}</h2>
				<p>
					{rich("legal.well_update_this_page_when_what", [
						<a key={0} href="https://github.com/alexistb2904/DashHub/commits/main/apps/website/app/routes/legal/privacy.tsx" />,
					])}
					.
				</p>
			</article>
		</main>
	);
}
