export type Repo = { host: "github" | "gitlab"; path: string; url: string };

export const SHA = /^[0-9a-f]{40,64}$/;

/** The text of an answer, or null once it grows past the limit. The size header alone can be missing or wrong. */
export async function bounded(res: Response, limit: number) {
	if (Number(res.headers.get("content-length") ?? 0) > limit) return null;
	const chunks: Uint8Array[] = [];
	let size = 0;
	for await (const chunk of res.body ?? []) {
		size += chunk.length;
		if (size > limit) return null;
		chunks.push(chunk);
	}
	return Buffer.concat(chunks).toString("utf8");
}

/** The archive of a release: of the commit recorded for it when there is one, so moving the tag changes nothing. */
export function archiveUrl(repo: Repo, tag: string, sha?: string | null) {
	const ref = sha && SHA.test(sha) ? sha : null;
	if (repo.host === "github") return `https://codeload.github.com/${repo.path}/zip/${ref ?? `refs/tags/${encodeURIComponent(tag)}`}`;
	const name = repo.path.split("/").pop()!;
	return `https://gitlab.com/${repo.path}/-/archive/${ref ?? encodeURIComponent(tag)}/${name}-${ref ?? encodeURIComponent(tag)}.zip`;
}
