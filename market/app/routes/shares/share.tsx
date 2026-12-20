import { useState } from "react";
import { Link } from "react-router";
import { canModerate, getUser } from "../../../server/auth";
import { env } from "../../../server/env";
import { readableShare } from "../../../server/share-store";
import { KINDS, isRisky } from "../../../server/shares";
import { Gallery } from "../../components/Gallery";
import { Icon } from "../../components/Icon";
import { ThemeThumb, WidgetTile } from "../../components/SharePreview";
import { count, crumbs, date, seo } from "../../seo";
import type { Route } from "./+types/share";

export async function loader({ params, request }: Route.LoaderArgs) {
	const kind = new URL(request.url).pathname.startsWith("/widgets") ? "widget" : "theme";
	const [row, user] = await Promise.all([readableShare(request, params.slug), getUser(request)]);
	if (!row || row.share.kind !== kind) throw new Response("Not found", { status: 404 });
	const { share, author } = row;
	return { share, author, owner: user?.id === share.authorId, mod: canModerate(user), origin: env.publicUrl };
}

function CopyButton({ text }: { text: string }) {
	const [done, setDone] = useState(false);
	return (
		<button
			type="button"
			className="button primary"
			onClick={() =>
				navigator.clipboard.writeText(text).then(() => {
					setDone(true);
					setTimeout(() => setDone(false), 2000);
				})
			}>
			<Icon name={done ? "check" : "copy"} />
			{done ? "Copied" : "Copy code"}
		</button>
	);
}

export function meta({ loaderData: d }: Route.MetaArgs) {
	if (!d) return [{ title: "Not found" }];
	const k = KINDS[d.share.kind];
	const path = `${k.path}/${d.share.slug}`;
	return seo({
		title: `${d.share.title}, a DashHub ${k.one}`,
		description: d.share.summary,
		origin: d.origin,
		path,
		image: d.share.images[0],
		noindex: d.share.blocked,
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
				[k.many[0].toUpperCase() + k.many.slice(1), k.path],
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
	return (
		<main id="main" className="page">
			<nav aria-label="Breadcrumb" className="hint" style={{ marginBottom: 20 }}>
				<Link to={k.path}>{theme ? "Themes" : "Widgets"}</Link>
			</nav>

			{share.notice && (
				<div className={`banner notice-${share.noticeLevel}`} style={{ marginBottom: 16 }} role="note">
					<Icon name={share.noticeLevel === "info" ? "info" : "megaphone"} />
					<div>
						<strong>Note from the moderators.</strong> <span className="pre">{share.notice}</span>
					</div>
				</div>
			)}
			{share.blocked && (
				<div className="banner notice-danger" style={{ marginBottom: 16 }} role="note">
					<Icon name="forbid" />
					<div>
						<strong>The moderators turned this listing off.</strong> Only you and the moderators can see it.
						{share.blockReason && <span className="pre"> {share.blockReason}</span>}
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
									<Icon name="verified" size={16} label="Verified" />
								</span>
							)}
						</Link>
						<span>
							<Icon name="download" size={16} />
							{count(share.downloads)} {share.downloads === 1 ? "download" : "downloads"}
						</span>
					</div>
				</div>
				<div className="ext-actions">
					{!share.blocked && <CopyButton text={code} />}
					{!share.blocked && (
						<a className="button" href={`/api/v1/shares/${share.slug}/download`} download={`${share.slug}.json`}>
							<Icon name="download" />
							Download .json
						</a>
					)}
					{d.owner && (
						<Link className="button" to={`${k.path}/${share.slug}/edit`}>
							<Icon name="edit" />
							Edit
						</Link>
					)}
					{d.mod && (
						<Link className="button" to={`/admin/shares?q=${encodeURIComponent(share.slug)}`}>
							<Icon name="shield" />
							Moderate
						</Link>
					)}
				</div>
			</header>

			<div className="ext-layout">
				<div className="ext-main">
					<section aria-label="Preview">
						{theme ? (
							<div className="theme-modes">
								{(["dark", "light"] as const).map((mode) => (
									<figure key={mode}>
										<ThemeThumb p={share.preview} mode={mode} big />
										<figcaption>{mode === "dark" ? "Dark" : "Light"}</figcaption>
									</figure>
								))}
							</div>
						) : (
							<div className="share-preview">
								<WidgetTile p={share.preview} />
							</div>
						)}
					</section>

					{share.images.length > 0 && (
						<section aria-label="Pictures">
							<Gallery title={share.title} youtubeId={null} images={share.images} />
						</section>
					)}

					<section aria-labelledby="use-title">
						<h2 id="use-title">Add it to DashHub</h2>
						{theme ? (
							<p className="prose">
								In the DashHub editor, open Settings, then Appearance, and choose Store to pick it from the list, or Import and paste the code. The fonts it names come
								from your computer: when one is missing, DashHub tells you and uses a fallback.
							</p>
						) : (
							<p className="prose">
								In the DashHub editor, open the widget store and choose Add, or copy the code here, right-click an empty spot on a page and choose Paste widget code. DashHub
								shows what the widget runs before it adds it.
							</p>
						)}
						<details className="share-code" onToggle={(e) => setOpen(e.currentTarget.open)}>
							<summary>Show the code</summary>
							{open && (
								<pre>
									<code>{code}</code>
								</pre>
							)}
						</details>
					</section>
				</div>

				<aside className="ext-side">
					{flags && (flags.html || flags.runs.length > 0) && (
						<section className="panel" aria-labelledby="runs-title">
							<h2 id="runs-title">What it runs</h2>
							<ul className="share-flags">
								{flags.html && (
									<li>
										<Icon name="terminal" size={18} />
										<span>Runs its own HTML code in a sandbox.</span>
									</li>
								)}
								{flags.runs.length > 0 && (
									<li>
										<Icon name={flags.risky.length ? "alert" : "check"} size={18} />
										<span>
											Can run:{" "}
											{flags.runs.map((id, i) => (
												<span key={id}>
													{i > 0 && " "}
													<code className={isRisky(id) ? "risky" : undefined} title={isRisky(id) ? "Reaches outside DashHub: apps, keys, power or devices" : undefined}>
														{id}
													</code>
												</span>
											))}
										</span>
									</li>
								)}
							</ul>
							{flags.risky.length > 0 && <p className="hint">The highlighted actions reach outside DashHub. Only add this widget if you trust what they do.</p>}
						</section>
					)}
					<section className="panel" aria-labelledby="details-title">
						<h2 id="details-title">Details</h2>
						<dl className="facts">
							{!theme && (
								<div>
									<dt>Type</dt>
									<dd>
										<code>{share.preview.type}</code>
									</dd>
								</div>
							)}
							{needs.length > 0 && (
								<div>
									<dt>Needs</dt>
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
							{theme && share.preview.font && (
								<div>
									<dt>Font</dt>
									<dd>{share.preview.font}</dd>
								</div>
							)}
							<div>
								<dt>Shared</dt>
								<dd>{date(share.createdAt)}</dd>
							</div>
							<div>
								<dt>Updated</dt>
								<dd>{date(share.updatedAt)}</dd>
							</div>
							{share.tags.length > 0 && (
								<div>
									<dt>Tags</dt>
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
