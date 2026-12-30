import { count, eq } from "drizzle-orm";
import { useEffect, useRef } from "react";
import { Form, Link, data, redirect, useFetcher } from "react-router";
import { activity, log } from "../../../server/admin/audit";
import { requireModerator } from "../../../server/auth";
import { listReleases, needsOf } from "../../../server/extensions/catalog";
import { renderMarkdown } from "../../../server/markdown";
import { comments, db, extensions, likes, users } from "../../../server/db";
import { purgeUploads } from "../../../server/pictures/imgur";
import { say, thread } from "../../../server/extensions/review";
import { downloadsSeries } from "../../../server/admin/stats";
import { syncExtension } from "../../../server/extensions/sync";
import { ActivityLog } from "../../components/admin/Activity";
import { Feedback, type Result } from "../../components/admin/Feedback";
import { Listing } from "../../components/admin/Listing";
import { Ago, Bars, Figure, Flags, Head, StatusBadge, n } from "../../components/admin/ui";
import { Icon } from "../../components/ui/Icon";
import { Thread } from "../../components/store/Thread";
import { categoryName } from "../../categories";
import { LEVELS, type Level } from "../../status";
import { t } from "../../i18n";
import type { Route } from "./+types/extension";
import { announceExtension, later } from "../../../server/announcements/webhooks";

async function find(slug: string) {
	const ext = await db.query.extensions.findFirst({ where: eq(extensions.slug, slug) });
	if (!ext) throw new Response("Not found", { status: 404 });
	return ext;
}

export async function loader({ params, request }: Route.LoaderArgs) {
	const me = await requireModerator(request);
	const ext = await find(params.slug);
	const [author, rels, talk, series, [{ likeCount }], [{ commentCount }], log, needs] = await Promise.all([
		ext.authorId ? db.query.users.findFirst({ where: eq(users.id, ext.authorId), columns: { id: true, username: true, avatarUrl: true, banned: true, verified: true } }) : null,
		listReleases(ext.id),
		thread(ext.id, true),
		downloadsSeries(30, ext.id),
		db.select({ likeCount: count() }).from(likes).where(eq(likes.extensionId, ext.id)),
		db.select({ commentCount: count() }).from(comments).where(eq(comments.extensionId, ext.id)),
		activity({ type: "extension", targetId: ext.id, limit: 20 }),
		needsOf(ext.dependencies),
	]);
	return {
		ext,
		html: renderMarkdown(ext.description),
		needs,
		author,
		releases: rels,
		thread: talk,
		series,
		likes: likeCount,
		comments: commentCount,
		log: log.rows,
		admin: me.role === "admin",
	};
}

export async function action({ params, request }: Route.ActionArgs) {
	const me = await requireModerator(request);
	const ext = await find(params.slug);
	const f = await request.formData();
	const intent = String(f.get("intent") ?? "");
	const body = String(f.get("body") ?? "")
		.trim()
		.slice(0, 4000);
	const target = { type: "extension" as const, id: ext.id, label: ext.slug };
	const set = (values: Partial<typeof extensions.$inferInsert>) => db.update(extensions).set(values).where(eq(extensions.id, ext.id));
	const fail = (error: string, field?: string) => data<Result>({ error, field }, { status: 400 });
	const community = !ext.builtin;

	switch (intent) {
		case "message": {
			if (body.length < 2) return fail("Write a message first.", "body");
			const internal = f.get("internal") === "on";
			await say(ext.id, me.id, "message", body, internal);
			await log(me.id, internal ? "note" : "message", target, body.slice(0, 200));
			return { ok: internal ? "Note saved." : "Message sent to the author." };
		}
		case "approve": {
			if (!community) return fail("Included extensions are always listed.");
			if (!(await listReleases(ext.id)).length) return fail("It has no valid version yet. The author has to push a tag with a dashhub.json first.");
			await set({ status: "published", publishedAt: ext.publishedAt ?? new Date(), reviewNote: null });
			await say(ext.id, me.id, "approve", body);
			await log(me.id, "approve", target, body || null);
			if (!ext.publishedAt) later(announceExtension(ext.id));
			return { ok: "Published. It's in the catalog now." };
		}
		case "changes":
		case "reject": {
			if (!community) return fail("Included extensions can't be reviewed.");
			if (body.length < 2) return fail(intent === "changes" ? "Tell the author what to change." : "Tell the author why it's refused.", "body");
			await set({ status: intent === "changes" ? "changes" : "rejected", reviewNote: body });
			await say(ext.id, me.id, intent, body);
			await log(me.id, intent, target, body.slice(0, 200));
			return { ok: intent === "changes" ? "The author can see what to change." : "Refused. The author can see why." };
		}
		case "hide":
			await set({ status: "hidden", reviewNote: body || null });
			await say(ext.id, me.id, "hide", body);
			await log(me.id, "hide", target, body || null);
			return { ok: "Hidden from the catalog." };
		case "unhide":
			await set({ status: "published", reviewNote: null });
			await say(ext.id, me.id, "unhide");
			await log(me.id, "unhide", target);
			return { ok: "Back in the catalog." };
		case "lock":
		case "unlock":
			await set({ locked: intent === "lock" });
			await log(me.id, intent, target);
			return { ok: intent === "lock" ? "Locked. The author can't edit the listing." : "Unlocked." };
		case "block": {
			const reason = String(f.get("reason") ?? "")
				.trim()
				.slice(0, 500);
			await set({ blocked: true, blockReason: reason || null });
			await log(me.id, "block", target, reason || null);
			return { ok: "Downloads paused, on the site and in the app." };
		}
		case "unblock":
			await set({ blocked: false, blockReason: null });
			await log(me.id, "unblock", target);
			return { ok: "Downloads are back." };
		case "notice": {
			const text = String(f.get("notice") ?? "")
				.trim()
				.slice(0, 1000);
			const level = (Object.keys(LEVELS) as Level[]).find((l) => l === f.get("level")) ?? "info";
			if (text.length < 2) return fail("Write the notice first.", "notice");
			await set({ notice: text, noticeLevel: level });
			await log(me.id, "notice", target, text.slice(0, 200));
			return { ok: "The notice is on the extension page and in the app." };
		}
		case "clear-notice":
			await set({ notice: null });
			await log(me.id, "clear-notice", target);
			return { ok: "Notice removed." };
		case "sync":
			await syncExtension(ext);
			await log(me.id, "sync", target);
			return { ok: "Tags checked." };
		case "delete": {
			if (me.role !== "admin" || !community) throw new Response("Not found", { status: 404 });
			if (String(f.get("confirm") ?? "").trim() !== ext.slug) return fail(`Type ${ext.slug} to confirm.`, "confirm");
			await purgeUploads({ extensionIds: [ext.id] });
			await db.delete(extensions).where(eq(extensions.id, ext.id));
			await log(me.id, "delete", target, body || null);
			return redirect("/admin/extensions");
		}
	}
	return fail("Unknown action.");
}

export function meta({ loaderData: d }: Route.MetaArgs) {
	return [{ title: `${d?.ext.title ?? "Extension"} · Admin` }, { name: "robots", content: "noindex" }];
}

export default function AdminExtension({ loaderData: d }: Route.ComponentProps) {
	const { ext } = d;
	const total30 = d.series.reduce((s, p) => s + p.value, 0);
	return (
		<>
			<Head
				back={["Extensions", "/admin/extensions"]}
				title={ext.title}
				sub={
					<span className="flags">
						<code>{ext.slug}</code>
						<StatusBadge status={ext.status} />
						<Flags ext={ext} />
					</span>
				}>
				<Link className="btn" to={`/extensions/${ext.slug}`}>
					<Icon name="eye" size={16} />
					View page
				</Link>
				{!ext.builtin && (
					<Link className="btn" to={`/extensions/${ext.slug}/edit`}>
						<Icon name="edit" size={16} />
						Edit listing
					</Link>
				)}
				<a className="btn" href={ext.repoUrl} target="_blank" rel="noopener noreferrer">
					<Icon name={ext.repoUrl.includes("gitlab.com") ? "gitlab" : "github"} size={16} />
					Code
				</a>
			</Head>

			<div className="a-grid side review-page">
				<div className="a-grid">
					<section className="box the-listing" aria-labelledby="listing-title">
						<div className="box-head">
							<h2 id="listing-title">Listing</h2>
						</div>
						<Listing title={ext.title} summary={ext.summary} images={ext.images} youtubeId={ext.youtubeId} html={d.html} tags={ext.tags} needs={d.needs} />
					</section>

					{!ext.builtin && <Versions d={d} />}

					{ext.publishedAt && (
						<dl className="figures">
							<Figure label="Downloads, 30 days" value={total30} />
							<Figure label="Downloads in total" value={ext.downloads} />
							<Figure label="Likes" value={d.likes} />
							<Figure label="Comments" value={d.comments} />
							<Figure label="Versions" value={d.releases.length} />
						</dl>
					)}

					{!ext.builtin && ext.publishedAt && (
						<section className="box" aria-labelledby="dl-title">
							<div className="box-head">
								<h2 id="dl-title">Downloads per day, 30 days</h2>
							</div>
							<Bars data={d.series} unit={["download", "downloads"]} label="Downloads per day, last 30 days" />
						</section>
					)}

					<section className="box flush" aria-labelledby="log-title">
						<div className="box-head">
							<h2 id="log-title">Activity</h2>
							<Link to={`/admin/comments?extension=${ext.slug}`}>Its comments</Link>
						</div>
						<ActivityLog rows={d.log} empty="No moderation on this extension yet." />
					</section>
				</div>

				<div className="a-grid">
					{!ext.builtin && <Review d={d} />}
					<section className="box" aria-labelledby="facts-title">
						<div className="box-head">
							<h2 id="facts-title">Details</h2>
						</div>
						<dl className="facts-list">
							<div>
								<dt>Author</dt>
								<dd>
									{d.author ? (
										<Link to={`/admin/users/${d.author.id}`}>
											{d.author.username}
											{d.author.banned && " (suspended)"}
										</Link>
									) : ext.builtin ? (
										"Included with DashHub"
									) : (
										"A deleted account"
									)}
								</dd>
							</div>
							<div>
								<dt>Category</dt>
								<dd>{categoryName(ext.category)}</dd>
							</div>
							<div>
								<dt>Sent</dt>
								<dd>
									<Ago at={ext.createdAt} />
								</dd>
							</div>
							<div>
								<dt>Published</dt>
								<dd>
									<Ago at={ext.publishedAt} />
								</dd>
							</div>
							<div>
								<dt>Listing edited</dt>
								<dd>
									<Ago at={ext.updatedAt} />
								</dd>
							</div>
							<div>
								<dt>Last version</dt>
								<dd>
									<Ago at={ext.releasedAt} />
								</dd>
							</div>
							<div>
								<dt>Repository</dt>
								<dd>
									<a href={ext.repoUrl} target="_blank" rel="noopener noreferrer">
										{ext.repoUrl.replace(/^https:\/\//, "")}
									</a>
								</dd>
							</div>
						</dl>
					</section>
					{!ext.builtin && <Controls d={d} />}
					{d.admin && !ext.builtin && <Delete slug={ext.slug} />}
				</div>
			</div>
		</>
	);
}

type D = Route.ComponentProps["loaderData"];

function Review({ d }: { d: D }) {
	const f = useFetcher<Result>();
	const form = useRef<HTMLFormElement>(null);
	const { ext } = d;
	const open = ext.status === "pending" || ext.status === "changes";
	useEffect(() => {
		if (f.state === "idle" && f.data?.ok) form.current?.reset();
	}, [f.state, f.data]);
	return (
		<section className="box the-review" aria-labelledby="review-title">
			<div className="box-head">
				<h2 id="review-title">Review</h2>
				<span className="hint">The author sees messages and decisions. Internal notes stay with the moderators.</span>
			</div>
			{d.thread.length ? <Thread messages={d.thread} /> : <p className="hint">No messages yet.</p>}
			<f.Form method="post" className="decide" ref={form}>
				<label className="sr" htmlFor="body">
					Message
				</label>
				<textarea
					id="body"
					name="body"
					maxLength={4000}
					placeholder={open ? "What should change, or a word for the author when you publish it." : "A message for the author, or an internal note."}
					aria-invalid={f.data?.field === "body"}
				/>
				<div className="row">
					<label className="check">
						<input type="checkbox" name="internal" />
						Internal note
					</label>
					<button className="btn" name="intent" value="message" disabled={f.state !== "idle"}>
						<Icon name="message" size={16} />
						Send
					</button>
					<span className="spacer" />
					{open && (
						<>
							<button className="btn" name="intent" value="reject" disabled={f.state !== "idle"}>
								Refuse
							</button>
							<button className="btn" name="intent" value="changes" disabled={f.state !== "idle"}>
								<Icon name="edit" size={16} />
								Ask for changes
							</button>
							<button
								className="btn primary"
								name="intent"
								value="approve"
								disabled={f.state !== "idle" || !d.releases.length}
								title={d.releases.length ? undefined : "It has no valid version yet"}>
								<Icon name="check" size={16} />
								Publish
							</button>
						</>
					)}
					{ext.status === "rejected" && (
						<button className="btn primary" name="intent" value="approve" disabled={f.state !== "idle" || !d.releases.length}>
							<Icon name="check" size={16} />
							Publish after all
						</button>
					)}
					{ext.status === "published" && (
						<button className="btn" name="intent" value="hide" disabled={f.state !== "idle"}>
							<Icon name="eyeOff" size={16} />
							Hide from the catalog
						</button>
					)}
					{ext.status === "hidden" && (
						<button className="btn primary" name="intent" value="unhide" disabled={f.state !== "idle"}>
							<Icon name="eye" size={16} />
							Put back in the catalog
						</button>
					)}
				</div>
				<Feedback f={f} />
				{open && !d.releases.length && <p className="hint">It can't be published until the repository has a tag with a valid dashhub.json. See Versions.</p>}
			</f.Form>
		</section>
	);
}

function Versions({ d }: { d: D }) {
	const f = useFetcher<Result>();
	return (
		<section className="box flush" aria-labelledby="versions-title">
			<div className="box-head">
				<h2 id="versions-title">Versions</h2>
				<f.Form method="post">
					<button className="btn" name="intent" value="sync" disabled={f.state !== "idle"}>
						<Icon name="refresh" size={16} />
						{f.state !== "idle" ? "Reading the tags…" : "Check tags now"}
					</button>
				</f.Form>
			</div>
			{d.ext.syncError && (
				<p className="callout" style={{ padding: "0 20px 14px" }}>
					<Icon name="alert" />
					<span className="pre">Skipped tags: {d.ext.syncError}</span>
				</p>
			)}
			{d.releases.length ? (
				<table className="table">
					<thead>
						<tr>
							<th>Version</th>
							<th>Tag</th>
							<th>Built for</th>
							<th>Released</th>
						</tr>
					</thead>
					<tbody>
						{d.releases.map((r) => (
							<tr key={r.id}>
								<td>{r.version}</td>
								<td className="muted">{r.tag}</td>
								<td>DashHub {r.dashhub}</td>
								<td className="muted">
									<Ago at={r.publishedAt} />
								</td>
							</tr>
						))}
					</tbody>
				</table>
			) : (
				<p className="a-empty">No valid tag yet.</p>
			)}
			<p className="hint" style={{ padding: "10px 20px 16px" }}>
				Last checked <Ago at={d.ext.syncedAt} />.
			</p>
		</section>
	);
}

function Controls({ d }: { d: D }) {
	const { ext } = d;
	const lock = useFetcher<Result>();
	const block = useFetcher<Result>();
	const notice = useFetcher<Result>();
	return (
		<section className="box" aria-labelledby="controls-title">
			<div className="box-head">
				<h2 id="controls-title">Controls</h2>
			</div>

			<div className="control">
				<h3>
					<Icon name="lock" size={16} />
					Lock the listing
				</h3>
				<p>The author can't edit the text, pictures or repository. New versions keep coming from tags.</p>
				<lock.Form method="post" className="row">
					<button className="btn" name="intent" value={ext.locked ? "unlock" : "lock"} disabled={lock.state !== "idle"}>
						{ext.locked ? "Unlock" : "Lock"}
					</button>
					<Feedback f={lock} />
				</lock.Form>
			</div>

			<div className="control">
				<h3>
					<Icon name="forbid" size={16} />
					Pause downloads
				</h3>
				<p>Install and download stop on the site and in the app, and the page says why. Use it while you look into something odd.</p>
				<block.Form method="post">
					{!ext.blocked && (
						<>
							<label className="sr" htmlFor="reason">
								Reason shown on the page
							</label>
							<textarea
								id="reason"
								name="reason"
								maxLength={500}
								placeholder="Optional. Shown on the extension page, for example: a version sends data the description doesn't mention."
							/>
						</>
					)}
					{ext.blocked && ext.blockReason && <p className="pre">{ext.blockReason}</p>}
					<div className="row">
						<button className={`btn${ext.blocked ? "" : " danger"}`} name="intent" value={ext.blocked ? "unblock" : "block"} disabled={block.state !== "idle"}>
							{ext.blocked ? "Resume downloads" : "Pause downloads"}
						</button>
						<Feedback f={block} />
					</div>
				</block.Form>
			</div>

			<div className="control">
				<h3>
					<Icon name="megaphone" size={16} />
					Notice
				</h3>
				<p>A note on the extension page and in the app, for anything people should know before installing.</p>
				<notice.Form method="post" key={ext.notice ?? "none"}>
					<label className="sr" htmlFor="notice">
						Notice text
					</label>
					<textarea
						id="notice"
						name="notice"
						maxLength={1000}
						defaultValue={ext.notice ?? ""}
						placeholder="For example: version 1.3 needs OBS 31 or later."
						aria-invalid={notice.data?.field === "notice"}
					/>
					<div className="row">
						<label className="sr" htmlFor="level">
							Kind of notice
						</label>
						<select id="level" name="level" defaultValue={ext.noticeLevel} style={{ width: "auto", minHeight: 40 }}>
							{(Object.keys(LEVELS) as Level[]).map((l) => (
								<option key={l} value={l}>
									{t(LEVELS[l])}
								</option>
							))}
						</select>
						<button className="btn primary" name="intent" value="notice" disabled={notice.state !== "idle"}>
							{ext.notice ? "Update" : "Show notice"}
						</button>
						{ext.notice && (
							<button className="btn quiet" name="intent" value="clear-notice" disabled={notice.state !== "idle"}>
								Remove
							</button>
						)}
					</div>
					<Feedback f={notice} />
				</notice.Form>
			</div>
		</section>
	);
}

function Delete({ slug }: { slug: string }) {
	const f = useFetcher<Result>();
	return (
		<section className="danger-zone" aria-labelledby="delete-title">
			<h2 id="delete-title">Delete for good</h2>
			<p>The listing, versions, likes, comments and uploaded pictures go. The author's repository stays. Hiding it is usually enough.</p>
			<f.Form method="post">
				<label className="sr" htmlFor="confirm">
					Type the extension name to confirm
				</label>
				<input id="confirm" type="text" name="confirm" placeholder={`Type ${slug}`} autoComplete="off" aria-invalid={f.data?.field === "confirm"} />
				<button className="btn danger" name="intent" value="delete" disabled={f.state !== "idle"}>
					<Icon name="trash" size={16} />
					Delete
				</button>
			</f.Form>
			<Feedback f={f} />
		</section>
	);
}
