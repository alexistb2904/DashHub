import { drizzle } from "drizzle-orm/postgres-js";
import { migrate } from "drizzle-orm/postgres-js/migrator";
import { join } from "node:path";
import postgres from "postgres";
import { env } from "../env.ts";
import * as schema from "./schema.ts";

if (!env.databaseUrl) throw new Error("DATABASE_URL is not set");

const client = postgres(env.databaseUrl, { max: 10, onnotice: () => {} });
export const db = drizzle(client, { schema });
export * from "./schema.ts";

/** The pattern of a LIKE search for the text itself, wherever it is: its own %, _ and \ match only themselves. */
export const containing = (q: string) => `%${q.replace(/[%_\\]/g, "\\$&")}%`;

export async function migrateDb() {
	await migrate(db, { migrationsFolder: join(process.cwd(), "drizzle") });
}
