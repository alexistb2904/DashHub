import { and, eq, gt, inArray, sql } from "drizzle-orm";
import { useEffect } from "react";
import { Link, data, useFetcher, useLocation, useNavigate } from "react-router";
import { canModerate, getUser } from "../../../server/auth";
import { getExtension, hasLiked, listComments, listReleases, visible } from "../../../server/catalog";
import { categoryName } from "../../categories";
import { dashhub } from "../../../server/dashhub";
import { log } from "../../../server/audit";
import { comments, db, extensions, likes, users } from "../../../server/db";
import { env } from "../../../server/env";
import { plainText, renderMarkdown } from "../../../server/markdown";
import { syncExtension } from "../../../server/sync";
import { Comments } from "../../components/Comments";
import { Gallery } from "../../components/Gallery";
import { Icon } from "../../components/Icon";
import { CompatPanel, InstallButton, ReleaseDate, downloadUrl, useDashhubVersion } from "../../components/Install";
import { count, crumbs, date, seo } from "../../seo";
import { track } from "../../track";
import type { Route } from "./+types/extension";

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
	if (!user) return data({ error: "Sign in first." }, { status: 401 });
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
		if (body.length < 2 || body.length > 2000) return data({ error: "A comment is 2 to 2,000 characters." }, { status: 400 });
		const [{ recent }] = await db
			.select({ recent: sql<number>`count(*)::int` })
			.from(comments)
			.where(and(eq(comments.userId, user.id), gt(comments.createdAt, new Date(Date.now() - 10 * 60_000))));
		if (recent >= 5) return data({ error: "That's a lot of comments in a short time. Try again in a few minutes." }, { status: 429 });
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
	return data({ error: "Unknown action." }, { status: 400 });
}

export function meta({ loaderData: d }: Route.MetaArgs) {
	if (!d) return [{ title: "Extension not found" }];
	const { ext } = d;
	const latest = d.releases[0];
	const path = `/extensions/${ext.slug}`;
	const image = ext.images[0] ?? (ext.youtubeId ? `https://i.ytimg.com/vi/${ext.youtubeId}/hqdefault.jpg` : undefined);
	return [
		...seo({
			title: `${ext.title}, a DashHub extension`,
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
					["Extensions", "/extensions"],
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
			<nav aria-label="Breadcrumb" className="hint" style={{ marginBottom: 20 }}>
				<Link to="/extensions">Extensions</Link> / <Link to={`/extensions?category=${ext.category}`}>{categoryName(ext.category)}</Link>
			</nav>

			{ext.status !== "published" && (
				<div className={`banner${ext.status === "changes" ? " warn" : ""}`} style={{ marginBottom: 16 }} role="status">
					<Icon name={ext.status === "changes" ? "edit" : "info"} />
					<div>
						{UNPUBLISHED[ext.status]} Only {d.owner ? "you" : "the author"} and the moderators can see this page.
						{ext.reviewNote && (
							<>
								<br />
								From the review: {ext.reviewNote}
							</>
						)}
						{d.owner && (
							<>
								{" "}
								<Link to={`/extensions/${ext.slug}/edit#review-title`}>Open the review</Link>
							</>
						)}
						{d.me?.mod && !d.owner && (
							<>
								{" "}
								<Link to={`/admin/extensions/${ext.slug}`}>Open in the admin</Link>
							</>
						)}
					</div>
				</div>
			)}

			{ext.notice && (
				<div className={`banner notice-${ext.noticeLevel}`} style={{ marginBottom: 16 }} role="note">
					<Icon name={ext.noticeLevel === "info" ? "info" : "megaphone"} />
					<div>
						<strong>Note from the moderators.</strong> <span className="pre">{ext.notice}</span>
					</div>
				</div>
			)}

			{ext.blocked && (
				<div className="banner notice-danger" style={{ marginBottom: 16 }} role="note">
					<Icon name="forbid" />
					<div>
						<strong>Downloads are paused</strong> while the moderators look into this extension. If you already installed it, you may want to wait before using it.
						{ext.blockReason && <span className="pre"> {ext.blockReason}</span>}
					</div>
				</div>
			)}

			<header className="ext-head">
				{ext.logo ? (
					<img className="ext-key logo" src={ext.logo} alt="" width="88" height="88" referrerPolicy="no-referrer" />
				) : (
					<div className={`ext-key${ext.builtin ? " builtin" : ""}`} aria-hidden="true">
						{ext.title.trim()[0]?.toUpperCase()}
					</div>
				)}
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
										<Icon name="verified" size={16} label="Verified" />
									</span>
								)}
							</Link>
						) : (
							<span>Included with DashHub</span>
						)}
						{!ext.builtin && (
							<span>
								<Icon name="download" size={16} />
								{count(ext.downloads)} {ext.downloads === 1 ? "download" : "downloads"}
							</span>
						)}
						<span>
							<Icon name="heart" size={16} />
							{count(likeCount)} {likeCount === 1 ? "like" : "likes"}
						</span>
						{latest && <span>Version {latest.version}</span>}
					</div>
				</div>
				<div className="ext-actions">
					{ext.builtin ? (
						<a className="button primary" href="https://github.com/alexistb2904/DashHub/releases/latest">
							<Icon name="download" />
							Comes with DashHub
						</a>
					) : (
						<InstallButton slug={ext.slug} title={ext.title} releases={d.releases} version={version} breaks={d.breaks} blocked={ext.blocked} />
					)}
					{d.me ? (
						<like.Form method="post" data-track={liked ? undefined : "like"} data-track-extension={ext.slug}>
							<button className="button like" name="intent" value="like" aria-pressed={liked}>
								<Icon name={liked ? "heartFill" : "heart"} />
								{liked ? "Liked" : "Like"}
							</button>
						</like.Form>
					) : (
						<Link className="button like" to={`/login?next=/extensions/${ext.slug}`}>
							<Icon name="heart" />
							Like
						</Link>
					)}
					<a className="button" href={ext.repoUrl} rel="noopener">
						<Icon name={ext.repoUrl.includes("gitlab.com") ? "gitlab" : "github"} />
						Source
					</a>
					{(d.owner || d.me?.mod) && !ext.builtin && (
						<Link className="button" to={`/extensions/${ext.slug}/edit`}>
							<Icon name="edit" />
							Edit
						</Link>
					)}
				</div>
			</header>

			{(d.owner || d.me?.mod) && ext.syncError && (
				<div className="banner" style={{ marginTop: 24 }} role="status">
					<Icon name="alert" />
					<div>
						<strong>Some tags were skipped when reading the repository.</strong>
						<span style={{ display: "block", whiteSpace: "pre-line", color: "var(--text-2)" }}>{ext.syncError}</span>
					</div>
				</div>
			)}

			<div className="ext-layout">
				<div className="ext-main">
					{(ext.youtubeId || ext.images.length > 0) && (
						<section aria-label="Pictures and video">
							<Gallery title={ext.title} youtubeId={ext.youtubeId} images={ext.images} />
						</section>
					)}

					<section aria-labelledby="about">
						<h2 id="about">About</h2>
						{d.html ? <div className="prose" dangerouslySetInnerHTML={{ __html: d.html }} /> : <p className="prose">{ext.summary}</p>}
					</section>

					{!ext.builtin && (
						<section aria-labelledby="versions">
							<h2 id="versions">Versions</h2>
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
													<span className="tag">For DashHub {r.dashhub}</span>
													{i === 0 && <span className="tag">Latest</span>}
												</summary>
												<div className="body">
													{r.html ? (
														<div className="prose" dangerouslySetInnerHTML={{ __html: r.html }} />
													) : (
														<p className="hint">No release notes for this version.</p>
													)}
													{!ext.blocked && (
														<a className="btn" href={downloadUrl(ext.slug, r.tag)} data-track="download_zip" data-track-extension={ext.slug}>
															<Icon name="download" size={18} />
															Download {r.version} (.zip)
														</a>
													)}
												</div>
											</details>
										</li>
									))}
								</ul>
							) : (
								<div className="empty">
									<strong>No version yet.</strong>
									Versions appear here when the repository gets a tag like v1.0.0 with a dashhub.json file in it.
								</div>
							)}
						</section>
					)}

					<Comments items={d.comments} me={d.me} authorId={ext.authorId} next={`/extensions/${ext.slug}`} extension={ext.slug} />
				</div>

				<aside className="ext-side">
					{!ext.builtin && <CompatPanel releases={d.releases} versions={d.versions} breaks={d.breaks} version={version} onPick={pickVersion} />}
					{d.needs.length > 0 && (
						<section className="panel" aria-labelledby="needs-title">
							<h2 id="needs-title">It needs</h2>
							<p className="hint">Install these too, or it won't work.</p>
							<ul className="deps">
								{d.needs.map((x) =>
									x.kind === "extension" ? (
										<li key={x.slug}>
											<Icon name="puzzle" size={18} />
											{x.title ? (
												<Link className="what" to={`/extensions/${x.slug}`}>
													<strong>{x.title}</strong>
													<small>Extension on the marketplace</small>
												</Link>
											) : (
												<span className="what">
													<strong>{x.slug}</strong>
													<small>No longer on the marketplace</small>
												</span>
											)}
										</li>
									) : (
										<li key={x.url}>
											<Icon name="external" size={18} />
											<a className="what" href={x.url} target="_blank" rel="noopener noreferrer nofollow">
												<strong>{x.name}</strong>
												<small>App · {new URL(x.url).hostname}</small>
											</a>
										</li>
									)
								)}
							</ul>
						</section>
					)}
					<section className="panel" aria-labelledby="details-title">
						<h2 id="details-title">Details</h2>
						<dl className="facts">
							{latest && (
								<div>
									<dt>Version</dt>
									<dd>{latest.version}</dd>
								</div>
							)}
							{latest && (
								<div>
									<dt>Built for</dt>
									<dd>DashHub {latest.dashhub}</dd>
								</div>
							)}
							{(ext.releasedAt ?? ext.publishedAt) && (
								<div>
									<dt>Updated</dt>
									<dd>{date(ext.releasedAt ?? ext.publishedAt)}</dd>
								</div>
							)}
							<div>
								<dt>{ext.builtin ? "Listed" : "Published"}</dt>
								<dd>{date(ext.publishedAt ?? ext.createdAt)}</dd>
							</div>
							<div>
								<dt>Category</dt>
								<dd>
									<Link to={`/extensions?category=${ext.category}`}>{categoryName(ext.category)}</Link>
								</dd>
							</div>
							<div>
								<dt>Name in DashHub</dt>
								<dd>
									<code>{ext.slug}</code>
								</dd>
							</div>
						</dl>
					</section>
					{ext.tags.length > 0 && (
						<section className="panel" aria-labelledby="tags-title">
							<h2 id="tags-title">Tags</h2>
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
							<h2 id="owner-title">For the author</h2>
							<p className="hint">New tags are picked up about every 30 minutes. Check now if you just pushed one.</p>
							<sync.Form method="post" style={{ marginTop: 12 }}>
								<button className="btn" name="intent" value="sync" disabled={sync.state !== "idle"}>
									<Icon name="refresh" size={18} />
									{sync.state !== "idle" ? "Reading the tags…" : "Check for new versions"}
								</button>
							</sync.Form>
							{ext.syncedAt && (
								<p className="hint" style={{ marginTop: 8 }}>
									Last checked {date(ext.syncedAt)}.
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
	pending: "This extension is waiting for review.",
	changes: "The moderators asked for changes before publishing it.",
	hidden: "The moderators took this extension out of the catalog.",
	rejected: "This extension was not accepted.",
	published: "",
};
