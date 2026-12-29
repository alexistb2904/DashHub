import { redirect } from "react-router";
import { PROVIDERS, type Provider, Suspended, cookie, fetchProfile, readCookie, safeNext, signIn } from "../../../server/accounts/auth";
import type { Route } from "./+types/auth-callback";

export async function loader({ params, request }: Route.LoaderArgs) {
	const p = params.provider as Provider;
	if (!PROVIDERS.includes(p)) throw new Response("Not found", { status: 404 });
	const url = new URL(request.url);
	const code = url.searchParams.get("code");
	const state = url.searchParams.get("state");
	const clear: [string, string][] = [
		["Set-Cookie", cookie("oauth_state", "", 0)],
		["Set-Cookie", cookie("oauth_next", "", 0)],
	];
	if (!code || !state || state !== readCookie(request, "oauth_state")) return redirect("/login?error=state", { headers: clear });
	try {
		const session = await signIn(p, await fetchProfile(p, code));
		return redirect(safeNext(readCookie(request, "oauth_next")), { headers: [...clear, ["Set-Cookie", session]] });
	} catch (e) {
		if (!(e instanceof Suspended)) return redirect("/login?error=failed", { headers: clear });
		return redirect("/login?error=banned", { headers: [...clear, ["Set-Cookie", cookie("ban_reason", encodeURIComponent(e.message), 600)]] });
	}
}
