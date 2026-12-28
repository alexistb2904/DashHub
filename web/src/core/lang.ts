import { signal } from "@preact/signals";

// On its own, because i18n.ts loads its catalogs with Vite and the unit tests run in plain Node.
export const lang = signal("en");
