import { desc, eq, ilike, or, sql } from "drizzle-orm";
import { useState } from "react";
import { Form, Link, data, useFetcher } from "react-router";
import { log } from "../../../server/admin/audit";
import { requireModerator } from "../../../server/accounts/auth";
import { db, shares, users } from "../../../server/db";
import { purgeUploads } from "../../../server/pictures/imgur";
import { forgetShares } from "../../../server/shares/share-store";
import { type Draft, KINDS, acceptCode } from "../../../server/shares/shares";
import { Ago, Head, UserCell, n } from "../../components/admin/ui";
import { Icon } from "../../components/ui/Icon";
import { LiveWidget, ThemeThumb, WidgetTile } from "../../components/store/SharePreview";
import { LEVELS, type Level } from "../../status";
import { t } from "../../i18n";
import type { Route } from "./+types/shares";

type Result = { ok?: string; error?: string; field?: string };

export async function loader({ request }: Route.LoaderArgs) {
	const me = await requireModerator(request);
	const q = new URL(request.url).searchParams.get("q")?.trim().slice(0, 80) ?? "";
	const like = `%${q.replace(/[%_\\]/g, "\\$&")}%`;
	const rows = await db
		.select({
			id: shares.id,
			kind: shares.kind,
			slug: shares.slug,
			title: shares.title,
			image: sql<string | null>`${shares.images}[1]`,
			preview: shares.preview,
			downloads: shares.downloads,
			html: sql<boolean>`coalesce((${shares.flags}->>'html')::boolean, false)`,
			risky: sql<number>`coalesce(jsonb_array_length(${shares.flags}->'risky'), 0)`,
			approved: shares.approved,
			review: shares.review,
			revision: shares.revision,
			waiting: sql<Draft | null>`case when ${shares.review} = 'waiting' then coalesce(${shares.draft}, jsonb_build_object('data', ${shares.data}, 'flags', ${shares.flags}, 'preview', ${shares.preview}, 'changes', null)) end`,
			updatedAt: shares.updatedAt,
			blocked: shares.blocked,
			blockReason: shares.blockReason,
			notice: shares.notice,
			noticeLevel: shares.noticeLevel,
			createdAt: shares.createdAt,
			authorId: users.id,
			username: users.username,
			avatarUrl: users.avatarUrl,
		})
		.from(shares)
		.innerJoin(users, eq(users.id, shares.authorId))
		.where(q ? or(ilike(shares.title, like), ilike(shares.slug, like), ilike(users.username, like)) : undefined)
		.orderBy(desc(shares.createdAt))
		.limit(200);
	return { rows, q, admin: me.role === "admin" };
}

export async function action({ request }: Route.ActionArgs) {
	const me = await requireModerator(request);
	const f = await request.formData();
	const share = await db.query.shares.findFirst({ where: eq(shares.slug, String(f.get("slug") ?? "")) });
	if (!share) throw new Response("Not found", { status: 404 });
	const target = { type: "share" as const, id: share.id, label: share.slug };
	const set = async (values: Partial<typeof shares.$inferInsert>) => {
		await db.update(shares).set(values).where(eq(shares.id, share.id));
		forgetShares();
	};
	const fail = (error: string, field?: string) => data<Result>({ error, field }, { status: 400 });

	switch (String(f.get("intent"))) {
		case "approve":
		case "refuse": {
			const accept = f.get("intent") === "approve";
			const reason = String(f.get("reason") ?? "")
				.trim()
				.slice(0, 500);
			if (!accept && reason.length < 2) return fail("Tell the author why.", "reason");
			const done = await db.transaction(async (tx) => {
				const [now] = await tx.select().from(shares).where(eq(shares.id, share.id)).for("update");
				if (now?.review !== "waiting" || String(now.updatedAt.getTime()) !== f.get("seen")) return false;
				await tx
					.update(shares)
					.set(accept ? { ...acceptCode(now), updatedAt: new Date(), ...(!now.approved && { createdAt: new Date() }) } : { review: "refused", reviewNote: reason })
					.where(eq(shares.id, share.id));
				return true;
			});
			if (!done) return fail("This code changed or was reviewed since you opened the page. Reload it and look again.");
			forgetShares();
			await log(me.id, accept ? "approve" : "reject", target, reason || null);
			return { ok: accept ? "Accepted. It's public." : "Refused. The author sees why." };
		}
		case "block": {
			const reason = String(f.get("reason") ?? "")
				.trim()
				.slice(0, 500);
			await set({ blocked: true, blockReason: reason || null });
			await log(me.id, "block", target, reason || null);
			return { ok: "Turned off. It's out of the list and the API." };
		}
		case "unblock":
			await set({ blocked: false, blockReason: null });
			await log(me.id, "unblock", target);
			return { ok: "Back on." };
		case "notice": {
			const text = String(f.get("notice") ?? "")
				.trim()
				.slice(0, 1000);
			const level = (Object.keys(LEVELS) as Level[]).find((l) => l === f.get("level")) ?? "info";
			if (text.length < 2) return fail("Write the notice first.", "notice");
			await set({ notice: text, noticeLevel: level });
			await log(me.id, "notice", target, text.slice(0, 200));
			return { ok: "The notice is on the page." };
		}
		case "clear-notice":
			await set({ notice: null });
			await log(me.id, "clear-notice", target);
			return { ok: "Notice removed." };
		case "delete":
			if (me.role !== "admin") throw new Response("Not found", { status: 404 });
			await purgeUploads({ shareIds: [share.id] });
			await db.delete(shares).where(eq(shares.id, share.id));
			forgetShares();
			await log(me.id, "delete", target);
			return { ok: "Deleted." };
	}
	return fail("Unknown action.");
}

export const meta = () => [{ title: "Themes and widgets · Admin" }, { name: "robots", content: "noindex" }];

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

type Row = Route.ComponentProps["loaderData"]["rows"][number];

function CodeReview({ s, waiting }: { s: Row; waiting: Draft }) {
	const f = useFetcher<Result>();
	const [run, setRun] = useState(false);
	const { flags, preview, data: code, changes } = waiting;
	return (
		<f.Form method="post" className="control review-code">
			<input type="hidden" name="slug" value={s.slug} />
			<input type="hidden" name="seen" value={new Date(s.updatedAt).getTime()} />
			<h3>
				<Icon name="flag" size={16} />
				{s.approved ? `New code. People get version ${s.revision} until you accept it.` : "New widget. Nobody sees it until you accept it."}
			</h3>
			{changes && <p className="pre">{changes}</p>}
			{!!flags?.runs.length && <p>Can run: {flags.runs.join(", ")}</p>}
			{!!flags?.addresses?.length && <p className="pre">Connects to: {flags.addresses.join(", ")}</p>}
			<pre tabIndex={0} aria-label="Code of the widget">
				<code>{html(code)}</code>
			</pre>
			{run ? (
				<div className="share-preview">
					<LiveWidget p={preview} widget={(code as { widget?: unknown }).widget} />
				</div>
			) : (
				<div className="row">
					<button type="button" className="btn" onClick={() => setRun(true)}>
						<Icon name="play" size={16} />
						Run the preview
					</button>
				</div>
			)}
			<textarea name="reason" maxLength={500} aria-label="Why you refuse it" placeholder="Needed to refuse. The author sees it." aria-invalid={f.data?.field === "reason"} />
			<div className="row">
				<button className="btn primary" name="intent" value="approve" disabled={f.state !== "idle"}>
					Accept
				</button>
				<button className="btn danger" name="intent" value="refuse" disabled={f.state !== "idle"}>
					Refuse
				</button>
				<Feedback f={f} />
			</div>
		</f.Form>
	);
}

/* The HTML of a widget sits on one line inside its JSON, which nobody can read. */
const html = (code: Draft["data"]) => {
	const parts: string[] = [];
	const rest = JSON.stringify(code, (key, v) => (key === "html" && typeof v === "string" ? `(HTML ${parts.push(v)})` : v), 2);
	return [...parts.map((p, i) => `HTML ${i + 1}\n\n${p}`), rest].join("\n\n");
};

function Controls({ s, admin }: { s: Row; admin: boolean }) {
	const block = useFetcher<Result>();
	const notice = useFetcher<Result>();
	const other = useFetcher<Result>();
	return (
		<div className="pack-controls">
			{s.waiting && <CodeReview key={String(s.updatedAt)} s={s} waiting={s.waiting} />}
			<block.Form method="post" className="control">
				<input type="hidden" name="slug" value={s.slug} />
				<h3>
					<Icon name="forbid" size={16} />
					Turn off
				</h3>
				{s.blocked ? (
					s.blockReason && <p className="pre">{s.blockReason}</p>
				) : (
					<textarea name="reason" maxLength={500} aria-label="Reason shown to the author" placeholder="Optional. The author sees it on the page." />
				)}
				<div className="row">
					<button className={`btn${s.blocked ? "" : " danger"}`} name="intent" value={s.blocked ? "unblock" : "block"} disabled={block.state !== "idle"}>
						{s.blocked ? "Turn back on" : "Turn off"}
					</button>
					<Feedback f={block} />
				</div>
			</block.Form>
			<notice.Form method="post" className="control" key={s.notice ?? "none"}>
				<input type="hidden" name="slug" value={s.slug} />
				<h3>
					<Icon name="megaphone" size={16} />
					Notice
				</h3>
				<textarea
					name="notice"
					maxLength={1000}
					defaultValue={s.notice ?? ""}
					aria-label="Notice text"
					placeholder="For example: this widget needs the OBS extension."
					aria-invalid={notice.data?.field === "notice"}
				/>
				<div className="row">
					<select name="level" defaultValue={s.noticeLevel} aria-label="Kind of notice" style={{ width: "auto", minHeight: 40 }}>
						{(Object.keys(LEVELS) as Level[]).map((l) => (
							<option key={l} value={l}>
								{t(LEVELS[l])}
							</option>
						))}
					</select>
					<button className="btn primary" name="intent" value="notice" disabled={notice.state !== "idle"}>
						{s.notice ? "Update" : "Show notice"}
					</button>
					{s.notice && (
						<button className="btn quiet" name="intent" value="clear-notice" disabled={notice.state !== "idle"}>
							Remove
						</button>
					)}
					<Feedback f={notice} />
				</div>
			</notice.Form>
			{admin && (
				<other.Form method="post" className="row" onSubmit={(e) => !confirm(`Delete ${s.title} for good?`) && e.preventDefault()}>
					<input type="hidden" name="slug" value={s.slug} />
					<button className="btn danger" name="intent" value="delete" disabled={other.state !== "idle"}>
						<Icon name="trash" size={16} />
						Delete
					</button>
					<Feedback f={other} />
				</other.Form>
			)}
		</div>
	);
}

export default function AdminShares({ loaderData: d }: Route.ComponentProps) {
	return (
		<>
			<Head
				title="Themes and widgets"
				sub="The HTML code of a widget waits for you before it goes public. Everything else goes live without a review. Turn one off, add a notice, or delete it."
			/>
			<div className="filters">
				<Form method="get" role="search">
					<label className="sr" htmlFor="sq">
						Search themes and widgets
					</label>
					<input id="sq" type="search" name="q" defaultValue={d.q} placeholder="Title, slug or author" />
				</Form>
			</div>
			<section className="box flush" aria-label="Themes and widgets">
				{d.rows.length ? (
					<ul className="pack-admin">
						{d.rows.map((s) => (
							<li key={s.id}>
								<details open={d.rows.length === 1 || s.slug === d.q}>
									<summary>
										{s.image ? (
											<img src={s.image} alt="" width="48" height="32" loading="lazy" referrerPolicy="no-referrer" />
										) : (
											<span className="thumb">{s.kind === "theme" ? <ThemeThumb p={s.preview} /> : <WidgetTile p={s.preview} />}</span>
										)}
										<span className="what">
											<Link to={`${KINDS[s.kind].path}/${s.slug}`}>{s.title}</Link>
											<small>
												{s.kind === "theme" ? "Theme" : "Widget"} · {n(s.downloads)} downloads · <Ago at={s.createdAt} />
											</small>
										</span>
										<UserCell user={{ id: s.authorId, username: s.username, avatarUrl: s.avatarUrl }} />
										<span className="flags">
											{s.review === "waiting" && <span className="flag warn">To review</span>}
											{s.review === "refused" && <span className="flag danger">Refused</span>}
											{s.blocked && <span className="flag danger">Off</span>}
											{s.notice && <span className="flag">Notice</span>}
											{s.html && <span className="flag">HTML</span>}
											{s.risky > 0 && <span className="flag warn">Risky actions</span>}
										</span>
									</summary>
									<Controls s={s} admin={d.admin} />
								</details>
							</li>
						))}
					</ul>
				) : (
					<p className="a-empty">
						<strong>Nothing {d.q ? "matches" : "shared yet"}.</strong>
					</p>
				)}
			</section>
		</>
	);
}
