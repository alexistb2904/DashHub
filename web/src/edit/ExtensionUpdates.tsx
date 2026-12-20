import { useState } from "preact/hooks";
import { t } from "../core/i18n";
import { Icon } from "../core/icons";
import { restartAndOpen } from "../core/server";
import { api, say, state } from "../core/store";
import { updateSharedTheme } from "./Themes";
import { Modal } from "./ui";
import { updateSharedWidget } from "./WidgetCode";

export type ExtensionUpdate = { slug: string; title: string; url: string; author: { name: string }; from: string; to: { tag: string; version: string } };
export type ShareUpdate = { slug: string; kind: "theme" | "widget"; title: string; author: string; url: string; from: number; to: number; updatedAt: string; changes?: string | null; targets: string[] };
type Outcome = { failed: string[]; any: boolean; shared: number };

const LATER = "dashhub-extension-updates-later";

export const extensionUpdates = () => (state.value.extension_updates ?? []) as ExtensionUpdate[];
export const shareUpdates = () => (state.value.share_updates ?? []) as ShareUpdate[];

const updateShare = (u: ShareUpdate) => (u.kind === "theme" ? updateSharedTheme : updateSharedWidget)(u.slug, u.targets);

// Widgets and themes need no restart, so they go first: a failed extension never holds them back.
async function installAll(list: ExtensionUpdate[], shares: ShareUpdate[]): Promise<Outcome> {
	const failed: string[] = [];
	let shared = 0;
	for (const u of shares) await updateShare(u).then(() => shared++, () => failed.push(u.title));
	for (const u of list) await api("POST", "/api/admin/market/install", { slug: u.slug, tag: u.to.tag }).catch(() => failed.push(u.title));
	return { failed, any: list.some((u) => !failed.includes(u.title)), shared };
}

function ShareItem({ u }: { u: ShareUpdate }) {
	const [busy, setBusy] = useState(false);
	const update = async () => {
		setBusy(true);
		await updateShare(u).then(
			() => say(t("editor.share_updates_done")),
			() => say(t("editor.ext_updates_failed_one"))
		);
		setBusy(false);
	};
	return (
		<li class="share-update">
			<strong>{u.title}</strong>
			<span class="hint">
				{t(u.kind === "theme" ? "editor.share_update_theme" : "editor.share_update_widget")} · {t("editor.market_by", { name: u.author ?? "" })} ·{" "}
				{t("editor.share_update_revisions", { from: u.from, to: u.to })}
			</span>
			{u.changes && (
				<p class="hint share-update-changes">
					<b>{t("editor.share_update_changes")}</b> {u.changes}
				</p>
			)}
			<span class="row">
				<a class="hint" href={u.url} target="_blank" rel="noopener noreferrer">
					{t("editor.market_view")}
				</a>
				<button type="button" class="btn small" disabled={busy} onClick={update}>
					{t(busy ? "editor.ext_updates_updating" : "editor.share_update_one")}
				</button>
			</span>
		</li>
	);
}

function UpdateList({ list, shares }: { list: ExtensionUpdate[]; shares: ShareUpdate[] }) {
	return (
		<ul class="ext-updates">
			{list.map((u) => (
				<li key={u.slug}>
					<strong>{u.title}</strong>
					<span class="hint">
						{t("editor.market_by", { name: u.author?.name ?? "" })} · {t("editor.ext_updates_versions", { from: u.from.replace(/^v/, ""), to: u.to.version })}
					</span>
					<a class="hint" href={u.url} target="_blank" rel="noopener noreferrer">
						{t("editor.market_view")}
					</a>
				</li>
			))}
			{shares.map((u) => (
				<ShareItem key={`share-${u.slug}`} u={u} />
			))}
		</ul>
	);
}

const intro = (list: ExtensionUpdate[], shares: ShareUpdate[]) =>
	t(list.length ? "editor.ext_updates_intro" : shares.length ? "editor.share_updates_intro" : "editor.ext_updates_none");

function Done({ done }: { done: Outcome }) {
	return (
		<>
			{done.any && <p role="status">{t("editor.ext_updates_done")}</p>}
			{!done.any && done.shared > 0 && <p role="status">{t("editor.share_updates_done")}</p>}
			{done.failed.length > 0 && (
				<p class="hint warn" role="alert">
					{t("editor.ext_updates_failed", { names: done.failed.join(", ") })}
				</p>
			)}
		</>
	);
}

const restart = () => restartAndOpen("/edit").catch((e) => say(e.message));

export function UpdatesPane() {
	const list = extensionUpdates();
	const shares = shareUpdates();
	const count = list.length + shares.length;
	const [busy, setBusy] = useState<"" | "check" | "update">("");
	const [checked, setChecked] = useState(false);
	const [error, setError] = useState("");
	const [done, setDone] = useState<Outcome | null>(null);
	const check = async () => {
		setBusy("check");
		setError("");
		try {
			await api("POST", "/api/admin/market/updates", {});
			setChecked(true);
		} catch {
			setError(t("editor.ext_check_failed"));
		} finally {
			setBusy("");
		}
	};
	const update = async () => {
		setBusy("update");
		setDone(await installAll(list, shares));
		setBusy("");
	};
	return (
		<div class="ext-detail">
			<header class="ext-head">
				<span class="lib-key">
					<Icon name="refresh" size={24} />
				</span>
				<div class="ext-title">
					<h3>{t("editor.ext_tab_updates")}</h3>
					<p>{intro(list, shares)}</p>
				</div>
			</header>
			{done ? <Done done={done} /> : count > 0 && <UpdateList list={list} shares={shares} />}
			{error && (
				<p class="hint warn" role="alert">
					{error}
				</p>
			)}
			{checked && !count && !error && (
				<p class="hint" role="status">
					{t("editor.ext_updates_checked")}
				</p>
			)}
			<div class="row">
				{done?.any ? (
					<button type="button" class="btn primary" onClick={restart}>
						{t("editor.market_restart")}
					</button>
				) : (
					<>
						{count > 0 && !done && (
							<button type="button" class="btn primary" disabled={!!busy} onClick={update}>
								{t(busy === "update" ? "editor.ext_updates_updating" : "editor.ext_updates_update_all")}
							</button>
						)}
						<button type="button" class="btn" disabled={!!busy} onClick={check}>
							{t(busy === "check" ? "editor.ext_checking" : "editor.ext_updates_check")}
						</button>
					</>
				)}
			</div>
			{count > 0 && (
				<p class="hint warn" role="note">
					{t("editor.ext_updates_disclaimer")}
				</p>
			)}
		</div>
	);
}

export function ExtensionUpdates() {
	const list = extensionUpdates();
	const shares = shareUpdates();
	const key = [...list.map((u) => `${u.slug}@${u.to.tag}`), ...shares.map((u) => `${u.kind}:${u.slug}@${u.to}`)].join(",");
	const [later, setLater] = useState(() => sessionStorage.getItem(LATER));
	const [busy, setBusy] = useState(false);
	const [done, setDone] = useState<Outcome | null>(null);
	if (!done && (!key || later === key)) return null;
	const close = () => {
		sessionStorage.setItem(LATER, key);
		setLater(key);
		setDone(null);
	};
	const update = async () => {
		setBusy(true);
		setDone(await installAll(list, shares));
		setBusy(false);
	};
	return (
		<Modal
			title={t("editor.ext_updates_title")}
			onClose={close}
			footer={
				done?.any ? (
					<button type="button" class="btn primary" onClick={restart}>
						{t("editor.market_restart")}
					</button>
				) : (
					<>
						<button type="button" class="btn" onClick={close}>
							{t("editor.ext_updates_later")}
						</button>
						{!done && (
							<button type="button" class="btn primary" disabled={busy} onClick={update}>
								{t(busy ? "editor.ext_updates_updating" : "editor.ext_updates_update_all")}
							</button>
						)}
					</>
				)
			}>
			{done ? (
				<Done done={done} />
			) : (
				<>
					<p>{intro(list, shares)}</p>
					<UpdateList list={list} shares={shares} />
					<p class="hint warn" role="note">
						{t("editor.ext_updates_disclaimer")}
					</p>
				</>
			)}
		</Modal>
	);
}
