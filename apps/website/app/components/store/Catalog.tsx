import type { ReactNode } from "react";
import { t } from "../../i18n";
import { Form, Link } from "../../link";
import { useNoResults } from "../../track";
import { Icon } from "../ui/Icon";
import { ThemeThumb, WidgetTile } from "./SharePreview";

export type CatalogKind = "widget" | "theme" | "profile";
const OF: Record<CatalogKind, { path: string; share: string }> = {
	widget: { path: "/widgets", share: "/share?kind=widget" },
	theme: { path: "/themes", share: "/share?kind=theme" },
	profile: { path: "/profiles", share: "/profiles/submit" },
};

/** The top of the widgets, themes and profiles pages: what they are, next to a picture of some. */
export function CatalogHero({ kind, title, lede, guide }: { kind: CatalogKind; title: string; lede: string; guide: ReactNode }) {
	const { path, share } = OF[kind];
	return (
		<header className="catalog-hero">
			<div>
				<h1>{t(title)}</h1>
				<p className="lede">{t(lede)}</p>
				<div className="actions">
					<Link className="button primary" to={share}>
						<Icon name="upload" />
						{t("store.share_yours")}
					</Link>
				</div>
				<p className="hint">{guide}.</p>
			</div>
			<img
				src={`/shots/catalog${path.replace("/", "-")}-800.webp`}
				srcSet={`/shots/catalog${path.replace("/", "-")}-800.webp 800w, /shots/catalog${path.replace("/", "-")}-1400.webp 1400w`}
				sizes="(max-width: 820px) 92vw, 640px"
				width="1400"
				height="875"
				fetchPriority="high"
				alt=""
			/>
		</header>
	);
}

type Toolbar<S extends string> = { title: string; count: number; search: string; q: string; sort: S; sorts: Record<S, string> };

/** The title, the search and the sorts above the list. The first sort is the default one, and stays out of the address. */
export function CatalogToolbar<S extends string>({ title, count, search, q, sort, sorts }: Toolbar<S>) {
	const all = Object.entries(sorts) as [S, string][];
	const [usual] = all[0];
	return (
		<div className="toolbar">
			<div>
				<h2 id="all-title">{title}</h2>
				<p className="count">{t(count === 1 ? "store.one_listing" : "store.n_listings", count)}</p>
			</div>
			<div className="chips">
				<Form method="get" role="search" className="pack-search" data-track="search" data-track-field="q">
					{sort !== usual && <input type="hidden" name="sort" value={sort} />}
					<label className="sr" htmlFor="cq">
						{search}
					</label>
					<input id="cq" type="search" name="q" defaultValue={q} placeholder={search} />
				</Form>
				<nav className="segmented" aria-label={t("store.sort_by")}>
					{all.map(([s, label]) => (
						<Link key={s} to={`?${new URLSearchParams({ ...(q ? { q } : {}), ...(s === usual ? {} : { sort: s }) })}`} aria-current={sort === s} preventScrollReset>
							{t(label)}
						</Link>
					))}
				</nav>
			</div>
		</div>
	);
}

const PALETTES = [
	{ accent: "#247254", dark: { ground: "#07110e", tile: "#12211c", text: "#d5e6df" } },
	{ accent: "#86393f", dark: { ground: "#0b0708", tile: "#1f191a", text: "#e6dcd9" } },
	{ accent: "#8f5f14", dark: { ground: "#100c06", tile: "#231c11", text: "#eadfcc" } },
];
const TILES = [
	{ type: "button", w: 2, h: 2, icon: "🎧", bg: "#1f3a5f" },
	{ type: "button", w: 2, h: 2, icon: "🎮", bg: "#86393f" },
	{ type: "button", w: 2, h: 2, icon: "💡", bg: "#5b4a1c" },
];
const LAYOUTS = ["home", "phone", "agents"];

/** Nothing to list: an invitation to be the first, or the way back from a search that found nothing. */
export function EmptyShelf({ kind, q }: { kind: CatalogKind; q: string }) {
	const { path, share } = OF[kind];
	useNoResults(path.slice(1), q);
	return (
		<div className="empty-shelf">
			<div className="fan" aria-hidden="true">
				{[0, 1, 2].map((i) => (
					<span key={i}>
						{kind === "theme" ? (
							<ThemeThumb p={PALETTES[i]} />
						) : kind === "widget" ? (
							<WidgetTile p={TILES[i]} />
						) : (
							<img src={`/home/${LAYOUTS[i]}-900.webp`} width="900" height="506" loading="lazy" alt="" />
						)}
					</span>
				))}
			</div>
			<h2>{q ? t(`store.empty_${kind}_search`, q) : t(`store.empty_${kind}`)}</h2>
			<p>{t(q ? "store.empty_search_text" : `store.empty_${kind}_text`)}</p>
			<div className="actions">
				{q ? (
					<Link className="button primary" to={path}>
						{t("store.empty_see_all")}
					</Link>
				) : (
					<Link className="button primary" to={share}>
						<Icon name="upload" />
						{t(`store.empty_${kind}_share`)}
					</Link>
				)}
				{q ? (
					<Link className="button" to={share}>
						{t("store.share_yours")}
					</Link>
				) : (
					<a className="button" href="/demo/editor.html">
						{t("common.try_the_editor")}
					</a>
				)}
			</div>
		</div>
	);
}
