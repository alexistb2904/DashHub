import { Fragment } from "react";
import { Link } from "react-router";
import { env } from "../../../server/env";
import { DocPage } from "../../components/DocPage";
import { Icon } from "../../components/Icon";
import { CHECKED, COMPARISONS, findComparison, NEST_GUIDE, PHONE_GUIDE, RIVALS, type Shot } from "../../content/discover";
import { app, article, crumbs, faqPage, seo } from "../../seo";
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
	const title = `DashHub vs ${comparison.name}: Free Alternative | DashHub`;
	const image = origin + comparison.image.src;
	return seo({
		title,
		description: comparison.description,
		origin,
		path: comparison.path,
		image,
		type: "article",
		jsonLd: [
			{
				...article(origin, { title, description: comparison.description, path: comparison.path, image }),
				about: [app({ name: "DashHub", url: `${origin}/`, os: "Windows, macOS, Linux" }), ...RIVALS.filter((r) => r.name.endsWith(comparison.name)).map(app)],
			},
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
	const others = COMPARISONS.filter(({ slug }) => slug !== comparison.slug);

	const picture = ({ src, small, alt, width = 1920, height = 1080 }: Shot, first = false) => (
		<img
			src={src}
			srcSet={`${small} 800w, ${src} ${width}w`}
			sizes="(max-width: 860px) 100vw, 760px"
			alt={alt}
			width={width}
			height={height}
			loading={first ? "eager" : "lazy"}
			fetchPriority={first ? "high" : undefined}
			decoding="async"
		/>
	);

	return (
		<DocPage
			crumb={`DashHub vs ${comparison.name}`}
			title={comparison.title}
			lede={comparison.intro}
			toc={[
				["why", "Why DashHub"],
				["side-by-side", "Side by side"],
				...(comparison.looks ? [["looks", comparison.looks.title] as [string, string]] : []),
				["uses", "What you can do with it"],
				["move-over", `Coming from ${comparison.name}`],
				["questions", "Questions"],
				["sources", "Sources"],
			]}
			actions={
				<>
					<Link className="btn primary" to="/download">
						Download DashHub
					</Link>
					<a className="btn" href="/demo/editor.html">
						Try the web editor
					</a>
				</>
			}
		>
			<figure className="doc-figure">
				{picture(comparison.image, true)}
				<figcaption>{comparison.image.credit}</figcaption>
			</figure>
			<h2 id="why">Why DashHub</h2>
			<ul className="vs-reasons">
				{comparison.reasons.map(({ title, text }) => (
					<li key={title}>
						<h3>{title}</h3>
						<p>{text}</p>
					</li>
				))}
			</ul>

			<h2 id="side-by-side">DashHub vs {comparison.name}, side by side</h2>
			<table className="vs-table">
				<thead>
					<tr>
						<td />
						<th scope="col">DashHub</th>
						<th scope="col">{comparison.name}</th>
					</tr>
				</thead>
				<tbody>
					{comparison.rows.map(({ topic, dashhub, other }) => (
						<tr key={topic}>
							<th scope="row">{topic}</th>
							<td>
								<Icon name="check" size={18} />
								{dashhub}
							</td>
							<td className={other.mark}>{other.text}</td>
						</tr>
					))}
				</tbody>
			</table>
			<p className="vs-source">Checked in {CHECKED}.</p>
			<div className="actions">
				<Link className="btn primary" to="/download">
					Download DashHub for free
				</Link>
			</div>

			{comparison.looks && (
				<>
					<h2 id="looks">{comparison.looks.title}</h2>
					<p>{comparison.looks.text}</p>
					<div className="vs-looks">
						<figure className="doc-figure">
							{picture(comparison.looks.dashhub)}
							<figcaption>DashHub</figcaption>
						</figure>
						<figure className="doc-figure">
							{picture(comparison.looks.other)}
							<figcaption>{comparison.looks.credit}</figcaption>
						</figure>
					</div>
				</>
			)}

			<h2 id="uses">What you can do with it</h2>
			{comparison.scenes.map((scene) => (
				<section className="vs-scene" key={scene.title}>
					<h3>{scene.title}</h3>
					<p>{scene.text}</p>
					<figure className="doc-figure">
						{picture(scene.image)}
						{scene.image.credit && <figcaption>{scene.image.credit}</figcaption>}
					</figure>
				</section>
			))}

			<h2 id="move-over">Coming from {comparison.name}</h2>
			<p>You already know how it works. Only the names change.</p>
			<dl className="vs-map">
				{comparison.moveOver.map(({ from, to }) => (
					<div key={from}>
						<dt>{from}</dt>
						<dd>{to}</dd>
					</div>
				))}
			</dl>
			<p>
				Got an old phone or tablet? <Link to={PHONE_GUIDE.path}>Turn it into your deck</Link>. Got a Nest Hub? <Link to={NEST_GUIDE.path}>Cast DashHub to it</Link>.
			</p>

			<h2 id="questions">Questions</h2>
			{comparison.faq.map(({ q, a }) => (
				<section key={q}>
					<h3>{q}</h3>
					<p>{a}</p>
				</section>
			))}

			<h2 id="sources">Sources</h2>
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
			<p>
				See also{" "}
				{others.map(({ path, name }, i) => (
					<Fragment key={path}>
						{i > 0 && " and "}
						<Link to={path}>DashHub vs {name}</Link>
					</Fragment>
				))}
				, or <Link to="/#compare">all four in one table</Link>.
			</p>
		</DocPage>
	);
}
