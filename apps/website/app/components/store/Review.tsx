import { useFetcher } from "react-router";
import { t } from "../../i18n";
import type { Route } from "../../routes/extensions/+types/edit";
import { STATUS } from "../../status";
import { Icon } from "../ui/Icon";
import { Thread } from "./Thread";

export function Review({ ext, thread }: { ext: NonNullable<Route.ComponentProps["loaderData"]["ext"]>; thread: Route.ComponentProps["loaderData"]["thread"] }) {
	const f = useFetcher<{ reply?: string; replied?: boolean }>();
	return (
		<section className="review-box" aria-labelledby="review-title">
			<div className="review-head">
				<h2 id="review-title">{t("store.review")}</h2>
				<span className={`status ${ext.status}`}>{t(STATUS[ext.status])}</span>
			</div>
			{thread.length ? <Thread messages={thread} /> : <p className="hint">{t("store.no_messages_yet_a_moderator_will")}</p>}
			<f.Form method="post" className="reply" key={f.data?.replied ? thread.length : "reply"}>
				<label className="sr" htmlFor="reply-body">
					{t("store.message_to_the_moderators")}
				</label>
				<textarea id="reply-body" name="body" rows={2} minLength={2} maxLength={4000} placeholder={t("store.reply_to_the_moderators")} aria-invalid={!!f.data?.reply} />
				<button className="btn" name="intent" value="reply" disabled={f.state !== "idle"}>
					<Icon name="message" size={18} />
					{f.state !== "idle" ? t("store.sending") : t("store.send")}
				</button>
				{f.data?.reply && (
					<span className="error-text" role="alert">
						{f.data.reply}
					</span>
				)}
			</f.Form>
		</section>
	);
}
