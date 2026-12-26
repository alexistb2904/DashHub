import type { ReactNode } from "react";
import { t } from "../i18n";
import { Link } from "../link";

type Props = { crumb: ReactNode; title: string; lede: ReactNode; toc: [id: string, label: string][]; actions?: ReactNode; children: ReactNode };

export function DocTable({ label, children }: { label: string; children: ReactNode }) {
	return (
		<div className="doc-table" role="region" aria-label={t(label)} tabIndex={0}>
			<table>{children}</table>
		</div>
	);
}

export function DocPage({ crumb, title, lede, toc, actions, children }: Props) {
	return (
		<main id="main" className="page">
			<p className="crumbs">
				<Link to="/docs">{t("common.docs")}</Link> / {t(crumb)}
			</p>
			<h1>{t(title)}</h1>
			<p className="lede">{t(lede)}</p>

			<div className="split">
				<article className="prose">{children}</article>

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
