import { desc, eq, ilike, or, sql } from "drizzle-orm";
import { Form, Link, data, useFetcher } from "react-router";
import { log } from "../../../server/audit";
import { requireModerator } from "../../../server/auth";
import { db, shares, users } from "../../../server/db";
import { purgeUploads } from "../../../server/imgur";
import { forgetShares } from "../../../server/share-store";
import { KINDS } from "../../../server/shares";
import { Ago, Head, UserCell, n } from "../../components/admin";
import { Icon } from "../../components/Icon";
import { ThemeThumb, WidgetTile } from "../../components/SharePreview";
import { LEVELS, type Level } from "../../status";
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

function Controls({ s, admin }: { s: Row; admin: boolean }) {
	const block = useFetcher<Result>();
	const notice = useFetcher<Result>();
	const other = useFetcher<Result>();
	return (
		<div className="pack-controls">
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
								{LEVELS[l]}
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
			<Head title="Themes and widgets" sub="Shared themes and widgets go live without a review. Turn one off, add a notice, or delete it." />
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
								<details open={d.rows.length === 1}>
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
