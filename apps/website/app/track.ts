import { useEffect } from "react";
import { bare } from "./i18n";

type Props = Record<string, string>;
declare global {
	interface Window {
		__RYBBIT_OPTOUT__?: boolean;
		rybbit?: { event: (name: string, props?: Props) => void };
	}
}

/** Runs before Rybbit's deferred script: honors the browser's signals, and erases the unused id that script stores. The privacy policy describes both. */
export const PRIVACY_SCRIPT = `if(navigator.globalPrivacyControl||navigator.doNotTrack==="1")window.__RYBBIT_OPTOUT__=true;addEventListener("load",()=>{try{localStorage.removeItem("rybbit-visitor-id")}catch{}});`;

/* A second press on the same download is the same download. The rest counts each time. */
const ONCE = new Set(["download_click", "install_command", "send_to_pc", "search_no_results"]);
const sent = new Set<string>();

/** Custom Rybbit events. They carry the extension name and never anything about the person. */
export function track(name: string, props?: Props) {
	if (ONCE.has(name)) {
		const key = name + JSON.stringify(props);
		if (sent.has(key)) return;
		sent.add(key);
	}
	if (window.rybbit) return window.rybbit.event(name, props);
	// On a slow connection people press before Rybbit's script is there.
	addEventListener("load", () => window.rybbit?.event(name, props), { once: true });
}

/** Counts a search that found nothing. Only for a search the person sent, never for words still being typed. */
export function useNoResults(where: string, words: string | false | null | undefined) {
	useEffect(() => {
		if (words) track("search_no_results", { value: words.toLowerCase().slice(0, 60), where });
	}, [where, words]);
}

const props = (el: HTMLElement) => {
	const out: Props = {};
	for (const [k, v] of Object.entries(el.dataset)) if (k.startsWith("track") && k !== "track" && k !== "trackField" && v) out[k.slice(5).toLowerCase()] = v;
	return out;
};

/**
 * Elements and forms with data-track="event_name" send that event when clicked or submitted.
 * data-track-extension="slug" adds a property.
 * An empty data-rybbit-event on a button keeps Rybbit from counting the same press again as a button click.
 */
export function useTracking() {
	useEffect(() => {
		const click = (e: MouseEvent) => {
			const el = (e.target as HTMLElement).closest<HTMLElement>("a[data-track], button[data-track]");
			if (el && !el.closest("form[data-track]")) track(el.dataset.track!, props(el));
		};
		const submit = (e: SubmitEvent) => {
			const form = e.target as HTMLFormElement;
			if (!form.dataset.track) return;
			const extra: Props = form.dataset.trackField
				? { value: String(new FormData(form).get(form.dataset.trackField) ?? "").slice(0, 60), where: bare(new URL(form.action).pathname).slice(1) }
				: {};
			track(form.dataset.track, { ...props(form), ...extra });
		};
		document.addEventListener("click", click, { capture: true });
		document.addEventListener("submit", submit, { capture: true });
		return () => {
			document.removeEventListener("click", click, { capture: true });
			document.removeEventListener("submit", submit, { capture: true });
		};
	}, []);
}
