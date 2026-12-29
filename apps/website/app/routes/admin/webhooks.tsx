import { desc, eq } from "drizzle-orm";
import { data, useFetcher } from "react-router";
import { requireOwner } from "../../../server/auth";
import { db, extensions, packs, shares } from "../../../server/db";
import { HOOKS, type Hook } from "../../webhooks";
import {
	announceExtension,
	announcePack,
	announceReview,
	announceShareReview,
	dashhubReleases,
	getHooks,
	sendChangelog,
	setHook,
	validWebhook,
} from "../../../server/announcements/webhooks";
import { Head } from "../../components/admin/ui";
import { Icon } from "../../components/ui/Icon";
import type { Route } from "./+types/webhooks";

type Result = { ok?: string; error?: string };

export async function loader({ request }: Route.LoaderArgs) {
	await requireOwner(request);
	return { hooks: await getHooks() };
}

async function test(hook: Hook) {
	if (hook === "extensions") {
		const [e] = await db.select({ id: extensions.id }).from(extensions).where(eq(extensions.status, "published")).orderBy(desc(extensions.publishedAt)).limit(1);
		if (!e) throw new Error("There's no published extension to show yet.");
		await announceExtension(e.id);
	} else if (hook === "review") {
		const [e] = await db.select({ id: extensions.id }).from(extensions).where(eq(extensions.status, "pending")).orderBy(desc(extensions.updatedAt)).limit(1);
		const [s] = e ? [] : await db.select({ id: shares.id }).from(shares).where(eq(shares.review, "waiting")).orderBy(desc(shares.updatedAt)).limit(1);
		if (!e && !s) throw new Error("There's nothing waiting for review to show yet.");
		await (e ? announceReview(e.id, "submitted") : announceShareReview(s.id));
	} else if (hook === "profiles") {
		const [p] = await db.select({ id: packs.id }).from(packs).orderBy(desc(packs.createdAt)).limit(1);
		if (!p) throw new Error("There's no shared profile to show yet.");
		await announcePack(p.id);
	} else {
		const [r] = await dashhubReleases();
		if (!r) throw new Error("DashHub has no published release on GitHub yet.");
		await sendChangelog(r, r.body);
	}
}

export async function action({ request }: Route.ActionArgs) {
	await requireOwner(request);
	const f = await request.formData();
	const hook = String(f.get("hook")) as Hook;
	if (!(hook in HOOKS)) return data<Result>({ error: "Unknown webhook." }, { status: 400 });
	const url = String(f.get("url") ?? "").trim();
	if (url && !validWebhook(url)) return data<Result>({ error: "Paste a Discord webhook link: https://discord.com/api/webhooks/…" }, { status: 400 });
	await setHook(hook, url);
	if (f.get("intent") !== "test") return { ok: url ? "Saved." : "Removed. Nothing is posted for this one." };
	if (!url) return data<Result>({ error: "Paste the webhook link first." }, { status: 400 });
	try {
		await test(hook);
		return { ok: "Saved and sent. Check the channel." };
	} catch (e) {
		return data<Result>({ error: (e as Error).message }, { status: 502 });
	}
}

export const meta = () => [{ title: "Webhooks · Admin" }, { name: "robots", content: "noindex" }];

function HookForm({ hook, value }: { hook: Hook; value: string }) {
	const f = useFetcher<Result>();
	const busy = f.state !== "idle";
	return (
		<f.Form method="post" className="control">
			<input type="hidden" name="hook" value={hook} />
			<h3>
				<Icon name="discord" size={16} />
				<label htmlFor={`hook-${hook}`}>{HOOKS[hook].label}</label>
				{value && <span className="flag">On</span>}
			</h3>
			<p id={`hook-${hook}-hint`}>{HOOKS[hook].hint}</p>
			<input
				id={`hook-${hook}`}
				type="url"
				name="url"
				defaultValue={value}
				placeholder="https://discord.com/api/webhooks/…"
				aria-describedby={`hook-${hook}-hint`}
				autoComplete="off"
				spellCheck={false}
			/>
			<div className="row">
				<button className="btn primary" name="intent" value="save" disabled={busy}>
					Save
				</button>
				<button className="btn" name="intent" value="test" disabled={busy}>
					Save and send a test
				</button>
				{f.state === "idle" && f.data && (
					<span className={f.data.error ? "error-text" : "hint"} role={f.data.error ? "alert" : "status"}>
						{f.data.error ?? f.data.ok}
					</span>
				)}
			</div>
		</f.Form>
	);
}

export default function AdminWebhooks({ loaderData: d }: Route.ComponentProps) {
	return (
		<>
			<Head
				title="Webhooks"
				sub="Where the site posts on Discord. In the Discord channel's settings, open Integrations, then Webhooks, create one and copy its link here. Leave a field empty to post nothing."
			/>
			<section className="box" aria-label="Discord webhooks">
				{(Object.keys(HOOKS) as Hook[]).map((h) => (
					<HookForm key={h} hook={h} value={d.hooks[h]} />
				))}
			</section>
			<p className="hint">Only the accounts listed in ADMINS on the server see this page. The test posts a recent item, as people will see it.</p>
		</>
	);
}
