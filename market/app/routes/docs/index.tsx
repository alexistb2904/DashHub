import { Link } from "react-router";
import { env } from "../../../server/env";
import { Icon, type IconName } from "../../components/Icon";
import { COMPARISONS, NEST_GUIDE, PHONE_GUIDE } from "../../content/discover";
import { article, crumbs, itemList, seo } from "../../seo";
import type { Route } from "./+types/index";

type Group = "start" | "apps" | "build" | "ideas";
type Card = { to: string; icon: IconName; title: string; text: string; group?: Group };

export const GUIDES: Card[] = [
	{ to: "/docs/android", icon: "phone", title: "Android Companion", text: "Pair a phone or tablet over Wi-Fi and set it up as a dedicated DashHub screen.", group: "start" },
	{ to: "/docs/browser", icon: "computer", title: "Open it in a browser", text: "Use a tablet, an iPad, an Echo Show or a second monitor as a DashHub screen.", group: "start" },
	{ to: "/docs/cast", icon: "broadcast", title: "Cast to a display", text: "Show your deck on a Nest Hub, a Chromecast or a TV, with nothing to install on it.", group: "start" },
	{
		to: "/docs/server",
		icon: "house",
		title: "DashHub Server",
		text: "Run DashHub on a Pi or a NAS so your screens and automations keep going while every PC is off.",
		group: "start",
	},
	{ to: "/docs/faq", icon: "question", title: "Questions and answers", text: "Screens that work, antivirus warnings, privacy, and what each version can do.", group: "start" },
	{ to: "/docs/discord", icon: "discord", title: "Link Discord", text: "Create the small Discord app DashHub needs, one click at a time. About two minutes.", group: "apps" },
	{
		to: "/docs/api-requests",
		icon: "terminal",
		title: "Show any web API",
		text: "Call an API from your PC and show its answer as a figure, a chart or a key label.",
		group: "apps",
	},
	{
		to: "/docs/webhooks",
		icon: "broadcast",
		title: "Webhooks",
		text: "Send a value, a banner or a page change to your screens from a script, Home Assistant or a CI job.",
		group: "apps",
	},
	{
		to: "/docs/mcp",
		icon: "robot",
		title: "AI assistants (MCP)",
		text: "Let Claude or another AI app on your PC build pages, press your buttons and read your screens.",
		group: "apps",
	},
	{
		to: "/docs/custom-html",
		icon: "apps",
		title: "Custom HTML widgets",
		text: "Write your own widget in HTML, CSS and JavaScript, with live variables, actions on a tap and settings of its own.",
		group: "build",
	},
	{ to: "/docs/themes", icon: "sparkle", title: "Themes", text: "Change the colors, font and corners of your screens, make your own and share it.", group: "build" },
	{ to: "/docs/profiles", icon: "dashboard", title: "Profiles", text: "Export a whole setup, import one from someone else and share yours.", group: "build" },
	{ to: "/docs/widgets", icon: "copy", title: "Copy and share widgets", text: "Copy a widget as code, paste it on another page and share it on the site.", group: "build" },
	{ to: "/publishing", icon: "puzzle", title: "Publish an extension", text: "Put a plugin in a public repository, push a tag and submit it once for review.", group: "build" },
	{ to: PHONE_GUIDE.path, icon: "phone", title: PHONE_GUIDE.linkText, text: "Turn the phone or tablet in your drawer into a free control deck for your PC.", group: "ideas" },
	{
		to: NEST_GUIDE.path,
		icon: "dashboard",
		title: NEST_GUIDE.linkText,
		text: "What a Nest Hub on your desk can do once DashHub drives it: OBS scenes, Discord, music and lyrics.",
		group: "ideas",
	},
];

const COMPARE: Card[] = COMPARISONS.map((c) => ({ to: c.path, icon: "gamepad", title: `DashHub vs ${c.name}`, text: c.description }));

const TITLE = "DashHub documentation";
const DESCRIPTION = "Set up DashHub on an Android phone, a tablet, an iPad or a Nest Hub. Guides for Discord, web APIs and webhooks, plus Stream Deck and Macro Deck comparisons.";

export const loader = () => ({ origin: env.publicUrl });

export function meta({ loaderData: data }: Route.MetaArgs) {
	const origin = data?.origin ?? "";
	return seo({
		title: TITLE,
		description: DESCRIPTION,
		origin,
		path: "/docs",
		jsonLd: [
			{
				...article(origin, { title: TITLE, description: DESCRIPTION, path: "/docs" }),
				"@type": "CollectionPage",
				mainEntity: itemList(
					origin,
					[...GUIDES, ...COMPARE].map((c) => [c.title, c.to])
				),
			},
			crumbs(origin, [
				["DashHub", "/"],
				["Docs", "/docs"],
			]),
		],
	});
}

const of = (g: Group) => GUIDES.filter((c) => c.group === g);

const SECTIONS: { id: string; title: string; text: string; items: Card[] }[] = [
	{ id: "apps", title: "Connect your apps", text: "Bring in Discord, any web API, your own scripts or an AI assistant.", items: of("apps") },
	{ id: "build", title: "Build your own", text: "Write a widget in HTML, make a theme, and share your profiles, widgets and plugins.", items: of("build") },
	{
		id: "compare",
		title: "Ideas and comparisons",
		text: "What an old phone, a tablet or a Nest Hub can do with DashHub, and how it differs from the decks you may already know.",
		items: [...of("ideas"), ...COMPARE],
	},
];

export default function Docs() {
	const [lead, ...setup] = of("start");
	return (
		<main id="main" className="page docs-index">
			<h1>Documentation</h1>
			<p className="lede">Set up a phone, a tablet or a display as your DashHub screen, connect your apps, and find answers to common questions.</p>

			<section className="docs-start" aria-labelledby="start">
				<h2 id="start">Start here</h2>
				<div className="docs-start-grid">
					<Link to={lead.to} className="docs-feature main">
						<span className="docs-glyph">
							<Icon name={lead.icon} size={28} />
						</span>
						<strong>{lead.title}</strong>
						<span>{lead.text}</span>
						<ul className="docs-facts">
							<li>Android 5 or later, or 2.3 to 4.4 with a separate app</li>
							<li>Pairs over Wi-Fi by scanning a code</li>
							<li>Stays on while plugged in</li>
						</ul>
						<span className="docs-go">
							Set up a phone or tablet <Icon name="arrow" size={18} />
						</span>
					</Link>
					{setup.map((g) => (
						<Link key={g.to} to={g.to} className="docs-feature">
							<span className="docs-glyph">
								<Icon name={g.icon} size={24} />
							</span>
							<span className="docs-feature-text">
								<strong>{g.title}</strong>
								<span>{g.text}</span>
							</span>
							<Icon name="arrow" size={20} />
						</Link>
					))}
				</div>
			</section>

			{SECTIONS.map((s) => (
				<section key={s.id} className="docs-section" aria-labelledby={s.id}>
					<div className="docs-section-head">
						<h2 id={s.id}>{s.title}</h2>
						<p>{s.text}</p>
					</div>
					<ul className="docs-rows">
						{s.items.map((g) => (
							<li key={g.to}>
								<Link to={g.to}>
									<Icon name={g.icon} size={22} />
									<span>
										<strong>{g.title}</strong>
										<span>{g.text}</span>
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
