const MAX = 2000;
const store = new Map<string, { at: number; value: Promise<unknown> }>();

export function cached<T>(key: string, ms: number, load: () => Promise<T>): Promise<T> {
	const hit = store.get(key);
	if (hit && Date.now() - hit.at < ms) return hit.value as Promise<T>;
	if (store.size >= MAX) store.clear();
	const value = load();
	store.set(key, { at: Date.now(), value });
	value.catch(() => store.delete(key));
	return value;
}

export const forget = (prefix: string) => [...store.keys()].forEach((k) => k.startsWith(prefix) && store.delete(k));

const hits = new Map<string, { at: number; n: number }>();

// The proxy appends the real address last, earlier entries come from the client.
const ipOf = (request: Request) => request.headers.get("x-forwarded-for")?.split(",").pop()?.trim() || "local";

export const limited = (request: Request, bucket: string, max: number, ms = 60_000) => limitedKey(`${bucket}:${ipOf(request)}`, max, ms);

export function limitedKey(key: string, max: number, ms = 60_000) {
	const now = Date.now();
	const hit = hits.get(key);
	if (!hit || now - hit.at > ms) {
		if (hits.size >= MAX * 5) hits.clear();
		hits.set(key, { at: now, n: 1 });
		return false;
	}
	return ++hit.n > max;
}

export const tooMany = () =>
	new Response(JSON.stringify({ error: "rate_limited" }), {
		status: 429,
		headers: { "content-type": "application/json; charset=utf-8", "retry-after": "60", "access-control-allow-origin": "*" },
	});
