import { and, desc, eq, getTableColumns } from "drizzle-orm";
import { CATEGORIES, categoryName, getExtension, listCards, listReleases } from "../extensions/catalog";
import { DISCOVERY_PATHS } from "../../app/content/discover";
import { RIVAL_PICTURES } from "../../app/content/rounds";
import type { Dependency } from "../../app/dependencies";
import { LANGS, type Lang, localPath } from "../../app/i18n";
import { db, packs, shares, users } from "../db";
import { fileList } from "../profiles/packs";
import { faqMarkdown } from "../search";
import { KINDS } from "../shares/shares";
import { env } from "../env";
import { developerLlms, developerMarkdown, developerPages } from "./developers";
import guideText from "./guide.md?raw";

export const guide = () => guideText.replaceAll("ORIGIN", env.publicUrl);

const needs = (deps: Dependency[]) =>
	deps.map((x) => (x.kind === "extension" ? `the ${x.slug} extension (${env.publicUrl}/extensions/${x.slug})` : `${x.name} (${x.url})`)).join(", ");

const listPacks = () =>
	db
		.select({
			slug: packs.slug,
			title: packs.title,
			summary: packs.summary,
			tags: packs.tags,
			downloads: packs.downloads,
			updatedAt: packs.updatedAt,
			createdAt: packs.createdAt,
		})
		.from(packs)
		.where(eq(packs.blocked, false))
		.orderBy(desc(packs.downloads))
		.limit(5000);

const listShared = () =>
	db
		.select({ kind: shares.kind, slug: shares.slug, updatedAt: shares.updatedAt })
		.from(shares)
		.where(and(eq(shares.blocked, false), eq(shares.approved, true)))
		.orderBy(desc(shares.downloads))
		.limit(5000);

export const text = (body: string, type = "text/plain") => new Response(body, { headers: { "content-type": `${type}; charset=utf-8`, "cache-control": "public, max-age=3600" } });

const STATIC = [
	"/",
	"/extensions",
	"/profiles",
	"/themes",
	"/widgets",
	"/download",
	"/docs",
	"/docs/faq",
	"/docs/troubleshooting",
	"/docs/connect",
	"/docs/android",
	"/docs/iphone-ipad",
	"/docs/cast",
	"/docs/browser",
	"/docs/discord",
	"/docs/api-requests",
	"/docs/webhooks",
	"/docs/custom-html",
	"/docs/themes",
	"/docs/profiles",
	"/docs/widgets",
	"/docs/mcp",
	"/docs/server",
	"/docs/server/link-pc",
	"/docs/server/hosting",
	"/docs/server/reference",
	"/publishing",
	"/terms",
	"/privacy",
	...DISCOVERY_PATHS,
];

export async function sitemap() {
	const [{ items }, shared, community] = await Promise.all([listCards({ size: 5000, sort: "updated" }), listPacks(), listShared()]);
	/* The site's own pages exist in every language. What the community wrote is in English, so its other addresses are left to the links between them. */
	const each = (loc: string) => (Object.keys(LANGS) as Lang[]).map((to) => url(localPath(loc, to))).join("");
	const url = (loc: string, lastmod?: Date | null) => `<url><loc>${env.publicUrl}${loc}</loc>${lastmod ? `<lastmod>${lastmod.toISOString().slice(0, 10)}</lastmod>` : ""}</url>`;
	const body = [
		...STATIC.map(each),
		...CATEGORIES.map((c) => each(`/extensions?category=${c.id}`)),
		...["/developers", ...developerPages.map((page) => page.path)].map((path) => url(path)),
		...items.map((e) => url(`/extensions/${e.slug}`, e.releasedAt ?? e.publishedAt)),
		...shared.map((p) => url(`/profiles/${p.slug}`, p.updatedAt ?? p.createdAt)),
		...community.map((s) => url(`${KINDS[s.kind].path}/${s.slug}`, s.updatedAt)),
	].join("");
	return text(`<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">${body}</urlset>`, "application/xml");
}

const AI_ROBOTS = [
	"OAI-SearchBot",
	"ChatGPT-User",
	"GPTBot",
	"Claude-SearchBot",
	"Claude-User",
	"ClaudeBot",
	"PerplexityBot",
	"Perplexity-User",
	"Google-Extended",
	"Applebot-Extended",
	"CCBot",
];

export const robots = () =>
	text(
		[
			/* One group for everyone: a robot named in a group of its own would follow that group only and skip the rules of the others. */
			"# AI search and assistants are welcome to read and cite this site.",
			...AI_ROBOTS.map((name) => `User-agent: ${name}`),
			"User-agent: *",
			"Content-Signal: search=yes, ai-input=yes, ai-train=yes",
			"Allow: /",
			"Disallow: /admin",
			"Disallow: /auth/",
			...["", "/fr", "/es"].flatMap((lang) => ["account", "submit"].map((page) => `Disallow: ${lang}/${page}`)),
			"Disallow: /api/v1/extensions/*/download/",
			...RIVAL_PICTURES.map((path) => `Disallow: ${path}`),
			"",
			`Sitemap: ${env.publicUrl}/sitemap.xml`,
			"",
		].join("\n")
	);

export const AGENT_LINKS =
	'</.well-known/api-catalog>; rel="api-catalog", </openapi.json>; rel="service-desc"; type="application/json", </llms.txt>; rel="describedby"; type="text/plain"';

export const apiCatalog = () =>
	new Response(
		JSON.stringify({
			linkset: ["extensions", "shares"].map((name) => ({
				anchor: `${env.publicUrl}/api/v1/${name}`,
				"service-desc": [{ href: `${env.publicUrl}/openapi.json`, type: "application/json" }],
				"service-doc": [{ href: `${env.publicUrl}/llms.txt`, type: "text/plain" }],
			})),
		}),
		{
			headers: {
				"content-type": 'application/linkset+json; profile="https://www.rfc-editor.org/info/rfc9727"',
				"cache-control": "public, max-age=3600",
				"access-control-allow-origin": "*",
				link: AGENT_LINKS,
			},
		}
	);

const ABOUT = `DashHub turns an old Android phone, an iPhone, an iPad, another tablet, a second monitor or a Google Nest Hub into a touch control deck for a PC. It has keys, sliders and widgets for apps and games, volume, Spotify with lyrics, Discord, Home Assistant, Philips Hue, OBS, Twitch, and AI coding agents such as Claude Code and Codex. It is a free alternative to a Stream Deck. It is open source, runs on Windows, Linux and macOS, and stays on the local network. Without a shared Wi-Fi, a phone connects through a hotspot, or over Bluetooth on Android. Extensions add new keys, widgets and integrations. Each one is a Python plugin, installed from the DashHub editor in one click.`;

export async function llms(full: boolean, type = "text/plain") {
	const [{ items }, shared] = await Promise.all([listCards({ size: 5000, sort: "downloads" }), listPacks()]);
	const o = env.publicUrl;
	const lines = [
		"# DashHub",
		"",
		`> ${ABOUT}`,
		"",
		"Every page below also exists in French under /fr and in Spanish under /es. Listings written by the community are in English.",
		"",
		"## Pages",
		"",
		`- [How-to guide](${o}/docs/guide.md): install DashHub, install an extension, import a profile, then write, publish and share your own, in Markdown`,
		`- [Overview](${o}/): a live DashHub beside a PC that reacts to it, the screens it runs on, how to install it, and how it compares`,
		`- [Download](${o}/download): installers for Windows, Linux and macOS, plus the Android companion and the ways to connect a screen`,
		`- [Connect a device](${o}/docs/connect): every way to connect a phone, tablet, iPhone or iPad to the PC, over Wi-Fi, through a hotspot, over Bluetooth (Android only) or USB, and what to do when it fails`,
		`- [Fix a problem](${o}/docs/troubleshooting): what to do when a screen is refused, a page doesn't open, taps do nothing or a cast stops, step by step`,
		`- [Android Companion](${o}/docs/android): pair an Android phone or tablet and use it as a dedicated control screen`,
		`- [iPhone and iPad](${o}/docs/iphone-ipad): open DashHub in Safari on an iPhone or iPad with iOS 15.4 or later, with the list of compatible models`,
		`- [Cast to a display](${o}/docs/cast): show the dashboard on a Google Nest Hub or another Google Cast display`,
		`- [Open it in a browser](${o}/docs/browser): use a tablet, an Echo Show or a second monitor as a DashHub screen`,
		`- [Extensions](${o}/extensions): every extension, searchable by app or feature`,
		`- [Profiles](${o}/profiles): ready-made layouts people share, to import in DashHub`,
		`- [Themes](${o}/themes): color themes people share, with their fonts and corner styles, to import in DashHub`,
		`- [Widgets](${o}/widgets): single widgets people share as code, to paste in the DashHub editor`,
		`- [Old phone or tablet as a Stream Deck](${o}/guides/old-phone-tablet-stream-deck): turn an Android phone or tablet into a PC control deck with the free Companion app`,
		`- [DashHub Server](${o}/docs/server): run DashHub with Docker on a Raspberry Pi, a NAS or a Linux server so screens, Cast and automations stay on while every PC is off`,
		`- [Link a PC to the server](${o}/docs/server/link-pc): copy a PC's pages to a DashHub server, run its actions from the server's screens, and set the rights of each side`,
		`- [Other server setups](${o}/docs/server/hosting): bridge networking, VPS and Coolify, a Stream Deck on the server, and a systemd service without Docker`,
		`- [Server reference](${o}/docs/server/reference): environment variables, security, password reset, updates and troubleshooting`,
		`- [FAQ](${o}/docs/faq): screens that work, antivirus warnings, privacy, and what each version (Windows, Linux, macOS) can do`,
		`- [Google Nest Hub dashboard](${o}/guides/google-nest-hub-dashboard): cast DashHub to a Nest Hub from a PC, with no jailbreak or custom firmware`,
		`- [DashHub vs Stream Deck](${o}/compare/stream-deck): a free control deck on a screen you own, compared with Elgato Stream Deck and Stream Deck Mobile, and how DashHub drives a Stream Deck over USB`,
		`- [DashHub vs Macro Deck](${o}/compare/macro-deck): widgets on the PC's desktop, a Bluetooth link, Google Cast and a free phone app, compared with Macro Deck`,
		`- [DashHub vs PhoneBox](${o}/compare/phonebox): two free, open source panels for an old phone, compared on the editor, the PC's desktop, Bluetooth, screens and the store`,
		`- [Link Discord](${o}/docs/discord): create the Discord app DashHub needs, step by step`,
		`- [API requests](${o}/docs/api-requests): call any web API from the PC and show its answer in widgets, with a path, fields or JavaScript`,
		`- [Webhooks](${o}/docs/webhooks): send values, banners, page changes and sequence runs to DashHub from any program over HTTP`,
		`- [Custom HTML widgets](${o}/docs/custom-html): write a widget in HTML, CSS and JavaScript that reads DashHub values and runs actions`,
		`- [Themes guide](${o}/docs/themes): pick, make, import and share a theme, with its fonts, limits and automatic accent`,
		`- [Profiles guide](${o}/docs/profiles): export, import and share a profile, and what the app reviews on import`,
		`- [Widgets guide](${o}/docs/widgets): copy, paste and share a widget as code, and what the app checks when you paste`,
		`- [AI assistants (MCP)](${o}/docs/mcp): turn on DashHub's MCP server so an AI app on the PC can read, use and build the deck`,
		`- [Publishing guide](${o}/publishing): how to write and publish an extension (dashhub.json, git tags, review)`,
		`- [Share a profile](${o}/profiles/submit): list the profiles you exported, from a public repository`,
		`- [Developer documentation](${o}/developers/llms.txt): write an extension, the reference of the plugin API, the architecture and the pages to give to an AI, in English. Everything in one file: ${o}/developers/llms-full.txt`,
		`- [Source code](https://github.com/alexistb2904/DashHub): the app, the plugin API and its documentation`,
		`- [Extensions API](${o}/api/v1/extensions): JSON list of published extensions`,
		`- [Themes and widgets API](${o}/api/v1/shares?kind=theme): JSON list of shared themes, or widgets with kind=widget`,
		`- [API description](${o}/openapi.json): the two APIs above in OpenAPI, with their search, their pages and the detail of each item`,
		"",
		"## Extensions",
		"",
	];
	for (const e of items) {
		lines.push(`- [${e.title}](${o}/extensions/${e.slug}${full ? "" : "/readme.md"}): ${e.summary}${e.builtin ? " Included with DashHub." : ""}`);
		if (full) {
			lines.push(
				`  - Category: ${categoryName(e.category)}. ${e.version ? `Latest version ${e.version}. ` : ""}${e.likes} likes${e.builtin ? "" : `, ${e.downloads} downloads`}.`
			);
			if (e.tags.length) lines.push(`  - Tags: ${e.tags.join(", ")}`);
		}
	}
	lines.push("", "## Profiles", "");
	for (const p of shared) {
		lines.push(`- [${p.title}](${o}/profiles/${p.slug}${full ? "" : "/readme.md"}): ${p.summary}`);
		if (full) lines.push(`  - ${p.downloads} downloads.${p.tags.length ? ` Tags: ${p.tags.join(", ")}` : ""}`);
	}
	if (full) lines.push("", faqMarkdown(), guide());
	return text(lines.join("\n") + "\n", type);
}

export async function extensionMarkdown(slug: string) {
	const row = await getExtension(slug);
	if (!row || row.ext.status !== "published") return null;
	const { ext } = row;
	const rels = await listReleases(ext.id);
	const latest = rels[0];
	const out = [
		`# ${ext.title}`,
		"",
		`> ${ext.summary}`,
		"",
		`- Page: ${env.publicUrl}/extensions/${ext.slug}`,
		`- Name in DashHub: ${ext.slug}`,
		`- Category: ${categoryName(ext.category)}`,
		`- Author: ${row.author?.username ?? "DashHub (included with the app)"}`,
		`- Source: ${ext.repoUrl}`,
		...(latest ? [`- Latest version: ${latest.version}, built for DashHub ${latest.dashhub}, released ${latest.publishedAt.toISOString().slice(0, 10)}`] : []),
		`- Likes: ${row.likes}${ext.builtin ? "" : `, downloads: ${ext.downloads}`}`,
		...(ext.builtin
			? ["- Install: it ships with DashHub. Turn it on in the editor, under Extensions."]
			: [
					`- Install: open ${env.publicUrl}/extensions/${ext.slug} and press Install, or in the DashHub editor open Extensions, Get from the marketplace, and type ${ext.slug}.`,
				]),
		...(ext.dependencies.length ? [`- Needs: ${needs(ext.dependencies)}`] : []),
		`- How to install, write and publish extensions: ${env.publicUrl}/docs/guide.md`,
		"",
		ext.description || ext.summary,
		"",
		"## Make your own",
		"",
		`To write an extension, copy the template at https://github.com/alexistb2904/DashHub/tree/main/plugins/_template and follow https://github.com/alexistb2904/DashHub/blob/main/docs/extensions/first-extension.md. To publish it, put it in a public GitHub or GitLab repository with a dashhub.json, push a version tag such as v1.0.0, and submit it once at ${env.publicUrl}/submit. Every step: ${env.publicUrl}/docs/guide.md`,
		"",
	];
	if (rels.length) {
		out.push("## Versions", "");
		for (const r of rels.slice(0, 10))
			out.push(`### ${r.version} (${r.publishedAt.toISOString().slice(0, 10)}, for DashHub ${r.dashhub})`, "", r.notes || "No release notes.", "");
	}
	return text(out.join("\n"), "text/markdown");
}

export async function packMarkdown(slug: string) {
	const [row] = await db
		.select({ pack: { ...getTableColumns(packs), files: fileList }, author: users.username })
		.from(packs)
		.leftJoin(users, eq(users.id, packs.authorId))
		.where(and(eq(packs.slug, slug), eq(packs.blocked, false)));
	if (!row) return null;
	const { pack } = row;
	const o = env.publicUrl;
	const out = [
		`# ${pack.title}`,
		"",
		`> ${pack.summary}`,
		"",
		`- Page: ${o}/profiles/${pack.slug}`,
		"- Kind: a DashHub profile, a ready-made layout of pages, keys and widgets",
		`- Author: ${row.author ?? "unknown"}`,
		`- Source: ${pack.repoUrl}`,
		...(pack.version ? [`- Version: ${pack.version}`] : []),
		`- Downloads: ${pack.downloads}`,
		...(pack.tags.length ? [`- Tags: ${pack.tags.join(", ")}`] : []),
		...(pack.dependencies.length ? [`- Needs: ${needs(pack.dependencies)}`] : []),
		"- Install: download a file below, then in the DashHub editor open the Profiles panel, choose Import and pick the file. DashHub shows what it runs before it adds anything.",
		`- How to import and share profiles: ${o}/docs/guide.md`,
		"",
		"## Files",
		"",
		...pack.files.map(
			(f) =>
				`- ${f.name}: ${f.pages} ${f.pages === 1 ? "page" : "pages"}, ${f.widgets} keys and widgets. Download: ${o}/profiles/${pack.slug}/download?file=${encodeURIComponent(f.path)}${f.requires.length ? `. Uses the extensions ${f.requires.join(", ")}` : ""}`
		),
		"",
		pack.description || pack.summary,
		"",
		"## Share your own",
		"",
		`In the DashHub editor, open the Profiles panel and choose Export. Push the .json file to a public GitHub or GitLab repository, then submit the repository at ${o}/profiles/submit. It goes live right away, with no review. Every step: ${o}/docs/guide.md`,
		"",
	];
	return text(out.join("\n"), "text/markdown");
}

/** The Markdown version of a page, for AI agents that ask for it with Accept: text/markdown. Browsers never do. */
export async function markdownFor(request: Request) {
	if (request.method !== "GET" || !request.headers.get("accept")?.includes("text/markdown")) return null;
	const { pathname } = new URL(request.url);
	const [, kind, slug] = pathname.match(/^\/(extensions|profiles)\/([^/]+)\/?$/) ?? [];
	const developer = /^\/developers\/?$/.test(pathname) ? developerLlms() : developerMarkdown(pathname);
	const res =
		kind === "extensions"
			? await extensionMarkdown(slug)
			: kind === "profiles"
				? await packMarkdown(slug)
				: ["/", "/extensions", "/profiles"].includes(pathname)
					? await llms(false, "text/markdown")
					: ["/docs", "/publishing"].includes(pathname)
						? text(guide(), "text/markdown")
						: developer
							? text(developer, "text/markdown")
							: null;
	res?.headers.set("vary", "Accept");
	return res;
}
