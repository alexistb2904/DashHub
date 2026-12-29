import { env } from "../../../server/env";
import { Icon } from "../../components/ui/Icon";
import { Answer, Proof } from "../../components/compare/Proof";
import { Rich } from "../../components/ui/Rich";
import { CHECKED, COMPARISONS, findComparison, NEST_GUIDE, PHONE_GUIDE, RIVALS } from "../../content/discover";
import { OTHERS, type Rival, type RoundId } from "../../content/rounds";
import { app, article, crumbs, faqPage, plain, seo } from "../../seo";
import versusCss from "../../styles/versus.css?url";
import type { Route } from "./+types/comparison";
import { demoUrl, rich, t } from "../../i18n";
import { Link } from "../../link";

export function loader({ params }: Route.LoaderArgs) {
	const comparison = findComparison(params.product);
	if (!comparison) throw new Response("Comparison not found", { status: 404 });
	return { origin: env.publicUrl, comparison };
}

export const links: Route.LinksFunction = () => [{ rel: "stylesheet", href: versusCss }];

export function meta({ loaderData }: Route.MetaArgs) {
	if (!loaderData) return [{ title: t("discover.comparison_not_found_dashhub") }, { name: "robots", content: "noindex, follow" }];
	const { origin, comparison } = loaderData;
	const title = t("discover.dashhub_vs_free_alternative_dashhub", comparison.name);
	const image = origin + comparison.image;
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
			faqPage(comparison.faq.map(({ q, a }) => ({ q, a: plain(a) }))),
			crumbs(origin, [
				["DashHub", "/"],
				[t("common.docs"), "/docs"],
				[`DashHub vs ${comparison.name}`, comparison.path],
			]),
		],
	});
}

const Download = () => (
	<Link className="button primary" to="/download">
		<Icon name="download" size={20} />
		{t("common.download_dashhub")}
	</Link>
);

function Round({ round, rival }: { round: RoundId; rival: Rival }) {
	return (
		<section className="duel" aria-labelledby={round}>
			<div className="duel-words">
				<h2 id={round}>{t(`versus.round_${round}`)}</h2>
				<p>{t(`versus.round_${round}_text`)}</p>
			</div>
			<div className="duel-stage">
				<Proof round={round} rival={rival} />
			</div>
			<div className="duel-foot">
				<Answer round={round} rival={rival} />
				{round === "editor" && (
					<a className="button" href="/demo/editor.html">
						{t("discover.try_the_web_editor")}
					</a>
				)}
				{round === "store" && (
					<Link className="button" to="/extensions">
						{t("discover.visit_the_store")}
					</Link>
				)}
			</div>
		</section>
	);
}

export default function ComparisonPage({ loaderData }: Route.ComponentProps) {
	const { comparison } = loaderData;
	const { name, rival } = comparison;
	const [first, ...rounds] = OTHERS[rival].rounds;
	const others = COMPARISONS.filter(({ slug }) => slug !== comparison.slug);

	return (
		<main id="main" className="vs" key={rival}>
			<section className="duel vs-hero" aria-labelledby="vs-title">
				<div className="duel-words">
					<h1 id="vs-title">{t(comparison.title)}</h1>
					<p className="lede">{t(comparison.intro)}</p>
					<div className="actions">
						<Download />
						<a className="button" href={demoUrl()}>
							{t("discover.try_the_demo")}
						</a>
					</div>
				</div>
				<div className="duel-stage">
					<Proof round={first} rival={rival} hero />
				</div>
				<div className="duel-foot">
					<Answer round={first} rival={rival} />
				</div>
			</section>

			{rounds.map((round) => (
				<Round key={round} round={round} rival={rival} />
			))}

			{comparison.well.length > 0 && (
				<section className="vs-well" aria-labelledby="well">
					<h2 id="well">{t("discover.where_it_shines", name)}</h2>
					<ul>
						{comparison.well.map(({ title, text, but }) => (
							<li key={title}>
								<h3>{t(title)}</h3>
								<p>{t(text)}</p>
								<p className="but">{t(but)}</p>
							</li>
						))}
					</ul>
				</section>
			)}

			<section className="vs-uses" aria-labelledby="uses">
				<h2 id="uses">{t("discover.what_you_can_do_with_it")}</h2>
				<ul>
					{comparison.scenes.map(({ title, text, image }) => (
						<li key={title}>
							<img
								src={image.src}
								srcSet={`${image.small} 800w, ${image.src} 1920w`}
								sizes="(max-width: 700px) 100vw, (max-width: 999px) 46vw, 430px"
								width="1920"
								height="1080"
								loading="lazy"
								decoding="async"
								alt={t(image.alt)}
							/>
							<h3>{t(title)}</h3>
							<p>{t(text)}</p>
							{image.credit && <p className="fine">{t(image.credit)}</p>}
						</li>
					))}
				</ul>
			</section>

			<section className="vs-lines" aria-labelledby="side-by-side">
				<h2 id="side-by-side">{t("discover.dashhub_vs_side_by_side", name)}</h2>
				<details className="versus-all">
					<summary className="button">{t("discover.show_the_table", comparison.rows.length)}</summary>
					<table>
						<thead>
							<tr>
								<td />
								<th scope="col">{t("common.dashhub")}</th>
								<th scope="col">{name}</th>
							</tr>
						</thead>
						<tbody>
							{comparison.rows.map(({ topic, dashhub, other }) => (
								<tr key={topic}>
									<th scope="row">{t(topic)}</th>
									<td className="yes">{t(dashhub)}</td>
									<td className={other.mark}>{t(other.text)}</td>
								</tr>
							))}
						</tbody>
					</table>
				</details>
			</section>

			<section className="vs-move" aria-labelledby="move-over">
				<div>
					<h2 id="move-over">{t("discover.coming_from", name)}</h2>
					<p>{t("discover.you_already_know_how_it_works")}</p>
				</div>
				<dl>
					{comparison.moveOver.map(({ from, to }) => (
						<div key={from}>
							<dt>{t(from)}</dt>
							<dd>{t(to)}</dd>
						</div>
					))}
				</dl>
			</section>

			<section className="vs-faq" aria-labelledby="questions">
				<h2 id="questions">{t("discover.questions_about", name)}</h2>
				<div>
					{comparison.faq.map(({ q, a }) => (
						<section key={q}>
							<h3>{t(q)}</h3>
							<p>
								<Rich text={a} />
							</p>
						</section>
					))}
				</div>
			</section>

			<section className="vs-close" aria-labelledby="close">
				<h2 id="close">{t("discover.try_it_tonight")}</h2>
				<div className="actions">
					<Download />
					<a className="button" href={demoUrl()}>
						{t("discover.try_the_demo")}
					</a>
				</div>
				<p>{rich("discover.got_an_old_phone_or_tablet", [<Link key={0} to={PHONE_GUIDE.path} />, <Link key={1} to={NEST_GUIDE.path} />])}.</p>
			</section>

			<footer className="vs-sources fine">
				<details>
					<summary>{t("discover.checked_see_sources", t(CHECKED))}</summary>
					<ul>
						{comparison.sources.map(({ href, label }) => (
							<li key={href}>
								<a href={href} rel="nofollow noopener">
									{t(label)}
								</a>
							</li>
						))}
					</ul>
				</details>
				<p>{t(`versus.credit_${rival}`)}</p>
				<p>{rich("discover.prices_and_features_change_if_something", [<a key={0} href="https://github.com/alexistb2904/DashHub/issues" />])}</p>
				<p>
					{rich(
						"discover.see_also_the_others",
						[...others.map(({ path }) => <Link key={path} to={path} />), <Link key="all" to="/#compare" />],
						...others.map(({ name }) => name)
					)}
				</p>
			</footer>
		</main>
	);
}
