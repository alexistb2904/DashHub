import { computed } from "@preact/signals";
import { createContext } from "preact";
import { useContext, useRef, useState } from "preact/hooks";
import { locale, t } from "../../core/i18n";
import { listPaths, paths, resolve } from "../../core/logic";
import { plugins, state } from "../../core/store";
import { fuzzy } from "../search";
import { Select, type Option } from "../ui";
import { ago, DURATION, duration, isMoment } from "./time";

/** Inside an automation or a sequence, where a value of the run can be used. */
export const InMacro = createContext(false);
export const Near = createContext<string[]>([]);
export const nearOf = (node: unknown) => [
	...new Set(Array.from((JSON.stringify(node) ?? "").matchAll(/"(?:type|do|control|path)":"([a-z]\w*)|\{([a-z]\w*)\./g), (m) => m[1] ?? m[2])),
];
const RUN = ["run.time", "run.minute", "run.seconds", "run.count", "run.last_time", "run.last_seconds", "run.name", "loop.times", "loop.seconds"];
const runOptions = (): Option[] =>
	RUN.map((path) => {
		const { name } = groupOf(path.split(".")[0]);
		return { value: path, label: varLabel(path), sub: path, group: name, icon: "bolt", full: `${varLabel(path)} · ${name}` };
	});

const varNames = computed(() => {
	const out = new Map<string, string>();
	for (const p of plugins.value)
		for (const preset of p.presets ?? []) {
			const w = preset.widget ?? {};
			const one = typeof w.text === "string" && /^\{([\w.]+)\}\s*\S{0,3}$/.exec(w.text.trim());
			const path = one ? one[1] : typeof w.path === "string" ? w.path : "";
			if (path && !out.has(path)) out.set(path, w.label || preset.label);
		}
	return out;
});

const humanize = (key: string) => {
	const text = decodeURIComponent(key).replace(/[_-]+/g, " ").trim();
	return text.charAt(0).toUpperCase() + text.slice(1);
};

const word = (key: string, owner = "") => {
	const own = `logic.var_${owner}_${key.toLowerCase()}`;
	const name = `logic.var_${key.toLowerCase()}`;
	const known = t(own) !== own ? t(own) : t(name);
	return known === name ? humanize(key) : known;
};

const MONITORS = "windows_desktops";

const machineOf = (top: string): string | undefined => {
	const node = state.value[top];
	return (top === "server" || /^pc-[0-9a-f]{8}$/.test(top)) && node && typeof node === "object" && typeof node.name === "string" ? node.name : undefined;
};

export function varLabel(path: string): string {
	const named = varNames.value.get(path);
	if (named) return named;
	const parts = path.split(".");
	if (parts[0] === MONITORS && parts.length === 3) return `${state.value[MONITORS]?.[parts[1]]?.name ?? humanize(parts[1])} · ${word(parts[2], MONITORS)}`;
	if (parts[0] === "vars" && parts.length > 1) return parts.slice(1).join(".");
	if (parts[1] === "state" && parts.length > 2 && machineOf(parts[0])) return varLabel(parts.slice(2).join("."));
	return parts.length > 1
		? parts
				.slice(1)
				.map((k) => word(k, parts[0]))
				.join(" · ")
		: word(path);
}

function groupOf(top: string) {
	if (top === MONITORS) return { name: t("logic.var_group_windows_desktops"), icon: "monitor" };
	const ext = plugins.value.find((p) => p.id === top) ?? plugins.value.find((p) => top.startsWith(`${p.id}_`));
	if (ext) return { name: ext.name, icon: ext.icon };
	if (top === "vars") return { name: t("logic.your_variables") };
	const machine = machineOf(top);
	if (machine) return { name: machine, icon: top === "server" ? "cloud" : "computer" };
	const name = `logic.var_group_${top}`;
	return { name: t(name) === name ? humanize(top) : t(name) };
}

export function formatValue(v: unknown, path?: string): string {
	if (v === undefined || v === null || v === "") return t("editor.no_value");
	if (typeof v === "boolean") return t(v ? "logic.yes" : "logic.no");
	const last = path?.split(".").pop() ?? "";
	if (typeof v === "number" && path && isMoment(v)) return ago(v);
	if (typeof v === "number" && DURATION.test(last) && v >= 0) return duration(v);
	if (typeof v === "number") return v.toLocaleString(locale(), { maximumFractionDigits: 2 });
	if (Array.isArray(v)) return t("logic.n_items", { n: v.length });
	const text = typeof v === "object" ? JSON.stringify(v) : String(v);
	return text.length > 40 ? `${text.slice(0, 39)}…` : text;
}

function variablePaths() {
	// The monitors have variables of their own, under windows_desktops.
	const keys = paths(state.value).filter((path) => !(path.startsWith("screens.") && state.value.screens[path.split(".")[1]]?.desktop));
	const current = state.value.activity?.app;
	if (typeof current === "string" && current) {
		const key = `activity.app_seconds.${encodeURIComponent(current).replaceAll(".", "%2E")}`;
		if (!keys.includes(key)) keys.push(key);
	}
	return keys;
}

function variableOption(path: string): Option {
	const group = groupOf(path.split(".")[0]);
	const label = varLabel(path);
	return { value: path, label, sub: path, group: group.name, icon: group.icon, hint: formatValue(resolve(state.value, path), path), full: `${label} · ${group.name}` };
}

/** Every reading, named and formatted: a long list, so ask for it only while it shows. */
export const variableOptions = (near: string[] = []): Option[] => sorted(variablePaths(), near);

const sorted = (paths: string[], near: string[]): Option[] => {
	const first = [...near, "vars"].map((top) => groupOf(top).name);
	const rank = (o: Option) => (first.includes(o.group!) ? first.indexOf(o.group!) : first.length);
	const { compare } = new Intl.Collator(locale());
	return paths.map(variableOption).sort((a, b) => rank(a) - rank(b) || compare(a.group!, b.group!));
};

export function useVariables() {
	const near = useContext(Near);
	return () => variableOptions(near);
}

function useVarSearch(options: () => Option[]) {
	const [query, setQuery] = useState("");
	const q = query.trim();
	const shown = () => (q ? options().filter((o) => fuzzy(q, `${o.label} ${o.group ?? ""} ${o.value}`)) : options());
	return { options: shown, onQuery: setQuery };
}

export function VariableSelect({
	id,
	value,
	onChange,
	placeholder,
	extra = [],
	lists,
}: {
	id?: string;
	value: string;
	onChange: (path: string) => void;
	placeholder?: string;
	extra?: Option[];
	lists?: boolean;
}) {
	const macro = useContext(InMacro);
	const near = useContext(Near);
	const variables = useVariables();
	const own = macro ? runOptions() : [];
	const given = [...extra, ...own].find((o) => o.value === value);
	const typed =
		value && !given && !(lists ? listPaths(state.value) : variablePaths()).includes(value)
			? [{ value, label: varLabel(value), sub: value, group: t("logic.typed_variable") }]
			: [];
	const options = () => [...extra, ...typed, ...own, ...(lists ? sorted(listPaths(state.value), near) : variables())];
	return (
		<Select
			id={id}
			value={value}
			custom
			search
			fold
			{...useVarSearch(options)}
			selected={given ?? typed[0] ?? (value ? variableOption(value) : undefined)}
			placeholder={placeholder ?? t("editor.choose_a_variable")}
			onChange={onChange}
		/>
	);
}

export function VarButton({ target, value, set }: { target: { current: HTMLInputElement | HTMLTextAreaElement | null }; value: string; set: (v: string) => void }) {
	const macro = useContext(InMacro);
	const variables = useVariables();
	return (
		<span class="var-insert">
			<Select
				value=""
				adder
				search
				custom
				fold
				{...useVarSearch(() => [...(macro ? runOptions() : []), ...variables()])}
				placeholder="{ }"
				label={t("logic.insert_a_variable")}
				onChange={(path) => {
					if (!path) return;
					const at = target.current?.selectionStart ?? value.length;
					const end = target.current?.selectionEnd ?? at;
					set(`${value.slice(0, at)}{${path}}${value.slice(end)}`);
				}}
			/>
		</span>
	);
}

export function TemplateInput({ value, label, set }: { value: string; label: string; set: (v: string) => void }) {
	const box = useRef<HTMLInputElement>(null);
	return (
		<span class="var-field">
			<input ref={box} type="text" value={value} placeholder={label} aria-label={label} onInput={(e) => set(e.currentTarget.value)} />
			<VarButton target={box} value={value} set={set} />
		</span>
	);
}
