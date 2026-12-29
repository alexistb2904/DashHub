const { html, hooks, live: state = window.DashHub.state, editing, registerWidget, run, guess, Key, Icon, Empty, TextField, openSheet, t } = window.DashHub;

const keyOf = (name) =>
  (name ?? "")
    .trim()
    .split(/\s+/)
    .join(" ")
    .toLowerCase()
    .replace(/[^\p{L}\p{N}]+/gu, "_")
    .replace(/^_+|_+$/g, "") || "main";
const titleOf = (w, list) => list?.name || w.list || t("notes.notes");

function AddSheet({ w, close }) {
  const [text, setText] = hooks.useState("");
  const add = async () => {
    if (editing.value || !text.trim()) return;
    if (await run(w, "notes.add", { list: w.list ?? "", text: text.trim() })) setText("");
  };
  return html`
    <div class="sheet-body nt-sheet">
      <h2 class="sheet-title">${t("notes.add_to", { list: titleOf(w, state.value.notes?.lists?.[keyOf(w.list)]) })}</h2>
      <${TextField} class="nt-field" value=${text} onInput=${setText} label=${t("notes.item")} placeholder=${t("notes.what_to_add")}
        onKeyDown=${(e) => e.key === "Enter" && (e.preventDefault(), add())} />
      <div class="nt-actions">
        <${Key} class="nt-go" label=${t("notes.done")} onPress=${close}>${t("notes.done")}<//>
        <${Key} class="nt-go nt-primary" label=${t("notes.add")} onPress=${add}>${t("notes.add")}<//>
      </div>
    </div>`;
}

function NoteSheet({ w, close }) {
  const list = state.value.notes?.lists?.[keyOf(w.list)];
  const [text, setText] = hooks.useState(list?.note ?? "");
  const save = async () => {
    if (!editing.value && (await run(w, "notes.set_note", { list: w.list ?? "", text }))) close();
  };
  return html`
    <div class="sheet-body nt-sheet">
      <h2 class="sheet-title">${titleOf(w, list)}</h2>
      <${TextField} class="nt-field" multiline rows=${8} value=${text} onInput=${setText} label=${t("notes.note")} placeholder=${t("notes.write_here")} />
      <div class="nt-actions">
        <${Key} class="nt-go" label=${t("notes.cancel")} onPress=${close}>${t("notes.cancel")}<//>
        <${Key} class="nt-go nt-primary" label=${t("notes.save")} onPress=${save}>${t("notes.save")}<//>
      </div>
    </div>`;
}

function Note({ w, list }) {
  const edit = () => !editing.value && openSheet(NoteSheet, { w });
  if (!list?.note) {
    return html`
      <div class="nt nt-empty">
        <${Empty} icon="note" title=${t("notes.empty_note")} hint=${t("notes.write_hint")} />
        <${Key} class="nt-add" label=${t("notes.write_the_note")} onPress=${edit}><${Icon} name="plus" size=${22} /><//>
      </div>`;
  }
  return html`
    <${Key} class="nt-note" label=${t("notes.edit_the_note")} onPress=${edit}>
      <span class="nt-head"><${Icon} name="note" size=${18} /><span data-fit="0.8">${titleOf(w, list)}</span></span>
      <span class="nt-body">${list.note}</span>
    <//>`;
}

function AppleSheet({ id }) {
  const note = state.value.notes?.apple?.[id];
  return html`
    <div class="sheet-body nt-sheet">
      <h2 class="sheet-title">${note?.name || t("notes.note")}</h2>
      <div class="nt-read">${note?.text}</div>
    </div>`;
}

function AppleNote({ w }) {
  const note = state.value.notes?.apple?.[w.apple];
  if (!note?.text) {
    const hint = !w.apple ? "notes.apple_pick" : note?.hidden ? "notes.apple_hidden" : note?.gone ? "notes.apple_gone" : note ? "notes.apple_empty" : "notes.apple_waiting";
    return html`<${Empty} icon="note" title=${note?.name || t("notes.apple_note")} hint=${t(hint)} />`;
  }
  return html`
    <${Key} class="nt-note" label=${t("notes.read_the_note", { name: note.name })} onPress=${() => openSheet(AppleSheet, { id: w.apple })}>
      <span class="nt-head"><${Icon} name="note" size=${18} /><span data-fit="0.8">${note.name}</span></span>
      <span class="nt-body">${note.text}</span>
    <//>`;
}

function Checklist({ w, list }) {
  const key = keyOf(w.list);
  const items = list?.items ?? [];
  const done = items.some((i) => i.done);
  const adder = html`
    <${Key} class="nt-add" label=${t("notes.add_an_item")} onPress=${() => !editing.value && openSheet(AddSheet, { w })}>
      <${Icon} name="plus" size=${22} />
    <//>`;
  if (!items.length) {
    return html`<div class="nt nt-empty"><${Empty} icon="list" title=${w.list || t("notes.empty_list")} hint=${t("notes.add_hint")} />${adder}</div>`;
  }
  const toggle = (i, at) => {
    if (editing.value) return;
    guess(["notes", "lists", key, "items", at, "done"], !i.done, run(w, "notes.toggle", { list: w.list ?? "", item: i.id }));
  };
  return html`
    <div class="nt">
      <span class="nt-head">
        <${Icon} name="list" size=${18} /><span data-fit="0.8">${titleOf(w, list)}</span>
        ${list.left > 0 && html`<b class="nt-left">${list.left}</b>`}
        ${
          done &&
          html`
          <${Key} class="nt-clear" label=${t("notes.clear_done_items")} onPress=${() => !editing.value && run(w, "notes.clear_done", { list: w.list ?? "" })}>
            <${Icon} name="trash" size=${18} />
          <//>`
        }
      </span>
      <ul class="nt-list" data-noswipe>
        ${items.map(
          (i, at) => html`
          <li key=${i.id}>
            <${Key} class=${`nt-item${i.done ? " nt-done" : ""}`} label=${t(i.done ? "notes.item_done" : "notes.item_open", { text: i.text })} onPress=${() => toggle(i, at)}>
              <span class="nt-tick">${i.done && html`<${Icon} name="check" size=${16} />`}</span>
              <span class="nt-text">${i.text}</span>
            <//>
          </li>`
        )}
      </ul>
      ${adder}
    </div>`;
}

function Notes({ w }) {
  const s = state.value.notes;
  if (!s) return html`<${Empty} icon="note" title=${t("notes.notes")} hint=${t("notes.turn_it_on")} />`;
  if (w.show === "apple") return html`<${AppleNote} w=${w} />`;
  const list = s.lists?.[keyOf(w.list)];
  return w.show === "note" ? html`<${Note} w=${w} list=${list} />` : html`<${Checklist} w=${w} list=${list} />`;
}

registerWidget("notes.list", Notes);
