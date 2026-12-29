import { and, asc, desc, eq, ilike, sql, type SQL } from "drizzle-orm";
import { Form, Link } from "react-router";
import { requireAdmin } from "../../../server/accounts/auth";
import { db, users } from "../../../server/db";
import { Ago, Head, Pager, RoleBadge, Tabs, UserCell, n, query } from "../../components/admin/ui";
import { Icon } from "../../components/ui/Icon";
import type { Route } from "./+types/users";

const SIZE = 50;
const VIEWS = { all: "Everyone", admin: "Admins", moderator: "Moderators", user: "Members", verified: "Verified", banned: "Suspended" } as const;
const SORTS = { joined: "Joined", seen: "Last seen", extensions: "Extensions", comments: "Comments", name: "Name" } as const;
type View = keyof typeof VIEWS;
type Sort = keyof typeof SORTS;
const pick = <T extends string>(keys: readonly T[], v: string | null, fallback: T) => keys.find((k) => k === v) ?? fallback;

const extCount = sql<number>`(select count(*)::int from extensions e where e.author_id = "users"."id")`;
const commentCount = sql<number>`((select count(*)::int from comments c where c.user_id = "users"."id") + (select count(*)::int from share_comments c where c.user_id = "users"."id"))`;

export async function loader({ request }: Route.LoaderArgs) {
	const me = await requireAdmin(request);
	const sp = new URL(request.url).searchParams;
	const view = pick(Object.keys(VIEWS) as View[], sp.get("show"), "all");
	const sort = pick(Object.keys(SORTS) as Sort[], sp.get("sort"), "joined");
	const q = sp.get("q")?.trim().slice(0, 60) ?? "";
	const page = Math.max(1, Number(sp.get("page")) || 1);

	const filters: (SQL | undefined)[] = [];
	if (view === "admin" || view === "moderator" || view === "user") filters.push(eq(users.role, view));
	if (view === "verified") filters.push(eq(users.verified, true));
	if (view === "banned") filters.push(eq(users.banned, true));
	if (q) filters.push(ilike(users.username, `%${q.replace(/[%_\\]/g, "\\$&")}%`));
	const where = and(...filters);
	const order: Record<Sort, SQL> = {
		joined: desc(users.createdAt),
		seen: sql`${users.lastSeenAt} desc nulls last`,
		extensions: desc(extCount),
		comments: desc(commentCount),
		name: asc(users.username),
	};
	const [rows, total, [counts]] = await Promise.all([
		db
			.select({
				id: users.id,
				username: users.username,
				avatarUrl: users.avatarUrl,
				provider: users.provider,
				role: users.role,
				banned: users.banned,
				verified: users.verified,
				createdAt: users.createdAt,
				lastSeenAt: users.lastSeenAt,
				extensions: extCount,
				comments: commentCount,
			})
			.from(users)
			.where(where)
			.orderBy(order[sort], asc(users.id))
			.limit(SIZE)
			.offset((page - 1) * SIZE),
		db.$count(users, where),
		db
			.select({
				all: sql<number>`count(*)::int`,
				admin: sql<number>`(count(*) filter (where ${users.role} = 'admin'))::int`,
				moderator: sql<number>`(count(*) filter (where ${users.role} = 'moderator'))::int`,
				user: sql<number>`(count(*) filter (where ${users.role} = 'user'))::int`,
				verified: sql<number>`(count(*) filter (where ${users.verified}))::int`,
				banned: sql<number>`(count(*) filter (where ${users.banned}))::int`,
			})
			.from(users),
	]);
	return { rows, total, page, pages: Math.max(1, Math.ceil(total / SIZE)), view, sort, q, counts: counts as Record<View, number>, me: me.id };
}

export default function AdminUsers({ loaderData: d }: Route.ComponentProps) {
	const current = { show: d.view === "all" ? undefined : d.view, sort: d.sort === "joined" ? undefined : d.sort, q: d.q || undefined, page: d.page };
	const to = (change: Record<string, string | number | undefined>) => query("/admin/users", current, change);
	const sortLink = (s: Sort, label: string) => (
		<Link to={to({ sort: s === "joined" ? undefined : s })} aria-current={d.sort === s} preventScrollReset>
			{label}
			{d.sort === s && <Icon name="down" size={13} />}
		</Link>
	);
	return (
		<>
			<Head title="Users" sub="Everyone who signed in. Open someone to change their role, verify them, suspend them or see what they did." />
			<div className="a-grid side">
				<div>
					<div className="filters">
						<Form method="get" role="search">
							{current.show && <input type="hidden" name="show" value={current.show} />}
							<label className="sr" htmlFor="uq">
								Search users
							</label>
							<input id="uq" type="search" name="q" defaultValue={d.q} placeholder="Username" />
						</Form>
						<Tabs
							label="Show"
							items={(Object.keys(VIEWS) as View[]).map((v) => ({
								label: VIEWS[v],
								to: to({ show: v === "all" ? undefined : v }),
								current: d.view === v,
								count: d.counts[v],
							}))}
						/>
					</div>
					<section className="box flush" aria-label="Users">
						{d.rows.length ? (
							<div className="table-wrap">
								<table className="table">
									<thead>
										<tr>
											<th>{sortLink("name", "User")}</th>
											<th>Role</th>
											<th className="num">{sortLink("extensions", "Extensions")}</th>
											<th className="num">{sortLink("comments", "Comments")}</th>
											<th>{sortLink("joined", "Joined")}</th>
											<th>{sortLink("seen", "Last seen")}</th>
										</tr>
									</thead>
									<tbody>
										{d.rows.map((u) => (
											<tr key={u.id}>
												<td>
													<UserCell user={u} sub={`${u.provider === "github" ? "GitHub" : "Discord"}${u.id === d.me ? ", that's you" : ""}`} />
												</td>
												<td>
													<span className="flags">
														<RoleBadge role={u.role} />
														{u.verified && (
															<span className="flag">
																<Icon name="verified" size={13} />
																Verified
															</span>
														)}
														{u.banned && (
															<span className="flag danger">
																<Icon name="forbid" size={13} />
																Suspended
															</span>
														)}
													</span>
												</td>
												<td className="num">{n(u.extensions)}</td>
												<td className="num">{n(u.comments)}</td>
												<td className="muted">
													<Ago at={u.createdAt} />
												</td>
												<td className="muted">{u.lastSeenAt ? <Ago at={u.lastSeenAt} /> : "Not recorded"}</td>
											</tr>
										))}
									</tbody>
								</table>
							</div>
						) : (
							<p className="a-empty">
								<strong>Nobody matches.</strong>
								Try another filter or search.
							</p>
						)}
						<Pager page={d.page} pages={d.pages} total={d.total} href={(p) => to({ page: p })} noun={["user", "users"]} />
					</section>
				</div>

				<section className="box" aria-labelledby="roles-title">
					<div className="box-head">
						<h2 id="roles-title">What each role can do</h2>
					</div>
					<dl className="facts-list roles-list">
						<div>
							<dt>
								<RoleBadge role="user" />
							</dt>
							<dd>Sends extensions, edits their own listings, likes and comments.</dd>
						</div>
						<div>
							<dt>
								<RoleBadge role="moderator" />
							</dt>
							<dd>Reviews submissions, edits, locks and hides listings, pauses downloads, sets notices and deletes comments. Sees the analytics.</dd>
						</div>
						<div>
							<dt>
								<RoleBadge role="admin" />
							</dt>
							<dd>Everything a moderator does, plus managing users and roles and deleting extensions for good.</dd>
						</div>
					</dl>
					<p className="hint" style={{ marginTop: 12 }}>
						Verified adds a badge next to the name on the site. Suspended people can't sign in, and their extensions stay as they are.
					</p>
				</section>
			</div>
		</>
	);
}
