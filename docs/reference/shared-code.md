---
title: Shared widget code
description: The media player and the streaming widgets that several extensions share.
order: 80
---

# Shared widget code

`plugins/_shared` holds code that several extensions use. The screens load every `.js` file there before any extension's `widget.js`, and every `.css` file. Its texts live in `plugins/_shared/locales`, with keys that start with `shared.`. They work in `t()` and as field labels in any extension.

A shared script attaches what it offers to `window.DashHub`. It must not use `import`: the public demo loads these files one by one.

## The media player

`plugins/_shared/player.js` draws the player and the lyrics for any source of music.

```python
from dashhub.api import player

widgets = [player("radio.player", "radio.player")]
```

`player(type, label, icon="music", fields=(), may=(), designs=None, keywords=())` declares the widget with the player's settings (layout, progress bar, full screen, lyrics style, colors behind the dynamic lyrics). `designs` limits the layouts offered, for example `["ambient", "classic", "minimal", "bar", "art"]` for a service whose artwork must not be cropped. The layouts are `ambient`, `vinyl`, `classic`, `cover`, `minimal`, `bar`, `art`, `sleeve`, `ring`, `cassette`, `polaroid`, `poster` and `ticket`, the last six new after 0.4.8. New after 0.3.6.

```js
const { player, state, t } = window.DashHub;

player.register("radio.player", {
	read: (w) => ({ has, title, artist, playing, pos, dur, at, app }),
	art: (m, w) => "/p/radio/art",
	actions: { toggle: "radio.toggle", next: "radio.next", prev: "radio.prev", seek: "radio.seek" },
	params: (w) => ({ station: w.station }),
	lyrics: (m) => "/p/media/lyrics?" + new URLSearchParams({ title: m.title, artist: m.artist, dur: m.dur }),
	hint: (big) => t("radio.play_something"),
});
```

| Key               | Meaning                                                                                                                                                              |
| ----------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `read(w)`         | What is playing. `pos` and `dur` are seconds, `at` is the time `pos` was measured at (`now()` scale), `app` names the app that plays.                                |
| `art(m, w)`       | Address of the cover.                                                                                                                                                |
| `actions`         | The plugin's actions for play or pause, next, previous and seek. Seek gets `pos` in seconds.                                                                         |
| `params(w, name)` | Optional. Parameters sent with every action. `name` is `toggle`, `next`, `prev` or `seek`.                                                                           |
| `lyrics(m)`       | Optional. Address that returns the lyrics. The media plugin's route looks up any track by `title`, `artist` and `dur`.                                               |
| `hint(big)`       | Optional. Text shown when nothing plays. `big` is true in the full-screen player.                                                                                    |
| `id`              | Optional. Adds the class `src-<id>` to the player, so the plugin's CSS can style it.                                                                                 |
| `design(w)`       | Optional. The layout to draw, when the plugin maps old or forbidden layouts to others.                                                                               |
| `buttons(m, w)`   | Optional. The extra buttons, in place of the ones from `player.extend`. Same shape, plus `onClick` and `disabled`.                                                   |
| `details(m, w)`   | Optional. A short line under the artist, such as the album or what plays next.                                                                                       |
| `panels(m, w)`    | Optional. Tabs beside the lyrics in the full-screen player: a list of `{ id, label, icon, render }`.                                                                 |
| `badge`           | Optional. A component drawn over the player, also while nothing plays and in full screen, with `{ w, m }`. For a status such as an exhausted quota. New after 0.3.6. |
| `empty(w)`        | Optional. What to draw in place of "Nothing playing", such as a button that connects the app. Return `null` for the usual text. New after 0.5.1.                     |

`m.can`, when the source sets it, turns off buttons: `{ prev: false }` disables previous, `{ seek: false }` hides the progress bar. These keys are new after 0.3.6.

`player.registerLyrics(type, source)` registers a lyrics-only widget for the same source.

`player.extend((m, w) => buttons)` adds buttons to every player, the media plugin's included. Return `null` when the track isn't yours (check `m.app`), or a list of `{ icon, label, active, badge, action, params }`. The plugin that owns `action` must list the widget types it extends in `extends`. The Spotify plugin adds shuffle, repeat and like this way when the music comes from Spotify.

## The streaming widgets

`plugins/_shared/studio.js` draws the widgets the OBS and Streamlabs plugins share: scene grid, status card, audio mixer, monitor and history.

```js
const { studio, t } = window.DashHub;

studio.register("obs", {
	monitor: () => null,
	off: (s) => ({ title: t("obs.not_connected"), hint: t("obs.not_connected_hint") }),
	feed: (s) => ({ icon: "list", title: t("obs.nothing_yet") }),
});
```

It registers `<id>.scenes`, `<id>.status`, `<id>.mixer` and `<id>.events`, plus `<id>.monitor` when `monitor` is given. The plugin declares those widgets itself. `off(s)` gives the empty state shown while the app isn't connected, `feed(s)` the one of an empty history. `monitor(s)` returns `null` when there is a picture to show, or the `title` and `hint` to show instead.

The widgets read the plugin's state: `<id>` (`connected`, `scenes`, `scene`, `streaming`, `recording`, `paused`, `mixer`, `volume`, `muted`), `<id>_stats`, `<id>_time` (`stream` and `record` as text) and `<id>_feed`. They run the plugin's `scene`, `mute` and `set_volume` actions. The monitor fetches a picture from the plugin's `shot` route, and the mixer reads `levels` when the state has `meters`.

## The live card and the chat of a channel

`plugins/_shared/channel.js` draws the live card and the chat that the Twitch, Kick and YouTube plugins share. New after 0.5.6.

```js
const { channel, t } = window.DashHub;

channel.register("kick", {
	text: { viewers: "kick.viewers", off: "kick.off_air", chat: "kick.live_chat" /* and the other keys below */ },
	more: (s) => [["star", s.subscribers, "kick.subscribers"]],
	quiet: (s) => (s.heard ? ["kick.no_messages_yet", "kick.chat_messages_show_up_here"] : ["kick.events_not_set_up"]),
});
```

It registers `<id>.live` and `<id>.chat`. The plugin declares those widgets itself.

| Key         | Meaning                                                                                                                                                                       |
| ----------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `text`      | Text keys: `viewers`, `off`, `chat`, `write`, `latest`, `away`, `awayHint`, `delete`, `timeout`, `ban` and `sure` (asks for a second tap before a ban).                       |
| `more(s)`   | The other numbers of the card: a list of `[icon, value, label]`. A `null` value is left out, and the first one takes the place of the viewers off air.                        |
| `quiet(s)`  | Text keys of the empty chat: `[title, hint]`.                                                                                                                                 |
| `seen`      | Optional. Address asked every 40 seconds while the chat is on screen, for a plugin that only reads the chat when someone looks at it.                                         |
| `note(s)`   | Optional. A line over the chat, such as a pause.                                                                                                                              |
| `writes(s)` | Optional. Return `false` to hide the button that writes a message.                                                                                                            |

The widgets read the plugin's state: `<id>` (`connected`, `live`, `viewers`, `uptime`, `trend`, `title`, `game` or `category`, `moderate`) and `<id>_chat`, a list of messages with `id`, `user`, `name`, `text`, `color` and `tag`, newest last. They run the plugin's `chat` and `moderate` actions.
