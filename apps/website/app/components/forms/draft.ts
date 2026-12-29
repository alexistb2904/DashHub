import { useCallback, useEffect, useState } from "react";
import { useLocation, useNavigation } from "react-router";

export function useDraft(key: string) {
	const [draft, setDraft] = useState<Record<string, string> | null>(null);
	const nav = useNavigation();
	const { pathname } = useLocation();

	useEffect(() => {
		try {
			setDraft(JSON.parse(localStorage.getItem(key) ?? "null"));
		} catch {}
	}, [key]);

	useEffect(() => {
		// An action that redirects elsewhere saved the form.
		if (nav.state === "loading" && nav.formMethod && nav.location.pathname !== pathname) localStorage.removeItem(key);
	}, [nav, pathname, key]);

	const ref = useCallback(
		(form: HTMLFormElement | null) => {
			if (!form) return;
			const save = () => {
				try {
					const values = [...new FormData(form)].filter(([, v]) => typeof v === "string");
					localStorage.setItem(key, JSON.stringify(Object.fromEntries(values)));
				} catch {}
			};
			// Picture and dependency fields only change hidden inputs, which fire no input event.
			const observer = new MutationObserver(save);
			observer.observe(form, { subtree: true, attributes: true, attributeFilter: ["value"] });
			form.addEventListener("input", save);
			form.addEventListener("change", save);
			return () => {
				observer.disconnect();
				form.removeEventListener("input", save);
				form.removeEventListener("change", save);
			};
		},
		[key]
	);

	const discard = useCallback(() => {
		localStorage.removeItem(key);
		setDraft(null);
	}, [key]);

	return { draft, ref, discard };
}
