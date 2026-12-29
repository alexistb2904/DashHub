---
title: Actions, controls and presets
description: The decorators that declare actions and sliders, and the ready-made buttons.
order: 30
---

# Actions, controls and presets

```python
@action(id, label, fields=(), active=None, icon=None, short=None, icon_on=None, hidden=False, select=False, keywords=(), section=None, guess=True)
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

An exception shows `"<label>: <message>"` on the screen that ran the action. Raise a `RuntimeError` or a `ValueError` for a message you wrote. The message of an `OSError` (a missing file, a refused connection, a timeout) goes to the log, and the screen shows a general sentence instead, such as "no answer".

## `@control`

```python
@control(id, label, fields=(), value=None, muted=None, tap=None, icon=None, pool=None, section=None)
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

`label` is a translation key. A preset whose dictionary has `"hidden": True`, as in `{**button(...), "hidden": True}`, stays out of the library, which is useful when a widget setting already reaches it.

`section` groups items under a heading inside the plugin's category, for example `section="OpenRGB"` in the Lights extension. It is a plain name or a translation key, and `@action`, `@control` and widget declarations take it too. `keywords` adds words that find this item in the searches. `section` is new after 0.4.8.
