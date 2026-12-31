import { limited } from "../../../server/cache";
import { env } from "../../../server/env";
import { searchSite, startingPoints } from "../../../server/search";
import { AskUs } from "../../components/site/AskUs";
import { GROUPS, HitIcon, SiteSearch } from "../../components/site/SiteSearch";
import { t } from "../../i18n";
import { Link } from "../../link";
import { seo } from "../../seo";
import { useNoResults } from "../../track";
import type { Route } from "./+types/search";

export async function loader({ request }: Route.LoaderArgs) {
	const { searchParams } = new URL(request.url);
	const q = searchParams.get("q")?.trim().slice(0, 80) ?? "";
	const within = searchParams.get("in") === "developers" ? ("developers" as const) : undefined;
	if (q && limited(request, "site", 120)) throw new Response("Too many searches. Try again in a minute.", { status: 429, headers: { "retry-after": "60" } });
	const { used, results } = q ? await searchSite(q, within) : { used: "", results: [] };
	return { q, within, used, results, start: results.length ? [] : await startingPoints(), origin: env.publicUrl };
}

export const meta = ({ loaderData: d }: Route.MetaArgs) =>
	seo({
		title: d?.q ? t("common.results_for", d.used) : t("common.search_dashhub"),
		description: t("common.search_description"),
		origin: d?.origin ?? "",
		path: "/search",
		noindex: true,
	});

export default function Search({ loaderData: d }: Route.ComponentProps) {
	const found = d.results.length > 0;
	useNoResults(d.within ?? "search", !found && d.q);
	const title = !d.q ? t("common.search_dashhub") : found ? t("common.results_for", d.used) : t("common.nothing_found", d.q);
	return (
		<main id="main" className="page search-page">
			<header className="docs-hero">
				<h1>{title}</h1>
				{d.used !== d.q && found && <p className="lede">{t("common.corrected", d.q, d.used)}</p>}
				<SiteSearch id="q" className="search" key={d.q} q={d.q} within={d.within} placeholder={d.within && "common.search_developer_docs"} />
				{d.within && d.q && (
					<Link className="chip" to={`/search?q=${encodeURIComponent(d.q)}`}>
						{t("common.search_everywhere")}
					</Link>
				)}
				{d.results.length > 1 && (
					<nav className="chips" aria-label={t("common.results")}>
						{d.results.map((g) => (
							<a key={g.id} className="chip" href={`#${g.id}`}>
								{t(GROUPS[g.id].label)} <b>{g.total}</b>
							</a>
						))}
					</nav>
				)}
			</header>
			{d.q && !found && <AskUs />}
			{!found && <h2 className="start-title">{t("common.good_places_to_start")}</h2>}
			{(found ? d.results : d.start).map((g) => (
				<section key={g.id} className="hits" aria-labelledby={g.id}>
					<h2 id={g.id}>{t(GROUPS[g.id].label)}</h2>
					<ul>
						{g.hits.map((hit) => (
							<li key={hit.to}>
								<Link to={hit.to}>
									<span className="docs-glyph">
										<HitIcon group={g.id} hit={hit} size={24} />
									</span>
									<span>
										<strong>{hit.title}</strong>
										<span>{hit.text}</span>
									</span>
								</Link>
							</li>
						))}
					</ul>
				</section>
			))}
			{found && <AskUs />}
		</main>
	);
}
