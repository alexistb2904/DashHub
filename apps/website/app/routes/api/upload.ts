import { and, count, eq, gt } from "drizzle-orm";
import { getUser } from "../../../server/accounts/auth";
import { db, uploads } from "../../../server/db";
import { MAX_UPLOAD, Refused, compress, storePicture, storeSvg } from "../../../server/pictures/imgur";
import { MAX_SVG } from "../../../server/pictures/svg";
import type { Route } from "./+types/upload";

const reply = (body: object, status = 200) => Response.json(body, { status, headers: { "cache-control": "no-store" } });

const MAX_ACTIVE = 4;
const active = new Map<number, number>();

export async function action({ request }: Route.ActionArgs) {
	const user = await getUser(request);
	if (!user) return reply({ error: "Sign in again, your session ended." }, 401);
	// Each upload holds up to 40 MB while it waits its turn, so one account can't queue them without end.
	const mine = active.get(user.id) ?? 0;
	if (mine >= MAX_ACTIVE) return reply({ error: "Your other pictures are still uploading. Try again when they're done." }, 429);
	active.set(user.id, mine + 1);
	try {
		return await receive(request, user);
	} finally {
		const left = (active.get(user.id) ?? 1) - 1;
		if (left) active.set(user.id, left);
		else active.delete(user.id);
	}
}

async function receive(request: Request, user: { id: number }) {
	if (Number(request.headers.get("content-length") ?? 0) > MAX_UPLOAD + 64 * 1024) return reply({ error: "That file is over 10 MB." }, 413);
	const [{ recent }] = await db
		.select({ recent: count() })
		.from(uploads)
		.where(and(eq(uploads.userId, user.id), gt(uploads.createdAt, new Date(Date.now() - 60 * 60_000))));
	if (recent >= 40) return reply({ error: "That's a lot of uploads in an hour. Try again later." }, 429);
	// The size header can be missing, so the body is counted while it is read.
	const chunks: Uint8Array[] = [];
	let size = 0;
	for await (const chunk of request.body ?? []) {
		size += chunk.length;
		if (size > MAX_UPLOAD + 64 * 1024) return reply({ error: "That file is over 10 MB." }, 413);
		chunks.push(chunk);
	}
	const sent = new Request(request.url, { method: "POST", headers: { "content-type": request.headers.get("content-type") ?? "" }, body: Buffer.concat(chunks) });
	const file = (await sent.formData().catch(() => null))?.get("image");
	if (!(file instanceof File) || !file.size) return reply({ error: "Choose a picture to upload." }, 400);
	if (file.type === "image/svg+xml" || /\.svg$/i.test(file.name)) {
		if (file.size > MAX_SVG) return reply({ error: "An SVG file can be 512 KB at most." }, 413);
		try {
			return reply({ url: await storeSvg(await file.text(), user.id) });
		} catch (e) {
			return reply({ error: (e as Error).message }, 415);
		}
	}
	if (file.size > MAX_UPLOAD) return reply({ error: "That file is over 10 MB." }, 413);
	let webp: Buffer;
	try {
		webp = await compress(Buffer.from(await file.arrayBuffer()));
	} catch (e) {
		return reply({ error: (e as Error).message }, 415);
	}
	try {
		return reply({ url: await storePicture(webp, user.id) });
	} catch (e) {
		console.error("Picture upload failed:", (e as Error).message);
		return reply({ error: e instanceof Refused ? e.message : "The site couldn't keep this picture. Try again in a minute, or paste a link instead." }, 424);
	}
}
