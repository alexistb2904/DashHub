import { Form, Link } from "react-router";
import { env } from "../../../server/env";
import { listShares } from "../../../server/share-store";
import { type Kind, SORTS, type Sort, ratingText, readSort } from "../../../server/shares";
import { Icon } from "../../components/Icon";
import { LiveWidget, ThemeThumb } from "../../components/SharePreview";
import { count, crumbs, itemList, seo } from "../../seo";
import type { Route } from "./+types/catalog";

const COPY: Record<Kind, { title: string; heading: string; lede: string; description: string }> = {
	theme: {
		title: "DashHub themes shared by the community",
		heading: "Themes",
		lede: "Colors, fonts and corners for the whole dashboard. Copy a theme's code and import it from Settings, Appearance in DashHub, or pick it from the store in the editor.",
		description: "Color themes for DashHub: palettes, fonts and corner styles people made. Copy the code and import it in DashHub.",
	},
	widget: {
		title: "DashHub widgets shared by the community",
		heading: "Widgets",
		lede: "Single widgets other people built, with their colors, text and rules. Copy the code and paste it on a page in the DashHub editor. They go live without a review, so check what one runs before you add it.",
		description: "Ready-made DashHub widgets: buttons, displays and custom HTML tiles. Copy the code and paste it in the DashHub editor.",
	},
};

export async function loader({ request }: Route.LoaderArgs) {
	const url = new URL(request.url);
	const kind: Kind = url.pathname.startsWith("/widgets") ? "widget" : "theme";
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
			{ "@context": "https://schema.org", "@type": "CollectionPage", name: c.title, url: `${d.origin}${path}`, mainEntity: itemList(d.origin, d.rows.map((s) => [s.title, `${path}/${s.slug}`])) },
			crumbs(d.origin, [
				["DashHub", "/"],
				[c.heading, path],
			]),
		],
	});
}

export default function Shares({ loaderData: d }: Route.ComponentProps) {
	const c = COPY[d.kind];
	const path = d.kind === "theme" ? "/themes" : "/widgets";
	const plural = c.heading.toLowerCase();
	return (
		<main id="main" className="page">
			<div className="pack-hero">
				<div>
					<h1>{c.heading}</h1>
					<p className="lede">{c.lede}</p>
					<p className="hint">
						New here? Read the <Link to={`/docs/${d.kind}s`}>{d.kind} guide</Link>.
					</p>
				</div>
				<Link className="button primary" to={`/share?kind=${d.kind}`}>
					<Icon name="upload" />
					Share yours
				</Link>
			</div>

			<section className="shelf" aria-labelledby="all-title">
				<div className="toolbar">
					<div>
						<h2 id="all-title">{d.q ? `${c.heading} matching "${d.q}"` : `Every ${d.kind}`}</h2>
						<p className="count">
							{d.rows.length} {d.rows.length === 1 ? "listing" : "listings"}
						</p>
					</div>
					<div className="chips">
						<Form method="get" role="search" className="pack-search">
							{d.sort !== "popular" && <input type="hidden" name="sort" value={d.sort} />}
							<label className="sr" htmlFor="sq">
								Search {plural}
							</label>
							<input id="sq" type="search" name="q" defaultValue={d.q} placeholder={`Search ${plural}`} />
						</Form>
						<nav className="segmented" aria-label="Sort by">
							{(Object.entries(SORTS) as [Sort, string][]).map(([s, label]) => (
								<Link
									key={s}
									to={`?${new URLSearchParams({ ...(d.q ? { q: d.q } : {}), ...(s === "popular" ? {} : { sort: s }) })}`}
									aria-current={d.sort === s}
									preventScrollReset>
									{label}
								</Link>
							))}
						</nav>
					</div>
				</div>
				{d.rows.length ? (
					<div className="grid shares">
						{d.rows.map((s, i) => (
							<div key={s.id} className="pop" style={{ "--i": Math.min(i, 12) } as React.CSSProperties}>
								<article className="card">
									<div className="cover">
										{d.kind === "theme" ? (
											<ThemeThumb p={s.preview} />
										) : s.image && s.flags?.html ? (
											<img src={s.image} alt="" loading="lazy" decoding="async" referrerPolicy="no-referrer" />
										) : (
											<LiveWidget p={s.preview} slug={s.slug} image={s.image ?? undefined} still />
										)}
										{s.flags?.html && <span className="badge">HTML</span>}
									</div>
									<div className="card-body">
										<h3>
											<Link to={`${path}/${s.slug}`} prefetch="intent">
												{s.title}
											</Link>
										</h3>
										<p>{s.summary}</p>
										<div className="meta">
											<span title={`${s.downloads} downloads`}>
												<Icon name="download" size={15} />
												{count(s.downloads)}
												<span className="sr">downloads</span>
											</span>
											{s.ratings > 0 && s.rating != null && (
												<span title={ratingText(s.rating, s.ratings)}>
													<Icon name="starFill" size={15} />
													<span aria-hidden="true">{s.rating.toFixed(1)}</span>
													<span className="sr">{ratingText(s.rating, s.ratings)}</span>
												</span>
											)}
											{s.flags && s.flags.risky.length > 0 && (
												<span title="Runs actions that reach outside DashHub">
													<Icon name="alert" size={15} />
													Runs actions
												</span>
											)}
											<span>by {s.author}</span>
										</div>
									</div>
								</article>
							</div>
						))}
					</div>
				) : (
					<div className="empty">
						<strong>{d.q ? `No ${d.kind} matches.` : `No ${d.kind} shared yet.`}</strong>
						<span>
							<Link to={`/share?kind=${d.kind}`}>Share the first one</Link>.
						</span>
					</div>
				)}
			</section>
		</main>
	);
}
