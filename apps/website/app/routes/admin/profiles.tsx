import { desc, eq, ilike, or, sql } from "drizzle-orm";
import { Form, Link, data, useFetcher } from "react-router";
import { log } from "../../../server/admin/audit";
import { requireModerator } from "../../../server/accounts/auth";
import { db, packs, users } from "../../../server/db";
import { purgeUploads } from "../../../server/pictures/imgur";
import { syncPack } from "../../../server/profiles/packs";
import { Ago, Head, UserCell, n } from "../../components/admin/ui";
import { Icon } from "../../components/ui/Icon";
import { LEVELS, type Level } from "../../status";
import { t } from "../../i18n";
import type { Route } from "./+types/profiles";

type Result = { ok?: string; error?: string; field?: string };

export async function loader({ request }: Route.LoaderArgs) {
	const me = await requireModerator(request);
	const q = new URL(request.url).searchParams.get("q")?.trim().slice(0, 80) ?? "";
	const like = `%${q.replace(/[%_\\]/g, "\\$&")}%`;
	const rows = await db
		.select({
			id: packs.id,
			slug: packs.slug,
			title: packs.title,
			image: sql<string | null>`${packs.images}[1]`,
			repoUrl: packs.repoUrl,
			downloads: packs.downloads,
			profiles: sql<number>`jsonb_array_length(${packs.files})`,
			blocked: packs.blocked,
			blockReason: packs.blockReason,
			notice: packs.notice,
			noticeLevel: packs.noticeLevel,
			syncError: packs.syncError,
			createdAt: packs.createdAt,
			authorId: users.id,
			username: users.username,
			avatarUrl: users.avatarUrl,
		})
		.from(packs)
		.leftJoin(users, eq(users.id, packs.authorId))
		.where(q ? or(ilike(packs.title, like), ilike(packs.slug, like), ilike(users.username, like), ilike(packs.repoUrl, like)) : undefined)
		.orderBy(desc(packs.createdAt))
		.limit(200);
	return { rows, q, admin: me.role === "admin" };
}

export async function action({ request }: Route.ActionArgs) {
	const me = await requireModerator(request);
	const f = await request.formData();
	const pack = await db.query.packs.findFirst({ where: eq(packs.slug, String(f.get("slug") ?? "")) });
	if (!pack) throw new Response("Not found", { status: 404 });
	const target = { type: "pack" as const, id: pack.id, label: pack.slug };
	const set = (values: Partial<typeof packs.$inferInsert>) => db.update(packs).set(values).where(eq(packs.id, pack.id));
	const fail = (error: string, field?: string) => data<Result>({ error, field }, { status: 400 });

	switch (String(f.get("intent"))) {
		case "block": {
			const reason = String(f.get("reason") ?? "")
				.trim()
				.slice(0, 500);
			await set({ blocked: true, blockReason: reason || null });
			await log(me.id, "block", target, reason || null);
			return { ok: "Turned off. It's out of the list and can't be downloaded." };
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
		case "sync":
			await syncPack(pack);
			await log(me.id, "sync", target);
			return { ok: "Read again." };
		case "delete":
			if (me.role !== "admin") throw new Response("Not found", { status: 404 });
			await purgeUploads({ packIds: [pack.id] });
			await db.delete(packs).where(eq(packs.id, pack.id));
			await log(me.id, "delete", target);
			return { ok: "Deleted." };
	}
	return fail("Unknown action.");
}

export const meta = () => [{ title: "Profiles · Admin" }, { name: "robots", content: "noindex" }];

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

function Controls({ p, admin }: { p: Row; admin: boolean }) {
	const block = useFetcher<Result>();
	const notice = useFetcher<Result>();
	const other = useFetcher<Result>();
	return (
		<div className="pack-controls">
			{p.syncError && <p className="error-text">Last read: {p.syncError}</p>}
			<block.Form method="post" className="control">
				<input type="hidden" name="slug" value={p.slug} />
				<h3>
					<Icon name="forbid" size={16} />
					Turn off
				</h3>
				{p.blocked ? (
					p.blockReason && <p className="pre">{p.blockReason}</p>
				) : (
					<textarea name="reason" maxLength={500} aria-label="Reason shown on the page" placeholder="Optional. Shown on the profile page." />
				)}
				<div className="row">
					<button className={`btn${p.blocked ? "" : " danger"}`} name="intent" value={p.blocked ? "unblock" : "block"} disabled={block.state !== "idle"}>
						{p.blocked ? "Turn back on" : "Turn off"}
					</button>
					<Feedback f={block} />
				</div>
			</block.Form>
			<notice.Form method="post" className="control" key={p.notice ?? "none"}>
				<input type="hidden" name="slug" value={p.slug} />
				<h3>
					<Icon name="megaphone" size={16} />
					Notice
				</h3>
				<textarea
					name="notice"
					maxLength={1000}
					defaultValue={p.notice ?? ""}
					aria-label="Notice text"
					placeholder="For example: the OBS page needs the scene names from the description."
					aria-invalid={notice.data?.field === "notice"}
				/>
				<div className="row">
					<select name="level" defaultValue={p.noticeLevel} aria-label="Kind of notice" style={{ width: "auto", minHeight: 40 }}>
						{(Object.keys(LEVELS) as Level[]).map((l) => (
							<option key={l} value={l}>
								{t(LEVELS[l])}
							</option>
						))}
					</select>
					<button className="btn primary" name="intent" value="notice" disabled={notice.state !== "idle"}>
						{p.notice ? "Update" : "Show notice"}
					</button>
					{p.notice && (
						<button className="btn quiet" name="intent" value="clear-notice" disabled={notice.state !== "idle"}>
							Remove
						</button>
					)}
					<Feedback f={notice} />
				</div>
			</notice.Form>
			<other.Form
				method="post"
				className="row"
				onSubmit={(e) => (e.nativeEvent as SubmitEvent).submitter?.getAttribute("value") === "delete" && !confirm(`Delete ${p.title} for good?`) && e.preventDefault()}>
				<input type="hidden" name="slug" value={p.slug} />
				<button className="btn" name="intent" value="sync" disabled={other.state !== "idle"}>
					<Icon name="refresh" size={16} />
					Read the repository again
				</button>
				{admin && (
					<button className="btn danger" name="intent" value="delete" disabled={other.state !== "idle"}>
						<Icon name="trash" size={16} />
						Delete
					</button>
				)}
				<Feedback f={other} />
			</other.Form>
		</div>
	);
}

export default function AdminPacks({ loaderData: d }: Route.ComponentProps) {
	return (
		<>
			<Head title="Profiles" sub="Shared profiles go live without a review. Turn one off, add a notice, or delete it." />
			<div className="filters">
				<Form method="get" role="search">
					<label className="sr" htmlFor="pq">
						Search profiles
					</label>
					<input id="pq" type="search" name="q" defaultValue={d.q} placeholder="Title, author or repository" />
				</Form>
			</div>
			<section className="box flush" aria-label="Profiles">
				{d.rows.length ? (
					<ul className="pack-admin">
						{d.rows.map((p) => (
							<li key={p.id}>
								<details>
									<summary>
										{p.image ? <img src={p.image} alt="" width="48" height="32" loading="lazy" referrerPolicy="no-referrer" /> : <span />}
										<span className="what">
											<Link to={`/profiles/${p.slug}`}>{p.title}</Link>
											<small>
												{p.profiles} {p.profiles === 1 ? "profile" : "profiles"} · {n(p.downloads)} downloads · <Ago at={p.createdAt} />
											</small>
										</span>
										<UserCell user={{ id: p.authorId, username: p.username, avatarUrl: p.avatarUrl }} />
										<span className="flags">
											{p.blocked && <span className="flag danger">Off</span>}
											{p.notice && <span className="flag">Notice</span>}
											{p.syncError && <span className="flag">Read error</span>}
										</span>
									</summary>
									<Controls p={p} admin={d.admin} />
								</details>
							</li>
						))}
					</ul>
				) : (
					<p className="a-empty">
						<strong>No profile {d.q ? "matches" : "shared yet"}.</strong>
					</p>
				)}
			</section>
		</>
	);
}
