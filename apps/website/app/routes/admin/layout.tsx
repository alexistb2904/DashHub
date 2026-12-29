import { NavLink, Outlet } from "react-router";
import { requireModerator } from "../../../server/accounts/auth";
import { attentionStats } from "../../../server/admin/stats";
import { isOwner } from "../../../server/announcements/webhooks";
import { Icon, type IconName } from "../../components/ui/Icon";
import adminCss from "../../styles/admin.css?url";
import type { Route } from "./+types/layout";

export const links: Route.LinksFunction = () => [{ rel: "stylesheet", href: adminCss }];

export async function loader({ request }: Route.LoaderArgs) {
	const user = await requireModerator(request);
	const a = await attentionStats();
	return { me: { username: user.username, avatarUrl: user.avatarUrl, role: user.role }, review: a.waiting, owner: isOwner(user) };
}

export const meta = () => [{ title: "Admin · DashHub extensions" }, { name: "robots", content: "noindex" }];

export default function Admin({ loaderData: d }: Route.ComponentProps) {
	const admin = d.me.role === "admin";
	const item = (to: string, icon: IconName, label: string, count?: number, end?: boolean) => (
		<NavLink to={to} end={end} prefetch="intent">
			<Icon name={icon} size={18} />
			{label}
			{!!count && <span className="count">{count}</span>}
		</NavLink>
	);
	return (
		<div className="admin">
			<aside className="admin-side">
				<div className="who">
					{d.me.avatarUrl && <img className="avatar" src={d.me.avatarUrl} alt="" width="32" height="32" referrerPolicy="no-referrer" />}
					<div>
						<strong>{d.me.username}</strong>
						{admin ? "Admin" : "Moderator"}
					</div>
				</div>
				<nav className="admin-nav" aria-label="Admin">
					{item("/admin", "dashboard", "Overview", undefined, true)}
					{item("/admin/analytics", "pulse", "Analytics")}
					<span className="group">Moderation</span>
					{item("/admin/review", "flag", "Review queue", d.review)}
					{item("/admin/extensions", "puzzle", "Extensions")}
					{item("/admin/profiles", "dashboard", "Profiles")}
					{item("/admin/shares", "sparkle", "Themes and widgets")}
					{item("/admin/comments", "chat", "Comments")}
					{admin && (
						<>
							<span className="group">People</span>
							{item("/admin/users", "team", "Users")}
						</>
					)}
					{item("/admin/activity", "time", "Activity log")}
					{d.owner && (
						<>
							<span className="group">Announcements</span>
							{item("/admin/changelogs", "megaphone", "Changelogs")}
							{item("/admin/reddit", "reddit", "Reddit post")}
							{item("/admin/feedback", "chat", "App feedback")}
						{item("/admin/webhooks", "discord", "Webhooks")}
						</>
					)}
				</nav>
			</aside>
			<main id="main" className="admin-main">
				<Outlet />
			</main>
		</div>
	);
}
