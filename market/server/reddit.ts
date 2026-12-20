import { productOf } from "./discord-message.ts";

export const SUBREDDIT = "https://www.reddit.com/r/DashHubApp";
export const MAX_TITLE = 300;
const MAX_LINK = 6000;

const plain = (s: string) =>
	s
		.replace(/!?\[([^\]]*)\]\([^)]*\)/g, "$1")
		.replace(/[*_`]/g, "")
		.trim();

function title(name: string, version: string, notes: string) {
	const intro = notes.split(/\n{2,}/).find((p) => p.trim() && !/^\s*(#|[-*+] |\d+\. |\||>|<)/.test(p));
	const first =
		plain(intro ?? "")
			.match(/^.*?[.!?](?=\s|$)/s)?.[0]
			.replace(/\s+/g, " ")
			.replace(/\.$/, "") ?? "";
	const full = !first ? "" : first.includes(version) ? first : `${name} ${version}: ${first}`;
	return full && full.length <= MAX_TITLE ? full : `${name} ${version} is out`;
}

export function redditPost(site: string, repo: string, release: { tag: string; body: string; url: string }) {
	const { name, version } = productOf(release.tag);
	const notes = release.body
		.replace(/\r/g, "")
		.replace(/<!--[\s\S]*?-->/g, "")
		.replace(/!\[([^\]]*)\]\(([^)\s]+)[^)]*\)/g, (_, alt, url) => `[${alt || "Picture"}](${url})`)
		.replace(/(^|[\s(])#(\d+)\b/g, `$1[#$2](https://github.com/${repo}/issues/$2)`)
		.trim();
	const body = [
		notes,
		"---",
		`**Download:** ${site}/download`,
		`**Full release notes:** ${release.url}`,
		"DashHub is free and open source. It turns a Nest Hub, a tablet or any spare screen into a Stream Deck for your PC.",
	]
		.filter(Boolean)
		.join("\n\n");
	return { title: title(name, version, notes), body };
}

/** The page where the post gets written. Reddit fills in the title, and the text when the link stays short enough. */
export function submitLink(title: string, body: string) {
	const link = `${SUBREDDIT}/submit?type=TEXT&title=${encodeURIComponent(title)}`;
	const filled = `${link}&text=${encodeURIComponent(body)}`;
	return filled.length <= MAX_LINK ? filled : link;
}
