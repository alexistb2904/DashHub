import { locale, t } from "../../i18n";
import { useState } from "react";

const join = (names: string[]) => new Intl.ListFormat(locale()).format(names);

export function useRequired() {
	const [missing, setMissing] = useState("");
	const onSubmit = (e: React.FormEvent<HTMLFormElement>) => {
		const empty = [...e.currentTarget.querySelectorAll<HTMLInputElement>("[required]")].filter((i) => !i.disabled && !i.value.trim());
		if (!empty.length) return setMissing("");
		e.preventDefault();
		empty[0].focus();
		setMissing(t("store.fill_in_first", join(empty.map((i) => i.closest(".field")?.querySelector("span")?.textContent ?? i.name))));
	};
	return { missing, onSubmit };
}
