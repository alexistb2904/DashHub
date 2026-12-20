import { useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import { BRANDS } from "../content/brands";
import { CHECKED } from "../content/discover";
import { Icon } from "./Icon";

const PAGES = [
	{
		id: "music",
		name: "Music",
		text: "Cover art, controls and lyrics that light up as they're sung, from Spotify or whatever plays on your PC. You can skip a track without leaving your game.",
		alt: "A Nest Hub showing the music page: the album cover, the lyrics with the current line lit, playback keys and a volume slider.",
	},
	{
		id: "discord",
		name: "Discord",
		text: "See who's in the voice channel and who's talking. Mute, deafen or leave, read the text channel and set each friend's volume.",
		alt: "A Nest Hub showing the Discord page: the members of a voice channel, the text channel, volume sliders and keys to mute, deafen and leave.",
	},
	{
		id: "mixer",
		name: "Mixer",
		text: "SteelSeries Sonar channels, the Windows volume and Discord's output become faders. Drag one, or tap its icon to mute it.",
		alt: "A Nest Hub showing the mixer page: five tall faders for Master, Game, Chat, Mic and Media beside the player and mute keys.",
	},
	{
		id: "stream",
		name: "Stream",
		text: "OBS scenes, the go-live key, dropped frames and the audio mix share one page. Twitch chat and alerts are one swipe away.",
		alt: "A Nest Hub showing the OBS page: the program preview, scene keys, stream and recording timers, audio levels and an End stream key.",
	},
	{
		id: "pc",
		name: "Your PC",
		text: "Lock it, put it to sleep, open apps and run commands. CPU, GPU, memory and the batteries of your mouse and controller stay in view.",
		alt: "A Nest Hub showing the PC page: keys to lock, sleep and turn the screen off, system load gauges, the player and battery levels.",
	},
	{
		id: "home",
		name: "Smart home",
		text: "Lights, thermostats, locks and scenes from Home Assistant sit next to your PC keys.",
		alt: "A Nest Hub showing the Home Assistant page: a camera, a light slider, two thermostats, door locks and scene keys.",
	},
];

const THEMES = [
	{ id: "red", name: "Oxblood", color: "#8e2530" },
	{ id: "amber", name: "Amber", color: "#b0781f" },
	{ id: "green", name: "Green", color: "#2f7d4f" },
	{ id: "teal", name: "Teal", color: "#1f7f86" },
	{ id: "blue", name: "Blue", color: "#2f5fb3" },
	{ id: "violet", name: "Violet", color: "#6a4bb5" },
	{ id: "light", name: "Light", color: "#e9dfdb" },
];

const DEMO = [
	{ name: "Home", page: 0 },
	{ name: "Music", page: 2 },
	{ name: "Discord", page: 1 },
	{ name: "AI agents", page: 3, approval: true },
	{ name: "Mixer", page: 4 },
	{ name: "Your PC", page: 5 },
	{ name: "Stream", page: 0, profile: "stream" },
];

const VERSUS = [
	{
		topic: "To start",
		dashhub: "Free and open source, with no account.",
		deck: "The software is free. The hardware starts around $100.",
		macro: "Free and open source. The phone apps need a one-time licence.",
	},
	{
		topic: "The screen",
		dashhub: "The Android app, any browser on your network, a Nest Hub over Google Cast, or the keys of an Elgato Stream Deck.",
		deck: "Elgato's own keys, or the Stream Deck Mobile app.",
		macro: "A browser on your network, or the Companion app over Wi-Fi or USB.",
	},
	{
		topic: "Your system",
		dashhub: "Windows, Linux and macOS on Apple silicon.",
		deck: "Windows and macOS.",
		macro: "Windows, Linux and macOS on Apple silicon.",
	},
	{
		topic: "Live on the page",
		dashhub: "Synced lyrics, your Discord voice channel, notifications, weather and system load beside your keys.",
		deck: "Keys can show live data through plugins.",
		macro: "Widgets such as a clock, weather, a music player and gauges.",
	},
	{
		topic: "Extensions",
		dashhub: "Python extensions, free, installed in one click from the store.",
		deck: "Plugins, profiles and icon packs on the Elgato Marketplace, from free to paid.",
		macro: "Plugins written with a .NET SDK, listed in its plugin store.",
	},
	{
		topic: "Strongest at",
		dashhub: "Live widgets beside your keys, on a screen you already own.",
		deck: "Physical keys you can find by touch, plus dials.",
		macro: "A native Android and iOS app over USB, and plugins in .NET.",
	},
];

const widths = (name: string) => `/home/${name}-800.webp 800w, /home/${name}-1200.webp 1200w, /home/${name}-1600.webp 1600w, /home/${name}.webp 2400w`;

function Arrow() {
	return (
		<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
			<path d="M16.17 11 10.8 5.64l1.42-1.42L20 12l-7.78 7.78-1.42-1.42L16.17 13H4v-2h12.17Z" fill="currentColor" />
		</svg>
	);
}

// The picked index, and every index picked so far: a picture is only fetched once it has been asked for.
function usePick() {
	const [at, setAt] = useState(0);
	const [seen, setSeen] = useState([0]);
	const pick = (i: number) => {
		setAt(i);
		setSeen((s) => (s.includes(i) ? s : [...s, i]));
	};
	return [at, seen, pick] as const;
}

function Pages() {
	const [at, seen, pick] = usePick();
	return (
		<section className="pages" id="pages" aria-labelledby="pages-title">
			<div className="head reveal">
				<h2 id="pages-title">One screen for everything you alt-tab to.</h2>
				<p>Each page is a grid of keys and live widgets. Pick one to see it on the screen.</p>
			</div>
			<div className="pages-stage reveal">
				<div className="picks" role="group" aria-label="Pages of the Hub">
					{PAGES.map((p, i) => (
						<button type="button" key={p.id} aria-pressed={i === at} onClick={() => pick(i)}>
							{p.name}
						</button>
					))}
				</div>
				<div className="pages-view">
					{PAGES.map(
						(p, i) =>
							seen.includes(i) && (
								<img
									key={p.id}
									className={i === at ? "on" : undefined}
									src={`/home/job-${p.id}.webp`}
									srcSet={widths(`job-${p.id}`)}
									sizes="(max-width: 1000px) 100vw, 950px"
									width="2400"
									height="1350"
									loading="lazy"
									decoding="async"
									alt={i === at ? p.alt : ""}
								/>
							)
					)}
				</div>
				<p className="pages-say" aria-live="polite">
					{PAGES[at].text}
				</p>
			</div>
		</section>
	);
}

function Themes() {
	const [at, seen, pick] = usePick();
	return (
		<div className="themes reveal">
			<div>
				<h3>Your colour, dark at night and light by day.</h3>
				<p>Pick an accent and the whole deck follows. Choose dark or light, set the hours, or let it follow the sun.</p>
				<div className="swatches" role="group" aria-label="Accent colour">
					{THEMES.map((t, i) => (
						<button
							type="button"
							key={t.id}
							aria-pressed={i === at}
							aria-label={t.name}
							title={t.name}
							style={{ "--c": t.color } as React.CSSProperties}
							onClick={() => pick(i)}
						/>
					))}
				</div>
			</div>
			<div className="themes-view">
				{THEMES.map(
					(t, i) =>
						seen.includes(i) && (
							<img
								key={t.id}
								className={i === at ? "on" : undefined}
								src={`/home/theme-${t.id}.webp`}
								width="1536"
								height="900"
								loading="lazy"
								decoding="async"
								alt={i === at ? `The Hub home page with the ${t.name.toLowerCase()} ${t.id === "light" ? "theme" : "accent"}.` : ""}
							/>
						)
				)}
			</div>
		</div>
	);
}

function Versus() {
	const [other, setOther] = useState<"deck" | "macro">("deck");
	return (
		<section className="versus" id="compare" aria-labelledby="versus-title">
			<div className="head reveal">
				<h2 id="versus-title">A control deck on a screen you already own.</h2>
				<p>Most people look at Stream Deck and Macro Deck first. Both are good, and each one fits a different desk.</p>
			</div>
			<div className="switch" role="group" aria-label="Compare DashHub with">
				<button type="button" aria-pressed={other === "deck"} onClick={() => setOther("deck")}>
					Stream Deck
				</button>
				<button type="button" aria-pressed={other === "macro"} onClick={() => setOther("macro")}>
					Macro Deck
				</button>
			</div>
			<table className="reveal" data-other={other}>
				<thead>
					<tr>
						<td />
						<th scope="col">DashHub</th>
						<th scope="col">Stream Deck</th>
						<th scope="col">Macro Deck</th>
					</tr>
				</thead>
				<tbody>
					{VERSUS.map((row) => (
						<tr key={row.topic}>
							<th scope="row">{row.topic}</th>
							<td>{row.dashhub}</td>
							<td>{row.deck}</td>
							<td>{row.macro}</td>
						</tr>
					))}
				</tbody>
			</table>
			<p className="fine reveal">
				Checked in {CHECKED}. Read the full comparison with <Link to="/compare/stream-deck">Stream Deck</Link> or <Link to="/compare/macro-deck">Macro Deck</Link>, sources
				included.
			</p>
			<div className="more reveal" id="stream-deck">
				<div>
					<h3>Already own a Stream Deck? DashHub can drive it.</h3>
					<p>
						Plug it in over USB and DashHub takes the place of the Elgato app. The keys run the same actions as your screens, and most widgets* spread over several
						keys, like the music player, a gauge or your Discord voice channel. On a Stream Deck +, each dial gets a job per page and the touch strip shows what it
						controls.
					</p>
					<p className="fine">
						* Web pages, camera pictures and a few lists only show their icon and name on the keys. DashHub and the Elgato app can't use the same Stream Deck at
						once.
					</p>
				</div>
				<div className="actions">
					<Link className="button" to="/compare/stream-deck">
						How it compares
					</Link>
				</div>
			</div>
		</section>
	);
}

function Try() {
	const [film, setFilm] = useState(false);
	const [at, setAt] = useState(0);
	const frame = useRef<HTMLIFrameElement>(null);
	const video = useRef<HTMLVideoElement>(null);

	useEffect(() => {
		const el = frame.current!;
		const screen = el.parentElement!;
		const scale = new ResizeObserver(() => el.style.setProperty("--s", String(screen.clientWidth / 1024)));
		scale.observe(screen);
		return () => scale.disconnect();
	}, []);

	const tell = (message: object) => frame.current?.contentWindow?.postMessage(message, location.origin);
	const go = (i: number) => {
		setAt(i);
		const page = DEMO[i];
		tell({ profile: page.profile ?? "general", page: page.page });
		if (page.approval) setTimeout(() => tell({ approval: true }), 700);
	};
	const show = (next: boolean) => {
		setFilm(next);
		if (!next) video.current?.pause();
	};

	return (
		<section className="try" id="try" aria-labelledby="try-title">
			<div className="head reveal">
				<h2 id="try-title">Try it right here.</h2>
				<p>This is the real Hub on made-up data. Tap a key, drag a fader, swipe the pages.</p>
			</div>
			<div className="try-stage reveal">
				<div className="try-bar">
					<div className="switch" role="group" aria-label="What to show">
						<button type="button" aria-pressed={!film} onClick={() => show(false)}>
							Live demo
						</button>
						<button type="button" aria-pressed={film} onClick={() => show(true)}>
							<Icon name="play" size={16} />
							The 30-second film
						</button>
					</div>
					<div className="jump" role="group" aria-label="Pages of the demo" hidden={film}>
						{DEMO.map((p, i) => (
							<button type="button" key={p.name} aria-pressed={i === at} onClick={() => go(i)}>
								{p.name}
							</button>
						))}
					</div>
				</div>
				<div className="bezel" hidden={film}>
					<div className="screen">
						<iframe
							ref={frame}
							src="/demo/hub.html"
							title="The DashHub Hub, running on made-up data. You can tap it."
							width="1024"
							height="600"
							loading="lazy"
							onLoad={() => tell({ profile: "general" })}
						/>
					</div>
				</div>
				<video
					ref={video}
					hidden={!film}
					controls
					preload="none"
					playsInline
					poster="/home/film.webp"
					width="1280"
					height="720"
					aria-label="DashHub film, 30 seconds, with music and a voice-over">
					<source src="/home/film.mp4" type="video/mp4" />
					<track kind="captions" src="/home/film.vtt" srcLang="en" label="English" />
				</video>
			</div>
			<p className="fine reveal">
				Want to build a page yourself? <a href="/demo/editor.html">Open the demo editor</a>. It works best on a computer, and nothing you do there leaves your browser.
			</p>
		</section>
	);
}

export function LandingBody() {
	return (
		<main id="main" className="home">
			<section className="hero" aria-labelledby="hero-title">
				<div className="hero-copy">
					<h1 id="hero-title" className="rise">
						The phone or tablet on your desk, <span>now a control deck for your PC.</span>
					</h1>
					<p className="lede rise">
						DashHub turns an Android phone, a tablet, an iPad or a Google Nest Hub into a touch panel for your music, Discord, your stream, your lights and your AI
						agents. You lay out every page yourself, and it all stays on your own network.
					</p>
					<div className="actions rise">
						<Link className="button primary" to="/download">
							<Icon name="download" size={20} />
							Download DashHub
						</Link>
						<a className="button" href="/demo/editor.html">
							Try the editor
							<Arrow />
						</a>
					</div>
					<p className="fine rise">
						Free and open source, no account. Runs on Windows, Linux and macOS. The <Link to="/download#android-companion">Android Companion</Link> app pairs over
						Wi-Fi, and an <a href="#stream-deck">Elgato Stream Deck</a> plugs in over USB.
					</p>
				</div>
				<picture className="hero-shot rise">
					<source
						media="(max-width: 700px)"
						srcSet="/home/hero-tall-720.webp 720w, /home/hero-tall-1080.webp 1080w, /home/hero-tall.webp 1440w"
						sizes="100vw"
						width="1440"
						height="1800"
					/>
					<img
						src="/home/hero.webp"
						srcSet={widths("hero")}
						sizes="(max-width: 1000px) 100vw, min(70vw, 980px)"
						width="2400"
						height="1350"
						fetchPriority="high"
						alt="An Android phone on a stand beside a keyboard, showing the time, the song that's playing with its lyrics, the weather and mic keys. A tablet behind it shows the audio mixer, a Google Nest Hub sits past the keyboard, and the DashHub editor is open on the monitor."
					/>
				</picture>
			</section>

			<Pages />

			<section className="setup" id="setup" aria-labelledby="setup-title">
				<h2 id="setup-title" className="reveal">
					Three steps to get going.
				</h2>
				<ol className="track reveal">
					<li>
						<h3>Install it on your PC.</h3>
						<p>
							There's an installer for Windows, a .deb, .rpm or AppImage for Linux, and a macOS build with fewer integrations. You don't need admin rights or an
							account.
						</p>
					</li>
					<li>
						<h3>Put it on a screen.</h3>
						<p>Install the Android app on a phone or tablet, open its address in any browser on your network, or cast it to a Nest Hub in one click.</p>
					</li>
					<li>
						<h3>Make it yours.</h3>
						<p>Setup finds the apps on your PC, connects the ones you pick and builds your first profiles. After that you change anything in the editor.</p>
					</li>
				</ol>
				<div className="details">
					<div className="reveal">
						<h3>Shows on an Android phone or tablet, an iPad, any browser, a Nest Hub or a Stream Deck.</h3>
						<ul className="screens">
							<li>
								<span>Android phones and tablets</span>
								<span>DashHub Companion, Android 5 or later</span>
							</li>
							<li>
								<span>iPad and iPhone</span>
								<span>In Safari, nothing to install</span>
							</li>
							<li>
								<span>Any browser</span>
								<span>Laptop, second monitor, Raspberry Pi</span>
							</li>
							<li>
								<span>Amazon Echo Show</span>
								<span>In Silk, may need reopening</span>
							</li>
							<li>
								<span>Google Nest Hub (1st and 2nd gen)</span>
								<span>Touch, tested every day</span>
							</li>
							<li>
								<span>Nest Hub Max, Lenovo Smart Display</span>
								<span>Reported, not tested here</span>
							</li>
							<li>
								<span>Elgato Stream Deck</span>
								<span>Over USB, keys and dials (most widgets)</span>
							</li>
							<li>
								<span>TVs and Chromecast</span>
								<span>As a display to watch</span>
							</li>
						</ul>
						<p className="fine">
							<Link to="/guides/old-phone-tablet-stream-deck">Use an old phone or tablet as a Stream Deck</Link>,{" "}
							<Link to="/docs/browser">open it on an iPad or in any browser</Link>, or{" "}
							<Link to="/guides/google-nest-hub-dashboard">set it up on a Google Nest Hub</Link>.
						</p>
					</div>
					<div className="reveal">
						<img
							src="/home/family.webp"
							srcSet={widths("family")}
							sizes="(max-width: 1000px) 100vw, 620px"
							width="2400"
							height="1350"
							loading="lazy"
							decoding="async"
							alt="A tablet, a phone and a Google Nest Hub, each showing a DashHub page, around a laptop with the editor open."
						/>
						<h3>It stays on your network.</h3>
						<p>
							DashHub runs on your PC, with no account and no cloud. By default only the PC and the screen you picked can connect. You choose which other devices may
							watch or press keys, and the editor only answers on the PC itself.
						</p>
						<p className="fine">
							Data leaves the PC only when an extension needs it, such as your city for the weather, or your own Twitch, YouTube or Spotify account once you sign in.
						</p>
					</div>
				</div>
			</section>

			<section className="duo agents" aria-labelledby="agents-title">
				<img
					className="reveal"
					src="/home/agents.webp"
					srcSet={widths("agents")}
					sizes="(max-width: 1000px) 100vw, 730px"
					width="2400"
					height="1350"
					loading="lazy"
					decoding="async"
					alt="A Nest Hub listing AI agent sessions. Claude is waiting for permission to run a command, with Allow, Deny and Allow for this session keys."
				/>
				<div className="reveal">
					<h2 id="agents-title">Answer your AI agents from across the desk.</h2>
					<p>
						Claude Code, Codex, Copilot CLI and OpenCode ask for permission on the screen. One tap allows the request, denies it, or allows it for the rest of the
						session.
					</p>
					<p>Gemini CLI and others show what they're working on, and usage meters for Claude and Codex sit beside them.</p>
					<Link className="text-link" to="/extensions/agents">
						See the AI agents extension
						<Arrow />
					</Link>
				</div>
			</section>

			<section className="editor" aria-labelledby="editor-title">
				<div className="head reveal">
					<h2 id="editor-title">You design every page.</h2>
					<p>
						Lay out the screen in the editor on your PC. Drag a widget in, resize it, point a key at a hotkey, an app or a command. The screen updates while you work,
						and you never write code.
					</p>
				</div>
				<a className="editor-shot reveal" href="/demo/editor.html" aria-label="Open the demo editor">
					<img
						src="/home/editor.webp"
						srcSet="/home/editor-1200.webp 1200w, /home/editor.webp 2400w"
						sizes="(max-width: 1320px) 100vw, 1180px"
						width="2400"
						height="1350"
						loading="lazy"
						decoding="async"
						alt="The DashHub editor: the widget library on the left, the Hub page in the middle and the settings of the selected item on the right."
					/>
					<span>
						Open the demo editor
						<Arrow />
					</span>
				</a>
				<dl className="notes reveal">
					<div>
						<dt>Profiles</dt>
						<dd>Group pages into profiles, one for games, one for work, one for the stream. The screen switches when the app in front changes.</dd>
					</div>
					<div>
						<dt>Actions</dt>
						<dd>A key can chain actions, branch on a variable and run a second list on a long press.</dd>
					</div>
					<div>
						<dt>Automations</dt>
						<dd>Automations run on their own, at a set time or when something changes on the PC.</dd>
					</div>
				</dl>
				<Themes />
			</section>

			<section className="apps" id="extensions" aria-labelledby="apps-title">
				<div className="head reveal">
					<h2 id="apps-title">Works with the apps you already run.</h2>
					<p>Turn an extension on, sign in if it asks, and its keys and widgets show up in the editor.</p>
				</div>
				<ul className="logos reveal">
					{BRANDS.map((b) => (
						<li key={b.name}>
							<Link to={`/extensions/${b.slug}`} className={b.mono ? "mono" : undefined} style={{ "--brand": b.color } as React.CSSProperties}>
								<svg viewBox="0 0 24 24" width="36" height="36" aria-hidden="true">
									<path d={b.path} fill="currentColor" />
								</svg>
								{b.name}
							</Link>
						</li>
					))}
				</ul>
				<p className="also reveal">Also Codex, Copilot CLI and OpenCode, Govee, WiZ, LIFX and Nanoleaf lights, internet radio, Windows notifications, the batteries of your mouse and controller, the weather and any web API.</p>
				<div className="more reveal">
					<div>
						<h3>There's more in the store.</h3>
						<p>
							It lists the extensions that ship with DashHub and the ones other people write, and the app installs them in one click. Writing your own takes a folder
							with a Python file, plus a widget if you want one. People also share <Link to="/profiles">profiles</Link>, <Link to="/themes">themes</Link> and{" "}
							<Link to="/widgets">single widgets</Link> you can add as they are.
						</p>
					</div>
					<div className="actions">
						<Link className="button primary" to="/extensions">
							Browse the store
						</Link>
						<Link className="button" to="/publishing">
							Write an extension
						</Link>
					</div>
				</div>
			</section>

			<Versus />

			<section className="desk" aria-labelledby="desk-title">
				<h2 id="desk-title" className="reveal">
					Your game stays on the monitor. Everything else moves to the screens around it.
				</h2>
				<figure className="reveal">
					<img
						src="/home/desk.webp"
						srcSet={widths("desk")}
						sizes="(max-width: 1320px) 100vw, 1180px"
						width="2400"
						height="1350"
						loading="lazy"
						decoding="async"
						alt="A desk at night: a game on the PC monitor, and DashHub on a Nest Hub, a phone and a tablet around the keyboard, with music and the audio mixer."
					/>
					<figcaption className="fine">Music on screen: Josh Woodward, CC BY 4.0. Game: Chickenhare and the Treasure of Spiking Beard, CC0.</figcaption>
				</figure>
			</section>

			<Try />

			<section className="close reveal" aria-labelledby="close-title">
				<h2 id="close-title">Put that screen to work.</h2>
				<div className="actions">
					<Link className="button primary" to="/download">
						<Icon name="download" size={20} />
						Download DashHub
					</Link>
					<a className="button" href="https://github.com/alexistb2904/DashHub">
						<Icon name="github" size={20} />
						Read the source on GitHub
					</a>
				</div>
			</section>
		</main>
	);
}
