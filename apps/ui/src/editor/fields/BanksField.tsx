import { useState } from "preact/hooks";
import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import type { Field } from "../../core/store";
import { Switch } from "../ui";

type Bank = { on?: boolean; words?: string[] };
const listed = (text: string) =>
	text
		.split(",")
		.map((x) => x.trim())
		.filter(Boolean);

/** Ready-made lists of words, each with a switch. A list is only saved once it is changed, so the others follow the language. */
export function BanksField({ field: f, value, set }: { field: Field; value: Record<string, Bank>; set: (v: Record<string, Bank>) => void }) {
	const [open, setOpen] = useState("");
	const [typed, setTyped] = useState("");
	return (
		<div class="field" role="group" aria-label={f.label}>
			<span class="label">{f.label}</span>
			<ul class="folders-list">
				{(f.choices ?? []).map(([id, name, original]) => {
					const bank = value[id] ?? {};
					const on = bank.on !== false;
					const ready = listed(original ?? "");
					const words = bank.words ?? ready;
					const change = (patch: Bank) => set({ ...value, [id]: { ...bank, ...patch } });
					const add = () => {
						const next = [...new Set([...words, ...listed(typed)])];
						if (next.length > words.length) change({ words: next, on: true });
						setTyped("");
					};
					return (
						<li key={id} class={`folders-row level-row bank${on ? "" : " off"}`}>
							<button
								type="button"
								class="bank-open"
								aria-expanded={open === id}
								onClick={() => {
									setOpen(open === id ? "" : id);
									setTyped("");
								}}>
								<Icon name="chevron-down" size={16} />
								<span class="picker-text">
									<span>{name}</span>
									<span class="picker-sub">{words.join(", ") || t("editor.bank_empty")}</span>
								</span>
							</button>
							<Switch checked={on} label={name} onChange={(v) => change({ on: v })} />
							{open === id && (
								<div class="bank-words">
									{words.length > 0 && (
										<span class="chips">
											{words.map((w) => (
												<button
													type="button"
													key={w}
													class="chip"
													aria-label={t("editor.remove_name", { name: w })}
													onClick={() => change({ words: words.filter((x) => x !== w) })}>
													{w} <Icon name="x" size={12} />
												</button>
											))}
										</span>
									)}
									<form
										class="row"
										onSubmit={(e) => {
											e.preventDefault();
											add();
										}}>
										<input
											type="text"
											value={typed}
											maxLength={200}
											placeholder={t("editor.bank_add")}
											aria-label={t("editor.bank_add")}
											onInput={(e) => setTyped(e.currentTarget.value)}
										/>
										<button type="submit" class="btn" disabled={!typed.trim()}>
											<Icon name="plus" size={14} />
											{t("editor.add")}
										</button>
									</form>
									{ready.length > 0 && words.join() !== ready.join() && (
										<button type="button" class="btn ghost small" onClick={() => change({ words: undefined })}>
											<Icon name="undo" size={14} />
											{t("editor.bank_reset")}
										</button>
									)}
								</div>
							)}
						</li>
					);
				})}
			</ul>
			{f.help && <span class="hint">{f.help}</span>}
		</div>
	);
}
