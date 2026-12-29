import { and, count, eq, gt } from "drizzle-orm";
import { data, useNavigation } from "react-router";
import { log } from "../../../server/admin/audit";
import { canModerate, requireUser } from "../../../server/auth";
import { limitedKey } from "../../../server/cache";
import { db, packs } from "../../../server/db";
import { dependencyOptions, readDependencies } from "../../../server/extensions/dependencies";
import { freeSlug } from "../../../server/listing";
import { importSvgs, keepUploads, localSvg, purgeUploads } from "../../../server/pictures/imgur";
import { imageAllowed, rawImage } from "../../../server/markdown";
import { readPack } from "../../../server/profiles/packs";
import { DependencyField } from "../../components/forms/DependencyField";
import { Icon } from "../../components/ui/Icon";
import { ImageField } from "../../components/forms/ImageField";
import { useRequired } from "../../components/forms/required";
import type { Route } from "./+types/edit";
import { announcePack, later } from "../../../server/announcements/webhooks";
import { rich, t } from "../../i18n";
import { Form, Link, redirect } from "../../link";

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
		if (s("confirm") !== pack.slug) return data({ remove: t("store.type_to_confirm", pack.slug) }, { status: 400 });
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

	if (title.length < 2 || title.length > 60) errors.title = t("store.a_title_is_2_to_60");
	if (summary.length < 10 || summary.length > 200) errors.summary = t("store.write_one_sentence_of_10_to");
	if (description.length > 20_000) errors.description = t("store.the_description_is_limited_to_20");
	if (!images.length) errors.images = t("store.add_at_least_one_picture_of");
	else if (images.length > 8) errors.images = t("store.up_to_8_pictures");
	else if (images.some((i) => !imageAllowed(i) && !localSvg(i))) errors.images = t("store.each_picture_must_be_an_https");
	if (tags.length > 8 || tags.some((t) => t.length > 24)) errors.tags = t("store.up_to_8_tags_of_24");
	const dependencies = await readDependencies(s("dependencies"));
	if (typeof dependencies === "string") errors.dependencies = dependencies;
	if (!repoUrl) errors.repo = t("store.paste_the_link_of_the_repository");

	// A profile goes public and is announced with no review, so one account shares a few a day.
	if (!pack && !canModerate(user) && !Object.keys(errors).length) {
		const [{ today }] = await db
			.select({ today: count() })
			.from(packs)
			.where(and(eq(packs.authorId, user.id), gt(packs.createdAt, new Date(Date.now() - 24 * 60 * 60_000))));
		if (today >= 3) errors.repo = t("store.you_shared_3_profiles_in_the");
	}
	let read: Awaited<ReturnType<typeof readPack>> | null = null;
	if (!Object.keys(errors).length && (!pack || pack.repoUrl !== repoUrl) && !canModerate(user) && limitedKey(`pack:${user.id}`, 10, 10 * 60_000))
		errors.repo = t("store.thats_a_lot_of_tries_wait");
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
		const slug = await freeSlug(title, "profile", async (name) => !!(await db.query.packs.findFirst({ where: eq(packs.slug, name), columns: { id: true } })));
		[saved] = await db
			.insert(packs)
			.values({ ...values, repoUrl: read!.url, slug, authorId: user.id })
			.returning();
		await log(user.id, "submit", { type: "pack", id: saved.id, label: saved.slug });
		later(announcePack(saved.id));
	}
	await keepUploads({ packId: saved.id }, images, user.id);
	return redirect(`/profiles/${saved.slug}`);
}

export function meta({ loaderData: d }: Route.MetaArgs) {
	return [{ title: d?.pack ? t("store.edit_name", d.pack.title) : t("store.share_a_profile") }, { name: "robots", content: "noindex" }];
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
			<h1>{pack ? t("store.edit_name", pack.title) : t("store.share_a_profile")}</h1>
			<p className="lede">{pack ? t("store.changes_show_up_right_away_to") : t("store.profiles_go_live_right_away_with")}</p>

			<div className="split">
				<Form method="post" className="form" noValidate onSubmit={onSubmit}>
					<fieldset>
						<legend>{t("store.the_basics")}</legend>
						<p className="hint">{t("store.write_the_listing_in_english")}</p>
						<label className="field">
							<span>{t("store.title")}</span>
							<input
								type="text"
								{...field("title")}
								required
								maxLength={60}
								defaultValue={pack?.title}
								placeholder={t("store.streaming_setup_with_obs_and_spotify")}
							/>
							<small id="title-hint">{t("store.what_people_see_in_the_list")}</small>
							<Err name="title" />
						</label>
						<label className="field">
							<span>{t("store.one_line_summary")}</span>
							<input
								type="text"
								{...field("summary")}
								required
								maxLength={200}
								defaultValue={pack?.summary}
								placeholder={t("store.scenes_mic_mute_alerts_and_music")}
							/>
							<small id="summary-hint">{t("store.say_what_its_for_in_one")}</small>
							<Err name="summary" />
						</label>
						<label className="field">
							<span>{t("store.tags")}</span>
							<input type="text" {...field("tags")} defaultValue={pack?.tags.join(", ")} placeholder={t("store.streaming_obs_music")} />
							<small id="tags-hint">{t("store.comma_separated_they_help_search")}</small>
							<Err name="tags" />
						</label>
					</fieldset>

					<fieldset>
						<legend>{t("common.profiles")}</legend>
						<label className="field">
							<span>{t("store.repository")}</span>
							<input
								type="url"
								{...field("repo")}
								required
								defaultValue={pack?.repoUrl}
								placeholder={"https://github.com/you/my-dashhub-profiles"}
								spellCheck={false}
							/>
							<small id="repo-hint">
								{t(
									"store.a_public_github_or_gitlab_repository",
									pack ? ` ${t(pack.files === 1 ? "store.one_profile_found" : "store.n_profiles_found", pack.files)}` : ""
								)}
							</small>
							<Err name="repo" />
						</label>
					</fieldset>

					<fieldset>
						<legend>{t("store.pictures")}</legend>
						<div className="field">
							<span>{t("store.pictures")}</span>
							<ImageField
								name="images"
								initial={pack?.images ?? []}
								max={8}
								required={t("store.a_picture")}
								describedBy={e.images ? "images-error" : "images-hint"}
								invalid={!!e.images}
							/>
							<small id="images-hint">{t("store.at_least_one_a_screenshot_of")}</small>
							<Err name="images" />
						</div>
					</fieldset>

					<fieldset>
						<legend>{t("store.dependencies")}</legend>
						<div className="field">
							<DependencyField
								initial={pack?.dependencies ?? []}
								options={d.options}
								describedBy={e.dependencies ? "dependencies-error" : "dependencies-hint"}
								invalid={!!e.dependencies}
							/>
							<small id="dependencies-hint">{t("store.optional_extensions_and_apps_the_profiles")}</small>
							<Err name="dependencies" />
						</div>
					</fieldset>

					<fieldset>
						<legend>{t("store.description")}</legend>
						<label className="field">
							<span>{t("store.full_description")}</span>
							<textarea {...field("description")} rows={10} maxLength={20000} defaultValue={pack?.description} placeholder={t("store.whats_in_it_a_page_for")} />
							<small id="description-hint">{t("store.markdown_pictures_must_come_from_github")}</small>
							<Err name="description" />
						</label>
					</fieldset>

					<div className="submit">
						<button className="button primary" disabled={busy}>
							{busy ? t("store.reading_the_repository") : pack ? t("store.save_changes") : t("store.share_it")}
						</button>
						{pack && (
							<Link className="btn quiet" to={`/profiles/${pack.slug}`}>
								{t("store.cancel")}
							</Link>
						)}
						{(missing || Object.keys(e).length > 0) && (
							<span className="error-text" role="alert">
								{missing || t("store.some_fields_need_a_look")}
							</span>
						)}
					</div>
				</Form>

				<aside className="panel">
					<h2>{t("store.before_you_share_it")}</h2>
					<ol className="steps-mini">
						<li>{rich("store.export_the_profile_from_dashhub_open", [<strong key={0} />])}</li>
						<li>{rich("store.push_it_to_a_public_repository", [<strong key={0} />])}</li>
						<li>{rich("store.push_a_tag_such_as_v1", [<strong key={0} />, <code key={1} />])}</li>
					</ol>
					<p className="hint" style={{ marginTop: 14, display: "flex", gap: 8 }}>
						<Icon name="info" size={16} />
						{t("store.exports_leave_out_tokens_and_passwords")}
					</p>
				</aside>
			</div>

			{pack && (
				<section className="danger-zone" style={{ marginTop: 48, maxWidth: 720 }} aria-labelledby="delete-title">
					<h2 id="delete-title">{t("store.delete_this_listing")}</h2>
					<p>{t("store.this_removes_the_listing_and_its_2")}</p>
					<Form method="post">
						<label className="sr" htmlFor="confirm">
							{t("store.type_the_listing_name_to_confirm")}
						</label>
						<input id="confirm" type="text" name="confirm" placeholder={t("store.type_to_confirm_2", pack.slug)} autoComplete="off" aria-invalid={!!a?.remove} />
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
