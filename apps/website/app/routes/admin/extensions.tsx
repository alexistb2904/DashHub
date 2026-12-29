import { and, asc, desc, eq, ilike, isNotNull, or, sql, type SQL } from "drizzle-orm";
import { Form, Link } from "react-router";
import { requireModerator } from "../../../server/accounts/auth";
import { db, extensions, users } from "../../../server/db";
import { Ago, ExtCell, Flags, Head, Pager, StatusBadge, Tabs, UserCell, n, query } from "../../components/admin/ui";
import { Icon } from "../../components/ui/Icon";
import type { Status } from "../../status";
import type { Route } from "./+types/extensions";

const SIZE = 50;
const VIEWS = {
	all: "All",
	published: "Published",
	pending: "Waiting",
	changes: "Changes requested",
	hidden: "Hidden",
	rejected: "Refused",
	builtin: "Included with DashHub",
} as const;
const FLAGS = { blocked: "Downloads paused", locked: "Locked", notice: "With a notice", errors: "Tag errors" } as const;
const SORTS = { updated: "Last change", new: "Newest", downloads: "Downloads", likes: "Likes", title: "Title" } as const;
type View = keyof typeof VIEWS;
type Flag = keyof typeof FLAGS;
type Sort = keyof typeof SORTS;
const pick = <T extends string>(keys: readonly T[], v: string | null, fallback: T) => keys.find((k) => k === v) ?? fallback;

const likeCount = sql<number>`(select count(*)::int from likes l where l.extension_id = "extensions"."id")`;

export async function loader({ request }: Route.LoaderArgs) {
	await requireModerator(request);
	const sp = new URL(request.url).searchParams;
	const view = pick(Object.keys(VIEWS) as View[], sp.get("status"), "all");
	const flag = pick(["", ...Object.keys(FLAGS)] as (Flag | "")[], sp.get("flag"), "");
	const sort = pick(Object.keys(SORTS) as Sort[], sp.get("sort"), "updated");
	const q = sp.get("q")?.trim().slice(0, 80) ?? "";
	const page = Math.max(1, Number(sp.get("page")) || 1);

	const filters: (SQL | undefined)[] = [];
	if (view === "builtin") filters.push(eq(extensions.builtin, true));
	else if (view !== "all") filters.push(eq(extensions.status, view as Status), eq(extensions.builtin, false));
	if (flag === "blocked") filters.push(eq(extensions.blocked, true));
	if (flag === "locked") filters.push(eq(extensions.locked, true));
	if (flag === "notice") filters.push(isNotNull(extensions.notice));
	if (flag === "errors") filters.push(isNotNull(extensions.syncError), eq(extensions.builtin, false));
	if (q) {
		const like = `%${q.replace(/[%_\\]/g, "\\$&")}%`;
		filters.push(or(ilike(extensions.title, like), ilike(extensions.slug, like), ilike(users.username, like), ilike(extensions.repoUrl, like)));
	}
	const where = and(...filters);
	const order: Record<Sort, SQL[]> = {
		updated: [sql`coalesce(${extensions.updatedAt}, ${extensions.releasedAt}, ${extensions.createdAt}) desc`],
		new: [desc(extensions.createdAt)],
		downloads: [desc(extensions.downloads)],
		likes: [desc(likeCount)],
		title: [asc(extensions.title)],
	};
	const [rows, [{ total }]] = await Promise.all([
		db
			.select({
				id: extensions.id,
				slug: extensions.slug,
				title: extensions.title,
				logo: extensions.logo,
				builtin: extensions.builtin,
				status: extensions.status,
				locked: extensions.locked,
				blocked: extensions.blocked,
				notice: extensions.notice,
				syncError: extensions.syncError,
				downloads: extensions.downloads,
				likes: likeCount,
				createdAt: extensions.createdAt,
				changedAt: sql<string>`coalesce(${extensions.updatedAt}, ${extensions.releasedAt}, ${extensions.createdAt})`,
				authorId: users.id,
				username: users.username,
				avatarUrl: users.avatarUrl,
			})
			.from(extensions)
			.leftJoin(users, eq(users.id, extensions.authorId))
			.where(where)
			.orderBy(...order[sort], asc(extensions.id))
			.limit(SIZE)
			.offset((page - 1) * SIZE),
		db
			.select({ total: sql<number>`count(*)::int` })
			.from(extensions)
			.leftJoin(users, eq(users.id, extensions.authorId))
			.where(where),
	]);
	return { rows, total, page, pages: Math.max(1, Math.ceil(total / SIZE)), view, flag, sort, q };
}

export default function AdminExtensions({ loaderData: d }: Route.ComponentProps) {
	const current = {
		status: d.view === "all" ? undefined : d.view,
		flag: d.flag || undefined,
		sort: d.sort === "updated" ? undefined : d.sort,
		q: d.q || undefined,
		page: d.page,
	};
	const to = (change: Record<string, string | number | undefined>) => query("/admin/extensions", current, change);
	const sortLink = (s: Sort, label: string) => (
		<Link to={to({ sort: s === "updated" ? undefined : s })} aria-current={d.sort === s} preventScrollReset>
			{label}
			{d.sort === s && <Icon name="down" size={13} />}
		</Link>
	);
	return (
		<>
			<Head title="Extensions" sub="Every listing, community and included. Open one to review it, edit it, lock it or pause its downloads." />
			<div className="filters">
				<Form method="get" role="search">
					{current.status && <input type="hidden" name="status" value={current.status} />}
					{current.flag && <input type="hidden" name="flag" value={current.flag} />}
					<label className="sr" htmlFor="xq">
						Search extensions
					</label>
					<input id="xq" type="search" name="q" defaultValue={d.q} placeholder="Title, name, author or repository" />
				</Form>
				<Tabs
					label="Status"
					items={(Object.keys(VIEWS) as View[]).map((v) => ({ label: VIEWS[v], to: to({ status: v === "all" ? undefined : v }), current: d.view === v }))}
				/>
				<Tabs
					label="Flags"
					items={[
						{ label: "Any flag", to: to({ flag: undefined }), current: !d.flag },
						...(Object.keys(FLAGS) as Flag[]).map((f) => ({ label: FLAGS[f], to: to({ flag: f }), current: d.flag === f })),
					]}
				/>
			</div>
			<section className="box flush" aria-label="Extensions">
				{d.rows.length ? (
					<div className="table-wrap">
						<table className="table">
							<thead>
								<tr>
									<th>{sortLink("title", "Extension")}</th>
									<th>Author</th>
									<th>Status</th>
									<th className="num">{sortLink("downloads", "Downloads")}</th>
									<th className="num">{sortLink("likes", "Likes")}</th>
									<th>{sortLink("new", "Sent")}</th>
									<th>{sortLink("updated", "Last change")}</th>
								</tr>
							</thead>
							<tbody>
								{d.rows.map((e) => (
									<tr key={e.id}>
										<td>
											<ExtCell ext={e} />
										</td>
										<td>
											{e.builtin ? (
												<span className="muted">Included with DashHub</span>
											) : (
												<UserCell user={{ id: e.authorId, username: e.username, avatarUrl: e.avatarUrl }} />
											)}
										</td>
										<td>
											<span className="flags">
												<StatusBadge status={e.status} />
												<Flags ext={e} />
											</span>
										</td>
										<td className="num">{e.builtin ? <span className="muted">Not counted</span> : n(e.downloads)}</td>
										<td className="num">{n(e.likes)}</td>
										<td className="muted">
											<Ago at={e.createdAt} />
										</td>
										<td className="muted">
											<Ago at={e.changedAt} />
										</td>
									</tr>
								))}
							</tbody>
						</table>
					</div>
				) : (
					<p className="a-empty">
						<strong>No extension matches.</strong>
						Try another status, flag or search.
					</p>
				)}
				<Pager page={d.page} pages={d.pages} total={d.total} href={(p) => to({ page: p })} noun={["extension", "extensions"]} />
			</section>
		</>
	);
}
