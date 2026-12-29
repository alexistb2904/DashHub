import { env } from "../../../server/env";
import { listPacks } from "../../../server/profiles/packs";
import { CatalogHero, EmptyShelf } from "../../components/store/Catalog";
import { Icon } from "../../components/ui/Icon";
import { count, crumbs, itemList, seo } from "../../seo";
import type { Route } from "./+types/catalog";
import { rich, t } from "../../i18n";
import { Form, Link } from "../../link";

const SORTS = { downloads: "store.most_downloaded", new: "store.newest" } as const;
type Sort = keyof typeof SORTS;

export async function loader({ request }: Route.LoaderArgs) {
	const sp = new URL(request.url).searchParams;
	const q = sp.get("q")?.trim().slice(0, 80) ?? "";
	const sort = (Object.keys(SORTS) as Sort[]).find((s) => s === sp.get("sort")) ?? "downloads";
	const rows = await listPacks(q, sort);
	return { rows, q, sort, origin: env.publicUrl };
}

export function meta({ loaderData: d }: Route.MetaArgs) {
	return seo({
		title: t("store.dashhub_profiles_shared_by_the_community"),
		description: t("store.ready_made_dashhub_layouts_pages_of"),
		origin: d?.origin ?? "",
		path: "/profiles",
		noindex: !!d?.q,
		jsonLd: d && [
			{
				"@context": "https://schema.org",
				"@type": "CollectionPage",
				name: t("store.dashhub_profiles_shared_by_the_community"),
				url: `${d.origin}/profiles`,
				mainEntity: itemList(
					d.origin,
					d.rows.map((p) => [p.title, `/profiles/${p.slug}`])
				),
			},
			crumbs(d.origin, [
				["DashHub", "/"],
				[t("common.profiles"), "/profiles"],
			]),
		],
	});
}

export default function Packs({ loaderData: d }: Route.ComponentProps) {
	return (
		<main id="main" className="page">
			<CatalogHero
				kind="profile"
				title="common.profiles"
				lede="store.layouts_other_people_built_in_dashhub"
				guide={rich("store.new_here_read_the_profile_guide", [<Link key={0} to="/docs/profiles" />])}
			/>

			<section className="shelf" aria-labelledby={d.rows.length > 0 || d.q ? "all-title" : undefined}>
				{(d.rows.length > 0 || d.q) && (
					<div className="toolbar">
						<div>
							<h2 id="all-title">{d.q ? t("store.profiles_matching", d.q) : t("store.every_profile")}</h2>
							<p className="count">{t(d.rows.length === 1 ? "store.one_listing" : "store.n_listings", d.rows.length)}</p>
						</div>
						<div className="chips">
							<Form method="get" role="search" className="pack-search">
								{d.sort !== "downloads" && <input type="hidden" name="sort" value={d.sort} />}
								<label className="sr" htmlFor="pq">
									{t("store.search_profiles")}
								</label>
								<input id="pq" type="search" name="q" defaultValue={d.q} placeholder={t("store.search_profiles")} />
							</Form>
							<nav className="segmented" aria-label={t("store.sort_by")}>
								{(Object.entries(SORTS) as [Sort, string][]).map(([s, label]) => (
									<Link
										key={s}
										to={`?${new URLSearchParams({ ...(d.q ? { q: d.q } : {}), ...(s === "downloads" ? {} : { sort: s }) })}`}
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
					<div className="grid">
						{d.rows.map((p, i) => (
							<div key={p.id} className="pop" style={{ "--i": Math.min(i, 12) } as React.CSSProperties}>
								<article className="card">
									<div className="cover">
										<img src={p.images[0]} alt="" loading="lazy" decoding="async" referrerPolicy="no-referrer" />
										{p.profiles > 1 && <span className="badge">{t("store.profiles", p.profiles)}</span>}
									</div>
									<div className="card-body">
										<h3>
											<Link to={`/profiles/${p.slug}`} prefetch="intent">
												{p.title}
											</Link>
										</h3>
										<p>{p.summary}</p>
										<div className="meta">
											<span title={t(p.downloads === 1 ? "store.one_download" : "store.n_downloads", p.downloads)}>
												<Icon name="download" size={15} />
												<span aria-hidden="true">{count(p.downloads)}</span>
												<span className="sr">{t(p.downloads === 1 ? "store.one_download" : "store.n_downloads", p.downloads)}</span>
											</span>
											{p.version && <span>v{p.version}</span>}
											{p.author && <span>{t("store.by", p.author)}</span>}
										</div>
									</div>
								</article>
							</div>
						))}
					</div>
				) : (
					<EmptyShelf kind="profile" q={d.q} />
				)}
			</section>
		</main>
	);
}
