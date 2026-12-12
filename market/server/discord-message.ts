// Discord messages in the Components V2 layout. Pure functions, so they can be tested without a database.

export const COMPONENTS_V2 = 1 << 15;
export const MAX_TEXT = 4000;
const MAX_COMPONENTS = 40;
const ACCENT = 0x6b1a22;

type Component = Record<string, unknown> & { type: number };
type Box = Component & { components: Component[] };
export type Link = { label: string; url: string };
export type Message = { components: Component[]; links: Link[] };

const text = (content: string): Component => ({ type: 10, content });
const separator = (divider = true, spacing: 1 | 2 = 1): Component => ({ type: 14, divider, spacing });
// Discord won't show SVG files, and only fetches https pictures.
const shown = (url: string | null | undefined): url is string => !!url && url.startsWith("https://") && !/\.svg($|\?)/i.test(url);
const md = (s: string) => s.replace(/([\\*_~`|>[\]#-])/g, "\\$1");

function header(kicker: string, title: string, url: string, summary: string, thumb?: string | null): Component {
	const body = text(`-# ${kicker}\n## [${md(title)}](${url})\n${md(summary)}`);
	return shown(thumb) ? { type: 9, components: [body], accessory: { type: 11, media: { url: thumb }, description: title } } : body;
}

function gallery(images: string[], alt: string): Component[] {
	const items = images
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

/** The message, with link buttons in an action row. */
export function withButtons({ components, links }: Message) {
	const row: Component = { type: 1, components: links.slice(0, 5).map((l) => ({ type: 2, style: 5, label: l.label.slice(0, 80), url: l.url })) };
	const box = components.at(-1) as Box;
	return [...(components.slice(0, -1) as Box[]), { ...box, components: [...box.components, ...(links.length ? [separator(false), row] : [])] }];
}

/** The same message with its links written out, for webhooks that refuse buttons. */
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

/** What the app says about the setup it runs on: the distribution, the package, the processor, the desktop and the web engine. */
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

/** The suggestion sits in a code block, so nothing in it renders as a link, a mention or formatting. */
export const feedbackMessage = (f: Feedback): Message => ({
	components: box([text("### Suggestion\n```\n" + f.text.replace(/`{3}/g, "'''") + "\n```"), text(`-# ${f.os === "Android" ? "DashHub Companion" : "DashHub"} ${f.version} · ${f.os} · ${f.lang}` + (f.details.length ? `\n-# ${f.details.join(" · ")}` : ""))]),
	links: [],
});

export type ExtensionInfo = {
	slug: string;
	title: string;
	summary: string;
	logo: string | null;
	images: string[];
	category: string;
	tags: string[];
	repoUrl: string;
	version: string | null;
	dashhub: string | null;
	author: { username: string } | null;
	requires: string[];
};

export function reviewMessage(site: string, e: Pick<ExtensionInfo, "slug" | "title" | "summary" | "repoUrl" | "author">, event: "submitted" | "updated" | "versions", versions: string[] = []): Message {
	const url = `${site}/admin/extensions/${e.slug}`;
	const kicker = event === "submitted" ? "Extension waiting for review" : event === "versions" ? "New versions waiting for review" : "Extension updated while waiting for review";
	return {
		components: box([header(kicker, e.title, url, e.summary), separator(), text(facts([["By", userLink(site, e.author) ?? "Unknown author"], ["New tags", versions.length ? chips(versions.slice(0, 10).map((v) => v.slice(0, 80))) : null]]))]),
		links: [{ label: "Open review", url }, { label: "Source code", url: e.repoUrl }],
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
			...gallery(e.images, e.title),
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

/** Release notes as written on GitHub, without the download table, which Discord can't show. */
export const releaseNotes = (body: string) =>
	body
		.replace(/\r/g, "")
		.split(/^## Download/m)[0]
		.trim();

/** The Discord role pinged by each changelog. */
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

/** Fills chunks of at most `size` characters with whole blocks, cutting only a block too long on its own. */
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

/** A release as a run of messages: a header card with the intro, one coloured card per section, then the update card with the buttons. */
export function changelogMessages(site: string, r: { version: string; notes: string; url: string; date: string }): Message[] {
	const [intro, ...parts] = ("\n" + r.notes.trim()).split(/\n## /);
	const lead = pack(blocks(intro.replace(/DashHub installs (this|the) update by itself[^\n]*/i, "")), BUDGET - 300);
	const head = header(`<@&${NOTIFY_ROLE}> · New DashHub version · ${r.date}`, `DashHub ${r.version}`, r.url, "", `${site}/logo.png`);
	const cards: Card[] = [{ accent: ACCENT, size: 300 + (lead[0]?.length ?? 0), children: lead.length ? [head, separator(), text(lead[0])] : [head] }];
	for (const chunk of lead.slice(1)) cards.push({ accent: ACCENT, size: chunk.length, children: [text(chunk)] });
	for (const part of parts) {
		const [title, ...rest] = part.split("\n");
		const name = title.replace(/^#+\s*/, "").trim();
		const [, icon, accent] = SECTIONS.find(([re]) => re.test(name)) ?? [null, "📌", ACCENT];
		pack(blocks(rest.join("\n")), BUDGET - 100).forEach((chunk, i) =>
			cards.push({ accent, size: chunk.length + 100, children: [text(`## ${icon} ${name}${i ? " (continued)" : ""}`), separator(), text(chunk)] })
		);
	}
	const foot = (more: boolean) => ({
		accent: ACCENT,
		size: 300,
		children: [text(`${more ? `Too long for Discord: [read the full notes on GitHub](${r.url}).\n` : ""}-# DashHub installs it by itself: click **Restart to update** in Settings or in the tray menu.`)],
	});
	let messages: Card[][] = [];
	let used = Infinity;
	for (const c of [...cards, foot(false)]) {
		if (used + c.size > BUDGET || messages.at(-1)!.length >= 8) messages.push([]), (used = 0);
		messages.at(-1)!.push(c);
		used += c.size;
	}
	if (messages.length > MAX_MESSAGES) messages = [...messages.slice(0, MAX_MESSAGES - 1), [foot(true)]];
	return messages.map((list, i) => ({
		components: list.flatMap((c) => box(c.children, c.accent)),
		links:
			i === messages.length - 1
				? [
						{ label: "Download", url: `${site}/download` },
						{ label: "Release on GitHub", url: r.url },
					]
				: [],
	}));
}

/** Counts every component, nested ones included, and every character of text, against Discord's limits. */
export function fits(components: unknown[]): boolean {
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
	return count <= MAX_COMPONENTS && chars <= MAX_TEXT;
}
