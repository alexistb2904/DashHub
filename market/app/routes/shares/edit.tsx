import { and, count, eq, gt } from "drizzle-orm";
import { useMemo, useState } from "react";
import { Form, Link, data, redirect, useNavigation } from "react-router";
import { log } from "../../../server/audit";
import { canModerate, requireUser } from "../../../server/auth";
import { limitedKey } from "../../../server/cache";
import { db, shares } from "../../../server/db";
import { importSvgs, keepUploads, localSvg, purgeUploads } from "../../../server/imgur";
import { imageAllowed, rawImage } from "../../../server/markdown";
import { forgetShares, freeShareSlug } from "../../../server/share-store";
import { announceShareReview, later } from "../../../server/webhooks";
import { KINDS, type Kind, MAX_CHANGES, MAX_DESCRIPTION, firstCode, placeCode, previewOf, readChanges, readDescription, readShare } from "../../../server/shares";
import { Icon } from "../../components/Icon";
import { ImageField } from "../../components/ImageField";
import { useRequired } from "../../components/required";
import { LiveWidget, ThemeThumb } from "../../components/SharePreview";
import type { Route } from "./+types/edit";

const kindOf = (v: unknown): Kind => (v === "widget" ? "widget" : "theme");

async function load(params: { slug?: string }, request: Request) {
	const user = await requireUser(request);
	if (!params.slug) return { user, share: null };
	const share = await db.query.shares.findFirst({ where: eq(shares.slug, params.slug) });
	if (!share || share.authorId !== user.id || !new URL(request.url).pathname.startsWith(KINDS[share.kind].path)) throw new Response("Not found", { status: 404 });
	return { user, share };
}

export async function loader({ params, request }: Route.LoaderArgs) {
	const { user, share } = await load(params, request);
	return {
		staff: canModerate(user),
		share: share && { slug: share.slug, kind: share.kind, title: share.title, summary: share.summary, description: share.description ?? "", tags: share.tags, images: share.images, code: JSON.stringify(share.draft?.data ?? share.data, null, 2), refused: share.review === "refused" ? (share.reviewNote ?? "") : null },
		kind: share?.kind ?? kindOf(new URL(request.url).searchParams.get("kind")),
	};
}

type Errors = Partial<Record<"code" | "title" | "summary" | "description" | "changes" | "tags" | "images", string>>;

export async function action({ params, request }: Route.ActionArgs) {
	const { user, share } = await load(params, request);
	const f = await request.formData();
	const s = (k: string) => String(f.get(k) ?? "").trim();

	if (share && f.get("intent") === "delete") {
		if (s("confirm") !== share.slug) return data({ remove: `Type ${share.slug} to confirm.` }, { status: 400 });
		await purgeUploads({ shareIds: [share.id] });
		await db.delete(shares).where(eq(shares.id, share.id));
		await log(user.id, "delete", { type: "share", id: share.id, label: share.slug }, "Deleted by the author.");
		forgetShares();
		return redirect("/account");
	}

	const kind = share?.kind ?? kindOf(f.get("kind"));
	const errors: Errors = {};
	const title = s("title");
	const summary = s("summary").replace(/\s+/g, " ");
	const tags = [
		...new Set(
			s("tags")
				.toLowerCase()
				.split(",")
				.map((t) => t.trim())
				.filter(Boolean)
		),
	];
	let images = [...new Set(s("images").split(/\s+/).filter(Boolean).map(rawImage))];
	const read = readShare(kind, s("code"));
	const description = readDescription(f.get("description"));
	const changes = readChanges(share ? f.get("changes") : null);

	if (typeof read === "string") errors.code = read;
	if (title.length < 2 || title.length > 60) errors.title = "A title is 2 to 60 characters.";
	if (summary.length < 10 || summary.length > 200) errors.summary = "Write one sentence of 10 to 200 characters.";
	if ("error" in description) errors.description = description.error;
	if ("error" in changes) errors.changes = changes.error;
	if (tags.length > 8 || tags.some((t) => t.length > 24)) errors.tags = "Up to 8 tags of 24 characters at most.";
	if (images.length > 6) errors.images = "Up to 6 pictures.";
	else if (images.some((i) => !imageAllowed(i) && !localSvg(i))) errors.images = "Each picture must be an https link from GitHub, GitLab, Imgur or Discord.";

	// Most shares go public with no review, so one account adds a few a day.
	if (!share && !canModerate(user) && !Object.keys(errors).length) {
		const [{ today }] = await db
			.select({ today: count() })
			.from(shares)
			.where(and(eq(shares.authorId, user.id), gt(shares.createdAt, new Date(Date.now() - 24 * 60 * 60_000))));
		if (today >= 10) errors.code = "You shared 10 themes and widgets in the last day. Come back tomorrow for the next ones.";
	}
	if (!Object.keys(errors).length) images = await importSvgs(images, user.id).catch((e: Error) => ((errors.images = e.message), images));
	if (Object.keys(errors).length || typeof read === "string" || "error" in description || "error" in changes) return data({ errors }, { status: 400 });

	const values = { title, summary, description: description.value, tags, images };
	const sent = { data: read.data, flags: read.flags, preview: previewOf(kind, read.data), changes: changes.value };
	let saved;
	let before: typeof share = null;
	if (share) {
		/* The listing may have been reviewed or edited since the request began, and what is public is decided on its state now. */
		[before, saved] = await db.transaction(async (tx) => {
			const [now] = await tx.select().from(shares).where(eq(shares.id, share.id)).for("update");
			if (!now) throw new Response("Not found", { status: 404 });
			const [after] = await tx.update(shares).set({ ...values, ...placeCode(now, sent, canModerate(user)), updatedAt: new Date() }).where(eq(shares.id, share.id)).returning();
			return [now, after];
		});
		await log(user.id, "edit", { type: "share", id: share.id, label: share.slug });
	} else {
		[saved] = await db
			.insert(shares)
			.values({ ...values, ...firstCode(sent, canModerate(user)), kind, slug: await freeShareSlug(title, kind), authorId: user.id })
			.returning();
		await log(user.id, "submit", { type: "share", id: saved.id, label: saved.slug });
	}
	await keepUploads({ shareId: saved.id }, images, user.id);
	forgetShares();
	if (saved.review === "waiting" && before?.review !== "waiting" && !limitedKey(`review:${saved.id}`, 3, 60 * 60_000)) later(announceShareReview(saved.id));
	return redirect(`${KINDS[kind].path}/${saved.slug}`);
}

export function meta({ loaderData: d }: Route.MetaArgs) {
	return [{ title: d?.share ? `Edit ${d.share.title}` : "Share a theme or a widget" }, { name: "robots", content: "noindex" }];
}

function Check({ kind, code, staff }: { kind: Kind; code: string; staff: boolean }) {
	const read = useMemo(() => (code.trim() ? readShare(kind, code) : null), [kind, code]);
	if (!read) return null;
	if (typeof read === "string")
		return (
			<span className="error-text" role="status">
				{read}
			</span>
		);
	const p = previewOf(kind, read.data);
	return (
		<div className="share-check">
			{kind === "theme" ? (
				<ThemeThumb p={p} />
			) : (
				<div className="share-preview">
					<LiveWidget p={p} widget={(read.data as { widget?: unknown }).widget} />
				</div>
			)}
			<div role="status">
				<strong>
					{kind === "theme" ? "Theme" : "Widget"} "{read.data.name}" looks right.
				</strong>
				{read.flags?.html && <p className="hint">It runs its own HTML code{staff ? ". The page will say so." : ", so a moderator checks it before people see it."}</p>}
				{!!read.flags?.runs.length && <p className="hint">It can run {read.flags.runs.join(", ")}. The page lists these for visitors.</p>}
			</div>
		</div>
	);
}

export default function ShareEdit({ loaderData: d, actionData }: Route.ComponentProps) {
	const { share } = d;
	const a = actionData as { errors?: Errors; remove?: string } | undefined;
	const e: Errors = a?.errors ?? {};
	const busy = useNavigation().state === "submitting";
	const { missing, onSubmit } = useRequired();
	const [kind, setKind] = useState<Kind>(d.kind);
	const [code, setCode] = useState(share?.code ?? "");
	const [title, setTitle] = useState(share?.title ?? "");
	const field = (name: keyof Errors) => ({ name, "aria-invalid": !!e[name], "aria-describedby": e[name] ? `${name}-error` : `${name}-hint` });
	const Err = ({ name }: { name: keyof Errors }) =>
		e[name] ? (
			<span id={`${name}-error`} className="error-text" role="alert">
				{e[name]}
			</span>
		) : null;
	const paste = (text: string) => {
		setCode(text);
		if (title) return;
		try {
			const name = JSON.parse(text)?.name;
			if (typeof name === "string") setTitle(name.trim().slice(0, 60));
		} catch {}
	};

	return (
		<main id="main" className="page">
			<h1>{share ? `Edit ${share.title}` : "Share a theme or a widget"}</h1>
			<p className="lede">
				{share
					? "Changes show up right away, except HTML code, which a moderator checks first. People who already added it keep their copy."
					: "It goes live right away, except a widget with HTML code, which a moderator checks first. The site lists what a widget runs, so people know before they add it."}
			</p>

			{share?.refused != null && (
				<div className="banner notice-danger" style={{ marginBottom: 16 }} role="note">
					<Icon name="forbid" />
					<div>
						<strong>A moderator refused this code.</strong> {share.refused && <span className="pre">{share.refused} </span>}Change it and save to send it again.
					</div>
				</div>
			)}

			<div className="split">
				<Form method="post" className="form" noValidate onSubmit={onSubmit}>
					{!share && (
						<fieldset>
							<legend>What are you sharing?</legend>
							<div className="share-kind" role="radiogroup" aria-label="Kind">
								{(["theme", "widget"] as const).map((k) => (
									<label key={k} className="btn">
										<input type="radio" name="kind" value={k} checked={kind === k} onChange={() => setKind(k)} />
										{k === "theme" ? "A theme" : "A widget"}
									</label>
								))}
							</div>
						</fieldset>
					)}

					<fieldset>
						<legend>The code</legend>
						<label className="field share-code-field">
							<span>Code</span>
							<textarea
								{...field("code")}
								required
								spellCheck={false}
								value={code}
								onChange={(ev) => paste(ev.target.value)}
								placeholder={kind === "theme" ? '{ "dashhub_theme": 1, "name": "…", "accent": "#6b1a22", … }' : '{ "dashhub_widget": 1, "name": "…", "widget": { "type": "button", … } }'}
							/>
							<small id="code-hint">
								{kind === "theme"
									? "In DashHub, open Settings, Appearance, right-click your theme and choose Export, then paste the code here or pick the file."
									: "In the DashHub editor, right-click the widget and choose Copy widget code, then paste it here or pick a saved file."}
							</small>
							<Err name="code" />
						</label>
						<label className="btn" style={{ justifySelf: "start" }}>
							<Icon name="upload" size={18} />
							Pick a .json file
							<input
								type="file"
								accept=".json,application/json"
								className="sr"
								onChange={(ev) => ev.target.files?.[0]?.text().then(paste)}
							/>
						</label>
						<Check kind={kind} code={code} staff={d.staff} />
					</fieldset>

					<fieldset>
						<legend>The listing</legend>
						<label className="field">
							<span>Title</span>
							<input type="text" {...field("title")} required maxLength={60} value={title} onChange={(ev) => setTitle(ev.target.value)} />
							<small id="title-hint">What people see in the list.</small>
							<Err name="title" />
						</label>
						<label className="field">
							<span>One-line summary</span>
							<input
								type="text"
								{...field("summary")}
								required
								maxLength={200}
								defaultValue={share?.summary}
								placeholder={kind === "theme" ? "Warm dark tones with rounded corners." : "A mic mute key that turns red while you're live."}
							/>
							<small id="summary-hint">Say what it's for in one sentence.</small>
							<Err name="summary" />
						</label>
						<label className="field">
							<span>Tags</span>
							<input type="text" {...field("tags")} defaultValue={share?.tags.join(", ")} placeholder={kind === "theme" ? "dark, minimal" : "obs, streaming"} />
							<small id="tags-hint">Comma separated. They help search.</small>
							<Err name="tags" />
						</label>
							<label className="field">
								<span>Description</span>
								<textarea
									{...field("description")}
									rows={8}
									maxLength={MAX_DESCRIPTION}
									defaultValue={share?.description}
									placeholder={"## Setup\n\n1. Add the action…\n2. Allow the address…"}
								/>
								<small id="description-hint">Optional. Markdown works: steps, lists, links. Say which actions to add, addresses to allow or settings to change.</small>
								<Err name="description" />
							</label>
							{share && (
								<label className="field">
									<span>What changed</span>
									<textarea {...field("changes")} rows={3} maxLength={MAX_CHANGES} placeholder="Fixed the button colour on light themes." />
									<small id="changes-hint">Optional. A short plain note people see when an update is waiting. Kept only when the code changes.</small>
									<Err name="changes" />
								</label>
							)}
							<div className="field">
								<span>Pictures</span>
							<ImageField
								name="images"
								initial={share?.images ?? []}
								max={6}
								describedBy={e.images ? "images-error" : "images-hint"}
								invalid={!!e.images}
							/>
							<small id="images-hint">
								Optional. {kind === "theme" ? "The site draws a preview from the colors." : "A screenshot of the widget on a page helps. The first one is the cover."}
							</small>
							<Err name="images" />
						</div>
					</fieldset>

					<div className="submit">
						<button className="button primary" disabled={busy}>
							{busy ? "Saving…" : share ? "Save changes" : "Share it"}
						</button>
						{share && (
							<Link className="btn quiet" to={`${KINDS[share.kind].path}/${share.slug}`}>
								Cancel
							</Link>
						)}
						{(missing || Object.keys(e).length > 0) && (
							<span className="error-text" role="alert">
								{missing || "Some fields need a look."}
							</span>
						)}
					</div>
				</Form>

				<aside className="panel">
					<h2>Before you share it</h2>
					<ol className="steps-mini">
						<li>
							<strong>Check the text in it.</strong> A widget keeps its labels, links and HTML as you wrote them. Take out anything private.
						</li>
						<li>
							<strong>Name the extensions it needs</strong> in the <code>needs</code> list, so people know what to install.
						</li>
						<li>
							<strong>Keep it small.</strong> The code is 256 KB at most, so link big pictures instead of pasting them in.
						</li>
					</ol>
					<p className="hint" style={{ marginTop: 14, display: "flex", gap: 8 }}>
						<Icon name="info" size={16} />
						You can edit or delete it at any time. The moderators can turn a listing off if it breaks the rules.
					</p>
				</aside>
			</div>

			{share && (
				<section className="danger-zone" style={{ marginTop: 48, maxWidth: 720 }} aria-labelledby="delete-title">
					<h2 id="delete-title">Delete this listing</h2>
					<p>This removes the listing and its uploaded pictures right away. People who already added it keep their copy.</p>
					<Form method="post">
						<label className="sr" htmlFor="confirm">
							Type the listing name to confirm
						</label>
						<input id="confirm" type="text" name="confirm" placeholder={`Type ${share.slug} to confirm`} autoComplete="off" aria-invalid={!!a?.remove} />
						<button className="btn danger" name="intent" value="delete">
							<Icon name="trash" size={18} />
							Delete
						</button>
					</Form>
					{a?.remove && (
						<p className="error-text" role="alert">
							{a.remove}
						</p>
					)}
				</section>
			)}
		</main>
	);
}
