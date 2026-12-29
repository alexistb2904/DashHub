import { asc, eq, inArray, sql } from "drizzle-orm";
import { Link } from "react-router";
import { requireModerator } from "../../../server/auth";
import { db, extensions, shares, users } from "../../../server/db";
import { Ago, ExtCell, Head, StatusBadge, Tabs, UserCell, n } from "../../components/admin/ui";
import type { Route } from "./+types/queue";

const VIEWS = { pending: "Waiting for review", changes: "Waiting on the author", rejected: "Refused" } as const;
type View = keyof typeof VIEWS;

export async function loader({ request }: Route.LoaderArgs) {
	await requireModerator(request);
	const view = (Object.keys(VIEWS) as View[]).find((v) => v === new URL(request.url).searchParams.get("status")) ?? "pending";
	const [widgets, rows, counts] = await Promise.all([
		db
			.select({
				slug: shares.slug,
				title: shares.title,
				approved: shares.approved,
				updatedAt: shares.updatedAt,
				authorId: users.id,
				username: users.username,
				avatarUrl: users.avatarUrl,
			})
			.from(shares)
			.innerJoin(users, eq(users.id, shares.authorId))
			.where(eq(shares.review, "waiting"))
			.orderBy(asc(shares.updatedAt)),
		db
			.select({
				id: extensions.id,
				slug: extensions.slug,
				title: extensions.title,
				summary: extensions.summary,
				logo: extensions.logo,
				status: extensions.status,
				createdAt: extensions.createdAt,
				updatedAt: extensions.updatedAt,
				syncError: extensions.syncError,
				authorId: users.id,
				username: users.username,
				avatarUrl: users.avatarUrl,
				versions: sql<number>`(select count(*)::int from releases r where r.extension_id = "extensions"."id")`,
				messages: sql<number>`(select count(*)::int from review_messages m where m.extension_id = "extensions"."id" and m.kind = 'message')`,
				lastAt: sql<string | null>`(select max(m.created_at) from review_messages m where m.extension_id = "extensions"."id")`,
			})
			.from(extensions)
			.leftJoin(users, eq(users.id, extensions.authorId))
			.where(eq(extensions.status, view))
			.orderBy(asc(sql`coalesce(${extensions.updatedAt}, ${extensions.createdAt})`)),
		db
			.select({ status: extensions.status, n: sql<number>`count(*)::int` })
			.from(extensions)
			.where(inArray(extensions.status, Object.keys(VIEWS) as View[]))
			.groupBy(extensions.status),
	]);
	return { view, rows, widgets, counts: Object.fromEntries(counts.map((c) => [c.status, c.n])) as Partial<Record<View, number>> };
}

export default function Queue({ loaderData: d }: Route.ComponentProps) {
	return (
		<>
			<Head
				title="Review queue"
				sub="Every first submission of an extension waits here, and the HTML code of widgets each time it changes. New versions of a published extension skip the queue."
			/>
			<div className="filters">
				<Tabs
					label="Show"
					items={(Object.keys(VIEWS) as View[]).map((v) => ({
						label: VIEWS[v],
						to: v === "pending" ? "/admin/review" : `/admin/review?status=${v}`,
						current: d.view === v,
						count: (d.counts[v] ?? 0) + (v === "pending" ? d.widgets.length : 0),
					}))}
				/>
			</div>
			{d.view === "pending" && d.widgets.length > 0 && (
				<section className="box flush" aria-label="Widgets with HTML code">
					<div className="table-wrap">
						<table className="table">
							<thead>
								<tr>
									<th>Widget with HTML code</th>
									<th>Author</th>
									<th>What is new</th>
									<th>Waiting since</th>
									<th>
										<span className="sr">Open</span>
									</th>
								</tr>
							</thead>
							<tbody>
								{d.widgets.map((w) => (
									<tr key={w.slug}>
										<td>
											<Link to={`/widgets/${w.slug}`}>{w.title}</Link>
										</td>
										<td>
											<UserCell user={{ id: w.authorId, username: w.username, avatarUrl: w.avatarUrl }} />
										</td>
										<td>{w.approved ? "A change to its code" : "A new widget"}</td>
										<td className="muted">
											<Ago at={w.updatedAt} />
										</td>
										<td className="num">
											<Link className="btn" to={`/admin/shares?q=${encodeURIComponent(w.slug)}`}>
												Review
											</Link>
										</td>
									</tr>
								))}
							</tbody>
						</table>
					</div>
				</section>
			)}
			{(d.rows.length > 0 || d.view !== "pending" || !d.widgets.length) && (
				<section className="box flush" aria-label={VIEWS[d.view]}>
					{d.rows.length ? (
						<div className="table-wrap">
							<table className="table">
								<thead>
									<tr>
										<th>Extension</th>
										<th>Author</th>
										<th>Status</th>
										<th className="num">Versions</th>
										<th className="num">Messages</th>
										<th>{d.view === "pending" ? "Waiting since" : "Last change"}</th>
										<th>
											<span className="sr">Open</span>
										</th>
									</tr>
								</thead>
								<tbody>
									{d.rows.map((e) => (
										<tr key={e.id}>
											<td>
												<ExtCell ext={e} />
											</td>
											<td>
												<UserCell user={{ id: e.authorId, username: e.username, avatarUrl: e.avatarUrl }} />
											</td>
											<td>
												<StatusBadge status={e.status} />
											</td>
											<td className="num">{e.versions ? n(e.versions) : <span title="No valid tag yet, it can't be published">0</span>}</td>
											<td className="num">{n(e.messages)}</td>
											<td className="muted">
												<Ago at={e.updatedAt ?? e.createdAt} />
											</td>
											<td className="num">
												<Link className="btn" to={`/admin/extensions/${e.slug}`}>
													Review
												</Link>
											</td>
										</tr>
									))}
								</tbody>
							</table>
						</div>
					) : (
						<p className="a-empty">
							<strong>{d.view === "pending" ? "Nothing to review." : "Nothing here."}</strong>
							{d.view === "pending" ? "New submissions show up here, oldest first." : "Extensions move here when you ask for changes or refuse them."}
						</p>
					)}
				</section>
			)}
		</>
	);
}
