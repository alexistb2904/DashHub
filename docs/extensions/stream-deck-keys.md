---
title: Draw a widget on Stream Deck keys
description: Describe how a widget of your extension looks and reacts on a Stream Deck.
order: 60
---

# Draw a widget on Stream Deck keys

On a Stream Deck page, DashHub draws each widget itself as small key pictures. A widget your plugin doesn't describe shows its icon and its name, and does nothing when pressed. To do better, add a `stream_deck` method and say how well it works:

```python
from dashhub import keyart

class Counter(Plugin):
    stream_deck_support = {"counter.big": "keys"}

    def stream_deck(self, w, wide, high):
        total = (self.host.state.get("counter") or {}).get("total", 0)
        return {"faces": [keyart.big(str(total), "Total"),
                          {"t": "icon", "icon": "plus", "do": [{"do": "counter.add", "step": 1}]}]}
```

- `wide` and `high` count keys, not half buttons. A widget on the touch strip of a Stream Deck + gets one row of keys, twice as wide.
- `stream_deck` returns `{"faces": [...]}`, one face per key, left to right and then top to bottom. A face can also give its own spot with `"at": [column, row]`. Keys without a face stay dark. Return `None` to fall back to the icon and the name.
- It runs every time the keys are drawn, about once a second. Read `self.host.state` and the widget's own settings `w`, and never wait on the network there.
- `stream_deck_support` says what the editor shows next to the widget: `"full"`, `"keys"` (each key does its own job), `"simple"` (it shows, with fewer details), or nothing (not interactive).
- A list the user can act on may be longer than its keys: return every row and add `"more": True`. The last key then turns to the next rows. On a single key, a long press does, or a double press when the key has a `slide`.
- Add `"body"` to draw a bar, a curve or bars across all the keys after the first: `{"t": "bar", "ratio": 0.4}`, `{"t": "plot", "series": [[1, 4, 2]]}`, `{"t": "bars", "values": [3, 5, 1]}`.

The faces, by `t`:

| `t` | Shows | Keys |
| --- | --- | --- |
| `big` | A short text, as large as it fits | `text`, `top` (small text above), `icon` (small icon above), `foot` (small text below), `bar` (0 to 1, a bar at the bottom), `tone` (`up` or `down` colours the foot) |
| `words` | A longer text, on several lines | `text`, `top`, `icon` |
| `icon` | One icon | `icon`, `foot` |
| `ring` | A level as a ring | `ratio` (0 to 1), `text` or `icon` inside, `foot` |
| `cover` | A picture | `src` (from `keyart.image(url)`), `icon` until it's there, `over` (an icon over the picture), `round` (a round picture, for people), `foot`, `live` (a green edge), `badge` (a small red icon) |
| `donut` | Shares of a whole | `shares` (they add up to 1), `hole`, `text` |

Any face also takes `off` (greyed out), `alert` (turns a `bar`, a `ring` or a `big` text red), `fill` (`"on"` for the accent colour, or a colour), `color` (a series number for its bar or ring) and `do`, the list of actions a press runs, as in a button: `[{"do": "counter.add", "step": 1}]`. For an action that is hard to undo, add `"confirm": "stop"`: the first press turns the key into a question with that icon, and a second press within four seconds runs `do`.

A key has no menu and no slider, so a face can give its other jobs to the way it is pressed:

| Key | What it does |
| --- | --- |
| `double` | A list of actions, run by a double press. `do` then waits a moment to be sure |
| `hold` | A list of actions, run by a long press |
| `slide` | A level to set: `{"at": 0.6, "do": {"do": "lamp.set", "lamp": "desk"}, "key": "percent", "most": 100}`. A long press turns the keys into a level (minus, plus and ready-made steps), and a dial under the item turns it. DashHub runs `do` with the level, from 0 to `most`, in `key` |

Use `hold` or `slide`, not both. On one key, fold the commands that have no key of their own into the press: a player plays on a press, skips on a double press and goes back on a long one. The player, the light and the mixer faces of the bundled extensions do so.

`keyart` also gives `say(text, keys)`, which splits a text over a number of keys, `image(url)`, which fetches a picture in the background, `span(seconds)` for a duration such as 3:07, and `fmt(number, how, unit)` for numbers.
