import { env } from "../../../server/env";
import { crumbs, seo, webPage } from "../../seo";
import type { Route } from "./+types/terms";
import { rich, t } from "../../i18n";
import { Link } from "../../link";

export const UPDATED = "legal.31_december_2026";

export const loader = () => ({ origin: env.publicUrl, operator: env.operator, contact: env.contactEmail, hosting: env.hosting });

export function meta({ loaderData: data }: Route.MetaArgs) {
	const origin = data?.origin ?? "";
	const name = t("common.terms_of_use");
	const description = t("legal.the_rules_for_using_the_dashhub");
	return seo({
		title: name,
		description,
		origin,
		path: "/terms",
		jsonLd: [
			webPage(origin, { name, description, path: "/terms" }),
			crumbs(origin, [
				["DashHub", "/"],
				[name, "/terms"],
			]),
		],
	});
}

export function Contact({ email }: { email: string }) {
	return <a href={`mailto:${email}`}>{email}</a>;
}

export default function Terms({ loaderData: d }: Route.ComponentProps) {
	return (
		<main id="main" className="page narrow">
			<h1>{t("common.terms_of_use")}</h1>
			<p className="hint" style={{ marginTop: 8 }}>
				{t("legal.last_updated", t(UPDATED))}
			</p>
			<article className="prose" style={{ marginTop: 28 }}>
				<p>{rich("legal.these_terms_cover_this_website_and", [<a key={0} href="https://github.com/alexistb2904/DashHub/blob/main/LICENSE" />], d.operator)}</p>

				<h2>{t("legal.who_runs_the_site")}</h2>
				<p>{rich("legal.publisher_and_publication_director_france_contac", [<Contact key={0} email={d.contact} />], d.operator)}</p>
				{d.hosting && <p>{t("legal.hosting_provider", d.hosting)}</p>}

				<h2>{t("legal.the_service")}</h2>
				<p>{t("legal.the_site_lists_extensions_profiles_themes")}</p>

				<h2>{t("legal.your_account")}</h2>
				<ul>
					<li>{t("legal.you_sign_in_with_a_github")}</li>
					<li>{t("legal.youre_responsible_for_what_you_do")}</li>
					<li>{t("legal.pick_a_username_that_doesnt_impersonate")}</li>
					<li>{t("legal.you_can_delete_your_account_at")}</li>
					<li>{t("legal.we_can_suspend_or_delete_an")}</li>
				</ul>

				<h2>{t("legal.publishing_in_the_store")}</h2>
				<ul>
					<li>{t("legal.you_can_only_publish_code_and")}</li>
					<li>{t("legal.the_description_pictures_and_video_must")}</li>
					<li>{t("legal.nothing_you_publish_may_be_malicious")}</li>
					<li>{t("legal.if_what_you_publish_collects_personal")}</li>
					<li>{t("legal.the_first_submission_of_every_extension")}</li>
					<li>{t("legal.we_dont_have_to_publish_a")}</li>
					<li>{t("legal.you_keep_all_your_rights_to")}</li>
					<li>{t("legal.when_you_paste_a_theme_or")}</li>
				</ul>

				<h2>{t("legal.comments_likes_and_ratings")}</h2>
				<p>{t("legal.comments_are_public_dont_post_anything")}</p>

				<h2>{t("legal.moderation")}</h2>
				<ul>
					<li>{t("legal.we_can_refuse_hide_or_remove")}</li>
					<li>{t("legal.people_make_these_decisions_the_only")}</li>
					<li>{t("legal.we_dont_have_your_email_address")}</li>
					<li>{rich("legal.if_you_disagree_write_to_and", [<Contact key={0} email={d.contact} />])}</li>
				</ul>

				<h2>{t("legal.installing_from_the_store")}</h2>
				<p>{t("legal.whats_in_the_store_is_made")}</p>

				<h2>{t("legal.other_companies_services")}</h2>
				<p>{t("legal.dashhub_and_its_extensions_can_connect")}</p>

				<h2>{t("legal.things_you_must_not_do")}</h2>
				<ul>
					<li>{t("legal.break_the_law_or_help_someone")}</li>
					<li>{t("legal.try_to_get_into_accounts_data")}</li>
					<li>{t("legal.overload_the_site_scrape_it_in")}</li>
					<li>{t("legal.use_the_site_to_spread_malware")}</li>
				</ul>

				<h2 id="report">{t("legal.reporting_illegal_content")}</h2>
				<p>{rich("legal.anyone_can_report_an_extension_a", [<Contact key={0} email={d.contact} />])}</p>
				<ul>
					<li>{t("legal.the_link_to_the_content")}</li>
					<li>{t("legal.why_you_think_its_illegal_or")}</li>
					<li>{t("legal.your_name_and_email_address_unless")}</li>
					<li>{t("legal.a_statement_that_you_believe_in")}</li>
				</ul>
				<p>{t("legal.well_confirm_that_we_got_it")}</p>
				<h3>{t("legal.copyright")}</h3>
				<p>{t("legal.for_a_copyright_report_including_under")}</p>

				<h2>{t("legal.no_warranty")}</h2>
				<p>{t("legal.as_far_as_the_law_allows")}</p>

				<h2>{t("legal.liability")}</h2>
				<p>{t("legal.as_far_as_the_law_allows_2")}</p>

				<h2>{t("legal.changes_to_these_terms")}</h2>
				<p>
					{rich("legal.we_can_change_these_terms_the", [
						<a key={0} href="https://github.com/alexistb2904/DashHub/commits/main/apps/website/app/routes/legal/terms.tsx" />,
					])}
				</p>

				<h2>{t("legal.law_and_disputes")}</h2>
				<p>{t("legal.these_terms_are_governed_by_french")}</p>

				<h2>{t("legal.contact")}</h2>
				<p>{rich("legal.questions_about_these_terms_how_we", [<Contact key={0} email={d.contact} />, <Link key={1} to="/privacy" />])}.</p>
			</article>
		</main>
	);
}
