import { useEffect, useState } from "preact/hooks";
import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { api, type Field } from "../../core/store";
import { FolderDialog } from "./FolderField";

type Row = { id: string; name: string; text: string; path?: string | null; done?: boolean; install?: string | null; remove?: string | null; folder?: boolean };
type Data = { rows: Row[]; empty?: string | null };

// What an extension can set up in other programs. The extension writes every text, so this list only shows them and sends the button that was pressed.
export function InstallsField({ field: f }: { field: Field }) {
	const [data, setData] = useState<Data | null>(null);
	const [busy, setBusy] = useState("");
	const [failed, setFailed] = useState({ id: "", text: "" });
	const [picking, setPicking] = useState<Row | null>(null);
	useEffect(() => {
		api<Data>("GET", f.url!)
			.then(setData)
			.catch((e) => setFailed({ id: "", text: e.message }));
	}, [f.url]);
	const send = async (id: string, what: "install" | "remove" | "folder", folder?: string) => {
		setBusy(id);
		setFailed({ id: "", text: "" });
		try {
			setData(await api<Data>("POST", f.url!, { id, do: what, folder }));
		} catch (e) {
			setFailed({ id, text: (e as Error).message });
		} finally {
			setBusy("");
		}
	};
	const warn = (text: string) => (
		<span class="hint warn" role="alert">
			{text}
		</span>
	);
	return (
		<div class="field">
			<span class="label">{f.label}</span>
			{!data && !failed.text && <span class="hint">{t("editor.loading")}</span>}
			{failed.text && !failed.id && warn(failed.text)}
			{data?.empty && <span class="hint">{data.empty}</span>}
			{!!data?.rows.length && (
				<ul class="folders-list">
					{data.rows.map((r) => (
						<li key={r.id} class="folders-row installs-row">
							<span class="picker-text" title={r.path || undefined}>
								<span class="installs-name">
									{r.name}
									{r.done && <Icon name="check" size={14} />}
								</span>
								<span class="picker-sub">{r.text}</span>
								{failed.id === r.id && warn(failed.text)}
							</span>
							<span class="installs-keys">
								{r.install && (
									<button
										type="button"
										class="btn small primary"
										disabled={!!busy}
										aria-label={`${r.install}, ${r.name}`}
										onClick={() => void send(r.id, "install")}>
										{r.install}
									</button>
								)}
								{r.remove && (
									<button type="button" class="btn small" disabled={!!busy} aria-label={`${r.remove}, ${r.name}`} onClick={() => void send(r.id, "remove")}>
										{r.remove}
									</button>
								)}
								{r.folder && (
									<button
										type="button"
										class="mini"
										disabled={!!busy}
										title={t("editor.folder_choose")}
										aria-label={`${t("editor.folder_choose")}, ${r.name}`}
										onClick={() => setPicking(r)}>
										<Icon name="folder" size={16} />
									</button>
								)}
							</span>
						</li>
					))}
				</ul>
			)}
			{f.help && !data?.empty && <span class="hint">{f.help}</span>}
			{picking && (
				<FolderDialog
					start=""
					onPick={(path) => {
						setPicking(null);
						void send(picking.id, "folder", path);
					}}
					onClose={() => setPicking(null)}
				/>
			)}
		</div>
	);
}
