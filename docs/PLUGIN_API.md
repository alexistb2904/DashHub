# Plugin API reference

Everything a plugin can use, on the Python side (`dashhub.api`) and in `widget.js` (`window.DashHub`). For a walkthrough, read [PLUGINS.md](PLUGINS.md) first.

## `Plugin`

```python
from dashhub.api import Plugin, action, control, field, button, preset, slider
```

Subclass `Plugin` in `plugin.py`. Every subclass defined in that file is loaded as a separate plugin.

### Class attributes

| Attribute         | Default    | Meaning                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                           |
| ----------------- | ---------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `id`              | `""`       | Short unique identifier. Prefixes actions, controls, state, widget types and translation keys.                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| `name`            | `""`       | Name shown in the editor. A translation key.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| `description`     | `""`       | One sentence shown under the name in **Extensions**. A translation key.                                                                                                                                                                                                                                                                                                                                                                                                                                                           |
| `icon`            | `"puzzle"` | Icon name from the core icon set (see [Icons](#icons)).                                                                                                                                                                                                                                                                                                                                                                                                                                                                           |
| `interval`        | `None`     | Seconds between two `poll()` calls. `None` turns polling off.                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| `always`          | `False`    | `True` polls even when no screen is connected.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| `on_demand`       | `False`    | `True` polls only while something uses the plugin: a widget, an automation, a sequence, a profile or a template that names its id, state keys or actions. A plugin the user never uses stays idle, and polling starts within a second or two of the first use. Leave it off when the plugin must watch for events by itself, such as notifications or a low battery warning.                                                                                                                                                      |
| `scope`           | `"local"`  | `"network"` when the plugin only needs the network (an online API, a device on the LAN, feeds, pings), so a DashHub Server can run it once for every screen. On a server it then starts only while the pages use it, or for a while after one of its actions, data routes or settings is used, unless `always` is set. The first use there turns an `opt_in` plugin on, unless an admin turned it off. `"local"` when it needs the machine it runs on (apps, files, audio, hardware), or when its sign-in returns to `127.0.0.1`. |
| `reads`           | `None`     | Ids of other plugins this plugin needs polled while it is in use, for example `("sonar",)`. `("*",)` keeps every plugin polling. Only needed with `on_demand` on a plugin that reads another plugin's state. An installed extension that reads only its own state sets `reads = ()` and reads it by name (`state.value.<id>`), otherwise it can keep every plugin polling.                                                                                                                                                        |
| `opt_in`          | `False`    | `True` keeps the plugin off until the user turns it on in **Extensions**. Use it when the plugin reaches a service or a device by itself (a sign-in, a discovery request, a connection that retries).                                                                                                                                                                                                                                                                                                                             |
| `category`        | `None`     | Id of another plugin, for example `"lights"`. The plugin becomes a sub-category of it: its library items and actions are listed there under the plugin's name, and it sits next to it in **Extensions**. Defaults to its own id. |
| `keywords`        | `()`       | Names people may search for, such as the products and brands the plugin covers: `["Govee", "OpenRGB"]`. The searches of the editor find the plugin and its items with them, even with a typo or a missing space. A keyword that is a translation key is translated. New after 0.4.8. |
| `system`          | `False`    | Lists the plugin with DashHub's own extensions in the Extensions dialog, even when it is off. It keeps its switch.                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| `extends`         | `()`       | Widget types of other plugins that may run this plugin's actions, for example `["media.player"]`. Needed when the plugin adds buttons to another plugin's widget.                                                                                                                                                                                                                                                                                                                                                                 |
| `settings`        | `()`       | List of `field()`s shown in **Extensions**. Values arrive in `self.config`.                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| `widgets`         | `()`       | Widgets drawn by `widget.js`. See [Widget declarations](#widget-declarations).                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| `presets`         | `()`       | Ready-made library items, made with `button()`, `slider()` and `preset()`.                                                                                                                                                                                                                                                                                                                                                                                                                                                        |
| `private_storage` | `False`    | `True` stops other plugins from reading this plugin's keys with `storage.of()`. See [Storage](#storage).                                                                                                                                                                                                                                                                                                                                                                                                                          |
| `experimental`    | `False`    | `True` shows an **Experimental** tag next to the name in **Extensions** and a line in its settings. New after 0.4.7. |
| `setup_help`      | `None`     | Translation key of a short text that says what to do before the plugin works, for example where to create a token. It is shown, with the settings the widget still needs, when someone adds one of the plugin's widgets.                                                                                                                                                                                                                                                                                                          |
| `retired`         | `()`       | Setting keys the plugin no longer has, such as a secret it stopped needing. DashHub erases them from the plugin's saved settings when it loads, even while the plugin is off.                                                                                                                                                                                                                                                                                                                                                     |
| `private_state`   | `False`    | `True` keeps this plugin's published state out of remote screen events, including paired devices with control. If adding a separate route for aggregate data, authorize and redact it separately.                                                                                                                                                                                                                                                                                                                                 |

### Methods to override

All are optional.

| Method                           | Returns                                                        | Called                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| -------------------------------- | -------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `async start()`                  | –                                                              | When DashHub starts, or when the plugin is turned on. If it raises, the plugin stays off.                                                                                                                                                                                                                                                                                                                                                                                  |
| `async stop()`                   | –                                                              | When DashHub stops, or when the plugin is turned off. Exceptions are ignored.                                                                                                                                                                                                                                                                                                                                                                                              |
| `async poll()`                   | `dict` or `None`                                               | Every `interval` seconds while a screen is connected (or always, with `always`), after every button press, and after `refresh()`. A returned value replaces the plugin's state.                                                                                                                                                                                                                                                                                            |
| `wanted()`                       | `bool`                                                         | With `on_demand`, return `True` to keep polling for a reason the deck can't show, such as a setting that drives an ambient effect. The default returns `False`.                                                                                                                                                                                                                                                                                                            |
| `watching()`                     | list of words                                                  | While `wanted()` is true, the state words this extension reads by itself, such as `["system", "gpu_temp"]`, so the values it sends elsewhere stay computed as if a screen showed them. The default returns nothing.                                                                                                                                                                                                                                                        |
| `shortcuts()`                    | list of `(keys, action id)`                                    | Keyboard shortcuts that run an action of this extension from any app. Read the keys from a `keys` setting that is empty by default. New after 0.4.8. |
| `async configure()`              | –                                                              | After the user saves the settings, before the next poll.                                                                                                                                                                                                                                                                                                                                                                                                                   |
| `status()`                       | `str`, `(level, text)`, `(level, text, setting_key)` or `None` | When the editor lists the plugin. The default returns `self.error`. `level` is `"ok"`, `"warn"` or `"error"`: the editor shows a colored dot in the list and a colored status in the plugin's page, and with `setting_key` it also shows `text` under that setting when the level is `"error"`. A plain string has no level, as before.                                                                                                                                    |
| `routes()`                       | list of `(method, name, handler)`                              | Once per request to `/p/<id>/<name>`. `handler` is `async def handler(request) -> aiohttp.web.Response`.                                                                                                                                                                                                                                                                                                                                                                   |
| `redact(key, value)`             | the value to send                                              | Before a state change goes to a view-only screen. `key` is `<id>` or `<id>_<part>`. Return a copy without what such a screen shouldn't see (a command, a path, a log). The default returns `value` unchanged.                                                                                                                                                                                                                                                              |
| `hide_commands(key, value)`      | the value to send                                              | Before a state change goes to a screen whose owner turned off **Show agent commands**, and to any device that isn't paired. Return a copy without the text of what the plugin runs (a command, a typed text, a script), and keep the status, the time and the result. It runs after `redact()` on view-only screens, never on the PC itself, and it can't give back anything `redact()` removed. The default returns `value` unchanged, so existing plugins don't need it. |
| `speakers()`                     | list of `{"value", "label"}`, optional `"icon"`                | When the editor lists the places a sound can play. See [Sound](#sound).                                                                                                                                                                                                                                                                                                                                                                                                    |
| `async play_sound(speaker, url)` | –                                                              | When a **Play a sound** action picks one of this plugin's speakers. See [Sound](#sound).                                                                                                                                                                                                                                                                                                                                                                                   |
| `async wallpapers(monitors)`     | dict                                                           | When the editor shows the desktop of this PC, for an extension that draws its own wallpaper over the system's. Returns `{monitor id: {"path": picture, "position": "fill" or "span"}}`. Answer at once: draw slow pictures in a task, then call `self.host.desktop.tell_editor()`. New after 0.5.4. |

### Attributes and helpers

| Name                                                                                                                        | Meaning                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                          |
| --------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `self.config`                                                                                                               | Dictionary of settings values: the defaults, overridden by what the user saved.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| `self.error`                                                                                                                | Message of the last exception raised by `start()` or `poll()`, or `None`.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                        |
| `self.folder`                                                                                                               | `pathlib.Path` of the plugin folder.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| `self.host`                                                                                                                 | The host. `self.host.state` holds the live state of every plugin. Treat it as read-only.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| `self.http`                                                                                                                 | Shared `aiohttp.ClientSession`, 8-second total timeout.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                          |
| `await read_capped(r, limit)`                                                                                               | From `dashhub.api`: the whole body of an `aiohttp` response or request, or a little more than `limit` bytes when it is longer, so check `len(body) > limit`. Use it instead of `r.content.read(n)`, which returns only the first chunk that arrived.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| `self.data_dir`                                                                                                             | `pathlib.Path` of a folder for files, shared by every plugin. Prefix your file names with the plugin id.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| `self.storage`                                                                                                              | The plugin's own database, kept across restarts and updates of the plugin. See [Storage](#storage).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| `self.publish(state, part=None)`                                                                                            | Sets the plugin's state, published as `<id>`, or as `<id>_<part>` with `part`. Sent to screens only when it changed.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| `self.refresh()`                                                                                                            | Wakes `poll()` now instead of at the next interval.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| `self.notify(title, body="", app=None, sticky=False, until=None, open=None, page=None, actions=None, kind=None, safe=None)` | Shows a banner on the screens. `app` defaults to the plugin's name. `sticky` keeps it up longer. `until` is a state path such as `"agents.attention"`: the banner closes as soon as that value turns false or zero. The last three say what a tap does, on the banner or in the Notifications widget: `page` shows that deck page, `actions` runs these actions on the PC (a list like a button's), and `open` is any JSON value passed to the function the plugin gave `registerOpener`. `safe` is the body shown instead of `body` on screens that don't show commands (for example the project name without the command). Without it, the banner is shown as is. `kind` says what the banner is about, so the hub can play the sound the user picked for it: `"attention"` (someone waits for the user, like a permission request), `"done"` (a task finished) or `"error"`. Leave it out for any other news. |
| `self.record(icon, title, body="", banner=True)`                                                                            | Adds an entry to the plugin's feed, published as `<id>_feed` (the last 30, each `{id, icon, title, body, time}`). With `banner`, also shows it as a banner on the screens. Draw the feed with the `Feed` component.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| `self.t(key, **values)`                                                                                                     | Translates a key from the plugin's `locales/`, replacing each `{name}` with the matching value.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |

## Local Vision (experimental)

The core provides a local, on-demand screen recognition worker via `self.vision` on
the Python side. An extension must explicitly opt in (`opt_in = True`) and expose
a boolean setting named `vision_capture` (default false). Explain in the extension's
description that it reads the selected display. No screenshots are published by
the core. Extensions remain trusted Python code, not sandboxed.

```python
class Example(Plugin):
    id = "example"
    opt_in = True
    settings = (field("vision_capture", "Allow local screen capture", kind="bool", default=False),)

    async def poll(self):
        if not self.config.get("vision_capture"):
            return {"score": None}
        result = await self.vision.read({
            "score": {"region": (.85, .03, .1, .04), "kind": "digits", "threshold": .85}
        }, monitor=1, hz=5)
        return {"score": result["score"]["value"]}
```

Regions are normalized (x, y, width, height) relative to a physical display
(index starts at 1). Results have \`value\` and \`confidence\`. Raw pixels stay in
the capture worker. At most eight regions per read; the requested rate is a cap
per extension, up to 20 Hz. Use small regions and a low rate for slow-changing state.

**Vision without the OCR pack:**

- \`color\`: \`rgb\`, optional per-channel \`tolerance\` (default 20) and
  \`threshold\` (default 0.85). Confidence is the matching pixel fraction,
  **not** the average color. Value is whether that fraction meets the threshold.
- \`gauge\`: \`rgb\`, \`tolerance\`, \`coverage\` (default 0.5), and \`direction\`:
  \`left-to-right\` (default), \`right-to-left\`, \`top-to-bottom\` or \`bottom-to-top\`.
  Value is the fill percentage from the chosen edge: each successive line must
  have enough pixels matching the fill color. A thin border at the start (at
  most three pixels) is tolerated; a distant patch does not count as fill. Confidence is the matching fraction over the whole region.
- \`sample\`: approximate dominant RGB (a bounded color sampling), its fraction,
  and exact center RGB in \`center\`. The local Settings → Vision probe can build
  a region spec without returning a screenshot.
- \`template\`: grayscale similarity against an extension-relative image.
  Use a reference at the displayed pixel scale and a tight search area (up to
  16,384 candidate positions). It detects known appearances, not arbitrary objects,
  and is not invariant to theme, scale or rotation.
- Boolean \`color\` and \`template\` can set \`hold_ms\` and \`exit_threshold\` (at
  most the entry threshold) to debounce an alert over successive samples.
  \`watch(..., changes_only=True, value_only=True)\` ignores confidence-only changes.

**Vision with the optional official OCR pack:** \`ocr\` (text, optionally
\`detect=True\`) and \`digits\` (strict ASCII integer) use the local OCR executable.
OCR confidence is a model score, not a calibrated probability. Rejected OCR
readings return \`None\`. Use small, tightly cropped text regions before enabling
text detection. The other Vision modes work without the pack or Internet.

The extension still declares opt-in and requests the local capture setting.
Neither \`read()\` nor \`prepare_ocr()\` can start a download. If the pack is
missing, incompatible or damaged, they raise \`OCRPackRequired\`, a
\`RuntimeError\` with code \`ocr_pack_required\`. Tell the owner to open
**Settings → Vision** to check size and install the matching official pack;
other extension functionality can remain available. Once installed, the pack
is shared by extensions and runs offline. Both workers stop independently after
12 idle seconds. Cancel a consuming \`watch()\` task in your extension's \`stop()\`.

**Platform status:** actual capture uses MSS on Windows (GDI), macOS (Quartz,
with Screen Recording permission), and Linux X11. Wayland is rejected before
starting workers or preparing a pack. No screenshot is sent by the Vision API.
See [OCR pack release and testing](OCR_PACK.md) for artifacts and local checks.

### Named regions for extensions

Declare the rectangles the owner needs to draw. Labels and the recognition
options come from the extension; the player's settings supply only positions.

```python
vision_zones = {
    "score": {"label": "Score counter", "kind": "digits", "threshold": .7},
    "indicator": {"label": "Status light", "kind": "color",
                  "rgb": [255, 0, 0], "required": False},
}

async def poll(self):
    return await self.vision.read_calibrated(hz=2)
```

The extension must still opt in and declare the local capture setting. In its
settings, the owner can pick a screen, make a single local preview, test a slot
and save its rectangle. Required slots must be configured before reading starts.
Call read_calibrated() without an aspect override in production; DashHub picks
the matching profile for the current display. Catch VisionCalibrationRequired
(from dashhub.vision_profiles) to show a setup hint. A missing OCR pack is
reported independently. See the [complete HUD example](../examples/extensions/vision_hud).

Coordinates are fractions of the display, not pixel counts. A 16:9 profile is
reused across 16:9 resolutions, including nominal 16:9 1366×768. If the HUD
moves when changing its scale, safe area, or window placement, calibrate again.
Use a separate profile for 4:3 or ultrawide rather than stretching a calibration.
Display changes are checked in both capture workers.

### Vision in an automation

Open **Automations → New automation**. Use **Vision** under **When** to
watch for a reading to become true. Under **Only if**, use **Vision
condition** to take a reading only when the rule's trigger fires.
Ordinary conditions and Vision conditions can use the same All / At least
one selector. The **Then** step still accepts the usual actions and sequences.

| Goal                          | When                                                                                   | Only if                                          |
| ----------------------------- | -------------------------------------------------------------------------------------- | ------------------------------------------------ |
| React to a red (or green) dot | Vision → Color match. Pick the color, draw tightly around the dot, and choose Present. | Optional ordinary conditions.                    |
| Check a gauge at 20:00        | Time → 20:00.                                                                          | Vision → Gauge fill → At least 90%, for example. |
| React to new text on the HUD  | Vision → Read text → Contains the desired text.                                        | Optional ordinary or Vision conditions.          |
| React when an icon appears    | Vision → Reference image. Choose a tight PNG/JPG crop at the icon's on-screen size.    | Optional.                                        |

Preview and test a region before using it. DashHub pauses the rule whenever
you add or edit a Vision block. Turn it back on after checking the actions.
An enabled Vision trigger samples at 1–5 Hz. It establishes a baseline and
requires two matching reads after a non-match; it does not fire merely
because the very first reading matches. A Vision condition with an unreadable
region does not pass, even when testing for an absent color or icon.

Screen regions are bound to their display ratio. Recalibrate if the HUD moves
or changes scale; a reference image also needs to match the size it appears
on-screen. OCR uses the optional pack. Color, gauge and reference image checks
do not need it. Test capture and authorizations remain owner-only and local.
Shared decks do not include local permissions or stored reference images.

For extension development, **Settings → Vision** can test regions and export
their coordinates. To calibrate a specific extension with multiple named zones,
use its **Calibrate zones** section. Save each zone in order; the editor advances
to the next required one. An on-demand preview is never written to disk.

## Sound

The core action `sound.play` (**Play a sound**) plays a built-in sound or the sound at an address. It works in buttons, sequences and automations. Where it plays is one of these:

- `screens`: every hub screen that's open,
- `screen:<ip>`: the hub screen open on that device, such as a Nest Hub showing DashHub,
- `<plugin id>:<value>`: a speaker that a plugin lists.

A plugin that can drive speakers (a Cast speaker, a Sonos, a Bluetooth box) lists them with `speakers()` and plays on them with `play_sound()`:

```python
def speakers(self):
    return [{"value": uuid, "label": cast.name} for uuid, cast in self.casts.items()]

async def play_sound(self, speaker, url):
    await self.play_on(speaker, url)
```

`speaker` is the `value` you gave in `speakers()`. `url` is always `http` or `https`: built-in sounds are WAV files served by DashHub at `http://<PC address>:<port>/sounds/<name>.wav`, which any device on the local network can fetch. Raise an exception with a short message when the sound can't play: it shows on the screen that ran the action, or in the automation's history.

Built-in sounds: `chime`, `ding`, `pop`, `bubbles`, `glass`, `message`, `kalimba`, `marimba`, `soft`, `tap`, `knock`, `doorbell`, `question`, `nudge`, `success`, `complete`, `levelup`, `error`, `beep`, `alert`, `timer`, `alarm`, `whoosh`.

In **Settings > Sounds**, the user picks a sound for notifications and, if they want, other sounds by `kind` (see `notify()`). The hub plays it each time a banner shows up.

## Storage

```python
await self.storage.set("habits", {"read": ["2026-12-01", "2026-12-02"]})
habits = await self.storage.get("habits", {})
```

`self.storage` keeps data that must outlive a restart, such as a history or a streak. Each plugin has its own SQLite database, the file `storage/<id>.db` in DashHub's data folder. Updating the plugin replaces its folder but leaves the database alone, so keep the id the same from one release to the next.

Every method is a coroutine: `await` it. The work runs on a thread of its own for each plugin, one call after the other, so storage never blocks DashHub and two calls of the same plugin never overlap.

### Keys and values

| Method                   | Meaning                                                                                                                                                                      |
| ------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `get(key, default=None)` | The value saved under `key`, or `default`. Changing what it returns changes nothing on disk: call `set()` again.                                                             |
| `set(key, value)`        | Saves `value` under `key` right away. `key` is a string. `value` is anything JSON can hold, and it comes back as JSON gives it: tuples as lists, dictionary keys as strings. |
| `delete(key)`            | Removes `key`. Does nothing if it isn't there.                                                                                                                               |
| `keys()`                 | The list of saved keys, oldest first.                                                                                                                                        |

Each key is a row of its own, so `set()` and `delete()` write only that key. Split growing data over several keys, such as one per habit or one per month, and each write stays small.

### SQL

When keys and values aren't enough (a history to filter by date, totals to compute), create your own tables in the same database.

```python
await self.storage.sql("CREATE TABLE IF NOT EXISTS done (habit TEXT, day TEXT, PRIMARY KEY (habit, day))")
await self.storage.sql("INSERT OR IGNORE INTO done VALUES (?, ?)", ("read", "2026-12-04"))
rows = await self.storage.sql("SELECT habit, COUNT(*) AS days FROM done GROUP BY habit")
```

| Method                  | Meaning                                                                                                                                                                                                                                                      |
| ----------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `sql(query, params=())` | Runs one statement with `?` parameters and returns its rows as a list of dictionaries. A write is saved as soon as it ends.                                                                                                                                  |
| `transaction(fn)`       | Calls `fn(db)` on the storage thread, inside one transaction, and returns what it returns. `db` is the `sqlite3.Connection`: use `db.execute()` and `db.executemany()`. If `fn` raises, nothing it wrote is kept. `fn` is a plain function, not a coroutine. |

The keys and values live in the table `dashhub_kv`. Leave it to the methods above. To change your tables from one release to the next, keep a schema number in `PRAGMA user_version`.

A plugin's SQL reaches its own database only. `ATTACH`, `DETACH` and the pragmas that change the database are refused. The pragmas that read the schema (`table_info`, `table_list`, `index_list`, `index_info`, `foreign_key_list`) work, and so do `user_version` and `foreign_keys`.

### Reading another plugin's keys

```python
streaks = await self.storage.of("habits").get("streaks", {})
```

`of(plugin_id)` gives read-only access to the keys of another installed plugin: `get()` and `keys()`, nothing else. Its own tables stay out of reach. It raises `LookupError` when no such plugin is installed, and `PermissionError` when that plugin sets `private_storage = True`. Set it when your keys hold anything personal, such as tokens or a history of what the user did.

### Limits and safety

A database holds at most 10 MB, your tables included. Past that, the write raises `sqlite3.OperationalError` ("database or disk is full") and the database stays as it was. Each write is an SQLite transaction, so a crash or a power cut leaves either the old data or the new. If the file can't be read as a database, it is set aside as `<id>.bad<time>` and an empty one takes its place.

The database doesn't reach the screens by itself. To show stored data in a widget, `publish()` what the widget needs, and it arrives in `state` like the rest of the plugin's state. Use `redact()` to keep part of it from view-only screens.

## `field()`

```python
field(key, label, kind="text", default=None, choices=None, help=None, **extra)
```

Describes one form field, for settings, actions, controls and widgets. The editor draws it.

| Argument        | Meaning                                                                                                                                                                                                                         |
| --------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------- |
| `key`           | Name of the value: the argument name for actions, the `self.config` key for settings, `w.<key>` for widgets.                                                                                                                    |
| `label`         | Label. A translation key.                                                                                                                                                                                                       |
| `kind`          | Type of control, see below.                                                                                                                                                                                                     |
| `default`       | Initial value.                                                                                                                                                                                                                  |
| `choices`       | For `select` and `multi`: a list of `[value, label]` pairs. A bare value is used as its own label. In a `select`, `[value, label, group]` puts the option under a group heading (a translation key).                            |
| `help`          | Hint under the field. A translation key.                                                                                                                                                                                        |
| `quick=True`    | Settings only: also show the field in the settings of the plugin's widgets, for a setting that is neither required nor in a widget's `needs`. The value stays the plugin's: changing it there changes it in **Extensions** too. |
| `when="key"`    | Show the field only while the switch with that key is on. `when="key=a\|b"` shows it while that field is `a` or `b`. New after 0.3.6. |
| `advanced=True` | Fold the field into an **Advanced options** section.                                                                                                                                                                            |
| `required=True` | Settings only: the plugin does nothing useful while this is empty. The editor asks for it when a widget of the plugin is added, and shows it in the settings of each widget of the plugin that has no `needs`.                  |
| `setup=True`    | Settings only: also show this optional field alongside the missing settings in the widget setup dialog and in the widget's settings.                                                                                            |

### Kinds

| `kind`     | Control                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             | Value                                                     |
| ---------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------- | ---------------------- |
| `text`     | One-line text                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       | `str`                                                     |
| `textarea` | Multi-line text                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     | `str`                                                     |
| `code`     | Monospace text with keyboard indenting, and a button that opens it in a large editor with an HTML formatter and, for a widget field, a live preview of the widget. New after 0.3.6.                                                                                                                                                                                                                                                                                                                                                                                                                                                                 | `str`                                                     |
| `number`   | Number                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              | `int`, `float` or `None`                                  |
| `datetime` | Date and time, in the editor's time zone. New after 0.4.2.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                          | milliseconds since 1970, or `None`                        |
| `bool`     | Switch                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              | `bool`                                                    |
| `select`   | Dropdown of `choices`. `sets={value: {field: value}}` fills other fields when a value is picked, and changing one of them by hand sets the select to `custom`, so list that choice too (new after 0.4.7)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               | the chosen value                                          |
| `multi`    | Toggle chips of `choices`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                           | `list` of values                                          |
| `order`    | Every one of `choices`, in an order the user sets with up and down buttons. New after 0.5.3. | `list` of values |
| `list`     | List of free texts. `source` is a state path that holds suggestions.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                | `list[str]`                                               |
| `entries`  | Rows of free texts with add and remove buttons, one input per column. `choices` names the columns as `[[key, label], …]`, `name` and `url` by default. A plain string kept from an older `list` value is split on `\|`. New after 0.4.0.                                       | `list` of `{key: str}` |
| `link`     | Button that opens `url`, one of the plugin's pages, in a new tab. It holds no value. New after 0.5.3. | none |
| `secret`   | Password. Never sent back to the browser. Saving it empty keeps the stored value.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   | `str`                                                     |
| `keys`     | Keyboard shortcut, with a button to record it                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       | `str`, such as `"ctrl+shift+m"`                           |
| `app`      | An installed app                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    | `str`                                                     |
| `process`  | A running process, or free text                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     | `str`                                                     |
| `path`     | A state path, with suggestions and its current value                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                | `str`                                                     |
| `paths`    | Several state paths, picked from every variable with its current value, or typed. New after 0.3.6.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  | `list[str]`                                               |
| `page`     | One of the user's pages, or next / previous                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         | page id, `"next"` or `"prev"`                             |
| `icon`     | An icon from the core set                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                           | `str`                                                     |
| `sound`    | One of the built-in sounds, or none, with a button to hear it. Play it on the screen with `window.DashHub.sound(name)`. New in 0.3.0.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               | the sound name, or `""` for none                          |
| `bgcolor`  | Background color swatches, with a free color                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                        | CSS color                                                 |
| `range`    | Slider with its value spelled out. `min`, `max` and `step` bound it; `plus`, `minus` and `zero` are the text shown for a positive, negative and zero value (`plus="s early"`).                                                                                                                                                                                                                                                                                                                                                                                                                                                                      | `float`                                                   |
| `remote`   | Dropdown filled by a URL, usually one of the plugin's routes. `url` may contain `{other_field}`, replaced by that field's value. The route returns `[{"value": …, "label": …}]`, with optional `group` and `icon`. `multi=True` allows several. `custom=True` also lets the user type a value that isn't in the list. An option may carry `sub`, a second line, and `sets`, the other fields it fills in when picked (`{"kind": "tizen"}`). `rescan=True` adds a **Search the network** button that asks again with `again=` in the address. `sub`, `sets` and `rescan` are new in 0.5.1. A `{query}` in the `url` turns on server-side search, see [HTTP routes](PLUGINS.md#http-routes).                                                                                                                                                                                                                              | the value, or with `multi` a list of `{"value", "label"}` |
| `installs` | Settings only: a list of what the plugin can install or turn on in other programs. A `GET` on `url`, one of the plugin's routes, returns `{"rows": [{"id", "name", "text", "path", "done", "install", "remove", "folder"}], "empty"}`: `install` and `remove` are the texts of the buttons or `None`, `folder=True` adds a folder picker, and `empty` is shown when there is nothing to list. A button sends a `POST` to the same `url` with `{"id", "do": "install"\|"remove"\|"folder", "folder"}`, which returns the new list, or a 400 whose text is the error. Both routes have to check that `request["role"]` is `"admin"`. New after 0.4.7. | none                                                      |
| `levels`   | A list of sources, each with a switch and a volume from 0 to 200%. `url` is one of the plugin's routes and returns the same list as `remote`. The rows of `default` can be turned off but not removed. `single=True` keeps one row, whose source is picked in a list. `custom=True` also lets the user type a value. `icon` and `icon_off` are the icons of a row that is on or off. New after 0.4.7. | `list` of `{value, label, level, on}`, where a missing `on` means on |
| `screens`  | A map of the PC's screens, each one a switch. `url` is one of the plugin's routes and returns `[{"value", "number", "label", "note", "primary", "width", "height", "area": [x, y, width, height]}]`. An empty list means the main screen. New after 0.4.8. | `list` of `str` |
| `actions`  | A nested list of actions                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            | `list` of actions                                         |

`plus`, `minus`, `zero`, `label`, `help` and `section` are all translation keys. `section` writes a heading above the field, and `icons={"value": "icon"}` puts an icon on the cards of a `variant`. Both are new after 0.4.7.

## `@action`

```python
@action(id, label, fields=(), active=None, icon=None, short=None, icon_on=None, hidden=False, select=False, guess=True, keywords=(), section=None)
```

Turns a method into an action, run as `<plugin id>.<id>`.

| Argument          | Meaning                                                                                                                                                             |
| ----------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `id`              | Action name, unique within the plugin.                                                                                                                              |
| `label`           | Label in the action list. Also prefixes the error message when the action raises.                                                                                   |
| `fields`          | The form. Each value is passed as the keyword argument of the same key. Other keys are ignored.                                                                     |
| `active`          | State path that lights the button while true. `{field}` in the path is replaced by that field's value. A press flips the button at once, before the PC confirms it. |
| `select`          | The action picks one thing among several (a scene, a profile): a press lights the button at once and never turns it off.                                            |
| `guess`           | `False` when a press may still be refused or needs another step: the button then waits for the state instead of lighting at once.                                   |
| `icon`, `icon_on` | Icon of the ready-made button, and the one shown while it's on.                                                                                                     |
| `short`           | Adds a ready-made button with this label to the library, using the fields' defaults.                                                                                |
| `hidden`          | Keeps the action out of the editor. The plugin's own widgets can still run it.                                                                                      |

The method may be plain or `async`. It may return `None`, or a dictionary with:

- `"errors"`: a list of messages to show on the screen,
- `"client"`: a list of actions for the screen itself, such as `{"do": "flow.page", "page": "next"}`. `{"do": "flow.open", "plugin": "<id>", "params": {...}}` calls the function the plugin gave `registerOpener`, for example to ask something in a sheet. A press that comes from another machine does not get it.

An exception shows `"<label>: <message>"` on the screen that ran the action.

## `@control`

```python
@control(id, label, fields=(), value=None, muted=None, tap=None, icon=None, pool=None)
```

Turns a method into a slider control, run as `<plugin id>.<id>`. The method is called as `method(value=<0..1>, **fields)`.

| Argument         | Meaning                                                                                                          |
| ---------------- | ---------------------------------------------------------------------------------------------------------------- |
| `value`          | State path of the slider's position, between 0 and 1.                                                            |
| `muted`          | State path. While true, the slider shows as muted.                                                               |
| `tap`            | Action run when the user taps the slider's icon, with the slider's fields as parameters.                         |
| `pool`           | State path of a list of keys, the ones playing now. With it, a slider can set a group of keys or the other ones. |
| `fields`, `icon` | As for actions.                                                                                                  |

`{field}` in `value` and `muted` is replaced by that field's value.

A control with `pool` declares the fields `target` (`"app"`, `"group"` or `"others"`), `app`, `apps` (a list) and `skip` (kind `"hidden"`), and its `value` and `muted` paths use `{app}`. For a group or the other keys the slider shows the highest value, and shows as muted only when every key is. DashHub fills `skip` with the keys the other sliders of the same page set with the same control on the same machine, so the method of a slider set to `"others"` reaches the keys of `pool` that are not in `skip`. The Computer extension's `windows.app_level` is the example.

## Presets

```python
button(label, icon, do, icon_on=None, keywords=(), section=None, **params)
slider(label, icon, control, w=2, h=6, keywords=(), section=None, **params)
preset(label, icon, type, /, w=2, h=2, keywords=(), section=None, **props)
```

| Helper   | Makes                                                                  |
| -------- | ---------------------------------------------------------------------- |
| `button` | A button that runs action `do` with `params`.                          |
| `slider` | A slider tied to control `control`, with `params` as its field values. |
| `preset` | Any widget of `type`, with `props` as its settings.                    |

`label` is a translation key. A preset with `hidden` set to `True` stays out of the library, which is useful when a widget setting already reaches it.

`section` groups items under a heading inside the plugin's category, for example `section="OpenRGB"` in the Lights extension. It is a plain name or a translation key, and `@action`, `@control` and widget declarations take it too. `keywords` adds words that find this item in the searches. `section` is new after 0.4.8.

## Widget declarations

```python
widgets = [dict(type="counter.big", may=["counter.add"], label="counter.big_counter", icon="plus", w=2, h=2, fields=[...])]
```

| Key      | Meaning                                                                                                                                                                                                                                       |
| -------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `type`   | Starts with the plugin id. Must match `registerWidget()` in `widget.js`.                                                                                                                                                                      |
| `label`  | Name in the library. A translation key.                                                                                                                                                                                                       |
| `icon`   | Icon in the library.                                                                                                                                                                                                                          |
| `w`, `h` | Default size, in half buttons. `w=2, h=2` is one button.                                                                                                                                                                                      |
| `fields` | Settings of the widget, shown when it's selected. Values arrive as `w.<key>`.                                                                                                                                                                 |
| `may`    | The actions `run()` may call from this widget, as full ids. The server refuses any other. Without `may`, the widget can call every action of its plugin. Declare it.                                                                          |
| `needs`  | Keys of plugin settings this widget can't work without, for example `["token"]`. When one is empty, adding the widget opens a short setup window with those settings. They also show in the widget's settings, at the top while one is empty. |

A plugin that reads what its widgets ask for (a repository, a calendar, a board) iterates them with `self.deck_widgets("repo")`, which yields the widget dicts of that type placed on any page.

## The widget API

`widget.js` is an ES module, served at `/ext/<id>/widget.js` and loaded with the page. `widget.css` is loaded alongside it.

```js
const { html, hooks, state, registerWidget, run, Key, t } = window.DashHub;
```

| Name                                                        | Meaning                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| ----------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `registerWidget(type, Component)`                           | Registers a widget. The component gets `{ w }`, the widget as saved: `id`, `type`, `x`, `y`, `w`, `h` and its field values.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| `html`                                                      | [htm](https://github.com/developit/htm) bound to Preact: `` html`<div class="x">${value}</div>` ``.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                           |
| `h`                                                         | Preact's `h`, for those who prefer it to `html`.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| `hooks`                                                     | `preact/hooks`: `useState`, `useEffect`, `useRef`, `useMemo`…                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| `state`                                                     | Signal of the whole live state. Read `state.value` in a component to redraw it on change.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| `live`                                                      | The same readings, read the same way (`live.value`, `live.peek()`), but a component is redrawn only when a key it read while drawing changes, and about every 20 seconds for labels such as "5 min ago". New in 0.4.8: take it with `const { live: state = window.DashHub.state } = window.DashHub;`, which keeps `state` in an older version.                                                                                                                                                                                                                                                                                                                |
| `deck`                                                      | Signal of the deck: pages, widgets, theme.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| `editing`                                                   | Signal, `true` while the page is shown in the editor. Skip side effects then.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| `ambient`                                                   | Signal of the color that tints the whole Hub (the media plugin sets it from the cover art), or `null`. A widget may set it.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| `effect(fn)`                                                | Runs `fn` now and again whenever a signal it reads changes, outside any component. Returns a function that stops it.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                          |
| `run(w, action, params)`                                    | Runs one of the actions listed in the widget's `may`. Errors show on the screen.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| `t(key, values)`                                            | Translates a key. Call it inside the component.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| `locale()`                                                  | Locale code for `Intl` and `toLocale…String`, such as `"en-US"`.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| `now()`                                                     | Current time in seconds, corrected to the PC's clock.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| `openSheet(Component, props)`                               | Opens a full-screen sheet over the pages. The component gets `props` and `close`.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| `closeSheet()`                                              | Closes it.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| `registerOpener(pluginId, fn)`                              | What a tap on one of this plugin's notifications does. `fn` gets the `open` value given to `self.notify`, for example to call `openSheet`.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| `openNotification(n)`                                       | Runs the opener of a notification from the `notifications` state. Returns `false` when it has none.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                           |
| `keyboard({ value, label, multiline })`                     | Opens the on-screen keyboard over everything, in the layout chosen in DashHub's general settings. Returns a promise with the text, or `null` if the person closed it without validating.                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| `numpad({ value, label, unit, min, max, decimals })`        | Opens a large number pad over everything, for a target such as an altitude or a temperature. The first key replaces the shown value. OK stays off while the number is outside `min` and `max`. `decimals` (0 by default) allows a decimal point, and a negative `min` adds a ± key. Returns a promise with the number, or `null` if the person closed it. New in 0.2.9: check `window.DashHub.numpad` before using it.                                                                                                                                                                                                                                        |
| `sound(name)`                                               | Plays a built-in sound on this screen, such as the value of a `sound` field. Does nothing for an empty name. New in 0.3.0: check `window.DashHub.sound` before using it.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| `useCoverGrid(count, { ratio, min, ideal, scroll, cover })` | Hook that sizes a CSS grid of covers to its widget. Returns `[ref, style]` to put on the grid element (`display: grid`, with a `gap`). When all `count` items fit at `min` px wide or more, they fill the space, centred. Otherwise the grid scrolls: `scroll` `"vertical"` (default) fills the width with columns, `"horizontal"` fills the height with rows. `ratio` is a cover's height over its width (1 by default), `ideal` the width aimed for when scrolling (130), `cover` a selector for the cover inside each item, so that the text under it is counted. Sizes follow the text size setting. Check `window.DashHub.useCoverGrid` before using it. |
| `lookup(state, path, params)`                               | Reads a state path after replacing each `{key}` with `params[key]` (`{key\|lower}` lowercases it). Pass the widget as `params`.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| `resolve(state, path)`                                      | Reads a state path.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                           |
| `render(text, state)`                                       | Replaces each `{path}` in a text with its value.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| `test(state, path, op, value)`                              | Evaluates one condition, with the operators described in [LOGIC.md](LOGIC.md#conditions).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |

### Components

| Component   | Props                                                                                                                                                                                                                                                                    |
| ----------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `Key`       | The core touch key. `label` (accessible name, required), `onPress`, `onHold`, `onDouble`, `holdMs`, `active`, `background`, `class`, children.                                                                                                                           |
| `Icon`      | `name`, `size`.                                                                                                                                                                                                                                                          |
| `Bar`       | A labelled meter: `label`, `text`, `short` (shorter text for narrow tiles), `ratio` (0 to 1), `alert` (ratio that turns it red, 0.85 by default).                                                                                                                        |
| `Empty`     | Placeholder for a widget with nothing to show: `icon`, `title`, `hint`.                                                                                                                                                                                                  |
| `Approval`  | The core approval card used by the AI agents plugin.                                                                                                                                                                                                                     |
| `TextField` | A text field that opens the on-screen keyboard on screens with no keyboard, such as the Nest Hub, and works as a normal field elsewhere. `value`, `onInput(text)` (gets the text, not an event), `label`, `placeholder`, `multiline`, `rows`, `disabled`, `class`, `id`. |
| `Feed`      | A list of timed entries, newest first: `items` (the `<id>_feed` state) and `empty` (`{icon, title, hint}` shown when there is none).                                                                                                                                     |

### Style

| Variable                  | Use                                |
| ------------------------- | ---------------------------------- |
| `--tile`                  | Tile background                    |
| `--raise`                 | Raised surface inside a tile       |
| `--line`                  | Borders and dividers               |
| `--text`, `--text-2`      | Main and secondary text            |
| `--accent`, `--accent-hi` | Accent color and its brighter form |
| `--on-accent`             | Text on the accent color           |
| `--ease`                  | Standard easing curve              |

Each tile is a CSS container: `@container (max-width: 200px) { … }` adapts a widget to its size. The sheet layout uses the classes `sheet-body`, `sheet-title` and `sheet-sub`.

### Text that fits

Text must adapt to the tile instead of being cut with an ellipsis. Put `data-fit` on any one-line value, number or short title that must never be cut: its font shrinks until the text fits, down to 45% of the stylesheet size. `data-fit="0.8"` sets a higher floor, for labels. The element needs `white-space: nowrap; overflow: hidden; min-width: 0` and a width that comes from its parent (a block, or a flex item with `min-width: 0`, never `flex: none`). Labels, buttons and captions wrap instead: `white-space: normal; overflow-wrap: break-word; text-wrap: balance`, with a 2-line `-webkit-line-clamp` only where the height is fixed. Keep `text-overflow: ellipsis` for unbounded user text in fixed rows, like usernames or file names.

## Shared code

`plugins/_shared` holds code that several extensions use. The screens load every `.js` file there before any extension's `widget.js`, and every `.css` file. Its texts live in `plugins/_shared/locales`, with keys that start with `shared.`. They work in `t()` and as field labels in any extension.

A shared script attaches what it offers to `window.DashHub`. It must not use `import`: the public demo loads these files one by one.

### The media player

`plugins/_shared/player.js` draws the player and the lyrics for any source of music.

```python
from dashhub.api import LYRICS_COLORS, LYRICS_STYLE, player

widgets = [player("radio.player", "radio.player")]
```

`player(type, label, icon="music", fields=(), may=(), designs=None)` declares the widget with the player's settings (layout, progress bar, full screen, lyrics style, colors behind the dynamic lyrics). `designs` limits the layouts offered, for example `["ambient", "classic", "minimal", "bar", "art"]` for a service whose artwork must not be cropped. The layouts are `ambient`, `vinyl`, `classic`, `cover`, `minimal`, `bar`, `art`, `sleeve`, `ring`, `cassette`, `polaroid`, `poster` and `ticket`, the last six new after 0.4.8. New after 0.3.6.

```js
const { player, state, t } = window.DashHub;

player.register("radio.player", {
	read: (w) => ({ has, title, artist, playing, pos, dur, at, app }),
	art: (m, w) => "/p/radio/art",
	actions: { toggle: "radio.toggle", next: "radio.next", prev: "radio.prev", seek: "radio.seek" },
	params: (w) => ({ station: w.station }),
	lyrics: (m) => "/p/media/lyrics?" + new URLSearchParams({ title: m.title, artist: m.artist, dur: m.dur }),
	hint: (big) => t("radio.play_something"),
});
```

| Key               | Meaning                                                                                                                                                              |
| ----------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `read(w)`         | What is playing. `pos` and `dur` are seconds, `at` is the time `pos` was measured at (`now()` scale), `app` names the app that plays.                                |
| `art(m, w)`       | Address of the cover.                                                                                                                                                |
| `actions`         | The plugin's actions for play or pause, next, previous and seek. Seek gets `pos` in seconds.                                                                         |
| `params(w, name)` | Optional. Parameters sent with every action. `name` is `toggle`, `next`, `prev` or `seek`.                                                                           |
| `lyrics(m)`       | Optional. Address that returns the lyrics. The media plugin's route looks up any track by `title`, `artist` and `dur`.                                               |
| `hint(big)`       | Optional. Text shown when nothing plays. `big` is true in the full-screen player.                                                                                    |
| `id`              | Optional. Adds the class `src-<id>` to the player, so the plugin's CSS can style it.                                                                                 |
| `design(w)`       | Optional. The layout to draw, when the plugin maps old or forbidden layouts to others.                                                                               |
| `buttons(m, w)`   | Optional. The extra buttons, in place of the ones from `player.extend`. Same shape, plus `onClick` and `disabled`.                                                   |
| `details(m, w)`   | Optional. A short line under the artist, such as the album or what plays next.                                                                                       |
| `panels(m, w)`    | Optional. Tabs beside the lyrics in the full-screen player: a list of `{ id, label, icon, render }`.                                                                 |
| `badge`           | Optional. A component drawn over the player, also while nothing plays and in full screen, with `{ w, m }`. For a status such as an exhausted quota. New after 0.3.6. |
| `empty(w)`        | Optional. What to draw in place of "Nothing playing", such as a button that connects the app. Return `null` for the usual text. New after 0.5.1.                     |

`m.can`, when the source sets it, turns off buttons: `{ prev: false }` disables previous, `{ seek: false }` hides the progress bar. These keys are new after 0.3.6.

`player.registerLyrics(type, source)` registers a lyrics-only widget for the same source.

`player.extend((m, w) => buttons)` adds buttons to every player, the media plugin's included. Return `null` when the track isn't yours (check `m.app`), or a list of `{ icon, label, active, badge, action, params }`. The plugin that owns `action` must list the widget types it extends in `extends`. The Spotify plugin adds shuffle, repeat and like this way when the music comes from Spotify.

### The streaming widgets

`plugins/_shared/studio.js` draws the widgets the OBS and Streamlabs plugins share: scene grid, status card, audio mixer, monitor and history.

```js
const { studio, t } = window.DashHub;

studio.register("obs", {
	monitor: true,
	off: (s) => ({ title: t("obs.not_connected"), hint: t("obs.not_connected_hint") }),
	feed: (s) => ({ icon: "list", title: t("obs.nothing_yet") }),
});
```

It registers `<id>.scenes`, `<id>.status`, `<id>.mixer` and `<id>.events`, plus `<id>.monitor` when `monitor` is true. The plugin declares those widgets itself. `off(s)` gives the empty state shown while the app isn't connected, `feed(s)` the one of an empty history.

The widgets read the plugin's state: `<id>` (`connected`, `scenes`, `scene`, `streaming`, `recording`, `paused`, `mixer`, `volume`, `muted`), `<id>_stats`, `<id>_time` (`stream` and `record` as text) and `<id>_feed`. They run the plugin's `scene`, `mute` and `set_volume` actions. The monitor fetches a picture from the plugin's `shot` route, and the mixer reads `levels` when the state has `meters`.

## Icons

Icon names come from the core set, in `apps/ui/src/core/remix.ts`:

`home grid mic mic-wave mic-off headphones headphones-off volume volume-off play pause next prev music gamepad chat discord phone-off lock sliders plug bell clock cpu monitor memory disk app folder terminal keyboard mouse globe moon sun cloud cloud-sun rain snow fog bolt drop branch grip repeat variable note layers type puzzle star heart power camera video record broadcast user bot battery settings alert image plus minus x check trash copy chevron-up chevron-down chevron-left chevron-right bluetooth battery-charging battery-low download upload shuffle wifi speed lightbulb thermometer lock-open door shield tv speaker fire leaf gift user-add coin megaphone trophy flag eye eye-off scissors film timer pulse refresh swap stop group send list map-pin rocket chart cart key window sparkle search webcam screenshot bookmark windy snowflake garage sofa water siren walk`

To add one, map a name to a [Remix Icon](https://remixicon.com) in `NAMES` in `apps/ui/scripts/icons.mjs`, then run `node scripts/icons.mjs` in `web/` (after `pnpm install`) to regenerate `remix.ts`.

## HTTP endpoints

| Path                  | Serves                                                                                     |
| --------------------- | ------------------------------------------------------------------------------------------ |
| `/p/<id>/<name>`      | The plugin's routes, any method.                                                           |
| `/ext/<id>/<file>`    | Files at the root of the plugin folder: `.js`, `.css`, `.svg`, `.png`, `.webp`.            |
| `/ext/_shared/<file>` | Files of `plugins/_shared`, served whatever extensions are on.                             |
| `/api/manifest`       | What the editor and the screens know about every plugin, translated. Useful for debugging. |

Every request goes through the access rules: the PC itself, the Cast device and the devices the user allowed. View-only devices can only `GET`. Plugin routes don't check anything else, so a route meant for the PC alone has to check `request.remote` itself.

## API changes

[`plugin-api-breaks.json`](plugin-api-breaks.json) lists the DashHub versions that changed this API in a way that breaks existing plugins, each with a one-line summary. A release whose `dashhub.json` names a version on one side of such a change is treated as unfit for a DashHub on the other side. The marketplace and the editor warn before installing it.
