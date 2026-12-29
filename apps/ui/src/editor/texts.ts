import { addCatalogues } from "../core/i18n";

// The texts of the editor and of the setup, which both load model.ts. A screen never loads them: what it shows is in hub.json and windows.json.
addCatalogues(
	import.meta.glob<Record<string, string>>(["../i18n/{en,fr}/*.json", "!../i18n/*/{hub,windows}.json"], { eager: true, import: "default" }),
	import.meta.glob<Record<string, string>>(["../i18n/*/*.json", "!../i18n/{en,fr}/*.json", "!../i18n/*/{hub,windows}.json"], { import: "default" })
);
