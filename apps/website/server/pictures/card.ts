import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import { basename, resolve } from "node:path";
import sharp from "sharp";
import { shareImages } from "../../app/cover.ts";
import { lang } from "../../app/i18n.ts";
import { imageAllowed, localPicture, rawImage } from "../markdown.ts";
import { boundedBytes } from "../repositories/archive.ts";
import { MAX_UPLOAD, inTurn, readLocal } from "./imgur.ts";

/** Raise it when the card looks different, so the sites that kept the old picture ask for the new one. */
const DESIGN = 1;
const PUBLIC = resolve((import.meta as { env?: { PROD?: boolean } }).env?.PROD ? "build/client" : "public");
const FONT = resolve(PUBLIC, "og/GoogleSansFlex.ttf");

const HEIGHT = 630;
const LEFT = 56;
export const COLUMN = 460;
/** Where the picture goes, right of the text. */
const FRAME = { left: 564, top: 65, width: 580, height: 500 };
/** Where the title and the summary go, between the logo and the button. */
const TEXT = { top: 122, height: 360 };
const GAP = 26;
export const TITLE = { sizes: [64, 56, 48, 42, 36], height: 184, weight: "Bold", color: "#ffffff" };
export const SUMMARY = { sizes: [28, 25, 23], height: 150, weight: "", color: "#e3d6d4" };
const BUTTON = { sizes: [26, 22, 18], height: 40, weight: "Bold", color: "#ffffff" };
/** Under this a picture is an icon, which would be a blur in the frame. */
const MIN_SIDE = 240;

export type Listing = { slug: string; title: string; summary: string; images: string[]; youtubeId?: string | null };
type Style = { sizes: number[]; height: number; weight: string; color: string };

/** The address of a listing's card. It changes with what the card shows, so it can be kept forever. */
export function cardPath(kind: string, { slug, title, summary, images, youtubeId }: Listing) {
	const version = createHash("sha256")
		.update(JSON.stringify([DESIGN, title, summary, images, youtubeId ?? null]))
		.digest("hex")
		.slice(0, 12);
	return `/og/${lang()}/${kind}/${slug}/${version}.jpg`;
}

const markup = (text: string) => text.replace(/[&<>]/g, (c) => `&#${c.charCodeAt(0)};`);

const write = (text: string, size: number, { weight, color }: Omit<Style, "sizes" | "height">, wrap: "word" | "word-char") =>
	sharp({
		text: { text: `<span foreground="${color}">${markup(text)}</span>`, font: `Google Sans Flex ${weight} ${size}`, fontfile: FONT, width: COLUMN, dpi: 72, rgba: true, wrap },
	})
		.png()
		.toBuffer({ resolveWithObject: true });

/** The text at the largest size that fits its box. At the smallest one, a long word is broken and the end is cut. Null when there is nothing to see in it. */
export async function fit(raw: string, style: Style) {
	const text = raw
		.toWellFormed()
		.replace(/[\p{Cc}\s\ufffd]+/gu, " ")
		.trim();
	if (!/[^\s\p{C}]/u.test(text)) return null;
	for (const size of style.sizes) {
		const drawn = await write(text, size, style, "word");
		if (drawn.info.width <= COLUMN && drawn.info.height <= style.height) return drawn;
	}
	const letters = [...text];
	for (let kept = letters.length; ; kept = Math.floor(kept * 0.92)) {
		const cut = kept < letters.length ? `${letters.slice(0, kept).join("").trimEnd()}…` : text;
		const drawn = await write(cut, style.sizes.at(-1)!, style, "word-char");
		if ((drawn.info.width <= COLUMN && drawn.info.height <= style.height) || kept < 2) return drawn;
	}
}

/** A filled rectangle with round corners, drawn by hand because the SVG decoder is off. */
function rounded(width: number, height: number, radius: number, [r, g, b]: number[]) {
	const input = Buffer.alloc(width * height * 4);
	for (let y = 0, i = 0; y < height; y++)
		for (let x = 0; x < width; x++) {
			const dx = Math.max(radius - x - 0.5, x + 0.5 - (width - radius), 0);
			const dy = Math.max(radius - y - 0.5, y + 0.5 - (height - radius), 0);
			input[i++] = r;
			input[i++] = g;
			input[i++] = b;
			input[i++] = 255 * Math.min(Math.max(radius - Math.hypot(dx, dy) + 0.5, 0), 1);
		}
	return { input, raw: { width, height, channels: 4 as const } };
}

const open = (file: Buffer) => sharp(file, { limitInputPixels: 50_000_000 }).autoOrient();

/** The picture whole in its frame. Only a very long or very tall one is cropped, or it would be a thin strip. */
export async function framed(file: Buffer) {
	const { autoOrient: size } = await open(file).metadata();
	if (Math.max(size.width, size.height) < MIN_SIDE) return null;
	const ratio = Math.min(Math.max(size.width / size.height, 0.5), 2.4);
	const width = Math.round(Math.min(FRAME.width, FRAME.height * ratio));
	const height = Math.round(width / ratio);
	const input = await open(file)
		.resize({ width, height, fit: "cover", position: "top" })
		.flatten({ background: "#1d1617" })
		.composite([{ ...rounded(width, height, 20, [0, 0, 0]), blend: "dest-in" }])
		.png()
		.timeout({ seconds: 20 })
		.toBuffer();
	const left = FRAME.left + Math.round((FRAME.width - width) / 2);
	const top = FRAME.top + Math.round((FRAME.height - height) / 2);
	return [
		{ ...rounded(width + 6, height + 6, 23, [66, 38, 41]), left: left - 3, top: top - 3 },
		{ input, left, top },
	];
}

type Picture = Awaited<ReturnType<typeof framed>>;

/** The card every listing shares: logo, title, summary and button on the left, the picture on the right. */
export async function drawCard({ title, summary, button, picture }: { title: string; summary: string; button: string; picture: Picture }) {
	const [name, line, label] = await Promise.all([fit(title, TITLE), fit(summary, SUMMARY), fit(button, BUTTON)]);
	const texts = [name, line].filter((text) => text !== null);
	let top = TEXT.top + Math.round((TEXT.height - texts.reduce((sum, { info }) => sum + info.height, GAP * (texts.length - 1))) / 2);
	const pill = { width: label!.info.width + 56, height: 64, top: HEIGHT - 56 - 64 };
	return sharp(resolve(PUBLIC, "og/background.png"))
		.composite([
			...(picture ?? (await framed(await readFile(resolve(PUBLIC, "home/phone-1600.webp"))))!),
			...texts.map(({ data: input, info }) => {
				const at = { input, left: LEFT, top };
				top += info.height + GAP;
				return at;
			}),
			{ ...rounded(pill.width, pill.height, 32, [184, 50, 62]), left: LEFT, top: pill.top },
			{ input: label!.data, left: LEFT + 28, top: pill.top + Math.round((pill.height - label!.info.height) / 2) },
		])
		.jpeg({ quality: 86, mozjpeg: true })
		.toBuffer();
}

async function read(src: string): Promise<Buffer | null> {
	if (/^\/shots\/[\w-]+\.\w+$/.test(src)) return readFile(resolve(PUBLIC, src.slice(1)));
	if (localPicture(src)) return readLocal(basename(src));
	const video = src.startsWith("https://i.ytimg.com/vi/");
	if (!video && !imageAllowed(src)) return null;
	const res = await fetch(rawImage(src), { signal: AbortSignal.timeout(6000) });
	const file = res.ok ? await boundedBytes(res, MAX_UPLOAD) : null;
	// YouTube puts black bars above and under its thumbnails.
	return file && video ? inTurn(() => sharp(file).resize({ width: 480, height: 270, fit: "cover" }).png().toBuffer()) : file;
}

/** `whole` is false when a picture couldn't be fetched, so the card is only kept for a short time. */
export async function listingCard({ title, summary, images, youtubeId }: Listing, button: string) {
	let picture: Picture = null;
	let whole = true;
	for (const src of shareImages(images, youtubeId).slice(0, 3)) {
		const file = await read(src).catch(() => null);
		whole &&= !!file;
		picture = file && (await inTurn(() => framed(file)).catch(() => null));
		if (picture) break;
	}
	return { whole, body: await inTurn(() => drawCard({ title, summary, button, picture })) };
}
