import type { Dependency } from "../../app/dependencies";
import type { Draft, Flags, Preview, Review } from "../shares/shares";
import { sql } from "drizzle-orm";
import { boolean, check, date, index, integer, jsonb, pgEnum, pgTable, primaryKey, serial, smallint, text, timestamp, unique } from "drizzle-orm/pg-core";

export const role = pgEnum("role", ["user", "moderator", "admin"]);
export const status = pgEnum("status", ["pending", "changes", "published", "hidden", "rejected"]);
export const level = pgEnum("level", ["info", "warning", "danger"]);
export const shareKind = pgEnum("share_kind", ["theme", "widget"]);

const stamp = (name: string) => timestamp(name, { withTimezone: true, mode: "date" });

export const users = pgTable(
	"users",
	{
		id: serial("id").primaryKey(),
		provider: text("provider").notNull(),
		providerId: text("provider_id").notNull(),
		username: text("username").notNull().unique(),
		avatarUrl: text("avatar_url"),
		profileUrl: text("profile_url"),
		role: role("role").notNull().default("user"),
		banned: boolean("banned").notNull().default(false),
		banReason: text("ban_reason"),
		verified: boolean("verified").notNull().default(false),
		createdAt: stamp("created_at").notNull().defaultNow(),
		lastSeenAt: stamp("last_seen_at"),
	},
	(t) => [unique().on(t.provider, t.providerId)]
);

export const sessions = pgTable("sessions", {
	id: text("id").primaryKey(),
	userId: integer("user_id")
		.notNull()
		.references(() => users.id, { onDelete: "cascade" }),
	expiresAt: stamp("expires_at").notNull(),
});

/** The table also has a generated `search` column, left out of here so that no query loads it. See drizzle/0014_extension_search.sql. */
export const extensions = pgTable("extensions", {
	id: serial("id").primaryKey(),
	slug: text("slug").notNull().unique(),
	title: text("title").notNull(),
	summary: text("summary").notNull(),
	description: text("description").notNull().default(""),
	category: text("category").notNull().default("other"),
	tags: text("tags").array().notNull().default([]),
	images: text("images").array().notNull().default([]),
	logo: text("logo"),
	youtubeId: text("youtube_id"),
	dependencies: jsonb("dependencies").$type<Dependency[]>().notNull().default([]),
	repoUrl: text("repo_url").notNull(),
	repoId: text("repo_id"),
	builtin: boolean("builtin").notNull().default(false),
	authorId: integer("author_id").references(() => users.id, { onDelete: "cascade" }),
	status: status("status").notNull().default("pending"),
	reviewNote: text("review_note"),
	downloads: integer("downloads").notNull().default(0),
	locked: boolean("locked").notNull().default(false),
	blocked: boolean("blocked").notNull().default(false),
	blockReason: text("block_reason"),
	notice: text("notice"),
	noticeLevel: level("notice_level").notNull().default("info"),
	updatedAt: stamp("updated_at"),
	createdAt: stamp("created_at").notNull().defaultNow(),
	publishedAt: stamp("published_at"),
	releasedAt: stamp("released_at"),
	syncedAt: stamp("synced_at"),
	syncError: text("sync_error"),
});

export const releases = pgTable(
	"releases",
	{
		id: serial("id").primaryKey(),
		extensionId: integer("extension_id")
			.notNull()
			.references(() => extensions.id, { onDelete: "cascade" }),
		tag: text("tag").notNull(),
		sha: text("sha"),
		version: text("version").notNull(),
		dashhub: text("dashhub").notNull(),
		notes: text("notes").notNull().default(""),
		publishedAt: stamp("published_at").notNull(),
	},
	(t) => [unique().on(t.extensionId, t.tag)]
);

export const likes = pgTable(
	"likes",
	{
		userId: integer("user_id")
			.notNull()
			.references(() => users.id, { onDelete: "cascade" }),
		extensionId: integer("extension_id")
			.notNull()
			.references(() => extensions.id, { onDelete: "cascade" }),
		createdAt: stamp("created_at").notNull().defaultNow(),
	},
	(t) => [primaryKey({ columns: [t.userId, t.extensionId] }), index().on(t.extensionId)]
);

export const comments = pgTable("comments", {
	id: serial("id").primaryKey(),
	extensionId: integer("extension_id")
		.notNull()
		.references(() => extensions.id, { onDelete: "cascade" }),
	userId: integer("user_id")
		.notNull()
		.references(() => users.id, { onDelete: "cascade" }),
	body: text("body").notNull(),
	createdAt: stamp("created_at").notNull().defaultNow(),
});

/** The conversation between the moderators and the author about one extension. Internal notes stay with the moderators. */
export const reviewMessages = pgTable("review_messages", {
	id: serial("id").primaryKey(),
	extensionId: integer("extension_id")
		.notNull()
		.references(() => extensions.id, { onDelete: "cascade" }),
	userId: integer("user_id").references(() => users.id, { onDelete: "set null" }),
	kind: text("kind").notNull().default("message"),
	body: text("body").notNull().default(""),
	internal: boolean("internal").notNull().default(false),
	createdAt: stamp("created_at").notNull().defaultNow(),
});

export const audit = pgTable(
	"audit",
	{
		id: serial("id").primaryKey(),
		actorId: integer("actor_id").references(() => users.id, { onDelete: "set null" }),
		action: text("action").notNull(),
		targetType: text("target_type").notNull(),
		targetId: integer("target_id"),
		targetLabel: text("target_label").notNull(),
		detail: text("detail"),
		createdAt: stamp("created_at").notNull().defaultNow(),
	},
	(t) => [index().on(t.createdAt), index().on(t.targetType, t.targetId)]
);

export const downloadsDaily = pgTable(
	"downloads_daily",
	{
		extensionId: integer("extension_id")
			.notNull()
			.references(() => extensions.id, { onDelete: "cascade" }),
		day: date("day", { mode: "string" }).notNull(),
		count: integer("count").notNull().default(0),
	},
	(t) => [primaryKey({ columns: [t.extensionId, t.day] })]
);

export type PackFile = { path: string; name: string; icon: string; pages: number; widgets: number; requires: string[]; data: unknown };

/** Shared DashHub profiles read from a public repository. They go live without a review, moderators can pause them or add a notice. */
export const packs = pgTable("packs", {
	id: serial("id").primaryKey(),
	slug: text("slug").notNull().unique(),
	title: text("title").notNull(),
	summary: text("summary").notNull(),
	description: text("description").notNull().default(""),
	tags: text("tags").array().notNull().default([]),
	images: text("images").array().notNull().default([]),
	dependencies: jsonb("dependencies").$type<Dependency[]>().notNull().default([]),
	repoUrl: text("repo_url").notNull(),
	authorId: integer("author_id").references(() => users.id, { onDelete: "cascade" }),
	version: text("version"),
	ref: text("ref"),
	files: jsonb("files").$type<PackFile[]>().notNull().default([]),
	downloads: integer("downloads").notNull().default(0),
	blocked: boolean("blocked").notNull().default(false),
	blockReason: text("block_reason"),
	notice: text("notice"),
	noticeLevel: level("notice_level").notNull().default("info"),
	createdAt: stamp("created_at").notNull().defaultNow(),
	updatedAt: stamp("updated_at"),
	syncedAt: stamp("synced_at"),
	syncError: text("sync_error"),
});

/** Themes and widgets pasted on the site. They go live without a review, except the HTML code of a widget: `approved` is false until a moderator accepts the first one, and `draft` holds a later change while the accepted code stays public. */
export const shares = pgTable(
	"shares",
	{
		id: serial("id").primaryKey(),
		kind: shareKind("kind").notNull(),
		slug: text("slug").notNull().unique(),
		title: text("title").notNull(),
		summary: text("summary").notNull(),
		description: text("description"),
		revision: integer("revision").notNull().default(1),
		changes: text("changes"),
		tags: text("tags").array().notNull().default([]),
		images: text("images").array().notNull().default([]),
		data: jsonb("data").$type<Record<string, unknown>>().notNull(),
		flags: jsonb("flags").$type<Flags | null>(),
		preview: jsonb("preview").$type<Preview>().notNull(),
		approved: boolean("approved").notNull().default(true),
		review: text("review").$type<Review | null>(),
		reviewNote: text("review_note"),
		draft: jsonb("draft").$type<Draft | null>(),
		authorId: integer("author_id")
			.notNull()
			.references(() => users.id, { onDelete: "cascade" }),
		downloads: integer("downloads").notNull().default(0),
		blocked: boolean("blocked").notNull().default(false),
		blockReason: text("block_reason"),
		notice: text("notice"),
		noticeLevel: level("notice_level").notNull().default("info"),
		createdAt: stamp("created_at").notNull().defaultNow(),
		updatedAt: stamp("updated_at").notNull().defaultNow(),
	},
	(t) => [index().on(t.kind, t.blocked), index().on(t.authorId)]
);

export const shareComments = pgTable(
	"share_comments",
	{
		id: serial("id").primaryKey(),
		shareId: integer("share_id")
			.notNull()
			.references(() => shares.id, { onDelete: "cascade" }),
		userId: integer("user_id")
			.notNull()
			.references(() => users.id, { onDelete: "cascade" }),
		body: text("body").notNull(),
		createdAt: stamp("created_at").notNull().defaultNow(),
	},
	(t) => [index().on(t.shareId, t.createdAt)]
);

export const shareRatings = pgTable(
	"share_ratings",
	{
		userId: integer("user_id")
			.notNull()
			.references(() => users.id, { onDelete: "cascade" }),
		shareId: integer("share_id")
			.notNull()
			.references(() => shares.id, { onDelete: "cascade" }),
		stars: smallint("stars").notNull(),
		createdAt: stamp("created_at").notNull().defaultNow(),
		updatedAt: stamp("updated_at").notNull().defaultNow(),
	},
	(t) => [primaryKey({ columns: [t.userId, t.shareId] }), index().on(t.shareId), check("share_ratings_stars", sql`${t.stars} between 1 and 5`)]
);

/** Uploaded pictures. The delete hash is the only way to take one down from Imgur, and is empty for those the site keeps. */
export const uploads = pgTable("uploads", {
	id: serial("id").primaryKey(),
	userId: integer("user_id").references(() => users.id, { onDelete: "set null" }),
	extensionId: integer("extension_id").references(() => extensions.id, { onDelete: "set null" }),
	packId: integer("pack_id").references(() => packs.id, { onDelete: "set null" }),
	shareId: integer("share_id").references(() => shares.id, { onDelete: "set null" }),
	url: text("url").notNull().unique(),
	deleteHash: text("delete_hash").notNull(),
	body: text("body"),
	createdAt: stamp("created_at").notNull().defaultNow(),
});

export const settings = pgTable("settings", {
	key: text("key").primaryKey(),
	value: text("value").notNull(),
	updatedAt: stamp("updated_at").notNull().defaultNow(),
});

export const changelogs = pgTable("changelogs", {
	tag: text("tag").primaryKey(),
	sentAt: stamp("sent_at").notNull().defaultNow(),
	sentBy: integer("sent_by").references(() => users.id, { onDelete: "set null" }),
});

export type User = typeof users.$inferSelect;
export type Extension = typeof extensions.$inferSelect;
export type Release = typeof releases.$inferSelect;
export type Pack = typeof packs.$inferSelect;
export type Share = typeof shares.$inferSelect;

export const feedbackTickets = pgTable(
	"feedback_tickets",
	{
		id: serial("id").primaryKey(),
		receiptHash: text("receipt_hash").notNull().unique(),
		message: text("message").notNull(),
		info: text("info").array().notNull().default([]),
		status: text("status").notNull().default("open"),
		replyCount: integer("reply_count").notNull().default(0),
		createdAt: stamp("created_at").notNull().defaultNow(),
		closesAt: stamp("closes_at")
			.notNull()
			.default(sql`now() + interval '30 days'`),
		expiresAt: stamp("expires_at")
			.notNull()
			.default(sql`now() + interval '90 days'`),
	},
	(t) => [index("feedback_expiry_idx").on(t.expiresAt)]
);

export const feedbackReplies = pgTable(
	"feedback_replies",
	{
		id: serial("id").primaryKey(),
		ticketId: integer("ticket_id")
			.notNull()
			.references(() => feedbackTickets.id, { onDelete: "cascade" }),
		mine: boolean("mine").notNull().default(false),
		message: text("message").notNull(),
		links: text("links").array().notNull().default([]),
		images: text("images").array().notNull().default([]),
		createdAt: stamp("created_at").notNull().defaultNow(),
	},
	(t) => [index("feedback_ticket_idx").on(t.ticketId)]
);
