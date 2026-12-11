import { computed } from "@preact/signals";
import { plugins } from "../core/store";

export const computerBrightness = computed(() =>
  plugins.value.find((p) => p.id === "brightness" && p.enabled && p.category === "windows"),
);

// Keep the runtime IDs while presenting the display controls with the other computer controls.
export const editorPlugins = computed(() => {
  const brightness = computerBrightness.value;
  const computer = plugins.value.find((p) => p.id === "windows");
  if (!brightness || !computer) return plugins.value;
  return plugins.value.filter((p) => p !== brightness).map((p) => p === computer ? {
    ...p,
    actions: [...p.actions, ...brightness.actions],
    controls: [...p.controls, ...brightness.controls],
    adds: {
      ...p.adds,
      presets: p.adds.presets + brightness.adds.presets,
      actions: p.adds.actions + brightness.adds.actions,
      controls: p.adds.controls + brightness.adds.controls,
    },
  } : p);
});

export function qualifyLabels<T extends { label: string }>(items: T[], qualifier: (item: T) => string): T[] {
  const counts = new Map<string, number>();
  const keyOf = (item: T) => item.label.trim().toLowerCase();
  for (const item of items) {
    const key = keyOf(item);
    counts.set(key, (counts.get(key) ?? 0) + 1);
  }
  return items.map((item) => (counts.get(keyOf(item)) ?? 0) > 1
    ? { ...item, label: `${item.label} · ${qualifier(item)}` }
    : item);
}

export const actionLabels = computed(() => {
  const actions = editorPlugins.value.flatMap((p) => p.actions.filter((a) => !a.hidden)
    .map((a) => ({ id: a.id, label: a.label, extension: p.name })));
  return new Map(qualifyLabels(actions, (a) => a.extension).map((a) => [a.id, a.label]));
});
