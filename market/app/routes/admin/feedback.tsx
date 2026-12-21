import { and, desc, eq } from "drizzle-orm";
import { data, Form, Link, useNavigation } from "react-router";
import { db, feedbackTickets } from "../../../server/db";
import { activeFeedback, addFeedbackReply, getReplies } from "../../../server/feedback-store";
import { boundedBody, feedbackImage, MAX_IMAGES, MAX_REPLIES, MAX_UPLOAD_IMAGE, replyParts } from "../../../server/feedback-content";
import { env } from "../../../server/env";
import { requireOwner } from "../../../server/webhooks";
import { Head } from "../../components/admin";
import type { Route } from "./+types/feedback";

const ITEMS = 40;
const statuses = ["replied", "already_available"] as const;
const ticketId = (value: string | null) => value && /^\d{1,9}$/.test(value) ? Number(value) : 0;
const noStore = { "cache-control": "private, no-store" };
const readable = { id: feedbackTickets.id, text: feedbackTickets.message, info: feedbackTickets.info, status: feedbackTickets.status,
	count: feedbackTickets.replyCount, date: feedbackTickets.createdAt };

export const meta = () => [{ title: "App feedback · DashHub Admin" }, { name: "robots", content: "noindex, nofollow" }];

export async function loader({ request }: Route.LoaderArgs) {
	await requireOwner(request);
	const query = new URL(request.url).searchParams;
	const id = ticketId(query.get("id"));
	const page = Math.min(450, Math.max(0, ticketId(query.get("page"))));
	const rows = await db.select(readable).from(feedbackTickets).where(activeFeedback())
		.orderBy(desc(feedbackTickets.id)).offset(page * ITEMS).limit(ITEMS + 1);
	const [ticket] = id ? await db.select(readable).from(feedbackTickets).where(and(eq(feedbackTickets.id, id), activeFeedback())).limit(1) : [];
	const replies = ticket ? await getReplies(ticket.id) : [];
	return data({ rows: rows.slice(0, ITEMS), page, next: rows.length > ITEMS, ticket, id, replies }, { headers: noStore });
}

export function headers({ loaderHeaders }: Route.HeadersArgs) {
	return { "cache-control": loaderHeaders.get("cache-control") ?? "private, no-store" };
}

type Result = { ok?: boolean; error?: string };

export async function action({ request }: Route.ActionArgs) {
	await requireOwner(request);
	const origin = request.headers.get("origin");
	if (request.method !== "POST" || !origin || origin !== (env.production ? new URL(env.publicUrl).origin : new URL(request.url).origin))
		throw new Response("Forbidden", { status: 403 });
	const fail = (error: string, status = 400) => data<Result>({ error }, { status, headers: noStore });
	const type = request.headers.get("content-type") ?? "";
	if (!type.startsWith("multipart/form-data;")) return fail("Use the reply form.");
	const body = await boundedBody(request, MAX_UPLOAD_IMAGE * MAX_IMAGES + 32 * 1024);
	if (!body) return fail("Attach up to two images of 2 MB each.", 413);
	const form = await new Response(body, { headers: { "content-type": type } }).formData().catch(() => null);
	if (!form) return fail("Couldn't read the reply.");
	const id = ticketId(String(form.get("id") ?? ""));
	const status = statuses.find((value) => value === form.get("status"));
	const parts = replyParts(String(form.get("text") ?? ""), String(form.get("links") ?? ""));
	const files = form.getAll("images").filter((file): file is File => typeof file !== "string" && file.size > 0);
	if (!id || !status || !parts || files.length > MAX_IMAGES) return fail("Use up to 4,000 characters, eight HTTPS links and two images.");
	if (!parts.text && !parts.links.length && !files.length) return fail("Write a reply or attach a link or image.");
	const images = await Promise.all(files.map(feedbackImage));
	if (images.some((image) => image === null)) return fail("Use still PNG, JPEG or WebP images no larger than 2 MB each.");
	if (!await addFeedbackReply(id, parts.text, parts.links, images as string[], status)) return fail("The ticket expired or reached its reply limit.", 409);
	return data<Result>({ ok: true }, { headers: noStore });
}

export default function AppFeedback({ loaderData: d, actionData }: Route.ComponentProps) {
	const busy = useNavigation().state !== "idle";
	return <div className="admin-page">
		<Head title="App feedback" />
		<p className="hint">Replies appear only in the DashHub installation that sent the suggestion. Tickets expire after 90 days.</p>
		{d.id && !d.ticket ? <p>This ticket has expired or doesn't exist.</p> : null}
		{d.ticket && <section className="control" key={d.ticket.id}>
			<h2>Feedback #{d.ticket.id}</h2>
			<p className="hint">{d.ticket.info.join(" · ")}</p>
			<p style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{d.ticket.text}</p>
			{d.replies.map((reply) => <details key={reply.id}>
				<summary>Reply · {new Date(reply.createdAt).toISOString().slice(0, 10)}{reply.images.length ? ` · ${reply.images.length} image(s)` : ""}</summary>
				<p style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{reply.text}</p>
				{reply.links.map((link) => <p key={link}><a href={link} target="_blank" rel="noopener noreferrer">{link}</a></p>)}
				{reply.images.map((image, index) => <img key={index} src={`data:image/webp;base64,${image}`} alt="Reply attachment" width={240} loading="lazy" decoding="async" />)}
			</details>)}
			{d.ticket.count < MAX_REPLIES && <Form className="control" method="post" encType="multipart/form-data" key={`${d.ticket.id}-${d.ticket.count}`}>
				<input type="hidden" name="id" value={d.ticket.id} />
				<label>Reply<textarea name="text" rows={6} maxLength={4000} placeholder="Tell them what to do next, or where the feature already is." /></label>
				<label>Links (one HTTPS link per line)<textarea name="links" rows={2} maxLength={4900} /></label>
				<label>Images (PNG, JPEG or WebP, up to 2 MB each)<input name="images" type="file" accept="image/png,image/jpeg,image/webp" multiple /></label>
				<label>Status<select name="status" defaultValue="replied"><option value="replied">Replied</option><option value="already_available">Already available</option></select></label>
				<button type="submit" className="btn primary" disabled={busy}>Send to the app</button>
			</Form>}
			{actionData?.error && <p role="alert">{actionData.error}</p>}
			{actionData?.ok && <p role="status">Reply saved. It will appear in the app.</p>}
		</section>}
		<h2>Recent feedback</h2>
		{!d.rows.length && <p>No feedback on this page.</p>}
		<ul>{d.rows.map((ticket) => <li key={ticket.id}><Link to={`?id=${ticket.id}&page=${d.page}`}>#{ticket.id} · {ticket.text.slice(0, 110)}</Link> <span className="hint">{ticket.count ? `${ticket.count} reply(s)` : "New"}</span></li>)}</ul>
		<nav aria-label="Feedback pages">{d.page > 0 && <Link className="btn" to={`?page=${d.page - 1}`}>Previous</Link>}{d.next && <Link className="btn" to={`?page=${d.page + 1}`}>Next</Link>}</nav>
	</div>;
}
