import { and, eq, gt, sql } from "drizzle-orm";
import { useRef, useState } from "react";
import { data, useFetcher } from "react-router";
import { log } from "../../../server/admin/audit";
import { canModerate, getUser } from "../../../server/accounts/auth";
import { db, shareComments, shareRatings, users } from "../../../server/db";
import { env } from "../../../server/env";
import { renderMarkdown } from "../../../server/markdown";
import { listShareComments, readableShare, shareRating } from "../../../server/shares/share-store";
import { KINDS, isRisky, ratingText, readStars } from "../../../server/shares/shares";
import { Comments } from "../../components/store/Comments";
import { Gallery } from "../../components/store/Gallery";
import { Icon } from "../../components/ui/Icon";
import { LiveWidget, ThemeThumb } from "../../components/store/SharePreview";
import { count, crumbs, date, seo } from "../../seo";
import type { Route } from "./+types/share";
import { bare, rich, t } from "../../i18n";
import { Link } from "../../link";

export async function loader({ params, request }: Route.LoaderArgs) {
	const kind = bare(new URL(request.url).pathname).startsWith("/widgets") ? "widget" : "theme";
	const [row, user] = await Promise.all([readableShare(request, params.slug), getUser(request)]);
	if (!row || row.share.kind !== kind) throw new Response("Not found", { status: 404 });
	const { author } = row;
	const { draft, review, reviewNote, ...share } = row.share;
	const insider = !!user && (user.id === share.authorId || canModerate(user));
	const [talk, rating, mine] = await Promise.all([
		listShareComments(share.id),
		shareRating(share.id),
		user ? db.query.shareRatings.findFirst({ where: and(eq(shareRatings.userId, user.id), eq(shareRatings.shareId, share.id)), columns: { stars: true } }) : undefined,
	]);
	return {
		share,
		review: insider && review ? { status: review, note: reviewNote, update: share.approved } : null,
		html: share.description ? renderMarkdown(share.description) : "",
		author,
		owner: user?.id === share.authorId,
		mod: canModerate(user),
		me: user && { id: user.id, mod: canModerate(user) },
		comments: talk,
		rating,
		mine: mine?.stars ?? null,
		origin: env.publicUrl,
	};
}

export async function action({ params, request }: Route.ActionArgs) {
	const user = await getUser(request);
	if (!user) return data({ error: t("store.sign_in_first") }, { status: 401 });
	const kind = bare(new URL(request.url).pathname).startsWith("/widgets") ? "widget" : "theme";
	const row = await readableShare(request, params.slug);
	if (!row || row.share.kind !== kind) throw new Response("Not found", { status: 404 });
	const { share } = row;
	const form = await request.formData();
	const intent = form.get("intent");

	if (intent === "rate" || intent === "unrate") {
		if (user.id === share.authorId) return data({ error: t(kind === "theme" ? "store.you_cant_rate_your_own_theme" : "store.you_cant_rate_your_own_widget") }, { status: 403 });
		const mine = and(eq(shareRatings.userId, user.id), eq(shareRatings.shareId, share.id));
		if (intent === "unrate") await db.delete(shareRatings).where(mine);
		else {
			const stars = readStars(form.get("stars"));
			if (!stars) return data({ error: t("store.pick_1_to_5_stars") }, { status: 400 });
			await db
				.insert(shareRatings)
				.values({ userId: user.id, shareId: share.id, stars })
				.onConflictDoUpdate({ target: [shareRatings.userId, shareRatings.shareId], set: { stars, updatedAt: new Date() } });
		}
		return { ok: true };
	}

	if (intent === "comment") {
		const body = String(form.get("body") ?? "").trim();
		if (body.length < 2 || body.length > 2000) return data({ error: t("store.a_comment_is_2_to_2") }, { status: 400 });
		const [{ recent }] = await db
			.select({ recent: sql<number>`count(*)::int` })
			.from(shareComments)
			.where(and(eq(shareComments.userId, user.id), gt(shareComments.createdAt, new Date(Date.now() - 10 * 60_000))));
		if (recent >= 5) return data({ error: t("store.thats_a_lot_of_comments_in") }, { status: 429 });
		await db.insert(shareComments).values({ shareId: share.id, userId: user.id, body });
		return { ok: true, posted: true };
	}

	if (intent === "delete-comment") {
		const id = Number(form.get("id"));
		const where = canModerate(user) ? eq(shareComments.id, id) : and(eq(shareComments.id, id), eq(shareComments.userId, user.id));
		const [gone] = await db
			.delete(shareComments)
			.where(and(where, eq(shareComments.shareId, share.id)))
			.returning();
		if (gone && gone.userId !== user.id) {
			const by = await db.query.users.findFirst({ where: eq(users.id, gone.userId), columns: { username: true } });
			await log(user.id, "delete-comment", { type: "user", id: gone.userId, label: by?.username ?? "someone" }, `On ${share.slug}: ${gone.body.slice(0, 300)}`);
		}
		return { ok: true };
	}
	return data({ error: t("store.unknown_action") }, { status: 400 });
}

function copyText(text: string, done: (on: boolean) => void) {
	navigator.clipboard.writeText(text).then(() => {
		done(true);
		setTimeout(() => done(false), 2000);
	});
}

// Taking a widget with custom HTML asks first: it is someone else's code, and the warning only shows when it matters.
function TakeButtons({ text, slug, html }: { text: string; slug: string; html: boolean }) {
	const [done, setDone] = useState(false);
	const [ask, setAsk] = useState<"copy" | "download">("copy");
	const box = useRef<HTMLDialogElement>(null);
	const href = `/api/v1/shares/${slug}/download`;
	const confirm = (what: "copy" | "download") => (e: { preventDefault: () => void }) => {
		if (!html) return what === "copy" && copyText(text, setDone);
		e.preventDefault();
		setAsk(what);
		box.current?.showModal();
	};
	return (
		<>
			<button type="button" className="button primary" onClick={confirm("copy")}>
				<Icon name={done ? "check" : "copy"} />
				{done ? t("common.copied") : t("common.copy_code")}
			</button>
			<a className="button" href={href} download={`${slug}.json`} onClick={confirm("download")}>
				<Icon name="download" />
				{t("store.download_json")}
			</a>
			{html && (
				<dialog ref={box} aria-labelledby="take-title">
					<h2 id="take-title">{t("store.check_the_code_first")}</h2>
					<p>{t(ask === "copy" ? "store.this_widget_runs_html_code_copy" : "store.this_widget_runs_html_code_download")}</p>
					<div className="actions">
						<form method="dialog">
							<button className="btn">{t("store.cancel")}</button>
						</form>
						{ask === "copy" ? (
							<button
								type="button"
								className="btn primary"
								onClick={() => {
									copyText(text, setDone);
									box.current?.close();
								}}>
								{t("store.copy_anyway")}
							</button>
						) : (
							<a className="btn primary" href={href} download={`${slug}.json`} onClick={() => box.current?.close()}>
								{t("store.download_anyway")}
							</a>
						)}
					</div>
				</dialog>
			)}
		</>
	);
}

export function meta({ loaderData: d }: Route.MetaArgs) {
	if (!d) return [{ title: t("store.not_found") }];
	const k = KINDS[d.share.kind];
	const path = `${k.path}/${d.share.slug}`;
	return seo({
		title: t(d.share.kind === "theme" ? "store.title_theme" : "store.title_widget", d.share.title),
		description: d.share.summary,
		origin: d.origin,
		path,
		image: d.share.images[0],
		noindex: d.share.blocked || !d.share.approved,
		jsonLd: [
			{
				"@context": "https://schema.org",
				"@type": "CreativeWork",
				name: d.share.title,
				description: d.share.summary,
				url: d.origin + path,
				encodingFormat: "application/json",
				isAccessibleForFree: true,
				keywords: d.share.tags.join(", "),
				dateCreated: new Date(d.share.createdAt).toISOString(),
				author: { "@type": "Person", name: d.author.username, url: `${d.origin}/u/${d.author.username}` },
				isPartOf: { "@type": "SoftwareApplication", name: "DashHub", url: d.origin },
			},
			crumbs(d.origin, [
				["DashHub", "/"],
				[t(d.share.kind === "theme" ? "common.themes" : "common.widgets"), k.path],
				[d.share.title, path],
			]),
		],
	});
}

export default function SharePage({ loaderData: d }: Route.ComponentProps) {
	const { share } = d;
	const k = KINDS[share.kind];
	const code = JSON.stringify(share.data, null, 2);
	const flags = share.flags;
	const theme = share.kind === "theme";
	const [open, setOpen] = useState(false);
	const needs = !theme && Array.isArray(share.data.needs) ? (share.data.needs as string[]) : [];
	const given: unknown = (share.data as { os?: unknown }).os;
	const systems = !theme && Array.isArray(given) ? Object.entries({ windows: "Windows", macos: "macOS", linux: "Linux" }).flatMap(([id, name]) => (given.includes(id) ? [name] : [])) : [];
	return (
		<main id="main" className="page">
			<nav aria-label={t("store.breadcrumb")} className="hint" style={{ marginBottom: 20 }}>
				<Link to={k.path}>{theme ? t("common.themes") : t("common.widgets")}</Link>
			</nav>

			{share.notice && (
				<div className={`banner notice-${share.noticeLevel}`} style={{ marginBottom: 16 }} role="note">
					<Icon name={share.noticeLevel === "info" ? "info" : "megaphone"} />
					<div>
						<strong>{t("store.note_from_the_moderators")}</strong> <span className="pre">{share.notice}</span>
					</div>
				</div>
			)}
			{share.blocked && (
				<div className="banner notice-danger" style={{ marginBottom: 16 }} role="note">
					<Icon name="forbid" />
					<div>
						{rich("store.the_moderators_turned_this_listing_off", [<strong key={0} />])}
						{share.blockReason && <span className="pre"> {share.blockReason}</span>}
					</div>
				</div>
			)}

			{d.review && (
				<div className={`banner notice-${d.review.status === "waiting" ? "info" : "danger"}`} style={{ marginBottom: 16 }} role="note">
					<Icon name={d.review.status === "waiting" ? "time" : "forbid"} />
					<div>
						<strong>{d.review.status === "waiting" ? t("store.waiting_for_a_moderator") : t("store.a_moderator_refused_this_code")}</strong>{" "}
						{d.review.note && <span className="pre">{d.review.note} </span>}
						{d.review.update ? t("store.the_new_html_code_isnt_public", share.revision) : t("store.widgets_with_html_code_are_checked")}
					</div>
				</div>
			)}

			<header className="ext-head solo">
				<div>
					<h1>{share.title}</h1>
					<p className="lede">{share.summary}</p>
					<div className="by">
						<Link to={`/u/${d.author.username}`}>
							{d.author.avatarUrl && <img className="avatar" src={d.author.avatarUrl} width="24" height="24" alt="" referrerPolicy="no-referrer" />}
							{d.author.username}
							{d.author.verified && (
								<span className="verified">
									<Icon name="verified" size={16} label={t("store.verified")} />
								</span>
							)}
						</Link>
						<span>
							<Icon name="download" size={16} />
							{t(share.downloads === 1 ? "store.one_download" : "store.n_downloads", count(share.downloads))}
						</span>
						{d.rating.ratings > 0 && (
							<span>
								<Icon name="starFill" size={16} />
								{ratingText(d.rating.rating, d.rating.ratings)}
							</span>
						)}
						<span>{t("store.version_updated", share.revision, date(share.updatedAt))}</span>
					</div>
					{share.changes && (
						<p className="hint pre">
							<strong>{t("store.what_changed_2")}</strong> {share.changes}
						</p>
					)}
				</div>
				<div className="ext-actions">
					{!share.blocked && share.approved && <TakeButtons text={code} slug={share.slug} html={!!flags?.html} />}
					{d.owner && (
						<Link className="button" to={`${k.path}/${share.slug}/edit`}>
							<Icon name="edit" />
							{t("store.edit")}
						</Link>
					)}
					{d.mod && (
						<Link className="button" to={`/admin/shares?q=${encodeURIComponent(share.slug)}`}>
							<Icon name="shield" />
							{t("store.moderate")}
						</Link>
					)}
				</div>
			</header>

			<div className="ext-layout">
				<div className="ext-main">
					<section aria-label={t("store.preview")}>
						{theme ? (
							<div className="theme-modes">
								{(["dark", "light"] as const).map((mode) => (
									<figure key={mode}>
										<ThemeThumb p={share.preview} mode={mode} big />
										<figcaption>{mode === "dark" ? t("store.dark") : t("store.light")}</figcaption>
									</figure>
								))}
							</div>
						) : (
							<div className="share-preview">
								<LiveWidget p={share.preview} widget={share.data.widget} />
							</div>
						)}
					</section>

					{share.images.length > 0 && (
						<section aria-label={t("store.pictures")}>
							<Gallery title={share.title} youtubeId={null} images={share.images} />
						</section>
					)}

					{d.html && <section aria-label={t("store.description")} className="prose" dangerouslySetInnerHTML={{ __html: d.html }} />}

					<section aria-labelledby="use-title">
						<h2 id="use-title">{t("store.add_it_to_dashhub")}</h2>
						{theme ? <p className="prose">{t("store.in_the_dashhub_editor_open_settings")}</p> : <p className="prose">{t("store.in_the_dashhub_editor_open_the")}</p>}
						<details className="share-code" onToggle={(e) => setOpen(e.currentTarget.open)}>
							<summary>{t("store.show_the_code")}</summary>
							{open && (
								<pre>
									<code>{code}</code>
								</pre>
							)}
						</details>
					</section>

					<Comments items={d.comments} me={d.me} authorId={share.authorId} next={`${k.path}/${share.slug}`} share={share.slug} />
				</div>

				<aside className="ext-side">
					<Rate key={d.mine ?? 0} d={d} />
					{flags && (flags.html || flags.runs.length > 0 || !!flags.addresses?.length) && (
						<section className="panel" aria-labelledby="runs-title">
							<h2 id="runs-title">{t("store.what_it_runs")}</h2>
							<ul className="share-flags">
								{flags.html && (
									<li>
										<Icon name="terminal" size={18} />
										<span>{t("store.runs_its_own_html_code_in")}</span>
									</li>
								)}
								{flags.runs.length > 0 && (
									<li>
										<Icon name={flags.risky.length ? "alert" : "check"} size={18} />
										<span>
											{t("store.can_run")}{" "}
											{flags.runs.map((id, i) => (
												<span key={id}>
													{i > 0 && " "}
													<code className={isRisky(id) ? "risky" : undefined} title={isRisky(id) ? t("store.reaches_outside_dashhub") : undefined}>
														{id}
													</code>
												</span>
											))}
										</span>
									</li>
								)}
							</ul>
							{!!flags.addresses?.length && (
								<>
									<h3 className="share-flags-title">{t("store.connects_to")}</h3>
									<ul className="share-flags">
										{flags.addresses.map((url) => (
											<li key={url}>
												<Icon name="external" size={18} />
												<code>{url}</code>
											</li>
										))}
									</ul>
									<p className="hint">{t("store.these_addresses_belong_to_whoever_made")}</p>
								</>
							)}
							{flags.risky.length > 0 && <p className="hint">{t("store.the_highlighted_actions_reach_outside_dashhub")}</p>}
						</section>
					)}
					<section className="panel" aria-labelledby="details-title">
						<h2 id="details-title">{t("store.details")}</h2>
						<dl className="facts">
							{!theme && (
								<div>
									<dt>{t("store.type")}</dt>
									<dd>
										<code>{share.preview.type}</code>
									</dd>
								</div>
							)}
							{needs.length > 0 && (
								<div>
									<dt>{t("store.needs")}</dt>
									<dd>
										{needs.map((n, i) => (
											<span key={n}>
												{i > 0 && ", "}
												<Link to={`/extensions/${encodeURIComponent(n)}`}>{n}</Link>
											</span>
										))}
									</dd>
								</div>
							)}
							{systems.length > 0 && (
								<div>
									<dt>{t("store.works_on")}</dt>
									<dd>{systems.join(", ")}</dd>
								</div>
							)}
							{theme && share.preview.font && (
								<div>
									<dt>{t("store.font")}</dt>
									<dd>{share.preview.font}</dd>
								</div>
							)}
							<div>
								<dt>{t("store.shared")}</dt>
								<dd>{date(share.createdAt)}</dd>
							</div>
							<div>
								<dt>{t("store.updated")}</dt>
								<dd>{date(share.updatedAt)}</dd>
							</div>
							{share.tags.length > 0 && (
								<div>
									<dt>{t("store.tags")}</dt>
									<dd>
										{share.tags.map((t, i) => (
											<span key={t}>
												{i > 0 && ", "}
												<Link to={`${k.path}?q=${encodeURIComponent(t)}`}>{t}</Link>
											</span>
										))}
									</dd>
								</div>
							)}
						</dl>
					</section>
				</aside>
			</div>
		</main>
	);
}

function Rate({ d }: { d: Route.ComponentProps["loaderData"] }) {
	const f = useFetcher<typeof action>();
	const [pick, setPick] = useState(d.mine ?? 0);
	const error = f.data && "error" in f.data ? f.data.error : null;
	const k = KINDS[d.share.kind];
	return (
		<section className="panel" aria-labelledby="rate-title">
			<h2 id="rate-title">{t("store.ratings_2")}</h2>
			<p className="rating-sum">
				<Icon name="starFill" size={18} />
				{ratingText(d.rating.rating, d.rating.ratings)}
			</p>
			{d.owner ? (
				<p className="hint">{t(d.share.kind === "theme" ? "store.you_cant_rate_your_own_theme" : "store.you_cant_rate_your_own_widget")}</p>
			) : d.me ? (
				<f.Form method="post" className="rate">
					<fieldset>
						<legend>{t("store.your_rating")}</legend>
						<div className="stars">
							{[1, 2, 3, 4, 5].map((n) => (
								<label key={n}>
									<input className="sr" type="radio" name="stars" value={n} required checked={pick === n} onChange={() => setPick(n)} />
									<Icon name={n <= pick ? "starFill" : "star"} size={26} />
									<span className="sr">{t(n === 1 ? "store.one_star" : "store.n_stars", n)}</span>
								</label>
							))}
						</div>
					</fieldset>
					<div className="row">
						<button className="btn primary" name="intent" value="rate" disabled={f.state !== "idle"}>
							{d.mine ? t("store.change_rating") : t("store.rate_it")}
						</button>
						{d.mine && (
							<button className="btn quiet" name="intent" value="unrate" formNoValidate disabled={f.state !== "idle"}>
								{t("store.remove_my_rating")}
							</button>
						)}
					</div>
					{error && (
						<p className="error-text" role="alert">
							{error}
						</p>
					)}
				</f.Form>
			) : (
				<p className="hint">{rich("store.sign_in_to_rate_it", [<Link key={0} to={`/login?next=${k.path}/${d.share.slug}%23rate-title`} />])}</p>
			)}
		</section>
	);
}
