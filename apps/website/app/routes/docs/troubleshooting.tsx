import { useEffect, useState } from "react";
import { env } from "../../../server/env";
import { AskUs } from "../../components/site/AskUs";
import { Anchor } from "../../components/ui/Anchor";
import { Icon } from "../../components/ui/Icon";
import { Rich } from "../../components/ui/Rich";
import { FIXES, PLACES, type Place } from "../../content/fixes";
import { rich, t } from "../../i18n";
import { Link } from "../../link";
import { article, crumbs, seo } from "../../seo";
import type { Route } from "./+types/troubleshooting";

const PATH = "/docs/troubleshooting";
const TITLE = "docs-troubleshooting.seo_title";
const DESCRIPTION = "docs.troubleshooting_text";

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
				[t("common.fix_a_problem"), PATH],
			]),
		],
	});
}

function Steps({ steps }: { steps: string[] }) {
	if (steps.length === 1)
		return (
			<p>
				<Rich text={steps[0]} />
			</p>
		);
	return (
		<ol>
			{steps.map((step) => (
				<li key={step}>
					<Rich text={step} />
				</li>
			))}
		</ol>
	);
}

export default function Troubleshooting() {
	const [place, setPlace] = useState<Place>();
	const groups = FIXES.map((g) => ({ ...g, fixes: g.fixes.filter((fix) => !place || fix.on?.includes(place)) })).filter((g) => g.fixes.length);

	useEffect(() => {
		const show = () => {
			const target = document.getElementById(location.hash.slice(1));
			if (!(target instanceof HTMLDetailsElement)) return;
			target.open = true;
			target.scrollIntoView();
		};
		show();
		addEventListener("hashchange", show);
		return () => removeEventListener("hashchange", show);
	}, []);

	return (
		<main id="main" className="page fixes">
			<h1>{t("docs-troubleshooting.title")}</h1>
			<p className="lede">{t("docs-troubleshooting.description")}</p>

			<fieldset className="fixes-places">
				<legend>{t("docs-troubleshooting.screen")}</legend>
				{[undefined, ...PLACES].map((p) => (
					<label key={p?.id ?? "any"} className="chip">
						<input type="radio" name="place" checked={place === p?.id} onChange={() => setPlace(p?.id)} />
						{p && <Icon name={p.icon} size={18} />}
						{t(p?.label ?? "docs-troubleshooting.any")}
					</label>
				))}
			</fieldset>

			{groups.map((g) => (
				<section key={g.id} aria-labelledby={g.id}>
					<h2 id={g.id}>{t(g.title)}</h2>
					<div className="fixes-list">
						{g.fixes.map((fix) => (
							<details key={fix.id} id={fix.id}>
								<summary>
									<strong>{t(fix.q)}</strong>
									<Icon name="chevron" size={20} />
								</summary>
								<div>
									<Steps steps={fix.steps} />
									<p className="fixes-more">
										{fix.guide && <Link to={fix.guide[0]}>{t("docs-troubleshooting.more", t(fix.guide[1]))}</Link>}
										<Anchor id={fix.id} />
									</p>
								</div>
							</details>
						))}
					</div>
				</section>
			))}

			<p className="fixes-code">
				{rich("docs-troubleshooting.code_text", [
					<Link key={0} to="/developers/development/running-from-source" />,
					<Link key={1} to="/developers/extensions/debugging" />,
				])}
			</p>
			<AskUs />
		</main>
	);
}
