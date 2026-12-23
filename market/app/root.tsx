import { DISCORD, REDDIT } from "./seo";
import { useEffect, useRef } from "react";
import { Form, Link, Links, Meta, NavLink, Outlet, Scripts, ScrollRestoration, isRouteErrorResponse, useLocation, useRouteLoaderData } from "react-router";
import { getUser } from "../server/auth";
import { dashhub } from "../server/dashhub";
import { env } from "../server/env";
import type { Route } from "./+types/root";
import { Icon, type IconName } from "./components/Icon";
import { useNonce } from "./nonce";
import { PRIVACY_SCRIPT, useTracking } from "./track";
import "./styles/site.css";
import "./styles/market.css";
import "./styles/store.css";

export async function loader({ request }: Route.LoaderArgs) {
	const [user, info] = await Promise.all([getUser(request), dashhub()]);
	return {
		version: info.versions[0] ?? null,
		user: user && { id: user.id, username: user.username, avatarUrl: user.avatarUrl, role: user.role },
		origin: env.publicUrl,
		rybbit: env.rybbitHost && env.rybbitSiteId ? { host: env.rybbitHost, site: env.rybbitSiteId } : null,
	};
}

export const links: Route.LinksFunction = () => [
	{ rel: "preload", href: "/fonts/GoogleSansFlex.woff2", as: "font", type: "font/woff2", crossOrigin: "anonymous" },
	{ rel: "icon", href: "/favicon.ico", sizes: "48x48" },
	{ rel: "icon", href: "/logo.svg", type: "image/svg+xml" },
	{ rel: "apple-touch-icon", href: "/apple-touch-icon.png" },
	{ rel: "manifest", href: "/site.webmanifest" },
	{ rel: "alternate", type: "text/plain", href: "/llms.txt", title: "LLM summary" },
];

export function useRoot() {
	return useRouteLoaderData<typeof loader>("root");
}

export function Layout({ children }: { children: React.ReactNode }) {
	const nonce = useNonce();
	const root = useRoot();
	// React wipes <html> attributes when an error page remounts the document, which drops the class the inline script set.
	useEffect(() => document.documentElement.classList.add("js"), []);
	return (
		<html lang="en" suppressHydrationWarning>
			<head>
				<meta charSet="utf-8" />
				<meta name="viewport" content="width=device-width, initial-scale=1" />
				<meta name="color-scheme" content="dark" />
				<meta name="theme-color" content="#0b0708" />
				<script nonce={nonce} suppressHydrationWarning dangerouslySetInnerHTML={{ __html: 'document.documentElement.classList.add("js");' + (root?.rybbit ? PRIVACY_SCRIPT : "") }} />
				<Meta />
				<Links />
				{root?.rybbit && <script src={`${root.rybbit.host}/api/script.js`} data-site-id={root.rybbit.site} defer nonce={nonce} />}
			</head>
			<body>
				<a className="skip" href="#main">
					Skip to content
				</a>
				<Header />
				{children}
				<Footer />
				<ScrollRestoration nonce={nonce} />
				<Scripts nonce={nonce} />
			</body>
		</html>
	);
}

function Header() {
	const root = useRoot();
	const user = root?.user;
	const { pathname, search } = useLocation();
	const area = SEARCH.find((a) => pathname.startsWith(a.path)) ?? SEARCH[0];
	const q = pathname === area.path ? (new URLSearchParams(search).get("q") ?? "") : "";
	const bar = useRef<HTMLElement>(null);
	useEffect(() => {
		const el = bar.current!;
		// Stuck once the bar has scrolled as far as its sticky offset lets it, which on phones is after the rows above the links.
		const onScroll = () => el.classList.toggle("stuck", scrollY > 0 && el.getBoundingClientRect().top <= parseFloat(getComputedStyle(el).top));
		onScroll();
		addEventListener("scroll", onScroll, { passive: true });
		return () => removeEventListener("scroll", onScroll);
	}, []);
	return (
		<header className="top" ref={bar}>
			<div className="top-in">
				<Link className="brand" to="/">
					<img src="/logo.svg" width="30" height="30" alt="" />
					<span>DashHub</span>
					{root?.version && <small>v{root.version}</small>}
				</Link>
				<nav className="top-nav" aria-label="Site">
					<Menu at={pathname} icon="apps" label="Store" current={SEARCH.some((a) => pathname.startsWith(a.path)) || pathname === "/share"}>
						{SEARCH.map((a) => (
							<NavLink key={a.path} to={a.path} className="rich">
								<Icon name={a.icon} size={18} />
								<span>
									{a.label}
									<small>{a.hint}</small>
								</span>
							</NavLink>
						))}
					</Menu>
					<a href="/demo/editor.html">
						<Icon name="play" size={18} />
						Try it
					</a>
					<NavLink to="/docs">
						<Icon name="book" size={18} />
						Docs
					</NavLink>
					<Menu at={pathname} icon="team" label="Community" current={pathname === "/publishing"} end>
						<NavLink to="/publishing">
							<Icon name="rocket" size={18} />
							Publish an extension
						</NavLink>
						<NavLink to="/share">
							<Icon name="upload" size={18} />
							Share a theme or widget
						</NavLink>
						<a href={DISCORD}>
							<Icon name="discord" size={18} />
							Discord
						</a>
						<a href={REDDIT}>
							<Icon name="reddit" size={18} />
							Reddit
						</a>
						<a href="https://github.com/alexistb2904/DashHub">
							<Icon name="github" size={18} />
							GitHub
						</a>
					</Menu>
				</nav>
				<Form method="get" action={area.path} role="search" className="top-search" key={area.path + q}>
					<Icon name="search" size={18} />
					<label className="sr" htmlFor="top-q">
						Search {area.label.toLowerCase()}
					</label>
					<input id="top-q" type="search" name="q" defaultValue={q} placeholder={`Search ${area.label.toLowerCase()}`} autoComplete="off" />
				</Form>
				<div className="top-account">
					{user && (user.role === "admin" || user.role === "moderator") && (
						<NavLink className="icon-link" to="/admin" aria-label="Admin">
							<Icon name="shield" />
						</NavLink>
					)}
					{user ? (
						<NavLink className="me" to="/account" aria-label={`Your account, ${user.username}`}>
							{user.avatarUrl ? <img src={user.avatarUrl} width="32" height="32" alt="" referrerPolicy="no-referrer" /> : <Icon name="user" />}
						</NavLink>
					) : (
						<NavLink className="sign-in" to="/login">
							Sign in
						</NavLink>
					)}
					<NavLink className="get" to="/download" aria-label="Download DashHub">
						<Icon name="download" size={18} />
						<span>Download</span>
					</NavLink>
				</div>
			</div>
		</header>
	);
}

const SEARCH: { path: string; label: string; hint: string; icon: IconName }[] = [
	{ path: "/extensions", label: "Extensions", hint: "New keys, widgets and apps to control", icon: "puzzle" },
	{ path: "/profiles", label: "Profiles", hint: "Whole layouts ready to import", icon: "dashboard" },
	{ path: "/themes", label: "Themes", hint: "Colors, fonts and corners", icon: "sparkle" },
	{ path: "/widgets", label: "Widgets", hint: "Single widgets to paste on a page", icon: "apps" },
];

function Menu({ at, icon, label, current, end, children }: { at: string; icon: IconName; label: string; current: boolean; end?: boolean; children: React.ReactNode }) {
	const menu = useRef<HTMLDetailsElement>(null);
	useEffect(() => {
		const close = (e: Event) => {
			if (e.type === "keydown" ? (e as KeyboardEvent).key === "Escape" : !menu.current?.contains(e.target as Node)) menu.current?.removeAttribute("open");
		};
		document.addEventListener("pointerdown", close);
		document.addEventListener("keydown", close);
		return () => {
			document.removeEventListener("pointerdown", close);
			document.removeEventListener("keydown", close);
		};
	}, []);
	useEffect(() => menu.current?.removeAttribute("open"), [at]);
	return (
		<details className={`top-menu${end ? " end" : ""}`} ref={menu}>
			<summary aria-current={current ? "page" : undefined}>
				<Icon name={icon} size={18} />
				{label}
				<Icon name="chevron" size={16} />
			</summary>
			<div className="top-menu-list">{children}</div>
		</details>
	);
}

function Footer() {
	return (
		<footer className="foot">
			<div className="foot-in">
				<div className="foot-brand">
					<Link className="brand" to="/">
						<img src="/logo.svg" width="28" height="28" alt="" />
						<span>DashHub</span>
					</Link>
					<p>Turn the screen on your desk into a control deck for your PC. Free and open source.</p>
					<div className="foot-get">
						<Link className="button primary small" to="/download">
							<Icon name="download" size={18} />
							Download
						</Link>
						<Link className="button small" to="/download#android-companion">
							<Icon name="phone" size={18} />
							Android app
						</Link>
						<a className="button small sponsor" href="https://github.com/sponsors/alexistb2904">
							<Icon name="heart" size={18} />
							Sponsor
						</a>
					</div>
				</div>
				<nav aria-label="Store">
					<h2>Store</h2>
					<Link to="/extensions">Extensions</Link>
					<Link to="/profiles">Profiles</Link>
					<Link to="/themes">Themes</Link>
					<Link to="/widgets">Widgets</Link>
				</nav>
				<nav aria-label="Make">
					<h2>Make</h2>
					<Link to="/publishing">Publish an extension</Link>
					<Link to="/share">Share a theme or widget</Link>
					<a href="/demo/editor.html">Try the editor</a>
					<a href="https://github.com/alexistb2904/DashHub">Source code</a>
				</nav>
				<nav aria-label="Help">
					<h2>Help</h2>
					<Link to="/docs">Docs</Link>
					<Link to="/docs/faq">FAQ</Link>
					<Link to="/guides/old-phone-tablet-stream-deck">Old phone or tablet setup</Link>
					<Link to="/guides/google-nest-hub-dashboard">Google Nest Hub setup</Link>
					<Link to="/compare/stream-deck">Stream Deck comparison</Link>
					<Link to="/compare/macro-deck">Macro Deck comparison</Link>
					<Link to="/compare/phonebox">PhoneBox comparison</Link>
					<a href={DISCORD}>Discord server</a>
					<a href={REDDIT}>Reddit community</a>
				</nav>
				<nav aria-label="Legal">
					<h2>Legal</h2>
					<Link to="/terms">Terms of use</Link>
					<Link to="/privacy">Privacy</Link>
				</nav>
			</div>
			<p className="fine">
				Unless stated otherwise, DashHub isn't affiliated with any brand shown on this site or in its extensions. Brand names and logos belong to their owners.
			</p>
		</footer>
	);
}

function useReveal() {
	const { pathname, search } = useLocation();
	useEffect(() => {
		const io = new IntersectionObserver(
			(entries) =>
				entries.forEach((e) => {
					if (!e.isIntersecting) return;
					e.target.classList.add("in");
					io.unobserve(e.target);
				}),
			{ rootMargin: "0px 0px -8% 0px" }
		);
		document.querySelectorAll(".reveal:not(.in)").forEach((el) => io.observe(el));
		return () => io.disconnect();
	}, [pathname, search]);
}

export default function App() {
	useTracking();
	useReveal();
	return <Outlet />;
}

export function ErrorBoundary({ error }: Route.ErrorBoundaryProps) {
	const missing = isRouteErrorResponse(error) && error.status === 404;
	if (!missing) console.error(error);
	return (
		<main id="main" className="page narrow notice">
			<h1>{missing ? "This page doesn't exist." : "Something broke on our side."}</h1>
			<p className="lede">{missing ? "The link may be old, or the extension was removed." : "Try again in a moment. If it keeps happening, open an issue on GitHub."}</p>
			<div className="actions">
				<Link className="button primary" to="/extensions">
					Browse extensions
				</Link>
				<Link className="button" to="/">
					Back to the start
				</Link>
			</div>
		</main>
	);
}
