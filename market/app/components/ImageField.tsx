import { useId, useRef, useState } from "react";
import { Icon } from "./Icon";

type Props = {
	name: string;
	initial: string[];
	max: number;
	square?: boolean;
	describedBy?: string;
	invalid?: boolean;
	required?: string;
};

const TYPES = "image/png,image/jpeg,image/webp,image/gif,image/avif,image/svg+xml,.svg";

export function ImageField({ name, initial, max, square, describedBy, invalid, required }: Props) {
	const [urls, setUrls] = useState(initial);
	const [busy, setBusy] = useState(0);
	const [errors, setErrors] = useState<string[]>([]);
	const [link, setLink] = useState("");
	const [over, setOver] = useState(false);
	const input = useRef<HTMLInputElement>(null);
	const id = useId();
	const room = max - urls.length - busy;

	const send = async (files: File[]) => {
		const list = files.slice(0, Math.max(0, room));
		if (!list.length) return;
		setErrors(files.length > list.length ? [`Only ${max === 1 ? "one picture" : `${max} pictures`} fit here.`] : []);
		setBusy((b) => b + list.length);
		for (const file of list) {
			const body = new FormData();
			body.set("image", file);
			try {
				const res = await fetch("/api/uploads", { method: "POST", body });
				const out = (await res.json().catch(() => ({ error: `the site answered ${res.status}. Try again in a minute.` }))) as { url?: string; error?: string };
				if (out.url) setUrls((u) => [...u, out.url!].slice(0, max));
				else setErrors((e) => [...e, `${file.name}: ${out.error ?? "the upload failed."}`]);
			} catch {
				setErrors((e) => [...e, `${file.name}: the connection dropped. Try again.`]);
			} finally {
				setBusy((b) => b - 1);
			}
		}
	};

	const images = (files: Iterable<File>) => [...files].filter((f) => f.type.startsWith("image/"));

	const pasteButton = async () => {
		try {
			const files: File[] = [];
			for (const item of await navigator.clipboard.read()) {
				const type = item.types.find((t) => t.startsWith("image/"));
				if (type) files.push(new File([await item.getType(type)], `pasted.${type.split("/")[1].replace("svg+xml", "svg")}`, { type }));
			}
			if (files.length) void send(files);
			else setErrors(["There's no picture in the clipboard. Copy one first."]);
		} catch {
			setErrors(["The browser didn't share the clipboard. Click the upload box and press Ctrl+V instead."]);
		}
	};

	const add = () => {
		const url = link.trim();
		if (!url) return;
		if (!/^https:\/\//.test(url)) return setErrors(["A link starts with https://"]);
		if (room < 1) return setErrors([`Only ${max === 1 ? "one picture" : `${max} pictures`} fit here.`]);
		setUrls((u) => [...u, url]);
		setLink("");
		setErrors([]);
	};

	const move = (i: number, by: number) =>
		setUrls((u) => {
			const next = [...u];
			[next[i], next[i + by]] = [next[i + by], next[i]];
			return next;
		});

	return (
		<div
			className={`imagefield${square ? " square" : ""}`}
			aria-invalid={invalid || undefined}
			onPaste={(e) => {
				const files = images(e.clipboardData.files);
				if (!files.length || room < 1) return;
				e.preventDefault();
				void send(files);
			}}>
			<input type="hidden" name={name} value={urls.join("\n")} data-required={required ? "" : undefined} data-label={required} />
			<ul className="tiles" aria-describedby={describedBy}>
				{urls.map((url, i) => (
					<li key={url} className="tile">
						<img src={url} alt="" loading="lazy" referrerPolicy="no-referrer" />
						{!square && i === 0 && <span className="badge">Cover</span>}
						<div className="tools">
							{!square && i > 0 && (
								<button type="button" className="icon-btn" onClick={() => move(i, -1)} aria-label={`Move picture ${i + 1} earlier`}>
									<Icon name="left" size={16} />
								</button>
							)}
							{!square && i < urls.length - 1 && (
								<button type="button" className="icon-btn" onClick={() => move(i, 1)} aria-label={`Move picture ${i + 1} later`}>
									<Icon name="right" size={16} />
								</button>
							)}
							<button
								type="button"
								className="icon-btn"
								onClick={() => setUrls((u) => u.filter((x) => x !== url))}
								aria-label={square ? "Remove the logo" : `Remove picture ${i + 1}`}>
								<Icon name="trash" size={16} />
							</button>
						</div>
					</li>
				))}
				{Array.from({ length: busy }, (_, i) => (
					<li key={`busy-${i}`} className="tile loading" aria-label="Uploading">
						<span>Uploading…</span>
					</li>
				))}
				{room > 0 && (
					<li
						className={`tile drop${over ? " over" : ""}`}
						onDragOver={(e) => {
							e.preventDefault();
							setOver(true);
						}}
						onDragLeave={() => setOver(false)}
						onDrop={(e) => {
							e.preventDefault();
							setOver(false);
							void send([...e.dataTransfer.files]);
						}}>
						<button type="button" onClick={() => input.current?.click()}>
							<Icon name="upload" />
							<span>{square ? "Upload a logo" : "Upload pictures"}</span>
							<small>drop or paste {square ? "it" : "them"} here. PNG, JPEG, WebP or GIF up to 10 MB, SVG up to 512 KB.</small>
						</button>
						<input
							ref={input}
							type="file"
							accept={TYPES}
							multiple={!square}
							hidden
							onChange={(e) => {
								void send([...(e.target.files ?? [])]);
								e.target.value = "";
							}}
						/>
					</li>
				)}
			</ul>
			{room > 0 && (
				<div className="linkrow">
					<label className="sr" htmlFor={`${id}-link`}>
						Picture link
					</label>
					<input
						id={`${id}-link`}
						type="url"
						value={link}
						onChange={(e) => setLink(e.target.value)}
						onKeyDown={(e) => {
							if (e.key === "Enter") {
								e.preventDefault();
								add();
							}
						}}
						placeholder="Or paste a link from GitHub, GitLab or Imgur"
						spellCheck={false}
					/>
					<button type="button" className="btn" onClick={add}>
						Add
					</button>
					<button type="button" className="btn" onClick={() => void pasteButton()}>
						<Icon name="paste" size={16} />
						Paste picture
					</button>
				</div>
			)}
			{errors.map((e) => (
				<span key={e} className="error-text" role="alert">
					{e}
				</span>
			))}
		</div>
	);
}
