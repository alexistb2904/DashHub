import { and, desc, eq, ilike, sql } from "drizzle-orm";
import { Form, Link, useFetcher } from "react-router";
import { log } from "../../../server/admin/audit";
import { requireModerator } from "../../../server/auth";
import { comments, containing, db, extensions, shareComments, shares, users } from "../../../server/db";
import { KINDS } from "../../../server/shares/shares";
import { Ago, Head, Pager, UserCell, query } from "../../components/admin/ui";
import { Icon } from "../../components/ui/Icon";
import type { Route } from "./+types/comments";

const SIZE = 50;

export async function loader({ request }: Route.LoaderArgs) {
	await requireModerator(request);
	const sp = new URL(request.url).searchParams;
	const q = sp.get("q")?.trim().slice(0, 80) ?? "";
	const slug = sp.get("extension")?.trim() || "";
	const share = sp.get("share")?.trim() || "";
	const userId = Number(sp.get("user")) || 0;
	const page = Math.max(1, Number(sp.get("page")) || 1);
	const words = q ? containing(q) : "";
	const extWhere = share
		? sql`false`
		: and(words ? ilike(comments.body, words) : undefined, slug ? eq(extensions.slug, slug) : undefined, userId ? eq(comments.userId, userId) : undefined);
	const shareWhere = slug
		? sql`false`
		: and(words ? ilike(shareComments.body, words) : undefined, share ? eq(shares.slug, share) : undefined, userId ? eq(shareComments.userId, userId) : undefined);
	const upTo = page * SIZE;
	const [extRows, shareRows, [{ extTotal }], [{ shareTotal }]] = await Promise.all([
		db
			.select({
				id: comments.id,
				body: comments.body,
				createdAt: comments.createdAt,
				userId: users.id,
				username: users.username,
				avatarUrl: users.avatarUrl,
				slug: extensions.slug,
				title: extensions.title,
				kind: sql<"extension" | "theme" | "widget">`'extension'`,
			})
			.from(comments)
			.innerJoin(users, eq(users.id, comments.userId))
			.innerJoin(extensions, eq(extensions.id, comments.extensionId))
			.where(extWhere)
			.orderBy(desc(comments.createdAt), desc(comments.id))
			.limit(upTo),
		db
			.select({
				id: shareComments.id,
				body: shareComments.body,
				createdAt: shareComments.createdAt,
				userId: users.id,
				username: users.username,
				avatarUrl: users.avatarUrl,
				slug: shares.slug,
				title: shares.title,
				kind: sql<"extension" | "theme" | "widget">`${shares.kind}::text`,
			})
			.from(shareComments)
			.innerJoin(users, eq(users.id, shareComments.userId))
			.innerJoin(shares, eq(shares.id, shareComments.shareId))
			.where(shareWhere)
			.orderBy(desc(shareComments.createdAt), desc(shareComments.id))
			.limit(upTo),
		db
			.select({ extTotal: sql<number>`count(*)::int` })
			.from(comments)
			.innerJoin(extensions, eq(extensions.id, comments.extensionId))
			.where(extWhere),
		db
			.select({ shareTotal: sql<number>`count(*)::int` })
			.from(shareComments)
			.innerJoin(shares, eq(shares.id, shareComments.shareId))
			.where(shareWhere),
	]);
	const rows = [...extRows, ...shareRows].sort((a, b) => b.createdAt.getTime() - a.createdAt.getTime()).slice(upTo - SIZE, upTo);
	const total = extTotal + shareTotal;
	const scope = slug || share ? (rows[0]?.title ?? (slug || share)) : userId ? (rows[0]?.username ?? "this user") : null;
	return {
		rows: rows.map((r) => ({ ...r, user: { id: r.userId, username: r.username, avatarUrl: r.avatarUrl } })),
		total,
		page,
		pages: Math.max(1, Math.ceil(total / SIZE)),
		q,
		slug,
		share,
		userId,
		scope,
	};
}

export async function action({ request }: Route.ActionArgs) {
	const me = await requireModerator(request);
	const form = await request.formData();
	const id = Number(form.get("id"));
	if (form.get("kind") === "share") {
		const [row] = await db
			.select({ body: shareComments.body, userId: users.id, username: users.username, slug: shares.slug })
			.from(shareComments)
			.innerJoin(users, eq(users.id, shareComments.userId))
			.innerJoin(shares, eq(shares.id, shareComments.shareId))
			.where(eq(shareComments.id, id));
		if (!row) return { ok: true };
		await db.delete(shareComments).where(eq(shareComments.id, id));
		await log(me.id, "delete-comment", { type: "user", id: row.userId, label: row.username }, `On ${row.slug}: ${row.body.slice(0, 300)}`);
		return { ok: true };
	}
	const [row] = await db
		.select({ body: comments.body, userId: users.id, username: users.username, slug: extensions.slug })
		.from(comments)
		.innerJoin(users, eq(users.id, comments.userId))
		.innerJoin(extensions, eq(extensions.id, comments.extensionId))
		.where(eq(comments.id, id));
	if (!row) return { ok: true };
	await db.delete(comments).where(eq(comments.id, id));
	await log(me.id, "delete-comment", { type: "user", id: row.userId, label: row.username }, `On ${row.slug}: ${row.body.slice(0, 300)}`);
	return { ok: true };
}

export default function AdminComments({ loaderData: d }: Route.ComponentProps) {
	const current = { q: d.q || undefined, extension: d.slug || undefined, share: d.share || undefined, user: d.userId || undefined, page: d.page };
	const to = (change: Record<string, string | number | undefined>) => query("/admin/comments", current, change);
	return (
		<>
			<Head
				title="Comments"
				sub={d.scope ? `Comments ${d.slug || d.share ? "on" : "by"} ${d.scope}, newest first.` : "Every comment on the site, newest first. Deleting one is logged."}>
				{d.scope && (
					<Link className="btn" to="/admin/comments">
						Show all comments
					</Link>
				)}
			</Head>
			<div className="filters">
				<Form method="get" role="search">
					{current.extension && <input type="hidden" name="extension" value={current.extension} />}
					{current.share && <input type="hidden" name="share" value={current.share} />}
					{current.user && <input type="hidden" name="user" value={current.user} />}
					<label className="sr" htmlFor="cq">
						Search comments
					</label>
					<input id="cq" type="search" name="q" defaultValue={d.q} placeholder="Words in the comment" />
				</Form>
			</div>
			<section className="box flush" aria-label="Comments">
				{d.rows.length ? (
					<div className="table-wrap">
						<table className="table">
							<thead>
								<tr>
									<th>By</th>
									<th>Comment</th>
									<th>On</th>
									<th>Posted</th>
									<th>
										<span className="sr">Delete</span>
									</th>
								</tr>
							</thead>
							<tbody>
								{d.rows.map((c) => (
									<Row
										key={`${c.kind}-${c.id}`}
										c={c}
										on={to(
											c.kind === "extension"
												? { extension: c.slug, share: undefined, user: undefined, page: undefined }
												: { share: c.slug, extension: undefined, user: undefined, page: undefined }
										)}
									/>
								))}
							</tbody>
						</table>
					</div>
				) : (
					<p className="a-empty">
						<strong>No comment matches.</strong>
						{d.q ? "Try other words." : "Comments show up here as people post them."}
					</p>
				)}
				<Pager page={d.page} pages={d.pages} total={d.total} href={(p) => to({ page: p })} noun={["comment", "comments"]} />
			</section>
		</>
	);
}

function Row({ c, on }: { c: Route.ComponentProps["loaderData"]["rows"][number]; on: string }) {
	const f = useFetcher();
	if (f.state !== "idle" && f.formData) return null;
	return (
		<tr>
			<td>
				<UserCell user={c.user} />
			</td>
			<td className="comment-cell">
				<span className="pre">{c.body}</span>
			</td>
			<td>
				<Link to={on}>{c.title}</Link>
				<span className="sub">
					<Link to={`${c.kind === "extension" ? "/extensions" : KINDS[c.kind].path}/${c.slug}#comments-title`}>See it on the page</Link>
				</span>
			</td>
			<td className="muted">
				<Ago at={c.createdAt} />
			</td>
			<td className="num">
				<f.Form method="post">
					<input type="hidden" name="id" value={c.id} />
					{c.kind !== "extension" && <input type="hidden" name="kind" value="share" />}
					<button className="btn quiet" aria-label={`Delete the comment by ${c.user.username}`}>
						<Icon name="trash" size={16} />
						Delete
					</button>
				</f.Form>
			</td>
		</tr>
	);
}
