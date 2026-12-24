import type { ComponentChildren } from "preact";
import { useEffect, useState } from "preact/hooks";
import { t } from "../core/i18n";
import { TextField } from "../core/keyboard";
import { access, api, banner, editing, now, online, openSheet, say, live as state } from "../core/store";

type Choice = { id: string; label: string; scope?: string };
type Question = { question: string; header: string; options: { label: string; description: string }[]; multiSelect: boolean };
type Request = {
	id: string;
	app: string;
	project: string;
	cwd: string;
	tool: string;
	detail: string;
	options: Choice[];
	kind?: "permission" | "question" | "plan";
	questions?: Question[];
	plan?: string;
	other?: boolean;
	since?: number;
	expires?: number;
	redacted?: boolean;
};
type Resolved = { state: "answered" | "expired" | "disconnected" | "deferred" | "elsewhere"; app: string };
type Picked = Record<string, { labels: string[]; other: string }>;

function requestFor(id: string): Request | undefined {
	return state.value.agents_approvals?.[id];
}

const ENDED: Record<Resolved["state"], string> = {
	answered: "hub.request_answered",
	expired: "hub.request_expired_back_in_app",
	disconnected: "hub.app_stopped_waiting",
	deferred: "hub.request_handed_back_to_app",
	elsewhere: "agents.answered_in_app",
};

function useLeft(expires?: number) {
	const [left, setLeft] = useState(() => (expires ? Math.ceil(expires - now()) : Infinity));
	useEffect(() => {
		if (!expires) return;
		const tick = () => setLeft(Math.ceil(expires - now()));
		tick();
		const id = setInterval(tick, 1000);
		return () => clearInterval(id);
	}, [expires]);
	return left;
}

function Deadline({ request, left }: { request: Request; left: number }) {
	if (!request.expires || !request.since || left === Infinity) return null;
	const span = Math.max(1, request.expires - request.since);
	const text = left <= 0 ? t("hub.expired") : left >= 120 ? t("hub.n_min_left", { n: Math.ceil(left / 60) }) : t("hub.n_s_left", { n: left });
	return (
		<span class={`approval-deadline${left <= 10 ? " soon" : ""}`} role="timer" aria-label={text}>
			<span class="approval-deadline-bar" style={{ transform: `scaleX(${Math.max(0, Math.min(1, left / span))})` }} />
			<span class="approval-deadline-text">{text}</span>
		</span>
	);
}

function ApprovalSheet({ id }: { id: string }) {
	const request = requestFor(id);
	const asking = request?.kind === "question" || request?.kind === "plan";
	return (
		<div class="sheet-body">
			<h2 class="sheet-title">{request ? request.project : t("hub.permission")}</h2>
			{request && <p class="sheet-sub">{t(asking ? "hub.app_is_waiting_for_your_answer" : "hub.app_is_asking_for_permission", { app: request.app })}</p>}
			<Approval id={id} expanded />
		</div>
	);
}

function inline(text: string, links = false): ComponentChildren[] {
	return text.split(/(`[^`]+`|\*\*[^*]+\*\*|\[[^\]]+\]\(https?:\/\/[^)\s]+\))/g).map((part, i) => {
		if (part.startsWith("`") && part.endsWith("`") && part.length > 1) return <code key={i}>{part.slice(1, -1)}</code>;
		if (part.startsWith("**") && part.endsWith("**") && part.length > 3) return <strong key={i}>{inline(part.slice(2, -2), links)}</strong>;
		const link = part.match(/^\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)$/);
		if (link)
			return links ? (
				<a key={i} href={link[2]} target="_blank" rel="noopener noreferrer">
					{link[1]}
				</a>
			) : (
				link[1]
			);
		return part;
	});
}

/** Small markdown subset for plans. Builds elements, never HTML, so nothing in the plan can run. */
export function Markdown({ text, links }: { text: string; links?: boolean }) {
	const out: ComponentChildren[] = [];
	const lines = text.replace(/\r/g, "").split("\n");
	for (let i = 0; i < lines.length; i++) {
		const line = lines[i];
		if (line.startsWith("```")) {
			const code: string[] = [];
			while (++i < lines.length && !lines[i].startsWith("```")) code.push(lines[i]);
			out.push(
				<pre key={i} dir="ltr">
					{code.join("\n")}
				</pre>
			);
		} else if (/^#{1,6}\s/.test(line)) {
			out.push(
				<p key={i} class={`md-h md-h${line.match(/^#+/)![0].length}`}>
					{inline(line.replace(/^#+\s*/, ""), links)}
				</p>
			);
		} else if (/^\s*([-*+]|\d+[.)])\s/.test(line)) {
			const ordered = /^\s*\d/.test(line);
			const items: ComponentChildren[] = [];
			for (; i < lines.length && /^\s*([-*+]|\d+[.)])\s/.test(lines[i]); i++) {
				items.push(<li key={i}>{inline(lines[i].replace(/^\s*([-*+]|\d+[.)])\s+/, ""), links)}</li>);
			}
			i--;
			out.push(ordered ? <ol key={i}>{items}</ol> : <ul key={i}>{items}</ul>);
		} else if (line.trim()) {
			out.push(<p key={i}>{inline(line, links)}</p>);
		}
	}
	return <div class="md">{out}</div>;
}

function QuestionForm({ request, disabled, send }: { request: Request; disabled: boolean; send: (choice: string, extra?: object) => void }) {
	const questions = request.questions ?? [];
	const [picked, setPicked] = useState<Picked>({});
	const get = (q: Question) => picked[q.question] ?? { labels: [], other: "" };
	const set = (q: Question, next: { labels: string[]; other: string }) => setPicked({ ...picked, [q.question]: next });
	const toggle = (q: Question, label: string) => {
		const now = get(q);
		if (!q.multiSelect) return set(q, { labels: [label], other: "" });
		set(q, { ...now, labels: now.labels.includes(label) ? now.labels.filter((x) => x !== label) : [...now.labels, label] });
	};
	const ready = questions.every((q) => get(q).labels.length || get(q).other.trim());
	return (
		<form
			class="ask-form"
			onSubmit={(e) => {
				e.preventDefault();
				if (ready) send("answer", { answers: picked });
			}}>
			{questions.map((q, n) => (
				<fieldset key={q.question} class="ask-q">
					<legend>
						{q.header && <span class="ask-chip">{q.header}</span>}
						<span class="ask-text">{q.question}</span>
					</legend>
					{q.options.map((o) => (
						<label key={o.label} class="ask-option">
							<input
								type={q.multiSelect ? "checkbox" : "radio"}
								name={`${request.id}-${n}`}
								disabled={disabled}
								checked={get(q).labels.includes(o.label)}
								onChange={() => toggle(q, o.label)}
							/>
							<span>
								<b>{o.label}</b>
								{o.description && <small>{o.description}</small>}
							</span>
						</label>
					))}
					{request.other !== false && (
						<label class="ask-other">
							<span>{t("hub.other_answer")}</span>
							<TextField
								disabled={disabled}
								value={get(q).other}
								placeholder={t("hub.type_your_own_answer")}
								label={q.question}
								onInput={(other) => set(q, { labels: q.multiSelect || !other.trim() ? get(q).labels : [], other })}
							/>
						</label>
					)}
				</fieldset>
			))}
			<div class="approval-buttons">
				<button type="submit" class="approve" disabled={disabled || !ready}>
					{t("hub.send_answer")}
				</button>
				{request.options.map((c) => (
					<button type="button" key={c.id} disabled={disabled} onClick={() => send(c.id)}>
						{c.label}
					</button>
				))}
			</div>
		</form>
	);
}

function PlanReview({ request, disabled, send }: { request: Request; disabled: boolean; send: (choice: string, extra?: object) => void }) {
	const [changing, setChanging] = useState(false);
	const [message, setMessage] = useState("");
	return (
		<>
			<Markdown text={request.plan ?? ""} />
			{changing ? (
				<form
					class="ask-form"
					onSubmit={(e) => {
						e.preventDefault();
						if (message.trim()) send("changes", { message });
					}}>
					<label class="ask-other">
						<span>{t("hub.what_should_change")}</span>
						<TextField multiline disabled={disabled} value={message} label={t("hub.what_should_change")} onInput={setMessage} />
					</label>
					<div class="approval-buttons">
						<button type="submit" class="approve" disabled={disabled || !message.trim()}>
							{t("hub.send_changes")}
						</button>
						<button type="button" disabled={disabled} onClick={() => setChanging(false)}>
							{t("hub.back")}
						</button>
					</div>
				</form>
			) : (
				<div class="approval-buttons">
					{request.options.map((c) => (
						<button
							type="button"
							key={c.id}
							class={c.id === "accept" ? "approve" : undefined}
							disabled={disabled}
							onClick={() => (c.id === "changes" ? setChanging(true) : send(c.id))}>
							{c.label}
						</button>
					))}
				</div>
			)}
		</>
	);
}

export function Approval({ id, expanded = false }: { id: string; expanded?: boolean }) {
	const request = requestFor(id);
	const [busy, setBusy] = useState(false);
	const left = useLeft(request?.expires);
	if (!request) {
		const ended = state.value.agents_resolved?.[id] as Resolved | undefined;
		return (
			<span class="approval-ended" role="status">
				{ended ? t(ENDED[ended.state], { app: ended.app }) : t("hub.this_request_is_no_longer_waiting")}
			</span>
		);
	}
	const viewOnly = access.value === "view" || request.redacted;
	const disabled = busy || editing.value || !online.value || left <= 0;
	const asking = request.kind === "question" || request.kind === "plan";
	const details = request.cwd ? `${request.cwd}\n${request.detail}` : request.detail;
	const needsDetail = asking || details.length > 200 || details.split("\n").length > 7;
	const visible = asking ? [] : request.options.filter((c) => expanded || (!c.scope && c.id !== "defer" && (c.id !== "allow" || !needsDetail)));
	const hasMore = !expanded && !viewOnly && (needsDetail || visible.length < request.options.length);

	async function send(choice: string, extra: object = {}) {
		if (disabled) return;
		setBusy(true);
		try {
			await api("POST", "/p/agents/decide", { id, choice, ...extra });
			if (banner.value?.approval_id === id) banner.value = null;
			if (choice === "defer") say(t("hub.answer_the_request_in_app", { app: request?.app }));
		} catch (error) {
			say((error as Error).message);
		} finally {
			setBusy(false);
		}
	}

	return (
		<div class={`approval-controls${expanded ? " approval-expanded" : ""}`} data-noswipe onPointerDown={(e) => e.stopPropagation()}>
			<span class="approval-tool">{request.tool}</span>
			<Deadline request={request} left={left} />
			{viewOnly ? (
				<p class="approval-ask">{t("hub.this_screen_can_only_view_answer", { app: request.app })}</p>
			) : expanded && request.kind === "question" ? (
				<QuestionForm request={request} disabled={disabled} send={send} />
			) : expanded && request.kind === "plan" ? (
				<PlanReview request={request} disabled={disabled} send={send} />
			) : (
				<>
					{asking
						? request.detail && <p class="approval-ask">{request.detail}</p>
						: (expanded || !needsDetail) && (
								<pre class="approval-detail" dir="ltr">
									{details}
								</pre>
							)}
					<div class="approval-buttons">
						{visible.map((choice) => (
							<div class={choice.scope ? "approval-rule" : undefined} key={choice.id}>
								{choice.scope && <code dir="ltr">{choice.scope}</code>}
								<button type="button" class={choice.id === "allow" ? "approve" : undefined} disabled={disabled} onClick={() => send(choice.id)}>
									{choice.label}
								</button>
							</div>
						))}
						{hasMore && (
							<button
								type="button"
								class={asking ? "approve" : undefined}
								disabled={editing.value}
								onClick={() => {
									if (banner.value?.approval_id === id) banner.value = null;
									openSheet(ApprovalSheet, { id });
								}}>
								{asking ? t(request.kind === "plan" ? "hub.read_the_plan" : "hub.answer") : t("hub.details_and_options")}
							</button>
						)}
					</div>
				</>
			)}
		</div>
	);
}
