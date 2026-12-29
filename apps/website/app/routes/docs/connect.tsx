import type { ReactNode } from "react";
import { env } from "../../../server/env";
import { DocPage } from "../../components/docs/DocPage";
import { Icon } from "../../components/ui/Icon";
import { PathBetween, WayPicker } from "../../components/docs/WayPicker";
import { article, crumbs, howTo, seo } from "../../seo";
import connectCss from "../../styles/connect.css?url";
import type { Route } from "./+types/connect";
import { rich, t } from "../../i18n";
import { Link } from "../../link";

const PATH = "/docs/connect";
const TITLE = "docs.connect_a_device";
const SEO_TITLE = "docs-connect.seo_title";
const DESCRIPTION = "docs-connect.description";
const CONTENTS: [string, string][] = [
	["choose", "docs-connect.choose"],
	["app", "docs-connect.way_app"],
	["browser", "docs-connect.way_browser"],
	["direct", "docs-connect.way_direct"],
	["bluetooth", "docs-connect.way_bluetooth"],
	["usb", "docs-connect.way_usb"],
	["old", "docs-connect.way_old"],
	["again", "docs-connect.again"],
	["codes", "docs-connect.codes"],
	["troubleshoot", "docs-connect.trouble"],
	["technical", "docs-connect.tech"],
];
const TECH = ["shared", "windows", "mac", "linux", "phone", "port", "bluetooth"];

export const loader = () => ({ origin: env.publicUrl });

export const links: Route.LinksFunction = () => [{ rel: "stylesheet", href: connectCss }];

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
			howTo(t(TITLE), [
				{ name: t("docs-connect.how_open"), text: t("docs-connect.how_open_text") },
				{ name: t("docs-connect.how_scan"), text: t("docs-connect.how_scan_text") },
				{ name: t("docs-connect.how_allow"), text: t("docs-connect.how_allow_text") },
			]),
			crumbs(origin, [
				["DashHub", "/"],
				[t("common.docs"), "/docs"],
				[t(TITLE), PATH],
			]),
		],
	});
}

const b = (n: number) => Array.from({ length: n }, (_, i) => <strong key={i} />);
const Steps = ({ children }: { children: ReactNode }) => <ol className="way-steps">{children}</ol>;
const Worked = ({ children }: { children: ReactNode }) => (
	<p className="way-worked">
		<Icon name="check" size={20} />
		<span>{children}</span>
	</p>
);

export default function ConnectGuide() {
	return (
		<DocPage
			crumb={t(TITLE)}
			title={TITLE}
			lede={DESCRIPTION}
			toc={CONTENTS}
			actions={
				<>
					<Link className="button primary" to="/download">
						{t("common.download_dashhub")}
					</Link>
					<Link className="button" to="/download#android-companion">
						{t("docs-connect.android_app")}
					</Link>
				</>
			}>
			<h2 id="choose">{t("docs-connect.choose")}</h2>
			<WayPicker />

			<h2 id="app">{t("docs-connect.way_app")}</h2>
			<p>{t("docs-connect.app_intro")}</p>
			<Steps>
				<li>{rich("docs-connect.app_1", b(2))}</li>
				<li>{rich("docs-connect.app_2", b(2))}</li>
				<li>{rich("docs-connect.app_3", b(3))}</li>
				<li>{rich("docs-connect.app_4", b(2))}</li>
			</Steps>
			<Worked>{t("docs-connect.app_worked")}</Worked>
			<p>{rich("docs-connect.app_more", [<Link key={0} to="/docs/android" />])}</p>

			<h2 id="browser">{t("docs-connect.way_browser")}</h2>
			<p>{t("docs-connect.browser_intro")}</p>
			<Steps>
				<li>{rich("docs-connect.browser_1", b(2))}</li>
				<li>{t("docs-connect.browser_2")}</li>
				<li>{rich("docs-connect.browser_3", b(1))}</li>
			</Steps>
			<Worked>{t("docs-connect.browser_worked")}</Worked>
			<p>{rich("docs-connect.browser_more", [<Link key={0} to="/docs/iphone-ipad" />, <Link key={1} to="/docs/browser" />])}</p>

			<h2 id="direct">{t("docs-connect.way_direct")}</h2>
			<p>{t("docs-connect.direct_intro")}</p>
			<p>{rich("docs-connect.direct_open", b(2))}</p>

			<h3 id="pc-hotspot">{t("docs-connect.way_pc_hotspot")}</h3>
			<PathBetween by="pc" />
			<p>{t("docs-connect.pc_intro")}</p>
			<Steps>
				<li>{rich("docs-connect.pc_1", b(2))}</li>
				<li>{t("docs-connect.pc_2")}</li>
				<li>{rich("docs-connect.pc_3", b(1))}</li>
				<li>{rich("docs-connect.pc_4", b(1))}</li>
			</Steps>
			<Worked>{rich("docs-connect.pc_worked", b(1))}</Worked>
			<p>{t("docs-connect.good_to_know")}</p>
			<ul>
				<li>{rich("docs-connect.pc_windows", b(1))}</li>
				<li>{t("docs-connect.pc_mac")}</li>
				<li>{t("docs-connect.pc_rules")}</li>
				<li>{t("docs-connect.pc_slow")}</li>
			</ul>

			<h3 id="phone-hotspot">{t("docs-connect.way_phone_hotspot")}</h3>
			<PathBetween by="phone" />
			<p>{t("docs-connect.phone_intro")}</p>
			<Steps>
				<li>{rich("docs-connect.phone_1", b(2))}</li>
				<li>{t("docs-connect.phone_2")}</li>
				<li>{rich("docs-connect.phone_3", b(1))}</li>
				<li>{rich("docs-connect.phone_4", b(1))}</li>
			</Steps>
			<Worked>{t("docs-connect.phone_worked")}</Worked>

			<h3 id="bluetooth">{t("docs-connect.way_bluetooth")}</h3>
			<PathBetween by="bluetooth" />
			<p>{t("docs-connect.bt_intro")}</p>
			<p>{t("docs-connect.bt_limits")}</p>
			<Steps>
				<li>{rich("docs-connect.bt_1", b(2))}</li>
				<li>{rich("docs-connect.bt_2", b(1))}</li>
				<li>{rich("docs-connect.bt_3", b(1))}</li>
			</Steps>
			<Worked>{rich("docs-connect.bt_worked", b(1))}</Worked>
			<p>{t("docs-connect.bt_nothing")}</p>
			<p>{t("docs-connect.bt_known")}</p>
			<section className="way-fix" aria-labelledby="bluetooth-fix">
				<h4 id="bluetooth-fix">{t("docs-connect.fix_title")}</h4>
				<p>{t("docs-connect.fix_why")}</p>
				<ol>
					<li>{rich("docs-connect.fix_1", b(1))}</li>
					<li>{rich("docs-connect.fix_2", b(1))}</li>
					<li>{t("docs-connect.fix_3")}</li>
				</ol>
				<p>{t("docs-connect.fix_else")}</p>
			</section>

			<h2 id="usb">{t("docs-connect.way_usb")}</h2>
			<PathBetween by="usb" />
			<p>{t("docs-connect.usb_intro")}</p>
			<Steps>
				<li>{rich("docs-connect.usb_1", b(2))}</li>
				<li>{t("docs-connect.usb_2")}</li>
				<li>{rich("docs-connect.usb_3", b(1))}</li>
			</Steps>
			<Worked>{t("docs-connect.usb_worked")}</Worked>
			<p>{rich("docs-connect.usb_more", [<Link key={0} to="/docs/android#usb" />])}</p>

			<h2 id="old">{t("docs-connect.way_old")}</h2>
			<p>{t("docs-connect.old_intro")}</p>
			<Steps>
				<li>{rich("docs-connect.old_1", b(3))}</li>
				<li>{rich("docs-connect.old_2", b(1))}</li>
				<li>{rich("docs-connect.old_3", b(2))}</li>
			</Steps>
			<Worked>{t("docs-connect.old_worked")}</Worked>
			<p>{rich("docs-connect.old_more", [<Link key={0} to="/docs/android#android-23-to-44" />])}</p>
			<h3 id="old-hotspot">{t("docs-connect.old_shared")}</h3>
			<p>{rich("docs-connect.old_hotspot", [<a key={0} href="#pc-hotspot" />, <strong key={1} />, <code key={2} />])}</p>
			<p>{t("docs-connect.old_limits")}</p>

			<h2 id="again">{t("docs-connect.again")}</h2>
			<p>{t("docs-connect.again_app")}</p>
			<p>{rich("docs-connect.again_switch", b(2))}</p>
			<p>{t("docs-connect.again_browser")}</p>
			<p>{rich("docs-connect.again_usb", b(2))}</p>

			<h2 id="codes">{t("docs-connect.codes")}</h2>
			<ul>
				<li>{rich("docs-connect.codes_app", b(1))}</li>
				<li>{rich("docs-connect.codes_browser", b(1))}</li>
			</ul>

			<h2 id="troubleshoot">{t("docs-connect.trouble")}</h2>
			<ul>
				<li>{rich("docs-connect.trouble_page", [<strong key={0} />, <a key={1} href="#direct" />])}</li>
				<li>{rich("docs-connect.trouble_firewall", [<strong key={0} />, <Link key={1} to="/docs/faq#blank" />])}</li>
				<li>{rich("docs-connect.trouble_refused", [<strong key={0} />, <strong key={1} />, <strong key={2} />])}</li>
				<li>{rich("docs-connect.trouble_bluetooth", [<strong key={0} />, <a key={1} href="#bluetooth-fix" />])}</li>
				<li>{rich("docs-connect.trouble_server", b(3))}</li>
			</ul>

			<h2 id="technical">{t("docs-connect.tech")}</h2>
			<dl className="way-tech">
				{TECH.map((id) => (
					<div key={id}>
						<dt>{t(`docs-connect.tech_${id}`)}</dt>
						<dd>{t(`docs-connect.tech_${id}_text`)}</dd>
					</div>
				))}
			</dl>
		</DocPage>
	);
}
