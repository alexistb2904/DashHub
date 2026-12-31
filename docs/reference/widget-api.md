---
title: Widget declarations and API
description: Declare a widget in Python and draw it with window.DashHub in JavaScript.
order: 70
---

# Widget declarations and API

## Widget declarations

```python
widgets = [dict(type="counter.big", may=["counter.add"], label="counter.big_counter", icon="plus", w=2, h=2, fields=[...])]
```

| Key | Meaning |
| --- | --- |
| `type` | Starts with the plugin id. Must match `registerWidget()` in `widget.js`. |
| `label` | Name in the library. A translation key. |
| `icon` | Icon in the library. |
| `w`, `h` | Default size, in half buttons. `w=2, h=2` is one button. |
| `fields` | Settings of the widget, shown when it's selected. Values arrive as `w.<key>`. |
| `may` | The actions `run()` may call from this widget, as full ids. The server refuses any other. Without `may`, the widget can call every action of its plugin. Declare it. |
| `needs` | Keys of plugin settings this widget can't work without, for example `["token"]`. When one is empty, adding the widget opens a short setup window with those settings. They also show in the widget's settings, at the top while one is empty. |
| `note` | What the widget only works with, said when it is added. A translation key. |
| `keywords` | More words that find the widget in the searches. |
| `section` | Heading the widget is listed under, inside the plugin's category. A plain name or a translation key. New after 0.4.8. |
| `lyrics` | `True` for a widget that shows lyrics: its settings then offer the timing of the lyrics. |
| `offline` | `True` for a widget that still works while the PC can't be reached: it is then shown on the page chosen for that case. New after 0.5.0. |

A plugin that reads what its widgets ask for (a repository, a calendar, a board) iterates them with `self.deck_widgets("repo")`, which yields the widget dicts of that type placed on any page.

## The widget API

`widget.js` is an ES module, served at `/ext/<id>/widget.js` and loaded with the page. `widget.css` is loaded alongside it. A screen skips both while no page, automation or sequence uses the extension, and loads them at the first use. From the store, this only concerns an extension with [`on_demand`](plugin-class.md).

```js
const { html, hooks, state, registerWidget, run, Key, t } = window.DashHub;
```

| Name | Meaning |
| --- | --- |
| `registerWidget(type, Component)` | Registers a widget. The component gets `{ w }`, the widget as saved: `id`, `type`, `x`, `y`, `w`, `h` and its field values. |
| `registerFace(id, Component)` | Registers what fills the screen as a screensaver, or while the PC can't be reached. Only the Pet extension has a choice in the settings for now. The component gets `mode` (`"idle"` or `"lost"`), `awake`, `weather`, `top` (pixels taken by the buttons) and `edge`. New after 0.5.0: check it before using it. As a screensaver it also gets, since 0.5.8, `time` (whether to show the time) and `cards` (the song and the last notification, when they are turned on: an entry is `null` while it has nothing to show). |
| `html` | [htm](https://github.com/developit/htm) bound to Preact: `` html`<div class="x">${value}</div>` ``. |
| `h` | Preact's `h`, for those who prefer it to `html`. |
| `hooks` | `preact/hooks`: `useState`, `useEffect`, `useRef`, `useMemo`… |
| `state` | Signal of the whole live state. Read `state.value` in a component to redraw it on change. |
| `live` | The same readings, read the same way (`live.value`, `live.peek()`), but a component is redrawn only when a key it read while drawing changes, and about every 20 seconds for labels such as "5 min ago". New in 0.4.8: take it with `const { live: state = window.DashHub.state } = window.DashHub;`, which keeps `state` in an older version. |
| `deck` | Signal of the deck: pages, widgets, theme. |
| `editing` | Signal, `true` while the page is shown in the editor. Skip side effects then. |
| `ambient` | Signal of the color that tints the whole Hub (the media plugin sets it from the cover art), or `null`. A widget may set it. |
| `effect(fn)` | Runs `fn` now and again whenever a signal it reads changes, outside any component. Returns a function that stops it. |
| `run(w, action, params)` | Runs one of the actions listed in the widget's `may`. Errors show on the screen. |
| `t(key, values)` | Translates a key. Call it inside the component. |
| `colorOf(w, name, index)` | The color of one series or slice, from the `palette` and `colors` fields of the widget, or `undefined` to keep yours. New after 0.5.8: check it before using it. |
| `curve(points, shape)` | The end of an SVG path through `points` (`[[x, y], …]`, after an `M`). `shape` is `"straight"`, `"smooth"` or `"steps"`. New after 0.5.8. |
| `locale()` | Locale code for `Intl` and `toLocale…String`, such as `"en-US"`. |
| `now()` | Current time in seconds, corrected to the PC's clock. |
| `openSheet(Component, props, owner)` | Opens a full-screen sheet over the pages. The component gets `props` and `close`. With the id of your widget as `owner`, the sheet closes when an automation or a profile changes the page, or when the widget is hidden. Without it, the sheet stays, and the automatic change of profile waits until it closes. |
| `closeSheet()` | Closes it. |
| `registerOpener(pluginId, fn)` | What a tap on one of this plugin's notifications does. `fn` gets the `open` value given to `self.notify`, for example to call `openSheet`. |
| `openNotification(n)` | Does what a tap on a notification of the `notifications` state does: it shows its page, runs its actions and calls its opener. Returns `false` when it has none of them. |
| `guess(path, value, done)` | Shows `value` at once at a path of the live state, given as a list (`["counter", "on"]`), until the PC sends the real one. `done` is the promise of `run()`: when the action fails, the guess is dropped. |
| `hearSound(fn)` | Calls `fn` about ten times a second with the measures of the sound the computer plays, until the function it returns is called. New after 0.5.0: check it before using it. |
| `hearSpectrum(fn, sources)` | Calls `fn(source, bands)` about thirty times a second while there is sound, until the function it returns is called. `bands` is 48 heights from the bass to the treble, in half decibels over silence, or one name of a system when this computer cannot be heard. `sources` is a list among `all` (the default), `output:default`, `input:default`, `output:<id>`, `input:<id>` and `app:<name>`. A screen that cannot edit only hears `all` and the sources named by a visualizer of the layout. New after 0.5.7: check it before using it. |
| `widgetFor(type)` | The component registered for a widget type, or `undefined` when its extension is off. |
| `plugins` | Signal of the list of extensions, with their `id`, `name` and `enabled`. |
| `access` | Signal of what this screen may do: `"admin"` (the PC itself), `"control"` or `"view"`. |
| `online` | Signal, `true` while the screen is connected to DashHub. |
| `keyboard({ value, label, multiline })` | Opens the on-screen keyboard over everything, in the layout chosen in DashHub's general settings. Returns a promise with the text, or `null` if the person closed it without validating. |
| `numpad({ value, label, unit, min, max, decimals })` | Opens a large number pad over everything, for a target such as an altitude or a temperature. The first key replaces the shown value. **OK** stays off while the number is outside `min` and `max`. `decimals` (0 by default) allows a decimal point, and a negative `min` adds a ± key when there are no decimals. Returns a promise with the number, or `null` if the person closed it. New in 0.2.9: check `window.DashHub.numpad` before using it. |
| `sound(name)` | Plays a built-in sound on this screen, such as the value of a `sound` field. Does nothing for an empty name or `none`. New in 0.3.0: check `window.DashHub.sound` before using it. |
| `useCoverGrid(count, { ratio, min, ideal, scroll, cover })` | Hook that sizes a CSS grid of covers to its widget. Returns `[ref, style]` to put on the grid element (`display: grid`, with a `gap`). When all `count` items fit at `min` px wide or more, they fill the space, centred. Otherwise the grid scrolls: `scroll` `"vertical"` (default) fills the width with columns, `"horizontal"` fills the height with rows. `ratio` is a cover's height over its width (1 by default), `ideal` the width aimed for when scrolling (130), `cover` a selector for the cover inside each item, so that the text under it is counted. Sizes follow the text size setting. Check `window.DashHub.useCoverGrid` before using it. |
| `lookup(state, path, params)` | Reads a state path after replacing each `{key}` with `params[key]` (`{key\|lower}` lowercases it). Pass the widget as `params`. |
| `resolve(state, path)` | Reads a state path. |
| `render(text, state)` | Replaces each `{path}` in a text with its value. |
| `test(state, path, op, value)` | Evaluates one condition, with the operators described in [Conditions](deck-format.md#conditions). |

### Components

| Component | Props |
| --- | --- |
| `Key` | The core touch key. `label` (accessible name, required), `onPress`, `onHold`, `onDouble`, `holdMs` (600 by default, from 200 to 5000), `active`, `background`, `class`, children. |
| `Icon` | `name`, `size`. |
| `Bar` | A labelled meter: `label`, `text`, `short` (shorter text for narrow tiles), `ratio` (0 to 1), `alert` (ratio that turns it red, 0.85 by default). |
| `Meters` | Levels in percent that arrange themselves to fill the tile: `items` (`{key, name, icon, level, high, off, note, color}`, plus `battery` and `charging` to draw a battery, and `kind` for the drawing of the device beside it: mouse, keyboard, gamepad, headphones, earbuds, smartphone, tablet, watch, speaker, pen or computer), `large` for bigger figures, `lowestFirst` to keep the lowest ones when they do not all fit. |
| `Markdown` | Draws a Markdown text: `text`, and `links` to make its links open. |
| `Empty` | Placeholder for a widget with nothing to show: `icon`, `title`, `hint`. |
| `Approval` | The core approval card used by the AI agents plugin. |
| `TextField` | A text field that opens the on-screen keyboard on screens with no keyboard, such as the Nest Hub, and works as a normal field elsewhere. `value`, `onInput(text)` (gets the text, not an event), `label`, `placeholder`, `multiline`, `rows`, `disabled`, `class`, `id`. |
| `Feed` | A list of timed entries, newest first: `items` (the `<id>_feed` state) and `empty` (`{icon, title, hint}` shown when there is none). |

### Style

| Variable | Use |
| --- | --- |
| `--tile` | Tile background |
| `--raise` | Raised surface inside a tile |
| `--line` | Borders and dividers |
| `--text`, `--text-2` | Main and secondary text |
| `--accent`, `--accent-hi` | Accent color and its brighter form |
| `--on-accent` | Text on the accent color |
| `--ease` | Standard easing curve |

Each tile is a CSS container: `@container (max-width: 200px) { … }` adapts a widget to its size. The sheet layout uses the classes `sheet-body`, `sheet-title` and `sheet-sub`.

### Text that fits

Text must adapt to the tile instead of being cut with an ellipsis. Put `data-fit` on any one-line value, number or short title that must never be cut: its font shrinks until the text fits, down to 45% of the stylesheet size. `data-fit="0.8"` sets a higher floor, for labels. The element needs `white-space: nowrap; overflow: hidden; min-width: 0` and a width that comes from its parent (a block, or a flex item with `min-width: 0`, never `flex: none`). Labels, buttons and captions wrap instead: `white-space: normal; overflow-wrap: break-word; text-wrap: balance`, with a 2-line `-webkit-line-clamp` only where the height is fixed. Keep `text-overflow: ellipsis` for unbounded user text in fixed rows, like usernames or file names.
