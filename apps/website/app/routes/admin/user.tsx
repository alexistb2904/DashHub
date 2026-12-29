import { and, count, desc, eq, gt, ne } from "drizzle-orm";
import { Link, data, redirect, useFetcher } from "react-router";
import { activity, log } from "../../../server/admin/audit";
import { USERNAME, requireAdmin } from "../../../server/accounts/auth";
import { comments, db, extensions, likes, sessions, shareComments, shares, users } from "../../../server/db";
import { KINDS } from "../../../server/shares/shares";
import { purgeUploads } from "../../../server/pictures/imgur";
import { isOwner } from "../../../server/announcements/webhooks";
import { ActivityLog } from "../../components/admin/Activity";
import { Ago, ExtCell, Figure, Flags, Head, ROLES, RoleBadge, StatusBadge, n } from "../../components/admin/ui";
import { Icon } from "../../components/ui/Icon";
import type { Route } from "./+types/user";

async function find(id: string) {
	const user = Number.isInteger(Number(id)) ? await db.query.users.findFirst({ where: eq(users.id, Number(id)) }) : undefined;
	if (!user) throw new Response("Not found", { status: 404 });
	return user;
}

export async function loader({ params, request }: Route.LoaderArgs) {
	const me = await requireAdmin(request);
	const user = await find(params.id);
	const [exts, said, sharesSaid, log, [{ live }], [{ liked }]] = await Promise.all([
		db
			.select({
				id: extensions.id,
				slug: extensions.slug,
				title: extensions.title,
				logo: extensions.logo,
				status: extensions.status,
				locked: extensions.locked,
				blocked: extensions.blocked,
				notice: extensions.notice,
				syncError: extensions.syncError,
				downloads: extensions.downloads,
				createdAt: extensions.createdAt,
			})
			.from(extensions)
			.where(eq(extensions.authorId, user.id))
			.orderBy(desc(extensions.createdAt)),
		db
			.select({ id: comments.id, body: comments.body, createdAt: comments.createdAt, slug: extensions.slug, title: extensions.title })
			.from(comments)
			.innerJoin(extensions, eq(extensions.id, comments.extensionId))
			.where(eq(comments.userId, user.id))
			.orderBy(desc(comments.createdAt))
			.limit(10),
		db
			.select({ id: shareComments.id, body: shareComments.body, createdAt: shareComments.createdAt, slug: shares.slug, title: shares.title, kind: shares.kind })
			.from(shareComments)
			.innerJoin(shares, eq(shares.id, shareComments.shareId))
			.where(eq(shareComments.userId, user.id))
			.orderBy(desc(shareComments.createdAt))
			.limit(10),
		activity({ aboutUser: user.id, limit: 20 }),
		db
			.select({ live: count() })
			.from(sessions)
			.where(and(eq(sessions.userId, user.id), gt(sessions.expiresAt, new Date()))),
		db.select({ liked: count() }).from(likes).where(eq(likes.userId, user.id)),
	]);
	const [[{ extCount }], [{ shareCount }]] = await Promise.all([
		db.select({ extCount: count() }).from(comments).where(eq(comments.userId, user.id)),
		db.select({ shareCount: count() }).from(shareComments).where(eq(shareComments.userId, user.id)),
	]);
	const latest = [
		...said.map((c) => ({ ...c, key: `e${c.id}`, path: `/extensions/${c.slug}` })),
		...sharesSaid.map((c) => ({ ...c, key: `s${c.id}`, path: `${KINDS[c.kind].path}/${c.slug}` })),
	]
		.sort((a, b) => b.createdAt.getTime() - a.createdAt.getTime())
		.slice(0, 10);
	return { user, exts, comments: latest, commentCount: extCount + shareCount, likes: liked, sessions: live, log: log.rows, self: me.id === user.id };
}

type Result = { ok?: string; error?: string; field?: string };

export async function action({ params, request }: Route.ActionArgs) {
	const me = await requireAdmin(request);
	const user = await find(params.id);
	if (user.id === me.id) return data<Result>({ error: "Ask another admin to change your own account." }, { status: 403 });
	if (isOwner(user) && !isOwner(me)) return data<Result>({ error: "This account runs the site. Only another account listed in ADMINS can change it." }, { status: 403 });
	const f = await request.formData();
	const intent = String(f.get("intent") ?? "");
	const target = { type: "user" as const, id: user.id, label: user.username };
	const set = (values: Partial<typeof users.$inferInsert>) => db.update(users).set(values).where(eq(users.id, user.id));
	const fail = (error: string, field?: string) => data<Result>({ error, field }, { status: 400 });

	switch (intent) {
		case "role": {
			const role = (Object.keys(ROLES) as (keyof typeof ROLES)[]).find((r) => r === f.get("role"));
			if (!role) return fail("Pick a role.");
			if (role === user.role) return { ok: "Nothing changed." };
			await set({ role });
			await log(me.id, "role", target, `${ROLES[user.role]} to ${ROLES[role]}`);
			return { ok: `${user.username} is now ${role === "admin" ? "an admin" : role === "moderator" ? "a moderator" : "a member"}.` };
		}
		case "verify":
		case "unverify":
			await set({ verified: intent === "verify" });
			await log(me.id, intent, target);
			return { ok: intent === "verify" ? "Verified badge added." : "Verified badge removed." };
		case "ban": {
			const reason = String(f.get("reason") ?? "")
				.trim()
				.slice(0, 500);
			await set({ banned: true, banReason: reason || null });
			await db.delete(sessions).where(eq(sessions.userId, user.id));
			await log(me.id, "ban", target, reason || null);
			return { ok: "Suspended and signed out everywhere." };
		}
		case "unban":
			await set({ banned: false, banReason: null });
			await log(me.id, "unban", target);
			return { ok: "Suspension lifted. They can sign in again." };
		case "sign-out":
			await db.delete(sessions).where(eq(sessions.userId, user.id));
			await log(me.id, "sign-out", target);
			return { ok: "Signed out on every device." };
		case "rename": {
			const name = String(f.get("username") ?? "")
				.trim()
				.toLowerCase();
			if (!USERNAME.test(name)) return fail("2 to 30 characters: lowercase letters, digits, dashes and underscores, starting with a letter or digit.", "username");
			if (name === user.username) return { ok: "Nothing changed." };
			const taken = await db.query.users.findFirst({ where: and(eq(users.username, name), ne(users.id, user.id)), columns: { id: true } });
			if (taken) return fail("Someone already has that name.", "username");
			await set({ username: name });
			await log(me.id, "rename", { ...target, label: name }, `${user.username} to ${name}`);
			return { ok: `Renamed to ${name}. Their old profile link stops working.` };
		}
		case "delete": {
			if (String(f.get("confirm") ?? "").trim() !== user.username) return fail(`Type ${user.username} to confirm.`, "confirm");
			await purgeUploads({ userId: user.id });
			await db.delete(users).where(eq(users.id, user.id));
			await log(me.id, "delete", target);
			return redirect("/admin/users");
		}
	}
	return fail("Unknown action.");
}

export function meta({ loaderData: d }: Route.MetaArgs) {
	return [{ title: `${d?.user.username ?? "User"} · Admin` }, { name: "robots", content: "noindex" }];
}

type D = Route.ComponentProps["loaderData"];

function Feedback({ f }: { f: ReturnType<typeof useFetcher<Result>> }) {
	if (f.state !== "idle" || !f.data) return null;
	return f.data.error ? (
		<span className="error-text" role="alert">
			{f.data.error}
		</span>
	) : (
		<span className="hint" role="status">
			{f.data.ok}
		</span>
	);
}

export default function AdminUser({ loaderData: d }: Route.ComponentProps) {
	const { user } = d;
	const downloads = d.exts.reduce((s, e) => s + e.downloads, 0);
	return (
		<>
			<Head
				back={["Users", "/admin/users"]}
				title={user.username}
				sub={
					<span className="flags">
						<RoleBadge role={user.role} />
						{user.verified && (
							<span className="flag">
								<Icon name="verified" size={13} />
								Verified
							</span>
						)}
						{user.banned && (
							<span className="flag danger">
								<Icon name="forbid" size={13} />
								Suspended
							</span>
						)}
						{d.self && <span className="muted">That's you</span>}
					</span>
				}>
				<Link className="btn" to={`/u/${user.username}`}>
					<Icon name="eye" size={16} />
					Public profile
				</Link>
				{user.profileUrl && (
					<a className="btn" href={user.profileUrl} target="_blank" rel="noopener noreferrer">
						<Icon name={user.provider === "github" ? "github" : "external"} size={16} />
						{user.provider === "github" ? "GitHub" : "Discord"}
					</a>
				)}
			</Head>

			<div className="a-grid side">
				<div className="a-grid">
					<dl className="figures">
						<Figure label="Extensions" value={d.exts.length} />
						<Figure label="Downloads of their extensions" value={downloads} />
						<Figure label="Comments" value={d.commentCount} />
						<Figure label="Likes given" value={d.likes} />
						<Figure label="Signed-in devices" value={d.sessions} />
					</dl>

					<section className="box flush" aria-labelledby="exts-title">
						<div className="box-head">
							<h2 id="exts-title">Extensions</h2>
						</div>
						{d.exts.length ? (
							<div className="table-wrap">
								<table className="table">
									<thead>
										<tr>
											<th>Extension</th>
											<th>Status</th>
											<th className="num">Downloads</th>
											<th>Sent</th>
										</tr>
									</thead>
									<tbody>
										{d.exts.map((e) => (
											<tr key={e.id}>
												<td>
													<ExtCell ext={e} />
												</td>
												<td>
													<span className="flags">
														<StatusBadge status={e.status} />
														<Flags ext={e} />
													</span>
												</td>
												<td className="num">{n(e.downloads)}</td>
												<td className="muted">
													<Ago at={e.createdAt} />
												</td>
											</tr>
										))}
									</tbody>
								</table>
							</div>
						) : (
							<p className="a-empty">No extension sent.</p>
						)}
					</section>

					<section className="box flush" aria-labelledby="said-title">
						<div className="box-head">
							<h2 id="said-title">Latest comments</h2>
							{d.commentCount > 0 && <Link to={`/admin/comments?user=${user.id}`}>All {n(d.commentCount)}</Link>}
						</div>
						{d.comments.length ? (
							<ul className="log plain">
								{d.comments.map((c) => (
									<li key={c.key}>
										<div>
											On <Link to={`${c.path}#comments-title`}>{c.title}</Link>
											<span className="detail">{c.body}</span>
										</div>
										<Ago at={c.createdAt} />
									</li>
								))}
							</ul>
						) : (
							<p className="a-empty">No comment posted.</p>
						)}
					</section>

					<section className="box flush" aria-labelledby="log-title">
						<div className="box-head">
							<h2 id="log-title">Activity</h2>
						</div>
						<ActivityLog rows={d.log} empty="Nothing logged by or about this account yet." />
					</section>
				</div>

				<div className="a-grid">
					{!d.self && <Controls d={d} />}
					<section className="box" aria-labelledby="facts-title">
						<div className="box-head">
							<h2 id="facts-title">Details</h2>
						</div>
						<dl className="facts-list">
							<div>
								<dt>Signs in with</dt>
								<dd>{user.provider === "github" ? "GitHub" : "Discord"}</dd>
							</div>
							<div>
								<dt>Joined</dt>
								<dd>
									<Ago at={user.createdAt} />
								</dd>
							</div>
							<div>
								<dt>Last seen</dt>
								<dd>{user.lastSeenAt ? <Ago at={user.lastSeenAt} /> : "Not recorded"}</dd>
							</div>
							{user.banned && (
								<div>
									<dt>Suspended because</dt>
									<dd className="pre">{user.banReason || "No reason given"}</dd>
								</div>
							)}
						</dl>
					</section>
					{!d.self && <Delete username={user.username} />}
				</div>
			</div>
		</>
	);
}

function Controls({ d }: { d: D }) {
	const { user } = d;
	const role = useFetcher<Result>();
	const badge = useFetcher<Result>();
	const ban = useFetcher<Result>();
	const out = useFetcher<Result>();
	const name = useFetcher<Result>();
	return (
		<section className="box" aria-labelledby="controls-title">
			<div className="box-head">
				<h2 id="controls-title">Manage</h2>
			</div>

			<div className="control">
				<h3>
					<Icon name="team" size={16} />
					Role
				</h3>
				<role.Form method="post" className="row" key={user.role}>
					<label className="sr" htmlFor="role">
						Role
					</label>
					<select id="role" name="role" defaultValue={user.role} style={{ width: "auto", minHeight: 40 }}>
						{(Object.keys(ROLES) as (keyof typeof ROLES)[]).map((r) => (
							<option key={r} value={r}>
								{ROLES[r]}
							</option>
						))}
					</select>
					<button className="btn" name="intent" value="role" disabled={role.state !== "idle"}>
						Change role
					</button>
					<Feedback f={role} />
				</role.Form>
			</div>

			<div className="control">
				<h3>
					<Icon name="verified" size={16} />
					Verified
				</h3>
				<p>A badge next to their name, for people you know and trust.</p>
				<badge.Form method="post" className="row">
					<button className="btn" name="intent" value={user.verified ? "unverify" : "verify"} disabled={badge.state !== "idle"}>
						{user.verified ? "Remove the badge" : "Verify"}
					</button>
					<Feedback f={badge} />
				</badge.Form>
			</div>

			<div className="control">
				<h3>
					<Icon name="edit" size={16} />
					Username
				</h3>
				<p>For names that break the rules. Their profile link changes.</p>
				<name.Form method="post" className="row" key={user.username}>
					<label className="sr" htmlFor="username">
						New username
					</label>
					<input
						id="username"
						name="username"
						defaultValue={user.username}
						autoComplete="off"
						spellCheck={false}
						style={{ flex: "1 1 160px" }}
						aria-invalid={name.data?.field === "username"}
					/>
					<button className="btn" name="intent" value="rename" disabled={name.state !== "idle"}>
						Rename
					</button>
				</name.Form>
				<Feedback f={name} />
			</div>

			<div className="control">
				<h3>
					<Icon name="forbid" size={16} />
					Suspension
				</h3>
				<p>A suspended account is signed out and can't sign in. Their extensions and comments stay up, so hide those separately if needed.</p>
				<ban.Form method="post">
					{!user.banned && (
						<>
							<label className="sr" htmlFor="reason">
								Reason
							</label>
							<textarea id="reason" name="reason" maxLength={500} placeholder="Optional. They see it when they try to sign in." />
						</>
					)}
					<div className="row">
						<button className={`btn${user.banned ? "" : " danger"}`} name="intent" value={user.banned ? "unban" : "ban"} disabled={ban.state !== "idle"}>
							{user.banned ? "Lift the suspension" : "Suspend"}
						</button>
						<Feedback f={ban} />
					</div>
				</ban.Form>
			</div>

			<div className="control">
				<h3>
					<Icon name="lock" size={16} />
					Sessions
				</h3>
				<p>
					Signed in on {n(d.sessions)} {d.sessions === 1 ? "device" : "devices"}.
				</p>
				<out.Form method="post" className="row">
					<button className="btn" name="intent" value="sign-out" disabled={out.state !== "idle" || !d.sessions}>
						Sign out everywhere
					</button>
					<Feedback f={out} />
				</out.Form>
			</div>
		</section>
	);
}

function Delete({ username }: { username: string }) {
	const f = useFetcher<Result>();
	return (
		<section className="danger-zone" aria-labelledby="delete-title">
			<h2 id="delete-title">Delete the account</h2>
			<p>Their extensions, likes, comments and uploaded pictures go with it. They can sign in again later as a new account, so suspend them if you want to keep them out.</p>
			<f.Form method="post">
				<label className="sr" htmlFor="confirm">
					Type the username to confirm
				</label>
				<input id="confirm" type="text" name="confirm" placeholder={`Type ${username}`} autoComplete="off" aria-invalid={f.data?.field === "confirm"} />
				<button className="btn danger" name="intent" value="delete" disabled={f.state !== "idle"}>
					<Icon name="trash" size={16} />
					Delete
				</button>
			</f.Form>
			<Feedback f={f} />
		</section>
	);
}
