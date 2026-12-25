import { useState } from "preact/hooks";

function read(key: string): string[] {
	try {
		const v = JSON.parse(localStorage.getItem(key) ?? "[]");
		return Array.isArray(v) ? v : [];
	} catch {
		return [];
	}
}

/** A list kept in this browser, such as the favorites. */
export function useStored(key: string) {
	const [list, setList] = useState(() => read(key));
	const save = (next: string[]) => {
		localStorage.setItem(key, JSON.stringify(next));
		setList(next);
	};
	return [list, save] as const;
}
