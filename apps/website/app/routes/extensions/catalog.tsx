import { useRef, useState } from "react";
import { useNavigation } from "react-router";
import { listCards, type Card } from "../../../server/extensions/catalog";
import { CATEGORIES, SORTS, type Sort, categoryName } from "../../categories";
import { limited } from "../../../server/cache";
import { env } from "../../../server/env";
import { ExtensionIcon } from "../../components/ui/AppIcon";
import { ExtensionCard, srcSet } from "../../components/store/ExtensionCard";
import { ytThumb } from "../../cover";
import { Icon, type IconName } from "../../components/ui/Icon";
import { count, crumbs, seo } from "../../seo";
import type { Route } from "./+types/catalog";
import { bare, rich, t } from "../../i18n";
import { Form, Link } from "../../link";
import { useNoResults } from "../../track";

type Source = "builtin" | "community";

const LOOK: Record<string, { icon: IconName; hue: number }> = {
	streaming: { icon: "broadcast", hue: 350 },
	music: { icon: "music", hue: 310 },
	chat: { icon: "chatsmile", hue: 270 },
	"smart-home": { icon: "house", hue: 150 },
	ai: { icon: "robot", hue: 210 },
	system: { icon: "computer", hue: 240 },
	games: { icon: "gamepad", hue: 30 },
	productivity: { icon: "task", hue: 95 },
	other: { icon: "apps", hue: 0 },
};

export async function loader({ request }: Route.LoaderArgs) {
	const sp = new URL(request.url).searchParams;
	const q = sp.get("q")?.trim().slice(0, 80) || "";
	const category = CATEGORIES.some((c) => c.id === sp.get("category")) ? sp.get("category")! : "";
	const source = (["builtin", "community"] as const).find((s) => s === sp.get("source")) ?? "";
	const sort = (Object.keys(SORTS) as Sort[]).find((s) => s === sp.get("sort") && (q || s !== "relevance")) ?? (q ? "relevance" : "downloads");
	const page = Math.max(1, Math.min(500, Number(sp.get("page")) || 1));
	if (q && limited(request, "search", 60)) throw new Response("Too many searches. Try again in a minute.", { status: 429, headers: { "retry-after": "60" } });
	const filtered = !!(q || category || source || page > 1 || sp.has("sort"));
	const [all, featured, chart, liked, fresh] = await Promise.all([
		listCards({ q, category: category || undefined, source: source || undefined, sort, page }),
		filtered ? null : listCards({ sort: "downloads", size: 5 }),
		filtered ? null : listCards({ sort: "downloads", source: "community", size: 9 }),
		filtered ? null : listCards({ sort: "likes", size: 12 }),
		filtered ? null : listCards({ sort: "updated", source: "community", size: 12 }),
	]);
	return {
		q,
		category,
		source,
		sort,
		page,
		filtered,
		all,
		featured: featured?.items ?? [],
		chart: chart?.items ?? [],
		liked: liked?.items ?? [],
		fresh: fresh?.items ?? [],
		origin: env.publicUrl,
	};
}

export function meta({ loaderData: data }: Route.MetaArgs) {
	if (!data) return [];
	const cat = data.category ? categoryName(data.category) : "";
	const title = cat ? t("store.category_extensions_title", cat) : t("store.extensions_for_dashhub");
	const path = `/extensions${data.category ? `?category=${data.category}` : ""}`;
	return seo({
		title,
		description: cat ? t("store.category_extensions_description", cat) : t("store.extensions_add_keys_widgets_and_integrations"),
		origin: data.origin,
		path,
		noindex: !!data.q || data.page > 1 || !!data.source,
		jsonLd: [
			{
				"@context": "https://schema.org",
				"@type": "CollectionPage",
				name: title,
				url: data.origin + path,
				mainEntity: {
					"@type": "ItemList",
					numberOfItems: data.all.total,
					itemListElement: data.all.items.map((e, i) => ({ "@type": "ListItem", position: i + 1, url: `${data.origin}/extensions/${e.slug}`, name: e.title })),
				},
			},
			crumbs(data.origin, [
				["DashHub", "/"],
				[t("common.extensions"), "/extensions"],
			]),
		],
	});
}

export default function Catalog({ loaderData: d }: Route.ComponentProps) {
	const nav = useNavigation();
	const href = (change: Record<string, string | number>) => {
		const p = new URLSearchParams();
		const next = { q: d.q, category: d.category, source: d.source, sort: d.sort === "relevance" || (d.sort === "downloads" && !d.filtered) ? "" : d.sort, page: "", ...change };
		for (const [k, v] of Object.entries(next)) if (v && !(k === "page" && String(v) === "1")) p.set(k, String(v));
		const s = p.toString();
		return `/extensions${s ? `?${s}` : ""}`;
	};
	const busy = nav.state === "loading" && bare(nav.location.pathname) === "/extensions";
	const look = d.category ? LOOK[d.category] : null;
	useNoResults("extensions", !d.all.total && !d.category && !d.source && d.q);

	return (
		<main id="main" className="store">
			{d.filtered ? (
				<header className="store-head" style={look ? ({ "--hue": look.hue } as React.CSSProperties) : undefined}>
					<Link className="back-link" to="/extensions">
						<Icon name="left" size={18} />
						{t("common.store")}
					</Link>
					<h1>
						{look && (
							<span className="cat-glyph">
								<Icon name={look.icon} size={26} />
							</span>
						)}
						{d.q ? t("store.results_for", d.q) : d.category ? categoryName(d.category) : t(SORTS[d.sort])}
					</h1>
					{d.all.corrected && <p>{t("common.corrected", d.q, d.all.corrected)}</p>}
					<Form method="get" action="/extensions" role="search" className="search" data-track="search" data-track-field="q">
						<Icon name="search" />
						<label className="sr" htmlFor="q">
							{t("store.search_extensions")}
						</label>
						<input id="q" type="search" name="q" defaultValue={d.q} placeholder={t("store.spotify_obs_lights")} autoComplete="off" />
						{d.category && <input type="hidden" name="category" value={d.category} />}
					</Form>
					<nav className="chips" aria-label={t("store.categories")}>
						<Link className="chip" to={href({ category: "" })} aria-current={!d.category}>
							{t("store.all")}
						</Link>
						{CATEGORIES.map((c) => (
							<Link key={c.id} className="chip" to={href({ category: c.id })} aria-current={d.category === c.id}>
								<Icon name={LOOK[c.id].icon} size={16} />
								{t(c.name)}
							</Link>
						))}
					</nav>
				</header>
			) : (
				<>
					{d.featured.length > 0 && <Spotlight items={d.featured} />}
					<section className="rail-block reveal" aria-labelledby="cats-title">
						<div className="shelf-head">
							<h2 id="cats-title">{t("store.browse_by_category")}</h2>
						</div>
						<div className="cats">
							{CATEGORIES.map((c, i) => (
								<Link key={c.id} className="cat" to={href({ category: c.id })} style={{ "--hue": LOOK[c.id].hue, "--i": i } as React.CSSProperties}>
									<span className="cat-glyph">
										<Icon name={LOOK[c.id].icon} size={26} />
									</span>
									{t(c.name)}
								</Link>
							))}
						</div>
					</section>
					{d.chart.length > 0 && <Chart items={d.chart} more={href({ sort: "downloads", source: "community" })} />}
					{d.liked.some((e) => e.likes > 0) && <Rail title={t("store.fan_favorites")} icon="heart" more={href({ sort: "likes" })} items={d.liked} />}
					{d.fresh.length > 0 && <Rail title={t("store.fresh_updates")} icon="sparkle" more={href({ sort: "updated" })} items={d.fresh} />}
				</>
			)}

			<section className="shelf" aria-labelledby="all-title" aria-busy={busy}>
				<div className="toolbar">
					<div>
						<h2 id="all-title">{d.filtered ? t("common.extensions") : t("store.everything_in_the_store")}</h2>
						<p className="count">{t(d.all.total === 1 ? "store.one_extension" : "store.n_extensions", d.all.total)}</p>
					</div>
					<div className="chips">
						<nav className="segmented" aria-label={t("store.show")}>
							{(
								[
									["", t("store.all")],
									["community", t("common.community")],
									["builtin", t("store.included")],
								] as [Source | "", string][]
							).map(([s, label]) => (
								<Link key={s} to={href({ source: s })} aria-current={d.source === s} preventScrollReset>
									{label}
								</Link>
							))}
						</nav>
						<nav className="segmented" aria-label={t("store.sort_by")}>
							{(Object.entries(SORTS) as [Sort, string][])
								.filter(([s]) => d.q || s !== "relevance")
								.map(([s, label]) => (
									<Link key={s} to={href({ sort: s === "relevance" ? "" : s })} aria-current={d.sort === s} preventScrollReset>
										{t(label)}
									</Link>
								))}
						</nav>
					</div>
				</div>
				{d.all.items.length ? (
					<div className="grid">
						{d.all.items.map((e, i) => (
							<div key={e.id} className="pop" style={{ "--i": Math.min(i, 12) } as React.CSSProperties}>
								<ExtensionCard ext={e} />
							</div>
						))}
					</div>
				) : (
					<div className="empty">{rich("store.nothing_here_yet_try_a_shorter", [<strong key={0} />, <Link key={1} to="/publishing" />])}.</div>
				)}
				{d.all.pages > 1 && (
					<nav className="pager" aria-label={t("store.pages_2")}>
						{d.page > 1 && (
							<Link className="btn" to={href({ page: d.page - 1 })} rel="prev">
								<Icon name="left" />
								{t("store.previous")}
							</Link>
						)}
						<span>{t("store.page_of", d.page, d.all.pages)}</span>
						{d.page < d.all.pages && (
							<Link className="btn" to={href({ page: d.page + 1 })} rel="next">
								{t("store.next")}
								<Icon name="right" />
							</Link>
						)}
					</nav>
				)}
			</section>

			<section className="maker reveal" aria-labelledby="maker-title">
				<span className="maker-glyph" aria-hidden="true">
					<Icon name="rocket" size={30} />
				</span>
				<div>
					<h2 id="maker-title">{t("store.got_an_idea_for_a_key")}</h2>
					<p>{t("store.an_extension_is_a_python_file")}</p>
				</div>
				<Link className="button primary" to="/publishing">
					{t("store.publish_yours")}
				</Link>
			</section>
		</main>
	);
}

const picture = (e: Card) => e.images[0] ?? (e.youtubeId ? ytThumb(e.youtubeId) : null);

function Spotlight({ items }: { items: Card[] }) {
	const [at, setAt] = useState(0);
	const [held, setHeld] = useState(false);
	// The progress fill's own animation drives the turn, so a pause on hover never puts the two out of step.
	const next = () => {
		if (!matchMedia("(prefers-reduced-motion: reduce)").matches) setAt((i) => (i + 1) % items.length);
	};
	const e = items[at];
	const pic = picture(e);
	return (
		<section
			className="spotlight"
			aria-roledescription="carousel"
			aria-label={t("store.featured_extensions")}
			onPointerEnter={() => setHeld(true)}
			onPointerLeave={() => setHeld(false)}
			onFocus={() => setHeld(true)}
			onBlur={() => setHeld(false)}>
			<div className="spot-stage" key={e.id}>
				{pic && <img className="spot-bg" src={pic} srcSet={srcSet(pic)} sizes="(max-width: 1000px) 92vw, 760px" alt="" fetchPriority="high" referrerPolicy="no-referrer" />}
				<div className="spot-copy">
					<span className="spot-kicker">
						<Icon name="fire" size={16} />
						{e.builtin ? t("store.comes_with_dashhub") : t("store.trending_now")}
					</span>
					<div className="spot-title">
						<ExtensionIcon ext={e} size={64} />
						<h1>{e.title}</h1>
					</div>
					<p>{e.summary}</p>
					<div className="spot-meta">
						<span className="tag">{categoryName(e.category)}</span>
						{!e.builtin && (
							<span>
								<Icon name="download" size={16} />
								{count(e.downloads)}
							</span>
						)}
						<span>
							<Icon name="heart" size={16} />
							{count(e.likes)}
						</span>
						{e.author && <span>{t("store.by", e.author)}</span>}
					</div>
					<Link className="button primary" to={`/extensions/${e.slug}`} prefetch="intent">
						{t("store.take_a_look")}
						<Icon name="right" size={18} />
					</Link>
				</div>
				<div className={`spot-shot${pic ? "" : " bare"}`}>
					{pic ? (
						<img src={pic} srcSet={srcSet(pic)} sizes="(max-width: 1000px) 92vw, 760px" alt="" fetchPriority="high" referrerPolicy="no-referrer" />
					) : (
						<ExtensionIcon ext={e} size={180} />
					)}
				</div>
			</div>
			{items.length > 1 && (
				<ol className="spot-picks">
					{items.map((it, i) => (
						<li key={it.id}>
							<button type="button" aria-current={i === at} onClick={() => setAt(i)} className={held ? "held" : undefined}>
								<ExtensionIcon ext={it} size={40} />
								<span>{it.title}</span>
								<i aria-hidden="true" onAnimationEnd={i === at ? next : undefined} />
							</button>
						</li>
					))}
				</ol>
			)}
		</section>
	);
}

function Chart({ items, more }: { items: Card[]; more: string }) {
	return (
		<section className="rail-block reveal" aria-labelledby="chart-title">
			<div className="shelf-head">
				<h2 id="chart-title">
					<Icon name="trophy" size={22} />
					{t("store.top_downloads")}
				</h2>
				<Link to={more}>{t("store.see_the_chart")}</Link>
			</div>
			<ol className="top-chart">
				{items.map((e, i) => (
					<li key={e.id} style={{ "--i": i } as React.CSSProperties}>
						<Link to={`/extensions/${e.slug}`} prefetch="intent">
							<b>{i + 1}</b>
							<ExtensionIcon ext={e} size={56} />
							<span className="top-chart-text">
								<strong>{e.title}</strong>
								<span>{categoryName(e.category)}</span>
								<span className="top-chart-stats">
									<Icon name="download" size={14} />
									{count(e.downloads)}
									<Icon name="heart" size={14} />
									{count(e.likes)}
								</span>
							</span>
						</Link>
					</li>
				))}
			</ol>
		</section>
	);
}

function Rail({ title, icon, more, items }: { title: string; icon: IconName; more: string; items: Card[] }) {
	const id = title.toLowerCase().replace(/\W+/g, "-");
	const track = useRef<HTMLDivElement>(null);
	const slide = (dir: number) => track.current?.scrollBy({ left: dir * track.current.clientWidth * 0.8, behavior: "smooth" });
	return (
		<section className="rail-block reveal" aria-labelledby={id}>
			<div className="shelf-head">
				<h2 id={id}>
					<Icon name={icon} size={22} />
					{title}
				</h2>
				<div className="rail-tools">
					<Link to={more}>{t("store.see_all")}</Link>
					<button type="button" className="round" onClick={() => slide(-1)} aria-label={t("store.scroll_back", title)}>
						<Icon name="left" size={18} />
					</button>
					<button type="button" className="round" onClick={() => slide(1)} aria-label={t("store.scroll_forward", title)}>
						<Icon name="right" size={18} />
					</button>
				</div>
			</div>
			<div className="rail" ref={track}>
				{items.map((e) => (
					<ExtensionCard key={e.id} ext={e} />
				))}
			</div>
		</section>
	);
}
