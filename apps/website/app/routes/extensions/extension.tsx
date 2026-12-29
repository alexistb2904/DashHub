import { and, eq, gt, inArray, sql } from "drizzle-orm";
import { useEffect } from "react";
import { data, useFetcher, useLocation, useNavigate } from "react-router";
import { canModerate, getUser } from "../../../server/accounts/auth";
import { getExtension, hasLiked, listComments, listReleases, visible } from "../../../server/extensions/catalog";
import { categoryName } from "../../categories";
import { dashhub } from "../../../server/releases/dashhub";
import { log } from "../../../server/admin/audit";
import { comments, db, extensions, likes, users } from "../../../server/db";
import { env } from "../../../server/env";
import { plainText, renderMarkdown } from "../../../server/markdown";
import { syncExtension } from "../../../server/extensions/sync";
import { ExtensionIcon } from "../../components/ui/AppIcon";
import { Comments } from "../../components/store/Comments";
import { Gallery } from "../../components/store/Gallery";
import { Icon } from "../../components/ui/Icon";
import { CompatPanel, InstallButton, ReleaseDate, downloadUrl, useDashhubVersion } from "../../components/store/Install";
import { count, crumbs, date, seo } from "../../seo";
import { track } from "../../track";
import type { Route } from "./+types/extension";
import { rich, t } from "../../i18n";
import { Link } from "../../link";

export async function loader({ params, request }: Route.LoaderArgs) {
	const [row, user] = await Promise.all([getExtension(params.slug), getUser(request)]);
	if (!row || !visible(row.ext, user)) throw new Response("Not found", { status: 404 });
	const { ext } = row;
	const needed = ext.dependencies.flatMap((x) => (x.kind === "extension" ? [x.slug] : []));
	const [rels, talk, liked, info, found] = await Promise.all([
		listReleases(ext.id),
		listComments(ext.id),
		user ? hasLiked(user.id, ext.id) : false,
		dashhub(),
		needed.length
			? db
					.select({ slug: extensions.slug, title: extensions.title })
					.from(extensions)
					.where(and(inArray(extensions.slug, needed), eq(extensions.status, "published")))
			: [],
	]);
	const owner = !!user && user.id === ext.authorId;
	return {
		ext: { ...ext, syncError: owner || canModerate(user) ? ext.syncError : null, reviewNote: owner || canModerate(user) ? ext.reviewNote : null },
		html: renderMarkdown(ext.description),
		needs: ext.dependencies.map((x) => (x.kind === "extension" ? { ...x, title: found.find((f) => f.slug === x.slug)?.title ?? null } : x)),
		likes: row.likes,
		author: row.author,
		releases: rels.map((r) => ({ ...r, html: renderMarkdown(r.notes) })),
		comments: talk,
		liked,
		me: user && { id: user.id, mod: canModerate(user) },
		owner,
		breaks: info.breaks,
		versions: info.versions,
		origin: env.publicUrl,
	};
}

export async function action({ params, request }: Route.ActionArgs) {
	const user = await getUser(request);
	if (!user) return data({ error: t("store.sign_in_first") }, { status: 401 });
	const ext = await db.query.extensions.findFirst({ where: eq(extensions.slug, params.slug) });
	if (!ext || !visible(ext, user)) throw new Response("Not found", { status: 404 });
	const form = await request.formData();
	const intent = form.get("intent");

	if (intent === "like") {
		const removed = await db
			.delete(likes)
			.where(and(eq(likes.userId, user.id), eq(likes.extensionId, ext.id)))
			.returning();
		if (!removed.length) await db.insert(likes).values({ userId: user.id, extensionId: ext.id }).onConflictDoNothing();
		return { ok: true };
	}

	if (intent === "comment") {
		const body = String(form.get("body") ?? "").trim();
		if (body.length < 2 || body.length > 2000) return data({ error: t("store.a_comment_is_2_to_2") }, { status: 400 });
		const [{ recent }] = await db
			.select({ recent: sql<number>`count(*)::int` })
			.from(comments)
			.where(and(eq(comments.userId, user.id), gt(comments.createdAt, new Date(Date.now() - 10 * 60_000))));
		if (recent >= 5) return data({ error: t("store.thats_a_lot_of_comments_in") }, { status: 429 });
		await db.insert(comments).values({ extensionId: ext.id, userId: user.id, body });
		return { ok: true, posted: true };
	}

	if (intent === "delete-comment") {
		const id = Number(form.get("id"));
		const where = canModerate(user) ? eq(comments.id, id) : and(eq(comments.id, id), eq(comments.userId, user.id));
		const [gone] = await db
			.delete(comments)
			.where(and(where, eq(comments.extensionId, ext.id)))
			.returning();
		if (gone && gone.userId !== user.id) {
			const by = await db.query.users.findFirst({ where: eq(users.id, gone.userId), columns: { username: true } });
			await log(user.id, "delete-comment", { type: "user", id: gone.userId, label: by?.username ?? "someone" }, `On ${ext.slug}: ${gone.body.slice(0, 300)}`);
		}
		return { ok: true };
	}

	if (intent === "sync" && (user.id === ext.authorId || canModerate(user))) {
		// An author's sync a minute after the last one finds nothing new and only spends the Git host's quota.
		if (!canModerate(user) && ext.syncedAt && Date.now() - ext.syncedAt.getTime() < 60_000) return { ok: true };
		await syncExtension(ext, { trust: canModerate(user) });
		return { ok: true };
	}
	return data({ error: t("store.unknown_action") }, { status: 400 });
}

export function meta({ loaderData: d }: Route.MetaArgs) {
	if (!d) return [{ title: t("store.extension_not_found") }];
	const { ext } = d;
	const latest = d.releases[0];
	const path = `/extensions/${ext.slug}`;
	const image = ext.images[0] ?? (ext.youtubeId ? `https://i.ytimg.com/vi/${ext.youtubeId}/hqdefault.jpg` : undefined);
	return [
		...seo({
			title: t("store.title_extension", ext.title),
			description: ext.summary.slice(0, 300),
			origin: d.origin,
			path,
			image,
			noindex: ext.status !== "published",
			jsonLd: [
				{
					"@context": "https://schema.org",
					"@type": "SoftwareApplication",
					name: ext.title,
					description: ext.summary,
					url: d.origin + path,
					applicationCategory: "UtilitiesApplication",
					applicationSubCategory: categoryName(ext.category),
					operatingSystem: "Windows, Linux, macOS",
					isAccessibleForFree: true,
					offers: { "@type": "Offer", price: 0, priceCurrency: "USD" },
					keywords: ext.tags.join(", "),
					...(image ? { image } : {}),
					...(latest
						? {
								softwareVersion: latest.version,
								dateModified: new Date(latest.publishedAt).toISOString(),
								downloadUrl: d.origin + downloadUrl(ext.slug, latest.tag),
								softwareRequirements: `DashHub ${latest.dashhub}`,
							}
						: {}),
					...(ext.publishedAt ? { datePublished: new Date(ext.publishedAt).toISOString() } : {}),
					author: d.author ? { "@type": "Person", name: d.author.username, url: `${d.origin}/u/${d.author.username}` } : { "@type": "Organization", name: "DashHub" },
					isPartOf: { "@type": "SoftwareApplication", name: "DashHub", url: d.origin },
					codeRepository: ext.repoUrl,
					interactionStatistic: [
						{ "@type": "InteractionCounter", interactionType: "https://schema.org/LikeAction", userInteractionCount: d.likes },
						...(ext.builtin ? [] : [{ "@type": "InteractionCounter", interactionType: "https://schema.org/DownloadAction", userInteractionCount: ext.downloads }]),
					],
					...(d.comments.length
						? {
								comment: d.comments.slice(0, 5).map((c) => ({
									"@type": "Comment",
									text: c.body,
									dateCreated: new Date(c.createdAt).toISOString(),
									author: { "@type": "Person", name: c.username },
								})),
							}
						: {}),
				},
				crumbs(d.origin, [
					["DashHub", "/"],
					[t("common.extensions"), "/extensions"],
					[ext.title, path],
				]),
			],
		}),
		{ tagName: "link", rel: "alternate", type: "text/markdown", href: `${d.origin}${path}/readme.md` },
	];
}

export default function ExtensionPage({ loaderData: d }: Route.ComponentProps) {
	const { ext } = d;
	const [version, pickVersion] = useDashhubVersion(d.versions);
	const like = useFetcher<typeof action>();
	const liked = like.formData ? !d.liked : d.liked;
	const likeCount = d.likes + (liked === d.liked ? 0 : liked ? 1 : -1);
	const sync = useFetcher<typeof action>();
	const latest = d.releases[0];
	const { search, pathname } = useLocation();
	const navigate = useNavigate();
	useEffect(() => {
		if (!new URLSearchParams(search).has("submitted")) return;
		track("submit_extension", { extension: ext.slug });
		navigate(pathname, { replace: true, preventScrollReset: true });
	}, [search, pathname, ext.slug, navigate]);

	return (
		<main id="main" className="page">
			<nav aria-label={t("store.breadcrumb")} className="hint" style={{ marginBottom: 20 }}>
				<Link to="/extensions">{t("common.extensions")}</Link> / <Link to={`/extensions?category=${ext.category}`}>{categoryName(ext.category)}</Link>
			</nav>

			{ext.status !== "published" && (
				<div className={`banner${ext.status === "changes" ? " warn" : ""}`} style={{ marginBottom: 16 }} role="status">
					<Icon name={ext.status === "changes" ? "edit" : "info"} />
					<div>
						{t(UNPUBLISHED[ext.status])} {t(d.owner ? "store.only_you_and_the_moderators" : "store.only_the_author_and_the_moderators")}
						{ext.reviewNote && (
							<>
								<br />
								{t("store.from_the_review", ext.reviewNote)}
							</>
						)}
						{d.owner && (
							<>
								{" "}
								<Link to={`/extensions/${ext.slug}/edit#review-title`}>{t("store.open_the_review")}</Link>
							</>
						)}
						{d.me?.mod && !d.owner && (
							<>
								{" "}
								<Link to={`/admin/extensions/${ext.slug}`}>{t("store.open_in_the_admin")}</Link>
							</>
						)}
					</div>
				</div>
			)}

			{ext.notice && (
				<div className={`banner notice-${ext.noticeLevel}`} style={{ marginBottom: 16 }} role="note">
					<Icon name={ext.noticeLevel === "info" ? "info" : "megaphone"} />
					<div>
						<strong>{t("store.note_from_the_moderators")}</strong> <span className="pre">{ext.notice}</span>
					</div>
				</div>
			)}

			{ext.blocked && (
				<div className="banner notice-danger" style={{ marginBottom: 16 }} role="note">
					<Icon name="forbid" />
					<div>
						{rich("store.downloads_are_paused_while_the_moderators", [<strong key={0} />])}
						{ext.blockReason && <span className="pre"> {ext.blockReason}</span>}
					</div>
				</div>
			)}

			<header className="ext-head">
				<ExtensionIcon ext={ext} className="ext-key" />
				<div>
					<h1>{ext.title}</h1>
					<p className="lede">{ext.summary}</p>
					<div className="by">
						{d.author ? (
							<Link to={`/u/${d.author.username}`}>
								{d.author.avatarUrl && <img className="avatar" src={d.author.avatarUrl} width="24" height="24" alt="" referrerPolicy="no-referrer" />}
								{d.author.username}
								{d.author.verified && (
									<span className="verified">
										<Icon name="verified" size={16} label={t("store.verified")} />
									</span>
								)}
							</Link>
						) : (
							<span>{t("store.included_with_dashhub")}</span>
						)}
						{!ext.builtin && (
							<span>
								<Icon name="download" size={16} />
								{t(ext.downloads === 1 ? "store.one_download" : "store.n_downloads", count(ext.downloads))}
							</span>
						)}
						<span>
							<Icon name="heart" size={16} />
							{t(likeCount === 1 ? "store.one_like" : "store.n_likes", count(likeCount))}
						</span>
						{latest && <span>{t("store.version", latest.version)}</span>}
					</div>
				</div>
				<div className="ext-actions">
					{ext.builtin ? (
						<a className="button primary" href="https://github.com/alexistb2904/DashHub/releases/latest">
							<Icon name="download" />
							{t("store.comes_with_dashhub")}
						</a>
					) : (
						<InstallButton slug={ext.slug} title={ext.title} releases={d.releases} version={version} breaks={d.breaks} blocked={ext.blocked} />
					)}
					{d.me ? (
						<like.Form method="post" data-track={liked ? undefined : "like"} data-track-extension={ext.slug}>
							<button className="button like" name="intent" value="like" aria-pressed={liked}>
								<Icon name={liked ? "heartFill" : "heart"} />
								{liked ? t("store.liked") : t("store.like_2")}
							</button>
						</like.Form>
					) : (
						<Link className="button like" to={`/login?next=/extensions/${ext.slug}`}>
							<Icon name="heart" />
							{t("store.like_2")}
						</Link>
					)}
					<a className="button" href={ext.repoUrl} rel="noopener">
						<Icon name={ext.repoUrl.includes("gitlab.com") ? "gitlab" : "github"} />
						{t("store.source")}
					</a>
					{(d.owner || d.me?.mod) && !ext.builtin && (
						<Link className="button" to={`/extensions/${ext.slug}/edit`}>
							<Icon name="edit" />
							{t("store.edit")}
						</Link>
					)}
				</div>
			</header>

			{(d.owner || d.me?.mod) && ext.syncError && (
				<div className="banner" style={{ marginTop: 24 }} role="status">
					<Icon name="alert" />
					<div>
						<strong>{t("store.some_tags_were_skipped_when_reading")}</strong>
						<span style={{ display: "block", whiteSpace: "pre-line", color: "var(--text-2)" }}>{ext.syncError}</span>
					</div>
				</div>
			)}

			<div className="ext-layout">
				<div className="ext-main">
					{(ext.youtubeId || ext.images.length > 0) && (
						<section aria-label={t("store.pictures_and_video")}>
							<Gallery title={ext.title} youtubeId={ext.youtubeId} images={ext.images} />
						</section>
					)}

					<section aria-labelledby="about">
						<h2 id="about">{t("store.about")}</h2>
						{d.html ? <div className="prose" dangerouslySetInnerHTML={{ __html: d.html }} /> : <p className="prose">{ext.summary}</p>}
					</section>

					{!ext.builtin && (
						<section aria-labelledby="versions">
							<h2 id="versions">{t("store.versions")}</h2>
							{d.releases.length ? (
								<ul className="releases">
									{d.releases.map((r, i) => (
										<li key={r.id}>
											<details className="release" open={i === 0}>
												<summary>
													<strong>{r.version}</strong>
													<span className="when">
														<ReleaseDate at={r.publishedAt} />
													</span>
													<span className="tag">{t("store.for_dashhub", r.dashhub)}</span>
													{i === 0 && <span className="tag">{t("store.latest")}</span>}
												</summary>
												<div className="body">
													{r.html ? (
														<div className="prose" dangerouslySetInnerHTML={{ __html: r.html }} />
													) : (
														<p className="hint">{t("store.no_release_notes_for_this_version")}</p>
													)}
													{!ext.blocked && (
														<a className="btn" href={downloadUrl(ext.slug, r.tag)} data-track="download_zip" data-track-extension={ext.slug}>
															<Icon name="download" size={18} />
															{t("store.download_zip", r.version)}
														</a>
													)}
												</div>
											</details>
										</li>
									))}
								</ul>
							) : (
								<div className="empty">{rich("store.no_version_yet_versions_appear_here", [<strong key={0} />])}</div>
							)}
						</section>
					)}

					<Comments items={d.comments} me={d.me} authorId={ext.authorId} next={`/extensions/${ext.slug}`} extension={ext.slug} />
				</div>

				<aside className="ext-side">
					{!ext.builtin && <CompatPanel releases={d.releases} versions={d.versions} breaks={d.breaks} version={version} onPick={pickVersion} />}
					{d.needs.length > 0 && (
						<section className="panel" aria-labelledby="needs-title">
							<h2 id="needs-title">{t("store.it_needs")}</h2>
							<p className="hint">{t("store.install_these_too_or_it_wont")}</p>
							<ul className="deps">
								{d.needs.map((x) =>
									x.kind === "extension" ? (
										<li key={x.slug}>
											<Icon name="puzzle" size={18} />
											{x.title ? (
												<Link className="what" to={`/extensions/${x.slug}`}>
													<strong>{x.title}</strong>
													<small>{t("store.extension_on_the_marketplace")}</small>
												</Link>
											) : (
												<span className="what">
													<strong>{x.slug}</strong>
													<small>{t("store.no_longer_on_the_marketplace")}</small>
												</span>
											)}
										</li>
									) : (
										<li key={x.url}>
											<Icon name="external" size={18} />
											<a className="what" href={x.url} target="_blank" rel="noopener noreferrer nofollow">
												<strong>{x.name}</strong>
												<small>{t("store.app", new URL(x.url).hostname)}</small>
											</a>
										</li>
									)
								)}
							</ul>
						</section>
					)}
					<section className="panel" aria-labelledby="details-title">
						<h2 id="details-title">{t("store.details")}</h2>
						<dl className="facts">
							{latest && (
								<div>
									<dt>{t("store.version_2")}</dt>
									<dd>{latest.version}</dd>
								</div>
							)}
							{latest && (
								<div>
									<dt>{t("store.built_for")}</dt>
									<dd>{t("store.dashhub", latest.dashhub)}</dd>
								</div>
							)}
							{(ext.releasedAt ?? ext.publishedAt) && (
								<div>
									<dt>{t("store.updated")}</dt>
									<dd>{date(ext.releasedAt ?? ext.publishedAt)}</dd>
								</div>
							)}
							<div>
								<dt>{ext.builtin ? t("store.listed") : t("store.published")}</dt>
								<dd>{date(ext.publishedAt ?? ext.createdAt)}</dd>
							</div>
							<div>
								<dt>{t("store.category")}</dt>
								<dd>
									<Link to={`/extensions?category=${ext.category}`}>{categoryName(ext.category)}</Link>
								</dd>
							</div>
							<div>
								<dt>{t("store.name_in_dashhub")}</dt>
								<dd>
									<code>{ext.slug}</code>
								</dd>
							</div>
						</dl>
					</section>
					{ext.tags.length > 0 && (
						<section className="panel" aria-labelledby="tags-title">
							<h2 id="tags-title">{t("store.tags")}</h2>
							<div className="chips">
								{ext.tags.map((t) => (
									<Link key={t} className="tag" to={`/extensions?q=${encodeURIComponent(t)}`}>
										{t}
									</Link>
								))}
							</div>
						</section>
					)}
					{(d.owner || d.me?.mod) && !ext.builtin && (
						<section className="panel" aria-labelledby="owner-title">
							<h2 id="owner-title">{t("store.for_the_author")}</h2>
							<p className="hint">{t("store.new_tags_are_picked_up_about")}</p>
							<sync.Form method="post" style={{ marginTop: 12 }}>
								<button className="btn" name="intent" value="sync" disabled={sync.state !== "idle"}>
									<Icon name="refresh" size={18} />
									{sync.state !== "idle" ? t("store.reading_the_tags") : t("store.check_for_new_versions")}
								</button>
							</sync.Form>
							{ext.syncedAt && (
								<p className="hint" style={{ marginTop: 8 }}>
									{t("store.last_checked_2", date(ext.syncedAt))}.
								</p>
							)}
						</section>
					)}
				</aside>
			</div>
		</main>
	);
}

const UNPUBLISHED = {
	pending: "store.this_extension_is_waiting_for_review",
	changes: "store.the_moderators_asked_for_changes_before",
	hidden: "store.the_moderators_took_this_extension_out",
	rejected: "store.this_extension_was_not_accepted",
	published: "",
};
