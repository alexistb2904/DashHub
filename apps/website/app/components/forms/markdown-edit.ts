export type Format = "heading" | "bold" | "italic" | "link" | "list" | "numbers" | "table";

/** Replaces `start` to `end` of the text, then selects `select`. */
export type Edit = { start: number; end: number; text: string; select: [number, number] };

const TABLE = "| Name | Details |\n| --- | --- |\n| One | Text |\n| Two | Text |";
const MARKS = { bold: "**", italic: "*" };
const STARTS = { heading: () => "## ", list: () => "- ", numbers: (i: number) => `${i + 1}. ` };

/** Puts a block on its own under the line the selection ends on. */
export function addBlock(text: string, value: string, end: number): Edit {
	const line = value.indexOf("\n", end);
	const at = line < 0 ? value.length : line;
	const before = value.slice(0, at);
	const lead = !before.trim() || before.endsWith("\n\n") ? "" : before.endsWith("\n") ? "\n" : "\n\n";
	const all = `${lead}${text}\n${value.startsWith("\n\n", at) ? "" : "\n"}`;
	return { start: at, end: at, text: all, select: [at + all.length, at + all.length] };
}

export function format(kind: Format, value: string, start: number, end: number): Edit {
	if (kind === "table") return addBlock(TABLE, value, end);
	if (kind === "heading" || kind === "list" || kind === "numbers") {
		const from = start ? value.lastIndexOf("\n", start - 1) + 1 : 0;
		const last = end > start && value[end - 1] === "\n" ? end - 1 : end;
		const next = value.indexOf("\n", last);
		const to = next < 0 ? value.length : next;
		const text = value
			.slice(from, to)
			.split("\n")
			.map((line, i) => STARTS[kind](i) + line)
			.join("\n");
		return { start: from, end: to, text, select: [from + text.length, from + text.length] };
	}
	// "**word **" isn't bold, and a double click often takes the space after the word.
	const picked = value.slice(start, end);
	const inner = picked.trim();
	const at = inner ? start + picked.indexOf(inner) : start;
	const stop = inner ? at + inner.length : end;
	const word = inner || "text";
	if (kind === "link") {
		const url = at + word.length + 3;
		return { start: at, end: stop, text: `[${word}](https://)`, select: [url, url + 8] };
	}
	const mark = MARKS[kind];
	return { start: at, end: stop, text: mark + word + mark, select: [at + mark.length, at + mark.length + word.length] };
}
