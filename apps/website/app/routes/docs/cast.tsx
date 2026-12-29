import { env } from "../../../server/env";
import { DocPage } from "../../components/docs/DocPage";
import { NEST_GUIDE } from "../../content/discover";
import { article, crumbs, seo } from "../../seo";
import type { Route } from "./+types/cast";
import { rich, t } from "../../i18n";
import { Link } from "../../link";

const PATH = "/docs/cast";
const TITLE = "docs-cast.cast_dashhub_to_a_chromecast_tv";
const DESCRIPTION = "docs-cast.show_your_dashhub_deck_on_a";

const CONTENTS: [string, string][] = [
	["devices", "docs-cast.devices_that_work"],
	["first", "docs-cast.set_it_up_the_first_time"],
	["add", "docs-cast.add_a_device_later"],
	["each", "docs-cast.choose_what_each_device_shows"],
	["stops", "docs-cast.when_the_cast_stops"],
	["troubleshoot", "docs-cast.troubleshooting"],
];

export const loader = () => ({ origin: env.publicUrl });

export function meta({ loaderData }: Route.MetaArgs) {
	const origin = loaderData?.origin ?? "";
	return seo({
		title: TITLE,
		description: DESCRIPTION,
		origin,
		path: PATH,
		type: "article",
		jsonLd: [
			article(origin, { title: TITLE, description: DESCRIPTION, path: PATH }),
			crumbs(origin, [
				["DashHub", "/"],
				[t("common.docs"), "/docs"],
				[t("docs-cast.cast_to_a_display"), PATH],
			]),
		],
	});
}

export default function CastGuide() {
	return (
		<DocPage
			crumb={t("docs-cast.cast_to_a_display")}
			title={TITLE}
			lede={DESCRIPTION}
			toc={CONTENTS}
			actions={
				<>
					<Link className="button primary" to="/download">
						{t("common.download_dashhub")}
					</Link>
					<Link className="button" to={NEST_GUIDE.path}>
						{t("docs-cast.what_a_nest_hub_can_do")}
					</Link>
				</>
			}>
			<h2 id="devices">{t("docs-cast.devices_that_work")}</h2>
			<p>{t("docs-cast.dashhub_runs_on_your_computer_and")}</p>
			<ul>
				<li>{rich("docs-cast.with_touch_nest_hub_1st_and", [<strong key={0} />])}</li>
				<li>{rich("docs-cast.without_touch_a_chromecast_plugged_into", [<strong key={0} />])}</li>
				<li>{rich("docs-cast.wont_work_nest_mini_nest_audio", [<strong key={0} />])}</li>
			</ul>
			<p>{t("docs-cast.the_deck_is_designed_for_the")}</p>

			<h2 id="first">{t("docs-cast.set_it_up_the_first_time")}</h2>
			<ol>
				<li>{rich("docs-cast.install_dashhub_on_your_computer_and", [<Link key={0} to="/download" />])}</li>
				<li>{rich("docs-cast.at_your_screen_choose_cast_device", [<strong key={0} />, <strong key={1} />])}.</li>
				<li>{rich("docs-cast.dashhub_searches_your_network_for_a", [<strong key={0} />, <strong key={1} />])}</li>
				<li>{rich("docs-cast.choose_show_it_on_the_device", [<strong key={0} />])}</li>
			</ol>
			<p>{t("docs-cast.give_the_device_a_fixed_address")}</p>

			<h2 id="add">{t("docs-cast.add_a_device_later")}</h2>
			<ol>
				<li>{rich("docs-cast.in_the_dashhub_editor_open_settings", [<strong key={0} />, <strong key={1} />, <strong key={2} />])}.</li>
				<li>{rich("docs-cast.choose_search_the_network_then_pick", [<strong key={0} />, <strong key={1} />, <strong key={2} />, <strong key={3} />])}.</li>
			</ol>
			<p>{rich("docs-cast.you_can_add_up_to_16", [<strong key={0} />])}</p>

			<h2 id="each">{t("docs-cast.choose_what_each_device_shows")}</h2>
			<p>{rich("docs-cast.choose_settings_next_to_a_device", [<strong key={0} />])}</p>
			<ul>
				<li>{rich("docs-cast.what_this_screen_shows_automatic_profile", [<strong key={0} />, <strong key={1} />, <strong key={2} />, <strong key={3} />])}</li>
				<li>{rich("docs-cast.dont_interrupt_whats_playing_when_this", [<strong key={0} />])}</li>
				<li>{rich("docs-cast.navigation_bar_where_the_bar_sits", [<strong key={0} />])}</li>
			</ul>
			<p>{rich("docs-cast.remove_this_screen_at_the_bottom", [<strong key={0} />])}</p>

			<h2 id="stops">{t("docs-cast.when_the_cast_stops")}</h2>
			<p>{rich("docs-cast.a_cast_has_no_time_limit", [<strong key={0} />, <strong key={1} />])}</p>
			<p>{t("docs-cast.dashhub_needs_your_computer_awake_while")}</p>
			<p>{rich("docs-cast.to_stop_casting_for_a_while", [<strong key={0} />, <strong key={1} />, <strong key={2} />, <strong key={3} />])}</p>

			<h2 id="troubleshoot">{t("docs-cast.troubleshooting")}</h2>
			<ul>
				<li>{rich("docs-cast.dashhub_doesnt_find_the_device_check", [<strong key={0} />, <strong key={1} />])}</li>
				<li>
					{rich("docs-cast.the_device_shows_dashhub_but_the", [<strong key={0} />, <strong key={1} />])}, <strong>{t("docs-cast.devices")}</strong>,{" "}
					<strong>{t("docs-cast.network_settings")}</strong>.
				</li>
				<li>{rich("docs-cast.the_device_says_not_connected_open", [<strong key={0} />, <strong key={1} />, <strong key={2} />])}</li>
				<li>{rich("docs-cast.taps_do_nothing_chromecast_and_tvs", [<strong key={0} />])}</li>
				<li>{rich("docs-cast.casting_still_fails_open_your_deck", [<strong key={0} />, <Link key={1} to="/docs/browser" />])}</li>
			</ul>
		</DocPage>
	);
}
