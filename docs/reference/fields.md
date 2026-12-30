---
title: field()
description: Every kind of form field an extension can ask the editor to draw.
order: 20
---

# field()

```python
field(key, label, kind="text", default=None, choices=None, help=None, **extra)
```

Describes one form field, for settings, actions, controls and widgets. The editor draws it.

| Argument | Meaning |
| --- | --- |
| `key` | Name of the value: the argument name for actions, the `self.config` key for settings, `w.<key>` for widgets. |
| `label` | Label. A translation key. |
| `kind` | Type of control, see below. |
| `default` | Initial value. |
| `unset` | What a widget saved before this field existed keeps doing, when that is not `default`. A widget added from now on gets `default`. New after 0.5.8. |
| `choices` | For `select` and `multi`: a list of `[value, label]` pairs. A bare value is used as its own label. In a `select`, `custom=True` also lets the user type a value, and `[value, label, group]` puts the option under a group heading (a translation key). |
| `help` | Hint under the field. A translation key. |
| `quick=True` | Settings only: also show the field in the settings of the plugin's widgets, for a setting that is neither required nor in a widget's `needs`. The value stays the plugin's: changing it there changes it in **Extensions** too. |
| `when="key"` | Show the field only while the switch with that key is on. `when="key=a\|b"` shows it while that field is `a` or `b`. New after 0.3.6. |
| `advanced=True` | Fold the field into an **Advanced options** section. |
| `required=True` | Settings only: the plugin does nothing useful while this is empty. The editor asks for it when a widget of the plugin is added, and shows it in the settings of each widget of the plugin that has no `needs`. |
| `setup=True` | Settings only: also show this optional field alongside the missing settings in the widget setup dialog and in the widget's settings. |

## Kinds

| `kind` | Control | Value |
| --- | --- | --- |
| `text` | One-line text | `str` |
| `textarea` | Multi-line text | `str` |
| `template` | Text with a button that inserts a live value, such as `{system.cpu}`. Fields named `text`, `title`, `body` or `value` get it by themselves. | `str` |
| `code` | Monospace text with keyboard indenting, and a button that opens it in a large editor with an HTML formatter and, for a widget field, a live preview of the widget. New after 0.3.6. | `str` |
| `number` | Number | `int`, `float` or `None` |
| `datetime` | Date and time, in the editor's time zone. New after 0.4.2. | milliseconds since 1970, or `None` |
| `bool` | Switch | `bool` |
| `select` | Dropdown of `choices`. `sets={value: {field: value}}` fills other fields when a value is picked, and changing one of them by hand sets the select to `custom`, so list that choice too (new after 0.4.7) | the chosen value |
| `variant` | The same `choices` as cards, for a style or a layout. | the chosen value |
| `multi` | Toggle chips of `choices` | `list` of values |
| `order` | Every one of `choices`, in an order the user sets with up and down buttons. New after 0.5.3. | `list` of values |
| `list` | List of free texts. `source` is a state path that holds suggestions. | `list[str]` |
| `entries` | Rows of free texts with add and remove buttons, one input per column. `choices` names the columns as `[[key, label], …]`, `name` and `url` by default. A plain string kept from an older `list` value is split on `\|`. New after 0.4.0. | `list` of `{key: str}` |
| `link` | Button that opens `url`, one of the plugin's pages, in a new tab. It holds no value. New after 0.5.3. | none |
| `secret` | Password. Never sent back to the browser. Saving it empty keeps the stored value. | `str` |
| `keys` | Keyboard shortcut, with a button to record it | `str`, such as `"ctrl+shift+m"` |
| `app` | An installed app | `str` |
| `process` | A running process, or free text | `str` |
| `path` | A state path, with suggestions and its current value | `str` |
| `paths` | Several state paths, picked from every variable with its current value, or typed. New after 0.3.6. | `list[str]` |
| `page` | One of the user's pages, or next / previous | page id, `"next"` or `"prev"` |
| `icon` | An icon from the core set | `str` |
| `sound` | One of the built-in sounds, or none, with a button to hear it. Play it on the screen with `window.DashHub.sound(name)`. New in 0.3.0. | the sound name, or `""` for none |
| `bgcolor` | Background color swatches, with a free color | CSS color |
| `inkcolor` | The same for a text or an icon. | CSS color |
| `palette` | The palettes of the charts, or colors the user picks. Read it with [`DashHub.colorOf`](widget-api.md). New after 0.5.8. | palette name, `list` of CSS colors, or `""` for the theme |
| `namecolors` | One color per name. `url` lists the names, as for `remote`. New after 0.5.8. | `list` of `{name, color}` |
| `steps` | A color from each value on. New after 0.5.8. | `list` of `{value, color}` |
| `image` | One of the photos sent to DashHub | photo name |
| `images`, `videos` | Several photos, or several videos | `list` of names |
| `folder`, `folders` | A folder of the PC, or several | path, or `list` of paths |
| `condition` | Conditions to build, as in a button's states | the condition |
| `hidden` | Nothing. The value is kept without being shown. | any |
| `range` | Slider with its value spelled out. `min`, `max` and `step` bound it; `plus`, `minus` and `zero` are the text shown for a positive, negative and zero value (`plus="s early"`). | `float` |
| `remote` | Dropdown filled by a URL, usually one of the plugin's routes. `url` may contain `{other_field}`, replaced by that field's value. The route returns `[{"value": …, "label": …}]`, with optional `group` and `icon`. `multi=True` allows several. `custom=True` also lets the user type a value that isn't in the list. An option may carry `sub`, a second line, and `sets`, the other fields it fills in when picked (`{"kind": "tizen"}`). `rescan=True` adds a **Search the network** button that asks again with `again=` in the address. `sub`, `sets` and `rescan` are new in 0.5.1. A `{query}` in the `url` turns on server-side search, see [HTTP routes](../extensions/http-routes.md). | the value, or with `multi` a list of `{"value", "label"}` |
| `installs` | Settings only: a list of what the plugin can install or turn on in other programs. A `GET` on `url`, one of the plugin's routes, returns `{"rows": [{"id", "name", "text", "path", "done", "install", "remove", "folder"}], "empty"}`: `install` and `remove` are the texts of the buttons or `None`, `folder=True` adds a folder picker, and `empty` is shown when there is nothing to list. A button sends a `POST` to the same `url` with `{"id", "do": "install"\|"remove"\|"folder", "folder"}`, which returns the new list, or a 400 whose text is the error. Both routes have to check that `request["role"]` is `"admin"`. New after 0.4.7. | none |
| `levels` | A list of sources, each with a switch and a volume from 0 to 200%. `url` is one of the plugin's routes and returns the same list as `remote`. The rows of `default` can be turned off but not removed. `single=True` keeps one row, whose source is picked in a list. `custom=True` also lets the user type a value. `icon` and `icon_off` are the icons of a row that is on or off. New after 0.4.7. | `list` of `{value, label, level, on}`, where a missing `on` means on |
| `screens` | A map of the PC's screens, each one a switch. `url` is one of the plugin's routes and returns `[{"value", "number", "label", "note", "primary", "width", "height", "area": [x, y, width, height]}]`. An empty list means the main screen. New after 0.4.8. | `list` of `str` |
| `actions` | A nested list of actions | `list` of actions |

`plus`, `minus`, `zero`, `label`, `help` and `section` are all translation keys. `section` writes a heading above the field, and `icons={"value": "icon"}` puts an icon on the cards of a `variant`. Both are new after 0.4.7. A `section` heading is not drawn for a field folded under **Advanced options**. `placeholder` is the grey text of an empty text field.

The editor knows a few more kinds, made for the widgets and the extensions that come with DashHub (`rules`, `labels`, `control`, `api`, `spot`, `devices`, `manager`, `ambient`…). They can change from one version to the next.
