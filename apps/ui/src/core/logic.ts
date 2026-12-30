// Reads paths, tests conditions and fills templates on the screens, as apps/server/dashhub/core/logic.py does on the PC.

export type State = Record<string, any>;

export function resolve(state: any, path: string): any {
	let node = state;
	for (const part of String(path).split(".")) {
		if (node == null) return undefined;
		node = node[part];
	}
	return node;
}

export function pathOf(template: string, params: Record<string, any>): string[] {
	return template.split(".").map((seg) =>
		seg.replace(/\{(\w+)(?:\|(\w+))?\}/g, (_, key, filter) => {
			const value = String(params[key] ?? "");
			return filter === "lower" ? value.toLowerCase() : value;
		})
	);
}

// A widget saved without a field (catalogue pages) reads the same default the plugin acts with.
export const withDefaults = (fields: { key: string; default?: any }[] | undefined, params: Record<string, any>) => ({
	...Object.fromEntries((fields ?? []).map((f) => [f.key, f.default])),
	...params,
});

export function lookup(state: any, template: string, params: Record<string, any>): any {
	let node = state;
	for (const seg of pathOf(template, params)) {
		if (node == null) return undefined;
		node = node[seg];
	}
	return node;
}

/** Where the state says whether an app is open. */
export const OPEN_APP = "system.open.";
export const openApp = (name: string) => OPEN_APP + name.trim().toLowerCase().split(/[/\\]/).pop()!.replace(APP_SUFFIX, "").replaceAll(".", "_");

const APP_SUFFIX = /\.(exe|app)$/;
const num = (v: any) => (v === null || v === undefined || v === "" || isNaN(Number(v)) ? null : Number(v));

export function test(state: State, path: string, op: string, value?: any): boolean {
	const v = resolve(state, path);
	if (typeof value === "string" && value.includes("{")) value = render(value, state);
	if (op === "true") return Boolean(v);
	if (op === "false") return !v;
	if (op === "contains")
		return String(v ?? "")
			.toLowerCase()
			.includes(String(value).toLowerCase());
	const a = num(v),
		b = num(value);
	if (op === "==" || op === "!=") {
		const text = (x: unknown) =>
			String(x)
				.toLowerCase()
				.replace(path === "system.focus" ? APP_SUFFIX : "", "");
		const same = a !== null && b !== null ? a === b : text(v) === text(value);
		return same === (op === "==");
	}
	if (a === null || b === null) return false;
	return ({ ">": a > b, "<": a < b, ">=": a >= b, "<=": a <= b } as Record<string, boolean>)[op] ?? false;
}

export type Cond = { path?: string; op?: string; value?: any; join?: "and" | "or"; link?: "and" | "or"; conds?: Cond[] };

// Each link ties a condition to the one before, and is checked before or. Same as test_all on the PC.
export function testAll(state: State, conds: Cond[], join?: string): boolean {
	const live = conds.filter((c) => !c.conds || c.conds.length);
	let found = false,
		run = true;
	live.forEach((c, i) => {
		if (i && (c.link ?? join) === "or") {
			found ||= run;
			run = true;
		}
		run &&= c.conds ? testAll(state, c.conds, c.join) : test(state, c.path ?? "", c.op ?? "true", c.value);
	});
	return live.length > 0 && (found || run);
}

export type LookStyle = { bg?: string; textColor?: string; iconColor?: string; accent?: string; opacity?: string; corners?: string };
export type Look = { name?: string; join?: "and" | "or"; conds: Cond[]; style: LookStyle };
export const LOOK_KEYS = ["bg", "textColor", "iconColor", "accent", "opacity", "corners"] as const;

// The first rule that holds dresses the widget, an empty value keeps the widget's own.
export const lookIndex = (looks: unknown, state: State) =>
	Array.isArray(looks) ? (looks as Look[]).findIndex((r) => r && Array.isArray(r.conds) && testAll(state, r.conds, r.join)) : -1;

export function lookOf<T extends Record<string, any>>(w: T, state: State): T {
	const rule = (w.looks as Look[] | undefined)?.[lookIndex(w.looks, state)];
	if (!rule?.style) return w;
	const style = Object.fromEntries(LOOK_KEYS.flatMap((k) => (rule.style[k] === undefined || rule.style[k] === "" ? [] : [[k, rule.style[k]]])));
	return { ...w, ...style };
}

export function render(template: string, state: State): string {
	return String(template ?? "").replace(/\{([\w.]+)(?:\s*([-+*/])\s*(\d+(?:\.\d+)?))?\}/g, (_, path, sign, by) => {
		const v = resolve(state, path);
		if (sign) {
			const a = num(v),
				b = Number(by);
			if (a === null || (sign === "/" && !b)) return "";
			return String(Number((sign === "+" ? a + b : sign === "-" ? a - b : sign === "*" ? a * b : a / b).toFixed(4)));
		}
		return v === null || v === undefined ? "" : String(v);
	});
}

export function listPaths(state: any, prefix = "", depth = 0, out: string[] = []): string[] {
	if (Array.isArray(state)) {
		if (state.length && prefix) out.push(prefix);
	} else if (state && typeof state === "object" && depth < 4) {
		const values = Object.values(state);
		if (depth && values.length > 1 && values.every((v) => typeof v === "number")) out.push(prefix);
		for (const key of Object.keys(state)) listPaths(state[key], prefix ? `${prefix}.${key}` : key, depth + 1, out);
	}
	return out;
}

export function paths(state: any, prefix = "", depth = 0, out: string[] = []): string[] {
	if (state && typeof state === "object" && !Array.isArray(state) && depth < 4) {
		for (const key of Object.keys(state)) paths(state[key], prefix ? `${prefix}.${key}` : key, depth + 1, out);
	} else if (prefix && !Array.isArray(state)) {
		out.push(prefix);
	}
	return out;
}
