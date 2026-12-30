import { randomUUID } from "node:crypto";
import { mkdir, readFile, statfs, unlink, writeFile } from "node:fs/promises";
import { resolve } from "node:path";
import sharp from "sharp";
import { and, eq, inArray, isNull, lt, notInArray, or } from "drizzle-orm";
import { db, extensions, uploads } from "../db/index.ts";
import { env } from "../env.ts";
import { imageAllowed, localPicture } from "../markdown.ts";
import { bounded } from "../repositories/repos.ts";
import { MAX_SVG, cleanSvg } from "./svg.ts";
import { t } from "../../app/i18n.ts";

export const MAX_UPLOAD = 10 * 1024 * 1024;
const MAX_WEBP = 4 * 1024 * 1024;
const MAX_SIDE = 1920;
const MAX_FRAMES = 500;
const MAX_LOCAL = 200;
const MIN_FREE = 2 * 1024 ** 3;
const FORMATS = ["png", "jpeg", "webp", "gif", "avif"];
const API = "https://api.imgur.com/3/image";
const DIR = resolve(env.uploadDir);
const LOCAL = /^[0-9a-f-]{36}\.webp$/;

// A file is read by what it holds, not by its name or type, so every other decoder is off: SVG, PDF, TIFF and the rest never run.
sharp.block({ operation: ["VipsForeignLoad"] });
sharp.unblock({ operation: ["VipsForeignLoadPng", "VipsForeignLoadJpeg", "VipsForeignLoadWebp", "VipsForeignLoadNsgif", "VipsForeignLoadHeif"] });

/** Shown to the person as written. Any other error may carry a path or a query, so it only goes to the log. */
export class Refused extends Error {}

let busy = 0;
const waiting: (() => void)[] = [];

/** sharp shares four threads with every file read and DNS lookup of the site, so only two pictures are worked on at a time. */
export async function inTurn<T>(work: () => Promise<T>) {
	if (busy >= 2) await new Promise<void>((go) => waiting.push(go));
	else busy++;
	try {
		return await work();
	} finally {
		const next = waiting.shift();
		if (next) next();
		else busy--;
	}
}

export const compress = (input: Buffer) => inTurn(() => shrink(input));

/** Every picture is shrunk to WebP first, so Imgur and the disk only ever get small files. */
async function shrink(input: Buffer) {
	const image = sharp(input, { animated: true, limitInputPixels: 50_000_000 });
	const meta = await image.metadata().catch((e: Error) => {
		if (/pixel limit/i.test(e.message)) throw new Error(t("store.this_picture_is_too_large_keep"));
		return null;
	});
	// sharp calls AVIF "heif", as it does HEIC, which browsers can't show.
	const format = meta?.format === "heif" && meta.compression === "av1" ? "avif" : meta?.format;
	if (!meta || !format || !FORMATS.includes(format)) throw new Error(t("store.use_a_png_jpeg_webp_gif"));
	// A tiny file can hold 100,000 one pixel frames, which pass the pixel limit and take minutes to encode.
	if ((meta.pages ?? 1) > MAX_FRAMES) throw new Error(t("store.this_animation_has_too_many_frames", MAX_FRAMES));
	const out = await image
		.rotate()
		.resize({ width: MAX_SIDE, height: MAX_SIDE, fit: "inside", withoutEnlargement: true })
		.webp({ quality: 80, effort: 4 })
		.timeout({ seconds: 20 })
		.toBuffer()
		.catch(() => null);
	if (!out) throw new Error(t("store.this_picture_couldnt_be_read_try"));
	if (out.length > MAX_WEBP) throw new Error(t("store.this_picture_is_still_over_4"));
	return out;
}

let imgurPausedUntil = 0;

export async function storePicture(webp: Buffer, userId: number) {
	if (env.imgurClientId && Date.now() > imgurPausedUntil)
		try {
			return await upload(new File([new Uint8Array(webp)], "image.webp", { type: "image/webp" }), userId);
		} catch (e) {
			imgurPausedUntil = Date.now() + 15 * 60_000;
			console.error("Imgur upload failed, keeping pictures on this server for 15 minutes:", (e as Error).message);
		}
	return storeLocal(webp, userId);
}

/** Only the pictures the site keeps itself have no delete hash. */
async function checkRoom(userId: number) {
	const kept = await db.$count(uploads, and(eq(uploads.userId, userId), eq(uploads.deleteHash, "")));
	if (kept >= MAX_LOCAL) throw new Refused(t("store.youve_uploaded_a_lot_of_pictures"));
}

async function storeLocal(webp: Buffer, userId: number) {
	await checkRoom(userId);
	await mkdir(DIR, { recursive: true });
	const disk = await statfs(DIR);
	if (disk.bavail * disk.bsize < MIN_FREE) throw new Refused(t("store.the_site_is_short_on_space"));
	const file = `${randomUUID()}.webp`;
	await writeFile(resolve(DIR, file), webp, { flag: "wx" });
	const url = `${env.publicUrl}/img/${file}`;
	await db
		.insert(uploads)
		.values({ userId, url, deleteHash: "" })
		.catch(async (e: Error) => {
			await unlink(resolve(DIR, file)).catch(() => undefined);
			throw e;
		});
	return url;
}

export const readLocal = (file: string) => (LOCAL.test(file) ? readFile(resolve(DIR, file)).catch(() => null) : Promise.resolve(null));

const localFile = (url: string) => {
	const file = url.startsWith(`${env.publicUrl}/img/`) ? url.slice(`${env.publicUrl}/img/`.length) : "";
	return LOCAL.test(file) ? resolve(DIR, file) : null;
};

const auth = () => ({ authorization: `Client-ID ${env.imgurClientId}` });

export async function upload(file: File, userId: number) {
	const body = new FormData();
	body.set("image", file, file.name || "image");
	body.set("type", "file");
	const res = await fetch(API, { method: "POST", headers: auth(), body, signal: AbortSignal.timeout(15_000) });
	const json = (await res.json().catch(() => null)) as { data?: { link?: string; deletehash?: string; error?: string | { message?: string } } } | null;
	const link = json?.data?.link?.replace(/^http:/, "https:");
	if (!res.ok || !link || !json?.data?.deletehash) {
		const error = json?.data?.error;
		throw new Error(typeof error === "string" ? error : (error?.message ?? t("store.imgur_answered", res.status)));
	}
	await db.insert(uploads).values({ userId, url: link, deleteHash: json.data.deletehash });
	return link;
}

/** Imgur won't take SVG files, so the site keeps them itself, cleaned of anything but the drawing. */
export async function storeSvg(source: string, userId: number) {
	const body = cleanSvg(source);
	if (!body) throw new Error(t("store.this_file_isnt_an_svg_picture"));
	await checkRoom(userId);
	const url = `${env.publicUrl}/svg/${randomUUID()}.svg`;
	await db.insert(uploads).values({ userId, url, deleteHash: "", body });
	return url;
}

/** SVG links from GitHub, GitLab or Discord are copied here once cleaned, so the site only shows SVG files it has checked. */
export async function importSvgs(urls: string[], userId: number) {
	const out: string[] = [];
	for (const url of urls) {
		if (localPicture(url) || !/\.svg$/i.test(new URL(url).pathname)) {
			out.push(url);
			continue;
		}
		const res = await fetch(url, { signal: AbortSignal.timeout(15_000) }).catch(() => null);
		if (!res?.ok || !imageAllowed(res.url)) throw new Error(t("store.couldnt_download_check_that_the_link", url));
		const svg = await bounded(res, MAX_SVG);
		if (svg === null) throw new Error(`${url} is over 512 KB.`);
		out.push(await storeSvg(svg, userId).catch((e: Error) => Promise.reject(new Error(`${url}: ${e.message}`))));
	}
	return out;
}

async function destroy(rows: { id: number; url: string; deleteHash: string }[]) {
	for (const row of rows) {
		if (!row.deleteHash) {
			const file = localFile(row.url);
			if (file) await unlink(file).catch((e: NodeJS.ErrnoException) => e.code === "ENOENT" || console.error("Couldn't delete a picture:", e.message));
			await db.delete(uploads).where(eq(uploads.id, row.id));
			continue;
		}
		const res = await fetch(`${API}/${row.deleteHash}`, { method: "DELETE", headers: auth(), signal: AbortSignal.timeout(15_000) }).catch(() => null);
		// A picture Imgur already lost is gone either way. Anything else stays listed and is retried by the cleanup.
		if (res && (res.ok || res.status === 404)) await db.delete(uploads).where(eq(uploads.id, row.id));
	}
}

export async function keepUploads(owner: { extensionId: number } | { packId: number } | { shareId: number }, kept: string[], userId: number) {
	const column = "packId" in owner ? uploads.packId : "shareId" in owner ? uploads.shareId : uploads.extensionId;
	const id = "packId" in owner ? owner.packId : "shareId" in owner ? owner.shareId : owner.extensionId;
	if (kept.length)
		await db
			.update(uploads)
			.set(owner)
			.where(and(inArray(uploads.url, kept), eq(uploads.userId, userId), isNull(uploads.extensionId), isNull(uploads.packId), isNull(uploads.shareId)));
	const dropped = await db
		.select({ id: uploads.id, url: uploads.url, deleteHash: uploads.deleteHash })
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
			.select({ id: uploads.id, url: uploads.url, deleteHash: uploads.deleteHash })
			.from(uploads)
			.where(or(...filters))
	);
}

export async function cleanUploads() {
	const dayAgo = new Date(Date.now() - 24 * 60 * 60 * 1000);
	await destroy(
		await db
			.select({ id: uploads.id, url: uploads.url, deleteHash: uploads.deleteHash })
			.from(uploads)
			.where(and(isNull(uploads.extensionId), isNull(uploads.packId), isNull(uploads.shareId), lt(uploads.createdAt, dayAgo)))
			.limit(50)
	);
}
