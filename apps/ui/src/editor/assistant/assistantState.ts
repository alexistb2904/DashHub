import { signal } from "@preact/signals";
import { t } from "../../core/i18n";
import { api, deck, deckRev, say, type Deck } from "../../core/store";
import { adopt, currentPage, saved, selected, showAdded } from "../model";

const BASE = "/api/admin/assistant";

export type ProviderId = "chatgpt" | "openai" | "openrouter" | "ollama" | "lmstudio" | "custom";
export type Access = "manual" | "auto";
export type Limits = Partial<Record<"five_hour" | "week", { percent: number; resets_at: number }>>;
export type DictationModel = { id: string; name: string; size: number; language: string | null };
export type AssistantStatus = {
	provider: ProviderId | null;
	providers: Record<ProviderId, { url: string; model: string; effort: string; key: boolean }>;
	access: Access;
	connected: boolean;
	chatgpt: { signed_in: boolean; email: string; waiting: boolean; error: string | null; known: boolean; available: boolean };
	dictation: {
		supported: boolean;
		installed: string | null;
		loading: string | null;
		downloaded: number;
		error: string | null;
		models: DictationModel[];
	};
};

export type Step = {
	kind: "step";
	id: string;
	name: string;
	args: Record<string, any>;
	state: "ask" | "run" | "done" | "error" | "refused";
	message?: string;
	preview?: { kind: "pages" | "sequences" | "automations" | "profiles"; before: Saved | null; after: Saved | null } | null;
};
type Saved = { id: string; name: string };
export type Entry =
	| { kind: "me"; text: string }
	| { kind: "text"; text: string }
	| Step
	| { kind: "error"; message: string; action?: "settings" | "usage" | null }
	| { kind: "changed"; deck: Deck | null };

export const status = signal<AssistantStatus | null>(null);
export const limits = signal<Limits>({});
export const entries = signal<Entry[]>([]);
export type Tokens = { input: number; cached: number; output: number };
/** What this conversation used, as the service counts it. */
export const tokens = signal<Tokens | null>(null);
export const running = signal(false);
export const open = signal(false);

const take = (next: AssistantStatus) => (status.value = next);
export const loadStatus = () => api<AssistantStatus>("GET", BASE).then(take);
export const configure = (changes: Partial<Record<"provider" | "access" | "url" | "key" | "model" | "effort", string>>) =>
	api<AssistantStatus>("PUT", BASE, changes).then((next) => {
		take(next);
		if ("url" in changes || "key" in changes) loadModels(true);
	});
export const loadLimits = () => api<Limits>("GET", `${BASE}/chatgpt/usage`).then((next) => (limits.value = next));

export type Model = { value: string; label: string; about: string; efforts: string[]; effort: string };
/** The models of the chosen service. `of` says which service, address and account they belong to. */
export const models = signal<{ of: string; list: Model[]; loading?: boolean; error?: string }>({ of: "", list: [] });

export function loadModels(again = false) {
	const now = status.value;
	if (!now?.provider || !now.connected) return;
	const { url, key } = now.providers[now.provider];
	const of = [now.provider, url, key, now.chatgpt.email].join(" ");
	if (!again && models.value.of === of) return;
	const asked = (models.value = { of, list: [], loading: true });
	const got = (rest: { list: Model[]; error?: string }) => models.value === asked && (models.value = { of, ...rest });
	api<Model[]>("GET", `${BASE}/models`).then(
		(list) => got({ list }),
		(e: Error) => got({ list: [], error: e.message })
	);
}
export const signIn = (other: boolean) => api<{ url: string }>("POST", `${BASE}/chatgpt`, { other });
export const signOut = () => api<AssistantStatus>("DELETE", `${BASE}/chatgpt`).then(take);
export const installDictation = (model: string) => api<AssistantStatus>("POST", `${BASE}/dictation`, { model, confirmed: true }).then(take);
export const removeDictation = () => api<AssistantStatus>("DELETE", `${BASE}/dictation`).then(take);

export async function transcribe(pcm: Float32Array): Promise<string> {
	const res = await fetch(`${BASE}/dictation/text`, { method: "POST", headers: { "Content-Type": "application/octet-stream" }, body: pcm as Float32Array<ArrayBuffer> });
	if (!res.ok) throw new Error((await res.text()) || t("hub.error_status", { status: res.status }));
	return (await res.json()).text;
}

const isOpen = (step: Step) => step.state === "ask" || step.state === "run";
const push = (entry: Entry) => (entries.value = [...entries.value, entry]);

function onEvent(event: Record<string, any>) {
	const all = entries.value;
	const last = all.at(-1);
	if (event.type === "text") {
		if (last?.kind === "text") entries.value = [...all.slice(0, -1), { ...last, text: last.text + event.delta }];
		else if (event.delta.trim()) push({ kind: "text", text: event.delta });
	} else if (event.type === "step") {
		const step: Step = { kind: "step", id: event.id, name: event.name, args: event.args, state: event.state, message: event.message, preview: event.preview };
		// A server may use the same id again in its next answer, so only a step still open is replaced.
		const at = all.map((e) => e.kind === "step" && e.id === step.id && isOpen(e)).lastIndexOf(true);
		entries.value = at < 0 ? [...all, step] : all.map((e, i) => (i === at ? step : e));
	} else if (event.type === "usage") tokens.value = { input: event.input, cached: event.cached, output: event.output };
	else if (event.type === "error") push({ kind: "error", message: event.message, action: event.action });
}

async function* lines(res: Response) {
	const reader = res.body!.pipeThrough(new TextDecoderStream()).getReader();
	let rest = "";
	for (;;) {
		const { value, done } = await reader.read();
		if (done) return;
		const parts = (rest + value).split("\n");
		rest = parts.pop()!;
		for (const line of parts) if (line) yield JSON.parse(line);
	}
}

const pause = (ms: number) => new Promise((done) => setTimeout(done, ms));

// Cleared once the PC has the first question: until then it may still hold the conversation before.
let fresh = true;

export async function send(text: string) {
	if (running.value || !text.trim() || !deck.value) return;
	running.value = true;
	let unfollow = () => {};
	push({ kind: "me", text: text.trim() });
	try {
		if (!(await saved())) return void push({ kind: "error", message: t("editor.not_saved") });
		const before = deck.value;
		let last = before,
			made = false,
			own = false;
		// The owner can edit while the AI works: their changes stay undo steps of their own.
		unfollow = deck.subscribe((now) => {
			if (!now || now === last) return;
			own = adopt(last, own);
			made ||= own;
			last = now;
		});
		let rev: string | undefined;
		try {
			const res = await fetch(`${BASE}/chat`, {
				method: "POST",
				headers: { "Content-Type": "application/json" },
				body: JSON.stringify({ text, page: currentPage()?.monitor?.id ?? currentPage()?.id, selected: selected.value, fresh }),
			});
			if (!res.ok) throw new Error((await res.text()) || t("hub.error_status", { status: res.status }));
			fresh = false;
			for await (const event of lines(res)) {
				if (event.type === "done" && event.changed) rev = event.rev;
				else onEvent(event);
			}
		} catch (e) {
			push({ kind: "error", message: e instanceof TypeError ? t("hub.the_pc_didnt_answer") : (e as Error).message });
		}
		// The pages arrive on another connection, a little before or after the end of the answer.
		for (let i = 0; i < 20 && (rev ? deckRev.value !== rev : i < 3); i++) await pause(100);
		if (made) {
			showAdded(before);
			push({ kind: "changed", deck: own ? deck.value : null });
		}
	} finally {
		unfollow();
		entries.value = entries.value.map((e) => (e.kind === "step" && isOpen(e) ? { ...e, state: "refused" } : e));
		running.value = false;
	}
}

export const stop = () => void api("POST", `${BASE}/stop`, {}).catch((e: Error) => say(e.message));
export const answer = (id: string, yes: boolean) => void api("POST", `${BASE}/answer`, { id, yes }).catch((e: Error) => say(e.message));

export function restart() {
	entries.value = [];
	tokens.value = null;
	fresh = true;
}
