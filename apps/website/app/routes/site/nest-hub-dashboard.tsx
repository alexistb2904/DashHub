import { env } from "../../../server/env";
import { DocPage } from "../../components/docs/DocPage";
import { Rich } from "../../components/ui/Rich";
import { NEST_GUIDE, NEST_QUESTIONS, NEST_STEPS } from "../../content/discover";
import { article, crumbs, faqPage, howTo, plain, seo } from "../../seo";
import discoverCss from "../../styles/discover.css?url";
import type { Route } from "./+types/nest-hub-dashboard";
import { rich, t, demoUrl } from "../../i18n";
import { Link } from "../../link";

const TITLE = "discover.google_nest_hub_dashboard_for_your";

export const loader = () => ({ origin: env.publicUrl });
export const links: Route.LinksFunction = () => [{ rel: "stylesheet", href: discoverCss }];

export function meta({ loaderData }: Route.MetaArgs) {
	const origin = loaderData?.origin ?? "";
	const image = `${origin}/home/home-1600.webp`;
	return seo({
		title: TITLE,
		description: NEST_GUIDE.description,
		origin,
		path: NEST_GUIDE.path,
		image,
		type: "article",
		jsonLd: [
			article(origin, { title: TITLE, description: NEST_GUIDE.description, path: NEST_GUIDE.path, image }),
			howTo(
				NEST_GUIDE.title,
				NEST_STEPS.map((s) => ({ name: s.name, text: plain(s.text) }))
			),
			faqPage(NEST_QUESTIONS.map(({ q, a }) => ({ q, a: plain(a) }))),
			crumbs(origin, [
				["DashHub", "/"],
				[t("common.docs"), "/docs"],
				[t("discover.google_nest_hub_dashboard"), NEST_GUIDE.path],
			]),
		],
	});
}

export default function NestHubDashboard() {
	return (
		<DocPage
			crumb={t("discover.google_nest_hub_dashboard")}
			title={NEST_GUIDE.title}
			lede={t("discover.that_nest_hub_on_your_desk")}
			toc={[
				["cast-setup", t("discover.set_it_up_on_your_network")],
				["nest-questions", t("discover.before_you_set_it_up")],
				["nest-next", t("discover.see_what_fits_your_desk")],
			]}
			actions={
				<>
					<Link className="btn primary" to="/download">
						{t("common.download_dashhub")}
					</Link>
					<a className="btn" href={demoUrl()}>
						{t("discover.try_the_dashboard")}
					</a>
				</>
			}>
			<figure className="doc-figure">
				<img
					src="/home/home-1600.webp"
					srcSet="/home/home-900.webp 900w, /home/home-1600.webp 1600w"
					sizes="(max-width: 900px) 100vw, 860px"
					alt={t("discover.dashhub_layouts_shown_on_two_nest")}
					width="1600"
					height="900"
					decoding="async"
				/>
				<figcaption>{t("discover.example_dashhub_layouts_for_music_and")}</figcaption>
			</figure>

			<h2 id="cast-setup">{t("discover.set_it_up_on_your_network")}</h2>
			<ol>
				{NEST_STEPS.map((step) => (
					<li key={step.name}>
						<strong>{t(step.name)}.</strong> <Rich text={step.text} />
					</li>
				))}
			</ol>

			<h2 id="nest-questions">{t("discover.before_you_set_it_up")}</h2>
			{NEST_QUESTIONS.map(({ q, a }) => (
				<section key={q}>
					<h3>{t(q)}</h3>
					<p>
						<Rich text={a} />
					</p>
				</section>
			))}

			<h2 id="nest-next">{t("discover.see_what_fits_your_desk")}</h2>
			<p>
				{rich("discover.compare_with_the_others_nest", [
					<Link key={0} to="/compare/stream-deck" />,
					<Link key={1} to="/compare/macro-deck" />,
					<Link key={2} to="/compare/phonebox" />,
					<Link key={3} to="/docs/faq#which-screens" />,
				])}
			</p>
		</DocPage>
	);
}
