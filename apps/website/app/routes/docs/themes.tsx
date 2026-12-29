import { env } from "../../../server/env";
import { DocPage } from "../../components/docs/DocPage";
import { article, crumbs, howTo, seo } from "../../seo";
import type { Route } from "./+types/themes";
import { rich, t } from "../../i18n";
import { Link } from "../../link";

const TITLE = "docs-themes.themes_in_dashhub";
const DESCRIPTION = "docs-themes.change_the_colors_font_and_corners";

const STEPS = [
	{ name: "docs-themes.open_the_theme_picker", text: "docs-themes.in_the_editor_top_bar_click" },
	{ name: "docs-themes.pick_a_theme", text: "docs-themes.click_a_theme_in_the_list" },
	{ name: "docs-themes.go_back_if_you_dont_like", text: "docs-themes.click_back_to_followed_by_the" },
];

export const loader = () => ({ origin: env.publicUrl });

export function meta({ loaderData: data }: Route.MetaArgs) {
	const origin = data?.origin ?? "";
	return seo({
		title: TITLE,
		description: DESCRIPTION,
		origin,
		path: "/docs/themes",
		type: "article",
		jsonLd: [
			article(origin, { title: TITLE, description: DESCRIPTION, path: "/docs/themes" }),
			howTo(t("docs-themes.change_the_theme_of_your_dashhub"), STEPS, "PT2M"),
			crumbs(origin, [
				["DashHub", "/"],
				[t("common.docs"), "/docs"],
				[t("common.themes"), "/docs/themes"],
			]),
		],
	});
}

export default function ThemesGuide() {
	return (
		<DocPage
			crumb={t("common.themes")}
			title={t("docs-themes.change_the_look_with_a_theme")}
			lede={t("docs-themes.a_theme_sets_the_colors_the")}
			toc={[
				["what", t("docs-themes.what_a_theme_changes")],
				["pick", t("docs-themes.pick_a_theme")],
				["make", t("docs-themes.make_or_edit_your_own")],
				["fonts", t("docs-themes.fonts")],
				["share", t("docs-themes.share_a_theme")],
				["install", t("docs-themes.get_a_theme_from_the_community")],
				["auto", t("docs-themes.let_dashhub_choose_for_you")],
				["widget", t("docs-themes.change_one_widget_only")],
				["css", t("docs-themes.custom_css")],
				["limits", t("docs-themes.limits")],
			]}>
			<h2 id="what">{t("docs-themes.what_a_theme_changes")}</h2>
			<p>{t("docs-themes.a_theme_holds")}</p>
			<ul>
				<li>{t("docs-themes.the_colors_for_dark_mode_and")}</li>
				<li>{t("docs-themes.the_accent_color_which_buttons_use")}</li>
				<li>{t("docs-themes.the_font")}</li>
				<li>{t("docs-themes.the_roundness_of_the_corners")}</li>
				<li>{t("docs-themes.the_opacity_and_the_blur_of")}</li>
				<li>{t("docs-themes.the_navigation_bar_when_it_shows")}</li>
				<li>{t("docs-themes.an_accent_for_the_editor_if")}</li>
				<li>{t("docs-themes.a_separate_background_for_the_editor")}</li>
				<li>{t("docs-themes.custom_css_for_your_screens_if")}</li>
			</ul>
			<p>{t("docs-themes.it_changes_your_screens_and_the")}</p>

			<h2 id="pick">{t("docs-themes.pick_a_theme")}</h2>
			<ol>
				<li>{rich("docs-themes.in_the_editor_top_bar_click_2", [<strong key={0} />])}</li>
				<li>{t("docs-themes.click_a_theme_in_the_list_2")}</li>
				<li>{rich("docs-themes.to_undo_click_back_to_followed", [<strong key={0} />])}</li>
			</ol>
			<p>{rich("docs-themes.you_can_also_go_to_settings", [<strong key={0} />, <strong key={1} />, <strong key={2} />])}</p>
			<p>{rich("docs-themes.every_theme_has_a_dark_and", [<strong key={0} />])}</p>

			<h2 id="make">{t("docs-themes.make_or_edit_your_own")}</h2>
			<ol>
				<li>{rich("docs-themes.click_the_theme_button_then_customize", [<strong key={0} />, <strong key={1} />, <strong key={2} />, <strong key={3} />])}</li>
				<li>{rich("docs-themes.change_the_colors_the_font_the", [<strong key={0} />, <strong key={1} />, <strong key={2} />])}</li>
				<li>{rich("docs-themes.click_done", [<strong key={0} />])}.</li>
			</ol>
			<p>{rich("docs-themes.the_six_included_themes_cant_be", [<strong key={0} />, <strong key={1} />, <strong key={2} />])}.</p>
			<p>{rich("docs-themes.if_colors_hide_text", [<strong key={0} />])}</p>
			<p>{t("docs-themes.tile_opacity_and_blur_only_show")}</p>
			<p>{rich("docs-themes.transparent_colors", [<strong key={0} />])}</p>
			<p>{rich("docs-themes.ai_theme", [<strong key={0} />, <strong key={1} />])}</p>

			<h2 id="fonts">{t("docs-themes.fonts")}</h2>
			<p>{rich("docs-themes.under_font_pick_one_from_the", [<strong key={0} />, <strong key={1} />])}</p>
			<p>{t("docs-themes.an_exported_theme_only_names_its")}</p>

			<h2 id="share">{t("docs-themes.share_a_theme")}</h2>
			<ol>
				<li>{rich("docs-themes.in_settings_appearance_right_click_your", [<strong key={0} />, <strong key={1} />, <strong key={2} />])}</li>
				<li>{rich("docs-themes.go_to_the_sharing_page_and", [<Link key={0} to="/share?kind=theme" />])}</li>
				<li>{t("docs-themes.paste_the_code_or_pick_the")}</li>
			</ol>
			<p>{t("docs-themes.the_theme_is_public_right_away")}</p>
			<p>{rich("docs-themes.to_send_a_theme_to_a", [<strong key={0} />])}</p>

			<h2 id="install">{t("docs-themes.get_a_theme_from_the_community")}</h2>
			<ol>
				<li>
					{rich("docs-themes.click_the_theme_button_then_more", [<strong key={0} />, <strong key={1} />, <strong key={2} />, <strong key={3} />, <strong key={4} />])}.
				</li>
				<li>{rich("docs-themes.the_list_has_included_your_themes", [<strong key={0} />, <strong key={1} />, <strong key={2} />, <Link key={3} to="/themes" />])}.</li>
				<li>{t("docs-themes.click_a_community_theme_it_installs")}</li>
			</ol>
			<p>{t("docs-themes.the_community_list_needs_an_internet")}</p>

			<h2 id="auto">{t("docs-themes.let_dashhub_choose_for_you")}</h2>
			<ul>
				<li>{rich("docs-themes.accent_follows_in_settings_appearance_takes", [<strong key={0} />, <strong key={1} />, <strong key={2} />])}</li>
				<li>{rich("docs-themes.an_automation_can_run_the_switch", [<strong key={0} />])}</li>
			</ul>

			<h2 id="widget">{t("docs-themes.change_one_widget_only")}</h2>
			<p>{rich("docs-themes.each_widget_has_an_appearance_section", [<strong key={0} />, <strong key={1} />])}</p>

			<h2 id="css">{t("docs-themes.custom_css")}</h2>
			<p>{rich("docs-themes.for_people_who_write_css_under", [<strong key={0} />, <strong key={1} />, <strong key={2} />])}</p>
			<p>
				{rich("docs-themes.the_names_you_can_style_are", [
					<a key={0} href="https://github.com/alexistb2904/DashHub/blob/main/apps/ui/src/styles/deck.css" />,
					<code key={1} />,
				])}
			</p>
			<p>{rich("docs-themes.a_theme_can_carry_its_own", [<strong key={0} />, <strong key={1} />])}</p>

			<h2 id="limits">{t("docs-themes.limits")}</h2>
			<ul>
				<li>{t("docs-themes.a_theme_file_is_64_kb")}</li>
				<li>{t("docs-themes.a_theme_holds_colors_a_font")}</li>
				<li>{t("docs-themes.colors_are_written_like_4f7fe0_a")}</li>
				<li>{t("docs-themes.a_theme_needs_a_name_and")}</li>
				<li>{t("docs-themes.a_theme_made_for_a_newer")}</li>
				<li>{t("docs-themes.you_can_share_10_themes_and")}</li>
			</ul>
			<p>{rich("docs-themes.still_stuck_look_at_the_questions", [<Link key={0} to="/docs/faq" />, <a key={1} href="https://github.com/alexistb2904/DashHub/issues" />])}.</p>
		</DocPage>
	);
}
