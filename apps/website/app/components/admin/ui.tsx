import { Link } from "react-router";
import { STATUS, type Status } from "../../status";
import { t } from "../../i18n";
import { Icon } from "../ui/Icon";

const num = new Intl.NumberFormat("en-GB");
export const n = (v: number) => num.format(v);
const short = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", timeZone: "UTC" });
const full = new Intl.DateTimeFormat("en-GB", { dateStyle: "medium", timeStyle: "short", timeZone: "UTC" });
const rel = new Intl.RelativeTimeFormat("en", { numeric: "auto" });

export function ago(at: Date | string) {
	const s = (new Date(at).getTime() - Date.now()) / 1000;
	const steps: [number, Intl.RelativeTimeFormatUnit][] = [
		[60, "second"],
		[3600, "minute"],
		[86400, "hour"],
		[86400 * 30, "day"],
		[86400 * 365, "month"],
		[Infinity, "year"],
	];
	let unit = 1;
	for (const [limit, name] of steps) {
		if (Math.abs(s) < limit) return Math.abs(s) < 45 ? "just now" : rel.format(Math.round(s / unit), name);
		unit = limit;
	}
	return "";
}

export function Ago({ at }: { at: Date | string | null }) {
	if (!at) return <span className="muted">Never</span>;
	return (
		<time dateTime={new Date(at).toISOString()} title={`${full.format(new Date(at))} UTC`}>
			{ago(at)}
		</time>
	);
}

/** A choice read from the address, or the usual one when it is not in the list. */
export const pick = <T extends string>(keys: readonly T[], v: string | null, fallback: T) => keys.find((k) => k === v) ?? fallback;

export function query(base: string, current: Record<string, string | number | undefined>, change: Record<string, string | number | undefined>) {
	const p = new URLSearchParams();
	for (const [k, v] of Object.entries({ ...current, page: undefined, ...change })) if (v !== undefined && v !== "" && !(k === "page" && Number(v) === 1)) p.set(k, String(v));
	const s = p.toString();
	return s ? `${base}?${s}` : base;
}

export function Head({ title, sub, back, children }: { title: string; sub?: React.ReactNode; back?: [string, string]; children?: React.ReactNode }) {
	return (
		<>
			{back && (
				<Link className="crumb" to={back[1]}>
					<Icon name="back" size={16} />
					{back[0]}
				</Link>
			)}
			<div className="a-head">
				<div>
					<h1>{title}</h1>
					{sub && <p>{sub}</p>}
				</div>
				{children && <div className="actions">{children}</div>}
			</div>
		</>
	);
}

export function Tabs({ label, items }: { label: string; items: { label: string; to: string; current: boolean; count?: number }[] }) {
	return (
		<nav className="tabs" aria-label={label}>
			{items.map((t) => (
				<Link key={t.to} to={t.to} aria-current={t.current} preventScrollReset>
					{t.label}
					{t.count !== undefined && <small>{n(t.count)}</small>}
				</Link>
			))}
		</nav>
	);
}

export function Pager({ page, pages, total, href, noun }: { page: number; pages: number; total: number; href: (page: number) => string; noun: [string, string] }) {
	return (
		<div className="a-pager">
			<span>
				{n(total)} {total === 1 ? noun[0] : noun[1]}
				{pages > 1 && `, page ${page} of ${pages}`}
			</span>
			{pages > 1 && (
				<div>
					{page > 1 && (
						<Link className="btn" to={href(page - 1)} rel="prev">
							<Icon name="left" size={16} />
							Previous
						</Link>
					)}
					{page < pages && (
						<Link className="btn" to={href(page + 1)} rel="next">
							Next
							<Icon name="right" size={16} />
						</Link>
					)}
				</div>
			)}
		</div>
	);
}

export function Figure({ label, value, before, suffix = "" }: { label: string; value: number | string; before?: number | null; suffix?: string }) {
	const v = typeof value === "number" ? value : null;
	let delta: React.ReactNode = null;
	if (v !== null && before !== undefined && before !== null) {
		const diff = v - before;
		const pct = before > 0 ? Math.round((diff / before) * 100) : null;
		delta = (
			<span className={`delta${diff > 0 ? " up" : ""}`}>
				{diff !== 0 && <Icon name={diff > 0 ? "up" : "down"} size={13} />}
				{diff === 0
					? "Same as the period before"
					: pct === null
						? `${diff > 0 ? "+" : ""}${n(diff)} on the period before`
						: `${pct > 0 ? "+" : ""}${pct}% on the period before`}
			</span>
		);
	}
	return (
		<div className="figure">
			<dt>{label}</dt>
			<dd>{typeof value === "number" ? `${n(value)}${suffix}` : value}</dd>
			{delta}
		</div>
	);
}

const nice = (max: number) => {
	if (max <= 4) return 4;
	const p = 10 ** Math.floor(Math.log10(max));
	return [1, 2, 2.5, 5, 10].map((m) => m * p).find((c) => c >= max) ?? max;
};

export function Bars({ data, unit, label }: { data: { day: string; value: number }[]; unit: [string, string]; label: string }) {
	const top = nice(Math.max(0, ...data.map((d) => d.value)));
	const day = (d: string) => short.format(new Date(`${d}T00:00:00Z`));
	return (
		<figure className="chart" aria-label={label}>
			<div className="y" aria-hidden="true">
				<span>{n(top)}</span>
				<span>{n(top / 2)}</span>
				<span>0</span>
			</div>
			<div className="plot" aria-hidden="true">
				{data.map((d) => (
					<div key={d.day} className="col">
						<div className={`bar${d.value ? "" : " zero"}`} style={{ height: `${(d.value / top) * 100}%` }} />
						<div className="tip">
							<strong>
								{n(d.value)} {d.value === 1 ? unit[0] : unit[1]}
							</strong>
							{day(d.day)}
						</div>
					</div>
				))}
			</div>
			<div className="x" aria-hidden="true">
				<span>{data[0] && day(data[0].day)}</span>
				<span>{data.at(-1) && day(data.at(-1)!.day)}</span>
			</div>
			<table className="sr">
				<caption>{label}</caption>
				<tbody>
					{data.map((d) => (
						<tr key={d.day}>
							<th scope="row">{day(d.day)}</th>
							<td>{d.value}</td>
						</tr>
					))}
				</tbody>
			</table>
		</figure>
	);
}

export function StatusBadge({ status }: { status: Status }) {
	return <span className={`status ${status}`}>{t(STATUS[status])}</span>;
}

export function Flags({ ext }: { ext: { locked: boolean; blocked: boolean; notice: string | null; syncError?: string | null } }) {
	if (!ext.locked && !ext.blocked && !ext.notice && !ext.syncError) return null;
	return (
		<span className="flags">
			{ext.blocked && (
				<span className="flag danger">
					<Icon name="forbid" size={13} />
					Downloads paused
				</span>
			)}
			{ext.locked && (
				<span className="flag">
					<Icon name="lock" size={13} />
					Locked
				</span>
			)}
			{ext.notice && (
				<span className="flag">
					<Icon name="megaphone" size={13} />
					Notice
				</span>
			)}
			{ext.syncError && (
				<span className="flag warn">
					<Icon name="alert" size={13} />
					Tag errors
				</span>
			)}
		</span>
	);
}

export function ExtCell({ ext, to }: { ext: { slug: string; title: string; summary?: string; logo: string | null; builtin?: boolean }; to?: string }) {
	return (
		<div className="who-cell">
			{ext.logo ? (
				<img src={ext.logo} alt="" width="32" height="32" loading="lazy" referrerPolicy="no-referrer" />
			) : (
				<span className={`key${ext.builtin ? " builtin" : ""}`} aria-hidden="true">
					{ext.title.trim()[0]?.toUpperCase()}
				</span>
			)}
			<div style={{ minWidth: 0 }}>
				<Link className="row-link" to={to ?? `/admin/extensions/${ext.slug}`}>
					{ext.title}
				</Link>
				<span className="sub">{ext.slug}</span>
				{ext.summary && <span className="clip">{ext.summary}</span>}
			</div>
		</div>
	);
}

export function UserCell({ user, sub }: { user: { id: number | null; username: string | null; avatarUrl: string | null }; sub?: React.ReactNode }) {
	if (!user.id) return <span className="muted">A deleted account</span>;
	return (
		<div className="who-cell">
			{user.avatarUrl ? (
				<img className="avatar" src={user.avatarUrl} alt="" width="32" height="32" loading="lazy" referrerPolicy="no-referrer" />
			) : (
				<span className="key" aria-hidden="true" />
			)}
			<div style={{ minWidth: 0 }}>
				<Link className="row-link" to={`/admin/users/${user.id}`}>
					{user.username}
				</Link>
				{sub && <span className="sub">{sub}</span>}
			</div>
		</div>
	);
}

export const ROLES = { user: "Member", moderator: "Moderator", admin: "Admin" } as const;

export function RoleBadge({ role }: { role: keyof typeof ROLES }) {
	return <span className={`role ${role}`}>{ROLES[role]}</span>;
}
