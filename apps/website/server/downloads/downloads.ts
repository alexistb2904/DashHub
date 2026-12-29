import { sql } from "drizzle-orm";
import { tally } from "./counter";
import { db } from "../db";

const values = (counts: Map<number, number>) =>
	sql.join(
		[...counts].map(([id, n]) => sql`(${id}::int, ${n}::int)`),
		sql`, `
	);

const bump = (table: "extensions" | "packs" | "shares", counts: Map<number, number>, run: Pick<typeof db, "execute"> = db) =>
	run.execute(sql`update ${sql.identifier(table)} set downloads = downloads + v.n from (values ${values(counts)}) as v(id, n) where ${sql.identifier(table)}.id = v.id`);

export const packDownloads = tally((counts) => bump("packs", counts));
export const shareDownloads = tally((counts) => bump("shares", counts));
export const extensionDownloads = tally((counts) =>
	db.transaction(async (tx) => {
		await bump("extensions", counts, tx);
		await tx.execute(
			sql`insert into downloads_daily (extension_id, day, count) select v.id, ${new Date().toISOString().slice(0, 10)}::date, v.n from (values ${values(counts)}) as v(id, n) join extensions on extensions.id = v.id on conflict (extension_id, day) do update set count = downloads_daily.count + excluded.count`
		);
	})
);
