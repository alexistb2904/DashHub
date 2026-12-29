import { useEffect, useId, useRef, useState } from "preact/hooks";
import { appearance } from "../../core/appearance";
import { lang, t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { plugins } from "../../core/store";
import { forTheAi, jsonIn } from "./prompt";
import { Modal, PathStep } from "../controls/ui";

type About = "theme" | "profile";

const GUIDES: Record<About, () => Promise<{ default: string }>> = {
	theme: () => import("../../../../../THEME_CREATOR.md?raw"),
	profile: () => import("../../../../../HUB_CREATOR.md?raw"),
};

function promptOf(about: About, guide: string, start: string) {
	const language = new Intl.DisplayNames(["en"], { type: "language" }).of(lang.value) ?? lang.value;
	const on = plugins.value.filter((p) => p.enabled && !p.system).map((p) => `${p.name} (${p.id})`);
	return [
		`Read the guide at the end of this message, then ${about === "theme" ? "design a DashHub theme for me" : "build a DashHub profile for me"}. Ask me your questions first, unless you already know the answers. Write to me in ${language}.`,
		["What you can already know:", `- My computer runs ${appearance.value?.os ?? "Windows"}.`, ...(about === "profile" && on.length ? [`- Extensions turned on in my DashHub: ${on.join(", ")}.`] : []), start].join("\n"),
		"---",
		forTheAi(guide),
	].join("\n\n");
}

/** The way in: what an AI can do here, in one line. */
export function AiCard({ about, onClick }: { about: About; onClick: () => void }) {
	return (
		<button type="button" class="ai-card" onClick={onClick}>
			<Icon name="sparkle" size={20} />
			<span class="ai-card-text">
				<strong>{t(`editor.ai_${about}`)}</strong>
				<span>{t(`editor.ai_${about}_text`)}</span>
			</span>
			<Icon name="chevron-right" size={16} />
		</button>
	);
}

/** Hands the guide to the person's own AI and takes its answer back. `take` gives a sentence when the answer cannot be used. */
export function AiGuide({ about, start, take, onClose }: { about: About; start: string; take: (json: string) => Promise<string | void>; onClose: () => void }) {
	const id = useId();
	const [prompt, setPrompt] = useState("");
	const [copied, setCopied] = useState(false);
	const [answer, setAnswer] = useState("");
	const [error, setError] = useState("");
	const [busy, setBusy] = useState(false);
	const whole = useRef<HTMLDetailsElement>(null);
	const file = useRef<HTMLInputElement>(null);
	const load = () => {
		setError("");
		GUIDES[about]().then(
			(guide) => setPrompt(promptOf(about, guide.default, start)),
			() => setError(t("editor.ai_not_loaded"))
		);
	};
	useEffect(load, []);
	const copy = async () => {
		try {
			await navigator.clipboard.writeText(prompt);
			setCopied(true);
		} catch {
			// The clipboard is closed to a page opened over the network: the text is selected, ready for Ctrl+C.
			whole.current!.open = true;
			getSelection()?.selectAllChildren(whole.current!.querySelector("pre")!);
		}
	};
	const save = () => {
		const url = URL.createObjectURL(new Blob([prompt], { type: "text/markdown" }));
		Object.assign(document.createElement("a"), { href: url, download: `dashhub-${about}-prompt.md` }).click();
		setTimeout(() => URL.revokeObjectURL(url), 1000);
	};
	const use = async (text: string) => {
		const json = jsonIn(text);
		if (!json) return setError(t("editor.ai_no_code"));
		setBusy(true);
		const wrong = await take(json).catch((e: Error) => e.message);
		setBusy(false);
		setError(wrong ?? "");
	};
	return (
		<Modal title={t(`editor.ai_${about}`)} class="ai-dialog" onClose={onClose}>
			<ol class="path ai-path">
				<PathStep title={t(`editor.ai_${about}_start`)} hint={t(`editor.ai_${about}_start_hint`)} />
				<PathStep title={t("editor.ai_give")} hint={t("editor.ai_give_hint")} state={copied ? "done" : undefined}>
					<div class="row ai-row">
						<button type="button" class="btn primary" disabled={!prompt} onClick={() => void copy()}>
							<Icon name={copied ? "check" : "copy"} size={16} />
							<span aria-live="polite">{t(copied ? "access.copied" : "editor.ai_copy")}</span>
						</button>
						<button type="button" class="btn ghost" disabled={!prompt} onClick={save}>
							<Icon name="download" size={16} />
							{t("editor.ai_file")}
						</button>
					</div>
					<details class="ai-whole" ref={whole}>
						<summary>
							{t("editor.ai_read")}
							<Icon name="chevron-down" size={14} />
						</summary>
						<pre dir="ltr" lang="en" tabIndex={0}>
							{prompt}
						</pre>
					</details>
				</PathStep>
				<PathStep title={t("editor.ai_back")} hint={t("editor.ai_back_hint")}>
					<textarea
						class="ai-answer"
						rows={5}
						dir="ltr"
						spellcheck={false}
						aria-label={t("editor.ai_back")}
						aria-describedby={error ? id : undefined}
						placeholder={'{ "…": "…" }'}
						value={answer}
						onInput={(e) => {
							setAnswer(e.currentTarget.value);
							setError("");
						}}
					/>
					{error && (
						<p class="hint warn" id={id} role="alert">
							{error}
						</p>
					)}
					<div class="row ai-row">
						<button type="button" class="btn primary" disabled={busy || !answer.trim()} onClick={() => void use(answer)}>
							<Icon name="check" size={16} />
							{t(`editor.ai_${about}_use`)}
						</button>
						<button type="button" class="btn ghost" disabled={busy} onClick={() => file.current?.click()}>
							<Icon name="upload" size={16} />
							{t("editor.ai_open")}
						</button>
						<input
							ref={file}
							type="file"
							accept=".json,.txt,.md,application/json"
							hidden
							onChange={async (e) => {
								const picked = e.currentTarget.files?.[0];
								e.currentTarget.value = "";
								if (picked) await use(await picked.text());
							}}
						/>
					</div>
				</PathStep>
			</ol>
		</Modal>
	);
}
