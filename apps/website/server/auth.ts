import { createHash, randomBytes } from "node:crypto";
import { and, eq, gt, lt } from "drizzle-orm";
import { redirect } from "react-router";
import { type User, db, sessions, users } from "./db";
import { env } from "./env";
import { localPath } from "../app/i18n.ts";

export type Provider = "github" | "discord";
export const PROVIDERS: Provider[] = ["github", "discord"];
const DAY = 24 * 60 * 60 * 1000;
const SESSION_DAYS = 30;

const hash = (token: string) => createHash("sha256").update(token).digest("hex");
const secure = env.publicUrl.startsWith("https://");

export function cookie(name: string, value: string, maxAgeSeconds: number) {
	return `${name}=${value}; Path=/; HttpOnly; SameSite=Lax; Max-Age=${maxAgeSeconds}${secure ? "; Secure" : ""}`;
}

export function readCookie(request: Request, name: string) {
	const header = request.headers.get("cookie") ?? "";
	for (const part of header.split(/;\s*/)) {
		const i = part.indexOf("=");
		if (part.slice(0, i) === name) return decodeURIComponent(part.slice(i + 1));
	}
	return null;
}

export const enabled = (p: Provider) => !!env[p].id && !!env[p].secret;
const callback = (p: Provider) => `${env.publicUrl}/auth/${p}/callback`;

/** Only paths on this site, so a sign-in link can't send people elsewhere. */
export const safeNext = (next: string | null) => (next && /^\/(?!\/)[\w\-./?=&%#]*$/.test(next) ? next : "/account");

export function authorizeUrl(p: Provider, state: string) {
	if (p === "github") {
		const q = new URLSearchParams({ client_id: env.github.id, redirect_uri: callback(p), state, allow_signup: "true" });
		return `https://github.com/login/oauth/authorize?${q}`;
	}
	const q = new URLSearchParams({ client_id: env.discord.id, redirect_uri: callback(p), state, response_type: "code", scope: "identify", prompt: "none" });
	return `https://discord.com/oauth2/authorize?${q}`;
}

export function newState() {
	return randomBytes(24).toString("base64url");
}

type Profile = { id: string; login: string; avatar: string | null; url: string | null };

export async function fetchProfile(p: Provider, code: string): Promise<Profile> {
	const timeout = AbortSignal.timeout(10_000);
	if (p === "github") {
		const token = await fetch("https://github.com/login/oauth/access_token", {
			method: "POST",
			headers: { accept: "application/json", "content-type": "application/json" },
			body: JSON.stringify({ client_id: env.github.id, client_secret: env.github.secret, code, redirect_uri: callback(p) }),
			signal: timeout,
		}).then((r) => r.json() as Promise<{ access_token?: string }>);
		if (!token.access_token) throw new Error("GitHub refused the sign-in.");
		const u = await fetch("https://api.github.com/user", {
			headers: { authorization: `Bearer ${token.access_token}`, "user-agent": "dashhub-market" },
			signal: timeout,
		}).then((r) => r.json() as Promise<{ id: number; login: string; avatar_url: string; html_url: string }>);
		return { id: String(u.id), login: u.login, avatar: u.avatar_url, url: u.html_url };
	}
	const token = await fetch("https://discord.com/api/oauth2/token", {
		method: "POST",
		headers: { "content-type": "application/x-www-form-urlencoded" },
		body: new URLSearchParams({ client_id: env.discord.id, client_secret: env.discord.secret, grant_type: "authorization_code", code, redirect_uri: callback(p) }),
		signal: timeout,
	}).then((r) => r.json() as Promise<{ access_token?: string }>);
	if (!token.access_token) throw new Error("Discord refused the sign-in.");
	const u = await fetch("https://discord.com/api/users/@me", { headers: { authorization: `Bearer ${token.access_token}` }, signal: timeout }).then(
		(r) => r.json() as Promise<{ id: string; username: string; avatar: string | null }>
	);
	const avatar = u.avatar
		? `https://cdn.discordapp.com/avatars/${u.id}/${u.avatar}.png?size=128`
		: `https://cdn.discordapp.com/embed/avatars/${Number((BigInt(u.id) >> 22n) % 6n)}.png`;
	return { id: u.id, login: u.username, avatar, url: null };
}

export const USERNAME = /^[a-z0-9][a-z0-9_-]{1,29}$/;
/** Names that would pass for the site or its team in the comments. */
export const RESERVED = /^(dash[_-]?hub.*|(admin|administrator|mod|moderator|staff|support|official|system)\d*([_-].*)?)$/;

async function freeUsername(base: string) {
	const wanted =
		base
			.toLowerCase()
			.replace(/[^a-z0-9_-]/g, "")
			.replace(/^[_-]+/, "")
			.slice(0, 24) || "user";
	const clean = RESERVED.test(wanted) ? "user" : wanted;
	for (let i = 0; i < 50; i++) {
		const name = i ? `${clean}${i + 1}` : clean.length < 2 ? `${clean}1` : clean;
		const taken = await db.query.users.findFirst({ where: eq(users.username, name), columns: { id: true } });
		if (!taken) return name;
	}
	return `${clean}${randomBytes(3).toString("hex")}`;
}

export class Suspended extends Error {}

export async function signIn(p: Provider, profile: Profile) {
	const admin = env.admins.includes(`${p}:${profile.id}`);
	let user = await db.query.users.findFirst({ where: and(eq(users.provider, p), eq(users.providerId, profile.id)) });
	if (user) {
		[user] = await db
			.update(users)
			.set({ avatarUrl: profile.avatar, profileUrl: profile.url, ...(admin ? { role: "admin" as const } : {}) })
			.where(eq(users.id, user.id))
			.returning();
	} else {
		[user] = await db
			.insert(users)
			.values({
				provider: p,
				providerId: profile.id,
				username: await freeUsername(profile.login),
				avatarUrl: profile.avatar,
				profileUrl: profile.url,
				role: admin ? "admin" : "user",
			})
			.returning();
	}
	if (user.banned) throw new Suspended(user.banReason ?? "");
	const token = randomBytes(32).toString("base64url");
	await db.insert(sessions).values({ id: hash(token), userId: user.id, expiresAt: new Date(Date.now() + SESSION_DAYS * DAY) });
	return cookie("sid", token, SESSION_DAYS * 24 * 60 * 60);
}

export async function getUser(request: Request): Promise<User | null> {
	const token = readCookie(request, "sid");
	if (!token) return null;
	const row = await db
		.select({ user: users })
		.from(sessions)
		.innerJoin(users, eq(users.id, sessions.userId))
		.where(and(eq(sessions.id, hash(token)), gt(sessions.expiresAt, new Date())))
		.limit(1);
	const user = row[0]?.user;
	if (!user || user.banned) return null;
	if (!user.lastSeenAt || Date.now() - user.lastSeenAt.getTime() > 15 * 60_000)
		void db
			.update(users)
			.set({ lastSeenAt: new Date() })
			.where(eq(users.id, user.id))
			.catch(() => {});
	return user;
}

export const pruneSessions = () => db.delete(sessions).where(lt(sessions.expiresAt, new Date()));

export async function signOut(request: Request) {
	const token = readCookie(request, "sid");
	if (token) await db.delete(sessions).where(eq(sessions.id, hash(token)));
	return cookie("sid", "", 0);
}

export async function requireUser(request: Request) {
	const user = await getUser(request);
	if (!user) {
		const url = new URL(request.url);
		// Client navigations ask for /page.data (or /_root.data for the home page), not the page itself.
		url.searchParams.delete("_routes");
		const path = url.pathname.replace(/(\/_root)?\.data$/, "") || "/";
		throw redirect(localPath(`/login?next=${encodeURIComponent(path + url.search)}`));
	}
	return user;
}

export const canModerate = (u: User | null) => u?.role === "admin" || u?.role === "moderator";

export async function requireModerator(request: Request) {
	const user = await requireUser(request);
	if (!canModerate(user)) throw new Response("Not found", { status: 404 });
	return user;
}

export async function requireAdmin(request: Request) {
	const user = await requireUser(request);
	if (user.role !== "admin") throw new Response("Not found", { status: 404 });
	return user;
}

/** Only the accounts listed in ADMINS change webhooks or post changelogs, not admins promoted on the site. */
export const isOwner = (u: Pick<User, "provider" | "providerId">) => env.admins.includes(`${u.provider}:${u.providerId}`);

export async function requireOwner(request: Request) {
	const me = await requireAdmin(request);
	if (!isOwner(me)) throw new Response("Not found", { status: 404 });
	return me;
}
