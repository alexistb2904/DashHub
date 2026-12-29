import type { ComponentProps } from "react";
import { SiteSearch } from "../site/SiteSearch";
import { DocShell } from "../docs/DocShell";

type Section = { id: string; title: string; pages: { path: string; title: string }[] };
type Props = Pick<ComponentProps<typeof DocShell>, "contents" | "head" | "children"> & { sections: Section[]; folder?: string };

export const DeveloperShell = ({ sections, folder, ...page }: Props) => (
	<DocShell
		{...page}
		groups={sections.map((s) => ({ id: s.id, title: s.title, pages: s.pages.map((p) => ({ to: p.path, title: p.title })) }))}
		open={(id) => id === folder}
		label="docs.dev_pages"
		search={<SiteSearch id="dev-q" className="dev-search" placeholder="common.search_developer_docs" within="developers" />}
	/>
);
