---
title: Deezer
description: Control the Deezer desktop app from your screens.
order: 90
---

# Deezer

Deezer has no official way to be controlled by another program, so DashHub talks to the page inside the Deezer desktop app. You need that app on the computer, signed in. It doesn't work with Deezer in a browser.

1. Turn on **Deezer** in **Editor → Extensions** and add the **Deezer player** widget.
2. Tap **Connect Deezer** on it. Deezer closes and opens again, so the music stops for a few seconds.

Deezer stays connected until you quit it. After that, open it with **Open Deezer** on a widget. If you'd rather start it yourself, turn on **Connect each time Deezer opens** in the settings of the extension: DashHub then restarts it right after you open it.

- **Deezer player**: the cover, the controls and the lyrics, with shuffle, repeat and like.
- **Deezer library**: your playlists, liked songs, albums or artists. Tap a playlist to see its songs, and a song to play it.
- **Search**: songs, artists, albums and playlists.

Buttons, sequences and automations can also play your Flow, play a Deezer link, like, shuffle, repeat and change the volume. The state is under `deezer.`: `deezer.track`, `deezer.liked`, `deezer.volume`… Once connected, the **Now playing** widget gets the like, shuffle and repeat buttons while the music comes from Deezer.

To connect, Deezer opens a port that only this computer can reach. While it's open, another program on the PC could use it to control Deezer too. A Deezer update can break this link, since Deezer doesn't promise to keep it. DashHub doesn't show the queue.
