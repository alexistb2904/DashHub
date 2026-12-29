import { and, eq, inArray } from "drizzle-orm";
import { data, useFetcher } from "react-router";
import { log } from "../../../server/admin/audit";
import { canModerate, getUser } from "../../../server/accounts/auth";
import { db, extensions, packs, users } from "../../../server/db";
import { env } from "../../../server/env";
import { renderMarkdown } from "../../../server/markdown";
import { syncPack } from "../../../server/profiles/packs";
import { Gallery } from "../../components/store/Gallery";
import { Icon } from "../../components/ui/Icon";
import { count, crumbs, date, seo } from "../../seo";
import type { Route } from "./+types/profile";
import { rich, t } from "../../i18n";
import { Link } from "../../link";

async function find(slug: string) {
	const [row] = await db
		.select({ pack: packs, author: { username: users.username, avatarUrl: users.avatarUrl, verified: users.verified } })
		.from(packs)
		.leftJoin(users, eq(users.id, packs.authorId))
		.where(eq(packs.slug, slug));
	if (!row) throw new Response("Not found", { status: 404 });
	return row;
}

export async function loader({ params, request }: Route.LoaderArgs) {
	const [{ pack, author }, user] = await Promise.all([find(params.slug), getUser(request)]);
	const owner = !!user && user.id === pack.authorId;
	const wanted = [...new Set([...pack.files.flatMap((f) => f.requires), ...pack.dependencies.flatMap((x) => (x.kind === "extension" ? [x.slug] : []))])];
	const found = wanted.length
		? await db
				.select({ slug: extensions.slug, title: extensions.title, builtin: extensions.builtin })
				.from(extensions)
				.where(and(inArray(extensions.slug, wanted), eq(extensions.status, "published")))
		: [];
	const { files, ...rest } = pack;
	return {
		pack: { ...rest, syncError: owner || canModerate(user) ? pack.syncError : null },
		files: files.map(({ data: _, ...f }) => f),
		known: Object.fromEntries(found.map((f) => [f.slug, f])),
		author,
		html: renderMarkdown(pack.description),
		owner,
		mod: canModerate(user),
		origin: env.publicUrl,
	};
}

export async function action({ params, request }: Route.ActionArgs) {
	const user = await getUser(request);
	const { pack } = await find(params.slug);
	if (!user || (user.id !== pack.authorId && !canModerate(user))) return data({ error: t("store.not_allowed") }, { status: 403 });
	if (!canModerate(user) && pack.syncedAt && Date.now() - pack.syncedAt.getTime() < 60_000) return { ok: true };
	await syncPack(pack);
	if (user.id !== pack.authorId) await log(user.id, "sync", { type: "pack", id: pack.id, label: pack.slug });
	return { ok: true };
}

export function meta({ loaderData: d }: Route.MetaArgs) {
	if (!d) return [{ title: t("store.profile_not_found") }];
	const path = `/profiles/${d.pack.slug}`;
	return [
		...seo({
			title: t("store.title_profile", d.pack.title),
			description: d.pack.summary,
			origin: d.origin,
			path,
			image: d.pack.images[0],
			noindex: d.pack.blocked,
			jsonLd: [
				{
					"@context": "https://schema.org",
					"@type": "CreativeWork",
					name: d.pack.title,
					description: d.pack.summary,
					url: d.origin + path,
					encodingFormat: "application/json",
					isAccessibleForFree: true,
					keywords: d.pack.tags.join(", "),
					...(d.pack.images[0] ? { image: d.pack.images[0] } : {}),
					...(d.pack.version ? { version: d.pack.version } : {}),
					dateCreated: new Date(d.pack.createdAt).toISOString(),
					author: d.author?.username ? { "@type": "Person", name: d.author.username, url: `${d.origin}/u/${d.author.username}` } : undefined,
					isBasedOn: d.pack.repoUrl,
					isPartOf: { "@type": "SoftwareApplication", name: "DashHub", url: d.origin },
					associatedMedia: d.files.map((f) => ({
						"@type": "MediaObject",
						name: f.name,
						encodingFormat: "application/json",
						contentUrl: `${d.origin}${path}/download?file=${encodeURIComponent(f.path)}`,
					})),
				},
				{
					"@context": "https://schema.org",
					"@type": "HowTo",
					name: t("store.import_in_dashhub", d.pack.title),
					step: [
						{ "@type": "HowToStep", name: t("store.download_the_profile"), text: t("store.on_this_page_press_download_next") },
						{ "@type": "HowToStep", name: t("store.import_it"), text: t("store.in_the_dashhub_editor_open_the_2") },
						{ "@type": "HowToStep", name: t("store.check_what_it_runs"), text: t("store.dashhub_shows_what_the_profile_runs") },
					],
				},
				crumbs(d.origin, [
					["DashHub", "/"],
					[t("common.profiles"), "/profiles"],
					[d.pack.title, path],
				]),
			],
		}),
		{ tagName: "link", rel: "alternate", type: "text/markdown", href: `${d.origin}${path}/readme.md` },
	];
}

export default function PackPage({ loaderData: d }: Route.ComponentProps) {
	const { pack, known } = d;
	const sync = useFetcher<typeof action>();
	const ext = (slug: string) => known[slug];
	return (
		<main id="main" className="page">
			<nav aria-label={t("store.breadcrumb")} className="hint" style={{ marginBottom: 20 }}>
				<Link to="/profiles">{t("common.profiles")}</Link>
			</nav>

			{pack.notice && (
				<div className={`banner notice-${pack.noticeLevel}`} style={{ marginBottom: 16 }} role="note">
					<Icon name={pack.noticeLevel === "info" ? "info" : "megaphone"} />
					<div>
						<strong>{t("store.note_from_the_moderators")}</strong> <span className="pre">{pack.notice}</span>
					</div>
				</div>
			)}
			{pack.blocked && (
				<div className="banner notice-danger" style={{ marginBottom: 16 }} role="note">
					<Icon name="forbid" />
					<div>
						{rich("store.the_moderators_turned_this_listing_off_2", [<strong key={0} />])}
						{pack.blockReason && <span className="pre"> {pack.blockReason}</span>}
					</div>
				</div>
			)}

			<header className="ext-head">
				<img className="ext-key logo" src={pack.images[0]} alt="" width="88" height="88" referrerPolicy="no-referrer" />
				<div>
					<h1>{pack.title}</h1>
					<p className="lede">{pack.summary}</p>
					<div className="by">
						{d.author?.username && (
							<Link to={`/u/${d.author.username}`}>
								{d.author.avatarUrl && <img className="avatar" src={d.author.avatarUrl} width="24" height="24" alt="" referrerPolicy="no-referrer" />}
								{d.author.username}
								{d.author.verified && (
									<span className="verified">
										<Icon name="verified" size={16} label={t("store.verified")} />
									</span>
								)}
							</Link>
						)}
						<span>
							<Icon name="download" size={16} />
							{t(pack.downloads === 1 ? "store.one_download" : "store.n_downloads", count(pack.downloads))}
						</span>
						{pack.version && <span>{t("store.version", pack.version)}</span>}
					</div>
				</div>
				<div className="ext-actions">
					<a className="button" href={pack.repoUrl} rel="noopener">
						<Icon name={pack.repoUrl.includes("gitlab.com") ? "gitlab" : "github"} />
						{t("store.source")}
					</a>
					{(d.owner || d.mod) && (
						<sync.Form method="post">
							<button className="button" disabled={sync.state !== "idle"}>
								<Icon name="refresh" />
								{sync.state !== "idle" ? t("store.reading") : t("store.read_again")}
							</button>
						</sync.Form>
					)}
					{d.owner && (
						<Link className="button" to={`/profiles/${pack.slug}/edit`}>
							<Icon name="edit" />
							{t("store.edit")}
						</Link>
					)}
				</div>
			</header>

			{pack.syncError && (
				<div className="banner" style={{ marginTop: 24 }} role="status">
					<Icon name="alert" />
					<div>
						{rich("store.the_last_read_of_the_repository", [
							<strong key={0} />,
							<span key={1} style={{ display: "block", color: "var(--text-2)" }}>
								{pack.syncError}
							</span>,
						])}
					</div>
				</div>
			)}

			<div className="ext-layout">
				<div className="ext-main">
					<section aria-label={t("store.pictures")}>
						<Gallery title={pack.title} youtubeId={null} images={pack.images} />
					</section>

					<section aria-labelledby="files-title">
						<h2 id="files-title">{d.files.length === 1 ? t("store.the_profile") : t("store.profiles", d.files.length)}</h2>
						<ul className="pack-files">
							{d.files.map((f) => (
								<li key={f.path}>
									<div className="what">
										<strong>{f.name}</strong>
										<small>
											{t(f.pages === 1 ? "store.one_page" : "store.n_pages", f.pages)},{" "}
											{t(f.widgets === 1 ? "store.one_key_or_widget" : "store.n_keys_and_widgets", f.widgets)} · <code>{f.path}</code>
										</small>
										{f.requires.length > 0 && (
											<span className="pack-needs">
												{t("store.uses")}{" "}
												{f.requires.map((r, i) => (
													<span key={r}>
														{i > 0 && ", "}
														{ext(r) ? <Link to={`/extensions/${r}`}>{ext(r).title}</Link> : <code>{r}</code>}
													</span>
												))}
											</span>
										)}
									</div>
									{!pack.blocked && (
										<a className="btn" href={`/profiles/${pack.slug}/download?file=${encodeURIComponent(f.path)}`} download>
											<Icon name="download" size={18} />
											{t("common.download")}
										</a>
									)}
								</li>
							))}
						</ul>
						<p className="hint" style={{ marginTop: 12 }}>
							{t("store.in_dashhub_open_the_profiles_panel")}
						</p>
					</section>

					<section aria-labelledby="about">
						<h2 id="about">{t("store.about")}</h2>
						{d.html ? <div className="prose" dangerouslySetInnerHTML={{ __html: d.html }} /> : <p className="prose">{pack.summary}</p>}
					</section>
				</div>

				<aside className="ext-side">
					{pack.dependencies.length > 0 && (
						<section className="panel" aria-labelledby="needs-title">
							<h2 id="needs-title">{t("store.it_needs")}</h2>
							<p className="hint">{t("store.install_these_first_or_some_keys")}</p>
							<ul className="deps">
								{pack.dependencies.map((x) =>
									x.kind === "extension" ? (
										<li key={x.slug}>
											<Icon name="puzzle" size={18} />
											<Link className="what" to={`/extensions/${x.slug}`}>
												<strong>{ext(x.slug)?.title ?? x.slug}</strong>
												<small>{t("store.extension_on_the_marketplace")}</small>
											</Link>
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
							{pack.version && (
								<div>
									<dt>{t("store.version_2")}</dt>
									<dd>{pack.version}</dd>
								</div>
							)}
							<div>
								<dt>{t("store.read_from")}</dt>
								<dd>
									<code>{pack.ref}</code>
								</dd>
							</div>
							<div>
								<dt>{t("store.shared")}</dt>
								<dd>{date(pack.createdAt)}</dd>
							</div>
							{pack.syncedAt && (
								<div>
									<dt>{t("store.last_checked")}</dt>
									<dd>{date(pack.syncedAt)}</dd>
								</div>
							)}
							{pack.tags.length > 0 && (
								<div>
									<dt>{t("store.tags")}</dt>
									<dd>
										{pack.tags.map((t, i) => (
											<span key={t}>
												{i > 0 && ", "}
												<Link to={`/profiles?q=${encodeURIComponent(t)}`}>{t}</Link>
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
