import docs from "virtual:developer-docs";
import { GIVE_TO_AI } from "../../app/content/developers";
import { env } from "../env";

export const developerPages = docs.pages;
export const developerSections = docs.sections.map((section) => ({
	...section,
	pages: docs.pages.filter((page) => page.folder === section.id).map(({ path, title, description }) => ({ path, title, description })),
}));

export const developerPage = (path: string) => docs.pages.find((page) => page.path === path.replace(/\/$/, ""));

/** The file as it is in docs/, with links that work from anywhere. */
export const developerMarkdown = (path: string) => developerPage(path)?.markdown.replaceAll("](/developers/", `](${env.publicUrl}/developers/`);

const ABOUT = "How to write an extension for DashHub, the reference of its plugin API and of deck.json, and how DashHub itself is built, tested and released.";

export const developerLlms = () =>
	[
		"# DashHub developer documentation",
		"",
		`> ${ABOUT}`,
		"",
		`Every link below is Markdown. All the pages in one file: ${env.publicUrl}/developers/llms-full.txt`,
		"",
		"## What to read for a task",
		"",
		...GIVE_TO_AI.map(({ make, text, link }) => `- [${make}](${new URL(link, env.publicUrl)}): ${text}`),
		...developerSections.flatMap(({ title, text, pages }) => [
			"",
			`## ${title}`,
			"",
			text,
			"",
			...pages.map((page) => `- [${page.title}](${env.publicUrl}${page.path}.md): ${page.description}`),
		]),
		"",
	].join("\n");

export const developerLlmsFull = () =>
	[`# DashHub developer documentation\n\n> ${ABOUT}\n`, ...developerPages.map(({ path }) => `---\n\nPage: ${env.publicUrl}${path}\n\n${developerMarkdown(path)}`)].join("\n");
