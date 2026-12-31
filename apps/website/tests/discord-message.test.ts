import assert from "node:assert/strict";
import { test } from "node:test";
import {
	RELEASE_TAG,
	changelogMessages,
	pictures,
	productOf,
	NOTIFY_ROLE,
	extensionMessage,
	FEEDBACK_ROLE,
	feedbackMessage,
	feedbackReplyMessage,
	fits,
	fromApp,
	MAX_FEEDBACK,
	packMessage,
	parseFeedback,
	releaseNotes,
	reviewMessage,
	shareReviewMessage,
	withButtons,
	withTextLinks,
} from "../server/announcements/discord-message.ts";

test("a suggestion from the app is checked and posted as inert text", () => {
	assert.equal(parseFeedback(null), null);
	assert.equal(parseFeedback({ text: "   " }), null);
	assert.equal(parseFeedback({ text: 5 }), null);
	assert.equal(parseFeedback({ text: "x".repeat(MAX_FEEDBACK + 1) }), null);
	assert.deepEqual(parseFeedback({ text: " More widgets ", version: "0.3.4", os: "win32", lang: "fr" }), {
		text: "More widgets",
		version: "0.3.4",
		os: "Windows",
		lang: "fr",
		details: [],
	});
	assert.deepEqual(parseFeedback({ text: "Hi", version: "@everyone", os: "constructor", lang: ["fr"] }), { text: "Hi", version: "?", os: "?", lang: "?", details: [] });
	const feedback = parseFeedback({ text: "```\n@everyone [x](https://evil.example)", version: "0.3.4", os: "linux", lang: "en" })!;
	const sent = withButtons(feedbackMessage(feedback));
	const body = JSON.stringify(sent);
	assert.ok(fits(sent));
	assert.equal(body.split("```").length, 3);
	assert.ok(body.includes("DashHub 0.3.4 · Linux · en"));
	const longest = "x".repeat(MAX_FEEDBACK);
	for (const message of [feedbackMessage({ ...feedback, text: longest }), feedbackReplyMessage("https://dashhub.example", 1, longest)]) {
		assert.ok(fits(withButtons(message)));
		assert.ok(JSON.stringify(message).includes(`<@&${FEEDBACK_ROLE}>`));
	}
});

test("a suggestion that names neither a version nor a system does not come from an app", () => {
	const from = (fields: object) => fromApp(parseFeedback({ text: "x", ...fields })!);
	assert.equal(from({}), false);
	assert.equal(from({ version: "@everyone", os: "constructor", lang: "fr" }), false);
	assert.equal(from({ version: "0.3.5", os: "win32" }), true);
	assert.equal(from({ version: "", os: "linux" }), true);
	assert.equal(from({ version: "0.5.8", os: "freebsd14" }), true);
});

test("a suggestion carries the setup it was sent from, in plain characters only", () => {
	const from = { system: "Ubuntu 22.04.5 LTS", package: "AppImage", arch: "x86_64", desktop: "GNOME wayland", web: "AppleWebKit 605.1.15, no anchors" };
	const feedback = parseFeedback({ text: "Menus stay shut", version: "0.3.4", os: "linux", lang: "en", ...from })!;
	assert.deepEqual(feedback.details, ["Ubuntu 22.04.5 LTS", "AppImage", "x86 64", "GNOME wayland", "AppleWebKit 605.1.15, no anchors"]);
	assert.ok(JSON.stringify(feedbackMessage(feedback)).includes("-# Ubuntu 22.04.5 LTS · AppImage · x86 64 · GNOME wayland"));
	const odd = parseFeedback({ text: "Hi", system: "<@1> @everyone [x](https://evil.example) `a`", package: 5, arch: "y".repeat(200), web: "   " })!;
	assert.deepEqual(odd.details, ["1 everyone x (https evil.example) a", "y".repeat(80)]);
	assert.ok(fits(withButtons(feedbackMessage(odd))));
});

const SITE = "https://dashhub.example";
const ext = {
	slug: "obs_plus",
	title: "OBS *Plus*",
	summary: "Scenes and sources at a tap.",
	logo: "https://i.imgur.com/logo.png",
	images: ["https://i.imgur.com/a.png", "https://dashhub.example/svg/x.svg", "https://i.imgur.com/b.png"],
	youtubeId: null,
	category: "Streaming",
	tags: ["obs", "stream"],
	repoUrl: "https://github.com/me/obs_plus",
	version: "1.2.0",
	dashhub: "0.2.8",
	author: { username: "nova" },
	requires: ["OBS Studio"],
};

test("review notifications distinguish submissions, edits and new tags and link to moderation", () => {
	for (const [event, title] of [
		["submitted", "Extension waiting for review"],
		["updated", "Extension updated while waiting for review"],
		["versions", "New versions waiting for review"],
	] as const) {
		const message = reviewMessage(SITE, ext, event, event === "versions" ? ["v1.2.0"] : []);
		assert.match(JSON.stringify(message), new RegExp(title));
		assert.equal(message.links[0].url, `${SITE}/admin/extensions/obs_plus`);
		assert.ok(fits(withButtons(message)));
		assert.ok(JSON.stringify(message).includes("https://i.imgur.com/a.png"));
		if (event === "versions") assert.match(JSON.stringify(message), /v1.2.0/);
	}
});

test("a widget with HTML code waits in the review channel with its addresses and a link to moderation", () => {
	const message = shareReviewMessage(SITE, {
		slug: "launches",
		title: "Launches",
		summary: "The next rocket.",
		images: ["https://i.imgur.com/w.png"],
		author: { username: "nova" },
		update: false,
		addresses: ["https://example.com/a"],
	});
	assert.ok(JSON.stringify(message).includes("https://i.imgur.com/w.png"));
	assert.match(JSON.stringify(message), /HTML widget waiting for review.*example\.com/);
	assert.equal(message.links[0].url, `${SITE}/admin/shares?q=launches`);
	assert.ok(fits(withButtons(message)));
	assert.match(
		JSON.stringify(shareReviewMessage(SITE, { slug: "a", title: "A", summary: "B", images: [], author: null, update: true, addresses: [] })),
		/changed, waiting for review/
	);
});

test("a new extension is one container with a thumbnail, facts, a gallery and two buttons", () => {
	const [box] = withButtons(extensionMessage(SITE, ext)) as { type: number; accent_color: number; components: { type: number; [k: string]: unknown }[] }[];
	assert.equal(box.type, 17);
	assert.equal(box.components[0].type, 9);
	assert.deepEqual((box.components[0].accessory as { media: unknown }).media, { url: ext.logo });
	const gallery = box.components.find((c) => c.type === 12) as unknown as { items: { media: { url: string } }[] };
	assert.deepEqual(
		gallery.items.map((i) => i.media.url),
		["https://i.imgur.com/a.png", "https://i.imgur.com/b.png"]
	);
	const row = box.components.at(-1) as { type: number; components: { style: number; url: string }[] };
	assert.equal(row.type, 1);
	assert.deepEqual(
		row.components.map((b) => [b.style, b.url]),
		[
			[5, `${SITE}/extensions/obs_plus`],
			[5, ext.repoUrl],
		]
	);
	assert.match(JSON.stringify(box), /OBS \\\\\*Plus\\\\\*/);
	assert.ok(fits([box]));
});

test("an extension with only a video shows its picture", () => {
	assert.ok(JSON.stringify(extensionMessage(SITE, { ...ext, images: [], youtubeId: "dQw4w9WgXcQ" })).includes("https://i.ytimg.com/vi/dQw4w9WgXcQ/hqdefault.jpg"));
});

test("an SVG logo is left out and the header stays plain text", () => {
	const [box] = withButtons(extensionMessage(SITE, { ...ext, logo: `${SITE}/svg/l.svg` })) as { components: { type: number }[] }[];
	assert.equal(box.components[0].type, 10);
});

test("without buttons, the links are written out as text", () => {
	const [box] = withTextLinks(
		packMessage(SITE, {
			slug: "stream",
			title: "Stream",
			summary: "A deck for streaming nights.",
			images: [],
			tags: [],
			repoUrl: "https://github.com/me/p",
			author: null,
			files: [{ name: "Stream", pages: 3, widgets: 20 }],
			requires: ["obs"],
		})
	) as { components: { type: number; content?: string }[] }[];
	assert.ok(!JSON.stringify(box).includes('"type":1,'));
	assert.match(box.components.at(-1)!.content!, /\[View the profile\]\(https:\/\/dashhub\.example\/profiles\/stream\)/);
	assert.match(JSON.stringify(box), /1 profile \(Stream\) · 3 pages · 20 widgets/);
});

const release = (notes: string, tag = "v0.2.8") => changelogMessages(SITE, { tag, notes, url: `https://github.com/x/releases/tag/${tag}`, date: "Dec 5, 2026" });
const item = (n: number) => `- **Feature ${n}.** ${"Some words about it. ".repeat(12)}`;

test("a release becomes several messages, one coloured card per section, the role pinged once", () => {
	const notes = releaseNotes(
		"Intro line. DashHub installs this update by itself: click **Restart to update**.\r\n\r\n## New\n\n" +
			Array.from({ length: 20 }, (_, i) => item(i)).join("\n") +
			"\n\n## Fixed\n\n- **A bug.** Gone.\n\n## For extension authors\n\n- Nothing breaks.\n\n## Download\n\n| a | b |"
	);
	const out = release(notes).map((m) => withButtons(m));
	assert.ok(out.length > 1);
	for (const o of out) assert.ok(fits(o));
	const all = JSON.stringify(out);
	assert.equal(all.split(`<@&${NOTIFY_ROLE}>`).length, 2);
	assert.ok(JSON.stringify(out[0]).includes(`<@&${NOTIFY_ROLE}>`));
	assert.ok(!all.includes("| a |") && !all.includes("installs this update"));
	assert.ok(all.includes("**Feature 0**\\nSome words"));
	assert.ok(all.includes("## ✨ New (continued)"));
	assert.ok(all.includes('"accent_color":15567665,"components":[{"type":10,"content":"## 🐛 Fixed"'));
	assert.ok(all.includes("- Nothing breaks."));
	assert.ok(!out.slice(0, -1).some((o) => JSON.stringify(o).includes('"type":2,')));
	assert.match(JSON.stringify(out.at(-1)), /Restart to update.*"label":"Download"/);
});

test("notes too long for five messages end with a link to the full notes", () => {
	const msgs = release("## New\n\n" + Array.from({ length: 200 }, (_, i) => item(i)).join("\n"));
	assert.equal(msgs.length, 5);
	for (const m of msgs) assert.ok(fits(withButtons(m)));
	assert.match(JSON.stringify(msgs.at(-1)), /read the full notes on GitHub/);
});

test("server and Companion tags get their own name, update line and buttons", () => {
	const server = JSON.stringify(release("Server notes.\n\n## What's new\n\n- **Themes.** On served screens.", "server-v0.1.4").map(withButtons));
	assert.ok(server.includes("[DashHub Server 0.1.4]") && server.includes("New DashHub Server version"));
	assert.ok(!server.includes("Restart to update") && !server.includes('"label":"Download"') && server.includes('"label":"Release on GitHub"'));
	const companion = JSON.stringify(release("Companion notes. Companion finds its own update by itself from the app settings.", "android-v0.3.8").map(withButtons));
	assert.ok(companion.includes("[DashHub Companion 0.3.8]") && companion.includes("Companion finds the update by itself") && companion.includes('"label":"Download"'));
	assert.ok(!companion.includes("from the app settings"));
	assert.deepEqual(
		["v0.4.5", "server-v0.1.4", "android-v0.3.8", "v0.4.5-beta", "server-0.1.4", "ios-v1.0.0"].map((t) => RELEASE_TAG.test(t)),
		[true, true, true, false, false, false]
	);
	assert.deepEqual(productOf("server-v0.1.4"), { name: "DashHub Server", version: "0.1.4", update: null, download: false });
});

test("tables become lines Discord can show", () => {
	const all = JSON.stringify(
		release("## What's new\n\n| System | File | Notes |\n| --- | :---: | --- |\n| **Windows** | `setup.exe` | Recommended. |\n| Linux | `x.deb` | |\n\nAfter the table.")
	);
	assert.ok(!all.includes("| --- |") && !all.includes("| Linux"));
	assert.ok(all.includes("-# System · File · Notes\\n**Windows** · `setup.exe` · Recommended.\\n**Linux** · `x.deb`"));
	assert.ok(all.includes("After the table."));
});

test("pictures in the notes show in a gallery, and a badge stays a link", () => {
	const notes =
		'Intro.\n\n![Themes](https://cdn.example/themes.png)\n\n## What\'s new\n\n- **Store.** New.\n\n<img src="https://cdn.example/store.png" width="600">\n![Logo](https://cdn.example/logo.svg)\n![Local](http://cdn.example/a.png)\n\n[![Download DashHub](https://a.fsdn.com/button.svg)](https://sourceforge.net/projects/dashhub/files/)';
	const out = release(notes).map(withButtons);
	for (const o of out) assert.ok(fits(o));
	const all = JSON.stringify(out);
	assert.ok(all.includes('{"type":12,"items":[{"media":{"url":"https://cdn.example/themes.png"},"description":"DashHub 0.2.8"}]}'));
	assert.ok(all.includes('{"type":12,"items":[{"media":{"url":"https://cdn.example/store.png"},"description":"What\'s new"}]}'));
	assert.ok(!all.includes("logo.svg") && !all.includes("http://cdn.example") && !all.includes("![") && !all.includes("<img"));
	assert.ok(all.includes("[Download DashHub](https://sourceforge.net/projects/dashhub/files/)"));
	assert.deepEqual(pictures("![a](https://x.example/1.png) ![b](https://x.example/1.png)").images, ["https://x.example/1.png"]);
});

test("many pictured sections still fit Discord's component limit", () => {
	const notes = Array.from({ length: 12 }, (_, i) => `## Part ${i}\n\n- **Item.** Words.\n\n![p](https://cdn.example/${i}.png)`).join("\n\n");
	for (const m of release(notes)) assert.ok(fits(withButtons(m)));
});

test("Android Companion suggestions use the existing private feedback format", () => {
	const feedback = parseFeedback({ text: "A suggestion", version: "0.3.0", os: "android", lang: "fr", system: "Android 15" });
	if (!feedback) throw new Error("feedback not parsed");
	const rendered = JSON.stringify(feedbackMessage(feedback));
	if (feedback.os !== "Android" || !rendered.includes("DashHub Companion") || !rendered.includes("Android 15")) throw new Error("incorrect Android metadata");
});
