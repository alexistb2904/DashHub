import { globSync, readFileSync } from "node:fs";
import { posix } from "node:path";
import { fileURLToPath } from "node:url";
import { Marked, type Token, type Tokens } from "marked";
import { bundledLanguagesInfo, createCssVariablesTheme, createHighlighter } from "shiki";
import type { Plugin } from "vite";

/** The folders of docs/ published at /developers, in the order the site shows them. */
const FOLDERS = ["extensions", "reference", "development", "ai"];
const ROOT = fileURLToPath(new URL("../../../", import.meta.url));
const GITHUB = "https://github.com/alexistb2904/DashHub/blob/main/";
const RAW = "https://raw.githubusercontent.com/alexistb2904/DashHub/main/";
const OURS = /^https:\/\/github\.com\/alexistb2904\/DashHub\/(?:blob|tree)\/main\//;

/** What a page is made of. `html` is ready to show, the rest goes to the components of the guides. */
export type Block =
	| { html: string }
	| { id: string; depth: number; html: string }
	| { code: string; language?: string; html: string }
	| { label: string; head: string; body: string }
	| { items: Block[][]; start?: number };

const marked = new Marked();
const inline = (tokens: Token[]) => marked.Parser.parseInline(tokens);
const plain = (text: string) => text.replace(/\[([^\]]*)\]\([^)]*\)/g, "$1").replaceAll("`", "");
const escape = (text: string) => text.replace(/[&<>]/g, (c) => `&#${c.charCodeAt(0)};`);

/** The anchor GitHub gives a heading, as in tools/checks/test_docs.py. */
const slug = (heading: string) =>
	plain(heading)
		.toLowerCase()
		.replace(/[^\p{L}\p{N}_\s-]/gu, "")
		.trim()
		.replaceAll(" ", "-");

/** Where a link leads on the site: a page of this section, or the file on GitHub. A picture needs the raw file. */
export function address(href: string, from: string, published: Set<string>, picture = false) {
	const ours = OURS.test(href);
	if (href.startsWith("#") || (!ours && /^[a-z]+:/i.test(href))) return href;
	const [path, anchor] = href.replace(OURS, "").split("#");
	const file = ours ? path : posix.join(posix.dirname(from), path);
	if (ours && !published.has(file)) return href;
	return (published.has(file) ? file.replace(/^docs\/(.+)\.md$/, "/developers/$1") : (picture ? RAW : GITHUB) + file) + (anchor ? `#${anchor}` : "");
}

const languageOf = (name?: string) => bundledLanguagesInfo.find((l) => l.id === name || l.aliases?.includes(name!));

async function highlighter(texts: string[]) {
	const names = new Set<string>();
	for (const text of texts)
		marked.walkTokens(marked.lexer(text), (token) => {
			if (token.type === "code") names.add(token.lang);
		});
	const theme = createCssVariablesTheme({ variablePrefix: "--" });
	const shiki = await createHighlighter({ themes: [theme], langs: [...names].filter(languageOf) });
	return (code: string, name: string) =>
		shiki
			.codeToTokensBase(code, { lang: name as "js", theme })
			.map((line) =>
				line
					.map(({ content, color }) => {
						const kind = /--(token-[\w-]+)/.exec(color ?? "")?.[1];
						return kind ? `<span class="${kind}">${escape(content)}</span>` : escape(content);
					})
					.join("")
			)
			.join("\n");
}

function frontMatter(file: string, text: string) {
	const [block, lines] = /^---\n(.*?)\n---\n+/s.exec(text) ?? [];
	if (!block) throw new Error(`${file} has no front matter`);
	const { title, description, order } = Object.fromEntries([...lines.matchAll(/^(\w+): "?(.*?)"?$/gm)].map(([, key, value]) => [key, value]));
	return { title, description, order: Number(order), body: text.slice(block.length) };
}

export async function readDeveloperDocs() {
	const files = FOLDERS.flatMap((folder) => globSync(`docs/${folder}/**/*.md`, { cwd: ROOT }).map((file) => file.replaceAll("\\", "/")));
	const published = new Set(files);
	const texts = files.map((file) => readFileSync(ROOT + file, "utf8").replaceAll("\r\n", "\n"));
	const highlight = await highlighter(texts);

	const pages = files
		.map((source, i) => {
			const { title, description, order, body } = frontMatter(source, texts[i]);
			let markdown = body;
			const words = new Set<string>();
			const tokens = marked.lexer(body);
			marked.walkTokens(tokens, (token) => {
				if (token.type === "link" || token.type === "image") {
					const to = address(token.href, source, published, token.type === "image");
					if (to !== token.href) markdown = markdown.replaceAll(`](${token.href})`, `](${to.replace(/^\/developers\/[^#]+/, "$&.md")})`);
					token.href = to;
				} else if (token.type === "heading" || token.type === "codespan") words.add(plain(token.text));
			});

			const seen: Record<string, number> = {};
			const headings: { id: string; text: string }[] = [];
			let label = title;
			const blocks = (list: Token[]): Block[] =>
				list.flatMap((token): Block[] => {
					if (token.type === "space") return [];
					if (token.type === "heading") {
						const name = slug(token.text);
						const before = (seen[name] = (seen[name] ?? -1) + 1);
						label = plain(token.text);
						const id = before ? `${name}-${before}` : name;
						headings.push({ id, text: label });
						return [{ id, depth: token.depth, html: inline(token.tokens!) }];
					}
					if (token.type === "code") {
						const language = languageOf(token.lang);
						return [{ code: token.text, language: language?.name, html: language ? highlight(token.text, token.lang) : escape(token.text) }];
					}
					if (token.type === "table") {
						const row = (cells: Tokens.TableCell[], tag: string) => `<tr>${cells.map((cell) => `<${tag}>${inline(cell.tokens)}</${tag}>`).join("")}</tr>`;
						return [{ label, head: row(token.header, "th"), body: token.rows.map((cells: Tokens.TableCell[]) => row(cells, "td")).join("") }];
					}
					if (token.type === "list" && token.items.some((item: Tokens.ListItem) => item.tokens.some((t) => t.type === "code")))
						return [{ items: token.items.map((item: Tokens.ListItem) => blocks(item.tokens)), start: token.ordered ? Number(token.start) : undefined }];
					return [{ html: marked.parser([token]) }];
				});
			const path = `/developers/${source.slice("docs/".length, -".md".length)}`;
			return { path, source, folder: source.split("/")[1], title, description, order, markdown, words: [...words].join(" "), headings, blocks: blocks(tokens) };
		})
		.sort((a, b) => FOLDERS.indexOf(a.folder) - FOLDERS.indexOf(b.folder) || a.order - b.order);

	const chapters = readFileSync(`${ROOT}docs/README.md`, "utf8").replaceAll("\r\n", "\n").split(/^## /m);
	const sections = FOLDERS.map((id) => {
		const [title, , text] = chapters.find((chapter) => chapter.includes("| Page |") && chapter.includes(`](${id}/`))?.split("\n") ?? [];
		if (!text || !pages.some((page) => page.folder === id)) throw new Error(`docs/${id} has no page, or no section in docs/README.md`);
		return { id, title, text: plain(text) };
	});
	return { sections, pages };
}

/** Gives the server `virtual:developer-docs`, made once from docs/. */
export function developerDocs(): Plugin {
	const id = "virtual:developer-docs";
	return {
		name: "developer-docs",
		resolveId: (name) => (name === id ? `\0${id}` : undefined),
		async load(name) {
			if (name !== `\0${id}`) return;
			const docs = await readDeveloperDocs();
			for (const file of ["docs/README.md", ...docs.pages.map((page) => page.source)]) this.addWatchFile(ROOT + file);
			return `export default ${JSON.stringify(docs)}`;
		},
	};
}
