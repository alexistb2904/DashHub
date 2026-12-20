CREATE TYPE "public"."share_kind" AS ENUM('theme', 'widget');--> statement-breakpoint
CREATE TABLE "shares" (
	"id" serial PRIMARY KEY NOT NULL,
	"kind" "share_kind" NOT NULL,
	"slug" text NOT NULL,
	"title" text NOT NULL,
	"summary" text NOT NULL,
	"tags" text[] DEFAULT '{}' NOT NULL,
	"images" text[] DEFAULT '{}' NOT NULL,
	"data" jsonb NOT NULL,
	"flags" jsonb,
	"preview" jsonb NOT NULL,
	"author_id" integer NOT NULL,
	"downloads" integer DEFAULT 0 NOT NULL,
	"blocked" boolean DEFAULT false NOT NULL,
	"block_reason" text,
	"notice" text,
	"notice_level" "level" DEFAULT 'info' NOT NULL,
	"created_at" timestamp with time zone DEFAULT now() NOT NULL,
	"updated_at" timestamp with time zone DEFAULT now() NOT NULL,
	CONSTRAINT "shares_slug_unique" UNIQUE("slug")
);
--> statement-breakpoint
ALTER TABLE "uploads" ADD COLUMN "share_id" integer;--> statement-breakpoint
ALTER TABLE "shares" ADD CONSTRAINT "shares_author_id_users_id_fk" FOREIGN KEY ("author_id") REFERENCES "public"."users"("id") ON DELETE cascade ON UPDATE no action;--> statement-breakpoint
CREATE INDEX "shares_kind_blocked_index" ON "shares" USING btree ("kind","blocked");--> statement-breakpoint
CREATE INDEX "shares_author_id_index" ON "shares" USING btree ("author_id");--> statement-breakpoint
ALTER TABLE "uploads" ADD CONSTRAINT "uploads_share_id_shares_id_fk" FOREIGN KEY ("share_id") REFERENCES "public"."shares"("id") ON DELETE set null ON UPDATE no action;