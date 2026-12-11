import { eq } from "drizzle-orm";
import { limitedKey } from "../../../server/cache";
import { Form, Link, data, redirect, useFetcher, useNavigation } from "react-router";
import { log } from "../../../server/audit";
import { canModerate, requireUser } from "../../../server/auth";
import { CATEGORIES } from "../../categories";
import { db, extensions, releases } from "../../../server/db";
import { importSvgs, keepUploads, localSvg, purgeUploads, uploadsEnabled } from "../../../server/imgur";
import { say, thread } from "../../../server/review";
import { imageAllowed, rawImage, youtubeId } from "../../../server/markdown";
import { dependencyOptions, readDependencies } from "../../../server/dependencies";
import { SLUG, describe, hasFile, listTags, parseRepo, readManifest } from "../../../server/repos";
import { syncExtension } from "../../../server/sync";
import { announceReview, later } from "../../../server/webhooks";
import { Icon } from "../../components/Icon";
import { DependencyField } from "../../components/DependencyField";
import { ImageField } from "../../components/ImageField";
import type { Dependency } from "../../dependencies";
import { useRequired } from "../../components/required";
import { useDraft } from "../../components/draft";
import { Thread } from "../../components/Thread";
import { STATUS } from "../../status";
import type { Route } from "./+types/edit";

async function load(params: { slug?: string }, request: Request) {
	const user = await requireUser(request);
	if (!params.slug) return { user, ext: null };
	const ext = await db.query.extensions.findFirst({ where: eq(extensions.slug, params.slug) });
	if (!ext || ext.builtin || (ext.authorId !== user.id && !canModerate(user))) throw new Response("Not found", { status: 404 });
	return { user, ext };
}

export async function loader({ params, request }: Route.LoaderArgs) {
	const { user, ext } = await load(params, request);
	return {
		ext,
		mod: canModerate(user),
		owner: !ext || ext.authorId === user.id,
		uploads: uploadsEnabled(),
		options: await dependencyOptions(ext?.slug),
		thread: ext ? await thread(ext.id, false) : [],
	};
}

type Errors = Partial<Record<"slug" | "title" | "summary" | "description" | "repo" | "youtube" | "images" | "logo" | "tags" | "dependencies" | "form", string>>;

export async function action(args: Route.ActionArgs) {
	try {
		return await save(args);
	} catch (e) {
		if (e instanceof Response) throw e;
		console.error(`Saving extension ${args.params.slug ?? "(new)"} failed:`, e);
		// Drizzle wraps the database error and puts the whole query in its own message.
		const root = e instanceof Error && e.cause instanceof Error ? e.cause : e;
		const message = (root instanceof Error ? root.message : String(root)).replace(/\0/g, "");
		const user = await requireUser(args.request);
		const detail = root instanceof Error ? (root.stack ?? message) : message;
		await log(user.id, "error", { type: "extension", id: null, label: args.params.slug ?? "a new extension" }, detail.replace(/\0/g, "")).catch(() => {});
		const form = `Saving failed on our side: ${message.replace(/\.$/, "")}. What you typed is kept, try again in a moment.`;
		return data({ errors: { form } as Errors }, { status: 500 });
	}
}

async function save({ params, request }: Route.ActionArgs) {
	const { user, ext } = await load(params, request);
	const f = await request.formData();
	const s = (k: string) => String(f.get(k) ?? "").replace(/\0/g, "").trim();
	const mod = canModerate(user);
	const target = ext && { type: "extension" as const, id: ext.id, label: ext.slug };

	if (ext && f.get("intent") === "reply") {
		const body = s("body");
		if (body.length < 2 || body.length > 4000) return data({ reply: "A message is 2 to 4,000 characters." }, { status: 400 });
		if (!mod && limitedKey(`reply:${user.id}`, 10, 10 * 60_000)) return data({ reply: "That's a lot of messages. Wait a few minutes." }, { status: 429 });
		await say(ext.id, user.id, "message", body);
		return { replied: true };
	}
	if (ext && f.get("intent") === "delete") {
		if (ext.authorId !== user.id) throw new Response("Not found", { status: 404 });
		if (s("confirm") !== ext.slug) return data({ remove: `Type ${ext.slug} to confirm.` }, { status: 400 });
		await purgeUploads({ extensionIds: [ext.id] });
		await db.delete(extensions).where(eq(extensions.id, ext.id));
		await log(user.id, "delete", target!, "Deleted by the author.");
		return redirect("/account");
	}
	if (ext?.locked && !mod) return data({ errors: { form: "The moderators locked this listing. Write to them below if something needs to change." } as Errors }, { status: 403 });

	const errors: Errors = {};

	const slug = ext?.slug ?? s("slug").toLowerCase();
	const title = s("title");
	const summary = s("summary").replace(/\s+/g, " ");
	const description = s("description");
	const category = CATEGORIES.some((c) => c.id === s("category")) ? s("category") : "other";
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
	let logo = s("logo") ? rawImage(s("logo")) : null;
	const yt = s("youtube");
	const video = yt ? youtubeId(yt) : null;
	const repo = parseRepo(s("repo"));

	if (!ext) {
		if (!SLUG.test(slug)) errors.slug = "Use 2 to 40 lowercase letters, digits or _, starting with a letter. It must match the plugin id.";
		else if (await db.query.extensions.findFirst({ where: eq(extensions.slug, slug), columns: { id: true } })) errors.slug = "That name is already taken.";
	}
	if (title.length < 2 || title.length > 60) errors.title = "A title is 2 to 60 characters.";
	if (summary.length < 10 || summary.length > 200) errors.summary = "Write one sentence of 10 to 200 characters.";
	if (description.length > 20_000) errors.description = "The description is limited to 20,000 characters.";
	if (!repo) errors.repo = "Paste the link of a public repository on github.com or gitlab.com.";
	if (yt && !video) errors.youtube = "That doesn't look like a YouTube video link.";
	if (images.length > 8) errors.images = "Up to 8 pictures.";
	else if (images.some((i) => !imageAllowed(i) && !localSvg(i))) errors.images = "Each picture must be an https link from GitHub, GitLab, Imgur or Discord.";
	if (logo && !imageAllowed(logo) && !localSvg(logo)) errors.logo = "The logo must be an https link from GitHub, GitLab, Imgur or Discord.";
	if (tags.length > 8 || tags.some((t) => t.length > 24)) errors.tags = "Up to 8 tags of 24 characters at most.";
	const dependencies = await readDependencies(s("dependencies"), slug);
	if (typeof dependencies === "string") errors.dependencies = dependencies;

	// The first submission has to show one valid release, so the review looks at something installable.
	const moved = !!ext && !!repo && ext.repoUrl !== repo.url;
	let repoId: string | undefined;
	if (!Object.keys(errors).length && repo && (!ext || moved) && !mod && limitedKey(`submit:${user.id}`, 10, 10 * 60_000))
		errors.repo = "That's a lot of tries. Wait a few minutes, then send it again.";
	if (!Object.keys(errors).length && repo && (!ext || moved)) {
		try {
			repoId = (await describe(repo)).id;
			const tags = await listTags(repo);
			if (!tags.length) errors.repo = "This repository has no version tag yet. Push a tag like v1.0.0 first.";
			else {
				const manifest = await readManifest(repo, tags[0].name, slug);
				if (typeof manifest === "string") errors.repo = manifest;
				else if (!(await hasFile(repo, tags[0].name, "plugin.py"))) errors.repo = `${tags[0].name}: no plugin.py at the root of the repository.`;
			}
		} catch (e) {
			errors.repo = (e as Error).message;
		}
	}
	if (!Object.keys(errors).length) {
		images = await importSvgs(images, user.id).catch((e: Error) => ((errors.images = e.message), images));
		if (logo) logo = (await importSvgs([logo], user.id).catch((e: Error) => ((errors.logo = e.message), [logo])))[0];
	}
	if (Object.keys(errors).length) return data({ errors }, { status: 400 });

	const values = {
		title,
		summary,
		description,
		category,
		tags,
		images,
		logo,
		youtubeId: video,
		repoUrl: repo!.url,
		dependencies: dependencies as Dependency[],
		updatedAt: new Date(),
		...(repoId ? { repoId } : {}),
	};
	let saved;
	if (ext) {
		// The review covered one repository. Another one is new code, so an author's change goes back to the queue.
		const again = moved && !mod && ext.status === "published";
		const back = again || (ext.authorId === user.id && (ext.status === "rejected" || ext.status === "changes"));
		if (moved) await db.delete(releases).where(eq(releases.extensionId, ext.id));
		[saved] = await db
			.update(extensions)
			.set({ ...values, ...(back ? { status: "pending" as const, reviewNote: null } : {}) })
			.where(eq(extensions.id, ext.id))
			.returning();
		if (back) {
			await say(ext.id, user.id, "resubmit", again ? `Repository changed from ${ext.repoUrl} to ${repo!.url}.` : s("note"));
			await log(user.id, "resubmit", target!);
		} else await log(user.id, "edit", target!, ext.authorId === user.id ? null : "Edited by a moderator.");
	} else {
		[saved] = await db
			.insert(extensions)
			.values({ ...values, slug, authorId: user.id, status: "pending" })
			.returning();
		await say(saved.id, user.id, "submit", s("note"));
		await log(user.id, "submit", { type: "extension", id: saved.id, label: saved.slug });
	}
	await keepUploads({ extensionId: saved.id }, logo ? [...images, logo] : images);
	if (!ext || ext.repoUrl !== saved.repoUrl) await syncExtension(saved, { notifyReview: false });
	if (saved.status === "pending" && (!ext || ext.authorId === user.id)) later(announceReview(saved.id, !ext || ext.status !== "pending" ? "submitted" : "updated"));
	if (!ext) return redirect(`/extensions/${saved.slug}?submitted`);
	return redirect(mod && ext.authorId !== user.id ? `/admin/extensions/${saved.slug}` : `/extensions/${saved.slug}`);
}

export function meta({ loaderData: data }: Route.MetaArgs) {
	return [{ title: data?.ext ? `Edit ${data.ext.title}` : "Submit an extension" }, { name: "robots", content: "noindex" }];
}

const lines = (v?: string) => v?.split("\n").filter(Boolean);
const json = (v?: string): Dependency[] | undefined => {
	try {
		return v ? JSON.parse(v) : undefined;
	} catch {}
};

export default function Edit({ loaderData: d, actionData }: Route.ComponentProps) {
	const { ext } = d;
	const a = actionData as { errors?: Errors; remove?: string } | undefined;
	const e: Errors = a?.errors ?? {};
	const busy = useNavigation().state === "submitting";
	const { missing, onSubmit } = useRequired();
	const { draft, ref, discard } = useDraft(`draft:extension:${ext?.slug ?? "new"}`);
	const locked = !!ext?.locked && !d.mod;
	const back = !!ext && d.owner && (ext.status === "rejected" || ext.status === "changes");
	const field = (name: keyof Errors) => ({ name, "aria-invalid": !!e[name], "aria-describedby": e[name] ? `${name}-error` : `${name}-hint` });
	const Err = ({ name }: { name: keyof Errors }) =>
		e[name] ? (
			<span id={`${name}-error`} className="error-text" role="alert">
				{e[name]}
			</span>
		) : null;

	return (
		<main id="main" className="page">
			<h1>{ext ? `Edit ${ext.title}` : "Submit an extension"}</h1>
			<p className="lede">
				{!ext
					? "A moderator looks at the first submission. After that, every tag you push becomes a new version on its own, with no new review."
					: back
						? "Make the changes the moderators asked for, then send it back. It goes into the review queue again."
						: "Changes show up right away, except a new repository, which a moderator reviews first. New versions don't go through here: push a new tag to the repository."}
			</p>

			{ext && d.owner && (ext.status !== "published" || d.thread.length > 0) && <Review ext={ext} thread={d.thread} />}

			{locked && (
				<div className="banner warn" role="status" style={{ marginTop: 24 }}>
					<Icon name="lock" />
					<div>
						<strong>The moderators locked this listing.</strong> You can't change it for now. If something needs to change, write to them in the review conversation
						above.
					</div>
				</div>
			)}

			{draft && !locked && (
				<div className="banner" role="status" style={{ marginTop: 24 }}>
					<Icon name="info" />
					<div>
						<strong>We kept what you typed here last time.</strong> It hasn't been sent yet.{" "}
						<button type="button" className="btn quiet" onClick={discard}>
							Start over
						</button>
					</div>
				</div>
			)}

			<div className="split">
				<Form method="post" className="form" noValidate onSubmit={onSubmit} ref={ref} key={draft ? "draft" : "saved"}>
					<fieldset disabled={locked} className="plain">
						<fieldset>
							<legend>The basics</legend>
							{!ext && (
								<label className="field">
									<span>Name in DashHub</span>
									<input
										type="text"
										{...field("slug")}
										required
										defaultValue={draft?.slug}
										pattern="[a-z][a-z0-9_]{1,39}"
										placeholder="my_extension"
										autoComplete="off"
										spellCheck={false}
									/>
									<small id="slug-hint">The plugin id, the folder name and the "id" in dashhub.json. It can't change later.</small>
									<Err name="slug" />
								</label>
							)}
							<label className="field">
								<span>Title</span>
								<input
									type="text"
									{...field("title")}
									required
									maxLength={60}
									defaultValue={draft?.title ?? ext?.title}
									placeholder="Stream Deck for Philips Hue"
								/>
								<small id="title-hint">What people see in the catalog.</small>
								<Err name="title" />
							</label>
							<label className="field">
								<span>One-line summary</span>
								<input
									type="text"
									{...field("summary")}
									required
									maxLength={200}
									defaultValue={draft?.summary ?? ext?.summary}
									placeholder="Lights, rooms and scenes on your deck, through the Hue Bridge."
								/>
								<small id="summary-hint">Say what it does in one sentence. It shows on the card and in search engines.</small>
								<Err name="summary" />
							</label>
							<div className="row2">
								<label className="field">
									<span>Category</span>
									<select name="category" defaultValue={draft?.category ?? ext?.category ?? "other"}>
										{CATEGORIES.map((c) => (
											<option key={c.id} value={c.id}>
												{c.name}
											</option>
										))}
									</select>
								</label>
								<label className="field">
									<span>Tags</span>
									<input type="text" {...field("tags")} defaultValue={draft?.tags ?? ext?.tags.join(", ")} placeholder="obs, scenes, streaming" />
									<small id="tags-hint">Comma separated. They help search.</small>
									<Err name="tags" />
								</label>
							</div>
						</fieldset>

						<fieldset>
							<legend>Logo</legend>
							<div className="field">
								<ImageField
									name="logo"
									initial={lines(draft?.logo) ?? (ext?.logo ? [ext.logo] : [])}
									max={1}
									square
									uploads={d.uploads}
									describedBy={e.logo ? "logo-error" : "logo-hint"}
									invalid={!!e.logo}
								/>
								<small id="logo-hint">
									Optional. A square SVG, or a square picture of at least 256 by 256 pixels. It shows next to the title. Without one, the first letter of the
									title stands in.
								</small>
								<Err name="logo" />
							</div>
						</fieldset>

						<fieldset>
							<legend>Code</legend>
							<label className="field">
								<span>Repository</span>
								<input
									type="url"
									{...field("repo")}
									required
									defaultValue={draft?.repo ?? ext?.repoUrl}
									placeholder="https://github.com/you/dashhub-my-extension"
									spellCheck={false}
								/>
								<small id="repo-hint">A public GitHub or GitLab repository. Its root is the plugin folder, with plugin.py and dashhub.json.</small>
								<Err name="repo" />
							</label>
						</fieldset>

						<fieldset>
							<legend>Dependencies</legend>
							<div className="field">
								<DependencyField
									initial={json(draft?.dependencies) ?? ext?.dependencies ?? []}
									options={d.options}
									describedBy={e.dependencies ? "dependencies-error" : "dependencies-hint"}
									invalid={!!e.dependencies}
								/>
								<small id="dependencies-hint">
									Optional. Other extensions it builds on, such as a library, and apps that must be installed for it to work, with a link to get them. People see
									the list before they install.
								</small>
								<Err name="dependencies" />
							</div>
						</fieldset>

						<fieldset>
							<legend>Description</legend>
							<label className="field">
								<span>Full description</span>
								<textarea
									{...field("description")}
									rows={14}
									maxLength={20000}
									defaultValue={draft?.description ?? ext?.description}
									placeholder={"## What it does\n\n- A key that…\n- A widget that…\n\n## Setup\n\n1. …"}
								/>
								<small id="description-hint">
									Markdown: headings, lists, links, code, tables and pictures. Raw HTML is shown as text. Pictures must come from GitHub, GitLab, Imgur or
									Discord.
								</small>
								<Err name="description" />
							</label>
						</fieldset>

						<fieldset>
							<legend>Pictures and video</legend>
							<div className="field">
								<span>Pictures</span>
								<ImageField
									name="images"
									initial={lines(draft?.images) ?? ext?.images ?? []}
									max={8}
									uploads={d.uploads}
									describedBy={e.images ? "images-error" : "images-hint"}
									invalid={!!e.images}
								/>
								<small id="images-hint">
									Up to 8. The first one is the cover, use the arrows to change the order. 16:9 screenshots look best.
									{!d.uploads && d.mod && " Moderators only: uploading is off until IMGUR_CLIENT_ID is set on the server, so people can only paste links."}
								</small>
								<Err name="images" />
							</div>
							<label className="field">
								<span>YouTube video</span>
								<input
									type="url"
									{...field("youtube")}
									defaultValue={draft?.youtube ?? (ext?.youtubeId ? `https://www.youtube.com/watch?v=${ext.youtubeId}` : "")}
									placeholder="https://www.youtube.com/watch?v=…"
								/>
								<small id="youtube-hint">Optional. It plays muted when someone points at the card, and on the extension page.</small>
								<Err name="youtube" />
							</label>
						</fieldset>

						{(!ext || back) && (
							<fieldset>
								<legend>For the moderators</legend>
								<label className="field">
									<span>Note</span>
									<textarea
										name="note"
										defaultValue={draft?.note}
										rows={3}
										maxLength={4000}
										placeholder={
											back ? "What you changed." : "Anything that helps the review: how to test it, an account it needs, why it asks for a permission."
										}
										aria-describedby="note-hint"
									/>
									<small id="note-hint">Optional. Only the moderators see it.</small>
								</label>
							</fieldset>
						)}

						<div className="submit">
							<button className="button primary" disabled={busy}>
								{busy ? "Checking the repository…" : !ext ? "Send for review" : back ? "Send back for review" : "Save changes"}
							</button>
							{ext && (
								<Link className="btn quiet" to={d.mod && !d.owner ? `/admin/extensions/${ext.slug}` : `/extensions/${ext.slug}`}>
									Cancel
								</Link>
							)}
							{(missing || Object.keys(e).length > 0) && (
								<span className="error-text" role="alert">
									{missing || e.form || "Some fields need a look."}
								</span>
							)}
						</div>
					</fieldset>
				</Form>

				<aside className="panel">
					<h2>Before you send it</h2>
					<ol className="steps-mini">
						<li>
							<strong>Put the plugin at the root</strong> of a public repository: <code>plugin.py</code>, <code>locales/</code> and the rest.
						</li>
						<li>
							<strong>Add dashhub.json</strong> next to it:
							<br />
							<code>{'{"id": "my_extension", "dashhub": "0.2.8"}'}</code>
							<br />
							<code>dashhub</code> is the DashHub version you tested with.
						</li>
						<li>
							<strong>Push a tag</strong> such as <code>v1.0.0</code>. Each tag that holds a valid dashhub.json becomes a version.
						</li>
						<li>
							<strong>Push a new tag for every change</strong>, even a small fix. A version stays on the commit it was first seen with, so moving a tag changes
							nothing.
						</li>
						<li>
							<strong>Write release notes</strong> in a GitHub or GitLab release for that tag if you like. They show under the version.
						</li>
					</ol>
					<p className="hint" style={{ marginTop: 14 }}>
						<Link to="/publishing">Read the full guide</Link>
					</p>
					<p className="hint" style={{ marginTop: 14, display: "flex", gap: 8 }}>
						<Icon name="info" size={16} />
						Reviews check that the extension does what it says. They are not a security audit.
					</p>
				</aside>
			</div>

			{ext && d.owner && (
				<section className="danger-zone" style={{ marginTop: 48, maxWidth: 720 }} aria-labelledby="delete-title">
					<h2 id="delete-title">Delete this extension</h2>
					<p>
						This removes the listing, its versions, likes, comments and uploaded pictures, right away. It can't be undone. Your repository isn't touched, and people who
						installed it keep their copy.
					</p>
					<Form method="post">
						<label className="sr" htmlFor="confirm">
							Type the extension name to confirm
						</label>
						<input id="confirm" type="text" name="confirm" placeholder={`Type ${ext.slug} to confirm`} autoComplete="off" aria-invalid={!!a?.remove} />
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

function Review({ ext, thread }: { ext: NonNullable<Route.ComponentProps["loaderData"]["ext"]>; thread: Route.ComponentProps["loaderData"]["thread"] }) {
	const f = useFetcher<{ reply?: string; replied?: boolean }>();
	return (
		<section className="review-box" aria-labelledby="review-title">
			<div className="review-head">
				<h2 id="review-title">Review</h2>
				<span className={`status ${ext.status}`}>{STATUS[ext.status]}</span>
			</div>
			{thread.length ? <Thread messages={thread} /> : <p className="hint">No messages yet. A moderator will look at it soon.</p>}
			<f.Form method="post" className="reply" key={f.data?.replied ? thread.length : "reply"}>
				<label className="sr" htmlFor="reply-body">
					Message to the moderators
				</label>
				<textarea id="reply-body" name="body" rows={2} minLength={2} maxLength={4000} placeholder="Reply to the moderators" aria-invalid={!!f.data?.reply} />
				<button className="btn" name="intent" value="reply" disabled={f.state !== "idle"}>
					<Icon name="message" size={18} />
					{f.state !== "idle" ? "Sending…" : "Send"}
				</button>
				{f.data?.reply && (
					<span className="error-text" role="alert">
						{f.data.reply}
					</span>
				)}
			</f.Form>
		</section>
	);
}
