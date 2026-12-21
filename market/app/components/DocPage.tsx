import type { ReactNode } from "react";
import { Link } from "react-router";

type Props = { crumb: ReactNode; title: string; lede: ReactNode; toc: [id: string, label: string][]; actions?: ReactNode; children: ReactNode };

export function DocTable({ label, children }: { label: string; children: ReactNode }) {
	return (
		<div className="doc-table" role="region" aria-label={label} tabIndex={0}>
			<table>{children}</table>
		</div>
	);
}

export function DocPage({ crumb, title, lede, toc, actions, children }: Props) {
	return (
		<main id="main" className="page">
			<p className="crumbs">
				<Link to="/docs">Docs</Link> / {crumb}
			</p>
			<h1>{title}</h1>
			<p className="lede">{lede}</p>

			<div className="split">
				<article className="prose">{children}</article>

				<aside className="panel">
					<h2>On this page</h2>
					<nav className="toc" aria-label="On this page">
						{toc.map(([id, label]) => (
							<a key={id} href={`#${id}`}>
								{label}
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
