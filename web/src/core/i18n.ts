import { signal } from "@preact/signals";

// English (the fallback) and French ship in the main bundle. Every other language is its own chunk, fetched only by
// the screens that use it, so a Nest Hub doesn't download and parse fifteen languages.
const eager = import.meta.glob<Record<string, string>>(["../i18n/en/*.json", "../i18n/fr/*.json"], { eager: true, import: "default" });
const lazy = import.meta.glob<Record<string, string>>(["../i18n/*/*.json", "!../i18n/en/*.json", "!../i18n/fr/*.json"], { import: "default" });

const folder = (path: string) => path.split("/").at(-2);

function bundled(code: string) {
  const out: Record<string, string> = {};
  for (const [path, data] of Object.entries(eager)) if (folder(path) === code) Object.assign(out, data);
  return out;
}

const FALLBACK = bundled("en");
const loaded: Record<string, Record<string, string>> = { en: {}, fr: bundled("fr") };

async function fetchLanguage(code: string) {
  const parts = await Promise.all(Object.entries(lazy).filter(([path]) => folder(path) === code).map(([, get]) => get()));
  return Object.assign({}, ...parts) as Record<string, string>;
}

export const lang = signal("en");
// Bumped when a table changes, so t() re-renders even when the language code itself stays the same.
const revision = signal(0);
let table = FALLBACK;
let fromPlugins: Record<string, string> = {};
let wanted = "en";

export function setLanguage(code: string, pluginStrings: Record<string, string> = {}) {
  wanted = code;
  fromPlugins = pluginStrings;
  document.documentElement.lang = code;
  const apply = () => {
    if (wanted !== code) return;
    table = { ...FALLBACK, ...loaded[code] };
    lang.value = code;
    revision.value++;
  };
  if (loaded[code]) return apply();
  // Until the chunk arrives the page stays in the language it had; an unknown code stays on English.
  fetchLanguage(code).then((data) => { loaded[code] = data; apply(); }, () => { loaded[code] = {}; apply(); });
}

export function t(key: string, values?: Record<string, unknown>): string {
  void lang.value;
  void revision.value;
  let out = table[key] ?? fromPlugins[key] ?? key;
  if (values) out = out.replace(/\{(\w+)\}/g, (all, name) => (name in values ? String(values[name]) : all));
  return out;
}

export function locale() {
  const regions: Record<string, string> = { fr: "fr-FR", en: "en-US", nb: "nb-NO", pt: "pt-BR", zh: "zh-CN", de: "de-DE", es: "es-ES", ja: "ja-JP", ko: "ko-KR", nl: "nl-NL", pl: "pl-PL", ru: "ru-RU", uk: "uk-UA", tr: "tr-TR", id: "id-ID", it: "it-IT" };
  return regions[lang.value] ?? lang.value;
}
