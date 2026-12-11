import { useState } from "preact/hooks";
import { t } from "../core/i18n";
import { Icon } from "../core/icons";
import { actionLabels, editorPlugins } from "./catalog";
import { fuzzy } from "./search";
import { grab } from "./drag";

export type Pick = { kind: "action" | "trigger"; id: string };
export type PaletteItem = { id: string; label: string; icon: string; kind: Pick["kind"] };
type Group = { name: string; icon: string; items: PaletteItem[] };

export function Palette({ triggers, onPick, autofocus }: { triggers?: PaletteItem[]; onPick: (pick: Pick) => void; autofocus?: boolean }) {
  const [query, setQuery] = useState("");
  const groups: Group[] = [
    ...(triggers?.length ? [{ name: t("automate.palette_triggers"), icon: "bolt", items: triggers }] : []),
    ...editorPlugins.value.map((p) => ({
      name: p.name, icon: p.icon,
      items: p.actions.filter((a) => !a.hidden).map((a): PaletteItem => ({
        id: a.id, label: actionLabels.value.get(a.id) ?? a.label, icon: a.icon ?? p.icon, kind: "action",
      })),
    })).filter((g) => g.items.length),
  ];
  const q = query.trim();
  const found = q
    ? groups.map((g) => ({
      ...g,
      items: g.items.map((item) => ({ item, score: fuzzy(q, `${item.label} ${g.name}`) })).filter((x) => x.score).sort((a, b) => b.score - a.score).map((x) => x.item),
    })).filter((g) => g.items.length)
    : groups;
  const rows = (g: Group) => (
    <ul role="list">
      {g.items.map((item) => (
        <li key={`${item.kind}-${item.id}`}>
          <button type="button" class="pal-item" title={t("automate.palette_hint")}
            onPointerDown={(e) => grab(e, item.kind === "trigger" ? { kind: "trigger", id: item.id } : { kind: "new", id: item.id }, e.currentTarget)}
            onClick={() => onPick({ kind: item.kind, id: item.id })}>
            <Icon name={item.icon} size={16} /><span>{item.label}</span>
          </button>
        </li>
      ))}
    </ul>
  );
  return (
    <div class="palette">
      <input class="search" type="search" autofocus={autofocus} value={query} placeholder={t("editor.search_an_action")} aria-label={t("editor.search_an_action")}
        onInput={(e) => setQuery(e.currentTarget.value)}
        onKeyDown={(e) => {
          const first = found[0]?.items[0];
          if (e.key === "Enter" && q && first) onPick({ kind: first.kind, id: first.id });
        }} />
      <div class="palette-list">
        {!found.length && <p class="pick-empty" role="status">{t("editor.no_action_found")}</p>}
        {found.map((g, n) => q ? (
          <section key={g.name}>
            <h4 class="pal-head">{g.name}</h4>
            {rows(g)}
          </section>
        ) : (
          <details key={g.name} class="pal-group" open={n === 0}>
            <summary>
              <Icon name={g.icon} size={18} /><span>{g.name}</span>
              <span class="pal-count">{g.items.length}</span>
              <span class="pal-chev"><Icon name="chevron-right" size={14} /></span>
            </summary>
            {rows(g)}
          </details>
        ))}
      </div>
    </div>
  );
}
