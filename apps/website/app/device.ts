export type Os = "windows" | "mac" | "linux" | "android" | "ios";

export function osOf(ua: string): Os | null {
	if (/android/i.test(ua)) return "android";
	if (/iphone|ipad|ipod/i.test(ua)) return "ios";
	if (/windows/i.test(ua)) return "windows";
	if (/macintosh|mac os/i.test(ua)) return "mac";
	return /linux|x11/i.test(ua) ? "linux" : null;
}

export const isPhone = (os: Os | null) => os === "android" || os === "ios";

/** Apps such as Reddit open links in their own browser, which can drop a file download without a word. */
export const inAndroidApp = (ua: string) => /android.*; wv\)/i.test(ua);

/** In the browser only: an iPad says it is a Mac, and Chrome on a large Android tablet says it is a Linux PC. */
export function deviceOs() {
	const os = osOf(navigator.userAgent);
	if (navigator.maxTouchPoints < 2) return os;
	if (os === "mac") return "ios";
	return os === "linux" && matchMedia("(pointer: coarse)").matches ? "android" : os;
}
