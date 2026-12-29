import type { ComponentChildren } from "preact";
import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import type { Cond } from "../../core/logic";
import type { Profile } from "../../core/profiles";
import { actionMeta, controlMeta, deck, plugins, type Action, type Page, type Sequence, type Widget } from "../../core/store";
import { asGrid } from "../../core/layout/desktop";
import { answer, type Step } from "./assistantState";
import { opensWhen } from "../profiles/OpensWhen";
import { PagePreview } from "../profiles/PagePreview";
import { Preview } from "../code/Code";
import { condsText } from "../logic/Conditions";
import { branchesOf, summarize } from "../logic/Logic";
import { findWidget } from "../model";
import { actionName, describeTrigger, repeatText, startsOf, triggerIcon, type Automation } from "../automations/Triggers";
import { allWidgets } from "../../widgets/definitions";

const GESTURES: Record<string, string> = { actions: "logic.tap", holdActions: "logic.long_press", doubleActions: "logic.double_tap" };
const PRESSED: Record<string, string> = { hold: "holdActions", double: "doubleActions" };

export const widgetName = (w: Widget): string =>
	w.label || w.name || (w.control && controlMeta.value.get(w.control)?.label) || allWidgets().find((m) => m.type === w.type)?.label || w.type;

/** Every action of a list in plain words, the ones inside a condition, a loop or a sequence included: a yes covers them all. */
function Actions({ list, depth = 0 }: { list?: Action[]; depth?: number }) {
	if (depth > 8 || !Array.isArray(list) || !list.length) return null;
	const inside = (label: string, actions?: Action[]) =>
		!!actions?.length && (
			<div class="assist-inside">
				{label && <span class="hint">{label}</span>}
				<Actions list={actions} depth={depth + 1} />
			</div>
		);
	return (
		<ol class="assist-actions">
			{list.map((a, i) => {
				if (a.do === "flow.if") {
					const { branches, otherwise } = branchesOf(a);
					return (
						<li key={i}>
							<Icon name="branch" size={14} />
							<div>
								{branches.map((b, n) => (
									<div key={n}>
										<span>
											{t(n ? "logic.else_if" : "logic.if")} {condsText(b.conds, b.join) || t("logic.condition_to_pick")}
										</span>
										{inside("", b.then)}
									</div>
								))}
								{inside(t("logic.else"), otherwise)}
							</div>
						</li>
					);
				}
				const about = a.do === "flow.call" ? "" : summarize(a);
				return (
					<li key={i}>
						<Icon name={actionMeta.value.get(a.do)?.icon ?? "bolt"} size={14} />
						<div>
							<span>
								{actionName(a)}
								{about && <span class="hint"> {about}</span>}
							</span>
							{a.do === "flow.call" && inside("", deck.value?.sequences?.find((s) => s.id === a.sequence)?.actions)}
							{inside("", a.actions)}
							{(Array.isArray(a.buttons) ? a.buttons : []).map((b: { label?: string; actions?: Action[] }, n: number) => (
								<div key={n}>{inside(b?.label ?? "", b?.actions)}</div>
							))}
						</div>
					</li>
				);
			})}
		</ol>
	);
}

function Part({ label, children }: { label: string; children: ComponentChildren }) {
	return (
		<div class="assist-part">
			<span class="assist-part-name">{label}</span>
			{children}
		</div>
	);
}

function AutomationCard({ a }: { a: Automation }) {
	return (
		<>
			<Part label={t("logic.when")}>
				{startsOf(a).map((tr, i) => (
					<span key={i} class="assist-line">
						<Icon name={triggerIcon(tr)} size={14} />
						<span>{describeTrigger(tr)}</span>
					</span>
				))}
			</Part>
			{!!a.only?.conds?.length && (
				<Part label={t("profiles.only_if")}>
					<span>{condsText(a.only.conds, a.only.join)}</span>
				</Part>
			)}
			<Part label={t("logic.then")}>
				<Actions list={a.actions} />
				{a.repeat && <span class="hint">{repeatText(a.repeat)}</span>}
			</Part>
			{!a.enabled && <span class="hint">{t("assistant.saved_off")}</span>}
		</>
	);
}

function ProfileCard({ p }: { p: Profile }) {
	const pages = p.pages.map((id) => deck.value?.pages.find((x) => x.id === id)).filter((x) => !!x);
	return (
		<>
			<Part label={t("logic.when")}>
				<span>{opensWhen(p)}</span>
			</Part>
			<Part label={t("assistant.pages")}>
				<div class="assist-pages">
					{pages.map((page) => (
						<figure key={page.id}>
							<PagePreview page={page} icons />
							<figcaption>{page.name}</figcaption>
						</figure>
					))}
				</div>
			</Part>
		</>
	);
}

/** One condition, or several with their join, as the conditions of a rule. */
const whenText = (rule?: Cond) => condsText(rule?.conds ?? (rule?.path ? [rule] : []), rule?.join);

const LIVE_HEIGHT = 280;

/** What a widget does and when it changes. A stack lists its own widgets: a yes covers their actions too. */
function WidgetLine({ w, box = w }: { w: Widget; box?: Widget }) {
	const shown = whenText(w.showWhen);
	const slides = w.type === "button" && controlMeta.value.get(w.holdSlider?.control)?.label;
	const changes = [...(Array.isArray(w.rules) && !w.cycle ? w.rules : []), ...(Array.isArray(w.looks) ? w.looks : [])];
	const kids: Widget[] = w.type === "stack" && Array.isArray(w.children) ? w.children : [];
	return (
		<li>
			<strong>{widgetName(w)}</strong>
			{w.type === "html" && (
				<div class="assist-live" style={{ maxWidth: `${(LIVE_HEIGHT * box.w) / box.h}px` }}>
					<Preview w={{ ...w, w: box.w, h: box.h }} />
				</div>
			)}
			{shown && (
				<div class="hint">
					{t("hub.show_only_if")} {shown}
				</div>
			)}
			{Object.entries(GESTURES).map(
				([key, label]) =>
					!!w[key]?.length && (
						<div key={key}>
							{key !== "actions" && <span class="hint">{t(label)}</span>}
							<Actions list={w[key]} />
						</div>
					)
			)}
			{slides && (
				<div class="hint">
					{t("logic.long_press")} · {slides}
				</div>
			)}
			{changes.map((r, i) => (
				<div key={i} class="hint assist-line">
					{(r.style?.bg || r.color) && <span class="rule-swatch" style={{ background: r.style?.bg || r.color }} aria-hidden="true" />}
					<span>{[r.name || r.label, whenText(r)].filter(Boolean).join(" · ")}</span>
				</div>
			))}
			{kids.length > 0 && (
				<ul class="assist-widgets assist-inside">
					{kids.map((c) => (
						<WidgetLine key={c.id} w={c} box={w} />
					))}
				</ul>
			)}
		</li>
	);
}

function PageCard(preview: { before?: Page | null; after?: Page | null }) {
	const [before, after] = [preview.before && asGrid(preview.before), preview.after && asGrid(preview.after)];
	const had = new Map(before?.widgets.map((w) => [w.id, JSON.stringify(w)]));
	const kept = new Set(after?.widgets.map((w) => w.id));
	const fresh = after?.widgets.filter((w) => had.get(w.id) !== JSON.stringify(w)) ?? [];
	const again = new Set(fresh.flatMap((w) => [w, ...(Array.isArray(w.children) ? w.children : [])]).map(widgetName));
	const gone = before?.widgets.filter((w) => !kept.has(w.id) && !again.has(widgetName(w))) ?? [];
	return (
		<>
			<PagePreview page={(after ?? before)!} icons />
			{fresh.length > 0 && (
				<Part label={t("assistant.on_it")}>
					<ul class="assist-widgets">
						{fresh.map((w) => (
							<WidgetLine key={w.id} w={w} />
						))}
					</ul>
				</Part>
			)}
			{gone.length > 0 && (
				<Part label={t("assistant.taken_off")}>
					<span>{gone.map(widgetName).join(", ")}</span>
				</Part>
			)}
		</>
	);
}

function Result({ preview }: { preview: NonNullable<Step["preview"]> }) {
	const { kind, before, after } = preview;
	if (kind === "pages") return <PageCard before={before as Page} after={after as Page} />;
	const item = after ?? before;
	if (kind === "automations") return <AutomationCard a={item as Automation} />;
	if (kind === "profiles") return <ProfileCard p={item as Profile} />;
	return <Actions list={(item as Sequence).actions} />;
}

function Settings({ id, enabled, settings }: { id: string; enabled?: boolean; settings?: Record<string, unknown> }) {
	const fields = plugins.value.find((p) => p.id === id)?.settings ?? [];
	return (
		<ul class="assist-widgets">
			{enabled !== undefined && <li>{t(enabled ? "assistant.turn_on" : "assistant.turn_off")}</li>}
			{Object.entries(settings ?? {}).map(([key, value]) => {
				const field = fields.find((f) => f.key === key);
				return (
					<li key={key}>
						<strong>{field?.label ?? key}</strong>{" "}
						{field?.kind === "secret"
							? "••••"
							: typeof value === "boolean"
								? t(value ? "editor.on" : "editor.off")
								: typeof value === "string"
									? value
									: JSON.stringify(value)}
					</li>
				);
			})}
		</ul>
	);
}

const MADE: Record<string, string> = { save_automation: "automation", save_sequence: "sequence", save_profile: "profile" };

function question({ name, args, preview }: Step) {
	const item = preview?.after ?? preview?.before;
	const widget = deck.value && args.id ? findWidget(deck.value, args.id) : undefined;
	const page = item?.name ?? deck.value?.pages.find((p) => p.id === args.page || p.name === args.page)?.name ?? "";
	if (MADE[name]) return t(`assistant.ask_${preview?.before ? "change" : "create"}_${MADE[name]}`, { name: item?.name ?? "" });
	if (name === "add_widgets") return t(args.replace ? "assistant.ask_redo_page" : "assistant.ask_add_widgets", { name: page });
	if (name === "add_page") return t("assistant.ask_create_page", { name: page });
	if (name === "update_page") return t("assistant.ask_change_page", { name: page });
	if (name === "remove_page" || name === "remove_saved") return t("assistant.ask_remove", { name: page });
	if (name === "remove_widget") return t("assistant.ask_remove", { name: widget ? widgetName(widget) : "" });
	if (name === "update_widget") return t("assistant.ask_change_page", { name: widget ? widgetName(widget) : "" });
	if (name === "configure_extension") return t("assistant.ask_extension", { name: plugins.value.find((p) => p.id === args.id)?.name ?? args.id });
	if (name === "press_button") return t("assistant.ask_press", { name: widget ? widgetName(widget) : "" });
	if (name === "set_slider") return t("assistant.ask_set", { name: widget ? widgetName(widget) : "", value: `${args.percent} %` });
	if (name === "set_variable") return t("assistant.ask_set", { name: args.name, value: String(args.value) });
	if (name === "show_message") return t("assistant.ask_message");
	if (name === "undo") return t("assistant.ask_undo");
	return t("assistant.ask_run");
}

/** What the assistant wants to do, in full, before the owner's yes. */
export function Proposal({ step }: { step: Step }) {
	const { name, args, preview } = step;
	const pressed = name === "press_button" && deck.value ? findWidget(deck.value, args.id) : undefined;
	const title = question(step);
	return (
		<div class="assist-card asks" role="group" aria-label={title}>
			<strong class="assist-card-title">{title}</strong>
			{preview && <Result preview={preview} />}
			{name === "run_actions" && <Actions list={args.actions} />}
			{pressed && <Actions list={pressed[PRESSED[args.gesture]]?.length ? pressed[PRESSED[args.gesture]] : pressed.actions} />}
			{name === "configure_extension" && <Settings id={args.id} enabled={args.enabled} settings={args.settings} />}
			{name === "show_message" && (
				<p>
					{args.title}
					{args.body && <span class="hint"> {args.body}</span>}
				</p>
			)}
			<details>
				<summary>{t("assistant.details")}</summary>
				<pre dir="ltr">{JSON.stringify(args, null, 1)}</pre>
			</details>
			<div class="row">
				<button type="button" class="btn primary small" onClick={() => answer(step.id, true)}>
					<Icon name="check" size={14} />
					{t("assistant.allow")}
				</button>
				<button type="button" class="btn small" onClick={() => answer(step.id, false)}>
					{t("assistant.refuse")}
				</button>
			</div>
		</div>
	);
}

/** What was saved and runs from now on, kept readable in the conversation. A page shows in the editor itself. */
export function Saved({ step }: { step: Step }) {
	const name = step.preview?.after?.name;
	return (
		<div class="assist-card">
			<span class="assist-card-title assist-line">
				<Icon name="check" size={16} />
				<strong>{t(`assistant.saved_${MADE[step.name]}`, { name: name ?? "" })}</strong>
			</span>
			<Result preview={step.preview!} />
		</div>
	);
}

export const isSaved = (step: Step) => step.state === "done" && !!MADE[step.name] && !!step.preview?.after;
