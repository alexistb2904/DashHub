import { env } from "../../../server/env";
import { DocPage } from "../../components/docs/DocPage";
import { article, crumbs, howTo, seo } from "../../seo";
import type { Route } from "./+types/widgets";
import { rich, t } from "../../i18n";
import { Link } from "../../link";

const TITLE = "docs-widgets.copy_paste_and_share_widgets_in";
const DESCRIPTION = "docs-widgets.copy_a_dashhub_widget_as_code";

const STEPS = [
	{ name: "docs-widgets.copy_the_widget", text: "docs-widgets.in_the_editor_right_click_the" },
	{ name: "docs-widgets.open_the_page_that_gets_it", text: "docs-widgets.go_to_the_page_where_you" },
	{ name: "docs-widgets.paste_it", text: "docs-widgets.right_click_an_empty_spot_and" },
	{ name: "docs-widgets.add_it", text: "docs-widgets.click_add_to_the_page" },
];

export const loader = () => ({ origin: env.publicUrl });

export function meta({ loaderData: data }: Route.MetaArgs) {
	const origin = data?.origin ?? "";
	return seo({
		title: TITLE,
		description: DESCRIPTION,
		origin,
		path: "/docs/widgets",
		type: "article",
		jsonLd: [
			article(origin, { title: TITLE, description: DESCRIPTION, path: "/docs/widgets" }),
			howTo(t("docs-widgets.copy_and_paste_a_widget_in"), STEPS, "PT2M"),
			crumbs(origin, [
				["DashHub", "/"],
				[t("common.docs"), "/docs"],
				[t("common.widgets"), "/docs/widgets"],
			]),
		],
	});
}

export default function WidgetsGuide() {
	return (
		<DocPage
			crumb={t("common.widgets")}
			title={t("docs-widgets.copy_paste_and_share_widgets")}
			lede={t("docs-widgets.any_widget_you_built_can_become")}
			toc={[
				["what", t("docs-widgets.what_widget_code_is")],
				["copy", t("docs-widgets.copy_a_widget")],
				["paste", t("docs-widgets.paste_a_widget")],
				["check", t("docs-widgets.what_dashhub_checks")],
				["html", t("docs-widgets.custom_html_in_shared_code")],
				["share", t("docs-widgets.share_a_widget")],
				["install", t("docs-widgets.use_a_widget_from_the_site")],
				["limits", t("docs-widgets.limits")],
			]}>
			<h2 id="what">{t("docs-widgets.what_widget_code_is")}</h2>
			<p>{rich("docs-widgets.widget_code_is_a_short_text", [<strong key={0} />, <strong key={1} />, <code key={2} />])}</p>

			<h2 id="copy">{t("docs-widgets.copy_a_widget")}</h2>
			<ol>
				<li>{t("docs-widgets.in_the_editor_right_click_the_2")}</li>
				<li>{rich("docs-widgets.choose_copy_widget_code", [<strong key={0} />])}.</li>
			</ol>
			<p>
				{rich("docs-widgets.the_code_is_now_in_your", [<kbd key={0} />])}+<kbd>V</kbd>.
			</p>

			<h2 id="paste">{t("docs-widgets.paste_a_widget")}</h2>
			<p>{t("docs-widgets.use_any_of_these")}</p>
			<ul>
				<li>{rich("docs-widgets.right_click_an_empty_spot_of", [<strong key={0} />])}</li>
				<li>{rich("docs-widgets.open_the_library_go_to_essentials", [<strong key={0} />, <strong key={1} />])}.</li>
				<li>{rich("docs-widgets.press_ctrl_v_to_paste_a", [<kbd key={0} />, <kbd key={1} />])}</li>
			</ul>
			<p>{rich("docs-widgets.the_paste_window_fills_itself_if", [<strong key={0} />])}.</p>

			<h2 id="check">{t("docs-widgets.what_dashhub_checks")}</h2>
			<p>{t("docs-widgets.pasting_never_runs_anything_dashhub_reads")}</p>
			<ul>
				<li>{rich("docs-widgets.what_it_runs_lists_the_actions", [<strong key={0} />])}</li>
				<li>{rich("docs-widgets.switched_off_until_you_check_them", [<strong key={0} />, <strong key={1} />])}.</li>
				<li>{rich("docs-widgets.missing_extensions_lists_the_extensions_the", [<strong key={0} />])}</li>
			</ul>
			<p>{t("docs-widgets.colors_are_cleaned_too_a_color")}</p>

			<h2 id="html">{t("docs-widgets.custom_html_in_shared_code")}</h2>
			<p>{rich("docs-widgets.a_custom_html_widget_is_real", [<Link key={0} to="/docs/custom-html" />, <Link key={1} to="/docs/custom-html#manifest" />])}.</p>
			<ul>
				<li>{t("docs-widgets.no_address_the_widget_is_added")}</li>
				<li>{rich("docs-widgets.some_addresses_they_belong_to_whoever", [<strong key={0} />, <Link key={1} to="/docs/custom-html#permissions" />])}</li>
				<li>{rich("docs-widgets.if_the_widget_tries_a_new", [<strong key={0} />])}</li>
			</ul>

			<h2 id="share">{t("docs-widgets.share_a_widget")}</h2>
			<ol>
				<li>{t("docs-widgets.copy_the_widget_code_as_above")}</li>
				<li>{rich("docs-widgets.go_to_the_sharing_page_and", [<Link key={0} to="/share?kind=widget" />])}</li>
				<li>{t("docs-widgets.paste_the_code_or_pick_the")}</li>
			</ol>
			<p>{t("docs-widgets.it_goes_public_right_away_unless")}</p>

			<h2 id="install">{t("docs-widgets.use_a_widget_from_the_site")}</h2>
			<ol>
				<li>{rich("docs-widgets.open_the_widget_catalog_and_click", [<Link key={0} to="/widgets" />])}</li>
				<li>{rich("docs-widgets.the_page_shows_a_preview_and", [<strong key={0} />])}</li>
				<li>{rich("docs-widgets.click_copy_code_or_download_json", [<strong key={0} />, <strong key={1} />])}.</li>
				<li>{t("docs-widgets.paste_it_in_the_editor_as")}</li>
			</ol>

			<h2 id="limits">{t("docs-widgets.limits")}</h2>
			<ul>
				<li>{t("docs-widgets.widget_code_is_256_kb_at")}</li>
				<li>{t("docs-widgets.a_dial_cant_be_copied_as")}</li>
				<li>{t("docs-widgets.a_code_made_for_a_newer")}</li>
				<li>{t("docs-widgets.a_widget_from_an_extension_needs")}</li>
				<li>{t("docs-widgets.you_can_share_10_themes_and")}</li>
				<li>{t("docs-widgets.sharing_needs_an_account_pasting_in")}</li>
			</ul>
			<p>{rich("docs-widgets.still_stuck_look_at_the_questions", [<Link key={0} to="/docs/faq" />, <a key={1} href="https://github.com/alexistb2904/DashHub/issues" />])}.</p>
		</DocPage>
	);
}
