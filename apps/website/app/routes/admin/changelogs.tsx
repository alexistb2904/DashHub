import { Link, data, useFetcher } from "react-router";
import { requireOwner } from "../../../server/auth";
import { changelogs, db } from "../../../server/db";
import { MAX_TEXT } from "../../../server/announcements/discord-message";
import { dashhubReleases, getHooks, sendChangelog } from "../../../server/announcements/webhooks";
import { Ago, Head } from "../../components/admin/ui";
import { Icon } from "../../components/ui/Icon";
import type { Route } from "./+types/changelogs";

type Result = { ok?: string; error?: string };

export async function loader({ request }: Route.LoaderArgs) {
	await requireOwner(request);
	const [hooks, sent] = await Promise.all([getHooks(), db.select().from(changelogs)]);
	try {
		const releases = await dashhubReleases();
		return { hook: !!hooks.changelogs, error: null, releases: releases.map((r) => ({ ...r, sentAt: sent.find((s) => s.tag === r.tag)?.sentAt ?? null })) };
	} catch (e) {
		return { hook: !!hooks.changelogs, error: (e as Error).message, releases: [] };
	}
}

export async function action({ request }: Route.ActionArgs) {
	const me = await requireOwner(request);
	const f = await request.formData();
	const tag = String(f.get("tag") ?? "");
	const release = (await dashhubReleases()).find((r) => r.tag === tag);
	if (!release) return data<Result>({ error: "That release isn't on GitHub any more." }, { status: 404 });
	const done = () =>
		db
			.insert(changelogs)
			.values({ tag, sentBy: me.id })
			.onConflictDoUpdate({ target: changelogs.tag, set: { sentAt: new Date(), sentBy: me.id } });
	if (f.get("intent") === "skip") {
		await done();
		return { ok: "Marked as done, without posting." };
	}
	const notes = String(f.get("notes") ?? "").trim() || release.body;
	try {
		await sendChangelog(release, notes);
	} catch (e) {
		return data<Result>({ error: (e as Error).message }, { status: 502 });
	}
	await done();
	return { ok: "Posted on Discord." };
}

export const meta = () => [{ title: "Changelogs · Admin" }, { name: "robots", content: "noindex" }];

type Row = Route.ComponentProps["loaderData"]["releases"][number];

function Release({ r, hook, open }: { r: Row; hook: boolean; open: boolean }) {
	const f = useFetcher<Result>();
	const busy = f.state !== "idle";
	return (
		<li>
			<details open={open}>
				<summary>
					<span />
					<span className="what">
						<strong>{r.name}</strong>
						<small>
							Published <Ago at={r.publishedAt} />
						</small>
					</span>
					<span />
					<span className="flags">{r.sentAt ? <span className="flag">Posted</span> : <span className="flag danger">Waiting</span>}</span>
				</summary>
				<f.Form
					method="post"
					className="pack-controls"
					onSubmit={(e) =>
						r.sentAt &&
						(e.nativeEvent as SubmitEvent).submitter?.getAttribute("value") === "send" &&
						!confirm(`${r.name} was already posted. Post it again?`) &&
						e.preventDefault()
					}>
					<input type="hidden" name="tag" value={r.tag} />
					<div className="control">
						<h3>
							<Icon name="megaphone" size={16} />
							<label htmlFor={`notes-${r.tag}`}>Message</label>
						</h3>
						<p>
							The release notes from GitHub, without the download table. Change them here if you want, it doesn't touch GitHub. Each ## section gets its own colored
							card, and long notes go out as several messages in a row. The first message pings the Notifications role.
						</p>
						<textarea id={`notes-${r.tag}`} name="notes" defaultValue={r.body} rows={12} maxLength={MAX_TEXT * 4} />
						{r.sentAt && (
							<p>
								Posted <Ago at={r.sentAt} />.
							</p>
						)}
					</div>
					<div className="row">
						<button className="btn primary" name="intent" value="send" disabled={busy || !hook}>
							<Icon name="discord" size={16} />
							{r.sentAt ? "Post again" : "Post on Discord"}
						</button>
						{!r.sentAt && (
							<button className="btn quiet" name="intent" value="skip" disabled={busy}>
								Mark as done without posting
							</button>
						)}
						<a className="btn quiet" href={r.url}>
							View on GitHub
						</a>
						{f.state === "idle" && f.data && (
							<span className={f.data.error ? "error-text" : "hint"} role={f.data.error ? "alert" : "status"}>
								{f.data.error ?? f.data.ok}
							</span>
						)}
					</div>
				</f.Form>
			</details>
		</li>
	);
}

export default function AdminChangelogs({ loaderData: d }: Route.ComponentProps) {
	const waiting = d.releases.filter((r) => !r.sentAt).length;
	return (
		<>
			<Head
				title="Changelogs"
				sub="Each DashHub release published on GitHub waits here until you post its notes on Discord. A cancelled build or a release still in draft never shows up."
			/>
			{!d.hook && (
				<p className="callout" role="status" style={{ marginBottom: 16 }}>
					<Icon name="discord" size={18} />
					No Changelogs webhook yet. <Link to="/admin/webhooks">Add it on the Webhooks page</Link> to post from here.
				</p>
			)}
			{d.error && (
				<p className="error-text" role="alert">
					Couldn't read the releases: {d.error}
				</p>
			)}
			<section className="box flush" aria-label={`Releases, ${waiting} waiting`}>
				{d.releases.length ? (
					<ul className="pack-admin">
						{d.releases.map((r) => (
							<Release key={r.tag} r={r} hook={d.hook} open={r === d.releases.find((x) => !x.sentAt)} />
						))}
					</ul>
				) : (
					!d.error && (
						<p className="a-empty">
							<strong>No published release yet.</strong>
						</p>
					)
				)}
			</section>
		</>
	);
}
