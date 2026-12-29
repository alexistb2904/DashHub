import { eq, inArray } from "drizzle-orm";
import { CATEGORIES } from "../../app/categories";
import english from "../../app/locales/en/store.json";
import { listReleases } from "../extensions/catalog";
import { requireAdmin } from "../accounts/auth";
import { db, extensions, packs, settings, shares, users, type User } from "../db";
import {
	COMPONENTS_V2,
	NOTIFY_ROLE,
	RELEASE_TAG,
	type Message,
	changelogMessages,
	extensionMessage,
	packMessage,
	releaseNotes,
	reviewMessage,
	shareReviewMessage,
	withButtons,
	withTextLinks,
} from "./discord-message";
import { env } from "../env";

import { HOOKS, type Hook } from "../../app/webhooks";

export { HOOKS, type Hook };

const WEBHOOK = /^https:\/\/(?:(?:ptb|canary)\.)?(?:discord|discordapp)\.com\/api\/(?:v\d+\/)?webhooks\/\d+\/[\w-]+$/;
export const validWebhook = (url: string) => WEBHOOK.test(url);

/** Only the accounts listed in ADMINS change webhooks or post changelogs, not admins promoted on the site. */
export const isOwner = (u: Pick<User, "provider" | "providerId">) => env.admins.includes(`${u.provider}:${u.providerId}`);

export async function requireOwner(request: Request) {
	const me = await requireAdmin(request);
	if (!isOwner(me)) throw new Response("Not found", { status: 404 });
	return me;
}

export async function getHooks() {
	const rows = await db
		.select()
		.from(settings)
		.where(
			inArray(
				settings.key,
				Object.keys(HOOKS).map((k) => `webhook.${k}`)
			)
		);
	return Object.fromEntries((Object.keys(HOOKS) as Hook[]).map((k) => [k, rows.find((r) => r.key === `webhook.${k}`)?.value ?? ""])) as Record<Hook, string>;
}

export async function setHook(hook: Hook, url: string) {
	if (!url) return db.delete(settings).where(eq(settings.key, `webhook.${hook}`));
	await db
		.insert(settings)
		.values({ key: `webhook.${hook}`, value: url })
		.onConflictDoUpdate({ target: settings.key, set: { value: url, updatedAt: new Date() } });
}

async function send(url: string, components: unknown[], roles: string[]) {
	const res = await fetch(`${url}?with_components=true&wait=true`, {
		method: "POST",
		headers: { "content-type": "application/json" },
		body: JSON.stringify({ username: "DashHub", avatar_url: `${env.publicUrl}/logo.png`, flags: COMPONENTS_V2, components, allowed_mentions: { parse: [], roles } }),
		signal: AbortSignal.timeout(15_000),
	});
	return res.ok ? null : { status: res.status, text: (await res.text().catch(() => "")).slice(0, 300) };
}

/** Posts a message to a webhook. Discord doesn't say whether webhooks it didn't create may show link buttons, so a refusal sends the links as text instead. */
export async function post(url: string, message: Message, roles: string[] = []) {
	let failed = await send(url, withButtons(message), roles);
	if (failed?.status === 400) failed = await send(url, withTextLinks(message), roles);
	if (failed) throw new Error(`Discord answered ${failed.status}. ${failed.text}`);
}

async function postTo(hook: Hook, message: () => Promise<Message | null>) {
	const url = (await getHooks())[hook];
	if (!url) return;
	const m = await message();
	if (m) await post(url, m);
}

async function author(id: number | null) {
	return id ? ((await db.query.users.findFirst({ where: eq(users.id, id), columns: { username: true } })) ?? null) : null;
}

async function requires(deps: { kind: string; slug?: string; name?: string }[]) {
	const slugs = deps.flatMap((d) => (d.kind === "extension" && d.slug ? [d.slug] : []));
	const titles = slugs.length ? await db.select({ slug: extensions.slug, title: extensions.title }).from(extensions).where(inArray(extensions.slug, slugs)) : [];
	return deps.map((d) => (d.kind === "extension" ? (titles.find((t) => t.slug === d.slug)?.title ?? d.slug ?? "") : (d.name ?? ""))).filter(Boolean);
}

export const announceExtension = (id: number) =>
	postTo("extensions", async () => {
		const e = await db.query.extensions.findFirst({ where: eq(extensions.id, id) });
		if (!e) return null;
		const [latest] = await listReleases(e.id);
		return extensionMessage(env.publicUrl, {
			...e,
			// The Discord channel reads English, whatever the language of the request that triggered it.
			category: english[CATEGORIES.find((c) => c.id === e.category)?.name ?? "store.other"],
			version: latest?.version ?? null,
			dashhub: latest?.dashhub ?? null,
			author: await author(e.authorId),
			requires: await requires(e.dependencies),
		});
	});

export const announcePack = (id: number) =>
	postTo("profiles", async () => {
		const p = await db.query.packs.findFirst({ where: eq(packs.id, id) });
		if (!p) return null;
		return packMessage(env.publicUrl, { ...p, author: await author(p.authorId), requires: await requires(p.dependencies) });
	});

export const announceReview = (id: number, event: "submitted" | "updated" | "versions", versions: string[] = []) =>
	postTo("review", async () => {
		const e = await db.query.extensions.findFirst({ where: eq(extensions.id, id) });
		if (!e) return null;
		return reviewMessage(env.publicUrl, { ...e, author: await author(e.authorId) }, event, versions);
	});

export const announceShareReview = (id: number) =>
	postTo("review", async () => {
		const s = await db.query.shares.findFirst({ where: eq(shares.id, id) });
		if (!s) return null;
		return shareReviewMessage(env.publicUrl, { ...s, author: await author(s.authorId), update: !!s.draft, addresses: (s.draft ?? s).flags?.addresses ?? [] });
	});

/** Runs after the response so a slow or broken webhook never holds up a moderator or an author. */
export const later = (task: Promise<unknown>) => void task.catch((e) => console.error("Webhook failed:", (e as Error).message));

export type GithubRelease = { tag: string; name: string; body: string; url: string; publishedAt: string };

type RawRelease = { tag_name: string; name: string | null; body: string | null; html_url: string; draft: boolean; prerelease: boolean; published_at: string | null };

const github = (path: string) =>
	fetch(`https://api.github.com/repos/${env.dashhubRepo}/${path}`, {
		headers: { "user-agent": "dashhub-market", ...(env.githubToken ? { authorization: `Bearer ${env.githubToken}` } : {}) },
		signal: AbortSignal.timeout(10_000),
	});

const published = (r: RawRelease) => !r.draft && !r.prerelease && !!r.published_at;
const shaped = (r: RawRelease): GithubRelease => ({ tag: r.tag_name, name: r.name || r.tag_name, body: releaseNotes(r.body ?? ""), url: r.html_url, publishedAt: r.published_at! });

export async function dashhubReleases(): Promise<GithubRelease[]> {
	const res = await github("releases?per_page=30");
	if (!res.ok) throw new Error(`GitHub answered ${res.status}.`);
	return ((await res.json()) as RawRelease[]).filter(published).map(shaped);
}

/** One release read again from GitHub. Throws unless its tag still exists and the release is public and stable. */
export async function stableRelease(tag: string): Promise<GithubRelease> {
	if (!RELEASE_TAG.test(tag)) throw new Error(`${tag || "That"} isn't a stable version tag.`);
	const [release, ref] = await Promise.all([github(`releases/tags/${tag}`), github(`git/ref/tags/${tag}`)]);
	if (ref.status === 404) throw new Error(`The tag ${tag} isn't on GitHub any more.`);
	if (release.status === 404) throw new Error(`${tag} has no published release on GitHub.`);
	if (!release.ok || !ref.ok) throw new Error(`GitHub answered ${release.ok ? ref.status : release.status}.`);
	const raw = (await release.json()) as RawRelease;
	if (raw.tag_name !== tag || !published(raw)) throw new Error(`${tag} is a draft or a pre-release, not a public stable release.`);
	return shaped(raw);
}

export async function sendChangelog(release: GithubRelease, notes: string) {
	const url = (await getHooks()).changelogs;
	if (!url) throw new Error("Add the Changelogs webhook first.");
	const date = new Date(release.publishedAt).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" });
	const messages = changelogMessages(env.publicUrl, { tag: release.tag, notes, url: release.url, date });
	// One after the other, so they show up in order. Only the first one pings the role.
	for (const [i, m] of messages.entries()) await post(url, m, i ? [] : [NOTIFY_ROLE]);
}
