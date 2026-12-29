export type Inline =
	| { kind: "text"; text: string }
	| { kind: "code"; text: string }
	| { kind: "br" }
	| { kind: "strong" | "em" | "del"; children: Inline[] }
	| { kind: "link"; href?: string; picture?: true; children: Inline[] };
export type Item = { done?: boolean; children: Block[] };
export type Block =
	| { kind: "p"; children: Inline[] }
	| { kind: "h"; level: number; children: Inline[] }
	| { kind: "code"; text: string }
	| { kind: "hr" }
	| { kind: "quote"; children: Block[] }
	| { kind: "list"; ordered: boolean; start: number; items: Item[] }
	| { kind: "table"; align: ("left" | "center" | "right" | undefined)[]; head: Inline[][]; rows: Inline[][][] };

const MAX_DEPTH = 8;
const FENCE = /^\s*(`{3,}|~{3,})([^`]*)$/;
const HEADING = /^\s{0,3}(#{1,6})\s+(.*?)(?:\s+#+)?\s*$/;
const RULE = /^\s{0,3}([-*_])(?:\s*\1){2,}\s*$/;
const QUOTE = /^\s{0,3}>\s?/;
const ITEM = /^(\s*)([-*+]|\d{1,9}[.)])(?:(\s+)(.*))?$/;
const DIVIDER = /^\s*\|?\s*:?-+:?\s*(?:\|\s*:?-+:?\s*)*\|?\s*$/;
const WORD = /[\p{L}\p{N}_]/u;

const SPANS = new RegExp(
	[
		/\\([\\`*_{}[\]()#+\-.!|~<>])/, // 1 escaped character
		/(`+)([^]*?[^`])\2(?!`)/, // 2, 3 code
		/!?\[((?:[^[\]]|\[[^[\]]*\])*)\]\(\s*([^()\s]*(?:\([^()\s]*\)[^()\s]*)*)(?:\s+"[^"]*")?\s*\)/, // 4, 5 link or picture
		/<?(https?:\/\/[^\s<>]+)>?/, // 6 address
		/\*\*(?=\S)([^]*?\S)\*\*(?!\*)/, // 7 bold
		/__(?=\S)([^]*?\S)__/, // 8 bold
		/~~(?=\S)([^]*?\S)~~/, // 9 struck through
		/\*([^\s*](?:[^*]*[^\s*])?)\*(?!\*)/, // 10 italic
		/_([^\s_](?:[^_]*[^\s_])?)_/, // 11 italic
		/(<br\s*\/?>|\n)/, // 12 new line
	]
		.map((r) => r.source)
		.join("|"),
	"g"
);

export function parseInline(text: string, depth = 0): Inline[] {
	const out: Inline[] = [];
	const say = (more: string) => {
		const last = out[out.length - 1];
		if (last?.kind === "text") last.text += more;
		else if (more) out.push({ kind: "text", text: more });
	};
	if (depth > MAX_DEPTH) return [{ kind: "text", text }];
	const spans = new RegExp(SPANS.source, "g");
	let at = 0;
	for (let m = spans.exec(text); m; m = spans.exec(text)) {
		const under = m[8] ?? m[11];
		if (under !== undefined && (WORD.test(text[m.index - 1] ?? "") || WORD.test(text[spans.lastIndex] ?? ""))) {
			// snake_case is a name, not italic.
			spans.lastIndex = m.index + 1;
			continue;
		}
		say(text.slice(at, m.index));
		at = spans.lastIndex;
		const inner = (s: string) => parseInline(s, depth + 1);
		if (m[1]) say(m[1]);
		else if (m[3] !== undefined) out.push({ kind: "code", text: /^ .*\S.* $/.test(m[3]) ? m[3].slice(1, -1) : m[3] });
		else if (m[4] !== undefined)
			out.push({ kind: "link", href: /^https?:\/\//i.test(m[5]) ? m[5] : undefined, ...(m[0][0] === "!" ? { picture: true } : {}), children: inner(m[4] || m[5]) });
		else if (m[6]) {
			let href = m[6].replace(/[.,;:!?'"*_~]+$/, "");
			if (href.endsWith(")") && !href.includes("(")) href = href.slice(0, -1);
			const bracketed = m[0].startsWith("<") && m[0].endsWith(">");
			if (!bracketed) at = spans.lastIndex = m.index + m[0].indexOf(href) + href.length;
			if (!bracketed && m[0].startsWith("<")) say("<");
			out.push({ kind: "link", href, children: [{ kind: "text", text: href }] });
		} else if (m[12]) out.push({ kind: "br" });
		else if (m[9]) out.push({ kind: "del", children: inner(m[9]) });
		else if (m[10] ?? m[11]) out.push({ kind: "em", children: inner(m[10] ?? m[11]) });
		else out.push({ kind: "strong", children: inner(m[7] ?? m[8]) });
	}
	say(text.slice(at));
	return out;
}

function cells(line: string): string[] {
	const out = [""];
	const row = line.trim().replace(/^\|/, "");
	for (let i = 0; i < row.length; i++) {
		if (row[i] === "\\" && row[i + 1] === "|") {
			out[out.length - 1] += "|";
			i++;
		} else if (row[i] !== "|") out[out.length - 1] += row[i];
		else if (i < row.length - 1) out.push("");
	}
	return out.map((c) => c.trim());
}

const isTable = (lines: string[], i: number) =>
	lines[i].includes("|") && (lines[i + 1] ?? "").includes("|") && DIVIDER.test(lines[i + 1]) && cells(lines[i]).length === cells(lines[i + 1]).length;
const starts = (lines: string[], i: number) => !lines[i].trim() || [FENCE, HEADING, RULE, QUOTE, ITEM].some((r) => r.test(lines[i])) || isTable(lines, i);
const indent = (line: string) => line.length - line.trimStart().length;

function parse(lines: string[], depth: number): Block[] {
	const out: Block[] = [];
	if (depth > MAX_DEPTH) return [{ kind: "p", children: [{ kind: "text", text: lines.join("\n") }] }];
	for (let i = 0; i < lines.length;) {
		const line = lines[i];
		const fence = line.match(FENCE);
		const heading = line.match(HEADING);
		const item = line.match(ITEM);
		if (!line.trim()) i++;
		else if (fence) {
			const code: string[] = [];
			const pad = indent(line);
			const closed = (s: string) => s.trim().length >= fence[1].length && s.trim() === fence[1][0].repeat(s.trim().length);
			while (++i < lines.length && !closed(lines[i])) code.push(lines[i].slice(Math.min(pad, indent(lines[i]))));
			i++;
			out.push({ kind: "code", text: code.join("\n") });
		} else if (heading) {
			out.push({ kind: "h", level: heading[1].length, children: parseInline(heading[2]) });
			i++;
		} else if (RULE.test(line)) {
			out.push({ kind: "hr" });
			i++;
		} else if (QUOTE.test(line)) {
			const inside: string[] = [];
			while (i < lines.length && QUOTE.test(lines[i])) inside.push(lines[i++].replace(QUOTE, ""));
			out.push({ kind: "quote", children: parse(inside, depth + 1) });
		} else if (isTable(lines, i)) {
			const head = cells(line);
			const align = cells(lines[i + 1]).map((c) => (c.endsWith(":") ? (c.startsWith(":") ? "center" : "right") : c.startsWith(":") ? "left" : undefined));
			const rows: Inline[][][] = [];
			for (i += 2; i < lines.length && lines[i].includes("|"); i++) {
				const row = cells(lines[i]);
				rows.push(head.map((_, n) => parseInline(row[n] ?? "")));
			}
			out.push({ kind: "table", align, head: head.map((c) => parseInline(c)), rows });
		} else if (item) {
			const base = item[1].length;
			const ordered = /\d/.test(item[2]);
			const items: Item[] = [];
			while (i < lines.length) {
				const m = lines[i].match(ITEM);
				if (!m || m[1].length > base + 1 || m[1].length < base || /\d/.test(m[2]) !== ordered || RULE.test(lines[i])) break;
				const task = (m[4] ?? "").match(/^\[([ xX])\]\s+(.*)$/);
				const inside = [task ? task[2] : (m[4] ?? "")];
				const width = m[1].length + m[2].length + Math.min(m[3]?.length ?? 1, 4);
				for (i++; i < lines.length; i++) {
					let next = i;
					while (next < lines.length && !lines[next].trim()) next++;
					if (next === lines.length || indent(lines[next]) <= m[1].length) break;
					for (; i < next; i++) inside.push("");
					inside.push(lines[i].slice(Math.min(width, indent(lines[i]))));
				}
				items.push({ ...(task ? { done: task[1] !== " " } : {}), children: parse(inside, depth + 1) });
				let next = i;
				while (next < lines.length && !lines[next].trim()) next++;
				if (next < lines.length && ITEM.test(lines[next])) i = next;
			}
			out.push({ kind: "list", ordered, start: ordered ? parseInt(item[2], 10) : 1, items });
		} else {
			const said = [line.trim()];
			while (++i < lines.length && !starts(lines, i)) said.push(lines[i].trim());
			out.push({ kind: "p", children: parseInline(said.join("\n")) });
		}
	}
	return out;
}

export function parseMarkdown(text: string): Block[] {
	return parse(
		text
			.replace(/\r\n?/g, "\n")
			.split("\n")
			.map((line) => line.replace(/^[ \t]+/, (s) => s.replace(/\t/g, "    "))),
		0
	);
}
