---
title: Conditions, loops and variables
description: How deck.json records conditions, branches, loops, waits and variables.
order: 130
---

# Conditions, loops and variables

## Conditions

A condition checks a variable of the live state (`media.playing`, `discord.mute`, `vars.stream_live`…):

```json
{ "path": "system.cpu", "op": ">", "value": "80" }
```

Operators: `true`, `false`, `==`, `!=`, `>`, `<`, `>=`, `<=`, `contains`. Several conditions combine with `"join": "and"` (all true) or `"join": "or"` (at least one).

`value` can hold a value in braces, with one operation on it: `{ "path": "clock.minute", "op": ">=", "value": "{run.minute + 20}" }`. The same goes for every text that accepts values: `{vars.price * 1.2}`. The operations are `+`, `-`, `*` and `/`, with a number on the right. A missing value or a division by zero gives an empty text.

On `system.focus`, `==` and `!=` ignore a final `.exe` or `.app`.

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

## Variables

```json
{ "do": "flow.set", "name": "stream_live", "op": "toggle" }
{ "do": "flow.set", "name": "deaths", "op": "add", "value": "1" }
{ "do": "flow.set", "name": "scene", "op": "set", "value": "Game" }
```

Variables are published in the state under `vars` (`vars.stream_live`) and kept in `vars.json` in the data folder. `"true"` and `"false"` become booleans, and a number becomes a number. A label can show them: `{vars.deaths} deaths`.
