import { Link, useFetcher } from "react-router";
import type { listComments } from "../../server/catalog";
import { date } from "../seo";
import { Icon } from "./Icon";

type Comment = Awaited<ReturnType<typeof listComments>>[number];
type Result = { error?: string; posted?: boolean };

export function Comments({ items, me, authorId, next, extension, share }: { items: Comment[]; me: { id: number; mod: boolean } | null; authorId: number | null; next: string; extension?: string; share?: string }) {
	const post = useFetcher<Result>();
	const error = post.data?.error ?? null;
	return (
		<section aria-labelledby="comments-title">
			<h2 id="comments-title">Comments {items.length > 0 && <span className="hint">({items.length})</span>}</h2>
			{me ? (
				<post.Form method="post" className="comment-form" data-track={share ? "share_comment" : "comment"} data-track-extension={extension} data-track-share={share} key={post.data?.posted ? items.length : "form"}>
					<label className="sr" htmlFor="comment-body">
						Your comment
					</label>
					<textarea
						id="comment-body"
						name="body"
						required
						minLength={2}
						maxLength={2000}
						placeholder="Share how you use it, a question for the author, or a problem you hit."
						aria-invalid={!!error}
					/>
					<div className="row">
						<span className="hint">Plain text. Be kind, the author does this for free.</span>
						<button className="btn primary" name="intent" value="comment" disabled={post.state !== "idle"}>
							{post.state !== "idle" ? "Posting…" : "Post comment"}
						</button>
					</div>
					{error && (
						<p className="error-text" role="alert">
							{error}
						</p>
					)}
				</post.Form>
			) : (
				<p className="hint">
					<Link to={`/login?next=${next}%23comments-title`}>Sign in</Link> to comment.
				</p>
			)}
			{items.length > 0 ? (
				<ol className="comments">
					{items.map((c) => (
						<li key={c.id} className="comment">
							{c.avatarUrl ? (
								<img className="avatar" src={c.avatarUrl} width="36" height="36" alt="" loading="lazy" referrerPolicy="no-referrer" />
							) : (
								<span className="avatar" style={{ width: 36, height: 36 }} />
							)}
							<div>
								<header>
									<Link to={`/u/${c.username}`}>{c.username}</Link>
									{c.userId === authorId && <span className="tag">Author</span>}
									{c.role !== "user" && <span className="tag">{c.role === "admin" ? "Admin" : "Moderator"}</span>}
									<time dateTime={new Date(c.createdAt).toISOString()}>{date(c.createdAt)}</time>
									{me && (me.id === c.userId || me.mod) && <DeleteComment id={c.id} />}
								</header>
								<p>{c.body}</p>
							</div>
						</li>
					))}
				</ol>
			) : (
				<p className="hint" style={{ marginTop: 16 }}>
					No comments yet.
				</p>
			)}
		</section>
	);
}

function DeleteComment({ id }: { id: number }) {
	const f = useFetcher();
	return (
		<f.Form method="post">
			<input type="hidden" name="id" value={id} />
			<button className="btn quiet" name="intent" value="delete-comment" aria-label="Delete this comment" disabled={f.state !== "idle"}>
				<Icon name="trash" size={16} />
			</button>
		</f.Form>
	);
}
