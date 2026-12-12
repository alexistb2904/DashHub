import { Link } from "react-router";
import { env } from "../../../server/env";
import { DocPage } from "../../components/DocPage";
import { CHECKED, COMPARISONS, findComparison, NEST_GUIDE } from "../../content/discover";
import { article, crumbs, faqPage, seo } from "../../seo";
import discoverCss from "../../styles/discover.css?url";
import type { Route } from "./+types/comparison";

export function loader({ params }: Route.LoaderArgs) {
	const comparison = findComparison(params.product);
	if (!comparison) throw new Response("Comparison not found", { status: 404 });
	return { origin: env.publicUrl, comparison };
}

export const links: Route.LinksFunction = () => [{ rel: "stylesheet", href: discoverCss }];

export function meta({ loaderData }: Route.MetaArgs) {
	if (!loaderData) return [{ title: "Comparison not found | DashHub" }, { name: "robots", content: "noindex, follow" }];
	const { origin, comparison } = loaderData;
	const title = `${comparison.name} Alternative | DashHub`;
	const image = origin + comparison.image.src;
	return seo({
		title,
		description: comparison.description,
		origin,
		path: comparison.path,
		image,
		type: "article",
		jsonLd: [
			article(origin, { title, description: comparison.description, path: comparison.path, image }),
			faqPage(comparison.faq.map(({ q, a }) => ({ q, a }))),
			crumbs(origin, [
				["DashHub", "/"],
				["Docs", "/docs"],
				[`DashHub vs ${comparison.name}`, comparison.path],
			]),
		],
	});
}

export default function ComparisonPage({ loaderData }: Route.ComponentProps) {
	const { comparison } = loaderData;
	const other = COMPARISONS.find(({ slug }) => slug !== comparison.slug);

	return (
		<DocPage
			crumb={`DashHub vs ${comparison.name}`}
			title={comparison.title}
			lede={comparison.intro}
			toc={[
				["short", "The short version"],
				["scenes", "On your desk"],
				["on-the-desk", "Side by side"],
				["move-over", `Moving over from ${comparison.name}`],
				["questions", "Questions"],
				["sources", "Sources"],
			]}
			actions={
				<>
					<a className="btn primary" href="/demo/editor.html">
						Try the web editor
					</a>
					<Link className="btn" to="/download">
						Download DashHub
					</Link>
				</>
			}
		>
			<h2 id="short">The short version</h2>
			<p>{comparison.answer}</p>
			<dl className="vs-fit">
				<div>
					<dt>DashHub fits if</dt>
					<dd>{comparison.fits.dashhub}</dd>
				</div>
				<div>
					<dt>{comparison.name} fits if</dt>
					<dd>{comparison.fits.other}</dd>
				</div>
			</dl>

			<h2 id="scenes">On your desk</h2>
			{comparison.scenes.map((scene) => (
				<section className="vs-scene" key={scene.title}>
					<h3>{scene.title}</h3>
					<p>{scene.text}</p>
					<figure className="doc-figure">
						<img src={scene.image.src} alt={scene.image.alt} width="1920" height="1080" loading="lazy" decoding="async" />
						<figcaption>{scene.image.caption}</figcaption>
					</figure>
				</section>
			))}

			<h2 id="on-the-desk">Side by side</h2>
			{comparison.rows.map(({ topic, dashhub, other: competitor }) => (
				<section className="vs-row" key={topic}>
					<h3>{topic}</h3>
					<dl>
						<div>
							<dt>DashHub</dt>
							<dd>{dashhub}</dd>
						</div>
						<div>
							<dt>{comparison.name}</dt>
							<dd>{competitor}</dd>
						</div>
					</dl>
				</section>
			))}

			<h2 id="move-over">Moving over from {comparison.name}</h2>
			<p>You can rebuild a layout in the editor in a few minutes. These are the pieces you already know, under their DashHub names.</p>
			<dl className="vs-map">
				{comparison.moveOver.map(({ from, to }) => (
					<div key={from}>
						<dt>{from}</dt>
						<dd>{to}</dd>
					</div>
				))}
			</dl>
			<p>
				Got an old phone or tablet? <Link to="/guides/old-phone-tablet-stream-deck">Turn it into your deck</Link>. Already have a Nest Hub?{" "}
				<Link to={NEST_GUIDE.path}>See how to cast DashHub to it</Link>.
			</p>

			<h2 id="questions">Questions</h2>
			{comparison.faq.map(({ q, a }) => (
				<section key={q}>
					<h3>{q}</h3>
					<p>{a}</p>
				</section>
			))}

			<h2 id="sources">Sources</h2>
			<p>
				Details about {comparison.name} were checked in {CHECKED} against its own pages:
			</p>
			<ul>
				{comparison.sources.map(({ href, label }) => (
					<li key={href}>
						<a href={href}>{label}</a>
					</li>
				))}
			</ul>
			<p className="vs-source">
				Prices and features change. If something is out of date, <a href="https://github.com/alexistb2904/DashHub/issues">open an issue</a> and we will fix it.
			</p>
			{other && (
				<p>
					Also comparing options? <Link to={other.path}>DashHub vs {other.name}</Link>.
				</p>
			)}
		</DocPage>
	);
}
