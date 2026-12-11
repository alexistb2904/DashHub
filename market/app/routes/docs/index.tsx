import { Link } from "react-router";
import { env } from "../../../server/env";
import { Icon, type IconName } from "../../components/Icon";
import { COMPARISONS, NEST_GUIDE } from "../../content/discover";
import { article, crumbs, itemList, seo } from "../../seo";
import type { Route } from "./+types/index";

type Card = { to: string; icon: IconName; title: string; text: string };

export const GUIDES: Card[] = [
	{ to: NEST_GUIDE.path, icon: "dashboard", title: NEST_GUIDE.linkText, text: "Cast your PC dashboard to a Nest Hub without changing anything on the device." },
	{ to: "/docs/android", icon: "phone", title: "Android Companion", text: "Pair a phone or tablet over Wi-Fi and set it up as a dedicated DashHub screen." },
	{ to: "/docs/faq", icon: "question", title: "Questions and answers", text: "Screens that work, antivirus warnings, privacy, and what each version can do." },
	{ to: "/docs/discord", icon: "discord", title: "Link Discord", text: "Create the small Discord app DashHub needs, one click at a time. About two minutes." },
	{ to: "/docs/api-requests", icon: "terminal", title: "Show any web API", text: "Call an API from your PC and show its answer as a figure, a chart or a key label." },
	{ to: "/docs/webhooks", icon: "broadcast", title: "Webhooks", text: "Send a value, a banner or a page change to your screens from a script, Home Assistant or a CI job." },
	{ to: "/docs/custom-html", icon: "apps", title: "Custom HTML widgets", text: "Write your own widget in HTML, CSS and JavaScript, with live values and a large editor." },
	{ to: "/docs/mcp", icon: "robot", title: "AI assistants (MCP)", text: "Let Claude or another AI app on your PC build pages, press your buttons and read your screens." },
	{ to: "/publishing", icon: "puzzle", title: "Publish an extension", text: "Put a plugin in a public repository, push a tag and submit it once for review." },
];

const COMPARE: Card[] = COMPARISONS.map((c) => ({ to: c.path, icon: "gamepad", title: `DashHub vs ${c.name}`, text: c.description }));

const TITLE = "DashHub documentation";
const DESCRIPTION = "Set up DashHub on a Nest Hub, tablet or phone. Explore the Discord and web API guides, and compare DashHub with Stream Deck and Macro Deck.";

export const loader = () => ({ origin: env.publicUrl });

export function meta({ loaderData: data }: Route.MetaArgs) {
	const origin = data?.origin ?? "";
	return seo({
		title: TITLE,
		description: DESCRIPTION,
		origin,
		path: "/docs",
		jsonLd: [
			{ ...article(origin, { title: TITLE, description: DESCRIPTION, path: "/docs" }), "@type": "CollectionPage", mainEntity: itemList(origin, [...GUIDES, ...COMPARE].map((c) => [c.title, c.to])) },
			crumbs(origin, [
				["DashHub", "/"],
				["Docs", "/docs"],
			]),
		],
	});
}

function Cards({ items }: { items: Card[] }) {
	return (
		<ul className="docs-list">
			{items.map((g) => (
				<li key={g.to}>
					<Link to={g.to} className="panel">
						<Icon name={g.icon} size={24} />
						<strong>{g.title}</strong>
						<span>{g.text}</span>
					</Link>
				</li>
			))}
		</ul>
	);
}

export default function Docs() {
	return (
		<main id="main" className="page">
			<h1>Documentation</h1>
			<p className="lede">Answers to common questions, and setup guides for the apps that need a few steps before DashHub can talk to them.</p>
			<h2 className="docs-group">Guides</h2>
			<Cards items={GUIDES} />
			<h2 className="docs-group">Compare control decks</h2>
			<Cards items={COMPARE} />
		</main>
	);
}
