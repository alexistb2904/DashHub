import { and, desc, eq, ne } from "drizzle-orm";
import { data, useNavigation } from "react-router";
import { RESERVED, USERNAME, canModerate, cookie, requireUser } from "../../../server/auth";
import { db, extensions, packs, shares, users } from "../../../server/db";
import { KINDS } from "../../../server/shares/shares";
import { purgeUploads } from "../../../server/pictures/imgur";
import { log } from "../../../server/admin/audit";
import { boundedForm } from "../../../server/feedback/feedback-content";
import { Icon } from "../../components/ui/Icon";
import { date } from "../../seo";
import { STATUS } from "../../status";
import type { Route } from "./+types/index";
import { rich, t } from "../../i18n";
import { Form, Link, redirect } from "../../link";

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
		.select({
			kind: shares.kind,
			slug: shares.slug,
			title: shares.title,
			downloads: shares.downloads,
			blocked: shares.blocked,
			review: shares.review,
			createdAt: shares.createdAt,
		})
		.from(shares)
		.where(eq(shares.authorId, user.id))
		.orderBy(desc(shares.createdAt));
	return { user: { username: user.username, avatarUrl: user.avatarUrl, provider: user.provider, createdAt: user.createdAt }, mine, shared, community };
}

export async function action({ request }: Route.ActionArgs) {
	const user = await requireUser(request);
	const f = await boundedForm(request);
	if (f.get("intent") === "rename") {
		const name = String(f.get("username") ?? "")
			.trim()
			.toLowerCase();
		if (!USERNAME.test(name)) return data({ rename: t("account.use_2_to_30_lowercase_letters") }, { status: 400 });
		const taken = await db.query.users.findFirst({ where: and(eq(users.username, name), ne(users.id, user.id)), columns: { id: true } });
		if (taken || (RESERVED.test(name) && name !== user.username && !canModerate(user))) return data({ rename: t("account.that_name_is_taken") }, { status: 400 });
		await db.update(users).set({ username: name }).where(eq(users.id, user.id));
		return { saved: true };
	}
	if (f.get("intent") === "delete") {
		if (
			String(f.get("confirm") ?? "")
				.trim()
				.toLowerCase() !== user.username
		)
			return data({ remove: t("account.type_to_confirm", user.username) }, { status: 400 });
		await purgeUploads({ userId: user.id });
		await log(user.id, "delete", { type: "user", id: user.id, label: user.username }, "Deleted their own account.");
		await db.delete(users).where(eq(users.id, user.id));
		return redirect("/", { headers: { "Set-Cookie": cookie("sid", "", 0) } });
	}
	return data({}, { status: 400 });
}

export const meta = () => [{ title: t("account.your_account") }, { name: "robots", content: "noindex" }];

export default function Account({ loaderData: d, actionData }: Route.ComponentProps) {
	const a = actionData as { rename?: string; remove?: string; saved?: boolean } | undefined;
	const nav = useNavigation();
	const busy = (intent: string) => nav.state === "submitting" && nav.formData?.get("intent") === intent;
	const provider = d.user.provider === "github" ? "GitHub" : t("common.discord");
	const renameError = a?.rename;
	const removeError = a?.remove;
	return (
		<main id="main" className="page narrow">
			<div className="profile-head">
				{d.user.avatarUrl && <img className="avatar" src={d.user.avatarUrl} width="72" height="72" alt="" referrerPolicy="no-referrer" />}
				<div>
					<h1>{t("account.your_account")}</h1>
					<p className="hint">
						{t("account.signed_in_with_since", provider, date(d.user.createdAt))}. <Link to={`/u/${d.user.username}`}>{t("account.see_your_public_page")}</Link>
					</p>
				</div>
			</div>

			<section className="section-gap stack" aria-labelledby="name-title">
				<h2 id="name-title">{t("account.name")}</h2>
				<Form method="post" className="stack" style={{ maxWidth: 460 }}>
					<label className="field">
						<span>{t("account.username")}</span>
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
						<small id="name-hint">{t("account.shown_on_your_extensions_and_comments", provider)}</small>
						{renameError && (
							<span className="error-text" role="alert">
								{renameError}
							</span>
						)}
					</label>
					<div className="actions">
						<button className="btn primary" name="intent" value="rename" disabled={busy("rename")}>
							{busy("rename") ? t("account.saving") : t("account.save")}
						</button>
						{a?.saved && (
							<span className="hint" role="status">
								{t("account.saved")}
							</span>
						)}
					</div>
				</Form>
			</section>

			<section className="section-gap" aria-labelledby="mine-title">
				<div className="shelf-head">
					<h2 id="mine-title">{t("account.your_extensions")}</h2>
					<Link className="btn primary" to="/submit">
						<Icon name="add" size={18} />
						{t("account.submit_an_extension")}
					</Link>
				</div>
				{d.mine.length ? (
					<ul className="rows">
						{d.mine.map((e) => (
							<li key={e.slug}>
								<div className="grow">
									<Link to={`/extensions/${e.slug}`}>{e.title}</Link>
									<span className="sub">
										{t(e.downloads === 1 ? "account.one_download_sent" : "account.n_downloads_sent", e.downloads, date(e.createdAt))}
										{e.reviewNote && `\n${t("account.review_note", e.reviewNote)}`}
										{e.syncError && `\n${t("account.skipped_tags", e.syncError)}`}
									</span>
								</div>
								<span className={`status ${e.status}`}>{t(STATUS[e.status])}</span>
								<Link className="btn" to={`/extensions/${e.slug}/edit`}>
									{t("account.edit")}
								</Link>
							</li>
						))}
					</ul>
				) : (
					<div className="empty">{rich("account.you_havent_published_anything_yet_the", [<strong key={0} />, <Link key={1} to="/publishing" />])}</div>
				)}
			</section>

			<section className="section-gap" aria-labelledby="shared-title">
				<div className="shelf-head">
					<h2 id="shared-title">{t("account.your_profiles")}</h2>
					<Link className="btn primary" to="/profiles/submit">
						<Icon name="add" size={18} />
						{t("account.share_a_profile")}
					</Link>
				</div>
				{d.shared.length ? (
					<ul className="rows">
						{d.shared.map((p) => (
							<li key={p.slug}>
								<div className="grow">
									<Link to={`/profiles/${p.slug}`}>{p.title}</Link>
									<span className="sub">
										{t(p.downloads === 1 ? "account.one_download_shared" : "account.n_downloads_shared", p.downloads, date(p.createdAt))}
										{p.blocked && `\n${t("account.turned_off_by_the_moderators")}`}
										{p.syncError && `\n${t("account.last_read", p.syncError)}`}
									</span>
								</div>
								<Link className="btn" to={`/profiles/${p.slug}/edit`}>
									{t("account.edit")}
								</Link>
							</li>
						))}
					</ul>
				) : (
					<div className="empty">{rich("account.you_havent_shared_a_profile_yet", [<strong key={0} />, <Link key={1} to="/profiles/submit" />])}.</div>
				)}
			</section>

			<section className="section-gap" aria-labelledby="community-title">
				<div className="shelf-head">
					<h2 id="community-title">{t("account.your_themes_and_widgets")}</h2>
					<Link className="btn primary" to="/share">
						<Icon name="add" size={18} />
						{t("account.share_one")}
					</Link>
				</div>
				{d.community.length ? (
					<ul className="rows">
						{d.community.map((s) => (
							<li key={s.slug}>
								<div className="grow">
									<Link to={`${KINDS[s.kind].path}/${s.slug}`}>{s.title}</Link>
									<span className="sub">
										{s.kind === "theme" ? t("account.theme") : t("account.widget")},{" "}
										{t(s.downloads === 1 ? "account.one_download_shared" : "account.n_downloads_shared", s.downloads, date(s.createdAt))}
										{s.review && `\n${t(s.review === "waiting" ? "account.its_html_code_is_waiting_for" : "account.a_moderator_refused_its_html_code")}`}
										{s.blocked && `\n${t("account.turned_off_by_the_moderators")}`}
									</span>
								</div>
								<Link className="btn" to={`${KINDS[s.kind].path}/${s.slug}/edit`}>
									{t("account.edit")}
								</Link>
							</li>
						))}
					</ul>
				) : (
					<div className="empty">{rich("account.you_havent_shared_a_theme_or", [<strong key={0} />, <Link key={1} to="/share" />])}.</div>
				)}
			</section>

			<section className="section-gap stack" aria-labelledby="data-title">
				<h2 id="data-title">{t("account.your_data")}</h2>
				<p className="hint">{t("account.download_a_copy_of_everything_we")}</p>
				<div className="actions">
					<a className="btn" href="/account/export" download>
						<Icon name="download" size={18} />
						{t("account.download_my_data")}
					</a>
					<Form method="post" action="/logout">
						<button className="btn">
							<Icon name="logout" size={18} />
							{t("account.sign_out")}
						</button>
					</Form>
				</div>
				<div className="danger-zone">
					<h2>{t("account.delete_your_account")}</h2>
					<p>{rich("account.this_deletes_your_account_your_extensions", [<Link key={0} to="/privacy" />])}</p>
					<Form method="post">
						<label className="sr" htmlFor="confirm">
							{t("account.type_your_username_to_confirm")}
						</label>
						<input
							id="confirm"
							type="text"
							name="confirm"
							placeholder={t("account.type_to_confirm_2", d.user.username)}
							autoComplete="off"
							aria-invalid={!!removeError}
						/>
						<button className="btn danger" name="intent" value="delete" disabled={busy("delete")}>
							<Icon name="trash" size={18} />
							{t("account.delete_my_account")}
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
