import { randomBytes } from "node:crypto";
import { PassThrough } from "node:stream";
import { createReadableStreamFromReadable } from "@react-router/node";
import { isbot } from "isbot";
import type { RenderToPipeableStreamOptions } from "react-dom/server";
import { renderToPipeableStream } from "react-dom/server";
import type { EntryContext, HandleErrorFunction } from "react-router";
import { isRouteErrorResponse, ServerRouter } from "react-router";
import { env } from "../server/env";
import { init } from "../server/init";
import { movedPage } from "../server/old-domain";
import { AGENT_LINKS, markdownFor } from "../server/seo/seo";
import { bare } from "./i18n";
import { NonceContext } from "./nonce";

export const streamTimeout = 5_000;

init().catch((e) => {
	console.error("Startup failed", e);
	process.exit(1);
});

const IMG = [
	"'self'",
	"data:",
	"https://i.imgur.com",
	"https://raw.githubusercontent.com",
	"https://user-images.githubusercontent.com",
	"https://github.com",
	"https://gitlab.com",
	"https://cdn.discordapp.com",
	"https://media.discordapp.net",
	"https://avatars.githubusercontent.com",
	"https://i.ytimg.com",
	"https://*.githubusercontent.com",
];

export function securityHeaders(headers: Headers, nonce: string) {
	const rybbit = env.rybbitHost ? ` ${env.rybbitHost}` : "";
	headers.set(
		"Content-Security-Policy",
		[
			"default-src 'self'",
			`script-src 'self' 'nonce-${nonce}'${rybbit}`,
			"style-src 'self' 'unsafe-inline'",
			`img-src ${IMG.join(" ")}`,
			"media-src 'self'",
			"font-src 'self'",
			`connect-src 'self'${rybbit}`,
			"frame-src 'self' https://www.youtube-nocookie.com",
			"frame-ancestors 'self'",
			"base-uri 'self'",
			"form-action 'self' https://github.com https://discord.com",
			"object-src 'none'",
			"worker-src 'self' blob:",
		].join("; ")
	);
	headers.set("X-Content-Type-Options", "nosniff");
	headers.set("Referrer-Policy", "strict-origin-when-cross-origin");
	headers.set("Permissions-Policy", "camera=(), microphone=(), geolocation=()");
	if (env.production) headers.set("Strict-Transport-Security", "max-age=31536000; includeSubDomains");
}

export const handleError: HandleErrorFunction = (error, { request }) => {
	// The request log already has its line for a page that doesn't exist.
	if (isRouteErrorResponse(error) && error.status === 404) return;
	if (!request.signal.aborted) console.error(`${request.method} ${new URL(request.url).pathname} failed:`, error);
};

export default async function handleRequest(request: Request, status: number, headers: Headers, routerContext: EntryContext) {
	await init();
	const moved = status === 200 && movedPage(request);
	if (moved) return moved;
	const nonce = randomBytes(16).toString("base64");
	securityHeaders(headers, nonce);
	headers.set("Link", AGENT_LINKS);
	if (request.method.toUpperCase() === "HEAD") return new Response(null, { status, headers });
	const { pathname } = new URL(request.url);
	headers.append("Vary", pathname === "/" ? "Accept, Accept-Language, Cookie" : bare(pathname) === "/download" ? "Accept, User-Agent" : "Accept");
	const md = status === 200 && (await markdownFor(request));
	if (md) return md;

	return new Promise((resolve, reject) => {
		let shellRendered = false;
		const ua = request.headers.get("user-agent");
		const ready: keyof RenderToPipeableStreamOptions = (ua && isbot(ua)) || routerContext.isSpaMode ? "onAllReady" : "onShellReady";
		let timeoutId: ReturnType<typeof setTimeout> | undefined = setTimeout(() => abort(), streamTimeout + 1000);

		const { pipe, abort } = renderToPipeableStream(
			<NonceContext.Provider value={nonce}>
				<ServerRouter context={routerContext} url={request.url} nonce={nonce} />
			</NonceContext.Provider>,
			{
				nonce,
				[ready]() {
					shellRendered = true;
					const body = new PassThrough({
						final(cb) {
							clearTimeout(timeoutId);
							timeoutId = undefined;
							cb();
						},
					});
					headers.set("Content-Type", "text/html; charset=utf-8");
					pipe(body);
					resolve(new Response(createReadableStreamFromReadable(body), { headers, status }));
				},
				onShellError: reject,
				onError(error: unknown) {
					status = 500;
					if (shellRendered) console.error(error);
				},
			}
		);
	});
}
