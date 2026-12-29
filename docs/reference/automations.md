---
title: Automations
description: How deck.json records automations, their triggers, loops and values.
order: 140
---

# Automations

This page is the JSON and the exact rules. To make one in the editor, see [Automations and sequences](../using/automations.md).

Chains that run without a button, in `deck.json`:

```json
"automations": [
  {
    "id": "a1b2c3d4", "name": "Evening stream", "enabled": true,
    "trigger": { "kind": "time", "at": "18:00", "days": [1, 2, 3, 4, 5] },
    "actions": []
  }
]
```

Triggers (`trigger.kind`):

- `time`: every day at `at` (the PC's time, 24-hour clock), only on the days in `days` (1 is Monday, 7 is Sunday, empty for every day).
- `interval`: every `every` minutes (1 to 1440), counted from when DashHub starts or the automation is turned on.
- `when`: when its conditions (`conds`, `join`) become true. They have to have been false before: staying true doesn't run it again. With `hold` (seconds), they must stay true that long first.
- `change`: each time the value at `path` changes, for example `media.title` or `system.focus`. The first value seen after startup doesn't count.
- `timer`: when a countdown timer reaches zero, or a timer set to **Until a date** reaches its date. `timer` is the widget id, empty for any timer. The PC keeps each timer's end time, so it fires even when no screen shows it. A timer that ended while DashHub was off does not fire later.
- `keys`: when a shortcut is pressed, in any app. `keys` is one key or several held together, with or without modifiers (`f8`, `ctrl+f1`, `a+e`), written like the Keyboard action writes them. `count` (1 to 9) asks for that many presses in a row, each within 0.4 s of the one before. With `hold` (seconds, 30 at most), the keys must stay down that long.
- `click`: when a mouse button is clicked, in any app. `button` is `left`, `right`, `middle`, `back` or `forward` (the two side buttons of a five-button mouse), or `button6` to `button16` on Linux and macOS. `count` and `hold` work as for `keys`, and `keys` lists what is held during the click: modifiers (`ctrl+alt`), other keys, or other buttons (`mouse:right`).
- `start`: when DashHub starts, once the plugins are ready.

Optional fields, for every trigger:

- `only`: conditions (`conds`, `join`) checked when the trigger fires. The run is skipped unless they are true.
- `cooldown`: seconds that must pass between two automatic runs.
- `also`: a list of other triggers. Any of them starts the automation. A Vision trigger can only be the first one.
- `repeat`: runs the actions in a loop. See below.
- `tell`: shows a notification when the automation runs, and for a loop when it starts and when it stops. `screens: true` shows it on every screen, or only on those in `ips`. `pc` is `toast` for a system notification, or a place on the desktop (`top-left`, `top-right`, `center`, `bottom-left`, `bottom-right`). `text` is an optional message, with values in braces.

## Loops

```json
"repeat": { "mode": "until", "pause": 0.5, "conds": [{ "path": "loop.times", "op": ">=", "value": "10" }] }
```

- `again`: the actions repeat until the trigger fires a second time. Ctrl + click can press a key over and over until the next Ctrl + click.
- `held`: they repeat while the keys or the button stay down. The round in progress always finishes, so a quick press runs the actions once.
- `until`: they repeat until the conditions are true, or until the trigger fires again. The conditions are checked after each round.

`pause` is the time between two rounds in seconds, from 0.05 to 3600. A loop also ends when an action fails, when you change or turn off the automation, and with the Stop button in the editor.

## Values of a run

Inside an automation, conditions and texts can read these. The sequences it calls can too.

| Path | Value |
| --- | --- |
| `run.time`, `run.minute` | When this run started, as `18:05` and as a minute of the day. |
| `run.seconds` | Seconds since then. |
| `run.count` | Runs since DashHub started, this one included. |
| `run.last_time`, `run.last_seconds` | When the run before started, and how many seconds ago. |
| `run.name` | The name of the automation. |
| `loop.times`, `loop.seconds` | Rounds done and seconds spent in the loop. |

The PC's own values are in [Processor, memory, disk and battery readings](../integrations/computer.md#processor-memory-disk-and-battery-readings).

An automation that is still running is never started a second time. Triggers are checked every half second by default (the speed is in **Settings → Performance**), so a `change` that flips back between two checks is missed. `keys` and `click` are not polled: they run as soon as the press arrives.

## Keyboard and mouse triggers

With `keys` and `click`, DashHub works as a macro tool: three clicks on the wheel, Ctrl + F1 or A + E together can run any list of actions. Add an `only` condition on `system.focus` to keep a macro to one app.

- DashHub listens without taking anything: the key or the click still reaches the app in front. Pick a shortcut that app doesn't use.
- Letter shortcuts follow the focused app’s layout on Windows, the active input source on macOS, and the active XKB group on X11. KDE Wayland updates shortly after KWin reports a switch. On other Wayland desktops, DashHub uses the configured default layout.
- Modifiers must match exactly. `ctrl+f1` does not run on Ctrl + Shift + F1.
- When two automations use the same press with different counts (one press and two presses, say), the shorter one waits 0.4 s to see whether the press goes on. A press used by one automation only runs at once.
- Holding a key down counts as one press.
- When several shortcuts match, the one with the most keys wins: A + E does not also run the one on E.
- A shortcut made of letters alone runs at once when they go down together, and otherwise after they have stayed down for 0.15 s. Typing fast, where two letters overlap for an instant, does not set it off.
- When the same keys have both a press and a hold, the press runs when you let go.
- Keys and clicks sent by DashHub itself (the Keyboard and Mouse actions) never trigger an automation. On Windows this covers every program that injects input, such as a remapping tool.
- Pointer movement never triggers anything. Linux and macOS do not even report it to DashHub. Windows has no way to send clicks without it, so while the mouse moves DashHub wakes about 30 times a second, checks what piled up in one read, and a click is seen at most 30 ms late.
- Windows reports five mouse buttons. A mouse with more (DPI or thumb buttons) handles the others itself or through its own software: give them a key there, F13 to F24 are free on most keyboards, and use a `keys` trigger.
- DashHub compares each press with the ones your automations wait for and keeps nothing else. No key is stored or sent anywhere, except during a recording you start yourself (see [Keys and clicks](deck-format.md#keys-and-clicks)).

The listener only runs while an enabled automation has one of these triggers or an extension has a shortcut of its own, and the mouse is only listened to while one of them is a `click`.

| System  | How it listens                                              | Cost                                                                                                                        |
| ------- | ----------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------- |
| Windows | Raw Input, on a queue of its own, never in the input path   | nothing while idle. With a `click` trigger, 0.3% of one core while a 1000 Hz mouse moves and 0.5% at 8000 Hz           |
| Linux   | the event devices, read without grabbing them               | pointer motion is filtered by the kernel (4.4+). KDE Wayland also checks the active layout while the listener is enabled. |
| macOS   | a listen-only event tap for key presses and button presses  | nothing while idle. macOS never calls it for pointer movement                                                               |

`python apps/server/benchmarks/bench_input_watch.py` repeats the Windows measurement. Linux needs a permission, see [DashHub on Linux](../getting-started/linux.md#optional-keyboard-and-mouse-triggers). macOS needs Accessibility, see [DashHub on macOS](../getting-started/macos.md#permissions). When DashHub cannot listen, the automation shows it as a failed run.

`POST /api/admin/automation/<id>/run` runs an automation right away (the editor's Run button). It skips `cooldown` and the conditions of `only`, except the Vision ones. `GET /api/admin/automations/activity` returns the last 60 runs since startup (`id`, `name`, `at`, `ms`, `source` as `trigger` or `manual`, `errors`) and the ids of the ones running now.

`flow.notify` shows a banner on the hub. Its `title` and `body` accept values in braces, like `{system.cpu}`.

`flow.pc_notify` shows a notification on the PC. It can ask a question with 1 to 3 buttons, each with its own actions:

```json
{
	"do": "flow.pc_notify", "title": "Run the backup?", "timeout": 60,
	"buttons": [{ "label": "Yes", "actions": [] }, { "label": "Later", "actions": [] }]
}
```

A click runs that button's actions, as if they came after the notification in its list, and sets `flow.answer` (the button's text), `flow.question` (the title) and `flow.at` (when). An automation on `change` of `flow.at` sees every answer. After `timeout` seconds (5 to 600, 60 by default) a click no longer counts. Windows shows the buttons in its toast, Linux through the desktop's notification server, macOS in a small window of the DashHub app. A DashHub server can't send buttons that carry actions to a linked PC.

The editor opens automations as a page of their own (`/edit#automations`), with sequences, a template gallery and the activity log. Templates live in `apps/ui/src/editor/automations/templates.ts`. An automation made from one starts paused with `"review": true`.
