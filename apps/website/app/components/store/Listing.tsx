import type { ReactNode } from "react";
import type { Level } from "../../status";
import { t } from "../../i18n";
import { Link } from "../../link";
import { Icon } from "../ui/Icon";

export function ModeratorNotice({ level, text }: { level: Level; text: string }) {
	return (
		<div className={`banner notice-${level}`} style={{ marginBottom: 16 }} role="note">
			<Icon name={level === "info" ? "info" : "megaphone"} />
			<div>
				<strong>{t("store.note_from_the_moderators")}</strong> <span className="pre">{text}</span>
			</div>
		</div>
	);
}

export function TurnedOff({ reason, children }: { reason: string | null; children: ReactNode }) {
	return (
		<div className="banner notice-danger" style={{ marginBottom: 16 }} role="note">
			<Icon name="forbid" />
			<div>
				{children}
				{reason && <span className="pre"> {reason}</span>}
			</div>
		</div>
	);
}

export function AuthorLink({ author }: { author: { username: string; avatarUrl: string | null; verified: boolean } }) {
	return (
		<Link to={`/u/${author.username}`}>
			{author.avatarUrl && <img className="avatar" src={author.avatarUrl} width="24" height="24" alt="" referrerPolicy="no-referrer" />}
			{author.username}
			{author.verified && (
				<span className="verified">
					<Icon name="verified" size={16} label={t("store.verified")} />
				</span>
			)}
		</Link>
	);
}
