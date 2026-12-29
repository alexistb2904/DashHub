import { Icon, type IconName } from "../ui/Icon";
import { date } from "../../seo";
import { rich, t } from "../../i18n";

export type Message = {
	id: number;
	kind: string;
	body: string;
	internal: boolean;
	createdAt: Date | string;
	username: string | null;
	avatarUrl: string | null;
	staff: boolean;
};

const EVENTS: Record<string, { icon: IconName; text: string }> = {
	submit: { icon: "upload", text: "store.event_submit" },
	resubmit: { icon: "refresh", text: "store.event_resubmit" },
	approve: { icon: "check", text: "store.event_approve" },
	changes: { icon: "edit", text: "store.event_changes" },
	reject: { icon: "close", text: "store.event_reject" },
	hide: { icon: "eyeOff", text: "store.event_hide" },
	unhide: { icon: "eye", text: "store.event_unhide" },
};

export function Thread({ messages }: { messages: Message[] }) {
	if (!messages.length) return null;
	return (
		<ol className="thread">
			{messages.map((m) => {
				const event = EVENTS[m.kind];
				const who = m.username ?? t("store.a_deleted_account");
				const when = <time dateTime={new Date(m.createdAt).toISOString()}>{date(m.createdAt)}</time>;
				if (event)
					return (
						<li key={m.id} className="event">
							<Icon name={event.icon} size={16} />
							<div>
								<p>
									{rich(event.text, [<strong key={0} />], who)} · {when}
								</p>
								{m.body && <p className="said">{m.body}</p>}
							</div>
						</li>
					);
				return (
					<li key={m.id} className={`bubble${m.internal ? " internal" : ""}${m.staff ? " staff" : ""}`}>
						{m.avatarUrl ? <img className="avatar" src={m.avatarUrl} width="28" height="28" alt="" referrerPolicy="no-referrer" /> : <span className="avatar" />}
						<div>
							<p className="meta">
								<strong>{who}</strong>
								{m.staff && <span className="tag">{t("store.moderator")}</span>}
								{m.internal && <span className="tag">{t("store.internal_note")}</span>}
								{when}
							</p>
							<p className="said">{m.body}</p>
						</div>
					</li>
				);
			})}
		</ol>
	);
}
