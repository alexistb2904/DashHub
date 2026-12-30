import { signal } from "@preact/signals";
import { useEffect, useRef, useState } from "preact/hooks";
import { t } from "../../core/i18n";
import { Icon, ICONS, ownIcon, themeIcon } from "../../core/icons";
import { api, say } from "../../core/store";
import { fuzzy } from "../search";
import { Modal, Switch } from "../ui";
import { appIconUrl, AppPicker, type App } from "./AppField";

const userIcons = signal<string[] | null>(null);

const iconName = (name: string) => {
	const key = `icons.${name}`;
	if (t(key) !== key) return t(key);
	const text = name.replace(/[-_]+/g, " ").trim();
	return text.charAt(0).toUpperCase() + text.slice(1);
};

/** `bare` shows the icon alone, for a header where its name says nothing. */
export function IconField({ value, set, bare }: { value: string; set: (v: string) => void; bare?: boolean }) {
	const [picker, setPicker] = useState<"icons" | "apps" | null>(null);
	const [query, setQuery] = useState("");
	const [savingApp, setSavingApp] = useState(false);
	const [appError, setAppError] = useState("");
	const file = useRef<HTMLInputElement>(null);
	const request = useRef<AbortController | null>(null);
	useEffect(() => () => request.current?.abort(), []);
	useEffect(() => {
		if (picker === "icons" && !userIcons.value)
			api("GET", "/api/admin/icons")
				.then((l) => (userIcons.value = l))
				.catch(() => (userIcons.value = []));
	}, [picker]);
	const pick = (name: string) => {
		set(name);
		setPicker(null);
	};
	const addImage = (name: string) => {
		userIcons.value = [...new Set([...(userIcons.value ?? []), name])];
		pick(`img:${name}`);
	};
	const upload = async (f: File) => {
		try {
			const res = await fetch(`/api/admin/icon?name=${encodeURIComponent(f.name)}`, { method: "POST", body: f });
			if (!res.ok) throw new Error(await res.text());
			const { name } = await res.json();
			addImage(name);
		} catch (e) {
			say((e as Error).message);
		}
	};
	const backToIcons = () => {
		request.current?.abort();
		request.current = null;
		setSavingApp(false);
		setAppError("");
		setPicker("icons");
	};
	const useAppIcon = async (app: App) => {
		if (request.current) return;
		const controller = new AbortController();
		request.current = controller;
		setSavingApp(true);
		setAppError("");
		try {
			const res = await fetch(appIconUrl(app.exe || app.path, app.process, app.name), { method: "POST", signal: controller.signal });
			if (!res.ok) throw new Error(res.status === 404 ? t("editor.app_icon_unavailable") : await res.text());
			const { name } = await res.json();
			if (!controller.signal.aborted) addImage(name);
		} catch (e) {
			if (!controller.signal.aborted) setAppError((e as Error).message);
		} finally {
			if (request.current === controller) {
				request.current = null;
				setSavingApp(false);
			}
		}
	};
	const own = ownIcon(value);
	const theme = own && (
		<>
			<div class="field inline">
				<span class="label">{t("editor.icon_follows_theme")}</span>
				<Switch checked={own.themed} onChange={(on) => set(themeIcon(own.file, on))} label={t("editor.icon_follows_theme")} />
			</div>
			<span class="hint">{t("editor.icon_follows_theme_hint")}</span>
		</>
	);
	const q = query.trim();
	const names = q
		? Object.keys(ICONS)
				.map((n) => ({ n, score: fuzzy(q, `${n} ${iconName(n)}`) }))
				.filter((x) => x.score)
				.sort((a, b) => b.score - a.score)
				.map((x) => x.n)
		: Object.keys(ICONS);
	return (
		<>
			{bare ? (
				<button type="button" class="icon-pick" aria-label={t("editor.choose_an_icon")} title={t("editor.choose_an_icon")} onClick={() => setPicker("icons")}>
					<Icon name={value} size={26} />
					<span>
						<Icon name="edit" size={12} />
					</span>
				</button>
			) : (
				<button type="button" class="picker" onClick={() => setPicker("icons")}>
					<span class="app-badge">{value ? <Icon name={value} size={18} /> : null}</span>
					<span class="picker-text">
						<span>{value ? (own?.file ?? iconName(value)) : t("editor.no_icon")}</span>
					</span>
					<Icon name="chevron-right" size={14} />
				</button>
			)}
			{!bare && theme}
			{picker === "apps" && (
				<AppPicker
					initialTab="installed"
					onPick={useAppIcon}
					onClose={backToIcons}
					busy={savingApp}
					error={appError}
					footer={
						<button type="button" class="btn" onClick={backToIcons}>
							{t("hub.back")}
						</button>
					}
				/>
			)}
			{picker === "icons" && (
				<Modal
					title={t("editor.choose_an_icon")}
					onClose={() => setPicker(null)}
					footer={
						<div class="row wrap end">
							<button type="button" class="btn ghost" onClick={() => pick("")}>
								{t("editor.no_icon")}
							</button>
							<div class="row wrap end">
								<button type="button" class="btn" onClick={() => file.current?.click()}>
									<Icon name="image" size={16} />
									{t("editor.import_an_image")}
								</button>
								<button type="button" class="btn" style={{ whiteSpace: "normal", maxWidth: "100%" }} onClick={() => setPicker("apps")}>
									<Icon name="app" size={16} />
									{t("editor.use_a_program_icon")}
								</button>
							</div>
							<input
								ref={file}
								type="file"
								accept=".png,.jpg,.jpeg,.webp,.gif,.svg"
								hidden
								onChange={(e) => e.currentTarget.files?.[0] && upload(e.currentTarget.files[0])}
							/>
						</div>
					}>
					<input
						class="search"
						autofocus
						placeholder={t("editor.search_icons_for_example_mic_play")}
						aria-label={t("editor.search_icons")}
						value={query}
						onInput={(e) => setQuery(e.currentTarget.value)}
					/>
					{(userIcons.value?.length ?? 0) > 0 && !query && (
						<>
							<h3 class="modal-sub">{t("editor.your_images")}</h3>
							{bare && theme}
							<div class="icongrid">
								{userIcons.value!.map((name) => (
									<button
										type="button"
										key={name}
										class={`icon-opt${own?.file === name ? " on" : ""}`}
										title={name}
										aria-label={name}
										onClick={() => pick(`img:${name}`)}>
										<Icon name={`img:${name}`} size={26} />
									</button>
								))}
							</div>
							<h3 class="modal-sub">{t("editor.dashhub_icons")}</h3>
						</>
					)}
					<div class="icongrid">
						{names.map((name) => (
							<button
								type="button"
								key={name}
								class={`icon-opt${value === name ? " on" : ""}`}
								title={`${iconName(name)} (${name})`}
								aria-label={iconName(name)}
								onClick={() => pick(name)}>
								<Icon name={name} size={22} />
							</button>
						))}
					</div>
					{!names.length && <p class="pick-empty">{t("editor.no_icon_has_that_name")}</p>}
				</Modal>
			)}
		</>
	);
}
