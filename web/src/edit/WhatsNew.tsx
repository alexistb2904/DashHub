import { useEffect, useState } from "preact/hooks";
import { ANCHORS, POPOVERS } from "../core/engine";
import { t } from "../core/i18n";
import { Icon } from "../core/icons";
import { Logo } from "../core/logo";
import { api } from "../core/store";
import { DISCORD, FeedbackInbox, MAX_MESSAGE, refreshFeedback } from "./FeedbackInbox";
import { Group, Modal, Setting } from "./ui";

const ENDPOINT = "/api/admin/whatsnew";
const REPO = "https://github.com/alexistb2904/DashHub";

type News = { show: boolean; version: string; sections: { title: string; items: string[] }[]; url: string };

export function engine() {
	const names = (navigator.userAgent.match(/(AppleWebKit|Chrome|Firefox|Version|Edg)\/[\d.]+/g) ?? []).map((part) => part.replace("/", " "));
	const can = (ok: boolean, what: string) => (ok ? what : `no ${what}`);
	return [...names, can(POPOVERS, "popover"), can(ANCHORS, "anchors")].join(", ");
}

function StarLink({ primary }: { primary?: boolean }) {
	return (
		<a class={`btn${primary ? " primary" : ""}`} href={REPO} target="_blank" rel="noopener noreferrer">
			<Icon name="star" size={16} />
			{t("updates.star")}
			<Icon name="external" size={14} />
		</a>
	);
}

export function StarProject() {
	return (
		<Group>
			<Setting id="star" label={t("updates.star_title")} hint={t("updates.star_ask")}>
				<StarLink />
			</Setting>
		</Group>
	);
}

export function Suggest() {
	const [text, setText] = useState("");
	const [busy, setBusy] = useState(false);
	const [sent, setSent] = useState(false);
	const [error, setError] = useState("");

	if (sent)
		return (
			<div>
			<p class="wn-sent" role="status">
				<Icon name="check" size={16} />
				{t("updates.suggest_sent")}
			</p>
			<FeedbackInbox />
			</div>
		);

	const send = async (e: Event) => {
		e.preventDefault();
		setBusy(true);
		setError("");
		try {
			await api("POST", "/api/admin/feedback", { text, web: engine() });
			setSent(true);
			void refreshFeedback().catch(() => {});
		} catch (err) {
			setError((err as Error).message);
		} finally {
			setBusy(false);
		}
	};

	return (
		<form class="wn-form" onSubmit={send}>
			<label class="field">
				<span class="label">{t("updates.suggest_label")}</span>
				<textarea rows={4} maxLength={MAX_MESSAGE} value={text} placeholder={t("updates.suggest_placeholder")} onInput={(e) => setText(e.currentTarget.value)} />
			</label>
			<p class="hint">{t("updates.suggest_hint")} {t("updates.feedback_privacy")}</p>
			{error && (
				<p class="hint warn" role="alert">
					{error}
				</p>
			)}
			<div class="wn-actions">
				<button type="submit" class="btn primary" disabled={busy || !text.trim()}>
					<Icon name="send" size={16} />
					{t("updates.suggest_send")}
				</button>
				<FeedbackInbox />
				{error && (
					<a class="btn" href={DISCORD} target="_blank" rel="noreferrer">
						<Icon name="discord" size={16} />
						{t("settings.open_discord")}
						<Icon name="external" size={14} />
					</a>
				)}
			</div>
		</form>
	);
}

export function WhatsNew() {
	const [news, setNews] = useState<News | null>(null);

	useEffect(() => {
		let alive = true;
		api<News>("GET", ENDPOINT)
			.then((next) => {
				if (alive && next.show) setNews(next);
			})
			.catch(() => {});
		return () => {
			alive = false;
		};
	}, []);

	if (!news) return null;
	const close = () => {
		setNews(null);
		api("POST", ENDPOINT).catch(() => {});
	};

	return (
		<Modal title={t("updates.updated")} class="wn-modal" onClose={close}>
			<div class="wn">
				<header class="wn-head">
					<Logo size={76} />
					<div class="wn-head-text">
						<h3>{t("updates.now_on", { version: news.version })}</h3>
						<p>{t("updates.star_ask")}</p>
					</div>
					<StarLink primary />
				</header>
				<section class="wn-notes" aria-labelledby="wn-notes-title" tabIndex={0}>
					<h3 id="wn-notes-title">{t("updates.notes_for", { version: news.version })}</h3>
					{news.sections.length === 0 && <p class="hint">{t("updates.notes_unavailable")}</p>}
					{news.sections.map((section) => (
						<div key={section.title}>
							{section.title && <h4>{section.title}</h4>}
							<ul>
								{section.items.map((item) => (
									<li key={item}>{item}</li>
								))}
							</ul>
						</div>
					))}
					<a class="wn-full" href={news.url} target="_blank" rel="noopener noreferrer">
						{t("updates.full_notes")}
						<Icon name="external" size={14} />
					</a>
				</section>
				<div class="wn-side">
					<Suggest />
				</div>
			</div>
		</Modal>
	);
}
