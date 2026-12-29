import { env } from "../../../server/env";
import { DocPage } from "../../components/docs/DocPage";
import { article, crumbs, howTo, seo } from "../../seo";
import type { Route } from "./+types/profiles";
import { rich, t } from "../../i18n";
import { Link } from "../../link";

const TITLE = "docs-profiles.profiles_in_dashhub";
const DESCRIPTION = "docs-profiles.export_a_dashhub_setup_import_one";

const STEPS = [
	{ name: "docs-profiles.download_a_profile", text: "docs-profiles.open_a_profile_on_the_website" },
	{ name: "docs-profiles.open_profiles", text: "docs-profiles.in_the_dashhub_editor_open_profiles" },
	{ name: "docs-profiles.import_it", text: "docs-profiles.click_import_and_pick_the_file" },
	{ name: "docs-profiles.check_the_review", text: "docs-profiles.read_the_list_of_what_stays" },
];

export const loader = () => ({ origin: env.publicUrl });

export function meta({ loaderData: data }: Route.MetaArgs) {
	const origin = data?.origin ?? "";
	return seo({
		title: TITLE,
		description: DESCRIPTION,
		origin,
		path: "/docs/profiles",
		type: "article",
		jsonLd: [
			article(origin, { title: TITLE, description: DESCRIPTION, path: "/docs/profiles" }),
			howTo(t("docs-profiles.import_a_dashhub_profile"), STEPS, "PT3M"),
			crumbs(origin, [
				["DashHub", "/"],
				[t("common.docs"), "/docs"],
				[t("common.profiles"), "/docs/profiles"],
			]),
		],
	});
}

export default function ProfilesGuide() {
	return (
		<DocPage
			crumb={t("common.profiles")}
			title={t("docs-profiles.import_export_and_share_profiles")}
			lede={t("docs-profiles.a_profile_is_a_whole_setup")}
			toc={[
				["what", t("docs-profiles.what_a_profile_is")],
				["import", t("docs-profiles.import_a_profile")],
				["review", t("docs-profiles.what_the_app_reviews")],
				["export", t("docs-profiles.export_a_profile")],
				["share", t("docs-profiles.share_it_on_this_website")],
				["update", t("docs-profiles.update_a_shared_profile")],
				["limits", t("docs-profiles.limits")],
			]}>
			<h2 id="what">{t("docs-profiles.what_a_profile_is")}</h2>
			<p>{t("docs-profiles.every_screen_shows_every_page_by")}</p>

			<h2 id="import">{t("docs-profiles.import_a_profile")}</h2>
			<ol>
				<li>{rich("docs-profiles.get_the_file_on_the_website", [<Link key={0} to="/profiles" />])}</li>
				<li>{rich("docs-profiles.in_the_editor_open_profiles", [<strong key={0} />])}.</li>
				<li>{rich("docs-profiles.click_import_and_pick_the_file_2", [<strong key={0} />])}</li>
				<li>{rich("docs-profiles.read_the_review_window_then_click", [<strong key={0} />])}.</li>
			</ol>
			<p>{t("docs-profiles.your_own_pages_stay_as_they")}</p>

			<h2 id="review">{t("docs-profiles.what_the_app_reviews")}</h2>
			<p>{rich("docs-profiles.the_review_window_shows_how_many", [<strong key={0} />])}</p>
			<p>{rich("docs-profiles.items_that_can_control_your_pc", [<strong key={0} />, <strong key={1} />, <strong key={2} />])}</p>
			<p>{t("docs-profiles.nothing_runs_during_the_import_automations")}</p>

			<h2 id="export">{t("docs-profiles.export_a_profile")}</h2>
			<ol>
				<li>{rich("docs-profiles.in_the_editor_open_profiles_and", [<strong key={0} />])}</li>
				<li>{rich("docs-profiles.click_export_you_get_a_json", [<strong key={0} />])}</li>
			</ol>
			<p>{rich("docs-profiles.to_export_all_your_pages_without", [<strong key={0} />])}</p>

			<h2 id="share">{t("docs-profiles.share_it_on_this_website")}</h2>
			<p>{t("docs-profiles.a_profile_on_this_website_lives")}</p>
			<ol>
				<li>{t("docs-profiles.export_your_profile_or_several_and")}</li>
				<li>{rich("docs-profiles.go_to_the_sharing_page_and", [<Link key={0} to="/profiles/submit" />])}</li>
				<li>{t("docs-profiles.paste_the_repository_link_add_a")}</li>
				<li>{t("docs-profiles.click_share_it")}</li>
			</ol>
			<p>{t("docs-profiles.it_goes_public_right_away_with")}</p>

			<h2 id="update">{t("docs-profiles.update_a_shared_profile")}</h2>
			<p>{rich("docs-profiles.push_the_new_files_to_the", [<code key={0} />])}</p>

			<h2 id="limits">{t("docs-profiles.limits")}</h2>
			<ul>
				<li>{t("docs-profiles.you_can_share_3_profiles_per")}</li>
				<li>{t("docs-profiles.the_repository_must_be_public_on")}</li>
				<li>{t("docs-profiles.a_title_is_2_to_60")}</li>
				<li>{t("docs-profiles.up_to_8_pictures_and_8")}</li>
				<li>{t("docs-profiles.pictures_must_come_from_github_gitlab")}</li>
				<li>{t("docs-profiles.sharing_needs_an_account_importing_doesnt")}</li>
			</ul>
			<p>{rich("docs-profiles.looking_for_a_single_widget_or", [<Link key={0} to="/docs/widgets" />, <Link key={1} to="/docs/themes" />])}.</p>
		</DocPage>
	);
}
