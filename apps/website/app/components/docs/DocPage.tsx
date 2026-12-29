import { Children, cloneElement, isValidElement, type ReactNode } from "react";
import { t } from "../../i18n";
import { Link } from "../../link";
import { Anchor } from "../ui/Anchor";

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

export function DocPage({ crumb, title, lede, toc, actions, children }: Props) {
	return (
		<main id="main" className="page">
			<p className="crumbs">
				<Link to="/docs">{t("common.docs")}</Link> / {t(crumb)}
			</p>
			<h1>{t(title)}</h1>
			<p className="lede">{t(lede)}</p>

			<div className="split">
				<article className="prose">{withAnchors(children)}</article>

				<aside className="panel">
					<h2>{t("docs.on_this_page")}</h2>
					<nav className="toc" aria-label={t("docs.on_this_page")}>
						{toc.map(([id, label]) => (
							<a key={id} href={`#${id}`}>
								{t(label)}
							</a>
						))}
					</nav>
					{actions && (
						<div className="actions" style={{ marginTop: 18 }}>
							{actions}
						</div>
					)}
				</aside>
			</div>
		</main>
	);
}
