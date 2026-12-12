import { type RouteConfig, index, route } from "@react-router/dev/routes";

export default [
	// Site
	index("routes/site/home.tsx"),
	route("download", "routes/site/download.tsx"),
	route("guides/old-phone-tablet-stream-deck", "routes/site/phone-stream-deck.tsx"),
	route("guides/google-nest-hub-dashboard", "routes/site/nest-hub-dashboard.tsx"),
	route("compare/:product", "routes/site/comparison.tsx"),

	// Extensions
	route("extensions", "routes/extensions/catalog.tsx"),
	route("extensions/:slug", "routes/extensions/extension.tsx"),
	route("extensions/:slug/edit", "routes/extensions/edit.tsx"),
	route("extensions/:slug/readme.md", "routes/extensions/readme.ts"),
	route("submit", "routes/extensions/edit.tsx", { id: "submit" }),

	// Shared profiles
	route("profiles", "routes/profiles/catalog.tsx"),
	route("profiles/submit", "routes/profiles/edit.tsx", { id: "pack-submit" }),
	route("profiles/:slug", "routes/profiles/profile.tsx"),
	route("profiles/:slug/edit", "routes/profiles/edit.tsx"),
	route("profiles/:slug/download", "routes/profiles/download.ts"),
	route("profiles/:slug/readme.md", "routes/profiles/readme.ts"),

	// Docs
	route("docs", "routes/docs/index.tsx"),
	route("docs/faq", "routes/docs/faq.tsx"),
	route("docs/android", "routes/docs/android.tsx"),
	route("docs/cast", "routes/docs/cast.tsx"),
	route("docs/browser", "routes/docs/browser.tsx"),
	route("docs/discord", "routes/docs/discord.tsx"),
	route("docs/api-requests", "routes/docs/api-requests.tsx"),
	route("docs/webhooks", "routes/docs/webhooks.tsx"),
	route("docs/custom-html", "routes/docs/custom-html.tsx"),
	route("docs/mcp", "routes/docs/mcp.tsx"),
	route("docs/guide.md", "routes/docs/guide.ts"),
	route("faq", "routes/docs/faq-moved.ts"),
	route("publishing", "routes/docs/publishing.tsx"),

	// Account
	route("u/:username", "routes/account/user.tsx"),
	route("login", "routes/account/login.tsx"),
	route("account", "routes/account/index.tsx"),
	route("account/export", "routes/account/export.ts"),
	route("auth/:provider", "routes/account/auth.ts"),
	route("auth/:provider/callback", "routes/account/auth-callback.ts"),
	route("logout", "routes/account/logout.ts"),

	// Legal
	route("terms", "routes/legal/terms.tsx"),
	route("privacy", "routes/legal/privacy.tsx"),

	// Admin
	route("admin", "routes/admin/layout.tsx", [
		index("routes/admin/dashboard.tsx"),
		route("analytics", "routes/admin/analytics.tsx"),
		route("review", "routes/admin/queue.tsx"),
		route("extensions", "routes/admin/extensions.tsx"),
		route("extensions/:slug", "routes/admin/extension.tsx"),
		route("users", "routes/admin/users.tsx"),
		route("users/:id", "routes/admin/user.tsx"),
		route("profiles", "routes/admin/profiles.tsx"),
		route("comments", "routes/admin/comments.tsx"),
		route("activity", "routes/admin/activity.tsx"),
		route("changelogs", "routes/admin/changelogs.tsx"),
		route("reddit", "routes/admin/reddit.tsx"),
		route("webhooks", "routes/admin/webhooks.tsx"),
	]),

	// API and files
	route("api/uploads", "routes/api/upload.ts"),
	route("api/v1/extensions", "routes/api/list.ts"),
	route("api/v1/updates", "routes/api/updates.ts"),
	route("api/v1/feedback", "routes/api/feedback.ts"),
	route("api/v1/extensions/:slug", "routes/api/extension.ts"),
	route("api/v1/extensions/:slug/download/:tag", "routes/api/download.ts"),
	route("api/v1/badge/downloads", "routes/api/badge.ts"),
	route("svg/:file", "routes/api/svg.ts"),

	// For search engines and AI crawlers
	route("sitemap.xml", "routes/seo/sitemap.ts"),
	route("robots.txt", "routes/seo/robots.ts"),
	route("llms.txt", "routes/seo/llms.ts"),
	route("llms-full.txt", "routes/seo/llms-full.ts"),
] satisfies RouteConfig;
