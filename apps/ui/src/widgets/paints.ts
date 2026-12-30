import { plainColor } from "../core/theme.ts";

export const PALETTES: Record<string, string[]> = {
	vivid: ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263"],
	classic: ["#73bf69", "#f2cc0c", "#8ab8ff", "#ff780a", "#f2495c", "#5794f2", "#b877d9", "#96d98d"],
	soft: ["#8fb8ec", "#f0b08a", "#8fd0b5", "#e6cc85", "#e3a3c4", "#b5a9ee"],
	ocean: ["#2f8fd8", "#35b5b0", "#7cc4f0", "#4a6fd0", "#8fdcc8", "#5a8fa8"],
	sunset: ["#e8604c", "#f2a144", "#d9477f", "#f5c95c", "#a34a8c", "#f08a6c"],
	forest: ["#4a9c5d", "#a3b84a", "#2f7f78", "#d0b45c", "#7cc48a", "#8a7a4a"],
};

export type NamedColor = { name: string; color: string };
export type Step = { value: number | null; color: string };

const rowsIn = <T>(list: unknown) => (Array.isArray(list) ? list.filter((x) => x && typeof x === "object") : []) as T[];
const same = (a: unknown, b: string) =>
	String(a ?? "")
		.trim()
		.toLowerCase() === b.trim().toLowerCase();

export function paletteOf(palette: unknown): string[] {
	const list = Array.isArray(palette) ? palette : PALETTES[String(palette ?? "")];
	return Array.isArray(list) ? list.filter((c) => c && plainColor(c)) : [];
}

export const namedColor = (colors: unknown, name: string) => plainColor(rowsIn<NamedColor>(colors).find((c) => c.color && same(c.name, name))?.color);

export function colorOf(w: Record<string, any>, name: string, index: number): string | undefined {
	const list = paletteOf(w.palette);
	return namedColor(w.colors, name) ?? (list.length ? list[index % list.length] : undefined);
}

export const stepsOf = (steps: unknown) =>
	rowsIn<Step>(steps)
		.filter((s) => s.value !== null && String(s.value) !== "" && Number.isFinite(Number(s.value)) && s.color && plainColor(s.color))
		.map((s) => ({ value: Number(s.value), color: s.color }))
		.sort((a, b) => a.value - b.value);

export function stepColor(steps: unknown, value: number | null | undefined): string | undefined {
	if (value === null || value === undefined || !Number.isFinite(value)) return undefined;
	return stepsOf(steps)
		.filter((s) => value >= s.value)
		.pop()?.color;
}
