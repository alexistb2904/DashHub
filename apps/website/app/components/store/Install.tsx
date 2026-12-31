import { useEffect, useMemo, useRef, useState } from "react";
import { type Break, advise } from "../../../server/extensions/compat";
import { date } from "../../seo";
import { deviceOs, isPhone } from "../../device";
import { Link } from "../../link";
import { SendLink } from "../site/SendLink";
import { Icon } from "../ui/Icon";
import { rich, t } from "../../i18n";

type Rel = { tag: string; version: string; dashhub: string; publishedAt: Date | string };
const KEY = "dashhub-version";

export function useDashhubVersion(versions: string[]) {
	const [version, setVersion] = useState(versions[0] ?? "");
	useEffect(() => {
		const saved = localStorage.getItem(KEY);
		if (saved && versions.includes(saved)) setVersion(saved);
	}, [versions]);
	const pick = (v: string) => {
		setVersion(v);
		localStorage.setItem(KEY, v);
	};
	return [version, pick] as const;
}

export function useAdvice(releases: Rel[], version: string, breaks: Break[]) {
	return useMemo(() => {
		const list = releases.map((r) => ({ ...r, publishedAt: new Date(r.publishedAt) }));
		return version ? advise(list, version, breaks) : { latest: list[0] ?? null, recommended: list[0] ?? null, compatible: true, needsUpdate: false, between: [] };
	}, [releases, version, breaks]);
}

export const downloadUrl = (slug: string, tag: string) => `/api/v1/extensions/${slug}/download/${encodeURIComponent(tag)}`;

export function CompatPanel({
	releases,
	versions,
	breaks,
	version,
	onPick,
}: {
	releases: Rel[];
	versions: string[];
	breaks: Break[];
	version: string;
	onPick: (v: string) => void;
}) {
	const a = useAdvice(releases, version, breaks);
	if (!releases.length) return null;
	return (
		<section className="panel compat" aria-labelledby="compat-title">
			<h2 id="compat-title">{t("store.works_with_your_dashhub")}</h2>
			{versions.length > 0 && (
				<label className="field">
					<span className="hint">{t("store.your_dashhub_version")}</span>
					<select value={version} onChange={(e) => onPick(e.target.value)}>
						{versions.map((v, i) => (
							<option key={v} value={v}>
								{i === 0 ? t("store.version_latest", v) : v}
							</option>
						))}
					</select>
				</label>
			)}
			{a.compatible ? (
				<p className="ok">
					<Icon name="check" />
					<span>{t("store.version_fits_dashhub_it_was_built", a.latest!.version, version || a.latest!.dashhub, a.latest!.dashhub)}.</span>
				</p>
			) : (
				<Warning advice={a} version={version} />
			)}
		</section>
	);
}

function Warning({ advice: a, version }: { advice: ReturnType<typeof useAdvice>; version: string }) {
	return (
		<div className="banner warn" role="status">
			<Icon name="alert" />
			{a.needsUpdate ? (
				<div>
					{t(
						"store.the_latest_version_needs_dashhub_or",
						a.latest!.version,
						a.latest!.dashhub,
						a.recommended ? t("store.install_version_instead_or_update_dashhub", a.recommended.version) : t("store.update_dashhub_to_install_it")
					)}
				</div>
			) : (
				<div>
					{t("store.the_latest_version_was_built_for", a.latest!.version, a.latest!.dashhub, version)}
					{a.between.length ? ` (${a.between.map((b) => `${b.version}: ${b.summary}`).join(" ")})` : ""}.{" "}
					{a.recommended ? t("store.install_version_instead_it_fits_your", a.recommended.version) : t("store.no_version_of_this_extension_fits")}
				</div>
			)}
		</div>
	);
}

export function InstallButton({
	slug,
	title,
	releases,
	version,
	breaks,
	blocked,
}: {
	slug: string;
	title: string;
	releases: Rel[];
	version: string;
	breaks: Break[];
	blocked?: boolean;
}) {
	const box = useRef<HTMLDialogElement>(null);
	const [phone, setPhone] = useState(false);
	const a = useAdvice(releases, version, breaks);
	const pick = a.recommended ?? a.latest;
	if (!pick) return null;
	if (blocked)
		return (
			<button type="button" className="button primary" disabled>
				<Icon name="forbid" />
				{t("store.downloads_paused")}
			</button>
		);
	const open = () => {
		const away = isPhone(deviceOs());
		setPhone(away);
		box.current?.showModal();
		// Only the PC knows this link. A phone answers it with an error page.
		if (!away) window.location.href = `dashhub://install/${slug}`;
	};
	return (
		<>
			<button type="button" className="button primary" onClick={open} data-track="install_click" data-track-extension={slug} data-rybbit-event="">
				<Icon name="download" />
				{t("store.install")}
			</button>
			<dialog ref={box} aria-labelledby="install-title">
				<h2 id="install-title">{t(phone ? "store.install_from_your_pc" : "store.opening_dashhub")}</h2>
				{phone ? (
					<>
						<p>{t("store.open_this_page_on_your_pc", title)}</p>
						<p>{rich("store.no_dashhub_on_your_pc_yet", [<Link key={0} to="/download" />])}</p>
					</>
				) : (
					<>
						<p>{t("store.dashhub_should_come_to_the_front", title, pick.version)}</p>
						{!a.compatible && a.latest && <Warning advice={a} version={version} />}
						<p>{t("store.nothing_happened")}</p>
						<ol className="steps-list">
							<li>{t("store.make_sure_dashhub_0_2_4")}</li>
							<li>{rich("store.in_the_editor_open_extensions_then", [<strong key={0} />, <strong key={1} />, <code key={2}>{slug}</code>])}.</li>
							<li>{rich("store.or_download_the_files_and_unzip", [<code key={0} />])}</li>
						</ol>
					</>
				)}
				<div className="actions">
					{phone ? (
						<SendLink path={`/extensions/${slug}`} primary />
					) : (
						<a className="btn" href={downloadUrl(slug, pick.tag)} data-track="download_zip" data-track-extension={slug}>
							{t("store.download_zip", pick.version)}
						</a>
					)}
					<form method="dialog">
						<button className={phone ? "btn" : "btn primary"}>{t("store.done")}</button>
					</form>
				</div>
			</dialog>
		</>
	);
}

export function ReleaseDate({ at }: { at: Date | string }) {
	return <time dateTime={new Date(at).toISOString()}>{date(at)}</time>;
}
