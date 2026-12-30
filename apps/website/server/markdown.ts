import { Marked } from "marked";
import sanitize from "sanitize-html";
import { env } from "./env.ts";

const escape = (s: string) => s.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);

/** Hosts that may serve images on the site. Anything else is shown as a plain link. */
export const IMAGE_HOSTS = [
	"i.imgur.com",
	"raw.githubusercontent.com",
	"user-images.githubusercontent.com",
	"github.com",
	"gitlab.com",
	"cdn.discordapp.com",
	"media.discordapp.net",
];

export function imageAllowed(src: string) {
	try {
		const url = new URL(src);
		if (url.protocol !== "https:" || !IMAGE_HOSTS.includes(url.hostname)) return false;
		if (url.hostname === "github.com") return /^\/(user-attachments\/|[^/]+\/[^/]+\/(raw|blob)\/)/.test(url.pathname);
		if (url.hostname === "gitlab.com") return /\/-\/(raw|blob)\//.test(url.pathname);
		return true;
	} catch {
		return false;
	}
}

/** A picture the site keeps itself. The whole path is checked: "/svg/../logout" would open another page as the visitor. */
export const localPicture = (src: string) => src.startsWith(`${env.publicUrl}/`) && /^\/(svg\/[0-9a-f-]{36}\.svg|img\/[0-9a-f-]{36}\.webp)$/.test(src.slice(env.publicUrl.length));

const shows = (src: string) => imageAllowed(src) || localPicture(src);

export const rawImage = (src: string) => src.replace(/^(https:\/\/github\.com\/[^/]+\/[^/]+)\/blob\//, "$1/raw/").replace(/\/-\/blob\//, "/-/raw/");

const marked: Marked = new Marked({
	gfm: true,
	renderer: {
		html: ({ text }) => escape(text),
		heading: ({ tokens, depth }): string => {
			const level = Math.min(Math.max(depth + 1, 2), 4);
			return `<h${level}>${marked.Parser.parseInline(tokens)}</h${level}>`;
		},
	},
});

export function renderMarkdown(source: string) {
	const html = marked.parse(source, { async: false });
	return sanitize(html, {
		allowedTags: [
			"h2",
			"h3",
			"h4",
			"p",
			"br",
			"hr",
			"ul",
			"ol",
			"li",
			"blockquote",
			"pre",
			"code",
			"em",
			"strong",
			"del",
			"a",
			"img",
			"table",
			"thead",
			"tbody",
			"tr",
			"th",
			"td",
			"input",
		],
		allowedAttributes: {
			a: ["href", "title", "rel", "target"],
			img: ["src", "alt", "title", "loading", "referrerpolicy", "decoding"],
			input: ["type", "checked", "disabled"],
			th: ["align"],
			td: ["align"],
		},
		allowedSchemes: ["https", "http", "mailto"],
		// Only pictures that pass shows() stay, and http is the site itself on a developer's machine.
		allowedSchemesByTag: { img: ["https", "http"] },
		exclusiveFilter: (frame) => frame.tag === "input" && frame.attribs.type !== "checkbox",
		transformTags: {
			a: (tag, attribs) => ({ tagName: tag, attribs: { ...attribs, rel: "nofollow ugc noopener noreferrer", target: "_blank" } }),
			img: (tag, attribs): sanitize.Tag => {
				const src = rawImage(attribs.src ?? "");
				if (!shows(src)) return { tagName: "a", attribs: { href: src, rel: "nofollow ugc noopener noreferrer", target: "_blank" }, text: attribs.alt || src };
				return { tagName: tag, attribs: { ...attribs, src, loading: "lazy", referrerpolicy: "no-referrer", decoding: "async" } };
			},
		},
	});
}

/** The addresses of the pictures a description shows, in order. */
export function picturesIn(source: string) {
	const found = new Set<string>();
	marked.walkTokens(marked.lexer(source), (token) => {
		if (token.type === "image" && shows(rawImage(token.href))) found.add(rawImage(token.href));
	});
	return [...found];
}

export const plainText = (md: string) =>
	md
		.replace(/!\[[^\]]*\]\([^)]*\)/g, "")
		.replace(/\[([^\]]*)\]\([^)]*\)/g, "$1")
		.replace(/[#>*_`~|-]+/g, " ")
		.replace(/\s+/g, " ")
		.trim();

export function youtubeId(input: string) {
	const s = input.trim();
	if (!s) return null;
	if (/^[\w-]{11}$/.test(s)) return s;
	try {
		const url = new URL(s);
		const host = url.hostname.replace(/^(www|m)\./, "");
		if (host === "youtu.be") return url.pathname.slice(1, 12).match(/^[\w-]{11}$/)?.[0] ?? null;
		if (host === "youtube.com" || host === "youtube-nocookie.com") {
			const id = url.searchParams.get("v") ?? url.pathname.match(/\/(?:embed|shorts|live)\/([\w-]{11})/)?.[1];
			return id && /^[\w-]{11}$/.test(id) ? id : null;
		}
	} catch {}
	return null;
}
