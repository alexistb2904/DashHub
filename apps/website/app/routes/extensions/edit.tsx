import { eq } from "drizzle-orm";
import { limitedKey } from "../../../server/cache";
import { data, useFetcher, useNavigation } from "react-router";
import { log } from "../../../server/admin/audit";
import { canModerate, requireUser } from "../../../server/accounts/auth";
import { CATEGORIES } from "../../categories";
import { db, extensions, releases } from "../../../server/db";
import { importSvgs, keepUploads, localSvg, purgeUploads } from "../../../server/pictures/imgur";
import { say, thread } from "../../../server/extensions/review";
import { imageAllowed, rawImage, youtubeId } from "../../../server/markdown";
import { dependencyOptions, readDependencies } from "../../../server/extensions/dependencies";
import { SLUG, describe, hasFile, listTags, parseRepo, readManifest } from "../../../server/repositories/repos";
import { syncExtension } from "../../../server/extensions/sync";
import { announceReview, later } from "../../../server/announcements/webhooks";
import { Icon } from "../../components/ui/Icon";
import { DependencyField } from "../../components/forms/DependencyField";
import { ImageField } from "../../components/forms/ImageField";
import type { Dependency } from "../../dependencies";
import { useRequired } from "../../components/forms/required";
import { useDraft } from "../../components/forms/draft";
import { Thread } from "../../components/store/Thread";
import { STATUS } from "../../status";
import type { Route } from "./+types/edit";
import { rich, t } from "../../i18n";
import { Form, Link, redirect } from "../../link";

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
		const form = t("store.saving_failed_on_our_side", message.replace(/\.$/, ""));
		return data({ errors: { form } as Errors }, { status: 500 });
	}
}

async function save({ params, request }: Route.ActionArgs) {
	const { user, ext } = await load(params, request);
	const f = await request.formData();
	const s = (k: string) =>
		String(f.get(k) ?? "")
			.replace(/\0/g, "")
			.trim();
	const mod = canModerate(user);
	const target = ext && { type: "extension" as const, id: ext.id, label: ext.slug };

	if (ext && f.get("intent") === "reply") {
		const body = s("body");
		if (body.length < 2 || body.length > 4000) return data({ reply: t("store.a_message_is_2_to_4") }, { status: 400 });
		if (!mod && limitedKey(`reply:${user.id}`, 10, 10 * 60_000)) return data({ reply: t("store.thats_a_lot_of_messages_wait") }, { status: 429 });
		await say(ext.id, user.id, "message", body);
		return { replied: true };
	}
	if (ext && f.get("intent") === "delete") {
		if (ext.authorId !== user.id) throw new Response("Not found", { status: 404 });
		if (s("confirm") !== ext.slug) return data({ remove: t("store.type_to_confirm", ext.slug) }, { status: 400 });
		await purgeUploads({ extensionIds: [ext.id] });
		await db.delete(extensions).where(eq(extensions.id, ext.id));
		await log(user.id, "delete", target!, "Deleted by the author.");
		return redirect("/account");
	}
	if (ext?.locked && !mod) return data({ errors: { form: t("store.the_moderators_locked_this_listing_write") } as Errors }, { status: 403 });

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
		if (!SLUG.test(slug)) errors.slug = t("store.use_2_to_40_lowercase_letters");
		else if (await db.query.extensions.findFirst({ where: eq(extensions.slug, slug), columns: { id: true } })) errors.slug = t("store.that_name_is_already_taken");
	}
	if (title.length < 2 || title.length > 60) errors.title = t("store.a_title_is_2_to_60");
	if (summary.length < 10 || summary.length > 200) errors.summary = t("store.write_one_sentence_of_10_to");
	if (description.length > 20_000) errors.description = t("store.the_description_is_limited_to_20");
	if (!repo) errors.repo = t("store.paste_the_link_of_a_public");
	if (yt && !video) errors.youtube = t("store.that_doesnt_look_like_a_youtube");
	if (images.length > 8) errors.images = t("store.up_to_8_pictures");
	else if (images.some((i) => !imageAllowed(i) && !localSvg(i))) errors.images = t("store.each_picture_must_be_an_https");
	if (logo && !imageAllowed(logo) && !localSvg(logo)) errors.logo = t("store.the_logo_must_be_an_https");
	if (tags.length > 8 || tags.some((t) => t.length > 24)) errors.tags = t("store.up_to_8_tags_of_24");
	const dependencies = await readDependencies(s("dependencies"), slug);
	if (typeof dependencies === "string") errors.dependencies = dependencies;

	// The first submission has to show one valid release, so the review looks at something installable.
	const moved = !!ext && !!repo && ext.repoUrl !== repo.url;
	let repoId: string | undefined;
	if (!Object.keys(errors).length && repo && (!ext || moved) && !mod && limitedKey(`submit:${user.id}`, 10, 10 * 60_000)) errors.repo = t("store.thats_a_lot_of_tries_wait");
	if (!Object.keys(errors).length && repo && (!ext || moved)) {
		try {
			repoId = (await describe(repo)).id;
			const tags = await listTags(repo);
			if (!tags.length) errors.repo = t("store.this_repository_has_no_version_tag");
			else {
				const manifest = await readManifest(repo, tags[0].name, slug);
				if (typeof manifest === "string") errors.repo = manifest;
				else if (!(await hasFile(repo, tags[0].name, "plugin.py"))) errors.repo = t("store.no_plugin_py_at_the_root", tags[0].name);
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
	await keepUploads({ extensionId: saved.id }, logo ? [...images, logo] : images, user.id);
	if (!ext || ext.repoUrl !== saved.repoUrl) await syncExtension(saved, { notifyReview: false });
	if (saved.status === "pending" && (!ext || ext.authorId === user.id)) later(announceReview(saved.id, !ext || ext.status !== "pending" ? "submitted" : "updated"));
	if (!ext) return redirect(`/extensions/${saved.slug}?submitted`);
	return redirect(mod && ext.authorId !== user.id ? `/admin/extensions/${saved.slug}` : `/extensions/${saved.slug}`);
}

export function meta({ loaderData: data }: Route.MetaArgs) {
	return [{ title: data?.ext ? t("store.edit_name", data.ext.title) : t("store.submit_an_extension") }, { name: "robots", content: "noindex" }];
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
			<h1>{ext ? t("store.edit_name", ext.title) : t("store.submit_an_extension")}</h1>
			<p className="lede">
				{!ext ? t("store.a_moderator_looks_at_the_first") : back ? t("store.make_the_changes_the_moderators_asked") : t("store.changes_show_up_right_away_except_2")}
			</p>

			{ext && d.owner && (ext.status !== "published" || d.thread.length > 0) && <Review ext={ext} thread={d.thread} />}

			{locked && (
				<div className="banner warn" role="status" style={{ marginTop: 24 }}>
					<Icon name="lock" />
					<div>{rich("store.the_moderators_locked_this_listing_you", [<strong key={0} />])}</div>
				</div>
			)}

			{draft && !locked && (
				<div className="banner" role="status" style={{ marginTop: 24 }}>
					<Icon name="info" />
					<div>{rich("store.we_kept_what_you_typed_here", [<strong key={0} />, <button key={1} type="button" className="btn quiet" onClick={discard} />])}</div>
				</div>
			)}

			<div className="split">
				<Form method="post" className="form" noValidate onSubmit={onSubmit} ref={ref} key={draft ? "draft" : "saved"}>
					<fieldset disabled={locked} className="plain">
						<fieldset>
							<legend>{t("store.the_basics")}</legend>
							<p className="hint">{t("store.write_the_listing_in_english")}</p>
							{!ext && (
								<label className="field">
									<span>{t("store.name_in_dashhub")}</span>
									<input
										type="text"
										{...field("slug")}
										required
										defaultValue={draft?.slug}
										pattern="[a-z][a-z0-9_]{1,39}"
										placeholder={"my_extension"}
										autoComplete="off"
										spellCheck={false}
									/>
									<small id="slug-hint">{t("store.the_plugin_id_the_folder_name")}</small>
									<Err name="slug" />
								</label>
							)}
							<label className="field">
								<span>{t("store.title")}</span>
								<input
									type="text"
									{...field("title")}
									required
									maxLength={60}
									defaultValue={draft?.title ?? ext?.title}
									placeholder={t("store.stream_deck_for_philips_hue")}
								/>
								<small id="title-hint">{t("store.what_people_see_in_the_catalog")}</small>
								<Err name="title" />
							</label>
							<label className="field">
								<span>{t("store.one_line_summary")}</span>
								<input
									type="text"
									{...field("summary")}
									required
									maxLength={200}
									defaultValue={draft?.summary ?? ext?.summary}
									placeholder={t("store.lights_rooms_and_scenes_on_your")}
								/>
								<small id="summary-hint">{t("store.say_what_it_does_in_one")}</small>
								<Err name="summary" />
							</label>
							<div className="row2">
								<label className="field">
									<span>{t("store.category")}</span>
									<select name="category" defaultValue={draft?.category ?? ext?.category ?? "other"}>
										{CATEGORIES.map((c) => (
											<option key={c.id} value={c.id}>
												{t(c.name)}
											</option>
										))}
									</select>
								</label>
								<label className="field">
									<span>{t("store.tags")}</span>
									<input type="text" {...field("tags")} defaultValue={draft?.tags ?? ext?.tags.join(", ")} placeholder={t("store.obs_scenes_streaming")} />
									<small id="tags-hint">{t("store.comma_separated_they_help_search")}</small>
									<Err name="tags" />
								</label>
							</div>
						</fieldset>

						<fieldset>
							<legend>{t("store.logo")}</legend>
							<div className="field">
								<ImageField
									name="logo"
									initial={lines(draft?.logo) ?? (ext?.logo ? [ext.logo] : [])}
									max={1}
									square
									describedBy={e.logo ? "logo-error" : "logo-hint"}
									invalid={!!e.logo}
								/>
								<small id="logo-hint">{t("store.optional_a_square_svg_or_a")}</small>
								<Err name="logo" />
							</div>
						</fieldset>

						<fieldset>
							<legend>{t("store.code")}</legend>
							<label className="field">
								<span>{t("store.repository")}</span>
								<input
									type="url"
									{...field("repo")}
									required
									defaultValue={draft?.repo ?? ext?.repoUrl}
									placeholder={"https://github.com/you/dashhub-my-extension"}
									spellCheck={false}
								/>
								<small id="repo-hint">{t("store.a_public_github_or_gitlab_repository_2")}</small>
								<Err name="repo" />
							</label>
						</fieldset>

						<fieldset>
							<legend>{t("store.dependencies")}</legend>
							<div className="field">
								<DependencyField
									initial={json(draft?.dependencies) ?? ext?.dependencies ?? []}
									options={d.options}
									describedBy={e.dependencies ? "dependencies-error" : "dependencies-hint"}
									invalid={!!e.dependencies}
								/>
								<small id="dependencies-hint">{t("store.optional_other_extensions_it_builds_on")}</small>
								<Err name="dependencies" />
							</div>
						</fieldset>

						<fieldset>
							<legend>{t("store.description")}</legend>
							<label className="field">
								<span>{t("store.full_description")}</span>
								<textarea
									{...field("description")}
									rows={14}
									maxLength={20000}
									defaultValue={draft?.description ?? ext?.description}
									placeholder={t("store.what_it_does_a_key_that")}
								/>
								<small id="description-hint">{t("store.markdown_headings_lists_links_code_tables")}</small>
								<Err name="description" />
							</label>
						</fieldset>

						<fieldset>
							<legend>{t("store.pictures_and_video")}</legend>
							<div className="field">
								<span>{t("store.pictures")}</span>
								<ImageField
									name="images"
									initial={lines(draft?.images) ?? ext?.images ?? []}
									max={8}
									describedBy={e.images ? "images-error" : "images-hint"}
									invalid={!!e.images}
								/>
								<small id="images-hint">{t("store.up_to_8_the_first_one")}</small>
								<Err name="images" />
							</div>
							<label className="field">
								<span>{t("store.youtube_video")}</span>
								<input
									type="url"
									{...field("youtube")}
									defaultValue={draft?.youtube ?? (ext?.youtubeId ? `https://www.youtube.com/watch?v=${ext.youtubeId}` : "")}
									placeholder={"https://www.youtube.com/watch?v=…"}
								/>
								<small id="youtube-hint">{t("store.optional_it_plays_muted_when_someone")}</small>
								<Err name="youtube" />
							</label>
						</fieldset>

						{(!ext || back) && (
							<fieldset>
								<legend>{t("store.for_the_moderators")}</legend>
								<label className="field">
									<span>{t("store.note")}</span>
									<textarea
										name="note"
										defaultValue={draft?.note}
										rows={3}
										maxLength={4000}
										placeholder={back ? t("store.what_you_changed") : t("store.anything_that_helps_the_review_how")}
										aria-describedby="note-hint"
									/>
									<small id="note-hint">{t("store.optional_only_the_moderators_see_it")}</small>
								</label>
							</fieldset>
						)}

						<div className="submit">
							<button className="button primary" disabled={busy}>
								{busy ? t("store.checking_the_repository") : !ext ? t("store.send_for_review") : back ? t("store.send_back_for_review") : t("store.save_changes")}
							</button>
							{ext && (
								<Link className="btn quiet" to={d.mod && !d.owner ? `/admin/extensions/${ext.slug}` : `/extensions/${ext.slug}`}>
									{t("store.cancel")}
								</Link>
							)}
							{(missing || Object.keys(e).length > 0) && (
								<span className="error-text" role="alert">
									{missing || e.form || t("store.some_fields_need_a_look")}
								</span>
							)}
						</div>
					</fieldset>
				</Form>

				<aside className="panel">
					<h2>{t("store.before_you_send_it")}</h2>
					<ol className="steps-mini">
						<li>{rich("store.put_the_plugin_at_the_root", [<strong key={0} />, <code key={1} />, <code key={2} />])}</li>
						<li>{rich("store.add_dashhub_json_next_to_it", [<strong key={0} />, <br key={1} />, <code key={2} />, <br key={3} />, <code key={4} />])}</li>
						<li>{rich("store.push_a_tag_such_as_v1_2", [<strong key={0} />, <code key={1} />])}</li>
						<li>{rich("store.push_a_new_tag_for_every", [<strong key={0} />])}</li>
						<li>{rich("store.write_release_notes_in_a_github", [<strong key={0} />])}</li>
					</ol>
					<p className="hint" style={{ marginTop: 14 }}>
						<Link to="/publishing">{t("store.read_the_full_guide")}</Link>
					</p>
					<p className="hint" style={{ marginTop: 14, display: "flex", gap: 8 }}>
						<Icon name="info" size={16} />
						{t("store.reviews_check_that_the_extension_does")}
					</p>
				</aside>
			</div>

			{ext && d.owner && (
				<section className="danger-zone" style={{ marginTop: 48, maxWidth: 720 }} aria-labelledby="delete-title">
					<h2 id="delete-title">{t("store.delete_this_extension")}</h2>
					<p>{t("store.this_removes_the_listing_its_versions")}</p>
					<Form method="post">
						<label className="sr" htmlFor="confirm">
							{t("store.type_the_extension_name_to_confirm")}
						</label>
						<input id="confirm" type="text" name="confirm" placeholder={t("store.type_to_confirm_2", ext.slug)} autoComplete="off" aria-invalid={!!a?.remove} />
						<button className="btn danger" name="intent" value="delete">
							<Icon name="trash" size={18} />
							{t("store.delete")}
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
				<h2 id="review-title">{t("store.review")}</h2>
				<span className={`status ${ext.status}`}>{t(STATUS[ext.status])}</span>
			</div>
			{thread.length ? <Thread messages={thread} /> : <p className="hint">{t("store.no_messages_yet_a_moderator_will")}</p>}
			<f.Form method="post" className="reply" key={f.data?.replied ? thread.length : "reply"}>
				<label className="sr" htmlFor="reply-body">
					{t("store.message_to_the_moderators")}
				</label>
				<textarea id="reply-body" name="body" rows={2} minLength={2} maxLength={4000} placeholder={t("store.reply_to_the_moderators")} aria-invalid={!!f.data?.reply} />
				<button className="btn" name="intent" value="reply" disabled={f.state !== "idle"}>
					<Icon name="message" size={18} />
					{f.state !== "idle" ? t("store.sending") : t("store.send")}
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
