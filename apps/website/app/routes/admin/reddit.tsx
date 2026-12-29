import { useState } from "react";
import { Form, useNavigation } from "react-router";
import { requireOwner } from "../../../server/auth";
import { env } from "../../../server/env";
import { MAX_TITLE, SUBREDDIT, redditPost, submitLink } from "../../../server/announcements/reddit";
import { dashhubReleases, stableRelease } from "../../../server/announcements/webhooks";
import { Head } from "../../components/admin/ui";
import { Icon } from "../../components/ui/Icon";
import type { Route } from "./+types/reddit";

export async function loader({ request }: Route.LoaderArgs) {
	await requireOwner(request);
	const tag = new URL(request.url).searchParams.get("tag") ?? "";
	const tags = await dashhubReleases().then(
		(list) => list.map((r) => r.tag),
		() => [] as string[]
	);
	if (!tag) return { tags, tag, draft: null, error: null };
	try {
		const release = await stableRelease(tag);
		return { tags, tag, draft: { ...redditPost(env.publicUrl, env.dashhubRepo, release), name: release.name, url: release.url }, error: null };
	} catch (e) {
		return { tags, tag, draft: null, error: (e as Error).message };
	}
}

export const meta = () => [{ title: "Reddit post · Admin" }, { name: "robots", content: "noindex" }];

function Copy({ text, label }: { text: string; label: string }) {
	const [copied, setCopied] = useState(false);
	return (
		<button
			type="button"
			className="btn"
			onClick={() =>
				navigator.clipboard.writeText(text).then(() => {
					setCopied(true);
					setTimeout(() => setCopied(false), 1600);
				})
			}>
			<Icon name={copied ? "check" : "copy"} size={16} />
			<span aria-live="polite">{copied ? "Copied" : label}</span>
		</button>
	);
}

function Draft({ draft }: { draft: NonNullable<Route.ComponentProps["loaderData"]["draft"]> }) {
	const [title, setTitle] = useState(draft.title);
	const [body, setBody] = useState(draft.body);
	return (
		<section className="box" aria-label={`Reddit post for ${draft.name}`}>
			<div className="control">
				<h3>
					<Icon name="reddit" size={16} />
					<label htmlFor="reddit-title">Title</label>
				</h3>
				<input id="reddit-title" type="text" value={title} maxLength={MAX_TITLE} onChange={(e) => setTitle(e.target.value)} />
				<div className="row">
					<Copy text={title} label="Copy the title" />
				</div>
			</div>
			<div className="control">
				<h3>
					<Icon name="megaphone" size={16} />
					<label htmlFor="reddit-body">Post</label>
				</h3>
				<p id="reddit-body-hint">
					Markdown, written from the <a href={draft.url}>release notes on GitHub</a> without the download table. Change anything you like. Nothing is saved or sent from
					here.
				</p>
				<textarea id="reddit-body" value={body} rows={22} spellCheck aria-describedby="reddit-body-hint" onChange={(e) => setBody(e.target.value)} />
				<div className="row">
					<Copy text={body} label="Copy the post" />
					<a className="btn primary" href={submitLink(title, body)} target="_blank" rel="noreferrer">
						<Icon name="external" size={16} />
						Open Reddit
					</a>
				</div>
				<p>
					Open Reddit starts a new post in <a href={SUBREDDIT}>r/DashHubApp</a> with the title filled in, and the text too when it's short enough to fit in a link. If the
					text is missing, paste it in Reddit's Markdown editor.
				</p>
			</div>
		</section>
	);
}

export default function AdminReddit({ loaderData: d }: Route.ComponentProps) {
	const busy = useNavigation().state !== "idle";
	return (
		<>
			<Head title="Reddit post" sub="Pick a release to get a title and a post written from its changelog. You check them, copy them and publish on Reddit yourself." />
			<section className="box" aria-label="Release" style={{ marginBottom: 16 }}>
				<Form method="get" className="control">
					<h3>
						<Icon name="megaphone" size={16} />
						<label htmlFor="reddit-tag">Release</label>
					</h3>
					<p>The tag is checked on GitHub each time. It must still exist and belong to a public, stable release.</p>
					<div className="row">
						<select id="reddit-tag" name="tag" defaultValue={d.tag || d.tags[0]} required>
							{d.tag && !d.tags.includes(d.tag) && <option value={d.tag}>{d.tag}</option>}
							{d.tags.map((t) => (
								<option key={t} value={t}>
									{t}
								</option>
							))}
						</select>
						<button className="btn primary" disabled={busy || !d.tags.length}>
							Prepare the Reddit post
						</button>
					</div>
					{!d.tags.length && (
						<p className="error-text" role="alert">
							Couldn't read the releases from GitHub.
						</p>
					)}
					{d.error && (
						<p className="error-text" role="alert">
							{d.error}
						</p>
					)}
				</Form>
			</section>
			{d.draft && <Draft key={`${d.tag}:${d.draft.body.length}`} draft={d.draft} />}
		</>
	);
}
