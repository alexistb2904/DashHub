import { useEffect, useRef, useState } from "preact/hooks";
import { t } from "../core/i18n";
import { Icon } from "../core/icons";
import { widgetFor } from "../core/registry";
import { accentOf, deck, type Widget } from "../core/store";
import { tileStyle } from "../deck/Deck";
import { variableOptions } from "./Fields";
import { Modal, Select } from "./ui";

const INDENT = "  ";
const VOID = new Set(["area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"]);
const RAW = new Set(["script", "style", "pre", "textarea"]);

// Puts each tag on its own line, indented by depth. An element holding only text stays on one line, and the inside of
// script, style, pre and textarea is kept as written, only shifted to its depth.
export function formatHtml(code: string): string {
  const out: string[] = [];
  const tokens = code.match(/<(script|style|pre|textarea)\b[^>]*>[\s\S]*?<\/\1\s*>|<!--[\s\S]*?-->|<[a-z!/][^<>]*>|(?:[^<]|<(?![a-z!/]))+|</gi) ?? [];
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

function edit(area: HTMLTextAreaElement, text: string, start: number, end: number, select: [number, number], set: (v: string) => void) {
  area.setRangeText(text, start, end);
  area.setSelectionRange(...select);
  set(area.value);
}

// Tab and Shift+Tab indent the selected lines, Enter keeps the indent of the line (one more after an opening tag or brace).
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

function Preview({ w }: { w: Widget }) {
  const [shown, setShown] = useState(w);
  useEffect(() => {
    const id = window.setTimeout(() => setShown(w), 400);
    return () => clearTimeout(id);
  }, [w]);
  const Component = widgetFor(w.type);
  if (!Component) return <p class="hint">{t("editor.extension_turned_off")}</p>;
  return (
    <div class="code-preview deck-tint" style={{ aspectRatio: `${w.w} / ${w.h}`, "--accent-raw": accentOf(deck.value?.theme) }}>
      <div class="tile" style={tileStyle(shown)}><Component w={shown} /></div>
    </div>
  );
}

const PREVIEW_KEY = "dashhub.code-preview";

function CodeModal({ label, value, values, set, onClose }: { label: string; value: string; values: Record<string, any>; set: (v: string) => void; onClose: () => void }) {
  const area = useRef<HTMLTextAreaElement>(null);
  const gutter = useRef<HTMLDivElement>(null);
  const canPreview = Boolean(values.type);
  const [preview, setPreview] = useState(() => canPreview && localStorage.getItem(PREVIEW_KEY) !== "0");
  const toggle = () => {
    localStorage.setItem(PREVIEW_KEY, preview ? "0" : "1");
    setPreview(!preview);
  };
  const lines = value.split("\n").length;
  const insert = (path: string) => {
    const el = area.current;
    if (!path || !el) return;
    const text = `dashhub.state["${path}"]`;
    el.focus();
    edit(el, text, el.selectionStart, el.selectionEnd, [el.selectionStart + text.length, el.selectionStart + text.length], set);
  };
  useEffect(() => area.current?.focus(), []);
  return (
    <Modal title={label} wide class="code-modal" onClose={onClose} footer={<>
      <Select value="" label={t("editor.code_insert_variable")} placeholder={t("editor.code_insert_variable")} options={variableOptions()} onChange={insert} />
      <button type="button" class="btn" onClick={() => set(formatHtml(value))}><Icon name="sparkle" size={14} />{t("editor.code_format")}</button>
      <span class="spacer" />
      {canPreview && (
        <button type="button" class={`btn${preview ? " on" : ""}`} aria-pressed={preview} onClick={toggle}>
          <Icon name="eye" size={14} />{t("editor.code_preview")}
        </button>
      )}
      <button type="button" class="btn primary" onClick={onClose}>{t("editor.code_done")}</button>
    </>}>
      <div class={`code-split${preview ? " with-preview" : ""}`}>
        <div class="code-box">
          <div class="code-gutter" ref={gutter} aria-hidden="true">
            {Array.from({ length: lines }, (_, i) => <span key={i}>{i + 1}</span>)}
          </div>
          <textarea ref={area} class="code-area" value={value} spellcheck={false} wrap="off" aria-label={label}
            autocomplete="off" autocapitalize="off"
            onInput={(e) => set(e.currentTarget.value)} onKeyDown={(e) => onKey(e, set)}
            onScroll={(e) => { if (gutter.current) gutter.current.scrollTop = e.currentTarget.scrollTop; }} />
        </div>
        {preview && <Preview w={values as Widget} />}
      </div>
    </Modal>
  );
}

export function CodeField({ id, label, value, values, set }: { id: string; label: string; value: string; values: Record<string, any>; set: (v: string) => void }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <textarea id={id} class="code-small" rows={5} value={value} spellcheck={false} wrap="off" onInput={(e) => set(e.currentTarget.value)} onKeyDown={(e) => onKey(e, set)} />
      <button type="button" class="btn code-open" onClick={() => setOpen(true)}><Icon name="fullscreen" size={14} />{t("editor.code_open_editor")}</button>
      {open && <CodeModal label={label} value={value} values={values} set={set} onClose={() => setOpen(false)} />}
    </>
  );
}
