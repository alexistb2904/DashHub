import { env } from "../../../server/env";
import { DocPage } from "../../components/docs/DocPage";
import { Rich } from "../../components/ui/Rich";
import { NEST_GUIDE, PHONE_GUIDE, PHONE_QUESTIONS, PHONE_STEPS } from "../../content/discover";
import { article, crumbs, faqPage, howTo, plain, seo } from "../../seo";
import discoverCss from "../../styles/discover.css?url";
import type { Route } from "./+types/phone-stream-deck";
import { rich, t, demoUrl } from "../../i18n";
import { Link } from "../../link";

export const loader = () => ({ origin: env.publicUrl });
export const links: Route.LinksFunction = () => [{ rel: "stylesheet", href: discoverCss }];

export function meta({ loaderData }: Route.MetaArgs) {
	const origin = loaderData?.origin ?? "";
	const image = `${origin}/home/screens.webp`;
	return seo({
		title: PHONE_GUIDE.seoTitle,
		description: PHONE_GUIDE.description,
		origin,
		path: PHONE_GUIDE.path,
		image,
		type: "article",
		jsonLd: [
			article(origin, { title: PHONE_GUIDE.seoTitle, description: PHONE_GUIDE.description, path: PHONE_GUIDE.path, image }),
			howTo(
				PHONE_GUIDE.title,
				PHONE_STEPS.map((s) => ({ name: s.name, text: plain(s.text) }))
			),
			faqPage(PHONE_QUESTIONS.map(({ q, a }) => ({ q, a: plain(a) }))),
			crumbs(origin, [
				["DashHub", "/"],
				[t("common.docs"), "/docs"],
				[t("discover.old_phone_or_tablet"), PHONE_GUIDE.path],
			]),
		],
	});
}

export default function PhoneStreamDeck() {
	return (
		<DocPage
			crumb={t("discover.old_phone_or_tablet")}
			title={PHONE_GUIDE.title}
			lede={t("discover.that_old_phone_or_tablet_in")}
			toc={[
				["need", t("discover.what_you_need")],
				["setup", t("discover.set_it_up")],
				["desk", t("discover.make_it_a_desk_screen")],
				["ideas", t("discover.what_to_put_on_it")],
				["questions", t("discover.questions")],
				["next", t("discover.compare_and_other_screens")],
			]}
			actions={
				<>
					<Link className="button primary" to="/download#android-companion">
						{t("common.download_dashhub")}
					</Link>
					<a className="button" href={demoUrl()}>
						{t("discover.try_the_dashboard")}
					</a>
				</>
			}>
			<figure className="doc-figure">
				<img
					src="/home/screens.webp"
					srcSet="/home/screens-900.webp 900w, /home/screens-1600.webp 1600w, /home/screens.webp 2400w"
					sizes="(max-width: 900px) 100vw, 750px"
					alt={t("discover.a_tablet_a_phone_and_a")}
					width="2400"
					height="1350"
					decoding="async"
				/>
				<figcaption>{t("discover.the_same_deck_on_a_phone")}</figcaption>
			</figure>

			<h2 id="need">{t("discover.what_you_need")}</h2>
			<ul>
				<li>{t("discover.a_pc_running_windows_linux_or")}</li>
				<li>{rich("discover.an_android_phone_or_tablet_running", [<Link key={0} to="/docs/android#android-23-to-44" />])}.</li>
				<li>{rich("discover.both_on_the_same_wi_fi", [<Link key={0} to="/docs/connect#direct" />])}</li>
			</ul>

			<h2 id="setup">{t("discover.set_it_up")}</h2>
			<ol>
				{PHONE_STEPS.map((step) => (
					<li key={step.name}>
						<strong>{t(step.name)}.</strong> <Rich text={step.text} />
					</li>
				))}
			</ol>
			<p>{rich("discover.the_android_companion_guide_covers_pairing", [<Link key={0} to="/docs/android" />])}</p>

			<h2 id="desk">{t("discover.make_it_a_desk_screen")}</h2>
			<p>{rich("discover.when_the_companion_app_asks_how", [<strong key={0} />])}</p>
			<p>{t("discover.the_deck_is_designed_for_a")}</p>

			<h2 id="ideas">{t("discover.what_to_put_on_it")}</h2>
			<p>{rich("discover.music_with_synced_lyrics_your_discord", [<Link key={0} to="/extensions" />])}</p>

			<h2 id="questions">{t("discover.questions")}</h2>
			{PHONE_QUESTIONS.map(({ q, a }) => (
				<section key={q}>
					<h3>{t(q)}</h3>
					<p>
						<Rich text={a} />
					</p>
				</section>
			))}

			<h2 id="next">{t("discover.compare_and_other_screens")}</h2>
			<p>
				{rich("discover.compare_with_the_others_phone", [
					<Link key={0} to="/compare/stream-deck" />,
					<Link key={1} to="/compare/macro-deck" />,
					<Link key={2} to="/compare/phonebox" />,
					<Link key={3} to={NEST_GUIDE.path} />,
					<Link key={4} to="/docs/browser" />,
				])}
			</p>
		</DocPage>
	);
}
