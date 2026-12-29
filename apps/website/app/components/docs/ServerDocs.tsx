import type { IconName } from "../ui/Icon";
import { t } from "../../i18n";
import { Link } from "../../link";

export const SERVER_PAGES: { to: string; icon: IconName; title: string; text: string }[] = [
	{ to: "/docs/server", icon: "house", title: "docs.start_a_server", text: "docs.run_dashhub_on_a_pi_or_2" },
	{ to: "/docs/server/link-pc", icon: "computer", title: "docs.link_a_pc", text: "docs.bring_a_pcs_pages_actions_and" },
	{ to: "/docs/server/hosting", icon: "box", title: "docs.other_setups", text: "docs.bridge_networks_a_vps_or_coolify" },
	{ to: "/docs/server/reference", icon: "book", title: "docs.reference", text: "docs.settings_security_a_lost_password_updates" },
];

export const ServerCrumb = ({ page }: { page: string }) => (
	<>
		<Link to="/docs/server">{t("docs.dashhub_server")}</Link> / {t(page)}
	</>
);

export const ServerLinks = ({ current }: { current: string }) => (
	<>
		{SERVER_PAGES.filter((p) => p.to !== current).map((p) => (
			<Link key={p.to} className="button" to={p.to}>
				{t(p.title)}
			</Link>
		))}
	</>
);
