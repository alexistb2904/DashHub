import { createHash, randomBytes } from "node:crypto";
import sharp from "sharp";

export const INBOX_SIZE = 60;
/** How many messages each side can add to one ticket. */
export const MAX_REPLIES = 20;
/** Apps up to 0.5.0 only know DashHub's replies, and refuse a ticket that has more than six. */
export const LEGACY_REPLIES = 6;
export const MAX_IMAGES = 2;
/** The apps refuse an answer over 4 MB. */
export const MAX_TICKET_IMAGES = 12;
export const MAX_UPLOAD_IMAGE = 2 * 1024 * 1024;
const MAX_ENCODED_IMAGE = 160 * 1024;
const MAX_PIXELS = 12_000_000;

// Shared by Postgres and the test, so only ASCII words: \y becomes \b in JavaScript.
export const QUESTION =
	"[?？؟]|\\y(" +
	[
		"able",
		"possible",
		"possibility",
		"would",
		"could",
		"can",
		"cannot",
		"how",
		"why",
		"when",
		"where",
		"will",
		"should",
		"is there",
		"are there",
		"please",
		"add",
		"wish",
		"need",
		"want",
		"help",
		"bug",
		"crash(es|ed)?",
		"broken",
		"fix",
		"issue",
		"problem",
		"error",
		"not working",
		"doesn[\u2019']?t",
		"comment",
		"pourquoi",
		"est[- ]ce",
		"peut",
		"pouvez",
		"pouvoir",
		"pourrait",
		"pourriez",
		"serait",
		"ajouter",
		"ajoutez",
		"svp",
		"bogue",
		"erreur",
		"marche pas",
	].join("|") +
	")\\y";

export const receipt = () => randomBytes(32).toString("base64url");
export const receiptHash = (value: unknown) => (typeof value === "string" && /^[A-Za-z0-9_-]{43}$/.test(value) ? createHash("sha256").update(value).digest("hex") : null);

export const replyBody = (status: number, content: unknown) =>
	Response.json(content, { status, headers: { "cache-control": "private, no-store", "x-content-type-options": "nosniff" } });

export function replyParts(raw: string, rawLinks: string) {
	const text = raw.trim();
	const links = [
		...new Set(
			rawLinks
				.split(/\r?\n/)
				.map((line) => line.trim())
				.filter(Boolean)
		),
	];
	if (text.length > 4000 || links.length > 8) return null;
	try {
		for (const link of links) {
			if (link.length > 600 || !/^https:\/\//i.test(link) || /\s/.test(link)) return null;
			const url = new URL(link);
			if (url.protocol !== "https:" || !url.hostname || url.username || url.password) return null;
		}
	} catch {
		return null;
	}
	return { text, links };
}

/** Decode the image rather than trusting its filename or MIME. Output has no metadata or remote URL. */
export async function feedbackImage(file: File) {
	if (!file.size || file.size > MAX_UPLOAD_IMAGE) return null;
	try {
		const image = sharp(Buffer.from(await file.arrayBuffer()), { limitInputPixels: MAX_PIXELS, failOn: "warning" });
		const meta = await image.metadata();
		if (!["jpeg", "png", "webp"].includes(meta.format ?? "") || (meta.pages ?? 1) !== 1) return null;
		for (const [width, quality] of [
			[1600, 76],
			[1280, 65],
			[960, 50],
		]) {
			const output = await image.clone().rotate().resize({ width, height: width, fit: "inside", withoutEnlargement: true }).webp({ quality }).toBuffer();
			if (output.length <= MAX_ENCODED_IMAGE) return output.toString("base64");
		}
	} catch {
		return null;
	}
	return null;
}

export async function boundedBody(request: Request, limit: number): Promise<Uint8Array<ArrayBuffer> | null> {
	if (Number(request.headers.get("content-length") ?? 0) > limit || !request.body) return null;
	const reader = request.body.getReader();
	const chunks: Uint8Array[] = [];
	let size = 0;
	try {
		for (;;) {
			const next = await reader.read();
			if (next.done) break;
			size += next.value.byteLength;
			if (size > limit) {
				void reader.cancel().catch(() => {});
				return null;
			}
			chunks.push(next.value);
		}
		const output = new Uint8Array(size);
		let offset = 0;
		for (const chunk of chunks) {
			output.set(chunk, offset);
			offset += chunk.byteLength;
		}
		return output;
	} finally {
		reader.releaseLock();
	}
}

const MAX_FORM = 2 * 1024 * 1024;

/** The fields of a form anyone signed in can send. `request.formData()` alone keeps a body of any size in memory. */
export async function boundedForm(request: Request) {
	const chunks: Uint8Array[] = [];
	let size = 0;
	// Read to the end even past the cap: leaving a body half read cuts the connection before the browser gets the answer.
	for await (const chunk of request.body ?? []) {
		size += chunk.length;
		if (size <= MAX_FORM) chunks.push(chunk);
	}
	if (size > MAX_FORM) throw new Response("Too large", { status: 413 });
	return new Response(Buffer.concat(chunks), { headers: { "content-type": request.headers.get("content-type") ?? "" } }).formData();
}

export async function boundedJson(request: Request, limit: number) {
	const body = await boundedBody(request, limit);
	if (!body) return null;
	try {
		return JSON.parse(new TextDecoder().decode(body));
	} catch {
		return null;
	}
}
