import { resolve } from "../core/logic.ts";

export type Row = { label: string; value: number };

const pick = (item: any, key?: string) => (key ? resolve(item, key) : item);
const firstNumber = (item: object) => Object.values(item).find((v) => typeof v === "number");

const NAMES = ["name", "label", "title", "day", "date", "time"];

// A list of numbers, a list of objects (label key x, value key y) or an object of label: value all become rows.
export function rowsOf(data: unknown, x = "", y = ""): Row[] {
	if (Array.isArray(data)) {
		return data.map((item, i) => {
			if (item === null || typeof item !== "object") return { label: String(i + 1), value: Number(item) || 0 };
			return {
				label: String(x ? (pick(item, x) ?? "") : (NAMES.map((k) => item[k]).find((v) => typeof v === "string" && v) ?? i + 1)),
				value: Number(y ? pick(item, y) : firstNumber(item)) || 0,
			};
		});
	}
	if (data && typeof data === "object") {
		return Object.entries(data).map(([label, v]) => ({ label, value: Number(v && typeof v === "object" ? pick(v, y) : v) || 0 }));
	}
	return [];
}

export const keysOf = (text?: string) =>
	(text ?? "")
		.split(",")
		.map((k) => k.trim())
		.filter(Boolean);

export function itemKeys(data: unknown): string[] {
	const list = Array.isArray(data) ? data : data && typeof data === "object" ? Object.values(data) : [];
	const out = new Set<string>();
	for (const item of list.slice(0, 5)) {
		if (!item || typeof item !== "object" || Array.isArray(item)) continue;
		for (const [key, v] of Object.entries(item)) {
			if (v && typeof v === "object" && !Array.isArray(v)) for (const [sub, x] of Object.entries(v)) (x === null || typeof x !== "object") && out.add(`${key}.${sub}`);
			else if (v === null || typeof v !== "object") out.add(key);
		}
	}
	return [...out].slice(0, 60);
}

export function guess(data: unknown) {
	const list = Array.isArray(data) ? data : [];
	const keys = itemKeys(list);
	const name = NAMES.find((k) => keys.includes(k)) ?? "name";
	const value = keys.includes("value") ? "value" : (keys.find((k) => typeof resolve(list[0], k) === "number") ?? keys.find((k) => k !== name) ?? "value");
	return { name, value };
}

export type Table = { columns: { key: string; title: string }[]; rows: unknown[][] };

export function tableOf(data: unknown, columns: unknown, most: number): Table {
	const keyed = data && typeof data === "object" && !Array.isArray(data);
	const items: any[] = keyed ? Object.entries(data).map(([name, v]) => (v && typeof v === "object" ? { name, ...v } : { name, value: v })) : Array.isArray(data) ? data : [];
	const list = items.map((x) => (x && typeof x === "object" ? x : { value: x }));
	const picked = (Array.isArray(columns) ? columns : []).filter((c) => c?.key).map((c) => ({ key: String(c.key), title: String(c.title || c.key) }));
	const shown = picked.length
		? picked
		: itemKeys(list)
				.slice(0, 4)
				.map((key) => ({ key, title: key }));
	return { columns: shown, rows: list.slice(0, most).map((item) => shown.map((c) => resolve(item, c.key))) };
}

export function ticksOf(lo: number, hi: number, count = 3): number[] {
	const span = hi - lo || Math.abs(hi) || 1;
	const raw = span / count,
		size = 10 ** Math.floor(Math.log10(raw));
	const step = [1, 2, 2.5, 5, 10].map((n) => n * size).find((n) => n >= raw * 0.999)!;
	const first = Math.floor(lo / step + 1e-9),
		last = Math.max(Math.ceil(hi / step - 1e-9), first + 1);
	return Array.from({ length: last - first + 1 }, (_, i) => Number(((first + i) * step).toPrecision(12)));
}

type Point = [number, number];
const at = (n: number) => Math.round(n * 1000) / 1000;

/** An SVG path through the points, without its first move. Smooth never goes past a value (monotone cubic). */
export function curve(points: Point[], shape = "straight"): string {
	if (shape === "steps") {
		return points
			.slice(1)
			.map(([x, y]) => `H${at(x)}V${at(y)}`)
			.join("");
	}
	if (shape !== "smooth" || points.length < 3) {
		return points
			.slice(1)
			.map(([x, y]) => `L${at(x)} ${at(y)}`)
			.join("");
	}
	const slope = points.slice(1).map(([x, y], i) => (y - points[i][1]) / (x - points[i][0] || 1));
	const tangent = points.map((_, i) => {
		const a = slope[i - 1] ?? slope[i],
			b = slope[i] ?? slope[i - 1];
		return a * b <= 0 ? 0 : (2 * a * b) / (a + b);
	});
	return points
		.slice(1)
		.map(([x, y], i) => {
			const [x0, y0] = points[i],
				third = (x - x0) / 3;
			return `C${at(x0 + third)} ${at(y0 + tangent[i] * third)} ${at(x - third)} ${at(y - tangent[i + 1] * third)} ${at(x)} ${at(y)}`;
		})
		.join("");
}

export function runsOf(values: (number | null)[]): [number, number][] {
	const out: [number, number][] = [];
	values.forEach((v, i) => {
		if (v === null) return;
		if (i && values[i - 1] !== null) out[out.length - 1][1] = i;
		else out.push([i, i]);
	});
	return out;
}
