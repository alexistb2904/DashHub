// Loaded as a plain ES module, without a build step. Everything comes from window.DashHub.
// See docs/reference/widget-api.md for the full list.
const { html, state, registerWidget, run, Key, Empty, t } = window.DashHub;

// `w` is the widget as saved in the deck: its id, size, and the values of its fields.
function Counter({ w }) {
  // Reading state.value inside the component redraws it whenever the state changes.
  const s = state.value.template;
  if (!s) return html`<${Empty} icon="puzzle" title=${t("template.not_running")} hint=${t("template.turn_it_on_in_extensions")} />`;

  // Call t() inside the component, never at load time: the language arrives after this file runs.
  // Key is the core touch key: tap, long press (onHold) and double tap (onDouble).
  // run() can only call the actions listed in the widget's may=[...] in plugin.py, here template.add and template.reset.
  return html`
    <${Key}
      class="template-counter${w.big === false ? "" : " big"}"
      label=${t("template.counter_value", { count: s.count })}
      active=${s.on}
      onPress=${() => run(w, "template.add")}
      onHold=${() => run(w, "template.reset")}
    >
      <span class="template-count">${s.count}</span>
      <span class="template-caption">${s.label || t("template.counter")}</span>
    <//>`;
}

// The type must start with the plugin id and match the type declared in plugin.py.
registerWidget("template.counter", Counter);
