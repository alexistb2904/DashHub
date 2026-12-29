import { signal } from "@preact/signals";
import { useEffect, useRef, useState } from "preact/hooks";
import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { api } from "../../core/store";
import { Modal } from "../ui";

export const DISCORD = "https://discord.gg/M5Wr5Np6JK";
export const MAX_MESSAGE = 1000;
const REDDIT = "https://www.reddit.com/r/DashHubApp";
const ENDPOINT = "/api/admin/feedback";

type Ticket = { id: number; text: string; sent: number; count: number; status: string; open: boolean; unread: boolean };
type Inbox = { tickets: Ticket[]; unread: number };
type Reply = { id: number; mine?: boolean; text: string; links: string[]; images: string[]; createdAt: string };
type Thread = { text: string; sent: number; status: string; open: boolean; closesAt?: string; replies: Reply[] };

/** Set before the suggestions open, to land in My feedback. */
export const inboxAsked = signal(false);
const inbox = signal<Inbox | null>(null);
let pending: Promise<Inbox> | null = null;
export function refreshFeedback() {
	if (pending) return pending;
	pending = api<Inbox>("GET", ENDPOINT)
		.then((next) => {
			inbox.value = next;
			return next;
		})
		.finally(() => {
			pending = null;
		});
	return pending;
}

export function FeedbackBadge() {
	useEffect(() => {
		const check = () => {
			if (!document.hidden) void refreshFeedback().catch(() => {});
		};
		check();
		document.addEventListener("visibilitychange", check);
		const handle = window.setInterval(check, 120_000);
		return () => {
			document.removeEventListener("visibilitychange", check);
			window.clearInterval(handle);
		};
	}, []);
	const count = inbox.value?.unread ?? 0;
	return count ? (
		<span class="feedback-badge" title={t("updates.feedback_unread")}>
			{count}
			<span class="sr-only"> {t("updates.feedback_unread")}</span>
		</span>
	) : null;
}

function safeLink(raw: string) {
	try {
		const link = new URL(raw);
		return link.protocol === "https:" && !link.username && !link.password ? link.href : null;
	} catch {
		return null;
	}
}

function ReplyText({ text }: { text: string }) {
	return (
		<p class="feedback-text">
			{text.split(/(https:\/\/[^\s<>"']+)/gi).map((part, i) => {
				const link = safeLink(part);
				return link ? (
					<a key={i} href={link} target="_blank" rel="noopener noreferrer">
						{part}
					</a>
				) : (
					part
				);
			})}
		</p>
	);
}

function stateOf(ticket: Ticket) {
	if (ticket.unread) return t("updates.feedback_unread");
	if (!ticket.open) return t("updates.feedback_closed");
	return ticket.status === "open" ? t("updates.feedback_waiting") : t("updates.feedback_replied");
}

function Answer({ id, onSent }: { id: number; onSent: () => void }) {
	const [text, setText] = useState("");
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState("");
	const send = async (e: Event) => {
		e.preventDefault();
		setBusy(true);
		setError("");
		try {
			await api("POST", `${ENDPOINT}/${id}`, { text });
			onSent();
		} catch (err) {
			setError((err as Error).message);
			setBusy(false);
		}
	};
	return (
		<form class="wn-form" onSubmit={send}>
			<label class="field">
				<span class="label">{t("updates.feedback_reply_label")}</span>
				<textarea rows={3} maxLength={MAX_MESSAGE} value={text} onInput={(e) => setText(e.currentTarget.value)} />
			</label>
			{error && (
				<p class="hint warn" role="alert">
					{error}
				</p>
			)}
			<button type="submit" class="btn primary" disabled={busy || !text.trim()}>
				<Icon name="send" size={16} />
				{t("updates.suggest_send")}
			</button>
		</form>
	);
}

const day = (date: string | number) => new Date(date).toLocaleDateString();
const imageIsSafe = (value: string) => typeof value === "string" && value.length <= 220_000 && /^UklGR[A-Za-z0-9+/]+={0,2}$/.test(value);

export function FeedbackInbox() {
	const [open, setOpen] = useState(false);
	const [picked, setPicked] = useState<{ id: number; number: number } | null>(null);
	const [thread, setThread] = useState<Thread | null>(null);
	const [error, setError] = useState(false);
	const [busy, setBusy] = useState(false);
	const current = useRef(0);
	const body = useRef<HTMLDivElement>(null);
	useEffect(() => {
		body.current?.focus();
	}, [picked]);
	const show = () => {
		setOpen(true);
		setPicked(null);
		setThread(null);
		setError(false);
		setBusy(true);
		const request = ++current.current;
		void refreshFeedback()
			.catch(() => {
				if (request === current.current) setError(true);
			})
			.finally(() => {
				if (request === current.current) setBusy(false);
			});
	};
	useEffect(() => {
		if (!inboxAsked.peek()) return;
		inboxAsked.value = false;
		show();
	}, []);
	const load = async (id: number, number: number) => {
		const request = ++current.current;
		setPicked({ id, number });
		setThread(null);
		setError(false);
		setBusy(true);
		try {
			const result = await api<Thread>("GET", `${ENDPOINT}/${id}`);
			if (request === current.current) setThread(result);
			void refreshFeedback().catch(() => {});
		} catch {
			if (request === current.current) setError(true);
		} finally {
			if (request === current.current) setBusy(false);
		}
	};
	const close = () => {
		current.current++;
		setOpen(false);
	};
	const tickets = inbox.value?.tickets ?? [];
	return (
		<>
			<button type="button" class="btn" onClick={show}>
				{t("updates.feedback_inbox")}
				{inbox.value?.unread ? ` (${inbox.value.unread})` : ""}
			</button>
			{open && (
				<Modal title={picked ? t("updates.feedback_number", { number: picked.number }) : t("updates.feedback_inbox")} wide onClose={close}>
					<div class="feedback-inbox" ref={body} tabIndex={-1} aria-busy={busy}>
						{picked && (
							<button type="button" class="btn" onClick={show}>
								{t("updates.feedback_back")}
							</button>
						)}
						{error && (
							<p role="alert" class="hint warn">
								{t("updates.feedback_error")}
							</p>
						)}
						{busy && (
							<p class="hint" role="status">
								{t("updates.feedback_loading")}
							</p>
						)}
						{!busy &&
							!error &&
							!picked &&
							(!tickets.length ? (
								<p class="hint">{t("updates.feedback_empty")}</p>
							) : (
								<ul class="feedback-list">
									{tickets.map((ticket, i) => (
										<li key={ticket.id}>
											<button type="button" onClick={() => void load(ticket.id, tickets.length - i)}>
												<strong>{t("updates.feedback_number", { number: tickets.length - i })}</strong>
												<span class={`feedback-state${ticket.unread ? " unread" : ""}`}>{stateOf(ticket)}</span>
												<span class="feedback-excerpt">{ticket.text}</span>
												<small>{day(ticket.sent * 1000)}</small>
											</button>
										</li>
									))}
								</ul>
							))}
						{thread && (
							<section class="feedback-thread">
								<article class="feedback-message">
									<header>
										<h3>{t("updates.feedback_yours")}</h3>
										<small>{day(thread.sent * 1000)}</small>
									</header>
									<p class="feedback-text">{thread.text}</p>
								</article>
								{thread.status === "already_available" && <p class="hint">{t("updates.feedback_available")}</p>}
								{thread.replies.map((reply) => (
									<article class={`feedback-message${reply.mine ? "" : " reply"}`} key={reply.id}>
										<header>
											<h3>{reply.mine ? t("updates.feedback_yours") : t("updates.feedback_replied")}</h3>
											<small>{day(reply.createdAt)}</small>
										</header>
										<ReplyText text={reply.text} />
										{!!reply.links.length && (
											<ul>
												{reply.links.map((raw) => {
													const link = safeLink(raw);
													return link ? (
														<li key={raw}>
															<a href={link} target="_blank" rel="noopener noreferrer">
																{raw}
															</a>
														</li>
													) : null;
												})}
											</ul>
										)}
										{reply.images.filter(imageIsSafe).map((src, i) => (
											<img key={i} src={`data:image/webp;base64,${src}`} alt={t("updates.feedback_image")} loading="lazy" decoding="async" />
										))}
									</article>
								))}
								<p class="hint">
									{!thread.open
										? t("updates.feedback_closed_hint")
										: thread.status === "open"
											? t("updates.feedback_waiting")
											: thread.closesAt && t("updates.feedback_closes", { date: day(thread.closesAt) })}
								</p>
								{thread.open && picked && <Answer key={thread.replies.length} id={picked.id} onSent={() => void load(picked.id, picked.number)} />}
								{!!thread.replies.length && (
									<div class="feedback-talk">
										<p>{t("updates.feedback_talk")}</p>
										<div class="wn-actions">
											<a class="btn" href={DISCORD} target="_blank" rel="noreferrer">
												<Icon name="discord" size={16} />
												Discord
												<Icon name="external" size={14} />
											</a>
											<a class="btn" href={REDDIT} target="_blank" rel="noreferrer">
												<Icon name="reddit" size={16} />
												Reddit
												<Icon name="external" size={14} />
											</a>
										</div>
									</div>
								)}
							</section>
						)}
					</div>
				</Modal>
			)}
		</>
	);
}
