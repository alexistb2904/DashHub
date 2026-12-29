import { useFetcher } from "react-router";
import type { listComments } from "../../../server/extensions/catalog";
import { date } from "../../seo";
import { Icon } from "../ui/Icon";
import { rich, t } from "../../i18n";
import { Link } from "../../link";

type Comment = Awaited<ReturnType<typeof listComments>>[number];
type Result = { error?: string; posted?: boolean };

export function Comments({
	items,
	me,
	authorId,
	next,
	extension,
	share,
}: {
	items: Comment[];
	me: { id: number; mod: boolean } | null;
	authorId: number | null;
	next: string;
	extension?: string;
	share?: string;
}) {
	const post = useFetcher<Result>();
	const error = post.data?.error ?? null;
	return (
		<section aria-labelledby="comments-title">
			<h2 id="comments-title">
				{t("store.comments")} {items.length > 0 && <span className="hint">({items.length})</span>}
			</h2>
			{me ? (
				<post.Form
					method="post"
					className="comment-form"
					data-track={share ? "share_comment" : "comment"}
					data-track-extension={extension}
					data-track-share={share}
					key={post.data?.posted ? items.length : "form"}>
					<label className="sr" htmlFor="comment-body">
						{t("store.your_comment")}
					</label>
					<textarea id="comment-body" name="body" required minLength={2} maxLength={2000} placeholder={t("store.share_how_you_use_it_a")} aria-invalid={!!error} />
					<div className="row">
						<span className="hint">{t("store.plain_text_be_kind_the_author")}</span>
						<button className="btn primary" name="intent" value="comment" disabled={post.state !== "idle"}>
							{post.state !== "idle" ? t("store.posting") : t("store.post_comment")}
						</button>
					</div>
					{error && (
						<p className="error-text" role="alert">
							{error}
						</p>
					)}
				</post.Form>
			) : (
				<p className="hint">{rich("store.sign_in_to_comment", [<Link key={0} to={`/login?next=${next}%23comments-title`} />])}</p>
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
									{c.userId === authorId && <span className="tag">{t("store.author")}</span>}
									{c.role !== "user" && <span className="tag">{c.role === "admin" ? t("common.admin") : t("store.moderator")}</span>}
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
					{t("store.no_comments_yet")}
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
			<button className="btn quiet" name="intent" value="delete-comment" aria-label={t("store.delete_this_comment")} disabled={f.state !== "idle"}>
				<Icon name="trash" size={16} />
			</button>
		</f.Form>
	);
}
