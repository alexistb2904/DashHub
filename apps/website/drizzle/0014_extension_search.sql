CREATE INDEX "likes_extension_id_index" ON "likes" USING btree ("extension_id");--> statement-breakpoint
CREATE FUNCTION "public"."search_text"("value" text) RETURNS text LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
	SELECT regexp_replace(
		regexp_replace(
			regexp_replace(
				regexp_replace(normalize("value", NFD), '[\u0300-\u036f]', '', 'g'),
				'https?://[^\s)]+', ' ', 'gi'),
			'\mto-do(s?)\M', 'todo\1', 'gi'),
		'[-._/:''’@]+', ' ', 'g')
$$;--> statement-breakpoint
-- The names are also kept unstemmed, so that "notificat" already finds "notifications", and the tags without their spaces, so that "pihole" finds "pi-hole".
-- A word without a position counts as D, the lowest weight, and takes less room.
CREATE FUNCTION "public"."extension_document"("title" text, "slug" text, "tags" text[], "summary" text, "description" text) RETURNS tsvector LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
	SELECT setweight(to_tsvector('pg_catalog.simple', public.search_text("title" || ' ' || "slug")) || to_tsvector('pg_catalog.english', public.search_text("title" || ' ' || "slug")), 'A')
		|| setweight(to_tsvector('pg_catalog.simple', public.search_text(array_to_string("tags", ' ') || ' ' || regexp_replace(array_to_string("tags", '|'), '[ .-]', '', 'g'))) || to_tsvector('pg_catalog.english', public.search_text(array_to_string("tags", ' '))), 'B')
		|| setweight(to_tsvector('pg_catalog.english', public.search_text("summary")), 'C')
		|| strip(to_tsvector('pg_catalog.english', public.search_text("description")))
$$;--> statement-breakpoint
ALTER TABLE "extensions" ADD COLUMN "search" tsvector GENERATED ALWAYS AS (public.extension_document("title", "slug", "tags", "summary", "description")) STORED NOT NULL;--> statement-breakpoint
-- Kept in the row: ranking reads it for every match, and out of the row it costs 17 times more reads. The update moves the rows written above.
ALTER TABLE "extensions" ALTER COLUMN "search" SET STORAGE MAIN;--> statement-breakpoint
CREATE INDEX "extensions_search_index" ON "extensions" USING gin ("search");--> statement-breakpoint
UPDATE "extensions" SET "title" = "title";
