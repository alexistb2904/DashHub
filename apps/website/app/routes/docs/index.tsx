import { env } from "../../../server/env";
import { Anchor } from "../../components/ui/Anchor";
import { AskUs } from "../../components/site/AskUs";
import { Icon } from "../../components/ui/Icon";
import { SiteSearch } from "../../components/site/SiteSearch";
import { COMPARE, type Card, GUIDES, type Group } from "../../content/guides";
import { article, crumbs, itemList, seo } from "../../seo";
import type { Route } from "./+types/index";
import { t } from "../../i18n";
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

const SECTIONS: { id: string; title: string; text: string; items: Card[] }[] = [
	{ id: "apps", title: "docs.connect_your_apps", text: "docs.bring_in_discord_any_web_api", items: of("apps") },
	{ id: "build", title: "docs.build_your_own", text: "docs.write_a_widget_in_html_make", items: of("build") },
	{ id: "compare", title: "docs.compare", text: "docs.how_it_differs", items: COMPARE },
];

const POPULAR = [
	["/docs/faq#which-screens", "docs.popular_screens"],
	["/docs/iphone-ipad", "docs.popular_ipad"],
	["/docs/faq#refused", "docs.popular_refused"],
	["/docs/faq#virus", "docs.popular_antivirus"],
	["/docs/faq#data", "docs.popular_privacy"],
];

const PICTURES = ["phone", "home"];

export default function Docs() {
	const [lead, ...setup] = of("start");
	return (
		<main id="main" className="page docs-index">
			<header className="docs-hero">
				<h1>{t("docs.how_can_we_help")}</h1>
				<SiteSearch id="docs-q" className="search" placeholder="docs.search_example" />
				<nav className="chips" aria-label={t("docs.popular")}>
					{POPULAR.map(([to, label]) => (
						<Link key={to} className="chip" to={to}>
							{t(label)}
						</Link>
					))}
				</nav>
			</header>

			<section className="docs-start" aria-labelledby="start">
				<h2 id="start">
					{t("docs.start_here")}
					<Anchor id="start" />
				</h2>
				<div className="docs-start-grid">
					<Link to={lead.to} className="docs-feature main">
						<span className="docs-glyph">
							<Icon name={lead.icon} size={28} />
						</span>
						<strong>{t(lead.title)}</strong>
						<span>{t(lead.text)}</span>
						<ul className="docs-facts">
							<li>{t("docs.connect_which")}</li>
							<li>{t("docs.connect_how")}</li>
							<li>{t("docs.connect_back")}</li>
						</ul>
						<span className="docs-go">
							{t("docs.connect_go")} <Icon name="arrow" size={18} />
						</span>
					</Link>
					{setup.map((g) => (
						<Link key={g.to} to={g.to} className="docs-feature">
							<span className="docs-glyph">
								<Icon name={g.icon} size={24} />
							</span>
							<span className="docs-feature-text">
								<strong>{t(g.title)}</strong>
								<span>{t(g.text)}</span>
							</span>
							<Icon name="arrow" size={20} />
						</Link>
					))}
				</div>
			</section>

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
			</section>

			{SECTIONS.map((s) => (
				<section key={s.id} className="docs-section" aria-labelledby={s.id}>
					<div className="docs-section-head">
						<h2 id={s.id}>
							{t(s.title)}
							<Anchor id={s.id} />
						</h2>
						<p>{t(s.text)}</p>
					</div>
					<ul className="docs-rows">
						{s.items.map((g) => (
							<li key={g.to}>
								<Link to={g.to}>
									<Icon name={g.icon} size={22} />
									<span>
										<strong>{t(g.title)}</strong>
										<span>{t(g.text)}</span>
									</span>
									<Icon name="arrow" size={18} />
								</Link>
							</li>
						))}
					</ul>
				</section>
			))}
			<AskUs />
		</main>
	);
}
