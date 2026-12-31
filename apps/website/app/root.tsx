import { DISCORD, REDDIT } from "./seo";
import { memo, useEffect, useRef, useState } from "react";
import { Links, Meta, Outlet, Scripts, ScrollRestoration, isRouteErrorResponse, useLocation, useNavigation, useRouteLoaderData } from "react-router";
import { getUser } from "../server/auth";
import { dashhub } from "../server/releases/dashhub";
import { env } from "../server/env";
import { inLocale } from "../server/locale";
import type { Route } from "./+types/root";
import { Icon, type IconName } from "./components/ui/Icon";
import { SiteSearch } from "./components/site/SiteSearch";
import { DocsTabs } from "./components/docs/DocsTabs";
import { useNonce } from "./nonce";
import { PRIVACY_SCRIPT, useTracking } from "./track";
import "./styles/site.css";
import "./styles/market.css";
import "./styles/store.css";
import { LANGS, type Lang, bare, lang, langOf, localPath, stringsFor, t } from "./i18n";
import { Link, NavLink } from "./link";
import { loadStrings } from "./strings";

export const middleware: Route.MiddlewareFunction[] = [({ request }, next) => inLocale(new URL(request.url).pathname, next)];
export const clientMiddleware: Route.ClientMiddlewareFunction[] = [({ request }, next) => loadStrings(new URL(request.url).pathname).then(next)];

export async function loader({ request }: Route.LoaderArgs) {
	const [user, info] = await Promise.all([getUser(request), dashhub()]);
	return {
		version: info.versions[0] ?? null,
		user: user && { id: user.id, username: user.username, avatarUrl: user.avatarUrl, role: user.role },
		origin: env.publicUrl,
		oldOrigin: env.oldPublicUrl,
		rybbit: env.rybbitHost && env.rybbitSiteId ? { host: env.rybbitHost, site: env.rybbitSiteId } : null,
	};
}

export const links: Route.LinksFunction = () => [
	{ rel: "preload", href: "/fonts/GoogleSansFlex.woff2", as: "font", type: "font/woff2", crossOrigin: "anonymous" },
	{ rel: "icon", href: "/favicon.ico", sizes: "48x48" },
	{ rel: "icon", href: "/logo.svg", type: "image/svg+xml" },
	{ rel: "apple-touch-icon", href: "/apple-touch-icon.png" },
	{ rel: "manifest", href: "/site.webmanifest" },
	{ rel: "describedby", type: "text/plain", href: "/llms.txt", title: t("common.llm_summary") },
];

export function useRoot() {
	return useRouteLoaderData<typeof loader>("root");
}

export function Layout({ children }: { children: React.ReactNode }) {
	const nonce = useNonce();
	const root = useRoot();
	const { pathname } = useLocation();
	// React wipes <html> attributes when an error page remounts the document, which drops the class the inline script set.
	useEffect(() => document.documentElement.classList.add("js"), []);
	return (
		<html lang={langOf(pathname)} suppressHydrationWarning>
			<head>
				<meta charSet="utf-8" />
				<meta name="viewport" content="width=device-width, initial-scale=1" />
				<meta name="color-scheme" content="dark" />
				<meta name="theme-color" content="#0b0708" />
				<script
					nonce={nonce}
					suppressHydrationWarning
					dangerouslySetInnerHTML={{ __html: 'document.documentElement.classList.add("js");' + (root?.rybbit ? PRIVACY_SCRIPT : "") }}
				/>
				<Meta />
				<Links />
				{root?.rybbit && <script src={`${root.rybbit.host}/api/script.js`} data-site-id={root.rybbit.site} defer nonce={nonce} />}
			</head>
			<body>
				<a className="skip" href="#main">
					{t("common.skip_to_content")}
				</a>
				<Loading />
				<Header />
				<DocsTabs pathname={pathname} />
				{children}
				<Footer />
				<PageStrings pathname={pathname} />
				<ScrollRestoration nonce={nonce} />
				<Scripts nonce={nonce} />
			</body>
		</html>
	);
}

/* The texts of the first page, for the browser to start with. It never changes after that. */
const PageStrings = memo(
	({ pathname }: { pathname: string }) => (
		<script
			id="strings"
			type="application/json"
			suppressHydrationWarning
			dangerouslySetInnerHTML={{ __html: import.meta.env.SSR ? JSON.stringify(stringsFor(pathname)).replaceAll("<", "\\u003c") : "" }}
		/>
	),
	() => true
);

const STUCK_MS = 4000;

/* Clicking a link again restarts its request, so someone who insists on a slow page never gets it. The wait counts from the first click, then the browser loads the page itself. */
function Loading() {
	const oldOrigin = useRoot()?.oldOrigin;
	const { state, location: to, formMethod } = useNavigation();
	const href = state === "loading" && (!formMethod || formMethod === "GET") ? to.pathname + to.search + to.hash : null;
	useEffect(() => {
		if (!href) return;
		// The server only redirects whole pages, so a tab left on the old domain loads one instead of staying there.
		if (location.origin === oldOrigin) return location.assign(href);
		const id = setTimeout(() => location.assign(href), STUCK_MS);
		return () => clearTimeout(id);
	}, [href, oldOrigin]);
	return state === "idle" ? null : <div className="loading-bar" aria-hidden="true" />;
}

function Header() {
	const root = useRoot();
	const user = root?.user;
	const { pathname: here, search } = useLocation();
	const pathname = bare(here);
	const q = pathname === "/search" ? (new URLSearchParams(search).get("q") ?? "") : "";
	const bar = useRef<HTMLElement>(null);
	const [open, setOpen] = useState(false);
	useEffect(() => setOpen(false), [here]);
	useEffect(() => {
		const el = bar.current!;
		const onScroll = () => el.classList.toggle("stuck", scrollY > 0);
		onScroll();
		addEventListener("scroll", onScroll, { passive: true });
		return () => removeEventListener("scroll", onScroll);
	}, []);
	return (
		<header className={open ? "top open" : "top"} ref={bar} onKeyDown={(e) => e.key === "Escape" && setOpen(false)}>
			<div className="top-in">
				<Link className="brand" to="/">
					<img src="/logo.svg" width="30" height="30" alt="" />
					<span>{t("common.dashhub")}</span>
					{root?.version && <small>v{root.version}</small>}
				</Link>
				<nav className="top-nav" id="top-nav" aria-label={t("common.site")}>
					<Menu at={pathname} icon="apps" label={t("common.store")} current={STORE.some((a) => pathname.startsWith(a.path)) || pathname === "/share"}>
						{STORE.map((a) => (
							<NavLink key={a.path} to={a.path} className="rich">
								<Icon name={a.icon} size={18} />
								<span>
									{t(a.label)}
									<small>{t(a.hint)}</small>
								</span>
							</NavLink>
						))}
					</Menu>
					<a href="/demo/editor.html">
						<Icon name="play" size={18} />
						{t("common.try_it")}
					</a>
					<Link to="/docs" aria-current={/^\/docs(\/|$)/.test(pathname) ? "page" : pathname.startsWith("/developers") ? "true" : undefined}>
						<Icon name="book" size={18} />
						{t("common.docs")}
					</Link>
					<Menu at={pathname} icon="team" label={t("common.community")} current={pathname === "/publishing"} end>
						<NavLink to="/publishing">
							<Icon name="rocket" size={18} />
							{t("common.publish_an_extension")}
						</NavLink>
						<NavLink to="/share">
							<Icon name="upload" size={18} />
							{t("common.share_a_theme_or_widget")}
						</NavLink>
						<a href={DISCORD} target="_blank" rel="noopener">
							<Icon name="discord" size={18} />
							{t("common.discord")}
						</a>
						<a href={REDDIT} target="_blank" rel="noopener">
							<Icon name="reddit" size={18} />
							{t("common.reddit")}
						</a>
						<a href="https://github.com/alexistb2904/DashHub" target="_blank" rel="noopener">
							<Icon name="github" size={18} />
							{t("common.github")}
						</a>
					</Menu>
				</nav>
				<SiteSearch id="top-q" className="top-search" placeholder="common.search" key={here + q} q={q} />
				<div className="top-account">
					{user && (user.role === "admin" || user.role === "moderator") && (
						<NavLink className="icon-link" to="/admin" aria-label={t("common.admin")}>
							<Icon name="shield" />
						</NavLink>
					)}
					{user ? (
						<NavLink className="me" to="/account" aria-label={t("common.your_account_name", user.username)}>
							{user.avatarUrl ? <img src={user.avatarUrl} width="32" height="32" alt="" referrerPolicy="no-referrer" /> : <Icon name="user" />}
						</NavLink>
					) : (
						<NavLink className="sign-in" to="/login" aria-label={t("common.sign_in")}>
							<Icon name="user" />
							<span>{t("common.sign_in")}</span>
						</NavLink>
					)}
					<NavLink className="get" to="/download" aria-label={t("common.download_dashhub")}>
						<Icon name="download" size={18} />
						<span>{t("common.download")}</span>
					</NavLink>
					<button type="button" className="top-open" aria-expanded={open} aria-controls="top-nav" aria-label={t("common.menu")} onClick={() => setOpen(!open)}>
						<Icon name={open ? "close" : "menu"} size={22} />
					</button>
				</div>
				{open && <Languages />}
			</div>
		</header>
	);
}

const STORE: { path: string; label: string; hint: string; icon: IconName }[] = [
	{ path: "/extensions", label: "common.extensions", hint: "common.new_keys_widgets_and_apps_to", icon: "puzzle" },
	{ path: "/widgets", label: "common.widgets", hint: "common.single_widgets_to_paste_on_a", icon: "apps" },
	{ path: "/themes", label: "common.themes", hint: "common.colors_fonts_and_corners", icon: "sparkle" },
	{ path: "/profiles", label: "common.profiles", hint: "common.whole_layouts_ready_to_import", icon: "dashboard" },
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

function Languages() {
	const { pathname, search } = useLocation();
	/* The developer documentation is in English only: another language leads to the guides. */
	const page = bare(pathname).replace(/^\/developers.*/, "/docs");
	/* A new language is a new page: its texts come with it. The cookie stops the home page from switching back. */
	return (
		<nav className="foot-langs" aria-label={t("common.language")}>
			<Icon name="globe" size={18} />
			{(Object.keys(LANGS) as Lang[]).map((to) => (
				<a
					key={to}
					href={localPath(page, to) + search}
					hrefLang={to}
					lang={to}
					aria-current={to === lang() ? "true" : undefined}
					onClick={() => void (document.cookie = `lang=${to}; path=/; max-age=31536000; samesite=lax`)}>
					{LANGS[to]}
				</a>
			))}
		</nav>
	);
}

function Footer() {
	return (
		<footer className="foot">
			<div className="foot-in">
				<div className="foot-brand">
					<Link className="brand" to="/">
						<img src="/logo.svg" width="28" height="28" alt="" />
						<span>{t("common.dashhub")}</span>
					</Link>
					<p>{t("common.turn_the_screen_on_your_desk")}</p>
					<div className="foot-get">
						<Link className="button primary small" to="/download">
							<Icon name="download" size={18} />
							{t("common.download")}
						</Link>
						<Link className="button small" to="/download#android-companion">
							<Icon name="phone" size={18} />
							{t("common.android_app")}
						</Link>
						<a className="button small sponsor" href="https://github.com/sponsors/alexistb2904" target="_blank" rel="noopener">
							<Icon name="heart" size={18} />
							{t("common.sponsor")}
						</a>
					</div>
				</div>
				<nav aria-label={t("common.store")}>
					<h2>{t("common.store")}</h2>
					<Link to="/extensions">{t("common.extensions")}</Link>
					<Link to="/widgets">{t("common.widgets")}</Link>
					<Link to="/themes">{t("common.themes")}</Link>
					<Link to="/profiles">{t("common.profiles")}</Link>
				</nav>
				<nav aria-label={t("common.make")}>
					<h2>{t("common.make")}</h2>
					<Link to="/publishing">{t("common.publish_an_extension")}</Link>
					<Link to="/share">{t("common.share_a_theme_or_widget")}</Link>
					<Link to="/developers">{t("common.developer_docs")}</Link>
					<a href="/demo/editor.html">{t("common.try_the_editor")}</a>
					<a href="https://github.com/alexistb2904/DashHub" target="_blank" rel="noopener">
						{t("common.source_code")}
					</a>
				</nav>
				<nav aria-label={t("common.help")}>
					<h2>{t("common.help")}</h2>
					<Link to="/docs">{t("common.docs")}</Link>
					<Link to="/docs/faq">{t("common.faq")}</Link>
					<Link to="/docs/connect">{t("common.connect_a_device")}</Link>
					<Link to="/guides/old-phone-tablet-stream-deck">{t("common.old_phone_or_tablet_setup")}</Link>
					<Link to="/guides/google-nest-hub-dashboard">{t("common.google_nest_hub_setup")}</Link>
					<Link to="/compare/stream-deck">{t("common.stream_deck_comparison")}</Link>
					<Link to="/compare/macro-deck">{t("common.macro_deck_comparison")}</Link>
					<Link to="/compare/phonebox">{t("common.phonebox_comparison")}</Link>
					<a href={DISCORD} target="_blank" rel="noopener">
						{t("common.discord_server")}
					</a>
					<a href={REDDIT} target="_blank" rel="noopener">
						{t("common.reddit_community")}
					</a>
					<a href="https://status.getdashhub.app/" target="_blank" rel="noopener">
						{t("common.service_status")}
					</a>
				</nav>
				<nav aria-label={t("common.legal")}>
					<h2>{t("common.legal")}</h2>
					<Link to="/terms">{t("common.terms_of_use")}</Link>
					<Link to="/privacy">{t("common.privacy")}</Link>
				</nav>
			</div>
			<Languages />
			<p className="fine">{t("common.unless_stated_otherwise_dashhub_isnt_affiliated")}</p>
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
			<h1>{missing ? t("common.this_page_doesnt_exist") : t("common.something_broke_on_our_side")}</h1>
			<p className="lede">{missing ? t("common.the_link_may_be_old_or") : t("common.try_again_in_a_moment_if")}</p>
			<div className="actions">
				<Link className="button primary" to="/extensions">
					{t("common.browse_extensions")}
				</Link>
				<Link className="button" to="/">
					{t("common.back_to_the_start")}
				</Link>
			</div>
		</main>
	);
}
