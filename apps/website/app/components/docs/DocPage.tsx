import { Children, cloneElement, isValidElement, type ReactNode } from "react";
import { NEST_GUIDE, PHONE_GUIDE } from "../../content/discover";
import { type Group, GUIDES } from "../../content/guides";
import { t } from "../../i18n";
import { Link } from "../../link";
import { Anchor } from "../ui/Anchor";
import { Icon } from "../ui/Icon";
import { DocShell, type PageGroup } from "./DocShell";
import { SERVER_PAGES } from "./ServerDocs";

type Props = { crumb: ReactNode; title: string; lede: ReactNode; toc: [id: string, label: string][]; actions?: ReactNode; children: ReactNode };

export function DocTable({ label, children }: { label: string; children: ReactNode }) {
	return (
		<div className="doc-table" role="region" aria-label={t(label)} tabIndex={0}>
			<table>{children}</table>
		</div>
	);
}

const withAnchors = (children: ReactNode) =>
	Children.map(children, (child) =>
		isValidElement<{ id?: string; children?: ReactNode }>(child) && (child.type === "h2" || child.type === "h3") && child.props.id
			? cloneElement(child, undefined, child.props.children, <Anchor id={child.props.id} />)
			: child
	);

const of = (group: Group) => GUIDES.filter((guide) => guide.group === group);
const PAGES: PageGroup[] = [
	{ id: "start", title: "docs.set_up_a_screen", pages: of("start") },
	{ id: "apps", title: "docs.connect_your_apps", pages: of("apps") },
	{ id: "build", title: "docs.build_your_own", pages: of("build") },
	{ id: "server", title: "docs.dashhub_server", pages: SERVER_PAGES },
	{
		id: "ideas",
		title: "docs.ideas",
		pages: [
			{ to: PHONE_GUIDE.path, title: "common.old_phone_or_tablet_setup" },
			{ to: NEST_GUIDE.path, title: "common.google_nest_hub_setup" },
		],
	},
];

export function DocPage({ crumb, title, lede, toc, actions, children }: Props) {
	return (
		<DocShell
			groups={PAGES}
			open={() => true}
			label="docs.all_guides"
			contents={
				<nav className="toc" aria-label={t("docs.on_this_page")}>
					{toc.map(([id, label]) => (
						<a key={id} href={`#${id}`}>
							{t(label)}
						</a>
					))}
				</nav>
			}
			head={
				<>
					<p className="crumbs">
						<Link to="/docs">{t("common.docs")}</Link> / {t(crumb)}
					</p>
					<h1>{t(title)}</h1>
					<p className="lede">{t(lede)}</p>
					{actions && <div className="actions">{actions}</div>}
				</>
			}>
			<article className="prose">{withAnchors(children)}</article>
			<Link to="/docs/troubleshooting" className="doc-stuck">
				<Icon name="pulse" size={22} />
				<span>
					<strong>{t("docs.still_stuck")}</strong>
					{t("docs.fix_text")}
				</span>
				<Icon name="arrow" size={20} />
			</Link>
		</DocShell>
	);
}
