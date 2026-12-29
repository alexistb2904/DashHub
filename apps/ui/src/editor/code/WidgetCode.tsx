import { signal } from "@preact/signals";
import { useEffect, useMemo, useRef, useState } from "preact/hooks";
import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { widgetFor } from "../../core/registry";
import { actionMeta, api, deck, enabledPlugins, say, type Action, type Widget } from "../../core/store";
import { actionLabels } from "../library/catalog";
import { addPreset, copyWidget, currentPage, dialog, fetchShare, findWidget, isDial, mutate, sized, spotUnder, uid, type ShareOrigin, type Spot } from "../model/model";
import { allWidgets } from "../../widgets/definitions";
import { blockedBy, ORIGIN } from "../../widgets/htmlIsolation";
import { keptAnswers, neededBy, newlyShared, readManifest, sharedPaths } from "../../widgets/htmlManifest";
import { Preview } from "./Code";
import { Requirements, systemWarning, unmet } from "./Requirements";
import { rank } from "../library/search";
import { MoreShares, ShareMeta, ShelfSearch, SortBy, Tags, useNear, useShares, words, type SharedItem, type Sort } from "../library/Shelf";
import { Modal } from "../controls/ui";

const MAX_BYTES = 256 * 1024;
const GESTURES = ["actions", "holdActions", "doubleActions", "leftActions", "rightActions"];

type Checked = { widget: Widget; review: string[]; missing: string[]; html: boolean; addresses: string[] };

// Where the pasted widget goes: a spot of the grid (a drop from the library) or a point of the screen (a right click).
export const pasteCode = signal<{ spot?: Spot; screen?: { x: number; y: number }; text?: string; share?: ShareOrigin } | null>(null);

export function parseCode(text: string): Record<string, any> | null {
	try {
		const code = JSON.parse(text);
		return code && typeof code === "object" && !Array.isArray(code) && "dashhub_widget" in code ? code : null;
	} catch {
		return null;
	}
}

async function writeClipboard(text: string) {
	try {
		await navigator.clipboard.writeText(text);
		return true;
	} catch {
		// Without a secure origin (the editor opened over http from another device) there is no clipboard API.
		const area = document.createElement("textarea");
		area.value = text;
		area.style.cssText = "position:fixed;opacity:0";
		document.body.append(area);
		area.select();
		const ok = document.execCommand("copy");
		area.remove();
		return ok;
	}
}

export async function copyWidgetCode(id: string, name: string) {
	const source = deck.value && findWidget(deck.value, id);
	if (!source || isDial(source)) return;
	const { desk: _, ...widget } = sized(id, source);
	copyWidget(id);
	try {
		const code = await api("POST", "/api/admin/widget-code/export", { widget, name });
		say(t((await writeClipboard(JSON.stringify(code, null, 2))) ? "editor.widget_code_copied" : "editor.widget_code_copy_failed"));
	} catch (e) {
		say((e as Error).message);
	}
}

function* walk(list?: Action[]): Generator<Action> {
	for (const a of Array.isArray(list) ? list : []) {
		if (!a || typeof a !== "object") continue;
		yield a;
		for (const key of ["then", "else", "actions"]) yield* walk(a[key]);
		for (const branch of a.branches ?? []) yield* walk(branch?.then);
		for (const button of a.buttons ?? []) yield* walk(button?.actions);
	}
}

export const readable = (id: string) => actionLabels.value.get(id) ?? actionMeta.value.get(id)?.label ?? allWidgets().find((m) => m.type === id)?.label ?? id;

export const originOf = (url: string) => {
	try {
		const origin = new URL(url.startsWith("//") ? `https:${url}` : url).origin;
		return ORIGIN.test(origin) ? origin : undefined;
	} catch {
		return undefined;
	}
};

// The list shows the site that gets approved: a name before an @, look-alike letters or an odd spelling would pass for another one.
const plainAddress = (url: string) => {
	const origin = originOf(url);
	const full = url.startsWith("//") ? `https:${url}` : url;
	if (!origin || (/^[\x21-\x7e]+$/.test(url) && full.toLowerCase().startsWith(origin) && /^(?:[/?#]|$)/.test(full.slice(origin.length)))) return url;
	const u = new URL(full);
	u.username = u.password = "";
	return u.href;
};

let probes = 0;
const probeId = (run: number, i: number) => `code-probe-${run}-${i}`;
const htmlIn = (w: Widget) => [w, ...((w.children as Widget[] | undefined) ?? [])].filter((x) => x.type === "html");
const asksFor = (w: Widget, permission: string) => readManifest(w.html ?? "").permissions.includes(permission);
const held = (w: Widget, key: string): string[] => (Array.isArray(w[key]) ? w[key].filter((p: unknown) => typeof p === "string") : []);

// The shared HTML runs in a hidden frame with no network at all for as long as the window is open. Every request the browser
// refuses is reported, however the code hid or built its address, and joins the list the owner approves.
function Probe({ w, run }: { w: Widget; run: number }) {
	const Html = widgetFor("html");
	return Html ? (
		<div class="widget-code-probe" aria-hidden="true" inert>
			{htmlIn(w).map((x, i) => (
				<Html key={probeId(run, i)} w={{ ...x, id: probeId(run, i), shared: true, anyway: true, allow: undefined, grants: undefined }} />
			))}
		</div>
	) : null;
}

function Summary({ code, out, addresses, probing }: { code: Record<string, any>; out: Checked; addresses: string[]; probing: boolean }) {
	const w = out.widget;
	const all = [w, ...(Array.isArray(w.children) ? w.children : [])];
	const actions = all.flatMap((x) => GESTURES.flatMap((k) => [...walk(x[k])])).filter((a) => a.do);
	const type = allWidgets().find((m) => m.type === w.type)?.label ?? w.type;
	return (
		<>
			<p class="auto-when">
				<b>{String(code.name || type).slice(0, 60)}</b> · {type}
			</p>
			{actions.length > 0 && (
				<section>
					<h4>{t("editor.widget_code_runs")}</h4>
					<span class="chips">
						{[...new Set(actions.map((a) => readable(a.do)))].map((label) => (
							<span key={label} class="chip">
								{label}
							</span>
						))}
					</span>
				</section>
			)}
			{out.review.length > 0 && (
				<section>
					<h4>{t("profiles.switched_off_until_you_check")}</h4>
					<ul class="import-review">
						{[...new Set(out.review)].map((id) => (
							<li key={id}>
								<Icon name="alert" size={14} />
								<span>{readable(id)}</span>
								<code dir="ltr">{id}</code>
							</li>
						))}
					</ul>
					<span class="hint">{t("editor.widget_code_review_hint")}</span>
				</section>
			)}
			{probing && (
				<p class="hint" aria-busy="true">
					{t("editor.widget_code_probing")}
				</p>
			)}
			{addresses.length > 0 ? (
				<section>
					<h4>{t("editor.widget_code_addresses")}</h4>
					<ul class="import-review widget-code-addresses">
						{addresses.map((url) => (
							<li key={url}>
								<Icon name="globe" size={14} />
								<code dir="ltr">{url}</code>
							</li>
						))}
					</ul>
					<span class="hint warn">{t("editor.widget_code_addresses_hint")}</span>
				</section>
			) : (
				out.html && (
					<p class="hint sd-note">
						<Icon name="shield" size={16} />
						<span>{t("editor.widget_code_html_note")}</span>
					</p>
				)
			)}
			{htmlIn(w).some((x) => asksFor(x, "webrtc")) && (
				<p class="hint sd-note">
					<Icon name="alert" size={16} />
					<span>{t("editor.widget_rtc_paste")}</span>
				</p>
			)}
		</>
	);
}

export function PasteCode() {
	const at = pasteCode.value!;
	const [text, setText] = useState(at.text ?? "");
	const [out, setOut] = useState<Checked | null>(null);
	const [error, setError] = useState("");
	const close = () => (pasteCode.value = null);
	useEffect(() => {
		if (at.text) return;
		navigator.clipboard
			?.readText?.()
			.then((clip) => parseCode(clip) && setText((now) => now || clip))
			.catch(() => {});
	}, []);
	const raw = text.trim();
	const code = raw ? parseCode(raw) : null;
	// Turning on an extension from here changes what the check says of the widget's actions.
	const on = [...enabledPlugins.value].sort().join();
	useEffect(() => {
		setOut(null);
		setError("");
		if (!raw) return;
		if (new Blob([raw]).size > MAX_BYTES) return setError(t("editor.widget_code_too_large"));
		if (!code) return setError(t("editor.widget_code_not_code"));
		const ask = new AbortController();
		const timer = setTimeout(
			() =>
				api<Checked>("POST", "/api/admin/widget-code/check", { code: raw }, ask.signal)
					.then(setOut)
					.catch((e) => !ask.signal.aborted && setError((e as Error).message)),
			200
		);
		return () => {
			clearTimeout(timer);
			ask.abort();
		};
	}, [raw, on]);
	const [probing, setProbing] = useState(false);
	const run = useMemo(() => ++probes, [out]);
	useEffect(() => {
		if (!out || !htmlIn(out.widget).length) return;
		setProbing(true);
		const done = setTimeout(() => setProbing(false), 3000);
		return () => {
			clearTimeout(done);
			const { ...rest } = blockedBy.peek();
			htmlIn(out.widget).forEach((_, i) => delete rest[probeId(run, i)]);
			blockedBy.value = rest;
		};
	}, [out]);
	const tried = out ? htmlIn(out.widget).flatMap((_, i) => blockedBy.value[probeId(run, i)] ?? []) : [];
	const addresses = [...new Set([...(out?.addresses ?? []), ...tried].map(plainAddress))];
	const needs: string[] = Array.isArray(code?.needs) ? code!.needs.filter((id: unknown) => typeof id === "string") : [];
	const required = out ? [...out.missing, ...htmlIn(out.widget).flatMap(neededBy)] : needs;
	const html = !!out && htmlIn(out.widget).length > 0;
	const [warned, setWarned] = useState(false);
	// An address that shows up after the warning asks again: nothing is approved that was not on the list when it was confirmed.
	useEffect(() => setWarned(false), [out, addresses.join("\n")]);
	const add = () => {
		if (!out) return;
		if (html && !warned) return setWarned(true);
		const w = out.widget;
		// Adding past the list is the owner's trust in those origins, and in them only: the policy of the frame refuses any other.
		const allow = [...new Set(addresses.map(originOf).filter((o): o is string => !!o))];
		if (allow.length) for (const x of htmlIn(w)) x.allow = allow;
		if (at.share && text === at.text) for (const x of [w, ...((w.children as Widget[] | undefined) ?? [])]) x.share = at.share;
		const spot = at.spot ?? (at.screen && spotUnder.find?.(at.screen.x, at.screen.y, w.w, w.h));
		close();
		addPreset(w, spot ? { x: spot.x, y: spot.y, mid: spot.mid } : undefined);
	};
	return (
		<Modal
			title={t("editor.widget_code_paste_title")}
			class="widget-code"
			onClose={close}
			footer={
				<>
					<span class="spacer" />
					<button type="button" class="btn ghost" onClick={close}>
						{t("profiles.cancel")}
					</button>
					<button type="button" class="btn primary" disabled={!out || probing} onClick={add}>
						<Icon name="plus" size={14} />
						{t(warned ? "editor.widget_html_add_anyway" : addresses.length ? "editor.widget_code_add_trusted" : "editor.widget_code_add")}
					</button>
				</>
			}>
			<textarea
				class="widget-code-text"
				dir="ltr"
				rows={8}
				spellcheck={false}
				value={text}
				placeholder={t("editor.widget_code_placeholder")}
				aria-label={t("editor.widget_code_label")}
				onInput={(e) => setText(e.currentTarget.value)}
			/>
			<span class="hint">{t("editor.widget_code_hint")}</span>
			{error && (
				<p class="hint warn" role="alert">
					{error}
				</p>
			)}
			{out && code && <Summary code={code} out={out} addresses={addresses} probing={probing} />}
			{warned && <HtmlWarning />}
			{out && <Probe w={out.widget} run={run} />}
			{out &&
				[...new Set(htmlIn(out.widget).map((x) => systemWarning(x, currentPage()?.machine)))].filter(Boolean).map((text) => (
					<p key={text} class="hint sd-note">
						<Icon name="computer" size={16} />
						<span>{text}</span>
					</p>
				))}
			{unmet(required) && (
				<section>
					<h4>{t("hub.html_needs")}</h4>
					<Requirements ids={required} leave={close} />
					<span class="hint">{t("profiles.missing_hint")}</span>
				</section>
			)}
		</Modal>
	);
}

function HtmlWarning() {
	return (
		<p class="hint warn widget-html-warning" role="alert">
			<Icon name="alert" size={16} />
			<span>{t("editor.widget_html_warning")}</span>
		</p>
	);
}

export function SharedNotice({ w, onChange }: { w: Widget; onChange: (patch: Record<string, unknown>) => void }) {
	const [sure, setSure] = useState(false);
	const allowed: string[] = Array.isArray(w.allow) ? w.allow.filter((o: unknown) => typeof o === "string" && ORIGIN.test(o)) : [];
	const refused = [...new Set((blockedBy.value[w.id] ?? []).map(originOf).filter((o): o is string => !!o && !allowed.includes(o)))];
	useEffect(() => setSure(false), [w.id, refused.join(" ")]);
	const reads = w.type === "html" && w.shared ? sharedPaths(w).shared : [];
	const rtc = w.type === "html" && w.shared && asksFor(w, "webrtc") ? (held(w, "grants").includes("webrtc") ? "on" : held(w, "refused").includes("webrtc") ? "off" : "ask") : null;
	const answer = (allow: boolean) => {
		const without = (key: string, add: boolean) => [...held(w, key).filter((p) => p !== "webrtc"), ...(add ? ["webrtc"] : [])];
		const kept = (list: string[]) => (list.length ? list : undefined);
		onChange({ grants: kept(without("grants", allow)), refused: kept(without("refused", !allow)) });
	};
	return (
		<>
			{w.type === "html" && w.shared && (
				<div class="hint sd-note widget-origins">
					<Icon name="shield" size={16} />
					<span>{t(allowed.length ? "editor.widget_shared_origins" : "editor.widget_shared_offline")}</span>
					{allowed.length > 0 && (
						<ul class="import-review widget-code-addresses">
							{allowed.map((o) => (
								<li key={o}>
									<Icon name="globe" size={14} />
									<code dir="ltr">{o}</code>
								</li>
							))}
						</ul>
					)}
					{reads.length > 0 && (
						<>
							<span>{t("editor.widget_shared_reads")}</span>
							<ul class="import-review widget-code-addresses">
								{reads.map((p) => (
									<li key={p}>
										<Icon name="eye" size={14} />
										<code dir="ltr">{p}</code>
									</li>
								))}
							</ul>
						</>
					)}
					{refused.length > 0 && (
						<>
							<span>{t("editor.widget_blocked")}</span>
							<ul class="import-review widget-code-addresses">
								{refused.map((o) => (
									<li key={o}>
										<Icon name="alert" size={14} />
										<code dir="ltr">{o}</code>
									</li>
								))}
							</ul>
							<button type="button" class={`btn small${sure ? " danger" : ""}`} onClick={() => (sure ? onChange({ allow: [...allowed, ...refused] }) : setSure(true))}>
								{t(sure ? "editor.confirm_q" : "editor.widget_allow_these")}
							</button>
						</>
					)}
					{rtc && (
						<span class="widget-rtc">
							<span>{t(`editor.widget_rtc_${rtc}`)}</span>
							{rtc !== "on" && (
								<button type="button" class="btn small" onClick={() => answer(true)}>
									{t("editor.widget_review_allow")}
								</button>
							)}
							{rtc !== "off" && (
								<button type="button" class="btn small ghost" onClick={() => answer(false)}>
									{t(rtc === "on" ? "editor.widget_rtc_stop" : "access.not_now")}
								</button>
							)}
						</span>
					)}
				</div>
			)}
			{w.review && (
				<div class="hint sd-note">
					<Icon name="shield" size={16} />
					<span>{t("editor.widget_review_note")}</span>
					<button type="button" class="btn small" onClick={() => onChange({ review: undefined })}>
						{t("editor.widget_review_allow")}
					</button>
				</div>
			)}
		</>
	);
}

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
	const shown = find ? rank(find, items.map((item) => ({ ...words(item), item }))).map((x) => x.item) : items;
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
