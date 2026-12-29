---
title: Translations
description: Write the texts of an extension in every language of DashHub.
order: 90
---

# Translations

DashHub is in 16 languages: `de en es fr id it ja ko nb nl pl pt ru tr uk zh`. It follows the language of the system, or the one picked in the settings. Plugin code holds no text, only keys. Each language has a `locales/<language>.json` file that maps every key to its text:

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

To add a language to the whole of DashHub, declare it in `LANGUAGES` (`apps/server/dashhub/core/i18n.py`), then add `apps/server/dashhub/locales/<language>.json`, an `apps/ui/src/i18n/<language>/` folder (one file per area, as in `en/`) and a `locales/<language>.json` for every plugin.
