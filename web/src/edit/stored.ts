import { signal, type Signal } from "@preact/signals";

const lists = new Map<string, Signal<string[]>>();

function read(key: string): string[] {
	try {
		const v = JSON.parse(localStorage.getItem(key) ?? "[]");
		return Array.isArray(v) ? v : [];
	} catch {
		return [];
	}
}

/** A list kept in this browser, such as the favorites. Everything on screen that shows it follows a change. */
export function useStored(key: string) {
	const list = lists.get(key) ?? signal(read(key));
	lists.set(key, list);
	const save = (next: string[]) => {
		localStorage.setItem(key, JSON.stringify(next));
		list.value = next;
	};
	return [list.value, save] as const;
}
