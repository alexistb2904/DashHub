import { env } from "../../../server/env";
import { listShares } from "../../../server/shares/share-store";
import { type Kind, SORTS, type Sort, ratingText, readSort } from "../../../server/shares/shares";
import { CatalogHero, EmptyShelf } from "../../components/store/Catalog";
import { Icon } from "../../components/ui/Icon";
import { LiveWidget, ThemeThumb } from "../../components/store/SharePreview";
import { count, crumbs, itemList, seo } from "../../seo";
import type { Route } from "./+types/catalog";
import { bare, rich, t } from "../../i18n";
import { Form, Link } from "../../link";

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
					<div className="toolbar">
						<div>
							<h2 id="all-title">
								{d.q
									? t(d.kind === "theme" ? "store.themes_matching" : "store.widgets_matching", d.q)
									: t(d.kind === "theme" ? "store.every_theme" : "store.every_widget")}
							</h2>
							<p className="count">{t(d.rows.length === 1 ? "store.one_listing" : "store.n_listings", d.rows.length)}</p>
						</div>
						<div className="chips">
							<Form method="get" role="search" className="pack-search">
								{d.sort !== "popular" && <input type="hidden" name="sort" value={d.sort} />}
								<label className="sr" htmlFor="sq">
									{t(`common.search_${d.kind}s`)}
								</label>
								<input id="sq" type="search" name="q" defaultValue={d.q} placeholder={t(`common.search_${d.kind}s`)} />
							</Form>
							<nav className="segmented" aria-label={t("store.sort_by")}>
								{(Object.entries(SORTS) as [Sort, string][]).map(([s, label]) => (
									<Link
										key={s}
										to={`?${new URLSearchParams({ ...(d.q ? { q: d.q } : {}), ...(s === "popular" ? {} : { sort: s }) })}`}
										aria-current={d.sort === s}
										preventScrollReset>
										{t(label)}
									</Link>
								))}
							</nav>
						</div>
					</div>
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
											<span title={t(s.downloads === 1 ? "store.one_download" : "store.n_downloads", s.downloads)}>
												<Icon name="download" size={15} />
												<span aria-hidden="true">{count(s.downloads)}</span>
												<span className="sr">{t(s.downloads === 1 ? "store.one_download" : "store.n_downloads", s.downloads)}</span>
											</span>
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
