---
title: Buttons, gestures and states
description: How deck.json records what a button does and how it looks.
order: 120
---

# Buttons, gestures and states

This document describes how `data/deck.json` records what a button does, and what the server does with it. The editor, the Hub and the server all follow this format.

## An action

```json
{ "do": "discord.mute", "off": true, "note": "also mutes the stream mic" }
```

- `do`: the action, `<plugin>.<action>`. The other keys are its settings.
- `off`: the action is turned off. It stays in the list but doesn't run (the switch on its card in the editor).
- `note`: a free comment, never run.

## A button's gestures

```json
{ "type": "button", "actions": [], "holdActions": [], "doubleActions": [] }
```

- `actions`: short press.
- `holdActions`: long press. Its duration is set by `holdTime` (in seconds, from 0.3 to 3, 0.6 by default). While the finger is down, a ring fills around the icon. A tap and a successful long press also make the key bounce (none of that with reduced motion, except the ring).
- `doubleActions`: double tap. When this list is empty, a short press fires right away. When it isn't, the Hub waits 250 ms for a second tap before running the short press.

The Hub sends `POST /api/press/<widget>?gesture=tap|hold|double` (`?hold=1` is still understood).

`confirm`, `holdConfirm` and `doubleConfirm` set what each gesture asks before it runs: `none` (the default), `tap` (a Run or Cancel dialog on the screen) or `pin` (the deck's PIN code, typed on a keypad). A gesture with no actions of its own runs the tap's, and asks what the tap asks. The PIN code is checked by the PC: without the right code in the body (`{"pin": "1234"}`), the press runs nothing and answers `"pin": "ask"`, `"wrong"`, `"locked"` (5 wrong codes block every PIN button for a minute) or `"unset"` (no PIN code chosen yet, in Settings > General). The code is kept hashed in `data/pin.json`, never in the deck. Automations never ask for it. On a Stream Deck, `tap` turns the key into "Press again" for four seconds, and a second press runs it. A key can't type a code, so its PIN gestures don't run.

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

## Conditional display

`showWhen` (a condition, or several with `conds` and `join`, see [Conditions](conditions-and-flow.md#conditions)) hides the item on the Hub while it's false. Its space doesn't stay empty: a visible neighbour that shares a whole edge with it takes it over. DashHub looks left then right first (same row, same height), then above then below (same column, same width). `giveTo` (`left`, `right`, `above` or `below`) tries that side first, and the editor offers it as "Its space goes to". A stack whose widgets are all hidden counts as hidden too. With no such neighbour, the space stays empty. The saved deck doesn't change: only the display adapts.

An example from the default pages: the Leave key only shows during a voice call (`discord.channel` is true). Outside a call, the Headset key on its left widens.
