---
title: The Plugin class
description: Every attribute, method and helper of the Python class an extension inherits from.
order: 10
---

# The Plugin class

Everything a plugin can use on the Python side (`dashhub.api`). For `widget.js`, see [the widget API](widget-api.md#the-widget-api). For a walkthrough, read [Write your first extension](../extensions/first-extension.md) first.

## `Plugin`

```python
from dashhub.api import Plugin, action, control, field, button, preset, slider
```

Subclass `Plugin` in `plugin.py`. In `plugins/`, every subclass defined in that file is loaded as a separate plugin. In `extensions/`, only the one whose `id` is the name of the folder is.

### Class attributes

| Attribute | Default | Meaning |
| --- | --- | --- |
| `id` | `""` | Short unique identifier. Prefixes actions, controls, state, widget types and translation keys. |
| `name` | `""` | Name shown in the editor. A translation key. |
| `description` | `""` | One sentence shown under the name in **Extensions**. A translation key. |
| `icon` | `"puzzle"` | Icon name from the core icon set (see [Icons](icons.md)). |
| `interval` | `None` | Seconds between two `poll()` calls. `None` turns polling off. |
| `always` | `False` | `True` polls even when no screen is connected. Not needed for automations: an enabled one that reads the plugin's state keeps it polling. |
| `on_demand` | `False` | `True` polls only while something uses the plugin: a widget, an automation, a sequence, a profile or a template that names its id, state keys or actions. A plugin the user never uses stays idle, and polling starts within a second or two of the first use. Leave it off when the plugin must watch for events by itself, such as notifications or a low battery warning. |
| `scope` | `"local"` | `"network"` when the plugin only needs the network (an online API, a device on the LAN, feeds, pings), so a DashHub Server can run it once for every screen. On a server it then starts only while the pages use it, or for a while after one of its actions, data routes or settings is used, unless `always` is set. The first use there turns an `opt_in` plugin on, unless an admin turned it off. `"local"` when it needs the machine it runs on (apps, files, audio, hardware), or when its sign-in returns to `127.0.0.1`. |
| `reads` | `None` | Ids of other plugins this plugin needs polled while it is in use, for example `("sonar",)`. `("*",)` keeps every plugin polling. Only needed with `on_demand` on a plugin that reads another plugin's state. An installed extension that reads only its own state sets `reads = ()` and reads it by name (`state.value.<id>`), otherwise it can keep every plugin polling. |
| `opt_in` | `False` | `True` keeps the plugin off until the user turns it on in **Extensions**. Use it when the plugin reaches a service or a device by itself (a sign-in, a discovery request, a connection that retries). |
| `category` | `None` | Id of another plugin, for example `"lights"`. The plugin becomes a sub-category of it: its library items and actions are listed there under the plugin's name, and it sits next to it in **Extensions**. Defaults to its own id. |
| `keywords` | `()` | Names people may search for, such as the products and brands the plugin covers: `["Govee", "OpenRGB"]`. The searches of the editor find the plugin and its items with them, even with a typo or a missing space. A keyword that is a translation key is translated. New after 0.4.8. |
| `system` | `False` | Lists the plugin with DashHub's own extensions in the Extensions dialog, even when it is off. It keeps its switch. |
| `extends` | `()` | Widget types of other plugins that may run this plugin's actions, for example `["media.player"]`. Needed when the plugin adds buttons to another plugin's widget. |
| `settings` | `()` | List of `field()`s shown in **Extensions**. Values arrive in `self.config`. |
| `widgets` | `()` | Widgets drawn by `widget.js`. See [Widget declarations](widget-api.md#widget-declarations). |
| `presets` | `()` | Ready-made library items, made with `button()`, `slider()` and `preset()`. |
| `private_storage` | `False` | `True` stops other plugins from reading this plugin's keys with `storage.of()`. See [Storage](storage.md). |
| `experimental` | `False` | `True` shows an **Experimental** tag next to the name in **Extensions** and a line in its settings. New after 0.4.7. |
| `setup_help` | `None` | Translation key of a short text that says what to do before the plugin works, for example where to create a token. It is shown, with the settings the widget still needs, when someone adds one of the plugin's widgets. |
| `retired` | `()` | Setting keys the plugin no longer has, such as a secret it stopped needing. DashHub erases them from the plugin's saved settings when it loads, even while the plugin is off. |
| `private_state` | `False` | `True` keeps this plugin's published state out of remote screen events, including paired devices with control. If adding a separate route for aggregate data, authorize and redact it separately. |
| `shown_only` | `False` | `True` when only screens use what the plugin publishes: while every open page is hidden, it is polled every 12 seconds at most. |
| `vision_zones` | `{}` | Screen regions the owner draws for this plugin. See [Local Vision](vision.md#named-regions-for-extensions). |
| `credits` | `()` | List of `(name, url)` pairs, shown under **Credits** on the plugin's page. |

### Methods to override

All are optional.

| Method | Returns | Called |
| --- | --- | --- |
| `async start()` | – | When DashHub starts, or when the plugin is turned on. If it raises, the plugin stays off. |
| `async stop()` | – | When DashHub stops, or when the plugin is turned off. Exceptions are ignored. |
| `async poll()` | `dict` or `None` | Every `interval` seconds while a screen is connected or an enabled automation reads its state (or always, with `always`), after every button press, and after `refresh()`. A returned value replaces the plugin's state. |
| `wanted()` | `bool` | With `on_demand`, return `True` to keep polling for a reason the deck can't show, such as a setting that drives an ambient effect. The default returns `False`. |
| `watching()` | list of words | While `wanted()` is true, the state words this extension reads by itself, such as `["system", "gpu_temp"]`, so the values it sends elsewhere stay computed as if a screen showed them. The default returns nothing. |
| `shortcuts()` | list of `(keys, action id)` | Keyboard shortcuts that run an action of this extension from any app. Read the keys from a `keys` setting that is empty by default. New after 0.4.8. |
| `screen_moved(old, new)` | – | When a screen changes address, and its name with it, for a plugin that keeps a value per screen. |
| `async configure()` | – | After the user saves the settings, before the next poll. |
| `status()` | `str`, `(level, text)`, `(level, text, setting_key)` or `None` | When the editor lists the plugin. The default returns `self.error`. `level` is `"ok"`, `"warn"` or `"error"`: the editor shows a colored dot in the list and a colored status in the plugin's page, and with `setting_key` it also shows `text` under that setting when the level is `"error"`. A plain string has no level, as before. |
| `routes()` | list of `(method, name, handler)` | Once per request to `/p/<id>/<name>`. `handler` is `async def handler(request) -> aiohttp.web.Response`. |
| `redact(key, value)` | the value to send | Before a state change goes to a view-only screen. `key` is `<id>` or `<id>_<part>`. Return a copy without what such a screen shouldn't see (a command, a path, a log). The default returns `value` unchanged. |
| `hide_commands(key, value)` | the value to send | Before a state change goes to a screen whose owner turned off **Show agent commands**, and to any device that isn't paired. Return a copy without the text of what the plugin runs (a command, a typed text, a script), and keep the status, the time and the result. It runs after `redact()` on view-only screens, never on the PC itself, and it can't give back anything `redact()` removed. The default returns `value` unchanged, so existing plugins don't need it. |
| `speakers()` | list of `{"value", "label"}`, optional `"icon"` | When the editor lists the places a sound can play. See [Sound](sound.md). |
| `async play_sound(speaker, url)` | – | When a **Play a sound** action picks one of this plugin's speakers. See [Sound](sound.md). |
| `async wallpapers(monitors)` | dict | When the editor shows the desktop of this PC, for an extension that draws its own wallpaper over the system's. Returns `{monitor id: {"path": picture, "position": "fill" or "span"}}`. Answer at once: draw slow pictures in a task, then call `self.host.desktop.tell_editor()`. New after 0.5.4. |

### Attributes and helpers

| Name | Meaning |
| --- | --- |
| `self.config` | Dictionary of settings values: the defaults, overridden by what the user saved. |
| `self.error` | Message of the last exception raised by `start()` or `poll()`, or `None`. |
| `self.folder` | `pathlib.Path` of the plugin folder. |
| `self.host` | The host. `self.host.state` holds the live state of every plugin. Treat it as read-only. |
| `self.http` | Shared `aiohttp.ClientSession`, 8-second total timeout. |
| `await read_capped(r, limit)` | From `dashhub.api`: the whole body of an `aiohttp` response or request, or a little more than `limit` bytes when it is longer, so check `len(body) > limit`. Use it instead of `r.content.read(n)`, which returns only the first chunk that arrived. |
| `self.data_dir` | `pathlib.Path` of a folder for files, shared by every plugin. Prefix your file names with the plugin id. |
| `self.storage` | The plugin's own database, kept across restarts and updates of the plugin. See [Storage](storage.md). |
| `self.publish(state, part=None)` | Sets the plugin's state, published as `<id>`, or as `<id>_<part>` with `part`. Sent to screens only when it changed. |
| `self.refresh()` | Wakes `poll()` now instead of at the next interval. |
| `self.deck_widgets(*types)` | The plugin's widgets placed on any page, as dictionaries. With types, such as `"repo"`, only those. |
| `self.vision` | Reads values from the screen. See [Local Vision](vision.md). |
| `self.notify(title, body="", app=None, sticky=False, until=None, open=None, page=None, actions=None, kind=None, safe=None)` | Shows a banner on the screens. `app` defaults to the plugin's name. `sticky` keeps it up longer. `until` is a state path such as `"agents.attention"`: the banner closes as soon as that value turns false or zero. `page`, `actions` and `open` say what a tap does, on the banner or in the Notifications widget: `page` shows that deck page, `actions` runs these actions on the PC (a list like a button's), and `open` is any JSON value passed to the function the plugin gave `registerOpener`. `safe` is the body shown instead of `body` on screens that don't show commands (for example the project name without the command). Without it, the banner is shown as is. `kind` says what the banner is about, so the hub can play the sound the user picked for it: `"attention"` (someone waits for the user, like a permission request), `"done"` (a task finished) or `"error"`. Leave it out for any other news. Pass everything after `sticky` by name. |
| `self.record(icon, title, body="", banner=True)` | Adds an entry to the plugin's feed, published as `<id>_feed` (the last 30, each `{id, icon, title, body, time}`). With `banner`, also shows it as a banner on the screens. Draw the feed with the `Feed` component. |
| `self.t(key, **values)` | Translates a key from the plugin's `locales/`, replacing each `{name}` with the matching value. |
