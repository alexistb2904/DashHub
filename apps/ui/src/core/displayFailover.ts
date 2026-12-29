const READY = "dashhub-display-ready-v1";
const MIN_RETRY_MS = 5000;
const MAX_RETRY_MS = 30000;

export function backupOrigin(value: unknown, current: string): string | null {
	if (typeof value !== "string") return null;
	try {
		const url = new URL(value);
		if (
			(url.protocol !== "http:" && url.protocol !== "https:") ||
			(current.startsWith("https:") && url.protocol !== "https:") ||
			url.origin === current ||
			url.username ||
			url.password ||
			url.pathname !== "/" ||
			url.search ||
			url.hash
		)
			return null;
		return url.origin;
	} catch {
		return null;
	}
}

export class DisplayFailover {
	private misses = 0;
	private epoch = 0;
	private origin: string | null = null;
	private navigating = false;

	configure(value: unknown, current: string) {
		const origin = backupOrigin(value, current);
		if (origin === this.origin) return;
		this.origin = origin;
		this.recovered();
	}

	get enabled() {
		return this.origin !== null;
	}

	get retryDelay() {
		return this.enabled && this.misses > 0 ? Math.min(MAX_RETRY_MS, MIN_RETRY_MS * 2 ** (this.misses - 1)) : null;
	}

	recovered() {
		this.misses = 0;
		this.epoch++;
	}

	async missed(visible: () => boolean, probe: (origin: string) => Promise<boolean>, navigate: (url: string) => void) {
		if (!this.origin || this.navigating || !visible()) return false;
		this.misses = Math.min(this.misses + 1, 4);
		if (this.misses < 2) return false;
		const origin = this.origin,
			epoch = this.epoch;
		const ready = await probe(origin).catch(() => false);
		if (!ready || epoch !== this.epoch || this.navigating || !visible()) return false;
		this.navigating = true;
		// Just the destination's dashboard URL; no query, fragment, credentials or pending actions from this display.
		navigate(origin + "/");
		return true;
	}
}

export async function probeBackup(origin: string, fetcher: typeof fetch = fetch) {
	const controller = new AbortController();
	const timer = setTimeout(() => controller.abort(), 4000);
	try {
		const response = await fetcher(origin + "/api/display-ready", {
			mode: "cors",
			credentials: "omit",
			redirect: "error",
			referrerPolicy: "no-referrer",
			cache: "no-store",
			signal: controller.signal,
		});
		return response.ok && (await response.text()) === READY;
	} catch {
		return false;
	} finally {
		clearTimeout(timer);
	}
}
