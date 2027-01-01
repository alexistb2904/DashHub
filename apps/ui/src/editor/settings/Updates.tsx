import { useEffect, useState } from "preact/hooks";
import { locale, t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { Logo } from "../../core/logo";
import { api, say } from "../../core/store";
import { Markdown } from "../../widgets/Markdown";
import { dateTimeText } from "../format";
import { Switch } from "../ui";
import { usePolling } from "../usePolling";
import { reopen, settingsJump } from "./Settings";

const ENDPOINT = "/api/admin/updates";
const LATER = "dashhub-update-later";
const SERVER_GUIDE = "https://github.com/alexistb2904/DashHub/blob/main/docs/server/update.md";

type Status = "unsupported" | "idle" | "checking" | "up_to_date" | "available" | "downloading" | "ready" | "installing" | "error";
type View = {
	supported: boolean;
	reason: string;
	server?: boolean;
	bundle?: string;
	status: Status;
	automatic?: boolean;
	current?: string;
	latest?: string | null;
	notes?: string;
	downloaded?: number;
	total?: number;
	checked?: number | null;
	error?: string | null;
};

const STATUS: Record<Status, string> = {
	unsupported: "updates.status_unsupported",
	idle: "updates.status_idle",
	checking: "updates.status_checking",
	up_to_date: "updates.status_up_to_date",
	available: "updates.status_available",
	downloading: "updates.status_downloading",
	ready: "updates.status_ready",
	installing: "updates.status_installing",
	error: "updates.status_error",
};
const REASON: Record<string, string> = {
	sources: "updates.reason_sources",
	development: "updates.reason_development",
	unmanaged: "updates.reason_unmanaged",
	config: "updates.reason_config",
	store: "updates.reason_store",
	starting: "updates.reason_starting",
};

function size(bytes: number) {
	const mb = bytes / 1024 ** 2;
	return new Intl.NumberFormat(locale(), { style: "unit", unit: "megabyte", unitDisplay: "short", maximumFractionDigits: 1 }).format(mb);
}

export function UpdateAsk() {
	const [view, setView] = useState<View | null>(null);
	const [later, setLater] = useState(() => sessionStorage.getItem(LATER));
	const [started, setStarted] = useState(false);
	const read = () =>
		api<View>("GET", ENDPOINT)
			.then(setView)
			.catch(() => {});
	usePolling(read, 3000);

	const version = view?.latest;
	if (!view?.supported || !version || later === version) return null;
	const busy = ["checking", "downloading", "installing"].includes(view.status);
	// With automatic updates the download starts by itself, so the card waits for its end.
	if (!started && (busy || (view.status === "available" && view.automatic))) return null;

	const close = () => {
		sessionStorage.setItem(LATER, version);
		setLater(version);
	};
	const install = () => {
		setStarted(true);
		api<View>("POST", ENDPOINT, { action: "install" })
			.then(setView)
			.catch((e) => say((e as Error).message));
	};
	const details = () => {
		settingsJump.value = { tab: "updates", id: "" };
		reopen("settings");
	};
	return (
		<div class="access-ask update-ask" role="status">
			<span class="access-ask-text">
				<b>{t("updates.status_available", { version })}</b>
				<span class="hint">
					{busy || view.status === "error"
						? t(STATUS[view.status], { version })
						: view.server
							? t("updates.server_how")
							: t("updates.ask_hint", { current: view.current ?? "" })}
				</span>
			</span>
			<div class="row">
				{view.server ? (
					<a class="btn primary" href={SERVER_GUIDE} target="_blank" rel="noopener noreferrer">
						{t("updates.server_guide")}
					</a>
				) : (
					<button type="button" class="btn primary" disabled={busy} onClick={install}>
						{t(view.status === "ready" ? "updates.restart" : "updates.update_now")}
					</button>
				)}
				<button type="button" class="btn ghost" onClick={details}>
					{t("updates.notes_for", { version })}
				</button>
			</div>
			<button type="button" class="mini" aria-label={t("editor.ext_updates_later")} title={t("editor.ext_updates_later")} onClick={close}>
				<Icon name="x" size={16} />
			</button>
		</div>
	);
}

export function Updates() {
	const [view, setView] = useState<View | null>(null);
	const [sending, setSending] = useState(false);

	useEffect(() => {
		let alive = true;
		let timer = 0;
		const poll = async () => {
			try {
				const next = await api<View>("GET", ENDPOINT);
				if (alive) setView(next);
			} catch {
				if (alive) setView(null);
			}
			if (alive) timer = window.setTimeout(poll, 1000);
		};
		void poll();
		return () => {
			alive = false;
			window.clearTimeout(timer);
		};
	}, []);

	const act = async (body: { action: "check" | "install" } | { action: "automatic"; value: boolean }) => {
		setSending(true);
		try {
			setView(await api<View>("POST", ENDPOINT, body));
		} catch (e) {
			say((e as Error).message);
		} finally {
			setSending(false);
		}
	};

	if (!view) return null;
	const version = view.latest ?? "";
	const busy = sending || ["checking", "downloading", "installing"].includes(view.status);
	const total = view.total ?? 0;
	const done = Math.min(view.downloaded ?? 0, total);
	const checked = view.checked ? dateTimeText(view.checked) : null;
	const admin = view.bundle === "deb" || view.bundle === "rpm";

	const offer = view.status === "available" || view.status === "ready";
	const status = view.supported ? t(STATUS[view.status] ?? STATUS.error, { version }) : t(REASON[view.reason] ?? STATUS.unsupported);
	const tone = offer ? " offer" : view.status === "error" ? " fail" : "";

	return (
		<div class="upd">
			<header class="upd-head">
				<Logo size={48} busy={busy && view.status !== "installing"} />
				<div class="upd-title">
					<h4>{t(view.server ? "updates.server_heading" : "updates.heading", { version: view.current || "—" })}</h4>
					<p class={`upd-status${tone}`} role="status">
						{status}
					</p>
					{view.supported && checked && view.status !== "checking" && <p class="hint">{t("updates.last_check", { time: checked })}</p>}
				</div>
				{view.supported && (
					<div class="upd-actions">
						{view.status !== "ready" && (
							<button type="button" class={offer ? "btn ghost" : "btn"} disabled={busy} onClick={() => void act({ action: "check" })}>
								<Icon name="refresh" size={16} />
								{t("updates.check")}
							</button>
						)}
						{offer && !view.server && (
							<button type="button" class="btn primary" disabled={busy} onClick={() => void act({ action: "install" })}>
								<Icon name="download" size={16} />
								{view.status === "ready" ? t("updates.restart") : t("updates.update_now")}
							</button>
						)}
					</div>
				)}
			</header>
			{view.status === "downloading" && total > 0 && (
				<div class="upd-progress">
					<div class="upd-bar" role="progressbar" aria-valuemin={0} aria-valuemax={total} aria-valuenow={done} aria-label={t("updates.status_downloading", { version })}>
						<span style={{ width: `${(done / total) * 100}%` }} />
					</div>
					<span class="hint">{t("updates.progress", { done: size(done), total: size(total) })}</span>
				</div>
			)}
			{view.error && (
				<p class="hint warn" role="alert">
					{view.error}
				</p>
			)}
			{admin && offer && <p class="hint">{t("updates.admin_password")}</p>}
			{view.server && offer && (
				<p class="hint">
					{t("updates.server_how")}{" "}
					<a href={SERVER_GUIDE} target="_blank" rel="noopener noreferrer">
						{t("updates.server_guide")}
					</a>
				</p>
			)}
			{view.supported && view.notes && (offer || view.status === "downloading") && (
				<section class="upd-notes" aria-labelledby="upd-notes-title">
					<h4 id="upd-notes-title">{t("updates.notes_for", { version })}</h4>
					<Markdown text={view.notes} links />
				</section>
			)}
			{view.supported && !view.server && (
				<div class="field inline upd-auto">
					<span class="label">{t("updates.automatic")}</span>
					<Switch checked={!!view.automatic} label={t("updates.automatic")} disabled={sending} onChange={(value) => void act({ action: "automatic", value })} />
				</div>
			)}
		</div>
	);
}
