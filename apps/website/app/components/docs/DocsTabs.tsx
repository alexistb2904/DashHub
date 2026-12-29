import { bare, t } from "../../i18n";
import { Link } from "../../link";
import { Icon, type IconName } from "../ui/Icon";

const TABS: { to: string; icon: IconName; label: string; at: RegExp }[] = [
	{ to: "/docs", icon: "book", label: "common.guides", at: /^\/(docs(?!\/(troubleshooting|faq))|guides|publishing)(\/|$)/ },
	{ to: "/docs/troubleshooting", icon: "pulse", label: "common.fix_a_problem", at: /^\/docs\/troubleshooting/ },
	{ to: "/docs/faq", icon: "question", label: "common.faq", at: /^\/docs\/faq/ },
	{ to: "/developers", icon: "terminal", label: "common.developers", at: /^\/developers/ },
];

/** The parts of the documentation, on top of each of its pages. */
export function DocsTabs({ pathname }: { pathname: string }) {
	const path = bare(pathname);
	const current = TABS.find((tab) => tab.at.test(path));
	if (!current) return null;
	return (
		<nav className="docs-tabs" aria-label={t("common.documentation")}>
			<div>
				{TABS.map((tab) => (
					<Link key={tab.to} to={tab.to} aria-current={tab !== current ? undefined : path === tab.to ? "page" : "true"}>
						<Icon name={tab.icon} size={18} />
						{t(tab.label)}
					</Link>
				))}
			</div>
		</nav>
	);
}
