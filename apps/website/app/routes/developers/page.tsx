import "../../styles/developers.css";
import { env } from "../../../server/env";
import { developerPage, developerPages, developerSections } from "../../../server/seo/developers";
import { Blocks } from "../../components/developers/Blocks";
import { CopyButton } from "../../components/developers/CopyButton";
import { Icon } from "../../components/ui/Icon";
import { Link, NavLink } from "../../link";
import { article, crumbs, seo } from "../../seo";
import type { Route } from "./+types/page";

export function loader({ params }: Route.LoaderArgs) {
	const page = developerPage(`/developers/${params["*"]}`);
	if (!page) throw new Response("Not found", { status: 404 });
	const { path, source, folder, title, description } = page;
	const [main, ...blocks] = page.blocks;
	const at = developerPages.indexOf(page);
	const near = (i: number) => developerPages[i] && { path: developerPages[i].path, title: developerPages[i].title };
	return {
		page: { path, source, folder, title, description, id: "id" in main ? main.id : undefined, blocks },
		sections: developerSections.map((s) => ({ id: s.id, title: s.title, pages: s.pages.map((p) => ({ path: p.path, title: p.title })) })),
		prev: near(at - 1),
		next: near(at + 1),
		origin: env.publicUrl,
	};
}

export function meta({ loaderData: data }: Route.MetaArgs) {
	if (!data) return [];
	const { page, sections, origin } = data;
	const { path, description } = page;
	const title = `${page.title} | DashHub developers`;
	return [
		...seo({
			title,
			description,
			origin,
			path,
			type: "article",
			jsonLd: [
				article(origin, { title: page.title, description, path }),
				crumbs(origin, [
					["DashHub", "/"],
					["Docs", "/docs"],
					["Developers", "/developers"],
					[sections.find((s) => s.id === page.folder)!.title, `/developers#${page.folder}`],
					[page.title, path],
				]),
			],
		}),
		{ tagName: "link", rel: "alternate", type: "text/markdown", href: `${origin}${path}.md` },
	];
}

type Data = Route.ComponentProps["loaderData"];

const Pages = ({ sections, folder }: { sections: Data["sections"]; folder: string }) => (
	<nav className="dev-pages" aria-label="Developer documentation">
		{sections.map((s) => (
			<details key={s.id} open={s.id === folder}>
				<summary>
					{s.title}
					<Icon name="chevron" size={18} />
				</summary>
				{s.pages.map((p) => (
					<NavLink key={p.path} to={p.path} end>
						{p.title}
					</NavLink>
				))}
			</details>
		))}
	</nav>
);

export default function DeveloperPage({ loaderData: { page, sections, prev, next } }: Route.ComponentProps) {
	const { path, folder } = page;
	const toc = page.blocks.flatMap((b) => ("depth" in b && b.depth < 4 ? [b] : []));
	const contents = (
		<nav className="toc" aria-label="On this page">
			{toc.map((h) => (
				<a key={h.id} href={`#${h.id}`} className={`depth-${h.depth}`} dangerouslySetInnerHTML={{ __html: h.html.replace(/<\/?a\b[^>]*>/g, "") }} />
			))}
		</nav>
	);
	return (
		<main id="main" className="page dev" key={path}>
			<aside className="dev-side">
				<Pages sections={sections} folder={folder} />
			</aside>

			<div className="dev-main">
				<p className="crumbs">
					<Link to="/docs">Docs</Link> / <Link to="/developers">Developers</Link> /{" "}
					<Link to={`/developers#${folder}`}>{sections.find((s) => s.id === folder)!.title}</Link>
				</p>
				<h1 id={page.id}>{page.title}</h1>
				<p className="lede">{page.description}</p>
				<div className="actions">
					<CopyButton from={`${path}.md`} label="Copy as Markdown" />
					<a className="btn quiet" href={`${path}.md`}>
						<Icon name="paste" size={18} />
						View as Markdown
					</a>
					<a className="btn quiet" href={`https://github.com/alexistb2904/DashHub/edit/main/${page.source}`} target="_blank" rel="noopener">
						<Icon name="edit" size={18} />
						Edit on GitHub
					</a>
				</div>

				<details className="dev-fold">
					<summary>
						All the pages
						<Icon name="chevron" size={18} />
					</summary>
					<Pages sections={sections} folder={folder} />
				</details>
				{toc.length > 1 && (
					<details className="dev-fold">
						<summary>
							On this page
							<Icon name="chevron" size={18} />
						</summary>
						{contents}
					</details>
				)}

				<article className="prose">
					<Blocks blocks={page.blocks} />
				</article>

				<nav className="dev-next" aria-label="Previous and next page">
					{prev && (
						<Link to={prev.path} rel="prev">
							<small>Previous</small>
							{prev.title}
						</Link>
					)}
					{next && (
						<Link to={next.path} rel="next">
							<small>Next</small>
							{next.title}
						</Link>
					)}
				</nav>
			</div>

			{toc.length > 1 && (
				<aside className="dev-toc">
					<h2>On this page</h2>
					{contents}
				</aside>
			)}
		</main>
	);
}
