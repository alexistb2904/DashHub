---
title: State, settings and files
description: The life of an extension, the values it shares with screens, its settings and its files.
order: 30
---

# State, settings and files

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

## Storing files

To keep values, use `self.storage`, see [Storage](../reference/storage.md). Use a file only for what does not fit there.

`self.data_dir` is a folder for the plugin's own files. It's shared by every plugin and also holds their settings (`<id>.json`), so prefix your file names with the plugin id and never write `<id>.json` yourself.

`self.http` is an [aiohttp](https://docs.aiohttp.org/) client session shared by every plugin, with an 8-second total timeout. Use it rather than opening your own.
