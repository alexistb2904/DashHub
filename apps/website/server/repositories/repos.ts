import { type Repo, SHA, archiveUrl, bounded } from "./archive.ts";
import { VERSION } from "../extensions/compat.ts";
import { env } from "../env.ts";
import { t } from "../../app/i18n.ts";

export { type Repo, archiveUrl, bounded };
export type Tag = { name: string; sha?: string; date?: string; notes?: string };
export type Manifest = { id: string; dashhub: string };

export const SLUG = /^[a-z][a-z0-9_]{1,39}$/;

export function parseRepo(input: string): Repo | null {
	let url: URL;
	try {
		url = new URL(input.trim());
	} catch {
		return null;
	}
	if (url.protocol !== "https:") return null;
	const parts = url.pathname
		.replace(/\.git$/, "")
		.split("/")
		.filter(Boolean);
	if (url.hostname === "github.com" && parts.length >= 2) {
		const path = parts.slice(0, 2).join("/");
		return { host: "github", path, url: `https://github.com/${path}` };
	}
	if (url.hostname === "gitlab.com" && parts.length >= 2 && !parts.includes("-")) {
		const path = parts.join("/");
		return { host: "gitlab", path, url: `https://gitlab.com/${path}` };
	}
	return null;
}

async function get(url: string, token?: string) {
	const headers: Record<string, string> = { "user-agent": "dashhub-market" };
	if (token && url.startsWith("https://api.github.com")) headers.authorization = `Bearer ${token}`;
	if (token && url.startsWith("https://gitlab.com/api")) headers["private-token"] = token;
	const res = await fetch(url, { headers, signal: AbortSignal.timeout(15_000) });
	return res;
}

async function json<T>(url: string, token?: string): Promise<T> {
	const res = await get(url, token);
	if (res.status === 404) throw new Error(t("store.the_repository_was_not_found_or"));
	if (res.status === 403 || res.status === 429) throw new Error(t("store.the_git_host_is_rate_limiting"));
	if (!res.ok) throw new Error(t("store.the_git_host_answered", res.status));
	return res.json() as Promise<T>;
}

export async function listTags(repo: Repo): Promise<Tag[]> {
	let tags: Tag[];
	if (repo.host === "github") {
		const [raw, rels] = await Promise.all([
			json<{ name: string; commit: { sha: string } }[]>(`https://api.github.com/repos/${repo.path}/tags?per_page=100`, env.githubToken),
			json<{ tag_name: string; body: string | null; published_at: string | null; draft: boolean }[]>(
				`https://api.github.com/repos/${repo.path}/releases?per_page=100`,
				env.githubToken
			).catch(() => []),
		]);
		const notes = new Map(rels.filter((r) => !r.draft).map((r) => [r.tag_name, r]));
		tags = raw.map((t) => ({ name: t.name, sha: t.commit.sha, date: notes.get(t.name)?.published_at ?? undefined, notes: notes.get(t.name)?.body ?? "" }));
	} else {
		const raw = await json<{ name: string; commit: { id: string; committed_date: string }; release: { description: string } | null }[]>(
			`https://gitlab.com/api/v4/projects/${encodeURIComponent(repo.path)}/repository/tags?per_page=100`,
			env.gitlabToken
		);
		tags = raw.map((t) => ({ name: t.name, sha: t.commit.id, date: t.commit.committed_date, notes: t.release?.description ?? "" }));
	}
	return tags.filter((t) => VERSION.test(t.name));
}

export async function tagDate(repo: Repo, tag: Tag): Promise<Date> {
	if (tag.date) return new Date(tag.date);
	if (repo.host === "github" && tag.sha) {
		const c = await json<{ commit: { committer: { date: string } } }>(`https://api.github.com/repos/${repo.path}/commits/${tag.sha}`, env.githubToken).catch(() => null);
		if (c) return new Date(c.commit.committer.date);
	}
	return new Date();
}

// With the commit the tag pointed at, the file read is the one that commit holds, wherever the tag goes later.
const raw = (repo: Repo, tag: string, file: string, sha?: string | null) =>
	repo.host === "github"
		? `https://raw.githubusercontent.com/${repo.path}/${sha && SHA.test(sha) ? sha : `refs/tags/${encodeURIComponent(tag)}`}/${file}`
		: `https://gitlab.com/${repo.path}/-/raw/${sha && SHA.test(sha) ? sha : encodeURIComponent(tag)}/${file}`;

export async function hasFile(repo: Repo, tag: string, file: string) {
	const res = await get(raw(repo, tag, file));
	return res.ok;
}

/** Reads dashhub.json at a tag. Returns the problem as a sentence when it is missing or wrong. */
export async function readManifest(repo: Repo, tag: string, slug: string, sha?: string | null): Promise<Manifest | string> {
	const res = await get(raw(repo, tag, "dashhub.json", sha));
	if (!res.ok) return `${tag}: no dashhub.json at the root of the repository.`;
	let data: Partial<Manifest> | null;
	try {
		data = JSON.parse((await bounded(res, 64 * 1024))?.replace(/^\uFEFF/, "") ?? "");
	} catch {
		return `${tag}: dashhub.json is not valid JSON.`;
	}
	if (data?.id !== slug) return `${tag}: the id in dashhub.json is "${data?.id ?? ""}", it must be "${slug}".`;
	if (typeof data.dashhub !== "string" || !VERSION.test(data.dashhub)) return t("store.dashhub_json_needs_a_version", tag);
	return { id: data.id, dashhub: data.dashhub.replace(/^v/, "") };
}

/** Throws a sentence when the repository is missing or not public. Returns its default branch and the id its host gave it,
 * which stays the same through a rename and changes when someone else creates a repository at the same address. */
export async function describe(repo: Repo): Promise<{ branch: string; id: string }> {
	if (repo.host === "github") {
		const r = await json<{ id: number; private: boolean; default_branch: string }>(`https://api.github.com/repos/${repo.path}`, env.githubToken);
		if (r.private) throw new Error(t("store.this_repository_is_private_make_it"));
		return { branch: r.default_branch, id: `github:${r.id}` };
	}
	const r = await json<{ id: number; visibility?: string; default_branch: string }>(`https://gitlab.com/api/v4/projects/${encodeURIComponent(repo.path)}`, env.gitlabToken);
	if (r.visibility && r.visibility !== "public") throw new Error(t("store.this_repository_is_private_make_it"));
	return { branch: r.default_branch, id: `gitlab:${r.id}` };
}

export const checkPublic = async (repo: Repo) => (await describe(repo)).branch;

export async function listFiles(repo: Repo, ref: string): Promise<string[]> {
	if (repo.host === "github") {
		const r = await json<{ tree: { path: string; type: string }[] }>(
			`https://api.github.com/repos/${repo.path}/git/trees/${encodeURIComponent(ref)}?recursive=1`,
			env.githubToken
		);
		return r.tree.filter((t) => t.type === "blob").map((t) => t.path);
	}
	const r = await json<{ path: string; type: string }[]>(
		`https://gitlab.com/api/v4/projects/${encodeURIComponent(repo.path)}/repository/tree?ref=${encodeURIComponent(ref)}&recursive=true&per_page=100`,
		env.gitlabToken
	);
	return r.filter((t) => t.type === "blob").map((t) => t.path);
}

export async function readText(repo: Repo, ref: string, file: string, limit: number) {
	const path = file.split("/").map(encodeURIComponent).join("/");
	const url =
		repo.host === "github"
			? `https://raw.githubusercontent.com/${repo.path}/${encodeURIComponent(ref)}/${path}`
			: `https://gitlab.com/${repo.path}/-/raw/${encodeURIComponent(ref)}/${path}`;
	const res = await get(url);
	return res.ok ? bounded(res, limit) : null;
}
