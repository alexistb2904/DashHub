import { rich, t, demoUrl } from "../../i18n";
import { Link } from "../../link";
import { Apps } from "./Apps";
import { Features } from "./Features";
import { Icon } from "../ui/Icon";
import { Looks } from "./Looks";
import { SendLink } from "../site/SendLink";
import { Stage } from "./Stage";
import { Versus } from "../compare/Versus";

const REPO = "https://github.com/alexistb2904/DashHub";

function Arrow() {
	return (
		<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
			<path d="M16.17 11 10.8 5.64l1.42-1.42L20 12l-7.78 7.78-1.42-1.42L16.17 13H4v-2h12.17Z" fill="currentColor" />
		</svg>
	);
}

const Download = () => (
	<Link className="button primary" to="/download">
		<Icon name="download" size={20} />
		{t("common.download_dashhub")}
	</Link>
);

/* A phone gets the picture framed upright. */
function Shot({ name, alt, sizes = "(max-width: 700px) 100vw, 46vw" }: { name: string; alt: string; sizes?: string }) {
	return (
		<picture>
			<source media="(max-width: 700px)" srcSet={`/home/${name}-tall-720.webp 720w, /home/${name}-tall-1080.webp 1080w`} sizes="100vw" width="1080" height="972" />
			<img
				src={`/home/${name}-1600.webp`}
				srcSet={`/home/${name}-900.webp 900w, /home/${name}-1600.webp 1600w, /home/${name}.webp 2400w`}
				sizes={sizes}
				width="2400"
				height="1350"
				loading="lazy"
				decoding="async"
				alt={alt}
			/>
		</picture>
	);
}

export function LandingBody() {
	return (
		<main id="main" className="home">
			<Stage>
				<div className="hero-copy">
					<h1 id="hero-title">{t("home.heading")}</h1>
					<p className="lede">{t("home.lede")}</p>
				</div>
				<div className="hero-actions">
					<Download />
					<SendLink />
					<a className="button full" href={demoUrl()}>
						<Icon name="phone" size={20} />
						{t("home.full_screen")}
					</a>
					<p className="fine">{t("home.free")}</p>
					<p className="fine ios-only">{rich("home.ios", [<Link key={0} to="/docs/iphone-ipad" />])}</p>
				</div>
			</Stage>

			<section className="steps" aria-labelledby="steps-title">
				<div className="steps-head">
					<h2 id="steps-title">{t("home.steps")}</h2>
					<div className="actions">
						<Download />
						<a className="button" href={demoUrl()}>
							{t("home.demo")}
						</a>
					</div>
				</div>
				<ol>
					{[1, 2, 3].map((n) => (
						<li key={n}>
							<img
								src={`/home/step-${n}-640.webp`}
								srcSet={`/home/step-${n}-640.webp 640w, /home/step-${n}-1200.webp 1200w`}
								sizes="(max-width: 700px) 40vw, 32vw"
								width="1200"
								height="900"
								loading="lazy"
								decoding="async"
								alt=""
							/>
							<div>
								<h3>{t(`home.step_${n}`)}</h3>
								<p>{t(`home.step_${n}_text`)}</p>
							</div>
						</li>
					))}
				</ol>
			</section>

			<section className="show" aria-labelledby="screens-title">
				<div className="show-head">
					<h2 id="screens-title">{t("home.screens")}</h2>
					<p>{t("home.screens_text")}</p>
					<p className="links">
						<Link to="/guides/old-phone-tablet-stream-deck">{t("home.guide_phone")}</Link>
						<Link to="/guides/google-nest-hub-dashboard">{t("home.guide_nest")}</Link>
						<Link to="/docs/iphone-ipad">{t("home.guide_apple")}</Link>
						<Link to="/docs/browser">{t("home.guide_browser")}</Link>
					</p>
				</div>
				<Shot name="screens" alt={t("home.screens_alt")} sizes="(max-width: 700px) 100vw, (max-width: 999px) 94vw, 62vw" />
			</section>

			<Looks>
				<Link className="text-link" to="/themes">
					{t("home.looks_more")}
					<Arrow />
				</Link>
			</Looks>

			<section className="apple" aria-labelledby="apple-title">
				<h2 id="apple-title">{t("home.apple")}</h2>
				<p>{t("home.apple_text")}</p>
				<Link className="text-link" to="/docs/iphone-ipad">
					{t("home.apple_guide")}
					<Arrow />
				</Link>
			</section>

			<section className="pair">
				<article>
					<Shot name="home" alt={t("home.home_alt")} />
					<h2>{t("home.home_title")}</h2>
					<p>{t("home.home_more")}</p>
					<Link className="text-link" to="/extensions/homeassistant">
						{t("home.guide_home")}
						<Arrow />
					</Link>
				</article>
				<article>
					<Shot name="agents" alt={t("home.agents_alt")} />
					<h2>{t("home.agents_title")}</h2>
					<p>{t("home.agents_more")}</p>
					<Link className="text-link" to="/extensions/agents">
						{t("home.guide_agents")}
						<Arrow />
					</Link>
				</article>
			</section>

			<Apps>
				<div>
					<h2 id="works-title">{t("home.works_with")}</h2>
					<p>{t("home.works_with_text")}</p>
					<Link className="text-link" to="/extensions">
						{t("home.all_extensions")}
						<Arrow />
					</Link>
				</div>
			</Apps>

			<section className="show flip" aria-labelledby="editor-title">
				<div className="show-head">
					<h2 id="editor-title">{t("home.editor")}</h2>
					<p>{t("home.editor_text")}</p>
					<div className="actions">
						<Download />
						<a className="button" href="/demo/editor.html">
							{t("home.editor_open")}
						</a>
					</div>
				</div>
				<Shot name="editor" alt={t("home.editor_alt")} sizes="(max-width: 700px) 100vw, (max-width: 999px) 94vw, 62vw" />
			</section>

			<Versus />

			<section className="local" aria-labelledby="local-title">
				<h2 id="local-title">{t("home.local")}</h2>
				<p>{t("home.local_text")}</p>
			</section>

			<section className="close" aria-labelledby="close-title">
				<h2 id="close-title">{t("home.close")}</h2>
				<div className="actions">
					<Download />
					<a className="button" href={REPO} target="_blank" rel="noopener">
						<Icon name="github" size={20} />
						{t("home.github")}
					</a>
				</div>
				<Features />
			</section>
		</main>
	);
}
