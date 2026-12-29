---
title: Your first extension
description: Start from the template and write a small extension in Python.
order: 20
---

# Your first extension

## Start from the template

[`plugins/_template/`](https://github.com/alexistb2904/DashHub/tree/main/plugins/_template/) is a working plugin that uses every feature: settings, polling, actions, a lit on/off button, a slider, ready-made buttons, an HTTP route, a custom widget and the 16 languages of DashHub. Copy it and rename it:

```sh
cp -r plugins/_template plugins/my_plugin
```

Then replace `template` with your plugin id everywhere: the `id` in `plugin.py`, the widget type, the action paths, the keys in `locales/*.json`, and the class names in `widget.js` and `widget.css`. Keep the folder name, the id and the key prefix identical.

DashHub skips folders whose name starts with `_` or `.`, which is why the template itself never appears in the app.

The template shows everything at once. For something smaller, the [examples](https://github.com/alexistb2904/DashHub/blob/main/examples/README.md) have one short extension per subject: an action and a value, a widget, a web service, a music player.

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
