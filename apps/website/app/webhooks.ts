// Shared by the pages and the server, so it holds no server code.
export const HOOKS = {
	extensions: { label: "New extensions", hint: "Posted when a moderator publishes an extension for the first time." },
	review: {
		label: "Reviews",
		hint: "Posted when an extension or a widget with HTML code enters the review queue, or an extension is updated while waiting. Use a private channel.",
	},
	profiles: { label: "New profiles", hint: "Posted when someone shares a profile. Profiles go live without a review." },
	changelogs: { label: "Changelogs", hint: "Posted only when you send a release from the Changelogs page." },
	feedback: { label: "Suggestions", hint: "Posted when someone sends a suggestion from the DashHub app. Use a private channel." },
} as const;
export type Hook = keyof typeof HOOKS;
