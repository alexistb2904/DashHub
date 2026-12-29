import type { ComponentChildren } from "preact";
import { createPortal } from "preact/compat";
import { useEffect, useLayoutEffect, useRef, useState } from "preact/hooks";
import { accentOf, backdrop, light } from "../../core/appearance";
import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { widgetFor } from "../../core/registry";
import { deck, type Widget } from "../../core/store";
import { copyWidgetCode } from "./WidgetCode";
import { customSheet } from "../../core/theme";
import { variableOptions } from "../fields/Fields";
import { Modal, Select } from "../controls/ui";
import { PageGrid, tileStyle } from "../../hub/PageGrid";

const INDENT = "  ";
const VOID = new Set(["area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"]);
const RAW = new Set(["script", "style", "pre", "textarea"]);

// Puts each tag on its own line, indented by depth. An element holding only text stays on one line, and the inside of
// script, style, pre and textarea is kept as written, only shifted to its depth.
export function formatHtml(code: string): string {
	const out: string[] = [];
	const tokens = code.match(TOKEN) ?? [];
	let depth = 0;
	for (let i = 0; i < tokens.length; i++) {
		const tok = tokens[i];
		const pad = INDENT.repeat(depth);
		const name = (tok.match(/^<\/?\s*([a-z][\w-]*)/i)?.[1] ?? "").toLowerCase();
		if (!/^<[a-z!/]/i.test(tok)) {
			const text = tok.replace(/\s+/g, " ").trim();
			if (text) out.push(pad + text);
		} else if (RAW.has(name) && /^<[^>]*>[\s\S]*<\/[^>]*>$/.test(tok)) {
			const [, open, inner, close] = tok.match(/^(<[^>]*>)([\s\S]*?)(<\/[^>]*>)$/)!;
			const lines = inner.replace(/^\s*\n|\s+$/g, "").split("\n");
			const cut = Math.min(...lines.filter((l) => l.trim()).map((l) => l.match(/^\s*/)![0].length));
			if (!inner.includes("\n")) out.push(pad + open + inner.trim() + close);
			else out.push(pad + open, ...lines.map((l) => (l.trim() ? pad + INDENT + l.slice(cut) : "")), pad + close);
		} else if (tok.startsWith("</")) {
			depth = Math.max(0, depth - 1);
			out.push(INDENT.repeat(depth) + tok);
		} else if (tok.startsWith("<!") || tok.endsWith("/>") || VOID.has(name)) {
			out.push(pad + tok);
		} else if (tokens[i + 1] && !tokens[i + 1].startsWith("<") && new RegExp(`^</\\s*${name}\\s*>$`, "i").test(tokens[i + 2] ?? "")) {
			out.push(pad + tok + tokens[i + 1].replace(/\s+/g, " ").trim() + tokens[i + 2]);
			i += 2;
		} else {
			out.push(pad + tok);
			depth++;
		}
	}
	const text = out.filter((line, k) => line.trim() || out[k - 1]?.trim()).join("\n");
	return text && `${text}\n`;
}

// insertText goes through the browser's own undo history, so Ctrl+Z and Ctrl+Y also step through indents, formatting
// and inserted variables. setRangeText is only the fallback for a browser without it.

export type Problem = { from: number; to: number; message: string };
type Script = { code: string; at: number };

const TOKEN = /<(script|style|pre|textarea)\b[^>]*>[\s\S]*?<\/\1\s*>|<!--[\s\S]*?-->|<[a-z!/][^<>]*>|(?:[^<]|<(?![a-z!/]))+|</gi;
const OPTIONAL = new Set([
	"p",
	"li",
	"dt",
	"dd",
	"tr",
	"td",
	"th",
	"thead",
	"tbody",
	"tfoot",
	"option",
	"optgroup",
	"colgroup",
	"caption",
	"rb",
	"rt",
	"rp",
	"html",
	"head",
	"body",
]);

function cssProblems(css: string, at: number): Problem[] {
	const out: Problem[] = [];
	const open: number[] = [];
	for (const m of css.matchAll(/\/\*[\s\S]*?\*\/|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|[{}]/g)) {
		if (m[0] === "{") open.push(at + m.index!);
		else if (m[0] === "}" && !open.pop()) out.push({ from: at + m.index!, to: at + m.index! + 1, message: t("editor.code_css_extra") });
	}
	return [...out, ...open.map((i) => ({ from: i, to: i + 1, message: t("editor.code_css_unclosed") }))];
}

// Tags left open, closed twice or never finished, and braces in <style>. The JavaScript inside <script> is returned
// for the browser to parse.
export function checkHtml(code: string): { problems: Problem[]; scripts: Script[] } {
	const problems: Problem[] = [];
	const scripts: Script[] = [];
	const stack: { name: string; from: number; to: number }[] = [];
	const unclosed = (e: { name: string; from: number; to: number }) => {
		if (!OPTIONAL.has(e.name)) problems.push({ from: e.from, to: e.to, message: t("editor.code_unclosed", { tag: e.name }) });
	};
	for (const m of code.matchAll(TOKEN)) {
		const [tok] = m;
		const at = m.index!;
		const name = (tok.match(/^<\/?\s*([a-z][\w-]*)/i)?.[1] ?? "").toLowerCase();
		if (tok === "<") {
			problems.push({ from: at, to: at + code.slice(at).match(/^<[^\s<>]*/)![0].length, message: t("editor.code_unfinished_tag") });
		} else if (!/^<[a-z!/]/i.test(tok) || tok.startsWith("<!") || tok.endsWith("/>") || VOID.has(name)) {
			continue;
		} else if (RAW.has(name) && /<\/[^>]*>$/.test(tok) && !tok.startsWith("</")) {
			const open = tok.match(/^<[^>]*>/)![0];
			const inner = tok.slice(open.length, tok.lastIndexOf("</"));
			const type = open.match(/\btype\s*=\s*["']?([^"'\s>]+)/i)?.[1].toLowerCase();
			if (name === "style") problems.push(...cssProblems(inner, at + open.length));
			if (name === "script" && !/\bsrc\s*=/i.test(open) && (!type || /^(text|application)\/(java|ecma)script$/.test(type))) {
				scripts.push({ code: inner, at: at + open.length });
			}
		} else if (tok.startsWith("</")) {
			let i = stack.length - 1;
			while (i >= 0 && stack[i].name !== name) i--;
			if (i < 0) problems.push({ from: at, to: at + tok.length, message: t("editor.code_stray_close", { tag: name }) });
			else stack.splice(i).slice(1).forEach(unclosed);
		} else {
			stack.push({ name, from: at, to: at + tok.length });
		}
	}
	stack.forEach(unclosed);
	return { problems, scripts };
}

// Runs in a sandboxed frame. Each script is wrapped in a function that is never called, so the browser parses it
// and reports the first syntax error without running any of it.
const CHECKER = `<script>onmessage=function(e){var out=[];e.data.scripts.forEach(function(code,i){var err=null;
onerror=function(m,s,line,col){err={i:i,line:line,col:col,message:String(m).replace(/^(Uncaught )?(SyntaxError: )?(Failed to execute [^:]*: )?/,"")};return true};
var s=document.createElement("script");s.textContent="(function(){\\n"+code+"\\n})";document.head.appendChild(s);s.remove();
if(err)out.push(err)});parent.postMessage({check:e.data.id,errors:out},"*")}</script>`;

function jsProblem(script: Script, line: number, col: number, message: string): Problem {
	const lines = script.code.split("\n");
	const row = Math.min(Math.max(line - 2, 0), lines.length - 1);
	let from = script.at + lines.slice(0, row).reduce((n, l) => n + l.length + 1, 0) + Math.max(col - 1, 0);
	const rest = lines[row].slice(Math.max(col - 1, 0));
	if (!rest.trim()) from = script.at + script.code.trimEnd().length - 1;
	const word = rest.match(/^\S+/)?.[0].length ?? 1;
	return { from, to: from + Math.max(1, word), message: t("editor.code_js_error", { message }) };
}

function useProblems(code: string, frame: { current: HTMLIFrameElement | null }, ready: boolean, css = false): Problem[] {
	const [problems, setProblems] = useState<Problem[]>([]);
	useEffect(() => {
		const id = Math.random();
		let found: Problem[] = [];
		let scripts: Script[] = [];
		const win = frame.current?.contentWindow;
		const reply = (e: MessageEvent) => {
			if (e.source !== win || e.data?.check !== id) return;
			const js = (e.data.errors as { i: number; line: number; col: number; message: string }[]).map((r) => jsProblem(scripts[r.i], r.line, r.col, r.message));
			setProblems([...found, ...js].sort((a, b) => a.from - b.from));
		};
		const timer = window.setTimeout(() => {
			if (css) return setProblems(cssProblems(code, 0));
			({ problems: found, scripts } = checkHtml(code));
			if (!scripts.length || !win || !ready) return setProblems(found);
			window.addEventListener("message", reply);
			win.postMessage({ id, scripts: scripts.map((s) => s.code) }, "*");
		}, 300);
		return () => {
			clearTimeout(timer);
			window.removeEventListener("message", reply);
		};
	}, [code, ready, css]);
	return problems;
}

function Marks({ code, problems, box }: { code: string; problems: Problem[]; box: { current: HTMLDivElement | null } }) {
	const parts: ComponentChildren[] = [];
	let at = 0;
	for (const p of problems) {
		if (p.from < at) continue;
		parts.push(
			code.slice(at, p.from),
			<mark key={p.from} class="code-bad">
				{code.slice(p.from, p.to)}
			</mark>
		);
		at = p.to;
	}
	parts.push(code.slice(at), "\n ");
	return (
		<div class="code-marks" ref={box} aria-hidden="true">
			{parts}
		</div>
	);
}

function edit(area: HTMLTextAreaElement, text: string, start: number, end: number, select: [number, number], set: (v: string) => void) {
	area.focus();
	area.setSelectionRange(start, end);
	if (!document.execCommand("insertText", false, text)) area.setRangeText(text, start, end);
	area.setSelectionRange(...select);
	set(area.value);
}

function onHistory(e: KeyboardEvent, area: HTMLTextAreaElement | null) {
	const key = e.key.toLowerCase();
	if (!area || e.target === area || !(e.ctrlKey || e.metaKey) || e.altKey || (key !== "z" && key !== "y")) return;
	e.preventDefault();
	area.focus();
	document.execCommand(key === "y" || e.shiftKey ? "redo" : "undo");
}

function variableText(before: string, path: string): string {
	if (/\[\s*["'`]$/.test(before)) return path;
	if (/\[\s*$/.test(before)) return `"${path}"`;
	return `dashhub.state["${path}"]`;
}

function onKey(e: KeyboardEvent, set: (v: string) => void) {
	const area = e.currentTarget as HTMLTextAreaElement;
	const { value, selectionStart: a, selectionEnd: b } = area;
	const from = value.lastIndexOf("\n", a - 1) + 1;
	if (e.key === "Tab") {
		e.preventDefault();
		if (a === b && !e.shiftKey) return edit(area, INDENT, a, b, [a + INDENT.length, a + INDENT.length], set);
		const block = value.slice(from, b);
		const lines = block.split("\n");
		const next = lines.map((l) => (e.shiftKey ? l.replace(new RegExp(`^ {1,${INDENT.length}}`), "") : INDENT + l)).join("\n");
		const first = e.shiftKey ? lines[0].length - next.split("\n")[0].length : INDENT.length;
		return edit(area, next, from, b, [Math.max(from, a + (e.shiftKey ? -first : first)), b + next.length - block.length], set);
	}
	if (e.key === "Enter" && !e.shiftKey && !e.ctrlKey && !e.metaKey) {
		e.preventDefault();
		const line = value.slice(from, a);
		const more = /(<[a-z][^/>]*>|[{[(])\s*$/i.test(line) && !/<(?:area|base|br|col|embed|hr|img|input|link|meta|source|track|wbr)\b[^>]*>\s*$/i.test(line);
		const text = `\n${line.match(/^\s*/)![0]}${more ? INDENT : ""}`;
		edit(area, text, a, b, [a + text.length, a + text.length], set);
	}
}

export function Preview({ w }: { w: Widget }) {
	const [shown, setShown] = useState(w);
	useEffect(() => {
		const id = window.setTimeout(() => setShown(w), 400);
		return () => clearTimeout(id);
	}, [w]);
	const Component = widgetFor(w.type);
	if (!Component) return <p class="hint">{t("editor.extension_turned_off")}</p>;
	return (
		<div class="code-preview deck-tint" data-light={light.value ? "" : undefined} style={{ aspectRatio: `${w.w} / ${w.h}`, "--accent-raw": accentOf(deck.value?.theme) }}>
			<div class="tile" style={tileStyle(shown)}>
				<Component w={{ ...shown, anyway: true }} />
			</div>
		</div>
	);
}

// The screens' own stylesheet, to read before overriding it.
const DECK_CSS = "https://github.com/alexistb2904/DashHub/tree/main/apps/ui/src/styles/deck";
const CSS_SNIPPETS: [string, string][] = [
	["--accent-raw", "var(--accent-raw)"],
	["--ground", "var(--ground)"],
	["--tile", "var(--tile)"],
	["--text", "var(--text)"],
	["--text-2", "var(--text-2)"],
	["--line", "var(--line)"],
	["--r", "var(--r)"],
	["--font", "var(--font)"],
	[".deck", ".deck {\n  \n}"],
	[".rail", ".rail {\n  \n}"],
	[".rail-btn.on", ".rail-btn.on {\n  \n}"],
	[".tile", ".tile {\n  \n}"],
	['.tile[data-type="clock"]', '.tile[data-type="clock"] {\n  \n}'],
	[".key-label", ".key-label {\n  \n}"],
];

// The page root of the screens is the preview's box here: :root, html and body rules land on it.
// :host goes there too: it is the one selector that would reach out of the shadow root and lay the preview over the editor.
const onStage = (css: string) =>
	customSheet(css)
		.replace(/:host\b/gi, ".css-stage")
		.replace(/(^|[\s,{}])(:root|html|body)(?=[\s,{.:#[>~+]|$)/g, "$1.css-stage");

// A copy of the screens in a shadow root: the CSS being typed dresses it and nothing else of the editor.
function CssPreview({ css }: { css: string }) {
	const host = useRef<HTMLDivElement>(null);
	const [root, setRoot] = useState<ShadowRoot | null>(null);
	const [shown, setShown] = useState(css);
	useEffect(() => {
		const id = window.setTimeout(() => setShown(css), 300);
		return () => clearTimeout(id);
	}, [css]);
	useLayoutEffect(() => {
		const shadow = host.current!.shadowRoot ?? host.current!.attachShadow({ mode: "open" });
		for (const sheet of document.querySelectorAll('link[rel="stylesheet"], style')) shadow.appendChild(sheet.cloneNode(true));
		setRoot(shadow);
	}, []);
	const d = deck.value!;
	const page = d.pages.find((p) => !p.target) ?? d.pages[0];
	const scale = 0.42;
	return (
		<div ref={host} class="code-preview css-preview" style={{ aspectRatio: "1024 / 600" }}>
			{root &&
				createPortal(
					<>
						<style>{`:host{display:block;overflow:hidden;border-radius:12px}${onStage(shown)}`}</style>
						<div
							class={`hub css-stage deck-tint${backdrop(d.theme) ? " photo" : ""}`}
							data-light={light.value ? "" : undefined}
							inert
							style={{ width: "1024px", height: "600px", transform: `scale(${scale})`, "--k": scale, "--accent-raw": accentOf(d.theme), ...backdrop(d.theme) }}>
							<nav class="rail">
								{d.pages
									.filter((p) => !p.target)
									.slice(0, 5)
									.map((p) => (
										<span key={p.id} class={`rail-btn${p === page ? " on" : ""}`}>
											<Icon name={p.icon} size={24} />
										</span>
									))}
							</nav>
							<PageGrid page={page} live={false} />
						</div>
					</>,
					root as unknown as Element
				)}
		</div>
	);
}

const PREVIEW_KEY = "dashhub.code-preview";

function CodeModal({
	label,
	value,
	values,
	set,
	onClose,
	css = false,
}: {
	label: string;
	value: string;
	values: Record<string, any>;
	set: (v: string) => void;
	onClose: () => void;
	css?: boolean;
}) {
	const area = useRef<HTMLTextAreaElement>(null);
	const gutter = useRef<HTMLDivElement>(null);
	const canPreview = css || Boolean(values.type);
	const [preview, setPreview] = useState(() => canPreview && localStorage.getItem(PREVIEW_KEY) !== "0");
	const toggle = () => {
		localStorage.setItem(PREVIEW_KEY, preview ? "0" : "1");
		setPreview(!preview);
	};
	const lines = value.split("\n").length;
	const checker = useRef<HTMLIFrameElement>(null);
	const marks = useRef<HTMLDivElement>(null);
	const [ready, setReady] = useState(false);
	const problems = useProblems(value, checker, ready, css);
	const lineOf = (at: number) => value.slice(0, at).split("\n").length;
	const bad = new Map<number, string>();
	for (const p of problems) bad.set(lineOf(p.from), [bad.get(lineOf(p.from)), p.message].filter(Boolean).join("\n"));
	const first = problems[0];
	const show = (p: Problem) => {
		const el = area.current;
		if (!el) return;
		el.focus();
		el.setSelectionRange(p.from, p.to);
		el.scrollTop = Math.max(0, (lineOf(p.from) - 4) * parseFloat(getComputedStyle(el).lineHeight));
	};
	const insert = (path: string) => {
		const el = area.current;
		if (!path || !el) return;
		const { selectionStart: a, selectionEnd: b } = el;
		const text = css ? path : variableText(el.value.slice(0, a), path);
		edit(el, text, a, b, [a + text.length, a + text.length], set);
	};
	const format = () => {
		const el = area.current;
		const next = formatHtml(value);
		if (el && next !== value) edit(el, next, 0, value.length, [0, 0], set);
	};
	useEffect(() => {
		const box = area.current?.closest("dialog");
		area.current?.focus();
		const keys = (e: KeyboardEvent) => onHistory(e, area.current);
		box?.addEventListener("keydown", keys);
		return () => box?.removeEventListener("keydown", keys);
	}, []);
	return (
		<Modal
			title={label}
			wide
			class="code-modal"
			onClose={onClose}
			footer={
				<>
					{css ? (
						<>
							<Select
								value=""
								label={t("settings.custom_css_insert")}
								placeholder={t("settings.custom_css_insert")}
								options={CSS_SNIPPETS.map(([label, value]) => ({ value, label }))}
								onChange={insert}
							/>
							<a class="btn ghost" href={DECK_CSS} target="_blank" rel="noopener noreferrer">
								<Icon name="external" size={14} />
								{t("settings.custom_css_source")}
							</a>
						</>
					) : (
						<>
							<Select value="" label={t("editor.code_insert_variable")} placeholder={t("editor.code_insert_variable")} search options={variableOptions} onChange={insert} />
							<button type="button" class="btn" onClick={format}>
								<Icon name="sparkle" size={14} />
								{t("editor.code_format")}
							</button>
						</>
					)}
					<span class="spacer" role="status">
						{first && (
							<button
								type="button"
								class="code-problem"
								title={problems.map((p) => t("editor.code_problem_at", { line: lineOf(p.from), message: p.message })).join("\n")}
								onClick={() => show(first)}>
								<Icon name="alert" size={14} />
								<span>{t("editor.code_problem_at", { line: lineOf(first.from), message: first.message })}</span>
								{problems.length > 1 && <b>{t("editor.code_more", { n: problems.length - 1 })}</b>}
							</button>
						)}
					</span>
					{canPreview && (
						<button type="button" class={`btn${preview ? " on" : ""}`} aria-pressed={preview} onClick={toggle}>
							<Icon name="eye" size={14} />
							{t("editor.code_preview")}
						</button>
					)}
					<button type="button" class="btn primary" onClick={onClose}>
						{t("editor.code_done")}
					</button>
				</>
			}>
			<div class={`code-split${preview ? " with-preview" : ""}`}>
				<div class="code-box">
					<div class="code-gutter" ref={gutter} aria-hidden="true">
						{Array.from({ length: lines }, (_, i) => (
							<span key={i} class={bad.has(i + 1) ? "bad" : undefined} title={bad.get(i + 1)}>
								{i + 1}
							</span>
						))}
					</div>
					<div class="code-edit">
						<Marks code={value} problems={problems} box={marks} />
						<textarea
							ref={area}
							class="code-area"
							value={value}
							spellcheck={false}
							wrap="off"
							aria-label={label}
							autocomplete="off"
							autocapitalize="off"
							onInput={(e) => set(e.currentTarget.value)}
							onKeyDown={(e) => onKey(e, set)}
							onScroll={(e) => {
								const { scrollTop, scrollLeft } = e.currentTarget;
								if (gutter.current) gutter.current.scrollTop = scrollTop;
								if (marks.current) Object.assign(marks.current, { scrollTop, scrollLeft });
							}}
						/>
					</div>
					{!css && <iframe ref={checker} hidden srcdoc={CHECKER} sandbox="allow-scripts" onLoad={() => setReady(true)} />}
				</div>
				{preview && (css ? <CssPreview css={value} /> : <Preview w={values as Widget} />)}
			</div>
		</Modal>
	);
}

export function CodeField({ id, label, value, values, set }: { id: string; label: string; value: string; values: Record<string, any>; set: (v: string) => void }) {
	const [open, setOpen] = useState(false);
	return (
		<>
			<textarea
				id={id}
				class="code-small"
				rows={5}
				value={value}
				spellcheck={false}
				wrap="off"
				onInput={(e) => set(e.currentTarget.value)}
				onKeyDown={(e) => onKey(e, set)}
			/>
			<span class="code-tools">
				<button type="button" class="btn code-open" onClick={() => setOpen(true)}>
					<Icon name="fullscreen" size={14} />
					{t("editor.code_open_editor")}
				</button>
				{values.type === "html" && values.id && (
					<button type="button" class="btn code-open" onClick={() => void copyWidgetCode(values.id, values.label || t("hub.custom_html"))}>
						<Icon name="copy" size={14} />
						{t("editor.widget_code_copy")}
					</button>
				)}
			</span>
			{open && <CodeModal label={label} value={value} values={values} set={set} onClose={() => setOpen(false)} />}
		</>
	);
}

// The custom CSS of the screens: the same editor as the HTML widget, with the screens previewed beside it.
export function CssField({ id, label, value, set }: { id: string; label: string; value: string; set: (v: string) => void }) {
	const [open, setOpen] = useState(false);
	return (
		<>
			<textarea
				id={id}
				class="code-small"
				rows={6}
				value={value}
				spellcheck={false}
				wrap="off"
				aria-label={label}
				placeholder={".tile {\n  border: 1px solid var(--line);\n}"}
				onInput={(e) => set(e.currentTarget.value)}
				onKeyDown={(e) => onKey(e, set)}
			/>
			<button type="button" class="btn code-open" onClick={() => setOpen(true)}>
				<Icon name="fullscreen" size={14} />
				{t("editor.code_open_editor")}
			</button>
			{open && <CodeModal css label={label} value={value} values={{}} set={set} onClose={() => setOpen(false)} />}
		</>
	);
}
