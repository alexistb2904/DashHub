import { t } from "./i18n.ts";
// Shared by the pages and the server, so it holds no server code.
export const CATEGORIES = [
	{ id: "streaming", name: "store.streaming" },
	{ id: "music", name: "store.music_and_media" },
	{ id: "chat", name: "store.chat_and_voice" },
	{ id: "smart-home", name: "store.smart_home_and_lights" },
	{ id: "ai", name: "store.ai_agents" },
	{ id: "system", name: "store.system_and_tools" },
	{ id: "games", name: "store.games" },
	{ id: "productivity", name: "store.productivity" },
	{ id: "other", name: "store.other" },
] as const;

export const categoryName = (id: string) => t(CATEGORIES.find((c) => c.id === id)?.name ?? "store.other");

export const SORTS = {
	relevance: "store.most_relevant",
	downloads: "store.most_downloaded",
	likes: "store.most_liked",
	updated: "store.recently_updated",
	new: "store.newest",
} as const;
export type Sort = keyof typeof SORTS;
