import { useEffect, useMemo, useState } from "preact/hooks";
import { ANCHORS, POPOVERS } from "../../core/engine";
import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { Logo } from "../../core/logo";
import { api } from "../../core/store";
import { Blocks } from "../../widgets/Markdown";
import type { Block } from "../../widgets/parseMarkdown";
import { DISCORD, FeedbackInbox, MAX_MESSAGE, refreshFeedback } from "./FeedbackInbox";
import { type Media, mediaOf, releaseNotes } from "./releaseNotes";
import { Group, Modal, Setting } from "../ui";

const ENDPOINT = "/api/admin/whatsnew";
const REPO = "https://github.com/alexistb2904/DashHub";

type News = { show: boolean; version: string; notes: string; url: string };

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

export function Suggest({ brief }: { brief?: boolean }) {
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

	const privacy = (
		<p class="hint">
			{t("updates.suggest_hint")} {t("updates.feedback_privacy")}
		</p>
	);

	return (
		<form class="wn-form" onSubmit={send}>
			<label class="field">
				<span class="label">{t("updates.suggest_label")}</span>
				<textarea rows={4} maxLength={MAX_MESSAGE} value={text} placeholder={t("updates.suggest_placeholder")} onInput={(e) => setText(e.currentTarget.value)} />
			</label>
			{brief ? (
				<details class="wn-sends">
					<summary>
						{t("updates.report_text")}
						<Icon name="chevron-down" size={14} />
					</summary>
					{privacy}
				</details>
			) : (
				privacy
			)}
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

function Shot({ media: { src, alt, video, href } }: { media: Media }) {
	const [broken, setBroken] = useState(false);
	if (broken) return null;
	const lost = () => setBroken(true);
	if (video) return <video class="wn-shot" src={src} aria-label={alt || undefined} controls playsInline preload="metadata" onError={lost} />;
	const picture = <img class="wn-shot" src={src} alt={alt} onError={lost} />;
	return href ? (
		<a href={href} target="_blank" rel="noopener noreferrer">
			{picture}
		</a>
	) : (
		picture
	);
}

const Shots = ({ media }: { media: Media[] }) => (
	<>
		{media.map((one) => (
			<Shot key={one.src} media={one} />
		))}
	</>
);

const Text = ({ blocks }: { blocks: Block[] }) => (
	<div class="md">
		{blocks.map((block, i) => {
			const media = mediaOf(block);
			return media.length ? <Shots key={i} media={media} /> : <Blocks key={i} nodes={[block]} links />;
		})}
	</div>
);

export function WhatsNew() {
	const [news, setNews] = useState<News | null>(null);
	const notes = useMemo(() => releaseNotes(news?.notes ?? ""), [news]);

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
				<section class="wn-notes" aria-labelledby="wn-notes-title" tabIndex={0}>
					<header class="wn-head">
						<Logo size={44} />
						<h3 id="wn-notes-title">{t("updates.now_on", { version: news.version })}</h3>
					</header>
					{!news.notes && <p class="hint">{t("updates.notes_unavailable")}</p>}
					<div class="wn-text" lang="en">
						{notes.intro.length > 0 && (
							<div class="wn-intro">
								<Text blocks={notes.intro} />
							</div>
						)}
						<Shots media={notes.cover} />
						{notes.highlights.length > 0 && (
							<div class="wn-highlights">
								<Text blocks={notes.highlights} />
							</div>
						)}
						{notes.sections.map((section) => (
							<section key={section.title} class="wn-section">
								<h4>{section.title}</h4>
								<Text blocks={section.blocks} />
							</section>
						))}
					</div>
					<a class="wn-full" href={news.url} target="_blank" rel="noopener noreferrer">
						{t("updates.full_notes")}
						<Icon name="external" size={14} />
					</a>
				</section>
				<div class="wn-side">
					<div class="wn-star">
						<p>{t("updates.star_ask")}</p>
						<StarLink primary />
					</div>
					<Suggest brief />
				</div>
			</div>
		</Modal>
	);
}
