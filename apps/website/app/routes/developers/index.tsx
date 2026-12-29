import "../../styles/developers.css";
import { env } from "../../../server/env";
import { developerSections } from "../../../server/seo/developers";
import { CopyButton } from "../../components/developers/CopyButton";
import { DeveloperShell } from "../../components/developers/DeveloperShell";
import { DocCodeBlock } from "../../components/docs/DocCodeBlock";
import { Anchor } from "../../components/ui/Anchor";
import { Icon } from "../../components/ui/Icon";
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

const SOURCE = `git clone https://github.com/alexistb2904/DashHub.git
cd DashHub
./start.sh        # .\\start.ps1 on Windows`;

const GITHUB = "https://github.com/alexistb2904/DashHub";

const TASKS: { id: string; title: string; text: string; code?: string; links: [to: string, title: string, text: string][] }[] = [
	{
		id: "fix-or-change-dashhub",
		title: "Fix or change DashHub",
		text: "Run your own copy, find the code behind what you see, and change it. You need Python 3.11 and Node.js with pnpm.",
		code: SOURCE,
		links: [
			["/developers/development/architecture", "Find where the code is", "The folders, the programs and how they talk to each other"],
			["/developers/development/running-from-source", "Run from source", "The server and the interface, with live reload"],
			["/developers/development/building-desktop", "Build the desktop app", "On Windows, Linux and macOS"],
			[`${GITHUB}/blob/main/CONTRIBUTING.md`, "Send your change", "How to test it and open a pull request"],
		],
	},
	{
		id: "make-an-extension",
		title: "Make an extension",
		text: "One folder, one Python file, and your own keys and widgets on the screen.",
		links: [
			["/developers/extensions/first-extension", "Write your first extension", "A small counter, step by step"],
			[`${GITHUB}/tree/main/plugins/_template`, "Copy the template", "A working extension that uses every feature"],
			["/developers/extensions/debugging", "Find why it fails", "The log, the manifest and the developer tools"],
			["/developers/extensions/publishing", "Publish it", "Tag a release and submit it once"],
		],
	},
	{
		id: "look-something-up",
		title: "Look something up",
		text: "Names, arguments and formats, to keep open while you code.",
		links: [
			["/developers/reference/plugin-class", "The Plugin class", "Every attribute, method and helper"],
			["/developers/reference/fields", "field()", "Every kind of form field"],
			["/developers/reference/widget-api", "The widget API", "window.DashHub, in JavaScript"],
			["/developers/reference/deck-format", "The format of deck.json", "Buttons, gestures, conditions and variables"],
		],
	},
];

export default function Developers({ loaderData: { origin, sections } }: Route.ComponentProps) {
	return (
		<DeveloperShell
			sections={sections}
			head={
				<>
					<h1>Developer documentation</h1>
					<p className="lede">Repair DashHub, write an extension, or look up how something works. Every page is also plain Markdown, for the AI you work with.</p>
				</>
			}>
			{TASKS.map((task) => (
				<section key={task.id} className="dev-task" aria-labelledby={task.id}>
					<h2 id={task.id}>
						{task.title}
						<Anchor id={task.id} />
					</h2>
					<p>{task.text}</p>
					{task.code && <DocCodeBlock language="Shell">{task.code}</DocCodeBlock>}
					<ul>
						{task.links.map(([to, title, text]) => (
							<li key={to}>
								<Link to={to}>
									<strong>
										{title}
										{!to.startsWith("/") && <Icon name="external" size={16} />}
									</strong>
									<span>{text}</span>
								</Link>
							</li>
						))}
					</ul>
				</section>
			))}

			<section className="dev-task" aria-labelledby="build-with-an-ai">
				<h2 id="build-with-an-ai">
					Build with an AI
					<Anchor id="build-with-an-ai" />
				</h2>
				<p>Give your AI the link for what you want to make, then describe it. Each link holds everything the AI needs to know.</p>
				<ul className="dev-links">
					{GIVE_TO_AI.map(({ make, text, link }) => (
						<li key={make}>
							<div>
								<a href={link}>{make}</a>
								<span>{text}</span>
							</div>
							<CopyButton text={new URL(link, origin).href} label="Copy link" about={make} />
						</li>
					))}
				</ul>
			</section>

			<div className="dev-all">
				<h2>Every page</h2>
				{sections.map((s) => (
					<section key={s.id} aria-labelledby={s.id}>
						<h3 id={s.id}>
							{s.title}
							<Anchor id={s.id} />
						</h3>
						<p>{s.text}</p>
						<ul>
							{s.pages.map((p) => (
								<li key={p.path}>
									<Link to={p.path}>{p.title}</Link>
								</li>
							))}
						</ul>
					</section>
				))}
			</div>
		</DeveloperShell>
	);
}
