import { useEffect, useRef, useState } from "react";
import { t } from "../../i18n";
import { Icon } from "../ui/Icon";
import { FieldError, fieldProps } from "./Field";
import { type Edit, type Format, addBlock, format } from "./markdown-edit";
import { TYPES, pictureFiles, uploadPicture } from "./upload";

type Props = { label: string; hint: string; error?: string; rows: number; maxLength: number; initial?: string; placeholder: string };

const MAX_AT_ONCE = 10;
const GROUPS: Format[][] = [
	["heading", "bold", "italic", "link"],
	["list", "numbers", "table"],
];

/** The description of a listing: Markdown with buttons that write it, and a second tab with what the listing will show. */
export function MarkdownField({ label, hint, error, rows, maxLength, initial = "", placeholder }: Props) {
	const [text, setText] = useState(initial);
	// The height of the editor while the preview is open, so the page under it doesn't jump.
	const [height, setHeight] = useState<number | null>(null);
	const preview = height !== null;
	const [html, setHtml] = useState<string | null>("");
	const [errors, setErrors] = useState<string[]>([]);
	const area = useRef<HTMLTextAreaElement>(null);
	const input = useRef<HTMLInputElement>(null);
	const sent = useRef(0);
	const problems = { description: error };

	useEffect(() => {
		if (!preview) return;
		if (!text.trim()) return setHtml("");
		const stop = new AbortController();
		const body = new FormData();
		body.set("text", text);
		fetch("/api/preview", { method: "POST", body, signal: stop.signal })
			.then(async (res): Promise<{ html: string | null }> => (res.ok ? res.json() : { html: null }))
			.catch(() => ({ html: null }))
			.then((out) => stop.signal.aborted || setHtml(out.html));
		return () => stop.abort();
	}, [text, preview]);

	/** Changes the text without touching the selection, and tells React and the draft about it. */
	const replace = (written: string, start: number, end: number) => {
		area.current!.setRangeText(written, start, end, "preserve");
		area.current!.dispatchEvent(new Event("input", { bubbles: true }));
	};

	const put = (edit: Edit) => {
		const box = area.current!;
		box.focus();
		box.setSelectionRange(edit.start, edit.end);
		// The only way to write in a field that Ctrl+Z can undo.
		if (!document.execCommand("insertText", false, edit.text)) replace(edit.text, edit.start, edit.end);
		box.setSelectionRange(...edit.select);
	};

	const send = async (files: File[]) => {
		setErrors(files.length > MAX_AT_ONCE ? [t("store.only_n_pictures_fit", MAX_AT_ONCE)] : []);
		const jobs = files.slice(0, MAX_AT_ONCE).map((file) => {
			const mark = `![${t("store.uploading_2")} ${++sent.current}]()`;
			put(addBlock(mark, area.current!.value, area.current!.selectionEnd));
			return { file, mark };
		});
		for (const { file, mark } of jobs) {
			const out = await uploadPicture(file);
			if (!area.current) return;
			const at = area.current.value.indexOf(mark);
			const alt = file.name.replace(/\.\w+$/, "").replace(/[[\]\\]/g, "");
			if (at >= 0) replace(out.url ? `![${alt}](${out.url})` : "", at, at + mark.length);
			if (out.error) setErrors((e) => [...e, out.error!]);
		}
	};

	return (
		<div className="field">
			<label htmlFor="description">{label}</label>
			<div className="md-box">
				<div className="md-bar">
					<div className="md-tabs" role="group" aria-label={label}>
						<button type="button" aria-pressed={!preview} onClick={() => setHeight(null)}>
							{t("store.editor")}
						</button>
						<button type="button" aria-pressed={preview} onClick={() => setHeight((now) => now ?? area.current!.offsetHeight)}>
							{t("store.preview")}
						</button>
					</div>
					<div className="md-tools" role="group" aria-label={t("store.formatting")} hidden={preview}>
						{GROUPS.map((group) => (
							<div key={group[0]}>
								{group.map((kind) => (
									<button
										key={kind}
										type="button"
										title={t(`store.format_${kind}`)}
										aria-label={t(`store.format_${kind}`)}
										onClick={() => put(format(kind, area.current!.value, area.current!.selectionStart, area.current!.selectionEnd))}>
										<Icon name={kind} size={18} />
									</button>
								))}
							</div>
						))}
						<div>
							<button type="button" title={t("store.format_image")} aria-label={t("store.format_image")} onClick={() => input.current?.click()}>
								<Icon name="image" size={18} />
							</button>
						</div>
						<input
							ref={input}
							type="file"
							accept={TYPES}
							multiple
							hidden
							onChange={(e) => {
								void send([...(e.target.files ?? [])]);
								e.target.value = "";
							}}
						/>
					</div>
				</div>
				<textarea
					hidden={preview}
					ref={area}
					id="description"
					{...fieldProps(problems, "description")}
					rows={rows}
					maxLength={maxLength}
					defaultValue={initial}
					placeholder={placeholder}
					onChange={(e) => setText(e.target.value)}
					onPaste={(e) => {
						const files = pictureFiles(e.clipboardData.files);
						// Office apps add a picture of the text they copy.
						if (!files.length || e.clipboardData.getData("text/plain")) return;
						e.preventDefault();
						void send(files);
					}}
					onDragOver={(e) => e.dataTransfer.types.includes("Files") && e.preventDefault()}
					onDrop={(e) => {
						if (!e.dataTransfer.files.length) return;
						e.preventDefault();
						void send([...e.dataTransfer.files]);
					}}
				/>
				{preview && (
					<div className="md-preview" style={{ minHeight: height }} aria-live="polite">
						{html ? (
							<div className="prose" dangerouslySetInnerHTML={{ __html: html }} />
						) : (
							<p className="hint">{html === null ? t("store.the_preview_didnt_load") : !text.trim() && t("store.nothing_to_preview_yet")}</p>
						)}
					</div>
				)}
			</div>
			<small id="description-hint">{hint}</small>
			<FieldError errors={problems} name="description" />
			{errors.map((e) => (
				<span key={e} className="error-text" role="alert">
					{e}
				</span>
			))}
		</div>
	);
}
