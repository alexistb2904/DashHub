import { env } from "../../../server/env";
import { SERVER_PAGES } from "../../components/docs/ServerDocs";
import { Anchor } from "../../components/ui/Anchor";
import { AskUs } from "../../components/site/AskUs";
import { Icon, type IconName } from "../../components/ui/Icon";
import { SiteSearch } from "../../components/site/SiteSearch";
import { COMMON_FIXES } from "../../content/fixes";
import { COMPARE, GUIDES, type Group } from "../../content/guides";
import { article, crumbs, itemList, seo } from "../../seo";
import type { Route } from "./+types/index";
import { rich, t } from "../../i18n";
import { Link } from "../../link";

const TITLE = "docs.dashhub_documentation";
const DESCRIPTION = "docs.set_up_dashhub_on_an_android";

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
				[t("common.docs"), "/docs"],
			]),
		],
	});
}

const of = (g: Group) => GUIDES.filter((c) => c.group === g);

const SCREENS: { to: string; icon: IconName; title: string; text: string }[] = [
	{ to: "/docs/android", icon: "phone", title: "docs.on_android", text: "docs.on_android_text" },
	{ to: "/docs/iphone-ipad", icon: "apple", title: "docs.popular_ipad", text: "docs.on_apple_text" },
	{ to: "/docs/cast", icon: "broadcast", title: "docs.on_cast", text: "docs.on_cast_text" },
	{ to: "/docs/browser", icon: "window", title: "docs.on_browser", text: "docs.on_browser_text" },
	{ to: "/docs/connect", icon: "wifi", title: "docs.not_sure", text: "docs.not_sure_text" },
];

const DEVELOPERS: { title: string; links: [to: string, label: string][] }[] = [
	{
		title: "docs.dev_fix",
		links: [
			["/developers/development/running-from-source", "docs.dev_source"],
			["/developers/development/architecture", "docs.dev_architecture"],
			["/developers/development/building-desktop", "docs.dev_build"],
		],
	},
	{
		title: "docs.dev_extend",
		links: [
			["/developers/extensions/first-extension", "docs.dev_first"],
			["/developers/extensions/debugging", "docs.dev_debug"],
			["/developers#build-with-an-ai", "docs.dev_ai"],
		],
	},
	{
		title: "docs.dev_lookup",
		links: [
			["/developers/reference/plugin-class", "docs.dev_plugin"],
			["/developers/reference/widget-api", "docs.dev_widget"],
			["/developers/reference/deck-format", "docs.dev_deck"],
		],
	},
];

const MORE: { id: string; title: string; items: { to: string; title: string; text: string }[] }[] = [
	{ id: "apps", title: "docs.connect_your_apps", items: of("apps") },
	{ id: "build", title: "docs.build_your_own", items: of("build") },
	{ id: "server", title: "docs.dashhub_server", items: SERVER_PAGES },
];

const PICTURES = ["phone", "home"];

export default function Docs() {
	return (
		<main id="main" className="page docs-index">
			<header className="docs-hero">
				<h1>{t("docs.how_can_we_help")}</h1>
				<SiteSearch id="docs-q" className="search" placeholder="docs.search_example" />
			</header>

			<div className="docs-doors">
				<section className="docs-door" aria-labelledby="start">
					<h2 id="start">{t("docs.set_up_a_screen")}</h2>
					<p>{rich("docs.new_here", [<Link key={0} to="/download" />])}</p>
					<ul>
						{SCREENS.map((s) => (
							<li key={s.to}>
								<Link to={s.to}>
									<Icon name={s.icon} size={24} />
									<span>
										<strong>{t(s.title)}</strong>
										<span>{t(s.text)}</span>
									</span>
									<Icon name="arrow" size={18} />
								</Link>
							</li>
						))}
					</ul>
				</section>
				<section className="docs-door" aria-labelledby="fix">
					<h2 id="fix">{t("common.fix_a_problem")}</h2>
					<p>{t("docs.fix_text")}</p>
					<ul>
						{COMMON_FIXES.map((fix) => (
							<li key={fix.id}>
								<Link to={`/docs/troubleshooting#${fix.id}`}>
									<strong>{t(fix.q)}</strong>
									<Icon name="arrow" size={18} />
								</Link>
							</li>
						))}
					</ul>
					<Link className="btn" to="/docs/troubleshooting">
						{t("docs.all_fixes")}
					</Link>
				</section>
			</div>

			<section className="docs-dev" aria-labelledby="developers">
				<div>
					<h2 id="developers">{t("docs.dev_title")}</h2>
					<p>{t("docs.dev_text")}</p>
					<Link className="btn primary" to="/developers">
						<Icon name="terminal" size={18} />
						{t("docs.dev_all")}
					</Link>
				</div>
				{DEVELOPERS.map((d) => (
					<div key={d.title}>
						<h3>{t(d.title)}</h3>
						<ul>
							{d.links.map(([to, label]) => (
								<li key={to}>
									<Link to={to}>{t(label)}</Link>
								</li>
							))}
						</ul>
					</div>
				))}
			</section>

			<div className="docs-more">
				{MORE.map((s) => (
					<section key={s.id} aria-labelledby={s.id}>
						<h2 id={s.id}>
							{t(s.title)}
							<Anchor id={s.id} />
						</h2>
						<ul>
							{s.items.map((g) => (
								<li key={g.to}>
									<Link to={g.to}>
										<strong>{t(g.title)}</strong>
										<span>{t(g.text)}</span>
									</Link>
								</li>
							))}
						</ul>
					</section>
				))}
			</div>

			<section className="docs-ideas" aria-labelledby="ideas">
				<h2 id="ideas">
					{t("docs.ideas")}
					<Anchor id="ideas" />
				</h2>
				<div>
					{of("ideas").map((g, i) => (
						<Link key={g.to} to={g.to}>
							<img src={`/home/${PICTURES[i]}-900.webp`} width="900" height="506" loading="lazy" decoding="async" alt="" />
							<span>
								<strong>{t(g.title)}</strong>
								<span>{t(g.text)}</span>
							</span>
						</Link>
					))}
				</div>
				<p id="compare" className="docs-compare">
					{t("docs.compare")}
					{COMPARE.map((c) => (
						<Link key={c.to} to={c.to}>
							{c.title}
						</Link>
					))}
				</p>
			</section>
			<AskUs />
		</main>
	);
}
