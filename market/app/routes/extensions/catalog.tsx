import { useRef, useState } from "react";
import { Form, Link, useNavigation } from "react-router";
import { listCards, type Card } from "../../../server/catalog";
import { CATEGORIES, SORTS, type Sort, categoryName } from "../../categories";
import { limited } from "../../../server/cache";
import { env } from "../../../server/env";
import { ExtensionCard, ytThumb } from "../../components/ExtensionCard";
import { Icon, type IconName } from "../../components/Icon";
import { count, crumbs, seo } from "../../seo";
import type { Route } from "./+types/catalog";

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
	const sort = (Object.keys(SORTS) as Sort[]).find((s) => s === sp.get("sort")) ?? "downloads";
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
	const title = cat ? `${cat} extensions for DashHub` : "Extensions for DashHub";
	const path = `/extensions${data.category ? `?category=${data.category}` : ""}`;
	return seo({
		title,
		description: cat
			? `${cat} extensions that add keys, widgets and integrations to DashHub, the touch control deck for your PC. Free, and installed from the app in one click.`
			: "Extensions add keys, widgets and integrations to DashHub: OBS, Twitch, Spotify, Discord, Home Assistant, AI agents and more. Free, and installed from the app in one click.",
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
				["Extensions", "/extensions"],
			]),
		],
	});
}

export default function Catalog({ loaderData: d }: Route.ComponentProps) {
	const nav = useNavigation();
	const href = (change: Record<string, string | number>) => {
		const p = new URLSearchParams();
		const next = { q: d.q, category: d.category, source: d.source, sort: d.sort === "downloads" && !d.filtered ? "" : d.sort, page: "", ...change };
		for (const [k, v] of Object.entries(next)) if (v && !(k === "page" && String(v) === "1")) p.set(k, String(v));
		const s = p.toString();
		return `/extensions${s ? `?${s}` : ""}`;
	};
	const busy = nav.state === "loading" && nav.location.pathname === "/extensions";
	const look = d.category ? LOOK[d.category] : null;

	return (
		<main id="main" className="store">
			{d.filtered ? (
				<header className="store-head" style={look ? ({ "--hue": look.hue } as React.CSSProperties) : undefined}>
					<Link className="back-link" to="/extensions">
						<Icon name="left" size={18} />
						Store
					</Link>
					<h1>
						{look && (
							<span className="cat-glyph">
								<Icon name={look.icon} size={26} />
							</span>
						)}
						{d.q ? `Results for "${d.q}"` : d.category ? categoryName(d.category) : SORTS[d.sort]}
					</h1>
					<Form method="get" action="/extensions" role="search" className="search" data-track="search" data-track-field="q">
						<Icon name="search" />
						<label className="sr" htmlFor="q">
							Search extensions
						</label>
						<input id="q" type="search" name="q" defaultValue={d.q} placeholder="Spotify, OBS, lights…" autoComplete="off" />
						{d.category && <input type="hidden" name="category" value={d.category} />}
					</Form>
					<nav className="chips" aria-label="Categories">
						<Link className="chip" to={href({ category: "" })} aria-current={!d.category}>
							All
						</Link>
						{CATEGORIES.map((c) => (
							<Link key={c.id} className="chip" to={href({ category: c.id })} aria-current={d.category === c.id}>
								<Icon name={LOOK[c.id].icon} size={16} />
								{c.name}
							</Link>
						))}
					</nav>
				</header>
			) : (
				<>
					{d.featured.length > 0 && <Spotlight items={d.featured} />}
					<section className="rail-block reveal" aria-labelledby="cats-title">
						<div className="shelf-head">
							<h2 id="cats-title">Browse by category</h2>
						</div>
						<div className="cats">
							{CATEGORIES.map((c, i) => (
								<Link key={c.id} className="cat" to={href({ category: c.id })} style={{ "--hue": LOOK[c.id].hue, "--i": i } as React.CSSProperties}>
									<span className="cat-glyph">
										<Icon name={LOOK[c.id].icon} size={26} />
									</span>
									{c.name}
								</Link>
							))}
						</div>
					</section>
					{d.chart.length > 0 && <Chart items={d.chart} more={href({ sort: "downloads", source: "community" })} />}
					{d.liked.some((e) => e.likes > 0) && <Rail title="Fan favorites" icon="heart" more={href({ sort: "likes" })} items={d.liked} />}
					{d.fresh.length > 0 && <Rail title="Fresh updates" icon="sparkle" more={href({ sort: "updated" })} items={d.fresh} />}
				</>
			)}

			<section className="shelf" aria-labelledby="all-title" aria-busy={busy}>
				<div className="toolbar">
					<div>
						<h2 id="all-title">{d.filtered ? "Extensions" : "Everything in the store"}</h2>
						<p className="count">
							{d.all.total} {d.all.total === 1 ? "extension" : "extensions"}
						</p>
					</div>
					<div className="chips">
						<nav className="segmented" aria-label="Show">
							{(
								[
									["", "All"],
									["community", "Community"],
									["builtin", "Included"],
								] as [Source | "", string][]
							).map(([s, label]) => (
								<Link key={s} to={href({ source: s })} aria-current={d.source === s} preventScrollReset>
									{label}
								</Link>
							))}
						</nav>
						<nav className="segmented" aria-label="Sort by">
							{(Object.entries(SORTS) as [Sort, string][]).map(([s, label]) => (
								<Link key={s} to={href({ sort: s })} aria-current={d.sort === s} preventScrollReset>
									{label}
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
					<div className="empty">
						<strong>Nothing here yet.</strong>
						Try a shorter word, or <Link to="/publishing">make the extension yourself</Link>.
					</div>
				)}
				{d.all.pages > 1 && (
					<nav className="pager" aria-label="Pages">
						{d.page > 1 && (
							<Link className="btn" to={href({ page: d.page - 1 })} rel="prev">
								<Icon name="left" />
								Previous
							</Link>
						)}
						<span>
							Page {d.page} of {d.all.pages}
						</span>
						{d.page < d.all.pages && (
							<Link className="btn" to={href({ page: d.page + 1 })} rel="next">
								Next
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
					<h2 id="maker-title">Got an idea for a key?</h2>
					<p>An extension is a Python file and a widget. Push a git tag and it shows up here for everyone.</p>
				</div>
				<Link className="button primary" to="/publishing">
					Publish yours
				</Link>
			</section>
		</main>
	);
}

const picture = (e: Card) => e.images[0] ?? (e.youtubeId ? ytThumb(e.youtubeId) : null);

function AppIcon({ ext, size = 56 }: { ext: Pick<Card, "logo" | "title" | "builtin">; size?: number }) {
	return (
		<span className={`app-icon${ext.builtin ? " builtin" : ""}`} style={{ "--s": `${size}px` } as React.CSSProperties}>
			{ext.logo ? <img src={ext.logo} alt="" loading="lazy" referrerPolicy="no-referrer" /> : ext.title.trim()[0]?.toUpperCase()}
		</span>
	);
}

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
			aria-label="Featured extensions"
			onPointerEnter={() => setHeld(true)}
			onPointerLeave={() => setHeld(false)}
			onFocus={() => setHeld(true)}
			onBlur={() => setHeld(false)}>
			<div className="spot-stage" key={e.id}>
				{pic && <img className="spot-bg" src={pic} alt="" referrerPolicy="no-referrer" />}
				<div className="spot-copy">
					<span className="spot-kicker">
						<Icon name="fire" size={16} />
						{e.builtin ? "Comes with DashHub" : "Trending now"}
					</span>
					<div className="spot-title">
						<AppIcon ext={e} size={64} />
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
						{e.author && <span>by {e.author}</span>}
					</div>
					<Link className="button primary" to={`/extensions/${e.slug}`} prefetch="intent">
						Take a look
						<Icon name="right" size={18} />
					</Link>
				</div>
				<div className={`spot-shot${pic ? "" : " bare"}`}>{pic ? <img src={pic} alt="" referrerPolicy="no-referrer" /> : <AppIcon ext={e} size={180} />}</div>
			</div>
			{items.length > 1 && (
				<ol className="spot-picks">
					{items.map((it, i) => (
						<li key={it.id}>
							<button type="button" aria-current={i === at} aria-label={`Show ${it.title}`} onClick={() => setAt(i)} className={held ? "held" : undefined}>
								<AppIcon ext={it} size={40} />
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
					Top downloads
				</h2>
				<Link to={more}>See the chart</Link>
			</div>
			<ol className="top-chart">
				{items.map((e, i) => (
					<li key={e.id} style={{ "--i": i } as React.CSSProperties}>
						<Link to={`/extensions/${e.slug}`} prefetch="intent">
							<b>{i + 1}</b>
							<AppIcon ext={e} />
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
					<Link to={more}>See all</Link>
					<button type="button" className="round" onClick={() => slide(-1)} aria-label={`Scroll ${title} back`}>
						<Icon name="left" size={18} />
					</button>
					<button type="button" className="round" onClick={() => slide(1)} aria-label={`Scroll ${title} forward`}>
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
