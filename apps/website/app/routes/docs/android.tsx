import { env } from "../../../server/env";
import { DocCodeBlock } from "../../components/docs/DocCodeBlock";
import { DocPage } from "../../components/docs/DocPage";
import { article, crumbs, howTo, seo } from "../../seo";
import type { Route } from "./+types/android";
import { lang, rich, t } from "../../i18n";
import { Link } from "../../link";

const PATH = "/docs/android";
const TITLE = "docs-android.control_your_pc_from_an_android";
const SEO_TITLE = "docs-android.android_app_to_control_your_pc";
const DESCRIPTION = "docs-android.the_free_dashhub_companion_turns_an";
const CONTENTS: [string, string][] = [
	["install", "docs-android.get_the_app"],
	["pair", "docs-android.pair_over_wi_fi"],
	["bluetooth", "docs-android.bt_title"],
	["usb", "docs-android.connect_with_a_usb_cable"],
	["android-23-to-44", "docs-android.android_2_3_to_4_4"],
	["dedicated", "docs-android.set_up_a_dedicated_screen"],
	["manage", "docs-android.manage_the_screen_from_your_pc"],
	["troubleshoot", "docs-android.troubleshooting"],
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
			howTo(t("docs-android.pair_an_android_phone_or_tablet"), [
				{ name: t("docs-android.install_the_app"), text: t("docs-android.download_the_apk_from_the_dashhub") },
				{ name: t("docs-android.show_a_pairing_code_on_the"), text: t("docs-android.in_dashhub_open_settings_companion_apps") },
				{ name: t("docs-android.scan_the_code"), text: t("docs-android.in_the_app_tap_scan_the") },
				{ name: t("docs-android.choose_what_the_screen_can_do"), text: t("docs-android.back_on_the_pc_choose_view") },
			]),
			crumbs(origin, [
				["DashHub", "/"],
				[t("common.docs"), "/docs"],
				[t("docs-android.android_companion"), PATH],
			]),
		],
	});
}

export default function AndroidGuide() {
	return (
		<DocPage
			crumb={t("docs-android.android_companion")}
			title={TITLE}
			lede={DESCRIPTION}
			toc={CONTENTS}
			actions={
				<Link className="button primary" to="/download#android-companion">
					{t("docs-android.android_download")}
				</Link>
			}>
			<h2 id="install">{t("docs-android.get_the_app")}</h2>
			<p>{rich("docs-android.you_need_a_phone_or_tablet", [<a key={0} href="#android-23-to-44" />])}.</p>
			<p>{rich("docs-android.on_android_5_update_android_system", [<strong key={0} />])}</p>
			<p>
				{rich("docs-android.download_the_apk_from_android_companion", [
					<Link key={0} to="/download#android-companion" />,
					<a key={1} href="#usb" />,
					<Link key={2} to="/docs/browser" />,
				])}
				.
			</p>

			<h2 id="pair">{t("docs-android.pair_over_wi_fi")}</h2>
			<p>{rich("docs-android.put_the_phone_and_the_pc", [<Link key={0} to="/docs/connect#direct" />])}</p>
			<ol>
				<li>{rich("docs-android.on_the_pc_open_settings_companion", [<strong key={0} />, <strong key={1} />, <strong key={2} />])}</li>
				<li>{rich("docs-android.say_whether_the_app_is_already", [<strong key={0} />, <strong key={1} />])}.</li>
				<li>{rich("docs-android.in_the_app_tap_scan_the_2", [<strong key={0} />, <strong key={1} />, <strong key={2} />])}</li>
				<li>{rich("docs-android.back_on_the_pc_choose_what", [<strong key={0} />, <strong key={1} />])}</li>
			</ol>

			<h2 id="bluetooth">{t("docs-android.bt_title")}</h2>
			<p>{rich("docs-android.bt_text", [<Link key={0} to="/docs/connect#bluetooth" />])}</p>
			<p>{rich("docs-android.bt_switch", [<strong key={0} />, <strong key={1} />])}</p>

			<h2 id="usb">{t("docs-android.connect_with_a_usb_cable")}</h2>
			<p>{t("docs-android.usb_intro")}</p>
			<p>{rich("docs-android.usb_words", [<strong key={0} />, <strong key={1} />])}</p>

			<h3 id="usb-pc">{t("docs-android.usb_step_pc")}</h3>
			<p>{rich("docs-android.usb_open_guide", [<strong key={0} />, <strong key={1} />])}</p>
			<p>{rich("docs-android.usb_tool_windows", [<strong key={0} />])}</p>
			<DocCodeBlock>winget install -e --id Google.PlatformTools</DocCodeBlock>
			<p>{rich("docs-android.usb_tool_mac", [<a key={0} href="https://brew.sh" target="_blank" rel="noopener" />])}</p>
			<DocCodeBlock>brew install --cask android-platform-tools</DocCodeBlock>
			<p>{rich("docs-android.usb_tool_linux", [<a key={0} href="https://developer.android.com/tools/releases/platform-tools" target="_blank" rel="noopener" />])}</p>

			<h3 id="usb-debugging">{t("docs-android.usb_step_debugging")}</h3>
			<p>{t("docs-android.usb_debugging_why")}</p>
			<ol>
				<li>{rich("docs-android.usb_build_number", [<strong key={0} />, <strong key={1} />, <strong key={2} />])}</li>
				<li>{t("docs-android.usb_seven_taps")}</li>
				<li>{rich("docs-android.usb_developer_options", [<strong key={0} />, <strong key={1} />, <strong key={2} />])}</li>
				<li>{rich("docs-android.usb_turn_on", [<strong key={0} />, <strong key={1} />])}</li>
			</ol>
			<p>{rich("docs-android.usb_guides", [<a key={0} href={`https://developer.android.com/studio/debug/dev-options?hl=${lang()}`} target="_blank" rel="noopener" />])}</p>

			<h3 id="usb-first">{t("docs-android.usb_step_first")}</h3>
			<ol>
				<li>{t("docs-android.usb_unlock_plug")}</li>
				<li>{rich("docs-android.usb_allow", [<strong key={0} />, <strong key={1} />])}</li>
				<li>{t("docs-android.usb_appears")}</li>
			</ol>

			<h3 id="usb-open">{t("docs-android.usb_step_open")}</h3>
			<ol>
				<li>{rich("docs-android.usb_install", [<strong key={0} />])}</li>
				<li>{rich("docs-android.usb_launch", [<strong key={0} />])}</li>
				<li>{t("docs-android.usb_confirm")}</li>
			</ol>

			<h3 id="usb-again">{t("docs-android.usb_step_again")}</h3>
			<p>{rich("docs-android.usb_again", [<strong key={0} />, <strong key={1} />, <strong key={2} />, <strong key={3} />])}</p>
			<p>{t("docs-android.usb_turn_off")}</p>

			<h3 id="usb-wireless">{t("docs-android.usb_step_wireless")}</h3>
			<p>{rich("docs-android.usb_wireless", [<a key={0} href="#pair" />])}</p>
			<ol>
				<li>{rich("docs-android.usb_wireless_phone", [<strong key={0} />, <strong key={1} />])}</li>
				<li>{rich("docs-android.usb_wireless_pair", [<strong key={0} />, <strong key={1} />])}</li>
				<li>{rich("docs-android.usb_wireless_connect", [<strong key={0} />, <strong key={1} />])}</li>
			</ol>

			<h2 id="android-23-to-44">{t("docs-android.android_2_3_to_4_4")}</h2>
			<p>{t("docs-android.the_companion_app_doesnt_install_on")}</p>
			<ol>
				<li>{rich("docs-android.on_the_pc_open_settings_companion_3", [<strong key={0} />, <strong key={1} />])}</li>
				<li>{t("docs-android.on_the_phone_or_tablet_open")}</li>
				<li>{rich("docs-android.on_the_pc_allow_the_device", [<strong key={0} />])}</li>
				<li>{rich("docs-android.on_the_device_tap_download_the", [<strong key={0} />, <strong key={1} />])}</li>
				<li>{rich("docs-android.go_back_to_the_page_in", [<strong key={0} />])}</li>
			</ol>
			<p>{t("docs-android.your_pc_draws_the_pages_for")}</p>
			<p>{rich("docs-android.old_hotspot", [<Link key={0} to="/docs/connect#old-hotspot" />])}</p>

			<h2 id="dedicated">{t("docs-android.set_up_a_dedicated_screen")}</h2>
			<p>{rich("docs-android.once_paired_the_app_opens_straight", [<strong key={0} />, <strong key={1} />, <strong key={2} />])}.</p>
			<p>{t("docs-android.a_dedicated_device_can_also_use")}</p>

			<h2 id="manage">{t("docs-android.manage_the_screen_from_your_pc")}</h2>
			<p>{rich("docs-android.pick_the_device_in_companion_apps", [<strong key={0} />])}</p>
			<ul>
				<li>{t("docs-android.brightness_only_applies_to_the_dashboard")}</li>
				<li>{t("docs-android.oled_protection_is_on_by_default")}</li>
				<li>{t("docs-android.battery_protection_keeps_the_screen_on")}</li>
			</ul>
			<p>{rich("docs-android.to_disconnect_a_device_for_good", [<strong key={0} />])}</p>

			<h2 id="troubleshoot">{t("docs-android.troubleshooting")}</h2>
			<ul>
				<li>{rich("docs-android.the_code_will_not_scan_paste", [<strong key={0} />])}</li>
				<li>{rich("docs-android.the_dashboard_will_not_connect_check", [<strong key={0} />, <Link key={1} to="/docs/connect#direct" />])}</li>
				<li>{rich("docs-android.bt_no_answer", [<strong key={0} />, <Link key={1} to="/docs/connect#bluetooth-fix" />])}</li>
				<li>{rich("docs-android.the_buttons_do_nothing_when_tapped", [<strong key={0} />, <strong key={1} />, <strong key={2} />])}.</li>
				<li>
					{rich("docs-android.usb_not_seen", [<strong key={0} />, <a key={1} href="https://developer.android.com/studio/run/oem-usb" target="_blank" rel="noopener" />])}
				</li>
				<li>{rich("docs-android.usb_no_prompt", [<strong key={0} />, <strong key={1} />])}</li>
			</ul>
		</DocPage>
	);
}
