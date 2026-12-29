import { count, eq } from "drizzle-orm";
import { Link, data, redirect } from "react-router";
import { activity, log } from "../../../server/admin/audit";
import { requireModerator } from "../../../server/accounts/auth";
import { listReleases } from "../../../server/extensions/catalog";
import { comments, db, extensions, likes, users } from "../../../server/db";
import { purgeUploads } from "../../../server/pictures/imgur";
import { say, thread } from "../../../server/extensions/review";
import { downloadsSeries } from "../../../server/admin/stats";
import { syncExtension } from "../../../server/extensions/sync";
import { ActivityLog } from "../../components/admin/Activity";
import { Controls } from "../../components/admin/extension/Controls";
import { Delete } from "../../components/admin/extension/Delete";
import { Review } from "../../components/admin/extension/Review";
import type { Result } from "../../components/admin/extension/types";
import { Versions } from "../../components/admin/extension/Versions";
import { Ago, Bars, Figure, Flags, Head, StatusBadge, n } from "../../components/admin/ui";
import { Icon } from "../../components/ui/Icon";
import { categoryName } from "../../categories";
import { LEVELS, type Level } from "../../status";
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
	const [author, rels, talk, series, [{ likeCount }], [{ commentCount }], log] = await Promise.all([
		ext.authorId ? db.query.users.findFirst({ where: eq(users.id, ext.authorId), columns: { id: true, username: true, avatarUrl: true, banned: true, verified: true } }) : null,
		listReleases(ext.id),
		thread(ext.id, true),
		downloadsSeries(30, ext.id),
		db.select({ likeCount: count() }).from(likes).where(eq(likes.extensionId, ext.id)),
		db.select({ commentCount: count() }).from(comments).where(eq(comments.extensionId, ext.id)),
		activity({ type: "extension", targetId: ext.id, limit: 20 }),
	]);
	return { ext, author, releases: rels, thread: talk, series, likes: likeCount, comments: commentCount, log: log.rows, admin: me.role === "admin" };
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

			<div className="a-grid side">
				<div className="a-grid">
					{!ext.builtin && <Review d={d} />}

					<dl className="figures">
						<Figure label="Downloads, 30 days" value={total30} />
						<Figure label="Downloads in total" value={ext.downloads} />
						<Figure label="Likes" value={d.likes} />
						<Figure label="Comments" value={d.comments} />
						<Figure label="Versions" value={d.releases.length} />
					</dl>

					{!ext.builtin && (
						<section className="box" aria-labelledby="dl-title">
							<div className="box-head">
								<h2 id="dl-title">Downloads per day, 30 days</h2>
							</div>
							<Bars data={d.series} unit={["download", "downloads"]} label="Downloads per day, last 30 days" />
						</section>
					)}

					{!ext.builtin && <Versions d={d} />}

					<section className="box flush" aria-labelledby="log-title">
						<div className="box-head">
							<h2 id="log-title">Activity</h2>
							<Link to={`/admin/comments?extension=${ext.slug}`}>Its comments</Link>
						</div>
						<ActivityLog rows={d.log} empty="No moderation on this extension yet." />
					</section>
				</div>

				<div className="a-grid">
					{!ext.builtin && <Controls d={d} />}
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
					{d.admin && !ext.builtin && <Delete slug={ext.slug} />}
				</div>
			</div>
		</>
	);
}
