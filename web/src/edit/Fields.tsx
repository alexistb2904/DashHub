import { signal } from "@preact/signals";
import type { ComponentChildren } from "preact";
import { useEffect, useId, useRef, useState } from "preact/hooks";
import { locale, t } from "../core/i18n";
import { Icon, ICONS } from "../core/icons";
import { paths, resolve } from "../core/logic";
import { actionMeta, api, controlMeta, deck, paint, playSound, plugins, say, state, type Field } from "../core/store";
import { LABEL_SPOTS, MAX_LABELS, keyLabels, storeLabels, type KeyLabel } from "../widgets/labels";
import { editorPlugins } from "./catalog";
import { CodeField } from "./Code";
import { ActionList, States } from "./Logic";
import { SoundManager } from "./SoundManager";
import { ColorPop, Modal, Select, Switch, Track, type Option } from "./ui";

export function variableOptions(): Option[] {
  const keys = paths(state.value);
  const current = state.value.activity?.app;
  if (typeof current === "string" && current) {
    const key = `activity.app_seconds.${encodeURIComponent(current).replaceAll(".", "%2E")}`;
    if (!keys.includes(key)) keys.push(key);
  }
  return keys.map((path) => {
    const [top, ...rest] = path.split(".");
    const ext = plugins.value.find((p) => p.id === top);
    const group = ext?.name ?? top;
    const label = rest.join(".") || path;
    const now = resolve(state.value, path);
    const hint = now === undefined || now === null || now === "" || typeof now === "object" ? undefined : String(now);
    return { value: path, label: label === path ? path : `${label} (${path})`, group, icon: ext?.icon, hint: hint && hint.length > 24 ? `${hint.slice(0, 23)}…` : hint, full: `${group} · ${label}${label === path ? "" : ` (${path})`}` };
  });
}

const preview = (v: unknown) => {
  if (v === null || v === undefined) return t("editor.none");
  const text = typeof v === "object" ? JSON.stringify(v) : String(v);
  return text.length > 80 ? `${text.slice(0, 79)}…` : text;
};

type Values = Record<string, any>;
type Change = (patch: Values) => void;
type App = { name: string; path: string; process: string; title?: string; exe?: string };

const userIcons = signal<string[] | null>(null);

const appIconUrl = (path = "", process = "", name = "") =>
  `/api/admin/app-icon?${new URLSearchParams({ path, process, ...(name ? { name } : {}) })}`;

// Only https:// becomes a link, so example addresses like http://localhost stay plain text.
const linked = (text: string) => text.split(/(https:\/\/\S*[^\s.,;:)])/).map((part, i) =>
  i % 2 ? <a key={i} href={part} target="_blank" rel="noopener noreferrer">{part}</a> : part);

const ops = (): [string, string][] => [
  ["true", t("editor.is_true")], ["false", t("editor.is_false")], ["==", t("editor.equals")], ["!=", t("editor.is_not")],
  [">", t("editor.is_greater_than")], ["<", t("editor.is_less_than")], [">=", t("editor.is_at_least")], ["<=", t("editor.is_at_most")], ["contains", t("editor.contains")],
];

const TILE_COLORS: [string, string][] = [
  ["", "editor.default"], ["#2a1618", "editor.red"], ["#2b1c12", "editor.orange"], ["#2a2212", "editor.amber"], ["#14241a", "editor.green"], ["#112526", "editor.teal"],
  ["#141f2e", "editor.blue"], ["#1b1b33", "editor.indigo"], ["#251a30", "editor.purple"], ["#2c1826", "editor.pink"], ["#2a2a2d", "editor.gray"], ["#f2efec", "editor.white"],
];
const ON_COLORS: [string, string][] = [
  ["", "editor.accent"], ["#6b1a22", "editor.red"], ["#6b3413", "editor.orange"], ["#5c4a12", "editor.amber"], ["#1c5133", "editor.green"], ["#145055", "editor.teal"],
  ["#1c3f6e", "editor.blue"], ["#2f2f7a", "editor.indigo"], ["#4c2470", "editor.purple"], ["#6b1d4d", "editor.pink"], ["#4a4a50", "editor.gray"], ["#f2efec", "editor.white"],
];

const defaultsOf = (fields: Field[]) => Object.fromEntries(fields.filter((f) => f.default !== undefined).map((f) => [f.key, f.default]));
const toOptions = (choices: [any, string, string?][] = []): Option[] => choices.map(([value, label, group]) => ({ value: String(value), label, group }));

export function Fields({ fields: all, values, onChange }: { fields: Field[]; values: Values; onChange: Change }) {
  // A field with `when` only makes sense while the switch it names is on, or, written "key=a|b", while that field holds one of those values.
  const shown = (when: string) => {
    const [key, wanted] = when.split("=");
    const value = values[key] ?? all.find((x) => x.key === key)?.default;
    return wanted === undefined ? Boolean(value) : wanted.split("|").includes(String(value ?? ""));
  };
  const fields = all.filter((f) => !f.when || shown(f.when));
  const advanced = fields.filter((f) => f.advanced);
  return (
    <div class="fields">
      {fields.filter((f) => !f.advanced).map((f) => <FieldRow key={f.key} field={f} values={values} onChange={onChange} />)}
      {advanced.length > 0 && (
        <details class="advanced">
          <summary>{t("editor.advanced_options")}<Icon name="chevron-down" size={14} /></summary>
          <div class="fields">{advanced.map((f) => <FieldRow key={f.key} field={f} values={values} onChange={onChange} />)}</div>
        </details>
      )}
    </div>
  );
}

function AppBadge({ exe, name, process }: { exe?: string; name: string; process?: string }) {
  const [failed, setFailed] = useState(false);
  useEffect(() => setFailed(false), [exe, process]);
  return (
    <span class="app-badge">
      {((exe && /\.(exe|desktop)$/i.test(exe)) || process) && !failed
        ? <img src={appIconUrl(exe, process)} width={24} height={24} alt="" loading="lazy" onError={() => setFailed(true)} />
        : name ? name.slice(0, 1).toUpperCase() : <Icon name="app" size={16} />}
    </span>
  );
}

function FieldRow({ field: f, values, onChange }: { field: Field; values: Values; onChange: Change }) {
  const value = values[f.key] ?? f.default;
  const set = (v: unknown) => onChange({ [f.key]: v });
  const id = `f-${useId().replace(/[^a-z0-9]/gi, "")}`;
  if (f.kind === "bool") {
    return (
      <>
        <div class="field inline">
          <span class="label">{f.label}</span>
          <Switch checked={Boolean(value)} onChange={set} label={f.label} />
        </div>
        {f.help && <span class="hint">{linked(f.help)}</span>}
      </>
    );
  }
  if (f.kind === "actions") {
    return (
      <div class="field">
        <span class="label">{f.label}</span>
        <ActionList actions={value ?? []} onChange={set} />
      </div>
    );
  }
  if (f.kind === "rules") {
    return (
      <div class="field">
        <span class="label">{f.label}</span>
        <States w={values as any} onChange={onChange} />
      </div>
    );
  }
  if (f.kind === "labels") return <LabelsField field={f} values={values} onChange={onChange} />;
  if (f.kind === "control") return <ControlField value={value ?? ""} values={values} onChange={onChange} />;

  let control;
  switch (f.kind) {
    case "textarea":
      control = <textarea id={id} rows={3} value={value ?? ""} onInput={(e) => set(e.currentTarget.value)} />;
      break;
    case "code":
      control = <CodeField id={id} label={f.label} value={value ?? ""} values={values} set={set} />;
      break;
    case "number":
      control = <input id={id} type="number" value={value ?? ""} onInput={(e) => set(e.currentTarget.value === "" ? null : Number(e.currentTarget.value))} />;
      break;
    case "secret":
      control = <input id={id} type="password" autocomplete="off"
        placeholder={f.required ? undefined : t("editor.leave_empty_to_keep_the_current")}
        value={value ?? ""} onInput={(e) => set(e.currentTarget.value)} />;
      break;
    case "select":
      control = <Select id={id} value={String(value ?? "")} options={toOptions(f.choices)} onChange={set} />;
      break;
    case "variant":
      control = <VariantField label={f.label} value={String(value ?? "")} choices={f.choices ?? []} set={set} />;
      break;
    case "bgcolor":
      control = <ColorField value={value ?? ""} set={set} colors={f.source === "on" ? ON_COLORS : TILE_COLORS} label={f.label} />;
      break;
    case "page":
      control = (
        <Select id={id} value={value ?? ""} onChange={set} placeholder={t("editor.choose_a_page")} options={[
          { value: "next", label: t("editor.next_page"), icon: "chevron-right" },
          { value: "prev", label: t("editor.previous_page"), icon: "chevron-left" },
          ...(deck.value?.pages ?? []).map((p) => ({ value: p.id, label: p.name, icon: p.icon, group: t("editor.your_pages") })),
        ]} />
      );
      break;
    case "api":
      control = (
        <>
          <Select id={id} value={value ?? ""} onChange={set} custom placeholder={t("editor.choose_a_request")} options={(deck.value?.apis ?? []).map((a) => ({
            value: a.name, label: a.name, icon: a.manual ? "send" : "refresh", hint: a.enabled === false ? t("editor.request_off") : a.method ?? "GET",
          }))} />
          <span class="hint">{t("editor.requests_live_in_the_api_tab")}</span>
        </>
      );
      break;
    case "path":
      control = (
        <>
          <Select id={id} value={value ?? ""} onChange={set} custom placeholder={t("editor.choose_a_variable")}
            options={variableOptions()} />
          {value && <span class="hint">{t("editor.current_value_value", { value: preview(resolve(state.value, value)) })}</span>}
        </>
      );
      break;
    case "remote":
      control = f.multi
        ? <RemoteList field={f} value={value ?? []} values={values} set={set} />
        : <RemoteField id={id} field={f} value={value ?? ""} values={values} onChange={onChange} />;
      break;
    case "condition":
      control = <ConditionField value={value} set={set} />;
      break;
    case "range": {
      const x = f as Field & { min?: number; max?: number; step?: number; plus?: string; minus?: string; zero?: string };
      const v = Number(value) || 0;
      const text = v === 0 && x.zero ? x.zero : `${Math.abs(v).toLocaleString(locale(), { minimumFractionDigits: 1, maximumFractionDigits: 1 })} ${v < 0 ? x.minus ?? "" : x.plus ?? ""}`;
      control = (
        <>
          <span class="range-value">{text}</span>
          <Track label={f.label} value={v} min={x.min ?? 0} max={x.max ?? 1} step={x.step ?? 0.1}
            onChange={(n) => set(Math.round(n / (x.step ?? 0.1)) * (x.step ?? 0.1) === 0 ? 0 : Number((Math.round(n / (x.step ?? 0.1)) * (x.step ?? 0.1)).toFixed(2)))} />
        </>
      );
      break;
    }
    case "multi":
      control = (
        <span class="chips">
          {(f.choicesFrom ? f.choicesFrom(state.value, value ?? []) : f.choices ?? []).map(([v, label]) => {
            const on = (value ?? []).includes(v);
            return (
              <button type="button" key={v} class={`chip${on ? " on" : ""}`} aria-pressed={on}
                onClick={() => set(on ? value.filter((x: string) => x !== v) : [...(value ?? []), v])}>
                {label}
              </button>
            );
          })}
        </span>
      );
      break;
    case "list":
      control = <ListField value={value ?? []} set={set}
        options={(f.source ? resolve(state.value, f.source) ?? [] : []).map((s: string) => ({ value: s, label: s }))} />;
      break;
    case "paths":
      control = <ListField value={value ?? []} options={variableOptions()} set={set} />;
      break;
    case "keys":
      control = <KeysField id={id} value={value ?? ""} set={set} />;
      break;
    case "app":
      control = <AppField value={value ?? ""} process={values.process ?? ""} onChange={onChange} />;
      break;
    case "process":
      control = <ProcessField value={value ?? ""} set={set} />;
      break;
    case "icon":
      control = <IconField value={value ?? ""} set={set} />;
      break;
    case "sound":
      control = (
        <div class="row">
          <Select id={id} value={value ?? ""} onChange={set} options={[{ value: "", label: t("editor.no_sound") },
            ...(actionMeta.value.get("sound.play")?.fields.find((s) => s.key === "sound")?.choices ?? [])
              .filter(([v]) => v !== "url").map(([v, label]) => ({ value: v, label }))]} />
          <button type="button" class="mini" title={t("editor.listen")} aria-label={t("editor.listen")}
            disabled={!value} onClick={() => playSound(value)}><Icon name="play" size={16} /></button>
        </div>
      );
      break;
    default:
      control = <input id={id} type="text" value={value ?? ""} onInput={(e) => set(e.currentTarget.value)} />;
  }
  return (
    <div class="field">
      {f.kind === "variant" ? <span class="label">{f.label}</span> : <label class="label" for={id}>{f.label}</label>}
      {control}
      {f.help && <span class="hint">{linked(f.help)}</span>}
    </div>
  );
}

function LabelsField({ field: f, values, onChange }: { field: Field; values: Values; onChange: Change }) {
  const list = keyLabels(values);
  const save = (next: KeyLabel[]) => onChange(storeLabels(next));
  const edit = (i: number, patch: Partial<KeyLabel>) => save(list.map((l, k) => (k === i ? { ...l, ...patch } : l)));
  const names: Record<string, string> = {
    auto: t("hub.spot_auto"), top: t("hub.spot_top"), middle: t("hub.spot_middle"), bottom: t("hub.spot_bottom"),
    "top-left": t("hub.spot_top_left"), "top-right": t("hub.spot_top_right"), "bottom-left": t("hub.spot_bottom_left"), "bottom-right": t("hub.spot_bottom_right"),
  };
  const spots = LABEL_SPOTS.map((p) => ({ value: p, label: names[p] }));
  const sizes = [["s", "hub.small_2"], ["m", "hub.normal"], ["l", "hub.large_2"], ["xl", "hub.extra_large"]].map(([value, label]) => ({ value, label: t(label) }));
  return (
    <div class="field">
      <span class="label">{f.label}</span>
      {list.map((l, i) => (
        <div key={i} class="key-text">
          <span class="act-inline">
            <input type="text" value={l.text} placeholder={t("hub.text_n", { n: i + 1 })} aria-label={t("hub.text_n", { n: i + 1 })}
              onInput={(e) => edit(i, { text: e.currentTarget.value })} />
            {i > 0 && (
              <button type="button" class="mini danger" aria-label={t("hub.remove_text_n", { n: i + 1 })} onClick={() => save(list.filter((_, k) => k !== i))}>
                <Icon name="trash" size={14} />
              </button>
            )}
          </span>
          <span class="act-inline">
            <Select value={l.pos ?? "auto"} options={spots} label={t("hub.position")} onChange={(v) => edit(i, { pos: v === "auto" ? undefined : v })} />
            <Select value={l.size ?? "m"} options={sizes} label={t("hub.size")} onChange={(v) => edit(i, { size: v === "m" ? undefined : v })} />
            <ColorPop value={l.color ?? ""} active={Boolean(l.color)} label={t("hub.text_color")}
              onChange={(c) => edit(i, { color: c })} />
            {l.color && (
              <button type="button" class="mini" aria-label={t("hub.default_text_color")} title={t("hub.default_text_color")} onClick={() => edit(i, { color: undefined })}>
                <Icon name="x" size={14} />
              </button>
            )}
          </span>
        </div>
      ))}
      {list.length < MAX_LABELS && (
        <button type="button" class="btn dashed" onClick={() => save([...list, { text: "", pos: "bottom" }])}>
          <Icon name="plus" size={14} />{t("hub.add_a_text")}
        </button>
      )}
      {f.help && <span class="hint">{linked(f.help)}</span>}
    </div>
  );
}

// A widget's look, as cards. A choice written "Name: what it does" shows the name with the rest below it.
function VariantField({ label, value, choices, set }: { label: string; value: string; choices: [any, string, string?][]; set: (v: string) => void }) {
  return (
    <div class="variants" role="group" aria-label={label}>
      {choices.map(([v, text]) => {
        const [name, ...rest] = text.split(": ");
        const on = String(v) === value;
        return (
          <button type="button" key={v} class={`variant${on ? " on" : ""}`} aria-pressed={on} onClick={() => set(String(v))}>
            <span class="variant-name">{name}</span>
            {rest.length > 0 && <span class="variant-sub">{rest.join(": ")}</span>}
          </button>
        );
      })}
    </div>
  );
}

function ColorField({ value, set, colors, label }: { value: string; set: (v: string) => void; colors: [string, string][]; label: string }) {
  const custom = value && !colors.some(([c]) => c === value);
  return (
    <span class="swatches" role="group" aria-label={label}>
      {colors.map(([color, name]) => (
        <button type="button" key={name} class={`swatch${value === color ? " on" : ""}${color ? "" : " base"}`} style={color ? { background: paint(color) } : undefined}
          title={t(name)} aria-label={t(name)} aria-pressed={value === color} onClick={() => set(color)} />
      ))}
      <ColorPop value={custom ? value : ""} onChange={set} active={Boolean(custom)} label={t("editor.other_color")} />
    </span>
  );
}

const SEARCH_DELAY = 300;
const SEARCH_MIN = 2;

function useRemote(field: Field, values: Values) {
  const searching = (field.url ?? "").includes("{query}");
  const min = field.min_chars ?? SEARCH_MIN;
  const wait = field.debounce ?? SEARCH_DELAY;
  const [typed, setTyped] = useState("");
  const [sent, setSent] = useState("");
  const [options, setOptions] = useState<Option[] | null>(null);
  const [error, setError] = useState("");
  const q = typed.trim();
  const url = searching && sent.length < min ? null
    : (field.url ?? "").replace(/\{(\w+)\}/g, (_, key) => encodeURIComponent(searching && key === "query" ? sent : values[key] ?? ""));
  useEffect(() => {
    const timer = setTimeout(() => setSent(q), q ? wait : 0);
    return () => clearTimeout(timer);
  }, [q, wait]);
  useEffect(() => {
    setError("");
    if (url === null) return setOptions([]);
    const stop = new AbortController();
    setOptions(null);
    api<Option[]>("GET", url, undefined, stop.signal)
      .then((list) => stop.signal.aborted || setOptions(list))
      .catch((e) => { if (!stop.signal.aborted) { setOptions([]); setError(e.message); } });
    return () => stop.abort();
  }, [url]);
  const waiting = searching && q !== sent;
  const short = searching && q.length < min;
  const loading = !short && (waiting || options === null);
  // "Choose above first" only when the list waits on another field that is still empty.
  const blocked = [...(field.url ?? "").matchAll(/\{(\w+)\}/g)].some(([, key]) => key !== "query" && !values[key]);
  return {
    empty: !searching && !loading && !(options ?? []).length ? t(blocked ? "editor.choose_above_first" : "editor.nothing_to_choose_yet") : undefined,
    options: waiting ? [] : options ?? [],
    loading,
    searching,
    error,
    note: error || (short ? t("editor.type_to_search", { n: min }) : searching ? t("editor.nothing_matches_query", { query: q }) : undefined),
    onQuery: searching ? setTyped : undefined,
  };
}

function RemoteField({ id, field, value, values, onChange }: { id: string; field: Field; value: string; values: Values; onChange: Change }) {
  const [manager, setManager] = useState(false);
  const [round, setRound] = useState(0);
  const sounds = field.url === "/p/soundboard/sounds";
  const remote = useRemote(sounds && round ? { ...field, url: `${field.url}?r=${round}` } : field, values);
  const labelKey = `${field.key}_label`;
  const kept = typeof values[labelKey] === "string" && values[labelKey] ? { value, label: values[labelKey] as string } : undefined;
  const pick = (v: string) => {
    const label = remote.options.find((o) => o.value === v)?.label ?? (v === value ? kept?.label : undefined);
    onChange({ [field.key]: v, ...(remote.searching ? { [labelKey]: label } : {}) });
  };
  return (
    <>
      <Select id={id} value={value} onChange={pick} options={remote.options} loading={remote.loading} search custom={field.custom}
        onQuery={remote.onQuery} note={remote.note} selected={kept}
        placeholder={remote.empty ?? t("editor.choose")} />
      {remote.error && <span class="hint">{remote.error}</span>}
      {sounds && <button type="button" class="btn" onClick={() => setManager(true)}><Icon name="music" size={16} />{t("sounds.manage")}</button>}
      {manager && <SoundManager onClose={() => { setManager(false); setRound(round + 1); }} />}
    </>
  );
}

function RemoteList({ field, value, values, set }: { field: Field; value: Option[]; values: Values; set: (v: Option[]) => void }) {
  const remote = useRemote(field, values);
  const free = remote.options.filter((o) => !value.some((v) => v.value === o.value));
  return (
    <>
      {value.length > 0 && (
        <span class="chips">
          {value.map((v) => (
            <button type="button" key={v.value} class="chip on" aria-label={t("editor.remove_name", { name: v.label })} onClick={() => set(value.filter((x) => x.value !== v.value))}>
              {v.label}{v.group && <span class="chip-sub">{v.group}</span>} <Icon name="x" size={12} />
            </button>
          ))}
        </span>
      )}
      <Select value="" adder search options={free} loading={remote.loading} onQuery={remote.onQuery} note={remote.note}
        placeholder={remote.empty ?? t("editor.add")}
        onChange={(id) => { const o = free.find((x) => x.value === id); if (o) set([...value, { value: o.value, label: o.label, ...(o.group ? { group: o.group } : {}) }]); }} />
      {remote.error && <span class="hint">{remote.error}</span>}
    </>
  );
}

function ConditionField({ value, set }: { value?: { path?: string; op?: string; value?: string }; set: (v: unknown) => void }) {
  const rule = value ?? {};
  const patch = (p: Values) => set({ op: "true", ...rule, ...p });
  return (
    <>
      <Select value={rule.path ?? ""} custom placeholder={t("editor.always_shown")} onChange={(path) => (path ? patch({ path }) : set(undefined))}
        options={[{ value: "", label: t("editor.always_shown") }, ...variableOptions()]} />
      {rule.path && (
        <span class="row">
          <Select value={rule.op ?? "true"} options={toOptions(ops())} onChange={(op) => patch({ op })} />
          {!["true", "false"].includes(rule.op ?? "true") && (
            <input value={rule.value ?? ""} placeholder={t("editor.value")} aria-label={t("editor.value_to_compare")} onInput={(e) => patch({ value: e.currentTarget.value })} />
          )}
        </span>
      )}
      {rule.path && <span class="hint">{t("editor.right_now_value_the_item_fades", { value: String(resolve(state.value, rule.path) ?? t("editor.no_value")) })}</span>}
    </>
  );
}

function ListField({ value, options, set }: { value: string[]; options: Option[]; set: (v: string[]) => void }) {
  return (
    <>
      {value.length > 0 && (
        <span class="chips">
          {value.map((v) => (
            <button type="button" key={v} class="chip on" aria-label={t("editor.remove_name", { name: v })} onClick={() => set(value.filter((x) => x !== v))}>
              {v} <Icon name="x" size={12} />
            </button>
          ))}
        </span>
      )}
      <Select value="" adder custom placeholder={t("editor.add")} onChange={(v) => v && !value.includes(v) && set([...value, v])}
        options={options.filter((o) => !value.includes(o.value))} />
    </>
  );
}

const KEY_NAMES: Record<string, string> = {
  " ": "space", Escape: "esc", ArrowUp: "up", ArrowDown: "down", ArrowLeft: "left", ArrowRight: "right",
  PageUp: "pageup", PageDown: "pagedown", PrintScreen: "printscreen", CapsLock: "capslock",
  AudioVolumeUp: "volumeup", AudioVolumeDown: "volumedown", AudioVolumeMute: "volumemute",
  MediaTrackNext: "medianext", MediaTrackPrevious: "mediaprev", MediaPlayPause: "mediaplay", MediaStop: "mediastop",
};

const MODIFIERS = ["win", "cmd", "ctrl", "alt", "shift"];
const OTHER_KEYS = [
  ..."abcdefghijklmnopqrstuvwxyz0123456789",
  ...Array.from({ length: 12 }, (_, i) => `f${i + 1}`),
  "enter", "esc", "space", "tab", "backspace", "delete", "insert", "home", "end", "pageup", "pagedown", "up", "down", "left", "right", "printscreen", "capslock",
  ...Array.from({ length: 10 }, (_, i) => `numpad${i}`),
  "volumeup", "volumedown", "volumemute", "mediaplay", "medianext", "mediaprev", "mediastop",
];
// Modifier keys first, in the order shortcuts are usually written, so the order they were added in never matters.
const arrange = (keys: string[]) => [...new Set([...MODIFIERS.filter((m) => keys.includes(m)), ...keys.filter((k) => !MODIFIERS.includes(k))])].join("+");

function KeysField({ id, value, set }: { id: string; value: string; set: (v: string) => void }) {
  const [listening, setListening] = useState(false);
  const mac = /Mac/.test(navigator.platform);
  useEffect(() => {
    if (!listening) return;
    const onKey = (e: KeyboardEvent) => {
      e.preventDefault();
      e.stopPropagation();
      if (["Control", "Shift", "Alt", "Meta"].includes(e.key)) return; 
      const mods = [e.ctrlKey && "ctrl", e.shiftKey && "shift", e.altKey && "alt", e.metaKey && (mac ? "cmd" : "win")].filter(Boolean) as string[];
      const code = e.code.startsWith("Numpad") && /\d$/.test(e.code) ? `numpad${e.code.slice(-1)}` : "";
      set(arrange([...mods, code || KEY_NAMES[e.key] || e.key.toLowerCase()]));
      setListening(false);
    };
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  }, [listening]);
  const keys = value.split("+").map((k) => k.trim().toLowerCase()).filter(Boolean);
  const option = (key: string, group: string) => ({ value: key, label: key, group });
  const options = [
    ...MODIFIERS.filter((m) => m !== (mac ? "win" : "cmd")).map((m) => option(m, t("editor.keys_modifiers"))),
    ...OTHER_KEYS.map((k) => option(k, t("editor.keys_others"))),
  ].filter((o) => !keys.includes(o.value));
  return (
    <>
      <div class={`keys${listening ? " listening" : ""}`}>
        {listening ? <span class="keys-wait">{t("editor.press_the_shortcut")}</span>
          : keys.length ? keys.map((k) => (
            <button type="button" key={k} class="keycap" aria-label={t("editor.remove_name", { name: k })} title={t("editor.remove_name", { name: k })}
              onClick={() => set(arrange(keys.filter((x) => x !== k)))}>{k}<Icon name="x" size={12} /></button>
          )) : <span class="keys-wait">{t("editor.no_key_yet")}</span>}
        <button type="button" class={`mini keys-record${listening ? " on" : ""}`} aria-pressed={listening} aria-label={t("editor.record_the_shortcut")} title={t("editor.record_the_shortcut")}
          onClick={() => setListening(!listening)}><Icon name="keyboard" size={16} /></button>
      </div>
      <Select id={id} value="" adder search custom options={options} placeholder={t("editor.add_a_key")} onChange={(key) => key.trim() && set(arrange([...keys, key.trim().toLowerCase()]))} />
      {!mac && <span class="hint">{t("editor.keys_win_hint")}</span>}
    </>
  );
}

type AppTab = "running" | "installed";

function AppPicker({ value, open = true, initialTab = "running", onPick, onClose, footer, busy, error }: {
  value?: string; open?: boolean; initialTab?: AppTab; onPick: (app: App) => void; onClose: () => void;
  footer?: ComponentChildren; busy?: boolean; error?: string;
}) {
  const [apps, setApps] = useState<{ running: App[]; installed: App[] } | null>(null);
  const [tab, setTab] = useState<AppTab>(initialTab);
  const [query, setQuery] = useState("");
  const [loadError, setLoadError] = useState("");
  useEffect(() => {
    if (!open) return;
    api<{ running: App[]; installed: App[] }>("GET", "/api/admin/apps")
      .then((found) => { setApps(found); setLoadError(""); })
      .catch((e) => setLoadError(e.message));
  }, [open]);
  if (!open) return null;
  const q = query.trim().toLowerCase();
  const list = (apps?.[tab] ?? []).filter((a) => !q || `${a.name} ${a.title ?? ""} ${a.process}`.toLowerCase().includes(q));
  return (
    <Modal title={t("editor.choose_an_app")} onClose={onClose} footer={footer}>
      <div class="segmented" role="tablist">
        {([["running", t("editor.open")], ["installed", t("editor.installed")]] as const).map(([id, label]) => (
          <button type="button" key={id} role="tab" aria-selected={tab === id} class={tab === id ? "on" : ""} onClick={() => setTab(id)}>
            {label}{apps && <span class="count">{apps[id].length}</span>}
          </button>
        ))}
      </div>
      <input class="search" autofocus placeholder={t("editor.search_apps")} aria-label={t("editor.search_apps")} value={query} onInput={(e) => setQuery(e.currentTarget.value)}
        onKeyDown={(e) => !busy && !e.isComposing && e.key === "Enter" && list[0] && onPick(list[0])} />
      {(error || loadError) && <p class="hint warn" role="alert">{error || loadError}</p>}
      {busy && <p class="hint" role="status">{t("editor.loading")}</p>}
      <ul class="picklist">
        {!apps && !loadError && <li class="pick-empty">{t("editor.looking_for_apps")}</li>}
        {list.map((a) => (
          <li key={a.path}>
            <button type="button" class={`pickrow${a.path === value ? " on" : ""}`} disabled={busy} onClick={() => onPick(a)}>
              <AppBadge exe={a.exe || a.path} name={a.name} process={a.process} />
              <span class="picker-text"><span>{a.name}</span><span class="picker-sub">{a.title || a.process}</span></span>
            </button>
          </li>
        ))}
        {apps && !list.length && <li class="pick-empty">{t(q || tab === "installed" ? "editor.no_app_matches" : "editor.no_apps_are_open_right_now")}</li>}
      </ul>
    </Modal>
  );
}

function AppField({ value, process, onChange }: { value: string; process: string; onChange: Change }) {
  const [open, setOpen] = useState(false);
  const pick = (app: Pick<App, "path" | "process">) => {
    onChange({ path: app.path, process: app.process, args: "" });
    setOpen(false);
  };
  const browse = async () => {
    const out = await api("POST", "/api/admin/browse").catch((e) => (say(e.message), null));
    if (out?.path) pick(out);
  };
  const name = (process || value.split(/[\\/]/).pop() || "").replace(/\.(exe|lnk)$/i, "");
  return (
    <>
      <button type="button" class="picker" title={value || undefined} onClick={() => setOpen(true)}>
        <AppBadge exe={value} name={name} process={process} />
        <span class="picker-text"><span>{name || t("editor.choose_an_app")}</span></span>
        <Icon name="chevron-right" size={14} />
      </button>
      <AppPicker open={open} value={value} onPick={pick} onClose={() => setOpen(false)}
        footer={<>
          <span class="hint">{t("editor.cant_find_your_app")}</span>
          <button type="button" class="btn" onClick={browse}><Icon name="folder" size={16} />{t("editor.browse_this_pc")}</button>
        </>} />
    </>
  );
}

function ProcessField({ value, set }: { value: string; set: (v: string) => void }) {
  const [open, setOpen] = useState(false);
  const [list, setList] = useState<{ name: string; count: number; exe?: string }[] | null>(null);
  const [query, setQuery] = useState("");
  useEffect(() => {
    if (open) api("GET", "/api/admin/processes").then(setList).catch((e) => say(e.message));
  }, [open]);
  const pick = (v: string) => {
    set(v);
    setOpen(false);
  };
  const q = query.trim();
  const shown = (list ?? []).filter((p) => !q || p.name.toLowerCase().includes(q.toLowerCase()));
  return (
    <>
      <button type="button" class="picker" onClick={() => setOpen(true)}>
        <span class="app-badge"><Icon name="cpu" size={16} /></span>
        <span class="picker-text"><span>{value || t("editor.choose_a_process")}</span></span>
        <Icon name="chevron-right" size={14} />
      </button>
      {open && (
        <Modal title={t("editor.choose_a_process")} onClose={() => setOpen(false)}>
          <input class="search" autofocus placeholder={t("editor.search_or_type_a_name_like")} aria-label={t("editor.search_processes")} value={query}
            onInput={(e) => setQuery(e.currentTarget.value)} onKeyDown={(e) => e.key === "Enter" && q && pick(q)} />
          <ul class="picklist">
            {q && !shown.some((p) => p.name.toLowerCase() === q.toLowerCase()) && (
              <li><button type="button" class="pickrow" onClick={() => pick(q)}>
                <span class="app-badge"><Icon name="plus" size={16} /></span>
                <span class="picker-text"><span>{t("editor.use_value", { value: q })}</span><span class="picker-sub">{t("editor.this_process_isnt_running_right_now")}</span></span>
              </button></li>
            )}
            {!list && <li class="pick-empty">{t("editor.reading_processes")}</li>}
            {shown.map((p) => (
              <li key={p.name}>
                <button type="button" class={`pickrow${p.name === value ? " on" : ""}`} onClick={() => pick(p.name)}>
                  <AppBadge exe={p.exe} name={p.name} />
                  <span class="picker-text"><span>{p.name}</span></span>
                  {p.count > 1 && <span class="count">{p.count}</span>}
                </button>
              </li>
            ))}
          </ul>
        </Modal>
      )}
    </>
  );
}

function IconField({ value, set }: { value: string; set: (v: string) => void }) {
  const [picker, setPicker] = useState<"icons" | "apps" | null>(null);
  const [query, setQuery] = useState("");
  const [savingApp, setSavingApp] = useState(false);
  const [appError, setAppError] = useState("");
  const file = useRef<HTMLInputElement>(null);
  const request = useRef<AbortController | null>(null);
  useEffect(() => () => request.current?.abort(), []);
  useEffect(() => {
    if (picker === "icons" && !userIcons.value) api("GET", "/api/admin/icons").then((l) => (userIcons.value = l)).catch(() => (userIcons.value = []));
  }, [picker]);
  const pick = (name: string) => {
    set(name);
    setPicker(null);
  };
  const addImage = (name: string) => {
    userIcons.value = [...new Set([...(userIcons.value ?? []), name])];
    pick(`img:${name}`);
  };
  const upload = async (f: File) => {
    try {
      const res = await fetch(`/api/admin/icon?name=${encodeURIComponent(f.name)}`, { method: "POST", body: f });
      if (!res.ok) throw new Error(await res.text());
      const { name } = await res.json();
      addImage(name);
    } catch (e) {
      say((e as Error).message);
    }
  };
  const backToIcons = () => {
    request.current?.abort();
    request.current = null;
    setSavingApp(false);
    setAppError("");
    setPicker("icons");
  };
  const useAppIcon = async (app: App) => {
    if (request.current) return;
    const controller = new AbortController();
    request.current = controller;
    setSavingApp(true);
    setAppError("");
    try {
      const res = await fetch(appIconUrl(app.exe || app.path, app.process, app.name), { method: "POST", signal: controller.signal });
      if (!res.ok) throw new Error(res.status === 404 ? t("editor.app_icon_unavailable") : await res.text());
      const { name } = await res.json();
      if (!controller.signal.aborted) addImage(name);
    } catch (e) {
      if (!controller.signal.aborted) setAppError((e as Error).message);
    } finally {
      if (request.current === controller) {
        request.current = null;
        setSavingApp(false);
      }
    }
  };
  const names = Object.keys(ICONS).filter((n) => n.includes(query.trim().toLowerCase()));
  return (
    <>
      <button type="button" class="picker" onClick={() => setPicker("icons")}>
        <span class="app-badge">{value ? <Icon name={value} size={18} /> : null}</span>
        <span class="picker-text"><span>{value ? (value.startsWith("img:") ? value.slice(4) : value) : t("editor.no_icon")}</span></span>
        <Icon name="chevron-right" size={14} />
      </button>
      {picker === "apps" && (
        <AppPicker initialTab="installed" onPick={useAppIcon} onClose={backToIcons} busy={savingApp} error={appError}
          footer={<button type="button" class="btn" onClick={backToIcons}>{t("hub.back")}</button>} />
      )}
      {picker === "icons" && (
        <Modal title={t("editor.choose_an_icon")} onClose={() => setPicker(null)}
          footer={<div class="row wrap end">
            <button type="button" class="btn ghost" onClick={() => pick("")}>{t("editor.no_icon")}</button>
            <div class="row wrap end">
              <button type="button" class="btn" onClick={() => file.current?.click()}><Icon name="image" size={16} />{t("editor.import_an_image")}</button>
              <button type="button" class="btn" style={{ whiteSpace: "normal", maxWidth: "100%" }} onClick={() => setPicker("apps")}>
                <Icon name="app" size={16} />{t("editor.use_a_program_icon")}
              </button>
            </div>
            <input ref={file} type="file" accept=".png,.jpg,.jpeg,.webp,.gif,.svg" hidden onChange={(e) => e.currentTarget.files?.[0] && upload(e.currentTarget.files[0])} />
          </div>}>
          <input class="search" autofocus placeholder={t("editor.search_icons_for_example_mic_play")} aria-label={t("editor.search_icons")} value={query}
            onInput={(e) => setQuery(e.currentTarget.value)} />
          {(userIcons.value?.length ?? 0) > 0 && !query && (
            <>
              <h3 class="modal-sub">{t("editor.your_images")}</h3>
              <div class="icongrid">
                {userIcons.value!.map((name) => (
                  <button type="button" key={name} class={`icon-opt${value === `img:${name}` ? " on" : ""}`} title={name} aria-label={name} onClick={() => pick(`img:${name}`)}>
                    <Icon name={`img:${name}`} size={26} />
                  </button>
                ))}
              </div>
              <h3 class="modal-sub">{t("editor.dashhub_icons")}</h3>
            </>
          )}
          <div class="icongrid">
            {names.map((name) => (
              <button type="button" key={name} class={`icon-opt${value === name ? " on" : ""}`} title={name} aria-label={name} onClick={() => pick(name)}>
                <Icon name={name} size={22} />
              </button>
            ))}
          </div>
          {!names.length && <p class="pick-empty">{t("editor.no_icon_has_that_name")}</p>}
        </Modal>
      )}
    </>
  );
}

function ControlField({ value, values, onChange }: { value: string; values: Values; onChange: Change }) {
  const meta = controlMeta.value.get(value);
  const options = editorPlugins.value.flatMap((p) => p.controls.map((c) => ({ value: c.id, label: c.label, group: p.name, icon: c.icon ?? p.icon })));
  return (
    <>
      <div class="field">
        <span class="label">{t("editor.what_the_slider_controls")}</span>
        <Select value={value} options={options} placeholder={t("editor.choose_a_setting")} onChange={(v) => {
          const next = controlMeta.value.get(v);
          onChange({ control: v, ...(next ? defaultsOf(next.fields) : {}) });
        }} />
      </div>
      {meta && meta.fields.length > 0 && <Fields fields={meta.fields} values={values} onChange={onChange} />}
    </>
  );
}

