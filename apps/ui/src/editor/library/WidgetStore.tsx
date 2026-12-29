import { useEffect, useState } from "preact/hooks";
import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { api, say, type Widget } from "../../core/store";
import { dialog, fetchShare, mutate, uid, type ShareOrigin } from "../model";
import { keptAnswers, newlyShared } from "../../widgets/htmlManifest";
import { Preview } from "../code/Code";
import { htmlIn, HtmlWarning, pasteCode, writeClipboard, type Checked } from "../code/WidgetCode";
import { rank } from "../search";
import { MoreShares, ShareMeta, ShelfSearch, SortBy, Tags, useNear, useShares, words, type SharedItem, type Sort } from "./Shelf";

async function sharedCode(slug: string, preview = false) {
	const got = await fetchShare(slug, preview).catch(() => Promise.reject(new Error(t("editor.widget_store_failed"))));
	return { text: JSON.stringify(got.data, null, 2), share: got.share };
}

const HTML_CHOICES = ["allow", "denied", "settings", "paths", "transparent", "soundWhere", "anyway"];

// An update takes the new code and keeps where the widget sits, its size and what the owner chose for it.
function merged(old: Widget, fresh: Widget, share: ShareOrigin): Widget {
	const next: Widget = { ...fresh, id: old.id, x: old.x, y: old.y, w: old.w, h: old.h, share };
	if (old.machine) next.machine = old.machine;
	if (old.type === "html" && fresh.type === "html") {
		for (const key of HTML_CHOICES) if (old[key] !== undefined) next[key] = old[key];
		// The owner's actions stay as they are, none included: the widget's settings offer the new ones, an update never switches them on.
		next.actions = Array.isArray(old.actions) ? old.actions : [];
		// The owner agreed to what the old code read: a variable the new code newly names waits for them, like a new address does.
		const more = newlyShared(old, next);
		if (more.length) next.denied = [...(Array.isArray(next.denied) ? next.denied : []), ...more];
		Object.assign(next, keptAnswers(old, next.html ?? ""));
	}
	if (old.type === "stack" && fresh.type === "stack") {
		const kids: Widget[] = old.children ?? [];
		const theirs = kids.filter((c) => c.share?.slug === share.slug);
		next.children = [
			...((fresh.children ?? []) as Widget[]).map((c, i) => (theirs[i]?.type === c.type ? merged(theirs[i], c, share) : { ...c, id: uid(), share })),
			...kids.filter((c) => c.share?.slug !== share.slug),
		];
	}
	return next;
}

export async function updateSharedWidget(slug: string, targets: string[]) {
	const { data, share } = await fetchShare(slug);
	if (!share) throw new Error();
	const fresh = (await api<Checked>("POST", "/api/admin/widget-code/check", { code: data })).widget;
	const ids = new Set(targets);
	const mine = (w: Widget) => ids.has(w.id) && w.share?.slug === slug;
	mutate((d) => {
		for (const p of d.pages)
			p.widgets = p.widgets.map((w) => {
				if (mine(w)) return merged(w, fresh, share);
				// A stack never holds a stack: a new code that became one only replaces widgets placed on the page itself.
				if (w.children && fresh.type !== "stack") w.children = w.children.map((c: Widget) => (mine(c) ? merged(c, fresh, share) : c));
				return w;
			});
	}, true);
}

// Previews load as cards scroll into view, a few at a time, through the same check as a paste: shared HTML runs with no network and no actions.
const previews = new Map<string, Promise<Widget>>();
let loading = 0;
const waiting: (() => void)[] = [];
async function storePreview(slug: string) {
	if (!previews.has(slug)) {
		const run = (async () => {
			if (loading >= 3) await new Promise<void>((go) => waiting.push(go));
			loading++;
			try {
				const out = await api<Checked>("POST", "/api/admin/widget-code/check", { code: (await sharedCode(slug, true)).text });
				for (const x of htmlIn(out.widget)) x.anyway = true;
				return { ...out.widget, id: `store-${slug}`, x: 0, y: 0 };
			} finally {
				loading--;
				waiting.shift()?.();
			}
		})();
		previews.set(slug, run);
		run.catch(() => previews.delete(slug));
	}
	return previews.get(slug)!;
}

function SharedCard({ item }: { item: SharedItem }) {
	const [shown, setShown] = useState<Widget | "failed" | null>(null);
	const { ref: card, near, height } = useNear<HTMLLIElement>();
	const flags = item.flags ?? {};
	const fail = (e: unknown) => say((e as Error).message || t("editor.widget_store_failed"));
	useEffect(() => {
		if (!near || shown) return;
		let live = true;
		storePreview(item.slug).then(
			(w) => live && setShown(w),
			() => live && setShown("failed")
		);
		return () => {
			live = false;
		};
	}, [near, shown, item.slug]);
	const size = shown && shown !== "failed" ? shown : item.preview;
	const ratio = (size?.w ?? 2) / (size?.h ?? 2);
	const add = async () => {
		try {
			const { text, share } = await sharedCode(item.slug);
			dialog.value = null;
			pasteCode.value = { text, share };
		} catch (e) {
			fail(e);
		}
	};
	const [asking, setAsking] = useState(false);
	const copy = async () => {
		if (flags.html && !asking) return setAsking(true);
		setAsking(false);
		try {
			say(t((await writeClipboard((await sharedCode(item.slug)).text)) ? "editor.widget_store_copied" : "editor.widget_code_copy_failed"));
		} catch (e) {
			fail(e);
		}
	};
	// Far from the screen, a card only keeps its place.
	if (!near) return <li class="widget-card" ref={card} aria-label={item.title} style={{ height: height && `${height}px` }} />;
	return (
		<li class="widget-card" ref={card}>
			<div class="widget-card-stage">
				<div class="widget-card-preview" style={{ "--ratio": ratio }} aria-busy={!shown}>
					{shown && shown !== "failed" ? (
						<Preview w={shown} />
					) : (
						<span class="widget-card-stub">
							<Icon name={shown === "failed" ? "alert" : item.preview?.icon || "grid"} size={28} />
						</span>
					)}
				</div>
			</div>
			<div class="widget-card-text">
				<span class="look-name">{item.title}</span>
				{item.author && <span class="hint">{t("editor.market_by", { name: item.author })}</span>}
			</div>
			{item.summary && <p class="mk-sum">{item.summary}</p>}
			<div class="widget-card-labels">
				{(flags.html || !!flags.runs?.length) && (
					<span class={`widget-card-flags${flags.risky?.length ? " warn" : ""}`}>
						{flags.html && <span class="badge">{t("editor.widget_store_html")}</span>}
						{!!flags.runs?.length && <span class="badge">{t("editor.widget_store_runs")}</span>}
					</span>
				)}
				<Tags list={item.tags} />
			</div>
			<ShareMeta item={item} />
			{asking && <HtmlWarning />}
			<span class="widget-card-tools">
				{asking && (
					<button type="button" class="btn small ghost" onClick={() => setAsking(false)}>
						{t("profiles.cancel")}
					</button>
				)}
				<button type="button" class={`btn small ${asking ? "primary" : "ghost"}`} onClick={copy}>
					<Icon name="copy" size={14} />
					{t(asking ? "editor.widget_html_copy_anyway" : "editor.widget_store_copy")}
				</button>
				<button type="button" class="btn small primary" onClick={add}>
					<Icon name="plus" size={14} />
					{t("editor.widget_store_add")}
				</button>
			</span>
		</li>
	);
}

/** `query` comes from the search box of the panel it sits in. Without one, the store draws its own. */
export function WidgetStore({ query }: { query?: string }) {
	const [typed, setTyped] = useState("");
	const [sort, setSort] = useState<Sort>("new");
	const q = (query ?? typed).trim();
	const shares = useShares("widget", sort, q);
	const { items, find, loading, failed } = shares;
	const shown = find
		? rank(
				find,
				items.map((item) => ({ ...words(item), item }))
			).map((x) => x.item)
		: items;
	return (
		<div class="look-store">
			<p class="mk-warn" role="note">
				<Icon name="alert" size={16} />
				<span>{t("editor.widget_store_trust")}</span>
			</p>
			{query === undefined && <ShelfSearch kind="widget" label={t("editor.widget_shop_search")} value={typed} onChange={setTyped} />}
			<div class="look-store-bar">
				<SortBy value={sort} onChange={setSort} />
				<a class="btn small ghost" href="https://dashhub.alexistb.com/share?kind=widget" target="_blank" rel="noopener noreferrer">
					<Icon name="external" size={14} />
					{t("editor.widget_store_share")}
				</a>
			</div>
			<section class="mk-section" aria-busy={loading}>
				{failed && !items.length ? (
					<p class="hint">{t("editor.widget_store_offline")}</p>
				) : !loading && !items.length && !q ? (
					<p class="hint">{t("editor.widget_store_empty")}</p>
				) : !loading && !shown.length ? (
					<p class="hint" role="status">
						{t("editor.nothing_matches_query", { query: q })}
					</p>
				) : (
					<>
						<ul class="widget-cards">
							{shown.map((item) => (
								<SharedCard key={`${item.slug}:${item.revision}`} item={item} />
							))}
						</ul>
						<MoreShares shares={shares} />
					</>
				)}
			</section>
		</div>
	);
}
