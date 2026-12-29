import { signal } from "@preact/signals";
import { useState } from "preact/hooks";
import { locale, t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { restartAndOpen } from "../../core/server";
import { api, say, state } from "../../core/store";
import { Markdown } from "../../widgets/Markdown";
import { Logo } from "./Market";
import { Modal } from "../ui";
import { updateSharedTheme } from "../themes/themeState";
import { updateSharedWidget } from "../library/WidgetStore";

type ExtensionUpdate = {
	slug: string;
	title: string;
	url: string;
	logo?: string | null;
	author: { name: string };
	from: string;
	to: { tag: string; version: string; notes?: string; published_at?: string };
	notice?: { level: string; text: string } | null;
};
type ShareUpdate = {
	slug: string;
	kind: "theme" | "widget";
	title: string;
	author: string;
	url: string;
	from: number;
	to: number;
	updatedAt: string;
	changes?: string | null;
	targets: string[];
};
type Item = {
	key: string;
	title: string;
	author: string;
	url: string;
	versions: string;
	date?: string;
	notes?: string | null;
	notice?: string;
	logo?: string | null;
	icon?: string;
	/** Resolves to true when the new version only loads after a restart. */
	install: () => Promise<boolean>;
};
type Step = "waiting" | "busy" | "done" | "restart" | "failed";

const LATER = "dashhub-extension-updates-later";

const fromStore = (u: ExtensionUpdate): Item => ({
	key: `${u.slug}@${u.to.tag}`,
	title: u.title,
	author: u.author?.name ?? "",
	url: u.url,
	versions: t("editor.ext_updates_versions", { from: u.from.replace(/^v/, ""), to: u.to.version }),
	date: u.to.published_at,
	notes: u.to.notes,
	notice: u.notice?.text,
	logo: u.logo,
	install: async () => (await api<{ restart?: boolean }>("POST", "/api/admin/market/install", { slug: u.slug, tag: u.to.tag })).restart !== false,
});

const fromShare = (u: ShareUpdate): Item => ({
	key: `${u.kind}:${u.slug}@${u.to}`,
	title: u.title,
	author: u.author ?? "",
	url: u.url,
	versions: `${t(u.kind === "theme" ? "editor.share_update_theme" : "editor.share_update_widget")} · ${t("editor.share_update_revisions", { from: u.from, to: u.to })}`,
	date: u.updatedAt,
	notes: u.changes,
	icon: u.kind === "theme" ? "palette" : "grid",
	install: async () => {
		await (u.kind === "theme" ? updateSharedTheme : updateSharedWidget)(u.slug, u.targets);
		return false;
	},
});

const extensions = () => (state.value.extension_updates ?? []) as ExtensionUpdate[];
const pending = () => [...((state.value.share_updates ?? []) as ShareUpdate[]).map(fromShare), ...extensions().map(fromStore)];
export const updateCount = () => pending().length;

// What was updated here stays listed: the server drops an update from its list as soon as it is installed.
const steps = signal<Record<string, { item: Item; step: Step }>>({});
const mark = (item: Item, step: Step) => (steps.value = { ...steps.value, [item.key]: { item, step } });
const running = () => Object.values(steps.value).some((s) => s.step === "busy" || s.step === "waiting");

function listed() {
	const now = pending();
	const over = Object.values(steps.value).filter((s) => s.step !== "failed" && !now.some((i) => i.key === s.item.key));
	return [...now, ...over.map((s) => s.item)];
}

async function updateAll(items: Item[]) {
	if (running()) return;
	for (const item of items) mark(item, "waiting");
	for (const item of items) {
		mark(item, "busy");
		await item.install().then(
			(restart) => mark(item, restart ? "restart" : "done"),
			() => mark(item, "failed")
		);
	}
}

const waitsForRestart = () => Object.values(steps.value).some((s) => s.step === "restart");

const RestartButton = () => (
	<button type="button" class="btn primary" onClick={() => restartAndOpen("/edit").catch((e) => say(e.message))}>
		{t("editor.market_restart")}
	</button>
);

function UpdateAct({ item }: { item: Item }) {
	const step = steps.value[item.key]?.step;
	if (step === "done" || step === "restart")
		return (
			<span class="mk-have upd-done" role="status">
				<Icon name="check" size={16} />
				{t("editor.ext_update_finished")}
			</span>
		);
	const busy = step === "busy" || step === "waiting";
	return (
		<button type="button" class="btn small" disabled={busy || running()} onClick={() => void updateAll([item])} aria-label={`${t("editor.share_update_one")} ${item.title}`}>
			{t(step === "busy" ? "editor.ext_updates_updating" : step === "failed" ? "editor.market_retry" : "editor.share_update_one")}
		</button>
	);
}

function Row({ item }: { item: Item }) {
	const step = steps.value[item.key]?.step;
	const date = item.date ? new Date(item.date) : null;
	return (
		<li class="mk-row upd-row" aria-busy={step === "busy"}>
			<Logo src={item.logo} name={item.title} icon={item.icon} />
			<div class="mk-main">
				<p class="mk-name">
					<strong>{item.title}</strong>
					{item.author && <span class="mk-by">{t("editor.market_by", { name: item.author })}</span>}
				</p>
				<p class="mk-meta">
					<span class="upd-versions">{item.versions}</span>
					{date && !isNaN(+date) && <time dateTime={item.date}>{date.toLocaleDateString(locale(), { dateStyle: "medium" })}</time>}
					<a href={item.url} target="_blank" rel="noopener noreferrer">
						{t("editor.market_view")}
					</a>
				</p>
			</div>
			<div class="mk-acts">
				<UpdateAct item={item} />
			</div>
			{(step === "failed" || step === "restart" || item.notice || item.notes) && (
				<div class="upd-more">
					{step === "failed" && (
						<p class="hint warn" role="alert">
							{t("editor.ext_updates_failed_one")}
						</p>
					)}
					{step === "restart" && (
						<p class="hint warn" role="status">
							{t("editor.ext_updates_done")}
						</p>
					)}
					{item.notice && (
						<p class="mk-note" role="note">
							<Icon name="alert" size={16} />
							{t("editor.market_notice", { text: item.notice })}
						</p>
					)}
					{item.notes && (
						<details>
							<summary>{t("editor.share_update_changes").replace(/\s*[:：]\s*$/, "")}</summary>
							<Markdown text={item.notes} links />
						</details>
					)}
				</div>
			)}
		</li>
	);
}

const Rows = ({ items }: { items: Item[] }) => (
	<ul class="mk-list">
		{items.map((item) => (
			<Row key={item.key} item={item} />
		))}
	</ul>
);

const Disclaimer = () => (
	<p class="hint" role="note">
		{t("editor.ext_updates_disclaimer")}
	</p>
);

function UpdateAllButton() {
	const items = pending();
	if (!items.length) return null;
	return (
		<button type="button" class="btn primary" disabled={running()} onClick={() => void updateAll(items)}>
			{t(running() ? "editor.ext_updates_updating" : "editor.ext_updates_update_all")}
		</button>
	);
}

/** The update of one installed extension, in its own page. */
export function ExtensionUpdate({ slug }: { slug: string }) {
	const [checking, setChecking] = useState(false);
	const [checked, setChecked] = useState(false);
	const found = listed().find((i) => i.key.startsWith(`${slug}@`));
	const check = async () => {
		setChecking(true);
		await api("POST", "/api/admin/market/updates", { slug }).then(
			() => setChecked(true),
			() => say(t("editor.ext_check_failed"))
		);
		setChecking(false);
	};
	if (found)
		return (
			<>
				<Rows items={[found]} />
				{steps.value[found.key]?.step === "restart" && <RestartButton />}
				<Disclaimer />
			</>
		);
	return (
		<div class="ext-update">
			{checked && (
				<p class="hint" role="status">
					{t("editor.ext_up_to_date")}
				</p>
			)}
			<button type="button" class="btn" disabled={checking} onClick={check}>
				{t(checking ? "editor.ext_checking" : "editor.ext_check_updates")}
			</button>
		</div>
	);
}

export function UpdatesPane() {
	const items = listed();
	const waiting = pending().length;
	const [checking, setChecking] = useState(false);
	const [checked, setChecked] = useState(false);
	const [error, setError] = useState("");
	const check = async () => {
		setChecking(true);
		setError("");
		await api("POST", "/api/admin/market/updates", {}).then(
			() => setChecked(true),
			() => setError(t("editor.ext_check_failed"))
		);
		setChecking(false);
	};
	return (
		<div class="ext-detail mk">
			<header class="ext-head">
				<span class="lib-key">
					<Icon name={waiting ? "download" : "check"} size={24} />
				</span>
				<div class="ext-title">
					<h3>{t(waiting ? "hub.ext_updates_title" : "editor.ext_tab_updates")}</h3>
					<p role="status">{t(waiting ? "editor.ext_updates_ready" : checked && !items.length ? "editor.ext_updates_checked" : "editor.ext_updates_none")}</p>
				</div>
				<div class="row">
					<button type="button" class="btn" disabled={checking || running()} onClick={check}>
						<Icon name="refresh" size={16} />
						{t(checking ? "editor.ext_checking" : "editor.ext_updates_check")}
					</button>
					{waitsForRestart() && !waiting ? <RestartButton /> : <UpdateAllButton />}
				</div>
			</header>
			{error && (
				<p class="hint warn" role="alert">
					{error}
				</p>
			)}
			{items.length > 0 && <Rows items={items} />}
			{waiting > 0 && <Disclaimer />}
		</div>
	);
}

export function ExtensionUpdates() {
	const key = pending()
		.map((i) => i.key)
		.join(",");
	const [later, setLater] = useState(() => sessionStorage.getItem(LATER));
	// Open until it is closed: the last update leaves nothing pending, and its result still has to be read.
	const [started, setStarted] = useState(false);
	if (!started && (!key || later === key)) return null;
	const close = () => {
		sessionStorage.setItem(LATER, key);
		setLater(key);
		setStarted(false);
	};
	return (
		<Modal
			title={t("editor.ext_updates_title")}
			onClose={close}
			footer={
				<>
					<button type="button" class={key || waitsForRestart() ? "btn" : "btn primary"} onClick={close}>
						{t(key || waitsForRestart() ? "editor.ext_updates_later" : "hub.close")}
					</button>
					{waitsForRestart() && !key ? <RestartButton /> : <UpdateAllButton />}
				</>
			}>
			<div class="mk upd-modal" onClickCapture={() => setStarted(true)}>
				<p>{t(key ? "editor.ext_updates_ready" : "editor.ext_updates_none")}</p>
				<Rows items={listed()} />
				{key && <Disclaimer />}
			</div>
		</Modal>
	);
}
