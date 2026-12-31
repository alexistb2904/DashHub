// Discord messages in the Components V2 layout. Pure functions, so they can be tested without a database.

import { SVG, shareImages } from "../../app/cover.ts";

export const COMPONENTS_V2 = 1 << 15;
export const MAX_TEXT = 4000;
const MAX_COMPONENTS = 40;
const ACCENT = 0x86393f;

type Component = Record<string, unknown> & { type: number };
type Box = Component & { components: Component[] };
export type Link = { label: string; url: string };
export type Message = { components: Component[]; links: Link[] };

const text = (content: string): Component => ({ type: 10, content });
const separator = (divider = true, spacing: 1 | 2 = 1): Component => ({ type: 14, divider, spacing });
// Discord won't show SVG files, and only fetches https pictures.
const shown = (url: string | null | undefined): url is string => !!url && url.startsWith("https://") && !SVG.test(url);
const md = (s: string) => s.replace(/([\\*_~`|>[\]#-])/g, "\\$1");

function header(kicker: string, title: string, url: string, summary: string, thumb?: string | null): Component {
	const body = text(`-# ${kicker}\n## [${md(title)}](${url})\n${md(summary)}`);
	return shown(thumb) ? { type: 9, components: [body], accessory: { type: 11, media: { url: thumb }, description: title } } : body;
}

function gallery(images: string[], alt: string, youtubeId?: string | null): Component[] {
	const items = shareImages(images, youtubeId)
		.filter(shown)
		.slice(0, 4)
		.map((url) => ({ media: { url }, description: alt }));
	return items.length ? [{ type: 12, items }] : [];
}

function facts(rows: [string, string | null | undefined][]) {
	return rows
		.filter(([, v]) => v)
		.map(([k, v]) => `**${k}** ${v}`)
		.join("\n");
}

const userLink = (site: string, author: { username: string } | null) => (author ? `[${md(author.username)}](${site}/u/${author.username})` : null);
const chips = (list: string[]) => (list.length ? list.map((t) => `\`${t.replace(/`/g, "")}\``).join(" ") : null);

export function withButtons({ components, links }: Message) {
	const row: Component = { type: 1, components: links.slice(0, 5).map((l) => ({ type: 2, style: 5, label: l.label.slice(0, 80), url: l.url })) };
	const box = components.at(-1) as Box;
	return [...(components.slice(0, -1) as Box[]), { ...box, components: [...box.components, ...(links.length ? [separator(false), row] : [])] }];
}

export function withTextLinks({ components, links }: Message) {
	const box = components.at(-1) as Box;
	const line = links.map((l) => `[${l.label}](${l.url})`).join(" · ");
	return [...(components.slice(0, -1) as Box[]), { ...box, components: [...box.components, ...(links.length ? [separator(false), text(line)] : [])] }];
}

const box = (children: Component[], accent = ACCENT): Component[] => [{ type: 17, accent_color: accent, components: children }];

export type Feedback = { text: string; version: string; os: string; lang: string; details: string[] };

export const MAX_FEEDBACK = 2000;
const SYSTEMS = new Map([
	["win32", "Windows"],
	["linux", "Linux"],
	["darwin", "macOS"],
	["android", "Android"],
]);

export function parseFeedback(body: unknown): Feedback | null {
	const b = (body && typeof body === "object" ? body : {}) as Record<string, unknown>;
	const message = typeof b.text === "string" ? b.text.trim() : "";
	if (!message || message.length > MAX_FEEDBACK) return null;
	const short = (v: unknown, ok: RegExp) => (typeof v === "string" && ok.test(v) ? v : "?");
	return {
		text: message,
		version: short(b.version, /^[\w.+-]{1,20}$/),
		os: SYSTEMS.get(String(b.os)) ?? "?",
		lang: short(b.lang, /^[a-zA-Z-]{2,10}$/),
		details: DETAILS.map((key) => tame(b[key])).filter(Boolean),
	};
}

/** Every app names its version or its system. One of them can be missing: a server may not know its version, and a system may not be in the list. */
export const fromApp = (f: Feedback) => f.version !== "?" || f.os !== "?";

const DETAILS = ["system", "package", "arch", "desktop", "web"];

/** Keeps letters, digits and plain punctuation, so a detail can't turn into a link, a mention or formatting. */
const tame = (v: unknown) =>
	typeof v === "string"
		? v
				.replace(/[^a-zA-Z0-9 .,()+-]/g, " ")
				.replace(/\s+/g, " ")
				.trim()
				.slice(0, 80)
		: "";

/** What people write sits in a code block, so nothing in it renders as a link, a mention or formatting. */
const quoted = (message: string) => "```\n" + message.replace(/`{3}/g, "'''") + "\n```";

export const FEEDBACK_ROLE = "1588235313472475196";

export const feedbackMessage = (f: Feedback): Message => ({
	components: box([
		text(`<@&${FEEDBACK_ROLE}>\n### Suggestion\n` + quoted(f.text)),
		text(`-# ${f.os === "Android" ? "DashHub Companion" : "DashHub"} ${f.version} · ${f.os} · ${f.lang}` + (f.details.length ? `\n-# ${f.details.join(" · ")}` : "")),
	]),
	links: [],
});

export const feedbackReplyMessage = (site: string, id: number, message: string): Message => ({
	components: box([text(`<@&${FEEDBACK_ROLE}>\n### New message on feedback #${id}\n${quoted(message)}`)]),
	links: [{ label: "Reply in DashHub", url: `${site}/admin/feedback?id=${id}` }],
});

export type ExtensionInfo = {
	slug: string;
	title: string;
	summary: string;
	logo: string | null;
	images: string[];
	youtubeId: string | null;
	category: string;
	tags: string[];
	repoUrl: string;
	version: string | null;
	dashhub: string | null;
	author: { username: string } | null;
	requires: string[];
};

export function reviewMessage(
	site: string,
	e: Pick<ExtensionInfo, "slug" | "title" | "summary" | "images" | "youtubeId" | "repoUrl" | "author">,
	event: "submitted" | "updated" | "versions",
	versions: string[] = []
): Message {
	const url = `${site}/admin/extensions/${e.slug}`;
	const kicker = event === "submitted" ? "Extension waiting for review" : event === "versions" ? "New versions waiting for review" : "Extension updated while waiting for review";
	return {
		components: box([
			header(kicker, e.title, url, e.summary),
			separator(),
			text(
				facts([
					["By", userLink(site, e.author) ?? "Unknown author"],
					["New tags", versions.length ? chips(versions.slice(0, 10).map((v) => v.slice(0, 80))) : null],
				])
			),
			...gallery(e.images, e.title, e.youtubeId),
		]),
		links: [
			{ label: "Open review", url },
			{ label: "Source code", url: e.repoUrl },
		],
	};
}

export function shareReviewMessage(
	site: string,
	s: { slug: string; title: string; summary: string; images: string[]; author: { username: string } | null; update: boolean; addresses: string[] }
): Message {
	const url = `${site}/admin/shares?q=${s.slug}`;
	return {
		components: box([
			header(s.update ? "HTML widget changed, waiting for review" : "HTML widget waiting for review", s.title, url, s.summary),
			separator(),
			text(
				facts([
					["By", userLink(site, s.author) ?? "Unknown author"],
					["Connects to", s.addresses.length ? chips(s.addresses.slice(0, 5).map((a) => a.slice(0, 80))) : null],
				])
			),
			...gallery(s.images, s.title),
		]),
		links: [{ label: "Open review", url }],
	};
}

export function extensionMessage(site: string, e: ExtensionInfo): Message {
	const url = `${site}/extensions/${e.slug}`;
	return {
		components: box([
			header("New extension in the store", e.title, url, e.summary, e.logo),
			separator(),
			text(
				facts([
					["By", userLink(site, e.author)],
					["Category", e.category],
					["Version", e.version && `${e.version}${e.dashhub ? ` · tested with DashHub ${e.dashhub}` : ""}`],
					["Needs", e.requires.length ? e.requires.map(md).join(", ") : null],
					["Tags", chips(e.tags)],
				])
			),
			...gallery(e.images, e.title, e.youtubeId),
			text(`-# Install it from DashHub: Editor → Extensions → Marketplace`),
		]),
		links: [
			{ label: "View in the store", url },
			{ label: "Source code", url: e.repoUrl },
		],
	};
}

export type PackInfo = {
	slug: string;
	title: string;
	summary: string;
	images: string[];
	tags: string[];
	repoUrl: string;
	author: { username: string } | null;
	files: { name: string; pages: number; widgets: number }[];
	requires: string[];
};

export function packMessage(site: string, p: PackInfo): Message {
	const url = `${site}/profiles/${p.slug}`;
	const pages = p.files.reduce((n, f) => n + f.pages, 0);
	const widgets = p.files.reduce((n, f) => n + f.widgets, 0);
	const names =
		p.files
			.slice(0, 6)
			.map((f) => md(f.name))
			.join(", ") + (p.files.length > 6 ? ` and ${p.files.length - 6} more` : "");
	const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;
	return {
		components: box([
			header("New shared profile", p.title, url, p.summary),
			separator(),
			text(
				facts([
					["By", userLink(site, p.author)],
					["Contains", p.files.length ? `${plural(p.files.length, "profile")} (${names}) · ${plural(pages, "page")} · ${plural(widgets, "widget")}` : null],
					["Needs", p.requires.length ? p.requires.map(md).join(", ") : null],
					["Tags", chips(p.tags)],
				])
			),
			...gallery(p.images, p.title),
		]),
		links: [
			{ label: "View the profile", url },
			{ label: "Repository", url: p.repoUrl },
		],
	};
}

export const releaseNotes = (body: string) =>
	body
		.replace(/\r/g, "")
		.split(/^## Download/m)[0]
		.trim();

export const NOTIFY_ROLE = "1578777258871623726";
const MAX_MESSAGES = 5;
const BUDGET = MAX_TEXT - 300;
const SECTIONS: [RegExp, string, number][] = [
	[/new|added/i, "✨", 0x3ba55d],
	[/fix/i, "🐛", 0xed8b31],
	[/extension|plugin|author|developer/i, "🧩", 0x9b59b6],
	[/website|site|store/i, "🌐", 0x1abc9c],
	[/change|improve/i, "🔧", 0x5865f2],
];

/** Splits markdown into paragraphs and list items. A "- **Title.** text" item becomes a bold title over its text. */
function blocks(body: string) {
	const out: string[] = [];
	for (const line of body.split("\n")) {
		if (!line.trim()) out.push("");
		else if (/^([-*+]|\d+\.)\s/.test(line)) out.push(line);
		else if (out.at(-1)) out[out.length - 1] += "\n" + line;
		else out.push(line);
	}
	return out.filter(Boolean).map((b) => {
		const m = b.match(/^[-*+]\s+\*\*(.+?)\*\*[ \t]*([\s\S]*)$/);
		return m ? `**${m[1].replace(/[.:]$/, "")}**\n${m[2].replace(/^\s+/gm, "")}`.trim() : b;
	});
}

function pack(list: string[], size: number) {
	const chunks: string[] = [];
	for (let b of list) {
		while (b.length > size) {
			chunks.push(b.slice(0, size));
			b = b.slice(size);
		}
		const last = chunks.at(-1);
		if (last !== undefined && last.length + b.length + 2 <= size) chunks[chunks.length - 1] = `${last}\n\n${b}`;
		else chunks.push(b);
	}
	return chunks;
}

type Card = { accent: number; size: number; children: Component[] };

/** What a release tag is about: v1.2.3 for DashHub, server-v0.1.4 for DashHub Server, android-v0.3.8 for Companion. */
export const RELEASE_TAG = /^(?:(server|android)-)?v(\d+\.\d+\.\d+)$/;
export function productOf(tag: string) {
	const [, kind, version = tag.replace(/^v/, "")] = tag.match(RELEASE_TAG) ?? [];
	if (kind === "server") return { name: "DashHub Server", version, update: null, download: false };
	if (kind === "android") return { name: "DashHub Companion", version, update: "Companion finds the update by itself in its settings.", download: true };
	return { name: "DashHub", version, update: "DashHub installs it by itself: click **Restart to update** in Settings or in the tray menu.", download: true };
}

const cells = (row: string) =>
	row
		.trim()
		.replace(/^\||\|$/g, "")
		.split(/(?<!\\)\|/)
		.map((c) => c.trim());

/** Discord shows no tables: each row becomes a line, its first cell in bold, under a small line naming the columns. */
export function untable(notes: string) {
	return notes.replace(/^\|.*\|[ \t]*\n\|[ \t:|-]*-[ \t:|-]*\|[ \t]*\n((?:\|.*\|[ \t]*(?:\n|$))*)/gm, (all, rows: string) => {
		const head = cells(all.split("\n")[0]).filter(Boolean);
		const lines = rows
			.split("\n")
			.filter((r) => r.trim())
			.map((r) => cells(r).filter(Boolean))
			.filter((r) => r.length)
			.map(([first, ...rest]) => [first.includes("**") ? first : `**${first}**`, ...rest].join(" · "));
		return [head.length ? `-# ${head.join(" · ")}` : "", ...lines].filter(Boolean).join("\n") + "\n";
	});
}

/** Pictures leave the text and show in a gallery under it. A picture inside a link, like a badge, stays a plain link. */
export function pictures(notes: string) {
	const found: string[] = [];
	const take = (url: string) => (found.push(url.replace(/&amp;/g, "&")), "");
	const rest = notes
		.replace(/\[!\[([^\]]*)\]\([^)]*\)\]\(([^)\s]+)[^)]*\)/g, (_, alt: string, href: string) => `[${alt.trim() || "Link"}](${href})`)
		.replace(/!\[[^\]]*\]\(<?([^)\s>]+)>?(?:\s+"[^"]*")?\)/g, (_, url: string) => take(url))
		.replace(/<img\b[^>]*?\bsrc=["']([^"']+)["'][^>]*>/gi, (_, url: string) => take(url))
		.replace(/<\/?(?:p|div|picture|source)\b[^>]*>/gi, "")
		.replace(/[ \t]+$/gm, "")
		.replace(/\n{3,}/g, "\n\n");
	return { text: rest, images: [...new Set(found)].filter(shown).slice(0, 10) };
}

const pictured = (images: string[], alt: string): Component[] => (images.length ? [{ type: 12, items: images.map((url) => ({ media: { url }, description: alt })) }] : []);

export function changelogMessages(site: string, r: { tag: string; notes: string; url: string; date: string }): Message[] {
	const product = productOf(r.tag);
	const title = `${product.name} ${product.version}`;
	const [intro, ...parts] = ("\n" + untable(r.notes.trim())).split(/\n## /);
	const top = pictures(intro.replace(/(?:DashHub|Companion) (?:installs|finds) (?:this|the|its own) update by itself[^\n]*/i, ""));
	const lead = pack(blocks(top.text), BUDGET - 300);
	const head = header(`<@&${NOTIFY_ROLE}> · New ${product.name} version · ${r.date}`, title, r.url, "", `${site}/logo.png`);
	const cards: Card[] = [
		{ accent: ACCENT, size: 300 + (lead[0]?.length ?? 0), children: [...(lead.length ? [head, separator(), text(lead[0])] : [head]), ...pictured(top.images, title)] },
	];
	for (const chunk of lead.slice(1)) cards.push({ accent: ACCENT, size: chunk.length, children: [text(chunk)] });
	for (const part of parts) {
		const [heading, ...rest] = part.split("\n");
		const name = heading.replace(/^#+\s*/, "").trim();
		const [, icon, accent] = SECTIONS.find(([re]) => re.test(name)) ?? [null, "📌", ACCENT];
		const body = pictures(rest.join("\n"));
		const chunks = pack(blocks(body.text), BUDGET - 100);
		if (!chunks.length && body.images.length) chunks.push("");
		chunks.forEach((chunk, i) =>
			cards.push({
				accent,
				size: chunk.length + 100,
				children: [text(`## ${icon} ${name}${i ? " (continued)" : ""}`), ...(chunk ? [separator(), text(chunk)] : []), ...(i ? [] : pictured(body.images, name))],
			})
		);
	}
	const foot = (more: boolean) => ({
		accent: ACCENT,
		size: 300,
		children: [
			text(
				[more ? `Too long for Discord: [read the full notes on GitHub](${r.url}).` : "", product.update ? `-# ${product.update}` : ""].filter(Boolean).join("\n") ||
					`-# ${title}`
			),
		],
	});
	let messages: Card[][] = [];
	let used = Infinity;
	let pieces = 0;
	// Room is left for the buttons under the last card.
	for (const c of [...cards, foot(false)]) {
		const count = measure(box(c.children)).count;
		if (used + c.size > BUDGET || pieces + count > MAX_COMPONENTS - 6) (messages.push([]), (used = 0), (pieces = 0));
		messages.at(-1)!.push(c);
		used += c.size;
		pieces += count;
	}
	if (messages.length > MAX_MESSAGES) messages = [...messages.slice(0, MAX_MESSAGES - 1), [foot(true)]];
	return messages.map((list, i) => ({
		components: list.flatMap((c) => box(c.children, c.accent)),
		links: i === messages.length - 1 ? [...(product.download ? [{ label: "Download", url: `${site}/download` }] : []), { label: "Release on GitHub", url: r.url }] : [],
	}));
}

export function fits(components: unknown[]): boolean {
	const { count, chars } = measure(components);
	return count <= MAX_COMPONENTS && chars <= MAX_TEXT;
}

function measure(components: unknown[]) {
	let count = 0;
	let chars = 0;
	const walk = (c: unknown) => {
		if (!c || typeof c !== "object") return;
		const o = c as Record<string, unknown>;
		if (typeof o.type === "number") count++;
		if (o.type === 10) chars += String(o.content).length;
		for (const key of ["components", "accessory"]) {
			const v = o[key];
			if (Array.isArray(v)) v.forEach(walk);
			else walk(v);
		}
	};
	components.forEach(walk);
	return { count, chars };
}
