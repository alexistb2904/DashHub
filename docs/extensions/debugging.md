---
title: Debugging and good practices
description: Find why an extension fails, and rules that keep it fast and safe.
order: 100
---

# Debugging and good practices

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
