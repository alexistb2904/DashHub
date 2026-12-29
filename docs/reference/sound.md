---
title: Sound
description: Play a sound on the PC or on the screens.
order: 50
---

# Sound

The core action `sound.play` (**Play a sound**) plays a built-in sound or the sound at an address. It works in buttons, sequences and automations. Where it plays is one of these:

- `screens`: every hub screen that's open,
- `screen:<ip>`: the hub screen open on that device, such as a Nest Hub showing DashHub,
- `<plugin id>:<value>`: a speaker that a plugin lists.

A plugin that can drive speakers (a Cast speaker, a Sonos, a Bluetooth box) lists them with `speakers()` and plays on them with `play_sound()`:

```python
def speakers(self):
    return [{"value": uuid, "label": cast.name} for uuid, cast in self.casts.items()]

async def play_sound(self, speaker, url):
    await self.play_on(speaker, url)
```

`speaker` is the `value` you gave in `speakers()`. `url` is always `http` or `https`: built-in sounds are WAV files served by DashHub at `http://<PC address>:<port>/sounds/<name>.wav`, which any device on the local network can fetch. Raise an exception with a short message when the sound can't play: it shows on the screen that ran the action, or in the automation's history.

Built-in sounds: `chime`, `ding`, `pop`, `bubbles`, `glass`, `message`, `kalimba`, `marimba`, `soft`, `tap`, `knock`, `doorbell`, `question`, `nudge`, `success`, `complete`, `levelup`, `error`, `beep`, `alert`, `timer`, `alarm`, `whoosh`.

In **Settings > Sounds**, the user picks a sound for notifications and, if they want, other sounds by `kind` (see `notify()`). It plays each time a banner shows up, on every open screen unless **Where sounds play** names another place.
