import { env } from "../../../server/env";
import { DocPage } from "../../components/DocPage";
import { Icon } from "../../components/Icon";
import { CHECKED, COMPARISONS, findComparison, NEST_GUIDE, PHONE_GUIDE, RIVALS, type Shot } from "../../content/discover";
import { app, article, crumbs, faqPage, seo } from "../../seo";
import discoverCss from "../../styles/discover.css?url";
import type { Route } from "./+types/comparison";
import { rich, t } from "../../i18n";
import { Link } from "../../link";

export function loader({ params }: Route.LoaderArgs) {
	const comparison = findComparison(params.product);
	if (!comparison) throw new Response("Comparison not found", { status: 404 });
	return { origin: env.publicUrl, comparison };
}

export const links: Route.LinksFunction = () => [{ rel: "stylesheet", href: discoverCss }];

export function meta({ loaderData }: Route.MetaArgs) {
	if (!loaderData) return [{ title: t("discover.comparison_not_found_dashhub") }, { name: "robots", content: "noindex, follow" }];
	const { origin, comparison } = loaderData;
	const title = t("discover.dashhub_vs_free_alternative_dashhub", comparison.name);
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
				[t("common.docs"), "/docs"],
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
			alt={t(alt)}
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
				["why", t("discover.why_dashhub")],
				["side-by-side", t("discover.side_by_side")],
				...(comparison.looks ? [["looks", comparison.looks.title] as [string, string]] : []),
				["uses", t("discover.what_you_can_do_with_it")],
				["move-over", t("discover.coming_from", t(comparison.name))],
				["questions", t("discover.questions")],
				["sources", t("discover.sources")],
			]}
			actions={
				<>
					<Link className="btn primary" to="/download">
						{t("common.download_dashhub")}
					</Link>
					<a className="btn" href="/demo/editor.html">
						{t("discover.try_the_web_editor")}
					</a>
				</>
			}>
			<figure className="doc-figure">
				{picture(comparison.image, true)}
				<figcaption>{t(comparison.image.credit)}</figcaption>
			</figure>
			<h2 id="why">{t("discover.why_dashhub")}</h2>
			<ul className="vs-reasons">
				{comparison.reasons.map(({ title, text }) => (
					<li key={title}>
						<h3>{t(title)}</h3>
						<p>{t(text)}</p>
					</li>
				))}
			</ul>

			<h2 id="side-by-side">{t("discover.dashhub_vs_side_by_side", comparison.name)}</h2>
			<table className="vs-table">
				<thead>
					<tr>
						<td />
						<th scope="col">{t("common.dashhub")}</th>
						<th scope="col">{comparison.name}</th>
					</tr>
				</thead>
				<tbody>
					{comparison.rows.map(({ topic, dashhub, other }) => (
						<tr key={topic}>
							<th scope="row">{t(topic)}</th>
							<td>
								<Icon name="check" size={18} />
								{t(dashhub)}
							</td>
							<td className={other.mark}>{t(other.text)}</td>
						</tr>
					))}
				</tbody>
			</table>
			<p className="vs-source">{t("discover.checked_in", t(CHECKED))}.</p>
			<div className="actions">
				<Link className="btn primary" to="/download">
					{t("discover.download_dashhub_for_free")}
				</Link>
			</div>

			{comparison.looks && (
				<>
					<h2 id="looks">{t(comparison.looks.title)}</h2>
					<p>{t(comparison.looks.text)}</p>
					<div className="vs-looks">
						<figure className="doc-figure">
							{picture(comparison.looks.dashhub)}
							<figcaption>{t("common.dashhub")}</figcaption>
						</figure>
						<figure className="doc-figure">
							{picture(comparison.looks.other)}
							<figcaption>{t(comparison.looks.credit)}</figcaption>
						</figure>
					</div>
				</>
			)}

			<h2 id="uses">{t("discover.what_you_can_do_with_it")}</h2>
			{comparison.scenes.map((scene) => (
				<section className="vs-scene" key={scene.title}>
					<h3>{t(scene.title)}</h3>
					<p>{t(scene.text)}</p>
					<figure className="doc-figure">
						{picture(scene.image)}
						{scene.image.credit && <figcaption>{t(scene.image.credit)}</figcaption>}
					</figure>
				</section>
			))}

			<h2 id="move-over">{t("discover.coming_from", comparison.name)}</h2>
			<p>{t("discover.you_already_know_how_it_works")}</p>
			<dl className="vs-map">
				{comparison.moveOver.map(({ from, to }) => (
					<div key={from}>
						<dt>{t(from)}</dt>
						<dd>{t(to)}</dd>
					</div>
				))}
			</dl>
			<p>{rich("discover.got_an_old_phone_or_tablet", [<Link key={0} to={PHONE_GUIDE.path} />, <Link key={1} to={NEST_GUIDE.path} />])}.</p>

			<h2 id="questions">{t("discover.questions")}</h2>
			{comparison.faq.map(({ q, a }) => (
				<section key={q}>
					<h3>{t(q)}</h3>
					<p>{t(a)}</p>
				</section>
			))}

			<h2 id="sources">{t("discover.sources")}</h2>
			<ul>
				{comparison.sources.map(({ href, label }) => (
					<li key={href}>
						<a href={href}>{t(label)}</a>
					</li>
				))}
			</ul>
			<p className="vs-source">{rich("discover.prices_and_features_change_if_something", [<a key={0} href="https://github.com/alexistb2904/DashHub/issues" />])}</p>
			<p>
				{rich(
					"discover.see_also_the_others",
					[...others.map(({ path }) => <Link key={path} to={path} />), <Link key="all" to="/#compare" />],
					...others.map(({ name }) => name)
				)}
			</p>
		</DocPage>
	);
}
