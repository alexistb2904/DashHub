import { and, count, eq, gt } from "drizzle-orm";
import { useMemo, useState } from "react";
import { data, useNavigation } from "react-router";
import { log } from "../../../server/admin/audit";
import { canModerate, requireUser } from "../../../server/auth";
import { limitedKey } from "../../../server/cache";
import { db, shares } from "../../../server/db";
import { freeSlug } from "../../../server/listing";
import { importSvgs, keepUploads, localSvg, purgeUploads } from "../../../server/pictures/imgur";
import { imageAllowed, rawImage } from "../../../server/markdown";
import { forgetShares } from "../../../server/shares/share-store";
import { announceShareReview, later } from "../../../server/announcements/webhooks";
import { KINDS, type Kind, MAX_CHANGES, MAX_DESCRIPTION, firstCode, kindOfCode, placeCode, previewOf, readChanges, readDescription, readShare } from "../../../server/shares/shares";
import { Icon } from "../../components/ui/Icon";
import { ImageField } from "../../components/forms/ImageField";
import { useRequired } from "../../components/forms/required";
import { LiveWidget, ThemeThumb } from "../../components/store/SharePreview";
import type { Route } from "./+types/edit";
import { bare, rich, t } from "../../i18n";
import { Form, Link, redirect } from "../../link";

const kindOf = (v: unknown): Kind => (v === "widget" ? "widget" : "theme");

async function load(params: { slug?: string }, request: Request) {
	const user = await requireUser(request);
	if (!params.slug) return { user, share: null };
	const share = await db.query.shares.findFirst({ where: eq(shares.slug, params.slug) });
	if (!share || share.authorId !== user.id || !bare(new URL(request.url).pathname).startsWith(KINDS[share.kind].path)) throw new Response("Not found", { status: 404 });
	return { user, share };
}

export async function loader({ params, request }: Route.LoaderArgs) {
	const { user, share } = await load(params, request);
	return {
		staff: canModerate(user),
		share: share && {
			slug: share.slug,
			kind: share.kind,
			title: share.title,
			summary: share.summary,
			description: share.description ?? "",
			tags: share.tags,
			images: share.images,
			code: JSON.stringify(share.draft?.data ?? share.data, null, 2),
			refused: share.review === "refused" ? (share.reviewNote ?? "") : null,
		},
		kind: share?.kind ?? kindOf(new URL(request.url).searchParams.get("kind")),
	};
}

type Errors = Partial<Record<"code" | "title" | "summary" | "description" | "changes" | "tags" | "images", string>>;

export async function action({ params, request }: Route.ActionArgs) {
	const { user, share } = await load(params, request);
	const f = await request.formData();
	const s = (k: string) => String(f.get(k) ?? "").trim();

	if (share && f.get("intent") === "delete") {
		if (s("confirm") !== share.slug) return data({ remove: t("store.type_to_confirm", share.slug) }, { status: 400 });
		await purgeUploads({ shareIds: [share.id] });
		await db.delete(shares).where(eq(shares.id, share.id));
		await log(user.id, "delete", { type: "share", id: share.id, label: share.slug }, "Deleted by the author.");
		forgetShares();
		return redirect("/account");
	}

	const kind = share?.kind ?? kindOfCode(s("code")) ?? kindOf(f.get("kind"));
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
	if (title.length < 2 || title.length > 60) errors.title = t("store.a_title_is_2_to_60");
	if (summary.length < 10 || summary.length > 200) errors.summary = t("store.write_one_sentence_of_10_to");
	if ("error" in description) errors.description = description.error;
	if ("error" in changes) errors.changes = changes.error;
	if (tags.length > 8 || tags.some((t) => t.length > 24)) errors.tags = t("store.up_to_8_tags_of_24");
	if (images.length > 6) errors.images = t("store.up_to_6_pictures");
	else if (images.some((i) => !imageAllowed(i) && !localSvg(i))) errors.images = t("store.each_picture_must_be_an_https");

	// Most shares go public with no review, so one account adds a few a day.
	if (!share && !canModerate(user) && !Object.keys(errors).length) {
		const [{ today }] = await db
			.select({ today: count() })
			.from(shares)
			.where(and(eq(shares.authorId, user.id), gt(shares.createdAt, new Date(Date.now() - 24 * 60 * 60_000))));
		if (today >= 10) errors.code = t("store.you_shared_10_themes_and_widgets");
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
			const [after] = await tx
				.update(shares)
				.set({ ...values, ...placeCode(now, sent, canModerate(user)), updatedAt: new Date() })
				.where(eq(shares.id, share.id))
				.returning();
			return [now, after];
		});
		await log(user.id, "edit", { type: "share", id: share.id, label: share.slug });
	} else {
		const slug = await freeSlug(title, kind, async (name) => !!(await db.query.shares.findFirst({ where: eq(shares.slug, name), columns: { id: true } })));
		[saved] = await db
			.insert(shares)
			.values({ ...values, ...firstCode(sent, canModerate(user)), kind, slug, authorId: user.id })
			.returning();
		await log(user.id, "submit", { type: "share", id: saved.id, label: saved.slug });
	}
	await keepUploads({ shareId: saved.id }, images, user.id);
	forgetShares();
	if (saved.review === "waiting" && before?.review !== "waiting" && !limitedKey(`review:${saved.id}`, 3, 60 * 60_000)) later(announceShareReview(saved.id));
	return redirect(`${KINDS[kind].path}/${saved.slug}`);
}

export function meta({ loaderData: d }: Route.MetaArgs) {
	return [{ title: d?.share ? t("store.edit_name", d.share.title) : t("store.share_a_theme_or_a_widget") }, { name: "robots", content: "noindex" }];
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
				<strong>{t(kind === "theme" ? "store.theme_looks_right" : "store.widget_looks_right", read.data.name)}</strong>
				{read.flags?.html && <p className="hint">{t(staff ? "store.it_runs_html_code_the_page_says_so" : "store.it_runs_html_code_a_moderator_checks_it")}</p>}
				{!!read.flags?.runs.length && <p className="hint">{t("store.it_can_run_the_page_lists", read.flags.runs.join(", "))}</p>}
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
	const [summary, setSummary] = useState(share?.summary ?? "");
	const [tags, setTags] = useState(share?.tags.join(", ") ?? "");
	const field = (name: keyof Errors) => ({ name, "aria-invalid": !!e[name], "aria-describedby": e[name] ? `${name}-error` : `${name}-hint` });
	const Err = ({ name }: { name: keyof Errors }) =>
		e[name] ? (
			<span id={`${name}-error`} className="error-text" role="alert">
				{e[name]}
			</span>
		) : null;
	const paste = (text: string) => {
		setCode(text);
		if (!share) setKind((now) => kindOfCode(text) ?? now);
		try {
			const given = JSON.parse(text);
			if (!title && typeof given?.name === "string") setTitle(given.name.trim().slice(0, 60));
			if (!summary && typeof given?.summary === "string") setSummary(given.summary.trim().slice(0, 200));
			if (!tags && Array.isArray(given?.tags)) setTags(given.tags.filter((x: unknown) => typeof x === "string").slice(0, 8).join(", "));
		} catch {}
	};

	return (
		<main id="main" className="page">
			<h1>{share ? t("store.edit_name", share.title) : t("store.share_a_theme_or_a_widget")}</h1>
			<p className="lede">{share ? t("store.changes_show_up_right_away_except") : t("store.it_goes_live_right_away_except")}</p>

			{share?.refused != null && (
				<div className="banner notice-danger" style={{ marginBottom: 16 }} role="note">
					<Icon name="forbid" />
					<div>
						<strong>{t("store.a_moderator_refused_this_code")}</strong> {share.refused && <span className="pre">{share.refused} </span>}
						{t("store.change_it_and_save_to_send")}
					</div>
				</div>
			)}

			<div className="split">
				<Form method="post" className="form" noValidate onSubmit={onSubmit}>
					{!share && (
						<fieldset>
							<legend>{t("store.what_are_you_sharing")}</legend>
							<div className="share-kind" role="radiogroup" aria-label={t("store.kind")}>
								{(["theme", "widget"] as const).map((k) => (
									<label key={k} className="btn">
										<input type="radio" name="kind" value={k} checked={kind === k} onChange={() => setKind(k)} />
										{k === "theme" ? t("store.a_theme") : t("store.a_widget")}
									</label>
								))}
							</div>
						</fieldset>
					)}

					<fieldset>
						<legend>{t("store.the_code")}</legend>
						<label className="field share-code-field">
							<span>{t("store.code")}</span>
							<textarea
								{...field("code")}
								required
								spellCheck={false}
								value={code}
								onChange={(ev) => paste(ev.target.value)}
								placeholder={
									kind === "theme"
										? '{ "dashhub_theme": 1, "name": "…", "accent": "#86393f", … }'
										: '{ "dashhub_widget": 1, "name": "…", "widget": { "type": "button", … } }'
								}
							/>
							<small id="code-hint">{kind === "theme" ? t("store.in_dashhub_open_settings_appearance_right") : t("store.in_the_dashhub_editor_right_click")}</small>
							<Err name="code" />
						</label>
						<label className="btn" style={{ justifySelf: "start" }}>
							<Icon name="upload" size={18} />
							{t("store.pick_a_json_file")}
							<input type="file" accept=".json,application/json" className="sr" onChange={(ev) => ev.target.files?.[0]?.text().then(paste)} />
						</label>
						<Check kind={kind} code={code} staff={d.staff} />
					</fieldset>

					<fieldset>
						<legend>{t("store.the_listing")}</legend>
						<p className="hint">{t("store.write_the_listing_in_english")}</p>
						<label className="field">
							<span>{t("store.title")}</span>
							<input type="text" {...field("title")} required maxLength={60} value={title} onChange={(ev) => setTitle(ev.target.value)} />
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
								value={summary}
								onChange={(ev) => setSummary(ev.target.value)}
								placeholder={kind === "theme" ? t("store.warm_dark_tones_with_rounded_corners") : t("store.a_mic_mute_key_that_turns")}
							/>
							<small id="summary-hint">{t("store.say_what_its_for_in_one")}</small>
							<Err name="summary" />
						</label>
						<label className="field">
							<span>{t("store.tags")}</span>
							<input
								type="text"
								{...field("tags")}
								value={tags}
								onChange={(ev) => setTags(ev.target.value)}
								placeholder={kind === "theme" ? t("store.dark_minimal") : t("store.obs_streaming")}
							/>
							<small id="tags-hint">{t("store.comma_separated_they_help_search")}</small>
							<Err name="tags" />
						</label>
						<label className="field">
							<span>{t("store.description")}</span>
							<textarea
								{...field("description")}
								rows={8}
								maxLength={MAX_DESCRIPTION}
								defaultValue={share?.description}
								placeholder={t("store.setup_1_add_the_action_2")}
							/>
							<small id="description-hint">{t("store.optional_markdown_works_steps_lists_links")}</small>
							<Err name="description" />
						</label>
						{share && (
							<label className="field">
								<span>{t("store.what_changed")}</span>
								<textarea {...field("changes")} rows={3} maxLength={MAX_CHANGES} placeholder={t("store.fixed_the_button_colour_on_light")} />
								<small id="changes-hint">{t("store.optional_a_short_plain_note_people")}</small>
								<Err name="changes" />
							</label>
						)}
						<div className="field">
							<span>{t("store.pictures")}</span>
							<ImageField name="images" initial={share?.images ?? []} max={6} describedBy={e.images ? "images-error" : "images-hint"} invalid={!!e.images} />
							<small id="images-hint">{t(kind === "theme" ? "store.optional_theme_pictures" : "store.optional_widget_pictures")}</small>
							<Err name="images" />
						</div>
					</fieldset>

					<div className="submit">
						<button className="button primary" disabled={busy}>
							{busy ? t("store.saving") : share ? t("store.save_changes") : t("store.share_it")}
						</button>
						{share && (
							<Link className="btn quiet" to={`${KINDS[share.kind].path}/${share.slug}`}>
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
						<li>{rich("store.check_the_text_in_it_a", [<strong key={0} />])}</li>
						<li>{rich("store.name_the_extensions_it_needs_in", [<strong key={0} />, <code key={1} />])}</li>
						<li>{rich("store.keep_it_small_the_code_is", [<strong key={0} />])}</li>
					</ol>
					<p className="hint" style={{ marginTop: 14, display: "flex", gap: 8 }}>
						<Icon name="info" size={16} />
						{t("store.you_can_edit_or_delete_it")}
					</p>
				</aside>
			</div>

			{share && (
				<section className="danger-zone" style={{ marginTop: 48, maxWidth: 720 }} aria-labelledby="delete-title">
					<h2 id="delete-title">{t("store.delete_this_listing")}</h2>
					<p>{t("store.this_removes_the_listing_and_its")}</p>
					<Form method="post">
						<label className="sr" htmlFor="confirm">
							{t("store.type_the_listing_name_to_confirm")}
						</label>
						<input id="confirm" type="text" name="confirm" placeholder={t("store.type_to_confirm_2", share.slug)} autoComplete="off" aria-invalid={!!a?.remove} />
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
