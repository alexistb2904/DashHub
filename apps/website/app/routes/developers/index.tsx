import "../../styles/developers.css";
import { env } from "../../../server/env";
import { developerSections } from "../../../server/seo/developers";
import { CopyButton } from "../../components/developers/CopyButton";
import { Anchor } from "../../components/ui/Anchor";
import { Icon, type IconName } from "../../components/ui/Icon";
import { GIVE_TO_AI } from "../../content/developers";
import { Link } from "../../link";
import { article, crumbs, itemList, seo } from "../../seo";
import type { Route } from "./+types/index";

const TITLE = "DashHub developer documentation";
const DESCRIPTION = "Write a DashHub extension, look up the plugin API, run DashHub from source, or give an AI the one page it needs.";

export const loader = () => ({ origin: env.publicUrl, sections: developerSections });

export function meta({ loaderData: data }: Route.MetaArgs) {
	const origin = data?.origin ?? "";
	return [
		...seo({
			title: TITLE,
			description: DESCRIPTION,
			origin,
			path: "/developers",
			jsonLd: [
				{
					...article(origin, { title: TITLE, description: DESCRIPTION, path: "/developers" }),
					"@type": "CollectionPage",
					mainEntity: itemList(
						origin,
						(data?.sections ?? []).flatMap((s) => s.pages.map((p): [string, string] => [p.title, p.path]))
					),
				},
				crumbs(origin, [
					["DashHub", "/"],
					["Docs", "/docs"],
					["Developers", "/developers"],
				]),
			],
		}),
		{ tagName: "link", rel: "alternate", type: "text/markdown", href: `${origin}/developers/llms.txt` },
	];
}

const START: { to: string; icon: IconName; title: string; text: string }[] = [
	{ to: "/developers/reference/plugin-class", icon: "book", title: "The Plugin class", text: "Every attribute, method and helper." },
	{
		to: "https://github.com/alexistb2904/DashHub/tree/main/plugins/_template",
		icon: "copy",
		title: "The template",
		text: "A working extension that uses every feature, to copy and rename.",
	},
	{ to: "/developers/development/architecture", icon: "folder", title: "Architecture", text: "The folders, the programs and how they talk to each other." },
	{ to: "/developers/development/running-from-source", icon: "terminal", title: "Run from source", text: "The server and the interface, with live reload." },
];

export default function Developers({ loaderData: { origin, sections } }: Route.ComponentProps) {
	return (
		<main id="main" className="page docs-index">
			<p className="crumbs">
				<Link to="/docs">Docs</Link> / Developers
			</p>
			<h1>Developer documentation</h1>
			<p className="lede">Write an extension, look up the API, or work on DashHub itself. Every page is also plain Markdown, for the AI you work with.</p>

			<section className="docs-start" aria-label="Start here">
				<div className="docs-start-grid">
					<Link to="/developers/extensions/first-extension" className="docs-feature main">
						<span className="docs-glyph">
							<Icon name="puzzle" size={28} />
						</span>
						<strong>Write your first extension</strong>
						<span>A small counter in Python, step by step, from an empty folder to a button on your screen.</span>
						<ul className="docs-facts">
							<li>One folder, one Python file</li>
							<li>State, actions, settings and your own widgets</li>
							<li>Published from your own repository</li>
						</ul>
						<span className="docs-go">
							Start the tutorial <Icon name="arrow" size={18} />
						</span>
					</Link>
					{START.map((s) => (
						<Link key={s.to} to={s.to} className="docs-feature">
							<span className="docs-glyph">
								<Icon name={s.icon} size={24} />
							</span>
							<span className="docs-feature-text">
								<strong>{s.title}</strong>
								<span>{s.text}</span>
							</span>
							<Icon name={s.to.startsWith("/") ? "arrow" : "external"} size={20} />
						</Link>
					))}
				</div>
			</section>

			<section className="docs-section" aria-labelledby="build-with-an-ai">
				<div className="docs-section-head">
					<h2 id="build-with-an-ai">
						Build with an AI
						<Anchor id="build-with-an-ai" />
					</h2>
					<p>Give your AI the link for what you want to make, then describe it. Each link holds everything the AI needs to know.</p>
				</div>
				<ul className="dev-links">
					{GIVE_TO_AI.map(({ make, text, link }) => (
						<li key={make}>
							<div>
								<strong>{make}</strong>
								<span>{text}</span>
								<a href={link}>{link.replace(/^\//, `${origin.replace(/^https?:\/\//, "")}/`).replace(/^https:\/\//, "")}</a>
							</div>
							<CopyButton text={new URL(link, origin).href} label="Copy link" about={make} />
						</li>
					))}
				</ul>
			</section>

			{sections.map((s) => (
				<section key={s.id} className="docs-section" aria-labelledby={s.id}>
					<div className="docs-section-head">
						<h2 id={s.id}>
							{s.title}
							<Anchor id={s.id} />
						</h2>
						<p>{s.text}</p>
					</div>
					<ul className="docs-rows">
						{s.pages.map((p) => (
							<li key={p.path}>
								<Link to={p.path}>
									<span>
										<strong>{p.title}</strong>
										<span>{p.description}</span>
									</span>
									<Icon name="arrow" size={18} />
								</Link>
							</li>
						))}
					</ul>
				</section>
			))}
		</main>
	);
}
