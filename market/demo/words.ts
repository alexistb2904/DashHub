// The language of the deck on the landing page: ?lang=fr. The demo itself stays in English.
import en from "./locales/en.json";

const files = import.meta.glob<{ default: Record<string, string> }>("./locales/*.json");
const wanted = new URLSearchParams(location.search).get("lang") ?? "en";
export const lang = `./locales/${wanted}.json` in files ? wanted : "en";
export const words: typeof en = { ...en, ...(lang === "en" ? {} : (await files[`./locales/${lang}.json`]()).default) };
