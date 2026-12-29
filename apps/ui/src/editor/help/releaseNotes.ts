import { type Block, type Inline, parseMarkdown } from "../../widgets/parseMarkdown.ts";

export type Media = { src: string; alt: string; video: boolean; href?: string };
export type Section = { title: string; blocks: Block[] };
export type ReleaseNotes = { cover: Media[]; intro: Block[]; highlights: Block[]; sections: Section[] };

const VIDEO = /\.(mp4|webm|mov|m4v)(\?|#|$)/i;
// GitHub plays an address like this one when it stands alone on its line, and gives it no file extension.
const UPLOAD = /^https:\/\/github\.com\/user-attachments\/assets\/[\w-]+$/i;
const SKIPPED = /^(download.*|update)$/i;
const EMOJI = /^((?:#+ |[-*] )?(?:\*\*)?)(?:(?:\p{Emoji_Presentation}|\p{Extended_Pictographic}\uFE0F)[\u{1F3FB}-\u{1F3FF}\u200D\uFE0F]*)+ */gmu;
// The reader has just installed the update, so this sentence no longer helps.
const INSTALL = /(^|[.!?]) ?(?:[^.!?\n]|[.!?]\S)*\*\*Restart to update\*\*(?:[^.!?\n]|[.!?]\S)*[.!?]?/m;
const TAG = /<(img|video)\b[^>]*?\ssrc="(https:\/\/[^"\s]+)"[^>]*>(?:[^<]*<\/video>)?/gi;

const words = (nodes: Inline[]): string => nodes.map((n) => ("text" in n ? n.text : "children" in n ? words(n.children) : " ")).join("");

function mediaIn(node: Inline): Media | null {
	if (node.kind !== "link" || !node.href) return null;
	const said = words(node.children);
	const alt = said === node.href ? "" : said;
	if (node.picture) return { src: node.href, alt, video: VIDEO.test(node.href) };
	const [inside] = node.children;
	const picture = node.children.length === 1 && inside.kind === "link" && inside.picture ? mediaIn(inside) : null;
	if (picture) return { ...picture, href: node.href };
	return !alt && (VIDEO.test(node.href) || UPLOAD.test(node.href)) ? { src: node.href, alt, video: true } : null;
}

/** The pictures and videos of a paragraph that holds nothing else. */
export function mediaOf(block: Block): Media[] {
	if (block.kind !== "p") return [];
	const found = block.children.filter((n) => n.kind !== "br" && !(n.kind === "text" && !n.text.trim())).map(mediaIn);
	return found.every((m) => m !== null) ? found : [];
}

export function releaseNotes(body: string): ReleaseNotes {
	const text = body
		.replace(TAG, (tag, kind: string, src: string) => `\n\n${kind.toLowerCase() === "img" ? `![${/\salt="([^"[\]]*)"/i.exec(tag)?.[1] ?? ""}](${src})` : src}\n\n`)
		.replace(EMOJI, "$1")
		.replace(INSTALL, "$1");
	const notes: ReleaseNotes = { cover: [], intro: [], highlights: [], sections: [] };
	let into: Block[] | null = notes.intro;
	for (const block of parseMarkdown(text)) {
		if (block.kind === "h" && block.level < 4) {
			const title = words(block.children).trim();
			if (block.level === 3 && !into) continue;
			if (block.level < 3 && SKIPPED.test(title)) into = null;
			else if (/^highlights$/i.test(title)) into = notes.highlights;
			else {
				into = [];
				notes.sections.push({ title, blocks: into });
			}
		} else into?.push(block);
	}
	const cover = notes.intro.findIndex((block) => mediaOf(block).length);
	if (cover >= 0) notes.cover = notes.intro.splice(cover, 1).flatMap(mediaOf);
	notes.sections = notes.sections.filter((section) => section.blocks.length);
	return notes;
}
