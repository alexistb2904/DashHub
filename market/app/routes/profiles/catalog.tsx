import { and, desc, eq, ilike, or, sql } from "drizzle-orm";
import { Form, Link } from "react-router";
import { db, packs, users } from "../../../server/db";
import { env } from "../../../server/env";
import { Icon } from "../../components/Icon";
import { count, crumbs, itemList, seo } from "../../seo";
import type { Route } from "./+types/catalog";

const SORTS = { downloads: "Most downloaded", new: "Newest" } as const;
type Sort = keyof typeof SORTS;

export async function loader({ request }: Route.LoaderArgs) {
	const sp = new URL(request.url).searchParams;
	const q = sp.get("q")?.trim().slice(0, 80) ?? "";
	const sort = (Object.keys(SORTS) as Sort[]).find((s) => s === sp.get("sort")) ?? "downloads";
	const like = `%${q.replace(/[%_\\]/g, "\\$&")}%`;
	const rows = await db
		.select({
			id: packs.id,
			slug: packs.slug,
			title: packs.title,
			summary: packs.summary,
			images: packs.images,
			downloads: packs.downloads,
			version: packs.version,
			profiles: sql<number>`jsonb_array_length(${packs.files})`,
			author: users.username,
		})
		.from(packs)
		.leftJoin(users, eq(users.id, packs.authorId))
		.where(
			and(
				eq(packs.blocked, false),
				sql`jsonb_array_length(${packs.files}) > 0`,
				q ? or(ilike(packs.title, like), ilike(packs.summary, like), sql`${q.toLowerCase()} = any(${packs.tags})`) : undefined
			)
		)
		.orderBy(sort === "new" ? desc(packs.createdAt) : desc(packs.downloads), desc(packs.id))
		.limit(96);
	return { rows, q, sort, origin: env.publicUrl };
}

export function meta({ loaderData: d }: Route.MetaArgs) {
	return seo({
		title: "DashHub profiles shared by the community",
		description: "Ready-made DashHub layouts: pages of keys and widgets for streaming, music, smart home and more. Download one and import it in DashHub.",
		origin: d?.origin ?? "",
		path: "/profiles",
		noindex: !!d?.q,
		jsonLd: d && [
			{
				"@context": "https://schema.org",
				"@type": "CollectionPage",
				name: "DashHub profiles shared by the community",
				url: `${d.origin}/profiles`,
				mainEntity: itemList(d.origin, d.rows.map((p) => [p.title, `/profiles/${p.slug}`])),
			},
			crumbs(d.origin, [
				["DashHub", "/"],
				["Profiles", "/profiles"],
			]),
		],
	});
}

export default function Packs({ loaderData: d }: Route.ComponentProps) {
	return (
		<main id="main" className="page">
			<div className="pack-hero">
				<div>
					<h1>Profiles</h1>
					<p className="lede">
						Layouts other people built in DashHub. Download one, then import it from the Profiles panel. They go live without a review, so check what a profile does
						before you use it.
					</p>
					<p className="hint">
						New here? Read the <Link to="/docs/profiles">profile guide</Link>.
					</p>
				</div>
				<Link className="button primary" to="/profiles/submit">
					<Icon name="upload" />
					Share yours
				</Link>
			</div>

			<section className="shelf" aria-labelledby="all-title">
				<div className="toolbar">
					<div>
						<h2 id="all-title">{d.q ? `Profiles matching "${d.q}"` : "Every profile"}</h2>
						<p className="count">
							{d.rows.length} {d.rows.length === 1 ? "listing" : "listings"}
						</p>
					</div>
					<div className="chips">
						<Form method="get" role="search" className="pack-search">
							{d.sort !== "downloads" && <input type="hidden" name="sort" value={d.sort} />}
							<label className="sr" htmlFor="pq">
								Search profiles
							</label>
							<input id="pq" type="search" name="q" defaultValue={d.q} placeholder="Search profiles" />
						</Form>
						<nav className="segmented" aria-label="Sort by">
							{(Object.entries(SORTS) as [Sort, string][]).map(([s, label]) => (
								<Link
									key={s}
									to={`?${new URLSearchParams({ ...(d.q ? { q: d.q } : {}), ...(s === "downloads" ? {} : { sort: s }) })}`}
									aria-current={d.sort === s}
									preventScrollReset>
									{label}
								</Link>
							))}
						</nav>
					</div>
				</div>
				{d.rows.length ? (
					<div className="grid">
						{d.rows.map((p, i) => (
							<div key={p.id} className="pop" style={{ "--i": Math.min(i, 12) } as React.CSSProperties}>
								<article className="card">
									<div className="cover">
										<img src={p.images[0]} alt="" loading="lazy" decoding="async" referrerPolicy="no-referrer" />
										{p.profiles > 1 && <span className="badge">{p.profiles} profiles</span>}
									</div>
									<div className="card-body">
										<h3>
											<Link to={`/profiles/${p.slug}`} prefetch="intent">
												{p.title}
											</Link>
										</h3>
										<p>{p.summary}</p>
										<div className="meta">
											<span title={`${p.downloads} downloads`}>
												<Icon name="download" size={15} />
												{count(p.downloads)}
												<span className="sr">downloads</span>
											</span>
											{p.version && <span>v{p.version}</span>}
											{p.author && <span>by {p.author}</span>}
										</div>
									</div>
								</article>
							</div>
						))}
					</div>
				) : (
					<div className="empty">
						<strong>{d.q ? "No profile matches." : "No profile shared yet."}</strong>
						<span>
							<Link to="/profiles/submit">Share the first one</Link>.
						</span>
					</div>
				)}
			</section>
		</main>
	);
}
