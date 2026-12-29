import { env } from "../../../server/env";
import { listShares } from "../../../server/shares/share-store";
import { type Kind, SORTS, ratingText, readSort } from "../../../server/shares/shares";
import { CatalogHero, CatalogToolbar, EmptyShelf } from "../../components/store/Catalog";
import { Downloads } from "../../components/store/Downloads";
import { Icon } from "../../components/ui/Icon";
import { LiveWidget, ThemeThumb } from "../../components/store/SharePreview";
import { crumbs, itemList, seo } from "../../seo";
import type { Route } from "./+types/catalog";
import { bare, rich, t } from "../../i18n";
import { Link } from "../../link";

const COPY: Record<Kind, { title: string; heading: string; lede: string; description: string }> = {
	theme: {
		title: "store.dashhub_themes_shared_by_the_community",
		heading: "common.themes",
		lede: "store.colors_fonts_and_corners_for_the",
		description: "store.color_themes_for_dashhub_palettes_fonts",
	},
	widget: {
		title: "store.dashhub_widgets_shared_by_the_community",
		heading: "common.widgets",
		lede: "store.single_widgets_other_people_built_with",
		description: "store.ready_made_dashhub_widgets_buttons_displays",
	},
};

export async function loader({ request }: Route.LoaderArgs) {
	const url = new URL(request.url);
	const kind: Kind = bare(url.pathname).startsWith("/widgets") ? "widget" : "theme";
	const q = url.searchParams.get("q")?.trim().slice(0, 80) ?? "";
	const sort = readSort(url.searchParams.get("sort"));
	return { kind, rows: await listShares(kind, q, sort), q, sort, origin: env.publicUrl };
}

export function meta({ loaderData: d }: Route.MetaArgs) {
	if (!d) return [];
	const c = COPY[d.kind];
	const path = d.kind === "theme" ? "/themes" : "/widgets";
	return seo({
		title: c.title,
		description: c.description,
		origin: d.origin,
		path,
		noindex: !!d.q,
		jsonLd: [
			{
				"@context": "https://schema.org",
				"@type": "CollectionPage",
				name: c.title,
				url: `${d.origin}${path}`,
				mainEntity: itemList(
					d.origin,
					d.rows.map((s) => [s.title, `${path}/${s.slug}`])
				),
			},
			crumbs(d.origin, [
				["DashHub", "/"],
				[t(c.heading), path],
			]),
		],
	});
}

export default function Shares({ loaderData: d }: Route.ComponentProps) {
	const c = COPY[d.kind];
	const path = d.kind === "theme" ? "/themes" : "/widgets";
	return (
		<main id="main" className="page">
			<CatalogHero
				kind={d.kind}
				title={c.heading}
				lede={c.lede}
				guide={rich(d.kind === "theme" ? "store.new_here_read_the_theme_guide" : "store.new_here_read_the_widget_guide", [<Link key={0} to={`/docs/${d.kind}s`} />])}
			/>

			<section className="shelf" aria-labelledby={d.rows.length > 0 || d.q ? "all-title" : undefined}>
				{(d.rows.length > 0 || d.q) && (
					<CatalogToolbar
						title={
							d.q
								? t(d.kind === "theme" ? "store.themes_matching" : "store.widgets_matching", d.q)
								: t(d.kind === "theme" ? "store.every_theme" : "store.every_widget")
						}
						count={d.rows.length}
						search={t(`common.search_${d.kind}s`)}
						q={d.q}
						sort={d.sort}
						sorts={SORTS}
					/>
				)}
				{d.rows.length ? (
					<div className="grid shares">
						{d.rows.map((s, i) => (
							<div key={s.id} className="pop" style={{ "--i": Math.min(i, 12) } as React.CSSProperties}>
								<article className="card">
									<div className="cover">
										{d.kind === "theme" ? <ThemeThumb p={s.preview} /> : <LiveWidget p={s.preview} slug={s.slug} image={s.image ?? undefined} still />}
										{s.flags?.html && <span className="badge">{t("store.html")}</span>}
									</div>
									<div className="card-body">
										<h3>
											<Link to={`${path}/${s.slug}`} prefetch="intent">
												{s.title}
											</Link>
										</h3>
										<p>{s.summary}</p>
										<div className="meta">
											<Downloads n={s.downloads} />
											{s.ratings > 0 && s.rating != null && (
												<span title={ratingText(s.rating, s.ratings)}>
													<Icon name="starFill" size={15} />
													<span aria-hidden="true">{s.rating.toFixed(1)}</span>
													<span className="sr">{ratingText(s.rating, s.ratings)}</span>
												</span>
											)}
											{s.flags && s.flags.risky.length > 0 && (
												<span title={t("store.runs_actions_that_reach_outside_dashhub")}>
													<Icon name="alert" size={15} />
													{t("store.runs_actions")}
												</span>
											)}
											<span>{t("store.by", s.author)}</span>
										</div>
									</div>
								</article>
							</div>
						))}
					</div>
				) : (
					<EmptyShelf kind={d.kind} q={d.q} />
				)}
			</section>
		</main>
	);
}
