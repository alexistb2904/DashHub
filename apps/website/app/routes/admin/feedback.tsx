import { and, desc, eq, sql } from "drizzle-orm";
import { useEffect, useRef } from "react";
import { data, Form, Link, useNavigation } from "react-router";
import { requireOwner } from "../../../server/auth";
import { db, feedbackTickets } from "../../../server/db";
import { activeFeedback, addFeedbackReply, closeFeedback, getReplies, openFeedback } from "../../../server/feedback/feedback-store";
import { boundedBody, feedbackImage, MAX_IMAGES, MAX_REPLIES, MAX_UPLOAD_IMAGE, QUESTION, replyParts } from "../../../server/feedback/feedback-content";
import { env } from "../../../server/env";
import { Ago, Head, Pager, Tabs, n, query as link } from "../../components/admin/ui";
import { Icon } from "../../components/ui/Icon";
import type { Route } from "./+types/feedback";

const ITEMS = 40;
const VIEWS = { open: "To answer", notes: "Just feedback", answered: "Answered", closed: "Closed", all: "All" } as const;
type View = keyof typeof VIEWS;
const statuses = ["replied", "already_available"] as const;
const ticketId = (value: string | null) => (value && /^\d{1,9}$/.test(value) ? Number(value) : 0);
const noStore = { "cache-control": "private, no-store" };
const question = sql<boolean>`${feedbackTickets.message} ~* ${QUESTION}`;
const waiting = eq(feedbackTickets.status, "open");
const VIEW_FILTERS = {
	open: sql`${waiting} and (${feedbackTickets.replyCount} > 0 or ${question})`,
	notes: sql`${waiting} and ${feedbackTickets.replyCount} = 0 and not ${question}`,
	answered: sql`not ${waiting} and ${openFeedback}`,
	closed: sql`not ${waiting} and not ${openFeedback}`,
	all: sql`true`,
};
const total = (view: View) => sql<number>`count(*) filter (where ${VIEW_FILTERS[view]})::int`;
const readable = {
	question,
	open: openFeedback,
	closesAt: feedbackTickets.closesAt,
	id: feedbackTickets.id,
	text: feedbackTickets.message,
	info: feedbackTickets.info,
	status: feedbackTickets.status,
	count: feedbackTickets.replyCount,
	date: feedbackTickets.createdAt,
};

export const meta = () => [{ title: "App feedback · DashHub Admin" }, { name: "robots", content: "noindex, nofollow" }];

export async function loader({ request }: Route.LoaderArgs) {
	await requireOwner(request);
	const query = new URL(request.url).searchParams;
	const id = ticketId(query.get("id"));
	const view = (Object.keys(VIEWS) as View[]).find((value) => value === query.get("view")) ?? "open";
	const [totals] = await db
		.select({ open: total("open"), notes: total("notes"), answered: total("answered"), closed: total("closed"), all: total("all") })
		.from(feedbackTickets)
		.where(activeFeedback());
	const pages = Math.max(1, Math.ceil(totals[view] / ITEMS));
	const page = Math.min(pages, Math.max(1, ticketId(query.get("page"))));
	const rows = await db
		.select(readable)
		.from(feedbackTickets)
		.where(and(activeFeedback(), VIEW_FILTERS[view]))
		.orderBy(desc(feedbackTickets.id))
		.offset((page - 1) * ITEMS)
		.limit(ITEMS);
	const [ticket] = id
		? await db
				.select(readable)
				.from(feedbackTickets)
				.where(and(eq(feedbackTickets.id, id), activeFeedback()))
				.limit(1)
		: [];
	const replies = ticket ? await getReplies(ticket.id) : [];
	const canReply = !!ticket && ticket.count < MAX_REPLIES;
	return data({ rows, view, totals, page, pages, ticket, id, replies, canReply }, { headers: noStore });
}

export function headers({ loaderHeaders }: Route.HeadersArgs) {
	return { "cache-control": loaderHeaders.get("cache-control") ?? "private, no-store" };
}

type Ticket = { status: string; count: number; question: boolean; open: boolean };
const stateOf = (t: Ticket) =>
	t.status === "open"
		? t.count
			? "New message"
			: t.question
				? "To answer"
				: "Just feedback"
		: !t.open
			? "Closed"
			: t.status === "already_available"
				? "Already available"
				: "Replied";

type Result = { ok?: string; error?: string };

export async function action({ request }: Route.ActionArgs) {
	await requireOwner(request);
	const origin = request.headers.get("origin");
	const sites = env.production ? [env.publicUrl, env.oldPublicUrl].filter(Boolean) : [request.url];
	if (request.method !== "POST" || !origin || !sites.some((url) => new URL(url).origin === origin)) throw new Response("Forbidden", { status: 403 });
	const fail = (error: string, status = 400) => data<Result>({ error }, { status, headers: noStore });
	const type = request.headers.get("content-type") ?? "";
	if (!type.startsWith("multipart/form-data;")) return fail("Use the reply form.");
	const body = await boundedBody(request, MAX_UPLOAD_IMAGE * MAX_IMAGES + 32 * 1024);
	if (!body) return fail("Attach up to two images of 2 MB each.", 413);
	const form = await new Response(body, { headers: { "content-type": type } }).formData().catch(() => null);
	if (!form) return fail("Couldn't read the reply.");
	const id = ticketId(String(form.get("id") ?? ""));
	if (form.has("close"))
		return id && (await closeFeedback(id, ticketId(String(form.get("seen") ?? ""))))
			? data<Result>({ ok: "Ticket closed." }, { headers: noStore })
			: fail("The ticket expired or has a new message. Reload the page.", 409);
	const status = statuses.find((value) => value === form.get("status"));
	const parts = replyParts(String(form.get("text") ?? ""), String(form.get("links") ?? ""));
	const files = form.getAll("images").filter((file): file is File => typeof file !== "string" && file.size > 0);
	if (!id || !status || !parts || files.length > MAX_IMAGES) return fail("Use up to 4,000 characters, eight HTTPS links and two images.");
	if (!parts.text && !parts.links.length && !files.length) return fail("Write a reply or attach a link or image.");
	const images = await Promise.all(files.map(feedbackImage));
	if (images.some((image) => image === null)) return fail("Use still PNG, JPEG or WebP images no larger than 2 MB each.");
	if (!(await addFeedbackReply(id, parts.text, parts.links, images as string[], status)))
		return fail(files.length ? "The ticket expired, or reached its limit of replies or images." : "The ticket expired or reached its reply limit.", 409);
	return data<Result>({ ok: "Reply saved. It will appear in the app." }, { headers: noStore });
}

export default function AppFeedback({ loaderData: d, actionData }: Route.ComponentProps) {
	const navigation = useNavigation();
	const busy = navigation.state !== "idle";
	const pane = useRef<HTMLElement>(null);
	const saved = useRef<HTMLParagraphElement>(null);
	useEffect(() => {
		if (!d.id || !matchMedia("(max-width: 1100px)").matches) return;
		pane.current?.scrollIntoView({ behavior: "instant", block: "start" });
		pane.current?.focus({ preventScroll: true });
	}, [d.id]);
	useEffect(() => {
		if (actionData?.ok) saved.current?.scrollIntoView({ behavior: "instant", block: "nearest" });
	}, [actionData, d.replies.length]);
	const current = { view: d.view === "open" ? undefined : d.view, page: d.page };
	const to = (change: Record<string, string | number | undefined>) => link("/admin/feedback", current, change);
	const t = d.ticket;
	const closeButton = t && stateOf(t) !== "Closed" && (
		<>
			<input type="hidden" name="seen" value={d.replies.at(-1)?.id ?? 0} />
			<button type="submit" className="btn" name="close" value="1" disabled={busy}>
				Close ticket
			</button>
		</>
	);
	return (
		<>
			<Head
				title="App feedback"
				sub="Only the DashHub installation that sent the suggestion can read your replies and write back. A ticket closes when you close it or five days after your last reply, and everything is deleted after 90 days."
			/>
			<div className="filters">
				<Tabs
					label="Show"
					items={(Object.keys(VIEWS) as View[]).map((view) => ({
						label: VIEWS[view],
						count: d.totals[view],
						current: d.view === view,
						to: to({ view: view === "open" ? undefined : view, page: undefined }),
					}))}
				/>
			</div>
			<div className={`inbox${d.id ? " reading" : ""}`}>
				<section className="box flush inbox-list" aria-label="Feedback">
					{d.rows.length ? (
						<ul>
							{d.rows.map((row) => (
								<li key={row.id}>
									<Link to={to({ id: row.id, page: d.page })} aria-current={row.id === d.id ? "true" : undefined} preventScrollReset>
										<span className="text">{row.text}</span>
										<small>
											<span>
												#{row.id} · <Ago at={row.date} />
											</span>
											{row.status !== "open" ? (
												<span className="state">
													<Icon name="check" size={14} />
													{d.view === "all" && !row.open ? "Closed" : `${n(row.count)} ${row.count === 1 ? "reply" : "replies"}`}
												</span>
											) : (
												(row.count > 0 || d.view === "all") && <span className={row.count || row.question ? "state open" : "state"}>{stateOf(row)}</span>
											)}
										</small>
									</Link>
								</li>
							))}
						</ul>
					) : (
						<p className="a-empty">
							<strong>{d.view === "open" ? "Nothing left to answer." : "No feedback here."}</strong>
							{d.view === "answered"
								? "Tickets stay here for five days after your reply, then close."
								: d.view === "closed"
									? "Tickets you close land here, and so do those nobody writes back to for five days after your reply."
									: d.view === "open"
										? "Questions, requests and new messages on a ticket show up here."
										: d.view === "notes"
											? "Thanks and kind words show up here."
											: "Suggestions sent from the app will show up here."}
						</p>
					)}
					{d.rows.length > 0 && <Pager page={d.page} pages={d.pages} total={d.totals[d.view]} href={(page) => to({ page })} noun={["ticket", "tickets"]} />}
				</section>

				{(d.id > 0 || d.rows.length > 0) && (
					<section className="box inbox-ticket" aria-label="Ticket" key={d.id} ref={pane} tabIndex={-1}>
						{d.id > 0 && (
							<Link className="crumb inbox-back" to={to({ page: d.page })}>
								<Icon name="back" size={16} />
								Back to the list
							</Link>
						)}
						{!t ? (
							<p className="a-empty">
								{d.id ? (
									<>
										<strong>Ticket #{d.id} isn't here.</strong>It has expired or never existed.
									</>
								) : (
									<>
										<strong>No ticket open.</strong>Pick a suggestion to read it and answer.
									</>
								)}
							</p>
						) : (
							<>
								<header className="inbox-head">
									<h2>Feedback #{t.id}</h2>
									<span className="tag">{stateOf(t)}</span>
									<p className="hint">
										<Ago at={t.date} /> · {t.info.join(" · ")}
									</p>
								</header>
								<p className="inbox-message">{t.text}</p>
								{d.replies.map((reply) => (
									<article className={`inbox-reply${reply.mine ? " theirs" : ""}`} key={reply.id}>
										<p className="hint">
											{reply.mine ? "Their message" : "Your reply"} · <Ago at={reply.createdAt} />
										</p>
										{reply.text && <p className="inbox-message">{reply.text}</p>}
										{reply.links.map((url) => (
											<a key={url} href={url} target="_blank" rel="noopener noreferrer">
												{url}
											</a>
										))}
										{reply.images.length > 0 && (
											<div className="images">
												{reply.images.map((image, index) => (
													<img key={index} src={`data:image/webp;base64,${image}`} alt="Reply attachment" height={160} loading="lazy" decoding="async" />
												))}
											</div>
										)}
									</article>
								))}
								{actionData?.ok && (
									<p className="inbox-saved" role="status" ref={saved}>
										<Icon name="check" size={18} />
										{actionData.ok}
									</p>
								)}
								{t.status !== "open" && (
									<p className="hint inbox-limit">
										{t.open ? (
											<>
												Closes on {new Date(t.closesAt).toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" })} if they don't
												write back.
											</>
										) : (
											"Closed. A new reply reopens it for five days."
										)}
									</p>
								)}
								{d.canReply ? (
									<Form className="decide" method="post" encType="multipart/form-data" preventScrollReset key={`${t.id}-${t.count}`}>
										<input type="hidden" name="id" value={t.id} />
										<label className="field">
											<span>{t.count ? "Add another reply" : "Reply"}</span>
											<textarea name="text" rows={5} maxLength={4000} placeholder="Tell them what to do next, or where the feature already is." />
										</label>
										<details className="inbox-extras">
											<summary>
												<Icon name="add" size={16} />
												Links and images
											</summary>
											<label className="field">
												<span>Links</span>
												<textarea name="links" rows={2} maxLength={4900} />
												<small>One HTTPS link per line, eight at most.</small>
											</label>
											<label className="field">
												<span>Images</span>
												<input name="images" type="file" accept="image/png,image/jpeg,image/webp" multiple />
												<small>Two PNG, JPEG or WebP, up to 2 MB each.</small>
											</label>
										</details>
										{actionData?.error && (
											<p className="error-text" role="alert">
												{actionData.error}
											</p>
										)}
										<div className="row">
											<label className="inbox-status">
												<span>Mark as</span>
												<select name="status" defaultValue={t.status === "already_available" ? t.status : "replied"}>
													<option value="replied">Replied</option>
													<option value="already_available">Already available</option>
												</select>
											</label>
											{closeButton}
											<button type="submit" className="btn primary" disabled={busy}>
												{navigation.formMethod && !navigation.formData?.has("close") ? "Sending" : "Send to the app"}
											</button>
										</div>
									</Form>
								) : (
									<>
										{actionData?.error && (
											<p className="error-text" role="alert">
												{actionData.error}
											</p>
										)}
										<p className="hint inbox-limit">This ticket reached its reply limit.</p>
										{closeButton && (
											<Form method="post" encType="multipart/form-data" preventScrollReset>
												<input type="hidden" name="id" value={t.id} />
												{closeButton}
											</Form>
										)}
									</>
								)}
							</>
						)}
					</section>
				)}
			</div>
		</>
	);
}
