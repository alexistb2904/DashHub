import type { ReactNode } from "react";
import { t } from "../../i18n";
import { NavLink } from "../../link";
import { Icon } from "../ui/Icon";

export type PageGroup = { id: string; title: string; pages: { to: string; title: string }[] };

type Props = { groups: PageGroup[]; open: (id: string) => boolean; label: string; search?: ReactNode; contents?: ReactNode; head: ReactNode; children: ReactNode };

const Pages = ({ groups, open, label }: Pick<Props, "groups" | "open" | "label">) => (
	<nav className="doc-pages" aria-label={t(label)}>
		{groups.map((g) => (
			<details key={g.id} open={open(g.id)}>
				<summary>
					{t(g.title)}
					<Icon name="chevron" size={18} />
				</summary>
				{g.pages.map((p) => (
					<NavLink key={p.to} to={p.to} end>
						{t(p.title)}
					</NavLink>
				))}
			</details>
		))}
	</nav>
);

function Fold({ label, children }: { label: string; children: ReactNode }) {
	return (
		<details className="doc-fold">
			<summary>
				{t(label)}
				<Icon name="chevron" size={18} />
			</summary>
			{children}
		</details>
	);
}

/** A page between the list of its neighbours and its own contents. Both fold above the text when there is no room beside it. */
export function DocShell({ search, contents, head, children, ...pages }: Props) {
	return (
		<main id="main" className={contents ? "page doc" : "page doc wide"}>
			<aside className="doc-side">
				{search}
				<Pages {...pages} />
			</aside>
			<div className="doc-main">
				{head}
				<div className="doc-folds">
					<Fold label={pages.label}>
						<Pages {...pages} />
					</Fold>
					{contents && <Fold label="docs.on_this_page">{contents}</Fold>}
				</div>
				{children}
			</div>
			{contents && (
				<aside className="doc-toc">
					<h2>{t("docs.on_this_page")}</h2>
					{contents}
				</aside>
			)}
		</main>
	);
}
