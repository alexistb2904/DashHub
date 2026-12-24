import { Link } from "react-router";
import { env } from "../../../server/env";
import { DocPage } from "../../components/DocPage";
import { Rich } from "../../components/Rich";
import { NEST_GUIDE, NEST_QUESTIONS, NEST_STEPS } from "../../content/discover";
import { article, crumbs, faqPage, howTo, plain, seo } from "../../seo";
import discoverCss from "../../styles/discover.css?url";
import type { Route } from "./+types/nest-hub-dashboard";

const TITLE = "Google Nest Hub Dashboard for Your PC | DashHub";

export const loader = () => ({ origin: env.publicUrl });
export const links: Route.LinksFunction = () => [{ rel: "stylesheet", href: discoverCss }];

export function meta({ loaderData }: Route.MetaArgs) {
	const origin = loaderData?.origin ?? "";
	const image = `${origin}/shots/nest-hub.webp`;
	return seo({
		title: TITLE,
		description: NEST_GUIDE.description,
		origin,
		path: NEST_GUIDE.path,
		image,
		type: "article",
		jsonLd: [
			article(origin, { title: TITLE, description: NEST_GUIDE.description, path: NEST_GUIDE.path, image }),
			howTo(NEST_GUIDE.title, NEST_STEPS.map((s) => ({ name: s.name, text: plain(s.text) }))),
			faqPage(NEST_QUESTIONS.map(({ q, a }) => ({ q, a: plain(a) }))),
			crumbs(origin, [
				["DashHub", "/"],
				["Docs", "/docs"],
				["Google Nest Hub dashboard", NEST_GUIDE.path],
			]),
		],
	});
}

export default function NestHubDashboard() {
	return (
		<DocPage
			crumb="Google Nest Hub dashboard"
			title={NEST_GUIDE.title}
			lede="That Nest Hub on your desk can switch OBS scenes, show who’s talking in Discord, or put song lyrics next to your keyboard. DashHub runs on your PC and sends the dashboard over Google Cast. The Nest Hub stays as it is."
			toc={[
				["cast-setup", "Set it up on your network"],
				["nest-questions", "Before you set it up"],
				["nest-next", "See what fits your desk"],
			]}
			actions={
				<>
					<Link className="btn primary" to="/download">
						Download DashHub
					</Link>
					<a className="btn" href="/demo/hub.html">
						Try the dashboard
					</a>
				</>
			}
		>
			<figure className="doc-figure">
				<img
					src="/shots/nest-hub.webp"
					alt="DashHub layouts shown on two Nest Hub displays, with music, Discord, a front porch camera and home controls"
					width="1440"
					height="780"
					decoding="async"
				/>
				<figcaption>Example DashHub layouts for music and the home.</figcaption>
			</figure>

			<h2 id="cast-setup">Set it up on your network</h2>
			<ol>
				{NEST_STEPS.map((step) => (
					<li key={step.name}>
						<strong>{step.name}.</strong> <Rich text={step.text} />
					</li>
				))}
			</ol>

			<h2 id="nest-questions">Before you set it up</h2>
			{NEST_QUESTIONS.map(({ q, a }) => (
				<section key={q}>
					<h3>{q}</h3>
					<p>
						<Rich text={a} />
					</p>
				</section>
			))}

			<h2 id="nest-next">See what fits your desk</h2>
			<p>
				<Link to="/compare/stream-deck">Compare DashHub with Stream Deck</Link>, <Link to="/compare/macro-deck">Macro Deck</Link> or{" "}
				<Link to="/compare/phonebox">PhoneBox</Link>. See the{" "}
				<Link to="/docs/faq#which-screens">compatibility notes</Link> for other Cast displays.
			</p>
		</DocPage>
	);
}
