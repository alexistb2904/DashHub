import { randomUUID } from "node:crypto";
import { and, eq, inArray, isNull, lt, notInArray, or } from "drizzle-orm";
import { db, extensions, uploads } from "./db";
import { env } from "./env";
import { imageAllowed } from "./markdown";
import { bounded } from "./repos";
import { MAX_SVG, cleanSvg } from "./svg";

export const MAX_UPLOAD = 5 * 1024 * 1024;
export const UPLOAD_TYPES = ["image/png", "image/jpeg", "image/webp", "image/gif"];
const API = "https://api.imgur.com/3/image";

export const uploadsEnabled = () => !!env.imgurClientId;

const auth = () => ({ authorization: `Client-ID ${env.imgurClientId}` });

export async function upload(file: File, userId: number) {
	const body = new FormData();
	body.set("image", file, file.name || "image");
	body.set("type", "file");
	const res = await fetch(API, { method: "POST", headers: auth(), body, signal: AbortSignal.timeout(30_000) });
	const json = (await res.json().catch(() => null)) as { data?: { link?: string; deletehash?: string; error?: string | { message?: string } } } | null;
	const link = json?.data?.link?.replace(/^http:/, "https:");
	if (!res.ok || !link || !json?.data?.deletehash) {
		const error = json?.data?.error;
		throw new Error(typeof error === "string" ? error : (error?.message ?? `Imgur answered ${res.status}.`));
	}
	await db.insert(uploads).values({ userId, url: link, deleteHash: json.data.deletehash });
	return link;
}

export const localSvg = (src: string) => src.startsWith(`${env.publicUrl}/svg/`);

/** Imgur won't take SVG files, so the site keeps them itself, cleaned of anything but the drawing. */
export async function storeSvg(source: string, userId: number) {
	const body = cleanSvg(source);
	if (!body) throw new Error("This file isn't an SVG picture the site can show.");
	const url = `${env.publicUrl}/svg/${randomUUID()}.svg`;
	await db.insert(uploads).values({ userId, url, deleteHash: "", body });
	return url;
}

/** SVG links from GitHub, GitLab or Discord are copied here once cleaned, so the site only shows SVG files it has checked. */
export async function importSvgs(urls: string[], userId: number) {
	const out: string[] = [];
	for (const url of urls) {
		if (localSvg(url) || !/\.svg$/i.test(new URL(url).pathname)) {
			out.push(url);
			continue;
		}
		const res = await fetch(url, { signal: AbortSignal.timeout(15_000) }).catch(() => null);
		if (!res?.ok || !imageAllowed(res.url)) throw new Error(`Couldn't download ${url}. Check that the link opens the SVG file.`);
		const svg = await bounded(res, MAX_SVG);
		if (svg === null) throw new Error(`${url} is over 512 KB.`);
		out.push(await storeSvg(svg, userId).catch((e: Error) => Promise.reject(new Error(`${url}: ${e.message}`))));
	}
	return out;
}

async function destroy(rows: { id: number; deleteHash: string }[]) {
	for (const row of rows) {
		if (!row.deleteHash) {
			await db.delete(uploads).where(eq(uploads.id, row.id));
			continue;
		}
		const res = await fetch(`${API}/${row.deleteHash}`, { method: "DELETE", headers: auth(), signal: AbortSignal.timeout(15_000) }).catch(() => null);
		// A picture Imgur already lost is gone either way. Anything else stays listed and is retried by the cleanup.
		if (res && (res.ok || res.status === 404)) await db.delete(uploads).where(eq(uploads.id, row.id));
	}
}

export async function keepUploads(owner: { extensionId: number } | { packId: number } | { shareId: number }, kept: string[]) {
	const column = "packId" in owner ? uploads.packId : "shareId" in owner ? uploads.shareId : uploads.extensionId;
	const id = "packId" in owner ? owner.packId : "shareId" in owner ? owner.shareId : owner.extensionId;
	if (kept.length)
		await db
			.update(uploads)
			.set(owner)
			.where(and(inArray(uploads.url, kept), isNull(uploads.extensionId), isNull(uploads.packId), isNull(uploads.shareId)));
	const dropped = await db
		.select({ id: uploads.id, deleteHash: uploads.deleteHash })
		.from(uploads)
		.where(and(eq(column, id), kept.length ? notInArray(uploads.url, kept) : undefined));
	await destroy(dropped);
}

export async function purgeUploads(opts: { extensionIds?: number[]; packIds?: number[]; shareIds?: number[]; userId?: number }) {
	const ids = opts.extensionIds ?? (opts.userId ? (await db.select({ id: extensions.id }).from(extensions).where(eq(extensions.authorId, opts.userId))).map((e) => e.id) : []);
	const filters = [
		ids.length ? inArray(uploads.extensionId, ids) : undefined,
		opts.packIds?.length ? inArray(uploads.packId, opts.packIds) : undefined,
		opts.shareIds?.length ? inArray(uploads.shareId, opts.shareIds) : undefined,
		opts.userId ? eq(uploads.userId, opts.userId) : undefined,
	].filter(Boolean);
	if (!filters.length) return;
	await destroy(
		await db
			.select({ id: uploads.id, deleteHash: uploads.deleteHash })
			.from(uploads)
			.where(or(...filters))
	);
}

export async function cleanUploads() {
	const dayAgo = new Date(Date.now() - 24 * 60 * 60 * 1000);
	await destroy(
		await db
			.select({ id: uploads.id, deleteHash: uploads.deleteHash })
			.from(uploads)
			.where(and(isNull(uploads.extensionId), isNull(uploads.packId), isNull(uploads.shareId), lt(uploads.createdAt, dayAgo), uploadsEnabled() ? undefined : eq(uploads.deleteHash, "")))
			.limit(50)
	);
}
