import { signal } from "@preact/signals";
import { useEffect, useState } from "preact/hooks";
import { t } from "../core/i18n";
import { Icon } from "../core/icons";
import { allWidgets } from "../core/registry";
import { actionMeta, api, deck, plugins, say, type Action, type Widget } from "../core/store";
import { actionLabels } from "./catalog";
import { addPreset, copyWidget, dialog, findWidget, isDial, spotUnder, stackOf, storeSlug, type Spot } from "./model";
import { Preview } from "./Code";
import { Modal } from "./ui";

const MAX_BYTES = 256 * 1024;
const GESTURES = ["actions", "holdActions", "doubleActions", "leftActions", "rightActions"];

type Checked = { widget: Widget; review: string[]; missing: string[]; html: boolean };

// Where the pasted widget goes: a spot of the grid (a drop from the library) or a point of the screen (a right click).
export const pasteCode = signal<{ spot?: Spot; screen?: { x: number; y: number }; text?: string } | null>(null);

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
	const stack = stackOf(deck.value!, id);
	copyWidget(id);
	try {
		const code = await api("POST", "/api/admin/widget-code/export", { widget: stack ? { ...source, w: stack.w, h: stack.h } : source, name });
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

const readable = (id: string) => actionLabels.value.get(id) ?? actionMeta.value.get(id)?.label ?? allWidgets().find((m) => m.type === id)?.label ?? id;
const pluginName = (id: string) => plugins.value.find((p) => p.id === id)?.name ?? id;

function Summary({ code, out }: { code: Record<string, any>; out: Checked }) {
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
			{out.html && (
				<p class="hint sd-note">
					<Icon name="shield" size={16} />
					<span>{t("editor.widget_code_html_note")}</span>
				</p>
			)}
		</>
	);
}

function Missing({ ids, close }: { ids: string[]; close: () => void }) {
	if (!ids.length) return null;
	return (
		<section>
			<h4>{t("profiles.missing_extensions")}</h4>
			<ul class="import-review">
				{ids.map((id) => (
					<li key={id}>
						<Icon name="puzzle" size={14} />
						<span>{pluginName(id)}</span>
						<button
							type="button"
							class="btn small"
							onClick={() => {
								close();
								storeSlug.value = id;
								dialog.value = "plugins";
							}}>
							{t("editor.lib_open_store")}
						</button>
					</li>
				))}
			</ul>
			<span class="hint">{t("profiles.missing_hint")}</span>
		</section>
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
	}, [raw]);
	const needs: string[] = Array.isArray(code?.needs) ? code!.needs.filter((id: unknown) => typeof id === "string") : [];
	const missing = out ? out.missing : needs.filter((id) => !plugins.value.some((p) => p.id === id && p.enabled));
	const add = () => {
		if (!out) return;
		const w = out.widget;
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
					<button type="button" class="btn primary" disabled={!out} onClick={add}>
						<Icon name="plus" size={14} />
						{t("editor.widget_code_add")}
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
			{out && code && <Summary code={code} out={out} />}
			<Missing ids={missing} close={close} />
		</Modal>
	);
}

export function SharedNotice({ w, onChange }: { w: Widget; onChange: (patch: Record<string, unknown>) => void }) {
	const [sure, setSure] = useState(false);
	useEffect(() => setSure(false), [w.id]);
	return (
		<>
			{w.type === "html" && w.shared && (
				<div class="hint sd-note">
					<Icon name="shield" size={16} />
					<span>{t("editor.widget_shared_offline")}</span>
					<button type="button" class={`btn small${sure ? " danger" : ""}`} onClick={() => (sure ? onChange({ shared: undefined }) : setSure(true))}>
						{t(sure ? "editor.confirm_q" : "editor.widget_allow_network")}
					</button>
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

// ---- Widget store

type SharedWidget = { slug: string; title: string; summary?: string; author?: string; flags?: { html?: boolean; runs?: boolean; risky?: boolean } | null; preview?: { icon?: string; label?: string; w?: number; h?: number } };

// The list comes through the DashHub server, which keeps it a few minutes. A widget's code is only fetched for a preview, a copy or an add.
const sharedWidgets = signal<SharedWidget[] | "failed" | null>(null);
let widgetsAsked = 0;
function loadSharedWidgets() {
	if (Date.now() - widgetsAsked < 60_000) return;
	widgetsAsked = Date.now();
	fetch("/api/admin/shares?kind=widget")
		.then((r) => (r.ok ? r.json() : Promise.reject()))
		.then(({ items, offline }: { items: SharedWidget[]; offline?: boolean }) => {
			if (offline) throw new Error();
			sharedWidgets.value = items;
		})
		.catch(() => {
			sharedWidgets.value = "failed";
		});
}

async function sharedCode(slug: string) {
	const r = await fetch(`/api/admin/shares/${encodeURIComponent(slug)}`);
	if (!r.ok) throw new Error(t("editor.widget_store_failed"));
	return JSON.stringify(await r.json(), null, 2);
}

function SharedCard({ item }: { item: SharedWidget }) {
	const [shown, setShown] = useState<Widget | "busy" | null>(null);
	const flags = item.flags ?? {};
	const fail = (e: unknown) => say((e as Error).message || t("editor.widget_store_failed"));
	const preview = async () => {
		if (shown) return setShown(null);
		setShown("busy");
		try {
			const out = await api<Checked>("POST", "/api/admin/widget-code/check", { code: await sharedCode(item.slug) });
			setShown({ ...out.widget, id: `store-${item.slug}`, x: 0, y: 0 });
		} catch (e) {
			setShown(null);
			fail(e);
		}
	};
	const add = async () => {
		try {
			const text = await sharedCode(item.slug);
			dialog.value = null;
			pasteCode.value = { text };
		} catch (e) {
			fail(e);
		}
	};
	const copy = async () => {
		try {
			say(t((await writeClipboard(await sharedCode(item.slug))) ? "editor.widget_store_copied" : "editor.widget_code_copy_failed"));
		} catch (e) {
			fail(e);
		}
	};
	return (
		<li class="widget-card">
			<div class="widget-card-head">
				<span class="lib-key">
					<Icon name={item.preview?.icon || "grid"} size={22} />
				</span>
				<span class="widget-card-text">
					<span class="look-name">{item.title}</span>
					<span class="hint">{item.author ? t("editor.market_by", { name: item.author }) : item.summary}</span>
				</span>
			</div>
			{(flags.html || flags.runs) && (
				<span class={`widget-card-flags${flags.risky ? " warn" : ""}`}>
					{flags.html && <span class="badge">{t("editor.widget_store_html")}</span>}
					{flags.runs && <span class="badge">{t("editor.widget_store_runs")}</span>}
				</span>
			)}
			{shown && shown !== "busy" && <Preview w={shown} />}
			<span class="widget-card-tools">
				<button type="button" class="btn small ghost" aria-busy={shown === "busy"} aria-expanded={!!shown && shown !== "busy"} onClick={preview}>
					<Icon name="eye" size={14} />
					{t("editor.widget_store_preview")}
				</button>
				<button type="button" class="btn small ghost" onClick={copy}>
					<Icon name="copy" size={14} />
					{t("editor.widget_store_copy")}
				</button>
				<button type="button" class="btn small primary" onClick={add}>
					<Icon name="plus" size={14} />
					{t("editor.widget_store_add")}
				</button>
			</span>
		</li>
	);
}

export function WidgetStore() {
	loadSharedWidgets();
	const list = sharedWidgets.value;
	return (
		<div class="look-store">
			<div class="look-store-bar">
				<p class="hint">{t("editor.widget_store_hint")}</p>
				<a class="btn small ghost" href="https://dashhub.alexistb.com/widgets" target="_blank" rel="noopener noreferrer">
					<Icon name="external" size={14} />
					{t("editor.widget_store_share")}
				</a>
			</div>
			<section class="mk-section" aria-busy={!list}>
				{list === "failed" ? (
					<p class="hint">{t("editor.widget_store_offline")}</p>
				) : list && !list.length ? (
					<p class="hint">{t("editor.widget_store_empty")}</p>
				) : (
					list && (
						<ul class="widget-cards">
							{list.map((item) => (
								<SharedCard key={item.slug} item={item} />
							))}
						</ul>
					)
				)}
			</section>
		</div>
	);
}
