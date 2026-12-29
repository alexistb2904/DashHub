import { signal } from "@preact/signals";
import { useEffect, useRef, useState } from "preact/hooks";
import { locale, t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { say } from "../../core/store";

export type SharedItem = {
	slug: string;
	title: string;
	summary?: string;
	author?: string;
	tags?: string[];
	downloads?: number;
	revision?: number;
	rating?: number | null;
	ratings?: number;
	url?: string;
	flags?: { html?: boolean; runs?: string[]; risky?: string[] } | null;
	preview?: Record<string, any>;
};
export type Sort = "new" | "popular";

type Kind = "theme" | "widget";
type Shelf = { items: SharedItem[]; next: number | null; at: number; state?: "loading" | "more" | "failed" };

const shelves = signal<Record<string, Shelf>>({});
const rounds = signal(0);
const keyOf = (kind: Kind, sort: Sort, q: string) => `${kind}:${sort}:${q}`;

async function load(kind: Kind, sort: Sort, q: string, page = 1, fresh = false) {
	const key = keyOf(kind, sort, q);
	const old = shelves.peek()[key] ?? { items: [], next: null, at: 0 };
	const put = (shelf: Shelf) => (shelves.value = { ...shelves.peek(), [key]: shelf });
	const asked: Shelf = page === 1 ? { ...old, at: Date.now(), state: "loading" } : { ...old, state: "more" };
	put(asked);
	const query = new URLSearchParams({ kind, sort, page: String(page), ...(q && { q }), ...(fresh && { fresh: "1" }) });
	const got: { items: SharedItem[]; next?: number | null; offline?: boolean } | null = await fetch(`/api/admin/shares?${query}`)
		.then((r) => (r.ok ? r.json() : null))
		.catch(() => null);
	// A refresh asked meanwhile replaced this request.
	if (shelves.peek()[key] !== asked) return;
	if (!got || got.offline) {
		if (page === 1 && old.items.length) say(t("editor.market_offline"));
		return put({ ...old, at: page === 1 ? 0 : old.at, state: "failed" });
	}
	const before = page === 1 ? [] : old.items;
	const had = new Set(before.map((i) => i.slug));
	put({ items: [...before, ...got.items.filter((i) => !had.has(i.slug))], next: got.next ?? null, at: asked.at });
}

/** What people shared on the site, a page at a time, through the DashHub server, which keeps each page a few minutes. */
export function useShares(kind: Kind, sort: Sort, query: string) {
	const typed = query.trim();
	const [settled, setSettled] = useState(typed);
	useEffect(() => {
		const id = setTimeout(() => setSettled(typed), 300);
		return () => clearTimeout(id);
	}, [typed]);
	// The search runs here once every page is loaded, and forgives typos. Until then only the site knows every share.
	const partial = !!shelves.value[keyOf(kind, sort, "")]?.next;
	const q = partial ? settled.toLowerCase() : "";
	const key = keyOf(kind, sort, q);
	const round = rounds.value;
	useEffect(() => {
		const shelf = shelves.peek()[key];
		if (!shelf || Date.now() - shelf.at > 60_000) load(kind, sort, q, 1, shelf?.at === 0);
	}, [key, round]);
	const shelf = shelves.value[key];
	const failed = shelf?.state === "failed";
	return {
		items: shelf?.items ?? [],
		/** What is left to look for in `items`. */
		find: partial ? "" : typed,
		loading: !shelf || shelf.state === "loading" || (!shelf.at && !failed),
		failed,
		next: shelf?.next ?? null,
		more: () => {
			if (shelf?.next && shelf.state !== "more" && shelf.state !== "loading") load(kind, sort, q, shelf.next);
		},
	};
}
type Shares = ReturnType<typeof useShares>;

export function ShelfRefresh({ kind }: { kind: Kind }) {
	const busy = Object.entries(shelves.value).some(([key, shelf]) => shelf.state === "loading" && key.startsWith(kind));
	const label = t("editor.app_logs_refresh");
	return (
		<button
			type="button"
			class="btn shelf-refresh"
			title={label}
			aria-label={label}
			aria-busy={busy}
			onClick={(e) => {
				if (busy) return;
				e.currentTarget.closest(".ed-left")?.querySelector(".lib-shop")?.scrollTo(0, 0);
				shelves.value = Object.fromEntries(Object.entries(shelves.peek()).map(([key, { items, next }]) => [key, { items, next, at: 0 }]));
				rounds.value++;
			}}>
			<Icon name="refresh" size={18} />
		</button>
	);
}

/** Whether an element is on screen or close to it, and how tall it was when it left. */
export function useNear<T extends HTMLElement>() {
	const ref = useRef<T>(null);
	const [near, setNear] = useState(false);
	const height = useRef<number>(0);
	useEffect(() => {
		const el = ref.current!;
		const watch = new IntersectionObserver(
			(seen) => {
				const on = seen[seen.length - 1].isIntersecting || el.contains(document.activeElement);
				if (!on && el.firstChild) height.current = el.offsetHeight;
				setNear(on);
			},
			// The panel or the window the store scrolls in: a margin only counts around that element.
			{ root: el.closest(".lib-shop, .ext-pane"), rootMargin: "600px 0px" }
		);
		watch.observe(el);
		return () => watch.disconnect();
	}, []);
	return { ref, near, height: height.current || undefined };
}

function NextPage({ shares }: { shares: Shares }) {
	const { ref, near } = useNear<HTMLDivElement>();
	useEffect(() => {
		if (near) shares.more();
	}, [near]);
	return (
		<div class="shelf-more" ref={ref} aria-busy={!shares.failed}>
			{shares.failed && (
				<button type="button" class="btn small" onClick={shares.more}>
					<Icon name="refresh" size={14} />
					{t("editor.market_retry")}
				</button>
			)}
		</div>
	);
}

export const MoreShares = ({ shares }: { shares: Shares }) => (shares.next ? <NextPage key={shares.next} shares={shares} /> : null);

export const words = (i: SharedItem) => ({ name: i.title, text: `${i.title} ${i.summary ?? ""} ${i.author ?? ""} ${i.tags?.join(" ") ?? ""} ${i.slug}` });

export const count = (n = 0) => n.toLocaleString(locale(), { notation: n >= 10000 ? "compact" : "standard" });

export function Downloads({ n = 0 }: { n?: number }) {
	const text = t(n === 1 ? "editor.market_download_one" : "editor.market_downloads", { n: count(n) });
	return (
		<span title={text} role="img" aria-label={text}>
			<Icon name="download" size={14} />
			{count(n)}
		</span>
	);
}

export const Tags = ({ list }: { list?: string[] }) =>
	list?.length ? (
		<ul class="share-tags" aria-label={t("hub.html_tags")}>
			{list.map((tag) => (
				<li key={tag}>{tag}</li>
			))}
		</ul>
	) : null;

export function ShareMeta({ item }: { item: SharedItem }) {
	const rated = item.rating && item.ratings ? { n: item.rating.toLocaleString(locale()), count: count(item.ratings) } : null;
	return (
		<p class="mk-meta share-meta">
			<Downloads n={item.downloads} />
			{rated && (
				<span title={t("editor.share_rating", rated)} role="img" aria-label={t("editor.share_rating", rated)}>
					<Icon name="star-fill" size={14} />
					{rated.n} ({rated.count})
				</span>
			)}
			{item.url?.startsWith("https://") && (
				<a href={item.url} target="_blank" rel="noopener noreferrer" aria-label={`${t("editor.market_see_site")}: ${item.title}`}>
					{t("editor.market_see_site")}
					<Icon name="external" size={14} />
				</a>
			)}
		</p>
	);
}

export function ShelfSearch({ kind, label, value, onChange }: { kind: Kind; label: string; value: string; onChange: (v: string) => void }) {
	return (
		<div class="shelf-find" role="search">
			<div class="mk-search">
				<Icon name="search" size={18} />
				<input type="search" value={value} spellcheck={false} autoComplete="off" aria-label={label} placeholder={label} onInput={(e) => onChange(e.currentTarget.value)} />
			</div>
			<ShelfRefresh kind={kind} />
		</div>
	);
}

export function SortBy({ value, onChange }: { value: Sort; onChange: (v: Sort) => void }) {
	return (
		<div class="segmented small share-sort" role="group" aria-label={t("editor.share_sort")}>
			{(["new", "popular"] as const).map((s) => (
				<button type="button" key={s} class={value === s ? "on" : ""} aria-pressed={value === s} onClick={() => onChange(s)}>
					{t(`editor.share_sort_${s}`)}
				</button>
			))}
		</div>
	);
}
