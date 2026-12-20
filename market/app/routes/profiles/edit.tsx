import { and, count, eq, gt } from "drizzle-orm";
import { Form, Link, data, redirect, useNavigation } from "react-router";
import { log } from "../../../server/audit";
import { canModerate, requireUser } from "../../../server/auth";
import { limitedKey } from "../../../server/cache";
import { db, packs } from "../../../server/db";
import { dependencyOptions, readDependencies } from "../../../server/dependencies";
import { importSvgs, keepUploads, localSvg, purgeUploads } from "../../../server/imgur";
import { imageAllowed, rawImage } from "../../../server/markdown";
import { freeSlug, readPack } from "../../../server/packs";
import { DependencyField } from "../../components/DependencyField";
import { Icon } from "../../components/Icon";
import { ImageField } from "../../components/ImageField";
import { useRequired } from "../../components/required";
import type { Route } from "./+types/edit";
import { announcePack, later } from "../../../server/webhooks";

async function load(params: { slug?: string }, request: Request) {
	const user = await requireUser(request);
	if (!params.slug) return { user, pack: null };
	const pack = await db.query.packs.findFirst({ where: eq(packs.slug, params.slug) });
	if (!pack || pack.authorId !== user.id) throw new Response("Not found", { status: 404 });
	return { user, pack };
}

export async function loader({ params, request }: Route.LoaderArgs) {
	const { pack } = await load(params, request);
	return { pack: pack && { ...pack, files: pack.files.length }, options: await dependencyOptions() };
}

type Errors = Partial<Record<"title" | "summary" | "description" | "repo" | "images" | "tags" | "dependencies", string>>;

export async function action({ params, request }: Route.ActionArgs) {
	const { user, pack } = await load(params, request);
	const f = await request.formData();
	const s = (k: string) => String(f.get(k) ?? "").trim();

	if (pack && f.get("intent") === "delete") {
		if (s("confirm") !== pack.slug) return data({ remove: `Type ${pack.slug} to confirm.` }, { status: 400 });
		await purgeUploads({ packIds: [pack.id] });
		await db.delete(packs).where(eq(packs.id, pack.id));
		await log(user.id, "delete", { type: "pack", id: pack.id, label: pack.slug }, "Deleted by the author.");
		return redirect("/account");
	}

	const errors: Errors = {};
	const title = s("title");
	const summary = s("summary").replace(/\s+/g, " ");
	const description = s("description");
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
	const repoUrl = s("repo");

	if (title.length < 2 || title.length > 60) errors.title = "A title is 2 to 60 characters.";
	if (summary.length < 10 || summary.length > 200) errors.summary = "Write one sentence of 10 to 200 characters.";
	if (description.length > 20_000) errors.description = "The description is limited to 20,000 characters.";
	if (!images.length) errors.images = "Add at least one picture of the profile, a screenshot of DashHub showing it works best.";
	else if (images.length > 8) errors.images = "Up to 8 pictures.";
	else if (images.some((i) => !imageAllowed(i) && !localSvg(i))) errors.images = "Each picture must be an https link from GitHub, GitLab, Imgur or Discord.";
	if (tags.length > 8 || tags.some((t) => t.length > 24)) errors.tags = "Up to 8 tags of 24 characters at most.";
	const dependencies = await readDependencies(s("dependencies"));
	if (typeof dependencies === "string") errors.dependencies = dependencies;
	if (!repoUrl) errors.repo = "Paste the link of the repository that holds the profile files.";

	// A profile goes public and is announced with no review, so one account shares a few a day.
	if (!pack && !canModerate(user) && !Object.keys(errors).length) {
		const [{ today }] = await db
			.select({ today: count() })
			.from(packs)
			.where(and(eq(packs.authorId, user.id), gt(packs.createdAt, new Date(Date.now() - 24 * 60 * 60_000))));
		if (today >= 3) errors.repo = "You shared 3 profiles in the last day. Put the next ones in the same repository, or come back tomorrow.";
	}
	let read: Awaited<ReturnType<typeof readPack>> | null = null;
	if (!Object.keys(errors).length && (!pack || pack.repoUrl !== repoUrl) && !canModerate(user) && limitedKey(`pack:${user.id}`, 10, 10 * 60_000))
		errors.repo = "That's a lot of tries. Wait a few minutes, then send it again.";
	if (!Object.keys(errors).length && (!pack || pack.repoUrl !== repoUrl)) {
		try {
			read = await readPack(repoUrl);
		} catch (e) {
			errors.repo = (e as Error).message;
		}
	}
	if (!Object.keys(errors).length) images = await importSvgs(images, user.id).catch((e: Error) => ((errors.images = e.message), images));
	if (Object.keys(errors).length) return data({ errors }, { status: 400 });

	const values = {
		title,
		summary,
		description,
		tags,
		images,
		dependencies: dependencies as Exclude<typeof dependencies, string>,
		updatedAt: new Date(),
		...(read ? { repoUrl: read.url, version: read.version, ref: read.ref, files: read.files, syncedAt: new Date(), syncError: null } : {}),
	};
	let saved;
	if (pack) {
		[saved] = await db.update(packs).set(values).where(eq(packs.id, pack.id)).returning();
		await log(user.id, "edit", { type: "pack", id: pack.id, label: pack.slug });
	} else {
		[saved] = await db
			.insert(packs)
			.values({ ...values, repoUrl: read!.url, slug: await freeSlug(title), authorId: user.id })
			.returning();
		await log(user.id, "submit", { type: "pack", id: saved.id, label: saved.slug });
		later(announcePack(saved.id));
	}
	await keepUploads({ packId: saved.id }, images, user.id);
	return redirect(`/profiles/${saved.slug}`);
}

export function meta({ loaderData: d }: Route.MetaArgs) {
	return [{ title: d?.pack ? `Edit ${d.pack.title}` : "Share a profile" }, { name: "robots", content: "noindex" }];
}

export default function PackEdit({ loaderData: d, actionData }: Route.ComponentProps) {
	const { pack } = d;
	const a = actionData as { errors?: Errors; remove?: string } | undefined;
	const e: Errors = a?.errors ?? {};
	const busy = useNavigation().state === "submitting";
	const { missing, onSubmit } = useRequired();
	const field = (name: keyof Errors) => ({ name, "aria-invalid": !!e[name], "aria-describedby": e[name] ? `${name}-error` : `${name}-hint` });
	const Err = ({ name }: { name: keyof Errors }) =>
		e[name] ? (
			<span id={`${name}-error`} className="error-text" role="alert">
				{e[name]}
			</span>
		) : null;

	return (
		<main id="main" className="page">
			<h1>{pack ? `Edit ${pack.title}` : "Share a profile"}</h1>
			<p className="lede">
				{pack
					? "Changes show up right away. To change the profiles themselves, push to the repository: the site reads it again about every 30 minutes."
					: "Profiles go live right away, with no review. We only check that the repository is public and holds at least one DashHub profile."}
			</p>

			<div className="split">
				<Form method="post" className="form" noValidate onSubmit={onSubmit}>
					<fieldset>
						<legend>The basics</legend>
						<label className="field">
							<span>Title</span>
							<input type="text" {...field("title")} required maxLength={60} defaultValue={pack?.title} placeholder="Streaming setup with OBS and Spotify" />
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
								defaultValue={pack?.summary}
								placeholder="Scenes, mic mute, alerts and music on one page."
							/>
							<small id="summary-hint">Say what it's for in one sentence.</small>
							<Err name="summary" />
						</label>
						<label className="field">
							<span>Tags</span>
							<input type="text" {...field("tags")} defaultValue={pack?.tags.join(", ")} placeholder="streaming, obs, music" />
							<small id="tags-hint">Comma separated. They help search.</small>
							<Err name="tags" />
						</label>
					</fieldset>

					<fieldset>
						<legend>Profiles</legend>
						<label className="field">
							<span>Repository</span>
							<input
								type="url"
								{...field("repo")}
								required
								defaultValue={pack?.repoUrl}
								placeholder="https://github.com/you/my-dashhub-profiles"
								spellCheck={false}
							/>
							<small id="repo-hint">
								A public GitHub or GitLab repository with one or more .json files exported from DashHub. Every one of them is listed.
								{pack && ` ${pack.files} ${pack.files === 1 ? "profile was" : "profiles were"} found the last time.`}
							</small>
							<Err name="repo" />
						</label>
					</fieldset>

					<fieldset>
						<legend>Pictures</legend>
						<div className="field">
							<span>Pictures</span>
							<ImageField
								name="images"
								initial={pack?.images ?? []}
								max={8}
								required="a picture"
								describedBy={e.images ? "images-error" : "images-hint"}
								invalid={!!e.images}
							/>
							<small id="images-hint">At least one. A screenshot of the profile running in DashHub works best. The first picture is the cover.</small>
							<Err name="images" />
						</div>
					</fieldset>

					<fieldset>
						<legend>Dependencies</legend>
						<div className="field">
							<DependencyField
								initial={pack?.dependencies ?? []}
								options={d.options}
								describedBy={e.dependencies ? "dependencies-error" : "dependencies-hint"}
								invalid={!!e.dependencies}
							/>
							<small id="dependencies-hint">Optional. Extensions and apps the profile's keys rely on. The extensions named in the files show up on their own.</small>
							<Err name="dependencies" />
						</div>
					</fieldset>

					<fieldset>
						<legend>Description</legend>
						<label className="field">
							<span>Full description</span>
							<textarea
								{...field("description")}
								rows={10}
								maxLength={20000}
								defaultValue={pack?.description}
								placeholder={"## What's in it\n\n- A page for…\n\n## Before you import\n\n1. …"}
							/>
							<small id="description-hint">Markdown. Pictures must come from GitHub, GitLab, Imgur or Discord.</small>
							<Err name="description" />
						</label>
					</fieldset>

					<div className="submit">
						<button className="button primary" disabled={busy}>
							{busy ? "Reading the repository…" : pack ? "Save changes" : "Share it"}
						</button>
						{pack && (
							<Link className="btn quiet" to={`/profiles/${pack.slug}`}>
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
							<strong>Export the profile</strong> from DashHub: open the Profiles panel and choose Export. You get a .json file.
						</li>
						<li>
							<strong>Push it to a public repository</strong> on GitHub or GitLab. Put several files in it to share a whole setup.
						</li>
						<li>
							<strong>Push a tag</strong> such as <code>v1.0.0</code> if you want version numbers. Without one, the site reads the default branch.
						</li>
					</ol>
					<p className="hint" style={{ marginTop: 14, display: "flex", gap: 8 }}>
						<Icon name="info" size={16} />
						Exports leave out tokens and passwords. Look through the files anyway before you push them.
					</p>
				</aside>
			</div>

			{pack && (
				<section className="danger-zone" style={{ marginTop: 48, maxWidth: 720 }} aria-labelledby="delete-title">
					<h2 id="delete-title">Delete this listing</h2>
					<p>This removes the listing and its uploaded pictures right away. Your repository isn't touched, and people who downloaded a profile keep it.</p>
					<Form method="post">
						<label className="sr" htmlFor="confirm">
							Type the listing name to confirm
						</label>
						<input id="confirm" type="text" name="confirm" placeholder={`Type ${pack.slug} to confirm`} autoComplete="off" aria-invalid={!!a?.remove} />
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
