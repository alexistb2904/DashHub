import { useState } from "react";
import { Link } from "react-router";
import type { Latest } from "../../server/latest";
import { BRANDS, FIRST } from "../content/brands";
import { CHECKED, VERSUS, type Cell } from "../content/discover";
import { date } from "../seo";
import { Icon } from "./Icon";
import { LiveWidget, ThemeThumb } from "./SharePreview";
import { Stage } from "./Stage";

const RIVAL = { deck: "Stream Deck", macro: "Macro Deck", phonebox: "PhoneBox" };
type Rival = keyof typeof RIVAL;
const RIVALS = Object.keys(RIVAL) as Rival[];

/* What the mark says, for people who hear the table. A plain "No" is already in words. */
const MARK = { yes: "Yes: ", part: "In part: ", none: "" };

const SCREENS = [
	["Android phone or tablet", "With the DashHub app, Android 5 or later"],
	["iPad or iPhone", "In Safari, nothing to install"],
	["Any browser", "A laptop, a second monitor, a Raspberry Pi"],
	["Google Nest Hub", "Cast to it from your PC"],
	["Elgato Stream Deck", "Over USB, keys and dials"],
];

const KIND = { extension: "Extension", theme: "Theme", widget: "Widget", profile: "Profile" };

const DESK_SET = "/home/desk-800.webp 800w, /home/desk-1000.webp 1000w, /home/desk-1200.webp 1200w, /home/desk-1600.webp 1600w, /home/desk.webp 2400w";

function Arrow() {
	return (
		<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
			<path d="M16.17 11 10.8 5.64l1.42-1.42L20 12l-7.78 7.78-1.42-1.42L16.17 13H4v-2h12.17Z" fill="currentColor" />
		</svg>
	);
}

function Setup() {
	return (
		<section className="setup" id="setup" aria-labelledby="setup-title">
			<h2 id="setup-title">Three steps to get going.</h2>
			<ol className="steps">
				<li>
					<h3>Install it on your PC.</h3>
					<p>On Windows or Linux, or on a Mac with fewer integrations. No admin rights needed.</p>
				</li>
				<li>
					<h3>Open it on a screen.</h3>
					<p>Install the Android app, open its address in a browser on your network, or cast it to a Nest Hub.</p>
				</li>
				<li>
					<h3>Make it yours.</h3>
					<p>Setup finds the apps on your PC and builds your first pages. You can change anything later.</p>
				</li>
			</ol>
			<div className="where">
				<h3>Use a screen you already have.</h3>
				<ul>
					{SCREENS.map(([name, how]) => (
						<li key={name}>
							<strong>{name}</strong>
							<span>{how}</span>
						</li>
					))}
				</ul>
				<p className="fine">
					Step by step: <Link to="/guides/old-phone-tablet-stream-deck">old phone or tablet</Link>, <Link to="/docs/browser">iPad or browser</Link>,{" "}
					<Link to="/guides/google-nest-hub-dashboard">Google Nest Hub</Link>.
				</p>
			</div>
		</section>
	);
}

function Network() {
	return (
		<section className="network" aria-labelledby="network-title">
			<svg
				viewBox="0 0 520 260"
				role="img"
				aria-label="Your PC, phone, tablet and Nest Hub talk to each other inside your home network. The internet is outside, reached only by the extensions that need it.">
				<rect className="net-home" x="2" y="2" width="360" height="256" rx="28" />
				<path className="net-wire" d="M122 124h64M186 56h68M186 130h58M186 200h58M186 56v144" />
				<path className="net-out" d="M362 130h74" />
				<g className="net-pc">
					<rect x="34" y="94" width="88" height="58" rx="8" />
					<path d="M78 152v18M58 172h40" />
				</g>
				<rect className="net-screen" x="254" y="32" width="26" height="48" rx="6" />
				<rect className="net-screen" x="244" y="108" width="60" height="44" rx="6" />
				<rect className="net-screen" x="244" y="182" width="56" height="36" rx="8" />
				<path className="net-screen" d="M258 222h28" />
				<circle className="net-web" cx="472" cy="130" r="34" />
				<path className="net-web" d="M438 130h68M472 96c-22 20-22 48 0 68M472 96c22 20 22 48 0 68" />
				<text x="34" y="200">
					Your PC
				</text>
				<text x="26" y="36">
					Your network
				</text>
				<text x="472" y="190" textAnchor="middle">
					Internet
				</text>
			</svg>
			<div>
				<h2 id="network-title">It stays on your network.</h2>
				<p>
					DashHub runs on your PC, with no account and no cloud. You choose which screens can connect. Data leaves the PC only when an extension needs it, such
					as your city for the weather.
				</p>
			</div>
		</section>
	);
}

function Editor() {
	return (
		<section className="editor" aria-labelledby="editor-title">
			<div className="editor-copy">
				<h2 id="editor-title">You design every page.</h2>
				<p>
					Drag widgets and keys where you want them, without writing code. Make a set of pages for games, work or streaming, and the screen switches when you
					change apps.
				</p>
				<a className="button" href="/demo/editor.html">
					Try the editor
					<Arrow />
				</a>
				<p className="fine">It works best on a computer, and nothing you do there leaves your browser.</p>
			</div>
			<a className="editor-shot" href="/demo/editor.html" tabIndex={-1} aria-hidden="true">
				<img
					src="/home/editor.webp"
					srcSet="/home/editor-800.webp 800w, /home/editor-1000.webp 1000w, /home/editor-1200.webp 1200w, /home/editor.webp 2400w"
					sizes="(max-width: 1000px) 104vw, 67vw"
					width="2400"
					height="1350"
					loading="lazy"
					decoding="async"
					alt=""
				/>
			</a>
		</section>
	);
}

function Apps({ list }: { list: typeof BRANDS }) {
	return (
		<ul>
			{list.map((b) => {
				const app = (
					<>
						<span
							className={`home-icon${b.dark ? " dark" : ""}${b.wide ? " wide" : ""}`}
							style={b.color ? ({ "--brand": b.color } as React.CSSProperties) : undefined}>
							{b.image ? (
								<img src={`/home/apps/${b.icon}.webp`} alt="" width="72" height="72" loading="lazy" decoding="async" />
							) : (
								<svg aria-hidden="true">
									<use href={`/home/apps.svg#${b.icon}`} />
								</svg>
							)}
						</span>
						{b.name}
					</>
				);
				return <li key={b.icon}>{b.slug ? <Link to={`/extensions/${b.slug}`}>{app}</Link> : <span className="app">{app}</span>}</li>;
			})}
		</ul>
	);
}

function Extensions() {
	return (
		<section className="apps" id="extensions" aria-labelledby="apps-title">
			<div className="apps-head">
				<h2 id="apps-title">Works with the apps you already run.</h2>
				<Link className="text-link" to="/extensions">
					See every extension
					<Arrow />
				</Link>
			</div>
			<div className="launcher">
				<Apps list={BRANDS.slice(0, FIRST)} />
				<details>
					<summary>
						<span className="closed">Show all {BRANDS.length}</span>
						<span className="opened">Show fewer</span>
						<Icon name="chevron" size={20} />
					</summary>
					<Apps list={BRANDS.slice(FIRST)} />
				</details>
			</div>
		</section>
	);
}

function Look({ item }: { item: Latest }) {
	const [broken, setBroken] = useState(false);
	const { kind, path, image, logo, preview } = item;
	if (kind === "theme" && preview) return <ThemeThumb p={preview} />;
	if (kind === "widget" && preview) return <LiveWidget p={preview} slug={path.split("/").pop()} still image={image ?? undefined} />;
	const picture = kind === "extension" ? (logo ?? image) : image;
	if (picture && !broken)
		return (
			<img
				className={picture === logo ? "logo" : undefined}
				src={picture}
				onError={() => setBroken(true)}
				/* It may have failed before the page came alive. */
				ref={(img) => void (img?.complete && !img.naturalWidth && img.decode().catch(() => setBroken(true)))}
				width={picture === logo ? 96 : 640}
				height={picture === logo ? 96 : 360}
				alt=""
				loading="lazy"
				decoding="async"
				referrerPolicy="no-referrer"
			/>
		);
	return <Icon name={kind === "extension" ? "apps" : "folder"} size={36} />;
}

function Contributions({ latest }: { latest: Latest[] }) {
	return (
		<section className="latest" aria-labelledby="latest-title">
			<div className="latest-head">
				<h2 id="latest-title">Latest contributions.</h2>
				<p>Made and shared by people who use DashHub. Add one from the store, or publish yours.</p>
			</div>
			<ul>
				{latest.map((item) => (
					<li key={item.path}>
						<Link to={item.path}>
							<span className="look">
								<Look item={item} />
							</span>
							<span className="what">
								<small>{KIND[item.kind]}</small>
								<strong>{item.title}</strong>
								<small>{[item.author, date(item.at)].filter(Boolean).join(", ")}</small>
							</span>
						</Link>
					</li>
				))}
			</ul>
			<div className="actions">
				<Link className="button" to="/extensions">
					Browse the store
				</Link>
				<Link className="text-link" to="/publishing">
					Publish yours
					<Arrow />
				</Link>
			</div>
		</section>
	);
}

function Mark({ cell }: { cell: Cell }) {
	return (
		<td className={cell.mark}>
			<svg viewBox="0 0 20 20" width="20" height="20" aria-hidden="true">
				{cell.mark === "yes" ? <path d="m4 10.5 4 4 8-9" /> : cell.mark === "part" ? <path d="M4 10c2-3 4-3 6 0s4 3 6 0" /> : <path d="M6 10h8" />}
			</svg>
			{MARK[cell.mark] && <span className="sr">{MARK[cell.mark]}</span>}
			{cell.text}
		</td>
	);
}

function Versus() {
	const [other, setOther] = useState<Rival>("deck");
	return (
		<section className="versus" id="compare" aria-labelledby="versus-title">
			<div className="versus-head">
				<h2 id="versus-title">The whole deck, for free.</h2>
				<p>The only one of the four that does all of this for free.</p>
			</div>
			<div className="switch" role="group" aria-label="Compare DashHub with">
				{RIVALS.map((id) => (
					<button type="button" key={id} aria-pressed={other === id} onClick={() => setOther(id)}>
						{RIVAL[id]}
					</button>
				))}
			</div>
			<table data-other={other}>
				<caption className="sr">What DashHub, Stream Deck, Macro Deck and PhoneBox can do</caption>
				<thead>
					<tr>
						<td />
						<th scope="col">DashHub</th>
						{RIVALS.map((id) => (
							<th scope="col" key={id}>
								{RIVAL[id]}
							</th>
						))}
					</tr>
				</thead>
				<tbody>
					{VERSUS.map((row) => (
						<tr key={row.topic}>
							<th scope="row">{row.topic}</th>
							<Mark cell={row.dashhub} />
							{RIVALS.map((id) => (
								<Mark cell={row[id]} key={id} />
							))}
						</tr>
					))}
				</tbody>
				<tfoot>
					<tr>
						<td />
						<td>
							<Link className="button primary" to="/download">
								<Icon name="download" size={20} />
								<span>
									Download<span> DashHub</span>
								</span>
							</Link>
						</td>
						<td />
						<td />
						<td />
					</tr>
				</tfoot>
			</table>
			<p className="fine">
				Checked in {CHECKED} on each project’s own pages. Read the full comparison with{" "}
				<Link to="/compare/stream-deck">Stream Deck</Link>, <Link to="/compare/macro-deck">Macro Deck</Link> or <Link to="/compare/phonebox">PhoneBox</Link>, with
				sources.
			</p>
			<div className="drive" id="stream-deck">
				<div className="keypad" aria-hidden="true">
					{[
						"cover",
						"cover",
						"mic",
						"headphones",
						"volume",
						"cover",
						"cover",
						"play",
						"music",
						"lightbulb",
						"broadcast",
						"robot",
						"computer",
						"folder",
						"sliders",
					].map((name, i) =>
						name === "cover" ? (
							<i key={i} className="cover" style={{ backgroundPosition: `${(i % 5) * 100}% ${i > 4 ? 100 : 0}%` }} />
						) : (
							<i key={i}>
								<Icon name={name as "mic"} size={24} />
							</i>
						)
					)}
				</div>
				<div>
					<h3>Already own a Stream Deck? DashHub can drive it.</h3>
					<p>Plug it in over USB and DashHub replaces the Elgato app. Its keys run the same actions as your screens, and most widgets work on it too.</p>
					<Link className="text-link" to="/compare/stream-deck">
						How it compares
						<Arrow />
					</Link>
				</div>
			</div>
		</section>
	);
}

function Film() {
	const [film, setFilm] = useState(false);
	return (
		<section className="desk" aria-labelledby="desk-title">
			<figure>
				{film ? (
					<video
						ref={(video) => video?.focus()}
						controls
						autoPlay
						playsInline
						poster="/home/film.webp"
						width="1280"
						height="720"
						aria-label="DashHub film, 30 seconds, with music and a voice-over">
						<source src="/home/film.mp4" type="video/mp4" />
						<track kind="captions" src="/home/film.vtt" srcLang="en" label="English" />
					</video>
				) : (
					<img
						src="/home/desk.webp"
						srcSet={DESK_SET}
						sizes="(max-width: 1000px) 100vw, 61vw"
						width="2400"
						height="1350"
						loading="lazy"
						decoding="async"
						alt="A desk at night: a game on the PC monitor, and DashHub on a Nest Hub, a phone and a tablet around the keyboard, with music and the audio mixer."
					/>
				)}
				<figcaption className="fine">Music on screen: Josh Woodward, CC BY 4.0. Game: Chickenhare and the Treasure of Spiking Beard, CC0.</figcaption>
			</figure>
			<div className="desk-copy">
				<h2 id="desk-title">Your game stays on the monitor. Everything else moves to the screens around it.</h2>
				<button type="button" className="button" onClick={() => setFilm(true)} hidden={film}>
					<Icon name="play" size={20} />
					Watch the 30-second film
				</button>
			</div>
		</section>
	);
}

export function LandingBody({ latest }: { latest: Latest[] }) {
	return (
		<main id="main" className="home">
			<Stage>
				<div className="hero-copy">
					<h1 id="hero-title">
						Turn an old phone or tablet into <span>a control deck for your PC.</span>
					</h1>
					<p className="lede">Skip songs, mute Discord and switch OBS scenes with one tap, without leaving your game.</p>
					<div className="actions">
						<Link className="button primary" to="/download">
							<Icon name="download" size={20} />
							Download DashHub
						</Link>
						<a className="button to-editor" href="/demo/editor.html">
							Try the editor
							<Arrow />
						</a>
					</div>
					<p className="free">Free and open source, no account.</p>
					<p className="fine">Works with Android, iPad, Google Nest Hub or any browser. Your PC can run Windows, Linux or macOS.</p>
				</div>
			</Stage>
			<Setup />
			<Film />
			<Editor />
			<Extensions />
			{latest.length > 0 && <Contributions latest={latest} />}
			<Network />
			<Versus />
			<section className="close" aria-labelledby="close-title">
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
