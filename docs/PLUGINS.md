# Writing a plugin

A plugin adds things to DashHub: state that screens can show, actions that buttons can run, sliders, and widgets of its own. Every integration in DashHub (Discord, media, weather, AI agents…) is a plugin, and yours works the same way. The editor calls them **extensions**.

A plugin is a folder with a Python file. DashHub finds it at startup; there is nothing to register anywhere else.

```
my_plugin/
  plugin.py          required: the logic
  locales/en.json    the text, in English (required)
  locales/fr.json    the same keys in French (optional)
  widget.js          optional: your own widgets
  widget.css         optional: their style
```

Many plugins only need `plugin.py` and their locales. The core widgets (button, value, gauge, graph, slider) can already show any state a plugin publishes and run any of its actions.

This guide walks through a plugin from start to finish. [PLUGIN_API.md](PLUGIN_API.md) has the complete reference.

## Start from the template

[`plugins/_template/`](../plugins/_template/) is a working plugin that uses every feature: settings, polling, actions, a lit on/off button, a slider, ready-made buttons, an HTTP route, a custom widget and two languages. Copy it and rename it:

```sh
cp -r plugins/_template plugins/my_plugin
```

Then replace `template` with your plugin id everywhere: the `id` in `plugin.py`, the widget type, the action paths, the keys in `locales/*.json`, and the class names in `widget.js` and `widget.css`. Keep the folder name, the id and the key prefix identical.

DashHub skips folders whose name starts with `_` or `.`, which is why the template itself never appears in the app.

## Where plugins live

DashHub loads plugins from two places:

| Folder                           | Used for                                                     |
| -------------------------------- | ------------------------------------------------------------ |
| `plugins/` in the repository     | built-in plugins, and your own while you develop from source |
| `extensions/` in the data folder | plugins added to an installed DashHub, without rebuilding it |

The data folder is `%APPDATA%\com.dashhub.desktop` on Windows, `~/.local/share/com.dashhub.desktop` on Linux and `~/Library/Application Support/com.dashhub.desktop` on macOS. When you run the server from source, it is `data/` at the root of the repository, unless `DASHHUB_DATA` points elsewhere.

If both places hold a folder with the same name, the one in `plugins/` wins. Restart DashHub (tray icon → Restart the server) after you add or change a plugin's Python code. Changes to `widget.js` and `widget.css` only need a page reload.

## A first plugin

```python
from dashhub.api import Plugin, action, field


class Counter(Plugin):
    id = "counter"
    name = "counter.name"
    icon = "plus"
    description = "counter.description"

    async def start(self):
        self.total = 0
        self.publish({"total": self.total})

    @action("add", "counter.add_to_the_counter", fields=[
        field("step", "counter.step", kind="number", default=1),
    ])
    def add(self, step=1):
        self.total += int(step)
        self.publish({"total": self.total})
```

```json
// locales/en.json
{
	"counter.name": "Counter",
	"counter.description": "A counter that a button adds to.",
	"counter.add_to_the_counter": "Add to the counter",
	"counter.step": "Step"
}
```

After a restart:

- **Counter** appears in **Editor → Extensions**, where it can be turned on and off.
- **Add to the counter** appears in the list of actions a button can run, with a **Step** field.
- The state `counter.total` is available. A **Value** widget with the text `{counter.total}` shows it, and a button state can light up when it passes a threshold.

## The id

`id` is short, lowercase and unique. It prefixes everything the plugin exposes:

- actions and controls: `counter.add`
- state: `counter.total`
- widget types: `counter.big`
- translation keys: `counter.name`

## Lifecycle

| Method        | When it runs                                                                                                          |
| ------------- | --------------------------------------------------------------------------------------------------------------------- |
| `start()`     | When DashHub starts, or when the user turns the plugin on. Set up your state and connections here, not in `__init__`. |
| `poll()`      | Every `interval` seconds, while at least one screen is connected (always, with `always = True`).                      |
| `configure()` | After the user saves the plugin's settings. `self.config` already holds the new values.                               |
| `stop()`      | When DashHub stops, or when the user turns the plugin off. Close connections, cancel tasks.                           |
| `status()`    | When the editor lists the plugin. Return a short sentence, or `None` when all is well.                                |

These methods are `async`, except `status()`.

If `start()` raises, the plugin stays off: its actions are not registered and `poll()` never runs. The error is written to the log and shown in the editor through `status()`.

When `poll()` raises, the message goes to `self.error`. The log gets it once, and the editor shows it through the default `status()`. The next successful poll clears it.

`poll()` also runs right after a button press on any screen, and when the plugin calls `self.refresh()`. That way a screen shows the effect of a button without waiting for the next interval.

## State

State is what screens show. A plugin has one state object, published under its id:

```python
self.publish({"total": 3, "playing": True, "track": {"title": "…", "artist": "…"}})
```

Screens then read `counter.total`, `counter.playing`, `counter.track.title`. Lists are indexed with numbers: `counter.items.0.name`.

There are two ways to publish:

- `return` the state from `poll()`. Return `None` to leave it unchanged.
- call `self.publish(state)` at any time, for example from an action or a callback. Screens get it right away.

Each publish replaces the whole state of the plugin, and is only sent when something changed. A large piece that changes rarely (a chat log, a list of sessions) can go apart, so small updates don't resend it:

```python
self.publish(messages, part="chat")      # published as counter_chat
```

When the plugin stops, its state is removed from every screen.

Other plugins' state is in `self.host.state`, for example `self.host.state.get("media", {}).get("playing")`.

## Settings

Settings appear in **Editor → Extensions**, under the plugin. Their values arrive in `self.config`, a dictionary saved between runs.

```python
settings = [
    field("city", "weather.city", quick=True, help="weather.city_help"),
    field("token", "myapi.token", kind="secret"),
    field("units", "myapi.units", kind="select", choices=[["metric", "myapi.metric"], ["imperial", "myapi.imperial"]], default="metric"),
]
```

- `default` is the value until the user changes it.
- The settings of a plugin's widget also show the plugin settings that widget relies on: the `required` ones, or the keys in its `needs`. `quick=True` adds any other field there, so the user can change it without opening **Extensions**. It is the same value in both places.
- A `secret` field is never sent back to the browser. Leaving it empty in the editor keeps the stored value.

After a save, DashHub calls `configure()` and then polls again.

## Actions

An action is a step that a button, a long press, a double tap or an automation can run. The decorator turns a method into one:

```python
@action("say", "myapi.say_something", icon="chat", fields=[
    field("text", "myapi.text"),
    field("loud", "myapi.loud", kind="bool", default=False),
])
async def say(self, text="", loud=False):
    ...
```

- The fields become the form in the editor, and their values arrive as keyword arguments. Give every argument a default.
- The method can be plain or `async`. Prefer `async`, or `await asyncio.to_thread(...)` for blocking work: a slow plain method holds up every other screen.
- If the method raises, the message appears on the screen that ran it, after the action's label. Write it for someone who can't see the code: `"No device connected"`, not `"NoneType has no attribute"`.

### Buttons that light up

`active` is a state path. The button shows as on while that state is true. It can use the action's own fields in braces:

```python
@action("mute", "sonar.mute_a_channel", fields=[CHANNEL], active="sonar.{channel}.muted",
        icon="volume", icon_on="volume-off")
```

`icon_on` is the icon shown while the button is on.

### Ready-made buttons

`short` gives the action a ready-made button in the editor's library, with that label and the action's default values:

```python
@action("toggle", "media.play_or_pause", icon="play", icon_on="pause", short="media.play", active="media.playing")
```

For more control, list ready-made items in `presets`:

```python
from dashhub.api import button, preset, slider

presets = [
    button("sonar.mute_game", "gamepad", "sonar.mute", icon_on="volume-off", channel="game"),
    slider("sonar.mic", "mic", "sonar.volume", channel="chatCapture"),
    preset("myapi.cpu_load", "cpu", "gauge", w=4, h=2, path="system.cpu"),
]
```

`button` makes a button that runs an action with set values, `slider` a slider tied to a control, and `preset` any widget with its settings filled in.

### Hidden actions

`hidden=True` keeps an action out of the editor's list. The plugin's own widgets can still run it, which suits actions that only make sense from a custom widget, like dismissing one notification by id.

## Sliders

A control drives a slider. The method gets `value`, between 0 and 1:

```python
@control("volume", "discord.mic_volume", icon="mic", value="discord.input_ratio", muted="discord.mute", tap="discord.mute")
async def volume(self, value):
    await self.rpc.set_volume("input", value * 100)
```

- `value` is the state path the slider reads its position from, between 0 and 1.
- `muted` is a state path. While it's true, the slider shows as muted, with a crossed-out speaker icon.
- `tap` is the action to run when the user taps the slider's icon.
- `fields` work as for actions, and their values arrive as extra arguments.

## Your own widget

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
- `openSheet(Component, props)` opens a full-screen view over the pages, like the music player or the weather forecast. The component gets its props and a `close` function. The `sheet-body` and `sheet-title` classes give the shared layout.
- `Empty` is the placeholder for a widget that has nothing to show yet.

The [reference](PLUGIN_API.md#the-widget-api) lists the whole API.

### Style

`widget.css` is loaded with the page. Every plugin's styles share that page, so prefix your classes with the plugin id.

Build on the theme variables, so the widget follows the user's accent color: `--tile`, `--raise`, `--line`, `--text`, `--text-2`, `--accent`, `--accent-hi`, `--on-accent`, `--ease`. Each tile is a CSS container, so `@container (max-width: 200px) { … }` adapts the widget to its size.

### Stream Deck keys

On a Stream Deck page, DashHub draws each widget itself as small key pictures. A widget your plugin doesn't describe shows its icon and its name, and does nothing when pressed. To do better, add a `stream_deck` method and say how well it works:

```python
from dashhub import keyart

class Counter(Plugin):
    stream_deck_support = {"counter.big": "keys"}

    def stream_deck(self, w, wide, high):
        total = (self.host.state.get("counter") or {}).get("total", 0)
        return {"faces": [keyart.big(str(total), "Total"),
                          {"t": "icon", "icon": "plus", "do": [{"do": "counter.add", "step": 1}]}]}
```

- `wide` and `high` count keys, not half buttons. A widget on the touch strip of a Stream Deck + gets one row of keys, twice as wide.
- `stream_deck` returns `{"faces": [...]}`, one face per key, left to right and then top to bottom. A face can also give its own spot with `"at": [column, row]`. Keys without a face stay dark. Return `None` to fall back to the icon and the name.
- It runs every time the keys are drawn, about once a second. Read `self.host.state` and the widget's own settings `w`, and never wait on the network there.
- `stream_deck_support` says what the editor shows next to the widget: `"full"`, `"keys"` (each key does its own job), `"simple"` (it shows, with fewer details), or nothing (not interactive).
- A list the user can act on may be longer than its keys: return every row and add `"more": True`. The last key then turns to the next rows. On a single key, a long press does, or a double press when the key has a `slide`.
- Add `"body"` to draw a bar, a curve or bars across all the keys after the first: `{"t": "bar", "ratio": 0.4}`, `{"t": "plot", "series": [[1, 4, 2]]}`, `{"t": "bars", "values": [3, 5, 1]}`.

The faces, by `t`:

| `t` | Shows | Keys |
|---|---|---|
| `big` | A short text, as large as it fits | `text`, `top` (small text above), `icon` (small icon above), `foot` (small text below), `bar` (0 to 1, a bar at the bottom), `tone` (`up` or `down` colours the foot) |
| `words` | A longer text, on several lines | `text`, `top`, `icon` |
| `icon` | One icon | `icon`, `foot` |
| `ring` | A level as a ring | `ratio` (0 to 1), `text` or `icon` inside, `foot` |
| `cover` | A picture | `src` (from `keyart.image(url)`), `icon` until it's there, `over` (an icon over the picture), `round` (a round picture, for people), `foot`, `live` (a green edge), `badge` (a small red icon) |
| `donut` | Shares of a whole | `shares` (they add up to 1), `hole`, `text` |

Any face also takes `off` (greyed out), `alert` (red), `fill` (`"on"` for the accent colour, or a colour), `color` (a series number for its bar or ring) and `do`, the list of actions a press runs, as in a button: `[{"do": "counter.add", "step": 1}]`. For an action that is hard to undo, add `"confirm": "stop"`: the first press turns the key into a question with that icon, and a second press within four seconds runs `do`.

A key has no menu and no slider, so a face can give its other jobs to the way it is pressed:

| Key | What it does |
|---|---|
| `double` | A list of actions, run by a double press. `do` then waits a moment to be sure |
| `hold` | A list of actions, run by a long press |
| `slide` | A level to set: `{"at": 0.6, "do": {"do": "lamp.set", "lamp": "desk"}, "key": "percent", "most": 100}`. A long press turns the keys into a level (minus, plus and ready-made steps), and a dial under the item turns it. DashHub runs `do` with the level, from 0 to `most`, in `key` |

Use `hold` or `slide`, not both. On one key, fold the commands that have no key of their own into the press: a player plays on a press, skips on a double press and goes back on a long one. The player, the light and the mixer faces of the bundled extensions do so.

`keyart` also gives `say(text, keys)`, which splits a text over a number of keys, `image(url)`, which fetches a picture in the background, `span(seconds)` for a duration such as 3:07, and `fmt(number, how, unit)` for numbers.

### Images

Files at the root of the plugin folder with the extensions `.js`, `.css`, `.svg`, `.png` or `.webp` are served at `/ext/<id>/<file>`, for example `/ext/counter/logo.svg`.

## HTTP routes

A plugin can serve its own HTTP routes under `/p/<id>/<name>`. Use them for data too large or too slow for the state (cover art, a diff, a long list), and to feed `remote` fields in the editor.

```python
from aiohttp import web

def routes(self):
    return [("GET", "devices", self.devices)]

async def devices(self, req):
    return web.json_response([{"value": d.id, "label": d.name} for d in self.found])
```

The handler gets an [aiohttp](https://docs.aiohttp.org/) request and returns a response. `name` is one path segment.

A `remote` field fills a dropdown from such a route. A field name in braces in the URL is replaced by that field's current value:

```python
field("channel", "discord.channel", kind="remote", url="/p/discord/channels?guild={guild}")
```

For a list too long to send whole (every city of the world, every track of a catalog), put `{query}` in the URL. The editor then asks the route as the user types, instead of loading everything once and filtering it in the list:

```python
field("city", "weather.city", kind="remote", url="/p/weather/cities?q={query}&country={country}", debounce=300, min_chars=2)
```

- The route gets the text typed so far in `{query}` (URL encoded) and returns the matches in the same `[{"value": …, "label": …}]` shape. Other `{field}` names still work, so a search can depend on another field.
- `debounce` is the pause in milliseconds after the last key before the route is asked. `min_chars` is how many characters must be typed first. The defaults are `300` and `2`. Use `min_chars=0` to also list something before anything is typed.
- A request that is no longer needed is cancelled, and only the answer to the latest text is shown. The route should still keep an eye on its own cost, since every pause in typing is one request.
- Where a field has no `{query}`, nothing changes: the list is loaded once and the editor filters it.
- A single choice is saved as before, the value alone, plus the label next to it under `<key>_label`, so the choice keeps its name when it is not in the current results. A `multi` field already saves `{"value", "label"}` for each choice.
- `query` is reserved in a `remote` URL: do not name a field `query` if another field's URL uses it as a dependency.
- New after 0.3.6. A DashHub that does not know it asks the route with an empty `q`, so give a plugin that needs it a `dashhub` version in `dashhub.json` that includes it.

**Security.** Routes answer every screen allowed to connect, not only the PC. Screens with view-only access can only send `GET`. A route that reads private data or changes something on the PC must check where the request comes from:

```python
LOCAL = {"127.0.0.1", "::1"}

async def tokens(self, req):
    if req.remote not in LOCAL:
        raise web.HTTPForbidden()
    ...
```

`req["role"]` tells what the screen may do: `admin` (the PC itself), `control` or `view`. A route that shows private details, such as a diff or a log, can refuse view-only screens with `if req["role"] == "view": raise web.HTTPForbidden()`. For the state itself, override `redact(key, value)` (see [PLUGIN_API.md](PLUGIN_API.md)): DashHub calls it before sending a change to a view-only screen. `req["see"]` is the role the screen is treated as (a device that isn't paired is always `view`, whatever the LAN setting allows), and `req["commands"]` is `False` when the owner turned off **Show agent commands** for it or the device isn't paired. A route that returns what the plugin runs can check it, and `hide_commands(key, value)` does the same for state. Both are optional, so a plugin that doesn't use them keeps working.

## Notifications

```python
self.notify("Download finished", "movie.mkv, 2.1 GB")
self.notify("Battery low", "Controller at 5%", sticky=True)
```

This shows a banner on the screens, under the plugin's name. `sticky=True` keeps it up longer.

A tap on the banner, or on the notification in the Notifications widget, does nothing unless you say what it should do. You can combine these:

```python
self.notify("Download finished", "movie.mkv", page="downloads")
self.notify("Download finished", "movie.mkv", actions=[{"do": "downloads.open_folder"}])
self.notify("Download finished", "movie.mkv", open={"file": "movie.mkv"})
```

- `page` shows that page of the deck, by its id.
- `actions` runs these actions on the PC, as a button would. The screen sends only the notification's id, so a tap can't run anything else.
- `open` goes to the function your `widget.js` registered, which can open a sheet or anything else:

```js
const { registerOpener, openSheet } = window.DashHub;
registerOpener("downloads", ({ file }) => openSheet(DownloadSheet, { file }));
```

## Translations

DashHub is in English and French. English is the default; the user can pick French, or follow the system language, in the settings. Plugin code holds no text, only keys. Each language has a `locales/<language>.json` file that maps every key to its text:

```json
// locales/en.json
{
	"counter.volume_up": "Volume up",
	"counter.volume_set_to_n": "Volume set to {n}%"
}
```

```json
// locales/fr.json
{
	"counter.volume_up": "Monter le volume",
	"counter.volume_set_to_n": "Volume réglé à {n} %"
}
```

- Keys start with the plugin id, followed by a short English name.
- The plugin's name and description, and the labels and help of its fields, actions, controls, widgets and presets, are translated automatically. Put the key where the text goes: `name = "counter.name"`.
- For text built at run time, use `self.t()`: `self.notify(self.t("counter.volume_set_to_n", n=40))`. Each `{name}` is replaced by the value given.
- In `widget.js`, call `t("counter.no_device")` inside the component, never when the file loads: the language arrives after the script runs. `locale()` gives the code to pass to `toLocaleDateString` and the like.
- A key with no text shows as the key itself, which is easy to spot. Text that isn't a key (`name = "Counter"`) shows as it is, untranslated. That's fine for a plugin only you will use.
- English is the reference language: when a key is missing from the current language, DashHub takes the English text. `en.json` is the one file every plugin needs; the other languages are optional and can be partial.

`python apps/server/tests/i18n/test_i18n.py` checks every plugin in `plugins/`: each language has the same keys as English (plugins shipped with DashHub are fully translated), every `t("…")` points to an existing key, and no key is unused. Run it before you open a pull request.

To add a language to the whole of DashHub, declare it in `LANGUAGES` (`apps/server/dashhub/core/i18n.py`), then add `apps/server/dashhub/locales/<language>.json`, a `apps/ui/src/i18n/<language>/` folder (one file per area, as in `en/`) and a `locales/<language>.json` for every plugin.

## Platform-specific plugins

If importing `plugin.py` raises `ImportError`, DashHub skips the plugin and writes `Extension <name> is not available on this system` to the log. Import platform-only modules at the top of the file, and the plugin quietly stays away on other systems:

```python
import sys

if sys.platform != "win32":
    raise ImportError("Windows only")
```

For a plugin that works everywhere with a different backend per system, pick the backend in `start()`. `plugins/media/` (GSMTC on Windows, MPRIS on Linux) is an example.

## Storing files

`self.data_dir` is a folder for the plugin's own files. It's shared by every plugin and also holds their settings (`<id>.json`), so prefix your file names with the plugin id and never write `<id>.json` yourself.

`self.http` is an [aiohttp](https://docs.aiohttp.org/) client session shared by every plugin, with an 8-second total timeout. Use it rather than opening your own.

## Debugging

- The server writes everything to `dashhub.log` in the data folder (tray icon → Open the log). Run from source, it writes to the terminal instead.
- A plugin that fails to import, or whose `start()` raises, gets its traceback in the log.
- `print(..., flush=True)` from a plugin ends up in the log too. Prefix lines with the plugin id.
- `http://127.0.0.1:<port>/api/manifest` shows what the editor sees: your actions, controls, widgets and presets, already translated.
- Open the Hub page in a desktop browser (`http://127.0.0.1:<port>/`) to use the developer tools on your widget. In the console, `DashHub.state.value` is the whole live state.

## Good practices

- Keep `poll()` fast. Move blocking work to `asyncio.to_thread`, and long-lived connections to a task started in `start()` and cancelled in `stop()`.
- Pick the largest `interval` that still feels live. A plugin that gets pushed updates needs none: set `interval = None` and call `self.publish()` when something arrives.
- Keep secrets in `secret` fields, never in the code.
- Have `status()` say what to do, not only what's wrong: "Enter a city to turn on the weather", not "No city".
- Don't name a method `settings`, `presets` or `widgets`: those names are the plugin's attributes.
- Send data off the PC only when the feature needs it, and say so in the setting's help text, as the weather plugin does for the city name.

## Publishing on the marketplace

The marketplace lists extensions and installs them in one click: its Install button opens DashHub, which shows what it's about to install and asks first. It reads everything from your public Git repository, on GitHub or GitLab.

### The repository

The root of the repository is the plugin folder: `plugin.py` sits at the top, next to `locales/` and a `dashhub.json` file.

```json
{
  "id": "counter",
  "dashhub": "0.2.3"
}
```

- `id` is the plugin id. It's also the folder name DashHub installs into and the name of the extension on the marketplace, so the three must match.
- `dashhub` is the oldest DashHub this release runs on, usually the one you built and tested it with. DashHub never offers this release to an older version. If your release uses something added in DashHub 0.2.9, set `"dashhub": "0.2.9"`, and people still on 0.2.8 keep getting your previous release (as an install and as an update). The marketplace also compares it with the versions where the plugin API changed ([`plugin-api-breaks.json`](plugin-api-breaks.json)): when someone runs a DashHub on the other side of such a change, it warns them and offers the last release that fits their version instead.

### Releases are tags

Each release is a Git tag, such as `v1.2.0`. The tag's content is what people install, so it must contain `dashhub.json`. A tag without one, or with an `id` that doesn't match, isn't listed. A GitHub or GitLab release on that tag adds its notes to the marketplace page.

A release can't change once the marketplace has seen it. It keeps the commit its tag pointed at, so moving the tag or force-pushing over it changes nothing. To publish any change, even a one-line fix, push a new tag.

### Submitting

1. Sign in on the marketplace with GitHub or Discord.
2. Submit the repository link, a title, a description and, if you want, screenshots and a YouTube video.
3. The first submission is reviewed by hand before it goes public.

After that, every new tag is picked up and published on its own within about 30 minutes. There is no second review.

### Installing without the marketplace page

In **Editor → Extensions → Get from the marketplace**, paste the extension's name or its marketplace link. The same window opens when a link `dashhub://install/<id>` reaches the desktop app, or when the editor opens at `/edit?install=<id>`.
