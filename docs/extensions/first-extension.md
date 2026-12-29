---
title: Write your first extension
description: What an extension is made of, a small one in Python to write step by step, and the template.
order: 10
---

# Write your first extension

An extension adds things to DashHub: state that screens can show, actions that buttons can run, sliders, and widgets of its own. Every integration in DashHub (Discord, media, weather, AI agents…) is one, and yours works the same way. The code and these pages also call it a **plugin**: it is the same thing.

It is a folder with a Python file. DashHub finds it at startup; there is nothing to register anywhere else.

```
my_plugin/
  plugin.py          required: the logic
  locales/en.json    the text, in English (required)
  locales/fr.json    the same keys in French (optional)
  widget.js          optional: your own widgets
  widget.css         optional: their style
```

Many plugins only need `plugin.py` and their locales. The core widgets (button, value, gauge, graph, slider) can already show any state a plugin publishes and run any of its actions.

## Write a counter

1. Create a folder named `counter`. The name must be the same as the id of the plugin.

    - In an installed DashHub, put it in `extensions/`, in the data folder.
    - In a checkout of the repository, put it in `plugins/`.

    The data folder is `%APPDATA%\com.dashhub.desktop` on Windows, `~/.local/share/com.dashhub.desktop` on Linux and `~/Library/Application Support/com.dashhub.desktop` on macOS. When you run the server from source, it is `data/` at the root of the repository, unless `DASHHUB_DATA` points elsewhere.

2. Write `counter/plugin.py`:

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

3. Write its texts in `counter/locales/en.json`:

    ```json
    {
    	"counter.name": "Counter",
    	"counter.description": "A counter that a button adds to.",
    	"counter.add_to_the_counter": "Add to the counter",
    	"counter.step": "Step"
    }
    ```

4. Restart DashHub: tray icon → **Restart the server**. Do it after each change to the Python code. Changes to `widget.js` and `widget.css` only need a page reload.

5. See it in the editor:

    - **Counter** appears in **Editor → Extensions**, where it can be turned on and off.
    - **Add to the counter** appears in the list of actions a button can run, with a **Step** field.
    - The state `counter.total` is available. A **Value** widget with the text `{counter.total}` shows it, and a button state can light up when it passes a threshold.

## If it does not show up

- Open the log: tray icon → **Open the log**. Look for `Extension counter failed to load`, followed by the error.
- Check that the folder name and the `id` in `plugin.py` are the same.
- Check that no folder of the same name exists in `plugins/`: that one wins.

[Debugging and good practices](debugging.md) goes further.

## The id

`id` is short, lowercase and unique. It prefixes everything the plugin exposes:

- actions and controls: `counter.add`
- state: `counter.total`
- widget types: `counter.big`
- translation keys: `counter.name`

A folder in `extensions/` holds one plugin, whose id is the name of the folder. A built-in folder can hold several: `plugins/game_launcher/` has the game library and one plugin per launcher.

## The template and the examples

The [examples](https://github.com/alexistb2904/DashHub/blob/main/examples/README.md) have one short extension per subject: an action and a value, a widget, a web service, a music player.

[`plugins/_template/`](https://github.com/alexistb2904/DashHub/tree/main/plugins/_template/) is a working plugin that uses every feature: settings, polling, actions, a lit on/off button, a slider, ready-made buttons, an HTTP route, a custom widget and the 16 languages of DashHub. Copy it and rename it:

```sh
cp -r plugins/_template plugins/my_plugin
```

Then replace `template` with your plugin id everywhere: the `id` in `plugin.py`, the widget type, the action paths, the keys in `locales/*.json`, and the class names in `widget.js` and `widget.css`. Keep the folder name, the id and the key prefix identical.

DashHub skips folders whose name starts with `_` or `.`, which is why the template itself never appears in the app.

## Next

- [State, settings and files](state-and-settings.md): the life of an extension, and the values it shares with screens.
- [Actions, buttons and sliders](actions-and-sliders.md)
- [Your own widget](widgets.md)
- [Publish on the marketplace](publishing.md)
- [The Plugin class](../reference/plugin-class.md): the complete reference.
