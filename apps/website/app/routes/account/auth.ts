import { redirect } from "react-router";
import { PROVIDERS, type Provider, cookie, enabled, newState, authorizeUrl, safeNext } from "../../../server/accounts/auth";
import type { Route } from "./+types/auth";

export async function loader({ params, request }: Route.LoaderArgs) {
	const p = params.provider as Provider;
	if (!PROVIDERS.includes(p) || !enabled(p)) throw new Response("Not found", { status: 404 });
	const state = newState();
	const next = safeNext(new URL(request.url).searchParams.get("next"));
	return redirect(authorizeUrl(p, state), {
		headers: [
			["Set-Cookie", cookie("oauth_state", state, 600)],
			["Set-Cookie", cookie("oauth_next", encodeURIComponent(next), 600)],
		],
	});
}
