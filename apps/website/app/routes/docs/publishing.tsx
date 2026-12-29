import { env } from "../../../server/env";
import { DocCodeBlock } from "../../components/docs/DocCodeBlock";
import { DocPage } from "../../components/docs/DocPage";
import { Icon } from "../../components/ui/Icon";
import { article, crumbs, howTo, seo } from "../../seo";
import type { Route } from "./+types/publishing";
import { rich, t } from "../../i18n";
import { Link } from "../../link";

export const loader = () => ({ origin: env.publicUrl });

const TITLE = "publishing.publish_a_dashhub_extension";
const DESCRIPTION = "publishing.how_to_publish_a_dashhub_extension";

const STEPS = [
	{ name: "publishing.put_the_plugin_in_a_public", text: "publishing.the_root_of_a_public_github" },
	{ name: "publishing.add_dashhub_json", text: "publishing.next_to_plugin_py_add_id" },
	{ name: "publishing.push_a_version_tag", text: "publishing.push_a_tag_such_as_v1" },
	{ name: "publishing.submit_it", text: "publishing.sign_in_with_github_or_discord" },
];

export function meta({ loaderData: data }: Route.MetaArgs) {
	const origin = data?.origin ?? "";
	return seo({
		title: TITLE,
		description: DESCRIPTION,
		origin,
		path: "/publishing",
		type: "article",
		jsonLd: [
			article(origin, { title: TITLE, description: DESCRIPTION, path: "/publishing" }),
			howTo(TITLE, STEPS),
			crumbs(origin, [
				["DashHub", "/"],
				[t("common.docs"), "/docs"],
				[t("common.publish_an_extension"), "/publishing"],
			]),
		],
	});
}

export default function Publishing() {
	return (
		<DocPage
			crumb={t("common.publish_an_extension")}
			title={t("common.publish_an_extension")}
			lede={t("publishing.an_extension_is_a_folder_with")}
			toc={[
				["write", t("publishing.write_the_plugin")],
				["repository", t("publishing.put_it_in_a_public_repository")],
				["manifest", t("publishing.add_dashhub_json")],
				["tags", t("publishing.push_a_tag_for_each_version")],
				["submit", t("publishing.submit_it_once")],
				["review", t("publishing.what_the_review_looks_at")],
				["install", t("publishing.how_people_install_it")],
			]}
			actions={
				<Link className="btn primary" to="/submit">
					{t("publishing.submit_an_extension")}
				</Link>
			}>
			<h2 id="write">{t("publishing.1_write_the_plugin")}</h2>
			<p>
				{rich("publishing.start_from_the_template_in_the", [
					<a key={0} href="https://github.com/alexistb2904/DashHub/blob/main/docs/extensions/first-extension.md" />,
					<a key={1} href="https://github.com/alexistb2904/DashHub/blob/main/docs/reference/plugin-class.md" />,
					<code key={2} />,
				])}
			</p>

			<h2 id="repository">{t("publishing.2_put_it_in_a_public")}</h2>
			<p>{t("publishing.use_github_or_gitlab_the_root")}</p>
			<DocCodeBlock>{`my_extension/          the repository
  plugin.py            required
  dashhub.json         required
  locales/en.json      required
  locales/fr.json
  widget.js
  widget.css
  README.md`}</DocCodeBlock>
			<p>{rich("publishing.the_folder_name_on_peoples_pcs", [<code key={0} />, <code key={1} />, <code key={2} />])}</p>

			<h2 id="manifest">{t("publishing.3_add_dashhub_json")}</h2>
			<DocCodeBlock>{`{
  "id": "my_extension",
  "dashhub": "0.2.8"
}`}</DocCodeBlock>
			<p>{rich("publishing.dashhub_is_the_oldest_dashhub_version", [<code key={0} />, <code key={1} />])}</p>

			<h2 id="tags">{t("publishing.4_push_a_tag_for_each")}</h2>
			<p>{t("publishing.versions_come_from_git_tags_a")}</p>
			<ul>
				<li>{rich("publishing.its_name_looks_like_a_version", [<code key={0} />, <code key={1} />, <code key={2} />])},</li>
				<li>{rich("publishing.the_tagged_commit_has_a_dashhub", [<code key={0} />, <code key={1} />, <code key={2} />])}.</li>
			</ul>
			<DocCodeBlock>{`git tag v1.0.0
git push origin v1.0.0`}</DocCodeBlock>
			<p className="note">
				<Icon name="tag" size={18} />
				<span>{rich("publishing.a_version_cant_change_once_the", [<strong key={0} />, <code key={1} />])}.</span>
			</p>
			<p>{t("publishing.release_notes_are_optional_create_a")}</p>
			<p>{rich("publishing.the_site_checks_every_repository_about", [<strong key={0} />])}</p>

			<h2 id="submit">{t("publishing.5_submit_it_once")}</h2>
			<p>{t("publishing.write_the_listing_in_english")}</p>
			<p>{rich("publishing.sign_in_with_github_or_discord_2", [<Link key={0} to="/login?next=/submit" />, <Link key={1} to="/submit" />])}</p>
			<p>{t("publishing.a_moderator_then_looks_at_the")}</p>

			<h2 id="review">{t("publishing.what_the_review_looks_at")}</h2>
			<ul>
				<li>{t("publishing.the_extension_does_what_the_description")}</li>
				<li>{t("publishing.it_doesnt_send_data_anywhere_the")}</li>
				<li>{t("publishing.it_doesnt_download_and_run_code")}</li>
				<li>{rich("publishing.the_text_and_pictures_follow_the", [<Link key={0} to="/terms" />])}.</li>
			</ul>
			<p>{t("publishing.a_review_is_a_reasonable_look")}</p>

			<h2 id="install">{t("publishing.how_people_install_it")}</h2>
			<p>{rich("publishing.the_install_button_on_your_page", [<code key={0} />, <strong key={1} />, <strong key={2} />])}</p>
			<p>{rich("publishing.the_dashhub_app_and_other_tools", [<code key={0} />, <code key={1} />])}.</p>
		</DocPage>
	);
}
