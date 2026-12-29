ALTER TABLE "shares" ADD COLUMN "approved" boolean DEFAULT true NOT NULL;--> statement-breakpoint
ALTER TABLE "shares" ADD COLUMN "review" text;--> statement-breakpoint
ALTER TABLE "shares" ADD COLUMN "review_note" text;--> statement-breakpoint
ALTER TABLE "shares" ADD COLUMN "draft" jsonb;