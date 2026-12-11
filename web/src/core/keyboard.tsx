import { signal } from "@preact/signals";
import { useEffect, useRef, useState } from "preact/hooks";
import { lang, t } from "./i18n";
import { Icon } from "./icons";

export type Layout = "auto" | "azerty" | "qwerty" | "qwertz";
export const keyboardLayout = signal<Layout>("auto");
/** Cast screens such as the Nest Hub have no keyboard of their own. */
export const needsKeyboard = typeof navigator !== "undefined" && /CrKey|Fuchsia/.test(navigator.userAgent);

const LETTERS: Record<Exclude<Layout, "auto">, string[]> = {
  azerty: ["azertyuiop", "qsdfghjklm", "wxcvbn'"],
  qwerty: ["qwertyuiop", "asdfghjkl", "zxcvbnm"],
  qwertz: ["qwertzuiopü", "asdfghjklöä", "yxcvbnmß"],
};
const SYMBOLS = ["1234567890", "@#€&*-+=()", "/:;!?\"%_"];
const ACCENTS = ["éèêëàâä", "ùûüôöîïÿ", "çœæñ"];
const MAX = 2000;

type Mode = "abc" | "123" | "accents";
type Ask = { value: string; label: string; multiline: boolean; resolve: (text: string | null) => void };
const asking = signal<Ask | null>(null);

function layoutFor(choice: Layout): Exclude<Layout, "auto"> {
  if (choice !== "auto") return choice;
  return lang.value.startsWith("fr") ? "azerty" : lang.value.startsWith("de") ? "qwertz" : "qwerty";
}

export function keyboard(options: { value?: string; label?: string; multiline?: boolean } = {}): Promise<string | null> {
  asking.value?.resolve(null);
  return new Promise((resolve) => {
    asking.value = { value: options.value ?? "", label: options.label ?? "", multiline: !!options.multiline, resolve };
  });
}

function finish(text: string | null) {
  const ask = asking.value;
  asking.value = null;
  ask?.resolve(text);
}

export function KeyboardLayer() {
  const ask = asking.value;
  const [text, setText] = useState("");
  const [mode, setMode] = useState<Mode>("abc");
  const [shift, setShift] = useState(false);
  const current = useRef("");
  current.current = text;
  const shown = useRef<HTMLOutputElement>(null);
  useEffect(() => { shown.current?.scrollTo(0, shown.current.scrollHeight); }, [text]);
  const repeat = useRef<ReturnType<typeof setTimeout>>(undefined);

  useEffect(() => {
    if (!ask) return;
    setText(ask.value);
    setMode("abc");
    setShift(!ask.value);
  }, [ask]);

  const put = (piece: string) => {
    setText((now) => (now + piece).slice(0, MAX));
    setShift(false);
  };
  const erase = () => setText((now) => [...now].slice(0, -1).join(""));
  const stopRepeat = () => clearTimeout(repeat.current);

  useEffect(() => {
    if (!ask) return;
    // Capture phase, so Escape closes this layer and not the sheet under it.
    const onKey = (e: KeyboardEvent) => {
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      if (e.key === "Escape") finish(null);
      else if (e.key === "Enter" && (!ask.multiline || !e.shiftKey)) finish(current.current);
      else if (e.key === "Enter") put("\n");
      else if (e.key === "Backspace") erase();
      else if (e.key.length === 1) put(e.key);
      else return;
      e.preventDefault();
      e.stopImmediatePropagation();
    };
    window.addEventListener("keydown", onKey, true);
    return () => {
      window.removeEventListener("keydown", onKey, true);
      stopRepeat();
    };
  }, [ask]);

  if (!ask) return null;
  const rows = mode === "123" ? SYMBOLS : mode === "accents" ? ACCENTS : keyboardLayout.value === "auto" && lang.value === "nb"
    ? ["qwertyuiopå", "asdfghjkløæ", "zxcvbnm"] : LETTERS[layoutFor(keyboardLayout.value)];
  const upper = shift && mode !== "123";
  const key = (ch: string) => {
    const shown = upper ? ch.toUpperCase() : ch;
    return <button type="button" key={ch} class="kb-key" onClick={() => put(shown)}>{shown}</button>;
  };
  const holdErase = (e: PointerEvent) => {
    (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
    erase();
    const again = (wait: number) => { repeat.current = setTimeout(() => { erase(); again(60); }, wait); };
    again(450);
  };

  return (
    <div class="kb" role="dialog" aria-modal="true" aria-label={ask.label || t("hub.keyboard")} data-noswipe
      onPointerDown={(e) => e.stopPropagation()}>
      <div class="kb-panel">
        <div class="kb-head">
          <button type="button" class="kb-close" aria-label={t("editor.close")} onClick={() => finish(null)}>
            <Icon name="x" size={22} />
          </button>
          <div class="kb-field">
            {ask.label && <span class="kb-label">{ask.label}</span>}
            <output ref={shown} class="kb-text" aria-live="polite">{text}<span class="kb-caret" aria-hidden="true" /></output>
          </div>
          <button type="button" class="kb-done" onClick={() => finish(text)}>
            <Icon name="check" size={22} />{t("hub.keyboard_done")}
          </button>
        </div>
        <div class="kb-keys">
          {rows.map((row, i) => (
            <div class="kb-row" key={`${mode}-${i}`}>
              {i === rows.length - 1 && mode !== "123" && (
                <button type="button" class={`kb-key kb-wide${shift ? " on" : ""}`} aria-label={t("hub.keyboard_shift")} aria-pressed={shift}
                  onClick={() => setShift(!shift)}><Icon name="shift" size={22} /></button>
              )}
              {[...row].map(key)}
              {i === rows.length - 1 && (
                <button type="button" class="kb-key kb-wide" aria-label={t("hub.keyboard_erase")}
                  onPointerDown={holdErase} onPointerUp={stopRepeat} onPointerCancel={stopRepeat} onLostPointerCapture={stopRepeat}
                  onClick={(e) => e.detail === 0 && erase()}><Icon name="backspace" size={22} /></button>
              )}
            </div>
          ))}
          <div class="kb-row">
            <button type="button" class="kb-key kb-wide kb-mode" onClick={() => setMode(mode === "123" ? "abc" : "123")}>
              {mode === "123" ? "ABC" : "?123"}
            </button>
            <button type="button" class="kb-key kb-wide kb-mode" onClick={() => setMode(mode === "accents" ? "abc" : "accents")}>
              {mode === "accents" ? "ABC" : "àé"}
            </button>
            {key(",")}
            <button type="button" class="kb-key kb-space" aria-label={t("hub.keyboard_space")} onClick={() => put(" ")} />
            {key(".")}
            {ask.multiline && (
              <button type="button" class="kb-key kb-wide" aria-label={t("hub.keyboard_new_line")} onClick={() => put("\n")}>↵</button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

type FieldProps = {
  value: string; onInput: (value: string) => void; label?: string; placeholder?: string;
  multiline?: boolean; rows?: number; disabled?: boolean; class?: string; id?: string;
};

export function TextField({ value, onInput, label, placeholder, multiline, rows = 3, disabled, ...rest }: FieldProps) {
  const common = { ...rest, value, placeholder, disabled, "aria-label": label };
  if (!needsKeyboard) {
    const change = (e: Event) => onInput((e.currentTarget as HTMLInputElement).value);
    return multiline ? <textarea rows={rows} {...common} onInput={change} /> : <input type="text" {...common} onInput={change} />;
  }
  const open = () => {
    if (!disabled) void keyboard({ value, label: label ?? placeholder, multiline }).then((text) => text !== null && onInput(text));
  };
  const props = { ...common, readOnly: true, inputMode: "none" as const, onClick: open,
    onKeyDown: (e: KeyboardEvent) => e.key === "Enter" && (e.preventDefault(), open()) };
  return multiline ? <textarea rows={rows} {...props} /> : <input type="text" {...props} />;
}
