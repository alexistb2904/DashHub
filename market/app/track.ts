import { useEffect } from "react";

type Props = Record<string, string>;
declare global {
	interface Window {
		__RYBBIT_OPTOUT__?: boolean;
		rybbit?: { event: (name: string, props?: Props) => void };
	}
}

/** Runs before Rybbit's deferred script: honors the browser's signals, and erases the unused id that script stores. The privacy policy describes both. */
export const PRIVACY_SCRIPT = `if(navigator.globalPrivacyControl||navigator.doNotTrack==="1")window.__RYBBIT_OPTOUT__=true;addEventListener("load",()=>{try{localStorage.removeItem("rybbit-visitor-id")}catch{}});`;

/** Custom Rybbit events. They carry the extension name and never anything about the person. */
export const track = (name: string, props?: Props) => window.rybbit?.event(name, props);

const props = (el: HTMLElement) => {
	const out: Props = {};
	for (const [k, v] of Object.entries(el.dataset)) if (k.startsWith("track") && k !== "track" && k !== "trackField" && v) out[k.slice(5).toLowerCase()] = v;
	return out;
};

/**
 * Elements and forms with data-track="event_name" send that event when clicked or submitted.
 * data-track-extension="slug" adds a property.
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
			const extra: Props = form.dataset.trackField ? { value: String(new FormData(form).get(form.dataset.trackField) ?? "").slice(0, 60) } : {};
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
