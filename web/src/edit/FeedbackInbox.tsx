import { signal } from "@preact/signals";
import { useEffect, useRef, useState } from "preact/hooks";
import { t } from "../core/i18n";
import { api } from "../core/store";
import { Modal } from "./ui";

const ENDPOINT = "/api/admin/feedback";

type Ticket = { id: number; text: string; sent: number; count: number; status: string; unread: boolean };
type Inbox = { tickets: Ticket[]; unread: number };
type Reply = { id: number; text: string; links: string[]; images: string[]; createdAt: string };
type Thread = { text: string; sent: number; status: string; replies: Reply[] };

const inbox = signal<Inbox | null>(null);
let pending: Promise<Inbox> | null = null;
export function refreshFeedback() {
	if (pending) return pending;
	pending = api<Inbox>("GET", ENDPOINT).then((next) => {
		inbox.value = next;
		return next;
	}).finally(() => { pending = null; });
	return pending;
}

export function FeedbackBadge() {
	useEffect(() => {
		const check = () => { if (!document.hidden) void refreshFeedback().catch(() => {}); };
		check();
		document.addEventListener("visibilitychange", check);
		const handle = window.setInterval(check, 120_000);
		return () => {
			document.removeEventListener("visibilitychange", check);
			window.clearInterval(handle);
		};
	}, []);
	const count = inbox.value?.unread ?? 0;
	return count ? <span class="feedback-badge" title={t("updates.feedback_unread")}>{count}<span class="sr-only"> {t("updates.feedback_unread")}</span></span> : null;
}

function safeLink(raw: string) {
	try {
		const link = new URL(raw);
		return link.protocol === "https:" && !link.username && !link.password ? link.href : null;
	} catch { return null; }
}

function ReplyText({ text }: { text: string }) {
	return <p class="feedback-text">{text.split(/(https:\/\/[^\s<>"']+)/gi).map((part, i) => {
		const link = safeLink(part);
		return link ? <a key={i} href={link} target="_blank" rel="noopener noreferrer">{part}</a> : part;
	})}</p>;
}

const day = (date: string | number) => new Date(date).toLocaleDateString();
const imageIsSafe = (value: string) => typeof value === "string" && value.length <= 220_000 && /^UklGR[A-Za-z0-9+/]+={0,2}$/.test(value);

export function FeedbackInbox() {
	const [open, setOpen] = useState(false);
	const [id, setId] = useState<number | null>(null);
	const [thread, setThread] = useState<Thread | null>(null);
	const [error, setError] = useState(false);
	const [busy, setBusy] = useState(false);
	const current = useRef(0);
	const show = () => {
		setOpen(true);
		setId(null);
		setError(false);
		setBusy(true);
		const request = ++current.current;
		void refreshFeedback().catch(() => { if (request === current.current) setError(true); })
			.finally(() => { if (request === current.current) setBusy(false); });
	};
	const load = async (ticket: number) => {
		const request = ++current.current;
		setId(ticket);
		setThread(null);
		setError(false);
		setBusy(true);
		try {
			const result = await api<Thread>("GET", `${ENDPOINT}/${ticket}`);
			if (request === current.current) setThread(result);
			void refreshFeedback().catch(() => {});
		} catch {
			if (request === current.current) setError(true);
		} finally {
			if (request === current.current) setBusy(false);
		}
	};
	const close = () => { current.current++; setOpen(false); };
	const tickets = inbox.value?.tickets ?? [];
	return <>
		<button type="button" class="btn" onClick={show}>{t("updates.feedback_inbox")}{inbox.value?.unread ? ` (${inbox.value.unread})` : ""}</button>
		{open && <Modal title={t("updates.feedback_inbox")} wide onClose={close}>
			<div class="feedback-inbox" aria-busy={busy}>
				{id !== null && <button type="button" class="btn" onClick={show}>{t("updates.feedback_back")}</button>}
				{error && <p role="alert" class="hint warn">{t("updates.feedback_error")}</p>}
				{busy && <p class="hint" role="status">{t("updates.feedback_loading")}</p>}
				{!busy && !error && id === null && (!tickets.length ? <p class="hint">{t("updates.feedback_empty")}</p> :
					<ul class="feedback-list">{tickets.map((ticket) => <li key={ticket.id}><button type="button" class="btn" onClick={() => void load(ticket.id)}>
						<span>{ticket.text}</span><small>{day(ticket.sent * 1000)} · {ticket.unread ? t("updates.feedback_unread") : ticket.count ? t("updates.feedback_replied") : t("updates.feedback_waiting")}</small>
					</button></li>)}</ul>)}
				{thread && <section>
					<p class="feedback-text">{thread.text}</p>
					{thread.status === "already_available" && <p class="hint">{t("updates.feedback_available")}</p>}
					{!thread.replies.length && <p class="hint">{t("updates.feedback_waiting")}</p>}
					{thread.replies.map((reply) => <article class="feedback-reply" key={reply.id}>
						<small>{t("updates.feedback_replied")} · {day(reply.createdAt)}</small>
						<ReplyText text={reply.text} />
						{!!reply.links.length && <ul>{reply.links.map((raw) => {
							const link = safeLink(raw);
							return link ? <li key={raw}><a href={link} target="_blank" rel="noopener noreferrer">{raw}</a></li> : null;
						})}</ul>}
						{reply.images.filter(imageIsSafe).map((src, i) => <img key={i} src={`data:image/webp;base64,${src}`} alt={t("updates.feedback_image")} loading="lazy" decoding="async" />)}
					</article>)}
				</section>}
			</div>
		</Modal>}
	</>;
}
