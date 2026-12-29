---
title: "Built-in (core) widget: reference for AI agents"
description: Everything an AI agent needs to add a widget to the DashHub interface.
order: 30
---

# Built-in (core) widget: reference for AI agents

Covers adding a widget type that ships inside the web app (`apps/ui/src/widgets/`, no dot in its type, e.g. `gauge`).
Use `docs/ai/extension.md` instead when the widget needs a Python backend, its own state or actions (type `<plugin>.<name>`).
Use `docs/ai/custom-html-widget.md` when a user only wants a one-off tile (type `html`, no code change).

## Touch list

| File                                                                                             | Add                                                                                                                                                           |
| ------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `apps/ui/src/widgets/<Name>.tsx` (or append to `core.tsx`, `charts.tsx`, `pc.tsx`)                   | component + `registerWidget("<type>", Comp)` at file end                                                                                                      |
| `apps/ui/src/entries/hub.tsx` and `apps/ui/src/entries/edit.tsx`                                                         | `import "../widgets/<Name>"` (MUST: both, only for a new file)                                                                                                 |
| `apps/ui/src/core/registry.ts` `CORE_WIDGETS`                                                        | `WidgetMeta` entry: `type, label, icon, w, h, fields, keywords?` (order = Library order)                                                                      |
| `apps/ui/src/i18n/<lang>/hub.json`, all 16 langs (`de en es fr id it ja ko nb nl pl pt ru tr uk zh`) | every new key (`hub.*` in `hub.json`, `editor.*` in `editor.json`)                                                                                            |
| `apps/ui/src/styles/deck/<name>.css` + its `@import` in `apps/ui/src/styles/deck.css`                | widget classes. The import goes before `navigation-styles.css`: the order is the cascade                                                                                                                                                |
| `apps/server/dashhub/dashboard/widget_code.py` `CORE`                                                           | the type, else pasting or importing widget code refuses it (`core.widget_code_unknown_type`)                                                                  |
| `apps/server/dashhub/ai/deck_tools.py` `CORE`                                                                   | `"<type>": (w, h, "field list with value sets")` so AI agents over MCP can build it                                                                           |
| `HUB_CREATOR.md` section 5 table                                                                 | row: type, default size, main fields                                                                                                                          |
| `apps/server/dashhub/stream_deck/keyart.py` `SUPPORT` (+ `VIEWS`)                                                   | optional: Stream Deck drawing. Absent means `static` card                                                                                                     |
| `apps/ui/src/editor/profiles/Catalogue.tsx` `WIDGET_ICONS`                                                      | optional: preview icon override (falls back to meta `icon`)                                                                                                   |
| `apps/server/dashhub/dashboard/catalogue.py`                                                                    | optional: `tile("<type>", x, y, w, h, **fields)` in starter templates                                                                                         |
| `apps/ui/scripts/icons.mjs` `NAMES`                                                                  | only if the icon is new: `name: "<remixicon-file>-line"`, then `node apps/ui/scripts/icons.mjs` regenerates `apps/ui/src/core/remix.ts` (NEVER edit remix.ts by hand) |

No server validation of core types or their fields on deck save (`apps/server/dashhub/dashboard/deck.py` only migrates). The deck stores whatever the editor writes.

## Component contract

```ts
type WidgetProps = { w: Widget; data?: Record<string, unknown> }; // core/registry.ts
type Widget = { id; type; x; y; w; h; machine?; [field: string]: any }; // core/store.ts
```

- `w`: the saved tile. Settings are top-level keys (`w.path`, `w.design`). Old tiles may lack new keys: MUST read with a fallback (`w.max ?? 100`, `Number(w.max) || 100`). `newWidget()` (`apps/ui/src/editor/model/model.ts`) only fills `default`s at creation.
- `data`: readings of another PC when the tile is pinned to one. MUST read live values as `data ?? state.value`, never `state.value` alone.
- `state` (signal, `core/store`): flat map of published paths (`system.cpu`, `media.title`, `vars.<name>`). Reading `.value` in render subscribes. In timers use `state.peek()`.
- Helpers (`core/logic`): `resolve(obj, path)` value at a path, `render(template, obj)` fills `{path}` placeholders, `test`/`testAll` conditions.
- Strings: `t(key, values?)` from `core/i18n`. `locale()` for `Intl` and `toLocaleString`.
- `Icon` (`core/icons`): `<Icon name={w.icon} size={18} />`, unknown names fall back to `grid`.
- `useShown(ref)` (`widgets/Gallery`): false when off-page, tab hidden or screen asleep. MUST gate intervals, animations and fetches with it.
- `editing` signal (`core/store`): true in the editor preview. No side effects (sounds, sends) while editing.
- Server actions: `send("/api/do/" + w.id, { do, ...params })` (store) only if a builtin plugin handles it (see `apps/server/dashhub/builtin/timers.py`).
- Reusable UI in `core.tsx`: `Key` (pressable tile), `Bar`, `Empty`, `Feed`. Chart helpers in `charts.tsx`, metrics in `measures.ts`.
- Errors: `registerWidget` wraps in an error boundary (shows `.missing`). Do not add your own try around render.
- Tile (`apps/ui/src/hub/Deck.tsx`) renders `<div class="tile" data-type={w.type} data-id={w.id}><Comp w data/></div>`. Tile applies background, colours, opacity, corners, text scale. The component fills it.

## Settings schema (`Field`, `core/store.ts`)

Helpers in registry.ts: `text(key, label, extra)`, `bool(key, label, default)`, `choice(key, label, [[value, labelKey]], default)`, `variant(...)` (visual style picker). Shared consts: `LIST`, `LABEL_KEY`, `VALUE_KEY`, `FORMAT`, `UNIT`.

- `label`, `help`, choice labels are i18n keys (translated by `translateField`). NEVER literal text.
- Props: `default`, `help`, `when` (`"key"` truthy, `"key=a|b"`), `custom` (select accepts a typed value), `min max step plus percent` (range), `url` (remote), `multi`, `choicesFrom(state, current)`, `placeholder`.
- Kinds (`apps/ui/src/editor/fields/Fields.tsx`): `text textarea code number datetime secret select variant modes bool range multi remote path condition icon image images videos folder folders sound app process keys list paths entries page api actions rules labels control bgcolor inkcolor`.
- MUST: a value from a known set (zones, devices, speakers, apps) is `select` with `custom: true`, or `remote` with `url` returning `[{value, label, icon?, group?}]` (e.g. `/api/admin/speakers`). NEVER a bare `text`.
- A state path is kind `path` (has the variable picker). Text keys named `text title body value` get the `{var}` button automatically.
- Do NOT redeclare shared fields: the editor appends `TEXT_SIZE`, `TEXT_FIT`, `BACKGROUND`, `TILE_STYLE`, `INK`, `BACKGROUND_PHOTO`, `SHOW_WHEN` (`apps/ui/src/editor/Editor.tsx`).

## Sizing

- Grid unit = half a cell. `w`, `h` in units, a key is 2x2. Pick defaults from similar widgets (stat 4x2, charts 6x4 to 8x4).
- The tile is a size container (`container-type: size`): size text with `cqh`/`cqw` + `clamp()`, hide extras with `@container (max-width: 120px)`.
- MUST multiply font sizes by `var(--ts, 1)` (text size setting). Add `data-fit` on a single-line value to auto-shrink (`core/fit.ts`, the tile's `textFit` turns it off).

## Styling and theme

- Plain CSS in a sheet of its own, `apps/ui/src/styles/deck/<name>.css`, class prefix per widget (`.graph`, `.graph-now`). Reuse `.value-head` for a title row, `.bars`/`.bar` for bars.
- Theme vars only, NEVER hard-coded colours: `--text`, `--text-2` (muted), `--accent`, `--accent-hi`, `--on-accent`, `--ground`, `--tile`, `--raise`, `--line`, `--icon`, `--r` (radius), `--ease`.
- Respect `prefers-reduced-motion`. Charts as inline SVG with `role="img"` and an `aria-label` via `t()`.

## i18n

- Web keys live in `apps/ui/src/i18n/<lang>/<ns>.json`, key prefix = file name (`hub.foo` in `hub.json`). en and fr are bundled, others lazy.
- `apps/server/tests/i18n/test_i18n.py` fails on: a key missing in any of the 16 langs, a key not in English, `t("a.b")` with an unknown key, literal text inside `t()`. Write real translations, not English copies.

## Minimal complete example (`meter`)

```tsx
// apps/ui/src/widgets/Meter.tsx
import { useRef } from "preact/hooks";
import { t } from "../core/i18n";
import { resolve } from "../core/logic";
import { registerWidget, type WidgetProps } from "../core/registry";
import { state } from "../core/store";

function Meter({ w, data }: WidgetProps) {
	const v = Number(resolve(data ?? state.value, w.path ?? "")) || 0;
	const max = Number(w.max) || 100;
	return (
		<div class="meter" role="meter" aria-valuenow={v} aria-valuemax={max} aria-label={w.label || t("hub.meter")}>
			<span class="value-head">
				<span>{w.label || w.path}</span>
			</span>
			<span class="meter-fill" style={{ width: `${Math.min(1, v / max) * 100}%` }} />
		</div>
	);
}

registerWidget("meter", Meter);
```

```ts
// registry.ts CORE_WIDGETS
{ type: "meter", label: "hub.meter", icon: "speed", w: 4, h: 2, keywords: ["hub.meter_keywords"],
  fields: [text("label", "hub.title"), { key: "path", label: "hub.variable", kind: "path", default: "system.cpu" },
    { key: "max", label: "hub.maximum_value", kind: "number", default: 100 }] },
```

```css
.meter {
	position: absolute;
	inset: 0;
	display: flex;
	flex-direction: column;
	justify-content: center;
	gap: 8px;
	padding: 0 18px;
}
.meter-fill {
	height: calc(10px * var(--ts, 1));
	border-radius: var(--r);
	background: var(--accent);
}
```

Plus: imports in `entries/hub.tsx` and `entries/edit.tsx`, the CSS in a sheet of its own, `hub.meter` + `hub.meter_keywords` in 16 `hub.json`, `"meter"` in `widget_code.py` `CORE`, `deck_tools.py` `CORE`, `HUB_CREATOR.md` row.

## Tests and checks

- `pnpm --dir apps/ui check` (tsc).
- `apps/server/.venv` python: `apps/server/tests/i18n/test_i18n.py`, `apps/server/tests/dashboard/test_catalogue.py` (template tiles must be core or extension types, core list = `registerWidget("...")` calls), `apps/server/tests/dashboard/test_widget_code.py`. Full: `python tools/checks/test_all.py`.
- `apps/ui/tests/browser/test_ui.py` (Chromium + WebKit): hovers every Library item, asserts a preview and zero `.missing`. A widget that throws in the editor fails it. If you change editor DOM, labels or flows, MUST update its selectors in the same commit. In WebKit a click does not focus: assert focus only after a key press.
- New pure logic (a parser, a plan like `ringPlan.ts`): export it and add a small assert test.

## Rules

- NEVER comments or docstrings, except section delimiters or a why the code cannot show.
- NEVER a semicolon or em dash in comments or user-facing strings.
- No new dependency. Reuse helpers above.
- Not a breaking plugin API change unless you alter `window.DashHub` (registry.ts end): then log it in `docs/plugin-api-breaks.json`.

## Final checklist

- [ ] `registerWidget` called, file imported by hub and edit entries
- [ ] `CORE_WIDGETS` entry, label/help/choices are keys, sizes set
- [ ] reads `data ?? state.value`, fallbacks for missing fields, timers gated by `useShown`
- [ ] theme vars, `--ts`, container units, accessible labels
- [ ] keys in all 16 langs, `test_i18n.py` passes
- [ ] `widget_code.py` CORE, `deck_tools.py` CORE, `HUB_CREATOR.md`, optional keyart/catalogue
- [ ] `pnpm --dir apps/ui check`, server tests above, `apps/ui/tests/browser/test_ui.py` green
