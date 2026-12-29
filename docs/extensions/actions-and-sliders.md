---
title: Actions, buttons and sliders
description: Give an extension actions, buttons that light up, ready-made buttons and sliders.
order: 40
---

# Actions, buttons and sliders

## Actions

An action is a step that a button, a long press, a double tap or an automation can run. The decorator turns a method into one:

```python
@action("say", "myapi.say_something", icon="chat", fields=[
    field("text", "myapi.text"),
    field("loud", "myapi.loud", kind="bool", default=False),
])
async def say(self, text="", loud=False):
    ...
```

- The fields become the form in the editor, and their values arrive as keyword arguments. Give every argument a default.
- The method can be plain or `async`. Prefer `async`, or `await asyncio.to_thread(...)` for blocking work: a slow plain method holds up every other screen.
- If the method raises, the message appears on the screen that ran it, after the action's label. Write it for someone who can't see the code: `"No device connected"`, not `"NoneType has no attribute"`. Raise a `RuntimeError` or a `ValueError`: the message of a system or network error (`OSError`, `TimeoutError`…) goes to the log, and the screen shows a general sentence instead.

### Buttons that light up

`active` is a state path. The button shows as on while that state is true. It can use the action's own fields in braces:

```python
@action("mute", "sonar.mute_or_unmute_a_channel", fields=[CHANNEL, MIX], active="sonar.{mix}.{channel}.muted",
        icon="volume", icon_on="volume-off")
```

`icon_on` is the icon shown while the button is on.

### Ready-made buttons

`short` gives the action a ready-made button in the editor's library, with that label and the action's default values:

```python
@action("toggle", "shared.player_play_or_pause", icon="play", icon_on="pause", short="shared.player_play_or_pause", active="media.playing")
```

For more control, list ready-made items in `presets`:

```python
from dashhub.api import button, preset, slider

presets = [
    button("sonar.mute_game", "gamepad", "sonar.mute", icon_on="volume-off", channel="game"),
    slider("sonar.mic", "mic", "sonar.volume", channel="chatCapture"),
    preset("myapi.cpu_load", "cpu", "gauge", w=4, h=2, path="system.cpu"),
]
```

`button` makes a button that runs an action with set values, `slider` a slider tied to a control, and `preset` any widget with its settings filled in.

### Hidden actions

`hidden=True` keeps an action out of the editor's list. The plugin's own widgets can still run it, which suits actions that only make sense from a custom widget, like dismissing one notification by id.

## Sliders

A control drives a slider. The method gets `value`, between 0 and 1:

```python
@control("input", "discord.discord_mic_volume", icon="mic", value="discord.input_ratio", muted="discord.mute", tap="discord.mute")
async def input(self, value):
    await self.rpc.set_volume("input", value * 100)
```

- `value` is the state path the slider reads its position from, between 0 and 1.
- `muted` is a state path. While it's true, the slider shows as muted, with a crossed-out speaker icon.
- `tap` is the action to run when the user taps the slider's icon.
- `fields` work as for actions, and their values arrive as extra arguments.
