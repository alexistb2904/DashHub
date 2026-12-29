export type KeyLabel = { text: string; pos?: string; size?: string; color?: string };

export const MAX_LABELS = 4;
export const LABEL_SPOTS = ["auto", "top", "middle", "bottom", "top-left", "top-right", "bottom-left", "bottom-right"];
export const LABEL_SIZES: Record<string, number> = { s: 0.8, m: 1, l: 1.3, xl: 1.7 };

type Source = { label?: string; labels?: KeyLabel[]; [key: string]: unknown };
type Override = { label?: string; [key: string]: unknown };

export function keyLabels(w: Source, rule?: Override | null): KeyLabel[] {
	const list = w.labels?.length ? w.labels.slice(0, MAX_LABELS).map((l, i) => (i ? l : { ...l, text: w.label ?? l.text })) : [{ text: w.label ?? "" }];
	return list.map((l, i) => {
		const over = rule?.[i ? `label${i + 1}` : "label"];
		return { ...l, text: (typeof over === "string" && over) || l.text || "" };
	});
}

export function storeLabels(list: KeyLabel[]): { label: string; labels: KeyLabel[] | undefined } {
	const kept = list.slice(0, MAX_LABELS);
	const plain = kept.length === 1 && !kept[0].pos && !kept[0].size && !kept[0].color;
	return { label: kept[0]?.text ?? "", labels: plain || !kept.length ? undefined : kept };
}
