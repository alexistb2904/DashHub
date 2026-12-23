import { and, desc, eq, ne } from "drizzle-orm";
import { Form, Link, data, redirect, useNavigation } from "react-router";
import { USERNAME, cookie, requireUser } from "../../../server/auth";
import { db, extensions, packs, shares, users } from "../../../server/db";
import { KINDS } from "../../../server/shares";
import { purgeUploads } from "../../../server/imgur";
import { log } from "../../../server/audit";
import { Icon } from "../../components/Icon";
import { date } from "../../seo";
import { STATUS } from "../../status";
import type { Route } from "./+types/index";

export async function loader({ request }: Route.LoaderArgs) {
	const user = await requireUser(request);
	const mine = await db
		.select({
			slug: extensions.slug,
			title: extensions.title,
			status: extensions.status,
			reviewNote: extensions.reviewNote,
			downloads: extensions.downloads,
			syncError: extensions.syncError,
			createdAt: extensions.createdAt,
		})
		.from(extensions)
		.where(eq(extensions.authorId, user.id))
		.orderBy(desc(extensions.createdAt));
	const shared = await db
		.select({ slug: packs.slug, title: packs.title, downloads: packs.downloads, blocked: packs.blocked, syncError: packs.syncError, createdAt: packs.createdAt })
		.from(packs)
		.where(eq(packs.authorId, user.id))
		.orderBy(desc(packs.createdAt));
	const community = await db
		.select({ kind: shares.kind, slug: shares.slug, title: shares.title, downloads: shares.downloads, blocked: shares.blocked, review: shares.review, createdAt: shares.createdAt })
		.from(shares)
		.where(eq(shares.authorId, user.id))
		.orderBy(desc(shares.createdAt));
	return { user: { username: user.username, avatarUrl: user.avatarUrl, provider: user.provider, createdAt: user.createdAt }, mine, shared, community };
}

export async function action({ request }: Route.ActionArgs) {
	const user = await requireUser(request);
	const f = await request.formData();
	if (f.get("intent") === "rename") {
		const name = String(f.get("username") ?? "")
			.trim()
			.toLowerCase();
		if (!USERNAME.test(name)) return data({ rename: "Use 2 to 30 lowercase letters, digits, - or _, starting with a letter or a digit." }, { status: 400 });
		const taken = await db.query.users.findFirst({ where: and(eq(users.username, name), ne(users.id, user.id)), columns: { id: true } });
		if (taken) return data({ rename: "That name is taken." }, { status: 400 });
		await db.update(users).set({ username: name }).where(eq(users.id, user.id));
		return { saved: true };
	}
	if (f.get("intent") === "delete") {
		if (
			String(f.get("confirm") ?? "")
				.trim()
				.toLowerCase() !== user.username
		)
			return data({ remove: `Type ${user.username} to confirm.` }, { status: 400 });
		await purgeUploads({ userId: user.id });
		await log(user.id, "delete", { type: "user", id: user.id, label: user.username }, "Deleted their own account.");
		await db.delete(users).where(eq(users.id, user.id));
		return redirect("/", { headers: { "Set-Cookie": cookie("sid", "", 0) } });
	}
	return data({}, { status: 400 });
}

export const meta = () => [{ title: "Your account" }, { name: "robots", content: "noindex" }];

export default function Account({ loaderData: d, actionData }: Route.ComponentProps) {
	const a = actionData as { rename?: string; remove?: string; saved?: boolean } | undefined;
	const nav = useNavigation();
	const busy = (intent: string) => nav.state === "submitting" && nav.formData?.get("intent") === intent;
	const provider = d.user.provider === "github" ? "GitHub" : "Discord";
	const renameError = a?.rename;
	const removeError = a?.remove;
	return (
		<main id="main" className="page narrow">
			<div className="profile-head">
				{d.user.avatarUrl && <img className="avatar" src={d.user.avatarUrl} width="72" height="72" alt="" referrerPolicy="no-referrer" />}
				<div>
					<h1>Your account</h1>
					<p className="hint">
						Signed in with {provider} since {date(d.user.createdAt)}. <Link to={`/u/${d.user.username}`}>See your public page</Link>
					</p>
				</div>
			</div>

			<section className="section-gap stack" aria-labelledby="name-title">
				<h2 id="name-title">Name</h2>
				<Form method="post" className="stack" style={{ maxWidth: 460 }}>
					<label className="field">
						<span>Username</span>
						<input
							type="text"
							name="username"
							defaultValue={d.user.username}
							required
							maxLength={30}
							aria-invalid={!!renameError}
							aria-describedby="name-hint"
							autoComplete="username"
						/>
						<small id="name-hint">Shown on your extensions and comments. Your picture comes from {provider} and updates each time you sign in.</small>
						{renameError && (
							<span className="error-text" role="alert">
								{renameError}
							</span>
						)}
					</label>
					<div className="actions">
						<button className="btn primary" name="intent" value="rename" disabled={busy("rename")}>
							{busy("rename") ? "Saving…" : "Save"}
						</button>
						{a?.saved && (
							<span className="hint" role="status">
								Saved.
							</span>
						)}
					</div>
				</Form>
			</section>

			<section className="section-gap" aria-labelledby="mine-title">
				<div className="shelf-head">
					<h2 id="mine-title">Your extensions</h2>
					<Link className="btn primary" to="/submit">
						<Icon name="add" size={18} />
						Submit an extension
					</Link>
				</div>
				{d.mine.length ? (
					<ul className="rows">
						{d.mine.map((e) => (
							<li key={e.slug}>
								<div className="grow">
									<Link to={`/extensions/${e.slug}`}>{e.title}</Link>
									<span className="sub">
										{e.downloads} downloads, sent {date(e.createdAt)}
										{e.reviewNote ? `\nReview: ${e.reviewNote}` : ""}
										{e.syncError ? `\nSkipped tags: ${e.syncError}` : ""}
									</span>
								</div>
								<span className={`status ${e.status}`}>{STATUS[e.status]}</span>
								<Link className="btn" to={`/extensions/${e.slug}/edit`}>
									Edit
								</Link>
							</li>
						))}
					</ul>
				) : (
					<div className="empty">
						<strong>You haven't published anything yet.</strong>
						The <Link to="/publishing">publishing guide</Link> walks you through it.
					</div>
				)}
			</section>

			<section className="section-gap" aria-labelledby="shared-title">
				<div className="shelf-head">
					<h2 id="shared-title">Your profiles</h2>
					<Link className="btn primary" to="/profiles/submit">
						<Icon name="add" size={18} />
						Share a profile
					</Link>
				</div>
				{d.shared.length ? (
					<ul className="rows">
						{d.shared.map((p) => (
							<li key={p.slug}>
								<div className="grow">
									<Link to={`/profiles/${p.slug}`}>{p.title}</Link>
									<span className="sub">
										{p.downloads} downloads, shared {date(p.createdAt)}
										{p.blocked ? "\nTurned off by the moderators." : ""}
										{p.syncError ? `\nLast read: ${p.syncError}` : ""}
									</span>
								</div>
								<Link className="btn" to={`/profiles/${p.slug}/edit`}>
									Edit
								</Link>
							</li>
						))}
					</ul>
				) : (
					<div className="empty">
						<strong>You haven't shared a profile yet.</strong>
						Export one from DashHub and <Link to="/profiles/submit">share it here</Link>.
					</div>
				)}
			</section>

			<section className="section-gap" aria-labelledby="community-title">
				<div className="shelf-head">
					<h2 id="community-title">Your themes and widgets</h2>
					<Link className="btn primary" to="/share">
						<Icon name="add" size={18} />
						Share one
					</Link>
				</div>
				{d.community.length ? (
					<ul className="rows">
						{d.community.map((s) => (
							<li key={s.slug}>
								<div className="grow">
									<Link to={`${KINDS[s.kind].path}/${s.slug}`}>{s.title}</Link>
									<span className="sub">
										{s.kind === "theme" ? "Theme" : "Widget"}, {s.downloads} downloads, shared {date(s.createdAt)}
										{s.review === "waiting" ? "\nIts HTML code is waiting for a moderator." : s.review ? "\nA moderator refused its HTML code." : ""}
										{s.blocked ? "\nTurned off by the moderators." : ""}
									</span>
								</div>
								<Link className="btn" to={`${KINDS[s.kind].path}/${s.slug}/edit`}>
									Edit
								</Link>
							</li>
						))}
					</ul>
				) : (
					<div className="empty">
						<strong>You haven't shared a theme or a widget yet.</strong>
						Copy one from DashHub and <Link to="/share">share it here</Link>.
					</div>
				)}
			</section>

			<section className="section-gap stack" aria-labelledby="data-title">
				<h2 id="data-title">Your data</h2>
				<p className="hint">Download a copy of everything we store about you: your account, what you published, your likes, your ratings, your comments, your review messages and the moderation decisions about your account.</p>
				<div className="actions">
					<a className="btn" href="/account/export" download>
						<Icon name="download" size={18} />
						Download my data
					</a>
					<Form method="post" action="/logout">
						<button className="btn">
							<Icon name="logout" size={18} />
							Sign out
						</button>
					</Form>
				</div>
				<div className="danger-zone">
					<h2>Delete your account</h2>
					<p>
						This deletes your account, your extensions, profiles, themes and widgets, your likes, your ratings and your comments, right away. It can't be undone. People who already
						installed something you published keep their copy. The moderation log keeps your username, as the <Link to="/privacy">privacy policy</Link> explains.
					</p>
					<Form method="post">
						<label className="sr" htmlFor="confirm">
							Type your username to confirm
						</label>
						<input id="confirm" type="text" name="confirm" placeholder={`Type ${d.user.username} to confirm`} autoComplete="off" aria-invalid={!!removeError} />
						<button className="btn danger" name="intent" value="delete" disabled={busy("delete")}>
							<Icon name="trash" size={18} />
							Delete my account
						</button>
					</Form>
					{removeError && (
						<p className="error-text" role="alert">
							{removeError}
						</p>
					)}
				</div>
			</section>
		</main>
	);
}
