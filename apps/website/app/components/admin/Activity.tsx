import { ACTIONS } from "../../status";
import { Ago } from "./ui";
import { t } from "../../i18n";
import { Link } from "../../link";

export type Entry = {
	id: number;
	action: string;
	targetType: string;
	targetId: number | null;
	targetLabel: string;
	detail: string | null;
	createdAt: Date | string;
	actorId: number | null;
	actor: string | null;
	avatarUrl: string | null;
};

const target = (e: Entry) => {
	if (e.targetType === "extension") return <Link to={`/admin/extensions/${e.targetLabel}`}>{e.targetLabel}</Link>;
	if (e.targetType === "pack") return <Link to={`/profiles/${e.targetLabel}`}>{e.targetLabel}</Link>;
	if (e.targetType === "share") return <Link to={`/admin/shares?q=${encodeURIComponent(e.targetLabel)}`}>{e.targetLabel}</Link>;
	if (e.targetType === "user" && e.targetId) return <Link to={`/admin/users/${e.targetId}`}>{e.targetLabel}</Link>;
	return <span>{e.targetLabel}</span>;
};

export function ActivityLog({ rows, empty = t("store.nothing_yet") }: { rows: Entry[]; empty?: string }) {
	if (!rows.length) return <p className="a-empty">{empty}</p>;
	return (
		<ol className="log">
			{rows.map((e) => (
				<li key={e.id}>
					{e.avatarUrl ? (
						<img className="avatar" src={e.avatarUrl} alt="" width="28" height="28" loading="lazy" referrerPolicy="no-referrer" />
					) : (
						<span className="avatar" />
					)}
					<div>
						{e.actorId ? <Link to={`/admin/users/${e.actorId}`}>{e.actor}</Link> : <strong>{e.actor ?? t("store.a_deleted_account")}</strong>}{" "}
						{t(ACTIONS[e.action] ?? e.action)} {target(e)}
						{e.detail && <span className="detail">{e.detail}</span>}
					</div>
					<Ago at={e.createdAt} />
				</li>
			))}
		</ol>
	);
}
