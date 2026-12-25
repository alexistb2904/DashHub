import { Link } from "react-router";
import { env } from "../../../server/env";
import { DocPage } from "../../components/DocPage";
import { Rich } from "../../components/Rich";
import { NEST_GUIDE, PHONE_GUIDE, PHONE_QUESTIONS, PHONE_STEPS } from "../../content/discover";
import { article, crumbs, faqPage, howTo, plain, seo } from "../../seo";
import discoverCss from "../../styles/discover.css?url";
import type { Route } from "./+types/phone-stream-deck";

export const loader = () => ({ origin: env.publicUrl });
export const links: Route.LinksFunction = () => [{ rel: "stylesheet", href: discoverCss }];

export function meta({ loaderData }: Route.MetaArgs) {
	const origin = loaderData?.origin ?? "";
	const image = `${origin}/home/family.webp`;
	return seo({
		title: PHONE_GUIDE.seoTitle,
		description: PHONE_GUIDE.description,
		origin,
		path: PHONE_GUIDE.path,
		image,
		type: "article",
		jsonLd: [
			article(origin, { title: PHONE_GUIDE.seoTitle, description: PHONE_GUIDE.description, path: PHONE_GUIDE.path, image }),
			howTo(PHONE_GUIDE.title, PHONE_STEPS.map((s) => ({ name: s.name, text: plain(s.text) }))),
			faqPage(PHONE_QUESTIONS.map(({ q, a }) => ({ q, a: plain(a) }))),
			crumbs(origin, [
				["DashHub", "/"],
				["Docs", "/docs"],
				["Old phone or tablet", PHONE_GUIDE.path],
			]),
		],
	});
}

export default function PhoneStreamDeck() {
	return (
		<DocPage
			crumb="Old phone or tablet"
			title={PHONE_GUIDE.title}
			lede="That old phone or tablet in a drawer can switch OBS scenes, show who's talking in Discord or put song lyrics next to your keyboard. DashHub runs on your PC, and the free Android Companion app turns the device into a touch control deck."
			toc={[
				["need", "What you need"],
				["setup", "Set it up"],
				["desk", "Make it a desk screen"],
				["ideas", "What to put on it"],
				["questions", "Questions"],
				["next", "Compare and other screens"],
			]}
			actions={
				<>
					<Link className="button primary" to="/download#android-companion">
						Download DashHub
					</Link>
					<a className="button" href="/demo/hub.html">
						Try the dashboard
					</a>
				</>
			}>
			<figure className="doc-figure">
				<img
					src="/home/family.webp"
					srcSet="/home/family-800.webp 800w, /home/family-1200.webp 1200w, /home/family-1600.webp 1600w, /home/family.webp 2400w"
					sizes="(max-width: 900px) 100vw, 750px"
					alt="A tablet, a phone and a Google Nest Hub, each showing a DashHub page, around a laptop with the editor open."
					width="2400"
					height="1350"
					decoding="async"
				/>
				<figcaption>The same deck on a phone, a tablet and a Nest Hub.</figcaption>
			</figure>

			<h2 id="need">What you need</h2>
			<ul>
				<li>A PC running Windows, Linux or macOS (Apple silicon or Intel).</li>
				<li>
					An Android phone or tablet running Android 5 or later, or any device with a recent web browser. Android 2.3 to 4.4 uses{" "}
					<Link to="/docs/android#android-23-to-44">a small separate app</Link>.
				</li>
				<li>Both on the same Wi-Fi network.</li>
			</ul>

			<h2 id="setup">Set it up</h2>
			<ol>
				{PHONE_STEPS.map((step) => (
					<li key={step.name}>
						<strong>{step.name}.</strong> <Rich text={step.text} />
					</li>
				))}
			</ol>
			<p>
				The <Link to="/docs/android">Android Companion guide</Link> covers pairing, USB installs and troubleshooting step by step.
			</p>

			<h2 id="desk">Make it a desk screen</h2>
			<p>
				When the Companion app asks how you use the device, choose <strong>Dedicated screen</strong>. The screen then stays on while plugged in and dims to black
				when nobody touches it. From your PC you set its brightness and standby, and OLED protection moves the whole screen by a few pixels every minute so nothing burns in.
			</p>
			<p>The deck is designed for a 1024 × 600 screen and stretches to fill bigger ones. Landscape works best, so a stand or a wall mount helps.</p>

			<h2 id="ideas">What to put on it</h2>
			<p>
				Music with synced lyrics, your Discord voice channel, OBS scenes and audio levels, SteelSeries Sonar sliders, shortcuts to your apps and permission requests
				from AI coding agents. You lay out every page yourself, and the <Link to="/extensions">extensions store</Link> adds more.
			</p>

			<h2 id="questions">Questions</h2>
			{PHONE_QUESTIONS.map(({ q, a }) => (
				<section key={q}>
					<h3>{q}</h3>
					<p>
						<Rich text={a} />
					</p>
				</section>
			))}

			<h2 id="next">Compare and other screens</h2>
			<p>
				<Link to="/compare/stream-deck">Compare DashHub with Stream Deck</Link>, <Link to="/compare/macro-deck">Macro Deck</Link> or{" "}
				<Link to="/compare/phonebox">PhoneBox</Link>. Have a Nest Hub instead?{" "}
				<Link to={NEST_GUIDE.path}>Cast DashHub to it</Link>. On an iPad or another tablet, <Link to="/docs/browser">open it in the browser</Link>.
			</p>
		</DocPage>
	);
}
