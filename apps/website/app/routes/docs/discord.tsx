import { env } from "../../../server/env";
import { DocPage } from "../../components/docs/DocPage";
import { article, crumbs, howTo, seo } from "../../seo";
import type { Route } from "./+types/discord";
import { rich, t } from "../../i18n";
import { Link } from "../../link";

const PORTAL = "https://discord.com/developers/applications";

const TITLE = "docs-discord.link_discord_to_dashhub_step_by";
const DESCRIPTION = "docs-discord.create_the_small_discord_app_dashhub";

const STEPS = [
	{ name: "docs-discord.open_the_discord_developer_portal", text: "docs-discord.go_to_discord_com_developers_applications" },
	{ name: "docs-discord.create_the_app", text: "docs-discord.click_new_application_name_it_dashhub" },
	{ name: "docs-discord.add_the_redirect", text: "docs-discord.click_oauth2_in_the_menu_on" },
	{ name: "docs-discord.turn_on_public_client", text: "docs-discord.still_in_oauth2_turn_on_public" },
	{ name: "docs-discord.copy_the_client_id", text: "docs-discord.on_the_same_page_under_client" },
	{ name: "docs-discord.authorize_dashhub", text: "docs-discord.save_in_dashhub_discord_opens_a" },
];

export const loader = () => ({ origin: env.publicUrl });

export function meta({ loaderData: data }: Route.MetaArgs) {
	const origin = data?.origin ?? "";
	return seo({
		title: TITLE,
		description: DESCRIPTION,
		origin,
		path: "/docs/discord",
		type: "article",
		jsonLd: [
			article(origin, { title: TITLE, description: DESCRIPTION, path: "/docs/discord" }),
			howTo(t("docs-discord.link_discord_to_dashhub"), STEPS, "PT2M"),
			crumbs(origin, [
				["DashHub", "/"],
				[t("common.docs"), "/docs"],
				[t("docs-discord.link_discord"), "/docs/discord"],
			]),
		],
	});
}

export default function DiscordGuide() {
	return (
		<DocPage
			crumb={t("docs-discord.link_discord")}
			title={t("docs-discord.link_discord")}
			lede={t("docs-discord.discord_wants_you_to_create_a")}
			toc={[
				["before", t("docs-discord.before_you_start")],
				["steps", t("docs-discord.the_steps")],
				["can", t("docs-discord.what_you_can_do")],
				["again", t("docs-discord.when_discord_asks_again")],
				["trouble", t("docs-discord.if_something_goes_wrong")],
				["privacy", t("docs-discord.what_stays_on_your_pc")],
			]}
			actions={
				<a className="btn primary" href={PORTAL}>
					{t("docs-discord.open_the_developer_portal")}
				</a>
			}>
			<h2 id="before">{t("docs-discord.before_you_start")}</h2>
			<ul>
				<li>{t("docs-discord.open_the_discord_app_on_the")}</li>
				<li>{rich("docs-discord.the_developer_portal_is_only_in", [<strong key={0} />])}.</li>
			</ul>

			<h2 id="steps">{t("docs-discord.the_steps")}</h2>
			<ol>
				<li>{rich("docs-discord.open_the_discord_developer_portal_and", [<a key={0} href={PORTAL} />])}</li>
				<li>{rich("docs-discord.click_new_application_in_the_top", [<strong key={0} />, <code key={1} />, <strong key={2} />])}.</li>
				<li>{rich("docs-discord.in_the_menu_on_the_left", [<strong key={0} />])}.</li>
				<li>{rich("docs-discord.scroll_to_redirects_and_click_add", [<strong key={0} />, <strong key={1} />, <code key={2} />, <strong key={3} />])}</li>
				<li>{rich("docs-discord.still_in_oauth2_turn_on_public_2", [<strong key={0} />, <strong key={1} />, <strong key={2} />, <strong key={3} />])}</li>
				<li>{rich("docs-discord.back_at_the_top_of_the", [<strong key={0} />, <strong key={1} />, <em key={2} />])}</li>
				<li>{rich("docs-discord.click_save_in_dashhub_a_discord", [<strong key={0} />, <strong key={1} />])}.</li>
			</ol>
			<p>{t("docs-discord.thats_it_you_can_ignore_everything")}</p>

			<h2 id="can">{t("docs-discord.what_you_can_do")}</h2>
			<p>{rich("docs-discord.in_the_editor_add_a_ready", [<strong key={0} />, <strong key={1} />])}</p>
			<ul>
				<li>{rich("docs-discord.see_your_call_who_is_in", [<strong key={0} />])}</li>
				<li>{rich("docs-discord.control_your_mic_mute_deafen_noise", [<strong key={0} />])}</li>
				<li>{rich("docs-discord.share_your_screen_or_turn_on", [<strong key={0} />])}</li>
				<li>{rich("docs-discord.play_sounds_discords_soundboard_or_your", [<strong key={0} />])}</li>
				<li>{rich("docs-discord.read_and_be_notified_the_text", [<strong key={0} />])}</li>
				<li>{rich("docs-discord.move_around_see_who_is_in", [<strong key={0} />])}</li>
				<li>{rich("docs-discord.show_a_status_a_short_text", [<strong key={0} />])}</li>
			</ul>
			<p>{t("docs-discord.dashhub_cant_show_what_other_people")}</p>

			<h2 id="again">{t("docs-discord.when_discord_asks_again")}</h2>
			<p>{rich("docs-discord.discord_shows_its_window_again_when", [<strong key={0} />, <strong key={1} />, <strong key={2} />, <strong key={3} />])}</p>

			<h2 id="trouble">{t("docs-discord.if_something_goes_wrong")}</h2>
			<h3 id="nothing-happens-after-i-click-save">{t("docs-discord.nothing_happens_after_i_click_save")}</h3>
			<p>{t("docs-discord.check_that_the_discord_app_is")}</p>
			<h3 id="discord-says-the-redirect-is-invalid">{t("docs-discord.discord_says_the_redirect_is_invalid")}</h3>
			<p>{rich("docs-discord.the_redirect_is_missing_or_mistyped", [<strong key={0} />, <code key={1} />, <code key={2} />, <strong key={3} />])}.</p>
			<h3 id="discord-asks-me-to-approve-dashhub">{t("docs-discord.discord_asks_me_to_approve_dashhub")}</h3>
			<p>{rich("docs-discord.public_client_is_off_in_your", [<strong key={0} />, <strong key={1} />, <strong key={2} />])}.</p>
			<h3 id="i-set-up-discord-with-an">{t("docs-discord.i_set_up_discord_with_an")}</h3>
			<p>{rich("docs-discord.older_versions_also_asked_for_the", [<strong key={0} />])}</p>
			<h3 id="a-sound-answers-not-authenticated-or">{t("docs-discord.a_sound_answers_not_authenticated_or")}</h3>
			<p>{rich("docs-discord.older_versions_of_dashhub_didnt_ask", [<strong key={0} />, <strong key={1} />, <strong key={2} />])}</p>
			<h3 id="i-clicked-cancel-instead-of-authorize">{t("docs-discord.i_clicked_cancel_instead_of_authorize")}</h3>
			<p>{rich("docs-discord.click_ask_discord_again_under_extensions", [<strong key={0} />, <strong key={1} />])}</p>
			<h3 id="still-stuck">{t("docs-discord.still_stuck")}</h3>
			<p>{rich("docs-discord.look_at_the_other_questions_and", [<Link key={0} to="/docs/faq" />, <a key={1} href="https://github.com/alexistb2904/DashHub/issues" />])}</p>

			<h2 id="privacy">{t("docs-discord.what_stays_on_your_pc")}</h2>
			<p>{t("docs-discord.your_client_id_and_your_discord")}</p>
		</DocPage>
	);
}
