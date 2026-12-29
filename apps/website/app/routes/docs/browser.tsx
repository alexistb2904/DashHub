import { env } from "../../../server/env";
import { DocPage } from "../../components/docs/DocPage";
import { article, crumbs, howTo, seo } from "../../seo";
import type { Route } from "./+types/browser";
import { rich, t, demoUrl } from "../../i18n";
import { Link } from "../../link";

const PATH = "/docs/browser";
const TITLE = "docs-browser.open_dashhub_in_a_web_browser";
const SEO_TITLE = "docs-browser.use_an_ipad_or_tablet_as";
const DESCRIPTION = "docs-browser.use_a_tablet_an_ipad_an";

const CONTENTS: [string, string][] = [
	["open", "docs-browser.open_the_address"],
	["allow", "docs-browser.allow_the_device"],
	["control", "docs-browser.view_or_control"],
	["fullscreen", "docs-browser.full_screen_and_staying_on"],
	["echo", "docs-browser.amazon_echo_show"],
	["monitor", "docs-browser.a_second_monitor_on_the_same"],
	["handheld", "docs-browser.steam_deck_and_other_handheld_pcs"],
	["troubleshoot", "docs-browser.troubleshooting"],
];

export const loader = () => ({ origin: env.publicUrl });

export function meta({ loaderData }: Route.MetaArgs) {
	const origin = loaderData?.origin ?? "";
	return seo({
		title: SEO_TITLE,
		description: DESCRIPTION,
		origin,
		path: PATH,
		type: "article",
		jsonLd: [
			article(origin, { title: SEO_TITLE, description: DESCRIPTION, path: PATH }),
			howTo(t("docs-browser.open_dashhub_in_a_web_browser"), [
				{ name: t("docs-browser.find_the_address"), text: t("docs-browser.in_the_dashhub_editor_open_settings") },
				{ name: t("docs-browser.open_it_on_the_device"), text: t("docs-browser.scan_the_qr_code_or_type") },
				{ name: t("docs-browser.allow_the_device"), text: t("docs-browser.on_the_pc_choose_allow_view") },
			]),
			crumbs(origin, [
				["DashHub", "/"],
				[t("common.docs"), "/docs"],
				[t("docs-browser.open_it_in_a_browser"), PATH],
			]),
		],
	});
}

export default function BrowserGuide() {
	return (
		<DocPage
			crumb={t("docs-browser.open_it_in_a_browser")}
			title={TITLE}
			lede={DESCRIPTION}
			toc={CONTENTS}
			actions={
				<>
					<Link className="button primary" to="/download">
						{t("common.download_dashhub")}
					</Link>
					<a className="button" href={demoUrl()}>
						{t("docs-browser.try_the_dashboard")}
					</a>
				</>
			}>
			<h2 id="open">{t("docs-browser.open_the_address")}</h2>
			<p>{rich("docs-browser.any_device_with_safari_chrome_firefox", [<Link key={0} to="/docs/connect#pc-hotspot" />])}</p>
			<ol>
				<li>{rich("docs-browser.in_the_dashhub_editor_on_your", [<strong key={0} />, <strong key={1} />])}.</li>
				<li>{rich("docs-browser.at_the_top_under_connect_a", [<strong key={0} />])}</li>
				<li>{t("docs-browser.scan_the_qr_code_with_the")}</li>
			</ol>
			<p>{rich("docs-browser.during_dashhubs_first_setup_choosing_browser", [<strong key={0} />])}</p>

			<h2 id="allow">{t("docs-browser.allow_the_device")}</h2>
			<p>{rich("docs-browser.dashhub_only_lets_in_the_devices", [<strong key={0} />])}</p>
			<ul>
				<li>{rich("docs-browser.choose_allow_view_or_allow_control", [<strong key={0} />, <strong key={1} />])}</li>
				<li>{rich("docs-browser.missed_it_in_settings_devices_the", [<strong key={0} />, <strong key={1} />, <strong key={2} />])}</li>
			</ul>
			<p>{t("docs-browser.the_device_checks_again_every_few")}</p>
			<p>{t("docs-browser.dashhub_recognizes_devices_by_their_ip")}</p>

			<h2 id="control">{t("docs-browser.view_or_control")}</h2>
			<ul>
				<li>{rich("docs-browser.view_shows_your_pages_but_taps", [<strong key={0} />])}</li>
				<li>{rich("docs-browser.control_lets_the_device_do_everything", [<strong key={0} />])}</li>
			</ul>
			<p>{rich("docs-browser.to_change_it_later_choose_settings", [<strong key={0} />, <strong key={1} />, <strong key={2} />])}</p>

			<h2 id="fullscreen">{t("docs-browser.full_screen_and_staying_on")}</h2>
			<ul>
				<li>{rich("docs-browser.the_full_screen_button_in_the", [<strong key={0} />])}</li>
				<li>{rich("docs-browser.on_an_iphone_or_ipad_in", [<strong key={0} />])}</li>
				<li>{rich("docs-browser.on_android_in_chrome_open_the", [<strong key={0} />])}</li>
			</ul>
			<p>{rich("docs-browser.a_browser_cant_keep_the_screen", [<strong key={0} />, <strong key={1} />, <strong key={2} />, <strong key={3} />, <strong key={4} />])}.</p>
			<p>{rich("docs-browser.on_an_android_phone_or_tablet", [<Link key={0} to="/docs/android" />])}</p>

			<h2 id="echo">{t("docs-browser.amazon_echo_show")}</h2>
			<p>{t("docs-browser.open_the_address_in_the_silk")}</p>

			<h2 id="monitor">{t("docs-browser.a_second_monitor_on_the_same")}</h2>
			<p>{rich("docs-browser.open_http_localhost_followed_by_dashhubs", [<strong key={0} />, <strong key={1} />, <strong key={2} />])}</p>

			<h2 id="handheld">{t("docs-browser.steam_deck_and_other_handheld_pcs")}</h2>
			<p>{t("docs-browser.on_a_steam_deck_or_another")}</p>
			<ol>
				<li>{rich("docs-browser.in_desktop_mode_install_google_chrome", [<strong key={0} />, <strong key={1} />])}</li>
				<li>{rich("docs-browser.open_the_chrome_shortcuts_properties_at", [<strong key={0} />, <strong key={1} />, <code key={2} />])}</li>
				<li>{t("docs-browser.go_back_to_game_mode_and")}</li>
			</ol>
			<p>{rich("docs-browser.if_the_deck_doesnt_fill_the", [<code key={0} />])}.</p>
			<ul>
				<li>{t("docs-browser.steam_deck_lcd_and_oled_1280")}</li>
				<li>{t("docs-browser.asus_rog_ally_and_ally_x")}</li>
				<li>{t("docs-browser.lenovo_legion_go_s_1920_1200")}</li>
				<li>{t("docs-browser.lenovo_legion_go_2560_1600")}</li>
			</ul>
			<p>{t("docs-browser.on_another_device_use_the_resolution")}</p>

			<h2 id="troubleshoot">{t("docs-browser.troubleshooting")}</h2>
			<ul>
				<li>{rich("docs-browser.the_page_doesnt_load_check_that", [<strong key={0} />, <Link key={1} to="/docs/connect#direct" />])}</li>
				<li>{rich("docs-browser.the_device_says_it_doesnt_have", [<strong key={0} />, <strong key={1} />, <strong key={2} />])}</li>
				<li>{rich("docs-browser.the_deck_says_pc_not_reachable", [<strong key={0} />])}</li>
				<li>{rich("docs-browser.the_deck_doesnt_fill_the_screen", [<strong key={0} />, <a key={1} href="#handheld" />])}.</li>
				<li>{rich("docs-browser.it_doesnt_work_away_from_home", [<strong key={0} />])}</li>
			</ul>
		</DocPage>
	);
}
