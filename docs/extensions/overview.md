---
title: How extensions work
description: What an extension can do, where DashHub looks for them, and how one can depend on the system.
order: 10
---

# How extensions work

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

This guide walks through a plugin from start to finish. [The Plugin class](../reference/plugin-class.md) has the complete reference.

## Where plugins live

DashHub loads plugins from two places:

| Folder                           | Used for                                                     |
| -------------------------------- | ------------------------------------------------------------ |
| `plugins/` in the repository     | built-in plugins, and your own while you develop from source |
| `extensions/` in the data folder | plugins added to an installed DashHub, without rebuilding it |

The data folder is `%APPDATA%\com.dashhub.desktop` on Windows, `~/.local/share/com.dashhub.desktop` on Linux and `~/Library/Application Support/com.dashhub.desktop` on macOS. When you run the server from source, it is `data/` at the root of the repository, unless `DASHHUB_DATA` points elsewhere.

A folder in `extensions/` holds one plugin, whose id is the name of the folder. A built-in folder can hold several: `plugins/game_launcher/` has the game library and one plugin per launcher.

If both places hold a folder with the same name, the one in `plugins/` wins. Restart DashHub (tray icon → Restart the server) after you add or change a plugin's Python code. Changes to `widget.js` and `widget.css` only need a page reload.

## Platform-specific plugins

If importing `plugin.py` raises an error, DashHub skips the plugin, writes `Extension <folder> failed to load:` with the traceback to the log, and goes on with the others. Import platform-only modules at the top of the file, and the plugin stays away on other systems:

```python
import sys

if sys.platform != "win32":
    raise ImportError("Windows only")
```

For a plugin that works everywhere with a different backend per system, pick the backend in `start()`. `plugins/media/` (GSMTC on Windows, MPRIS on Linux) is an example.
