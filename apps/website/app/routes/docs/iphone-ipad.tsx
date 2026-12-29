import { env } from "../../../server/env";
import { AppleModels } from "../../components/docs/AppleModels";
import { DocPage } from "../../components/docs/DocPage";
import { article, crumbs, howTo, seo } from "../../seo";
import type { Route } from "./+types/iphone-ipad";
import { demoUrl, rich, t } from "../../i18n";
import { Link } from "../../link";

const PATH = "/docs/iphone-ipad";
const TITLE = "docs-iphone-ipad.title";
const SEO_TITLE = "docs-iphone-ipad.seo_title";
const DESCRIPTION = "docs-iphone-ipad.description";

const CONTENTS: [string, string][] = [
	["connect", "docs-iphone-ipad.connect"],
	["direct", "docs-iphone-ipad.direct"],
	["home-screen", "docs-iphone-ipad.home_screen"],
	["awake", "docs-iphone-ipad.awake"],
	["models", "docs-iphone-ipad.models"],
	["troubleshoot", "docs-iphone-ipad.troubleshooting"],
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
			howTo(t(TITLE), [
				{ name: t("docs-iphone-ipad.find_code"), text: t("docs-iphone-ipad.how_address") },
				{ name: t("docs-iphone-ipad.scan_code"), text: t("docs-iphone-ipad.how_scan") },
				{ name: t("docs-iphone-ipad.allow"), text: t("docs-iphone-ipad.how_allow") },
				{ name: t("docs-iphone-ipad.home_screen"), text: t("docs-iphone-ipad.how_home") },
			]),
			crumbs(origin, [
				["DashHub", "/"],
				[t("common.docs"), "/docs"],
				[t("docs.popular_ipad"), PATH],
			]),
		],
	});
}

export default function IphoneIpadGuide() {
	return (
		<DocPage
			crumb={t("docs.popular_ipad")}
			title={TITLE}
			lede={DESCRIPTION}
			toc={CONTENTS}
			actions={
				<>
					<Link className="button primary" to="/download">
						{t("common.download_dashhub")}
					</Link>
					<a className="button" href={demoUrl()}>
						{t("docs-iphone-ipad.try")}
					</a>
				</>
			}>
			<h2 id="connect">{t("docs-iphone-ipad.connect")}</h2>
			<p>{t("docs-iphone-ipad.before")}</p>
			<ol>
				<li>{rich("docs-iphone-ipad.step_address", [<strong key={0} />, <strong key={1} />, <strong key={2} />])}</li>
				<li>{rich("docs-iphone-ipad.step_scan", [<strong key={0} />])}</li>
				<li>{rich("docs-iphone-ipad.step_allow", [<strong key={0} />, <strong key={1} />])}</li>
				<li>{t("docs-iphone-ipad.step_done")}</li>
			</ol>
			<p>{rich("docs-iphone-ipad.first_setup", [<strong key={0} />])}</p>

			<h2 id="direct">{t("docs-iphone-ipad.direct")}</h2>
			<p>{t("docs-iphone-ipad.direct_why")}</p>
			<ul>
				<li>{rich("docs-iphone-ipad.direct_pc", [<Link key={0} to="/docs/connect#pc-hotspot" />])}</li>
				<li>{rich("docs-iphone-ipad.direct_phone", [<Link key={0} to="/docs/connect#phone-hotspot" />])}</li>
			</ul>
			<p>{t("docs-iphone-ipad.direct_no_bt")}</p>

			<h2 id="home-screen">{t("docs-iphone-ipad.home_screen")}</h2>
			<p>{rich("docs-iphone-ipad.home_screen_text", [<strong key={0} />, <strong key={1} />])}</p>

			<h2 id="awake">{t("docs-iphone-ipad.awake")}</h2>
			<p>{rich("docs-iphone-ipad.awake_lock", [<strong key={0} />, <strong key={1} />])}</p>
			<p>{rich("docs-iphone-ipad.awake_dim", [<strong key={0} />, <strong key={1} />])}</p>

			<h2 id="models">{t("docs-iphone-ipad.models")}</h2>
			<p>{t("docs-iphone-ipad.models_intro")}</p>
			<AppleModels />
			<p>{rich("docs-iphone-ipad.models_newer", [<strong key={0} />])}</p>
			<p>{t("docs-iphone-ipad.models_old")}</p>

			<h2 id="troubleshoot">{t("docs-iphone-ipad.troubleshooting")}</h2>
			<ul>
				<li>{rich("docs-iphone-ipad.no_load", [<strong key={0} />, <strong key={1} />, <a key={2} href="#direct" />])}</li>
				<li>{rich("docs-iphone-ipad.asks_again", [<strong key={0} />, <strong key={1} />, <strong key={2} />])}</li>
				<li>{rich("docs-iphone-ipad.no_taps", [<strong key={0} />, <strong key={1} />])}</li>
				<li>{rich("docs-iphone-ipad.cable", [<strong key={0} />])}</li>
			</ul>
			<p>{rich("docs-iphone-ipad.other", [<Link key={0} to="/docs/browser" />])}</p>
		</DocPage>
	);
}
