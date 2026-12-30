---
title: Your own widget
description: Draw a widget in JavaScript, style it and serve images.
order: 50
---

# Your own widget

`widget.js` is an ES module, loaded as it is, without a build step. Everything it needs comes from `window.DashHub`:

```js
const { html, state, registerWidget, run, Key, t } = window.DashHub;

function Big({ w }) {
	const total = state.value.counter?.total ?? 0;
	return html`<${Key} class="counter-big" label=${t("counter.add_one")} onPress=${() => run(w, "counter.add", { step: 1 })}> ${total} <//>`;
}

registerWidget("counter.big", Big);
```

Declare it in `plugin.py` so the editor offers it:

```python
widgets = [dict(type="counter.big", may=["counter.add"], label="counter.big_counter", icon="plus", w=2, h=2, fields=[
    field("color", "counter.color", kind="bgcolor"),
])]
```

- The widget type starts with the plugin id, and matches in both files.
- `w` and `h` count half buttons: `w=2, h=2` is one button.
- The widget's fields appear in the editor when it's selected. Their values arrive in the component as `w.<key>`.
- `html` is [htm](https://github.com/developit/htm) bound to Preact. `hooks` gives `useState`, `useEffect` and the other Preact hooks.
- Reading `state.value` inside the component is enough for it to redraw when the state changes.
- `run(w, action, params)` runs an action. List the actions a widget calls in its declaration, `may=["counter.add"]`: the server refuses the others.
- `Key` is the core touch key, with the press animation, long press (`onHold`) and double tap (`onDouble`). Use it for anything the user taps.
- `openSheet(Component, props)` opens a full-screen view over the pages, like the music player or the weather forecast. The component gets its props and a `close` function. Pass the id of your widget as a third argument if the view has to leave when the page changes or the widget is hidden. The `sheet-body` and `sheet-title` classes give the shared layout.
- `Empty` is the placeholder for a widget that has nothing to show yet.

The [reference](../reference/widget-api.md#the-widget-api) lists the whole API.

## Style

`widget.css` is loaded with the page. Every plugin's styles share that page, so prefix your classes with the plugin id.

Build on the theme variables, so the widget follows the user's accent color: `--tile`, `--raise`, `--line`, `--text`, `--text-2`, `--accent`, `--accent-hi`, `--on-accent`, `--ease`. Each tile is a CSS container, so `@container (max-width: 200px) { … }` adapts the widget to its size.

## Images

Files at the root of the plugin folder with the extensions `.js`, `.css`, `.svg`, `.png` or `.webp` are served at `/ext/<id>/<file>`, for example `/ext/counter/logo.svg`.
