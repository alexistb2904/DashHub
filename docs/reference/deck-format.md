---
title: The format of deck.json
description: How deck.json records buttons, gestures, conditions, variables, loops, sequences and profiles.
order: 120
---

# The format of deck.json

This page describes how `data/deck.json` records what a button does, and what the server does with it. The editor, the Hub and the server all follow this format. Three parts have their own page: [Automations](automations.md), [API requests](api-requests.md) and [Import and export format](import-export-format.md).

## An action

```json
{ "do": "discord.mute", "off": true, "note": "also mutes the stream mic" }
```

- `do`: the action, `<plugin>.<action>`. The other keys are its settings.
- `off`: the action is turned off. It stays in the list but doesn't run (the switch on its card in the editor).
- `note`: a free comment, never run.

## Conditions

A condition checks a variable of the live state (`media.playing`, `discord.mute`, `vars.stream_live`…):

```json
{ "path": "system.cpu", "op": ">", "value": "80" }
```

Operators: `true`, `false`, `==`, `!=`, `>`, `<`, `>=`, `<=`, `contains`. Several conditions combine with `"join": "and"` (all true) or `"join": "or"` (at least one).

`value` can hold a value in braces, with one operation on it: `{ "path": "clock.minute", "op": ">=", "value": "{run.minute + 20}" }`. The same goes for every text that accepts values: `{vars.price * 1.2}`. The operations are `+`, `-`, `*` and `/`, with a number on the right. A missing value or a division by zero gives an empty text.

On `system.focus`, `==` and `!=` ignore a final `.exe` or `.app`. `system.open.<app>` is true while an app is open, in front or not. The name is in lower case, without `.exe` or `.app`, and `_` takes the place of any other dot: `system.open.cs2`. DashHub only looks for the apps that a condition names.

`windows_desktops.<monitor>` describes each monitor of the PC: `visible` (some of the desktop shows), `windows` (how many are open there), `focused` (the active window is on it), `app` and `name`. The key is the name of the monitor in lower case, with `_` for anything but letters and digits, and `_2` for a second monitor of the same name.

## Variables

```json
{ "do": "flow.set", "name": "stream_live", "op": "toggle" }
{ "do": "flow.set", "name": "deaths", "op": "add", "value": "1" }
{ "do": "flow.set", "name": "scene", "op": "set", "value": "Game" }
```

Variables are published in the state under `vars` (`vars.stream_live`) and kept in `vars.json` in the data folder. `"true"` and `"false"` become booleans, and a number becomes a number. A label can show them: `{vars.deaths} deaths`.

`flow.append` turns a variable into a list that the charts, rankings and tables can draw (new after 0.5.8):

```json
{ "do": "flow.append", "name": "temperature", "by": "time", "value": "{system.cpu_temp}", "keep": 100 }
{ "do": "flow.append", "name": "coffees", "by": "day", "value": "1" }
{ "do": "flow.append", "name": "artists", "by": "name", "label": "{media.artist}", "value": "1" }
```

`by` decides what an entry is: each run with its `time`, one `day`, or one `name`. With `day` and `name`, the value is added to the entry that is already there. `keep` is how many entries stay, 500 at most.

## If, Else if, Else

```json
{
	"do": "flow.if",
	"branches": [
		{ "join": "and", "conds": [{ "path": "vars.stream_live", "op": "true" }], "then": [] },
		{ "join": "or", "conds": [{ "path": "system.cpu", "op": ">", "value": "80" }], "then": [] }
	],
	"else": []
}
```

The first branch whose conditions are true runs (If, then each Else if). Otherwise, `else` runs. The older single-condition form (`path`, `op`, `value`, `then`, `else`) is still understood.

## Repeat, wait

```json
{ "do": "flow.repeat", "times": 3, "actions": [] }
{ "do": "flow.delay", "ms": 500 }
```

`times` goes from 1 to 50. `ms` goes up to 10,000.

With `until`, a repeat runs its actions, checks the conditions, and starts again until they are true. `times` is then ignored. It ends after an hour in any case, and as soon as an action fails. Starting the same loop again, with a second press of its button for example, ends it too:

```json
{ "do": "flow.repeat", "until": { "conds": [{ "path": "loop.seconds", "op": ">=", "value": "60" }] }, "actions": [] }
```

`flow.stop_automation` stops a running automation (`automation` is its id). With an empty id it stops all of them, and every loop a button or a sequence started.

## A button's gestures

```json
{ "type": "button", "actions": [], "holdActions": [], "doubleActions": [] }
```

- `actions`: short press.
- `holdActions`: long press. Its duration is set by `holdTime` (in seconds, from 0.3 to 3, 0.6 by default). While the finger is down, a ring fills around the icon. A tap and a successful long press also make the key bounce (none of that with reduced motion, except the ring).
- `doubleActions`: double tap. When this list is empty, a short press fires right away. When it isn't, the Hub waits 250 ms for a second tap before running the short press.

The Hub sends `POST /api/press/<widget>?gesture=tap|hold|double` (`?hold=1` is still understood).

### Asking before it runs

`confirm`, `holdConfirm` and `doubleConfirm` set what each gesture asks before it runs:

- `none`: nothing (the default).
- `tap`: a Run or Cancel dialog on the screen. On a Stream Deck, the key becomes "Press again" for four seconds, and a second press runs it.
- `pin`: the deck's PIN code, typed on a keypad. On a Stream Deck, the setting **Buttons that ask for a PIN** picks the way: the keys turn into a number pad (the device needs a screen and at least 6 keys), or the key is held for 3 seconds.

A gesture with no actions of its own runs the tap's, and asks what the tap asks. Automations never ask for the PIN code.

The PC checks the PIN code. Without the right code in the body (`{"pin": "1234"}`), the press runs nothing and its answer holds one of these under `"pin"`:

- `"ask"`: a code is needed.
- `"wrong"`: the code is not the right one.
- `"locked"`: 5 wrong codes block every PIN button for a minute.
- `"unset"`: no PIN code is chosen yet, in Settings > General.

The code is kept hashed in `data/pin.json`, never in the deck.

## A button's states

```json
{
	"type": "button",
	"label": "Mic",
	"icon": "mic",
	"rules": [{ "name": "Muted", "path": "discord.mute", "op": "true", "label": "Muted", "icon": "mic-off", "color": "#6b1a22", "active": true }],
	"cycle": false
}
```

- The default state is the button's own look. Each item in `rules` is one more state, with its name, its look, and the condition that turns it on (tied to a variable). The first state whose condition is true is shown.
- `cycle: true`: the conditions are ignored, and each short press moves to the next state (the default, then each state, then the default again). The server keeps the current state in `state.states[<widget>]` (0 for the default).

### Several texts on one button

A button shows up to 4 texts at once. Each one has its own variables, position, size and color:

```json
{
	"type": "button",
	"label": "CPU",
	"labels": [
		{ "text": "CPU" },
		{ "text": "{system.cpu} %", "pos": "bottom", "size": "l", "color": "oklch(0.85 0.13 140)" }
	],
	"rules": [{ "path": "system.cpu", "op": ">", "value": "85", "label2": "{system.cpu} % hot" }]
}
```

- `pos` is `auto` (under the icon, the default), `top`, `middle`, `bottom`, `top-left`, `top-right`, `bottom-left` or `bottom-right`. `size` is `s`, `m`, `l` or `xl`.
- `label` is always the first text. A button without `labels` keeps working as before, with its single text.
- A state replaces the first text with `label`, and the others with `label2`, `label3` and `label4`. An empty value keeps the default text.

## Keys and clicks

```json
{ "do": "keyboard.hotkey", "keys": "ctrl+c" }
{ "do": "keyboard.hotkey", "keys": "a+e", "hold": 1.5 }
{ "do": "mouse.click", "button": "left", "spot": { "x": 812, "y": 440 }, "keys": "ctrl" }
```

- `hold`: how long the keys stay down, in seconds, 30 at most.
- `spot`: the point of the screen to click. Without it, the click lands where the mouse is.
- `keys` on a click: the keys held during it, among `ctrl`, `shift`, `alt` and `win` (`cmd` on a Mac).

**Record what I do**, in any list of actions, writes these for you. DashHub notes each key and each click, with the position of the mouse if you want it, and the time between them. You then keep those pauses, set the same one everywhere or drop them, and click any of them to type another length. F10 stops the recording from any app.

- A recording lasts 5 minutes or 200 steps at most. The wheel and drags are not recorded. A modifier pressed alone, such as Win, is.
- It only works in an editor open on the PC itself, and the shortcuts of your automations rest while it runs.
- The recording stays in the memory of DashHub on this PC, and leaves it a few seconds after the end. What you add to the list is saved with your pages, so don't type a password.
- Wayland does not tell apps where the mouse is, so the clicks are recorded without a position there.

## Conditional display

`showWhen` (a condition, or several with `conds` and `join`, see [Conditions](#conditions)) hides the item on the Hub while it's false. Its space doesn't stay empty: a visible neighbour that shares a whole edge with it takes it over. DashHub looks left then right first (same row, same height), then above then below (same column, same width). `giveTo` (`left`, `right`, `above` or `below`) tries that side first, and the editor offers it as "Its space goes to". A stack whose widgets are all hidden counts as hidden too. With no such neighbour, the space stays empty. The saved deck doesn't change: only the display adapts.

For example, a Leave key with `"showWhen": { "path": "discord.channel", "op": "true" }` only shows during a voice call. Outside a call, the Headset key on its left widens.

## Sequences

A sequence is a named action list that any button, gesture or automation can call. Change it once and every caller follows.

```json
"sequences": [
  { "id": "s1", "name": "Go live", "actions": [ { "do": "obs.scene", "scene": "Starting" }, { "do": "flow.delay", "ms": 5000 } ] }
]
```

`flow.call` runs one: `{ "do": "flow.call", "sequence": "s1" }`. It goes through the same engine as any action, so Wait, If and Repeat work inside, and the usual depth limit applies. A sequence can call another one, but not itself, directly or through others: DashHub refuses to save a deck with such a loop. A call to a sequence that was deleted does nothing and reports that the sequence no longer exists.

## Profiles

A profile groups pages. Screens on a profile show only its pages, and **All pages** shows everything. [Profiles](../using/profiles.md) explains how to use them.

```json
"profiles": [
  { "id": "p1", "name": "Stream", "icon": "video", "pages": ["home", "obs"], "apps": ["obs64.exe", "obs", "OBS.app"], "trigger": "foreground" },
  { "id": "p2", "name": "Morning", "icon": "sun", "pages": ["home"], "trigger": "hours", "from": "06:00", "to": "09:00", "days": [1, 2, 3, 4, 5] },
  { "id": "p3", "name": "Call", "icon": "phone", "pages": ["call"], "trigger": "state", "when": { "conds": [{ "path": "discord.channel", "op": "true" }] }, "hold": 10 }
]
```

`trigger` says when the profile opens:

- `foreground` (the default): while an app of `apps` is in front, then the screen returns to the previous selection.
- `fullscreen`: the app must be in front and fullscreen. It takes precedence if the app also matches a `foreground` profile.
- `launch`: when an app of `apps` starts. The selection stays after it closes. Apps already running when DashHub starts watching establish the initial state.
- `hours`: from `from` to `to` (24-hour clock, `06:00` and `09:00` by default), on the days in `days` (1 is Monday, 7 is Sunday, empty for every day). A range past midnight works.
- `state`: while the conditions of `when` (`conds`, `join`) are true. `hold` is how long the profile stays once they stop being true, in seconds from 0 to 3600 (5 by default).
- `manual`: only when it is chosen on the screen.

An app that picks a profile comes before `state`, and `state` before `hours`.

Optional fields:

- `only`: conditions (`conds`, `join`) that must also be true, for any trigger. Like `when`, it holds 8 conditions at most.
- `defaultPage`: the page of the profile that opens first.
- `anyFullscreen`: opens the profile when any app is fullscreen, except the apps in `exclude`. A profile made for that exact app goes first.
- `machine`: the computer whose apps it follows, or `any`.

DashHub uses process or app names, which match with or without `.exe` and `.app`. The foreground name is available as `system.focus` and the fullscreen state as `system.fullscreen` when the desktop reports it. Foreground changes must appear in two consecutive checks of the screen (every 0.4 seconds at the default reaction speed, from 0.25 to 3 seconds depending on the speed chosen in Settings). When the foreground is temporarily unknown, the screen keeps its current profile. The timer keeps counting when a profile hides its page during the current dashboard session.
