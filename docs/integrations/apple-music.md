---
title: Apple Music
description: Control Apple Music through Cider, the Music app or the Windows app.
order: 100
---

# Apple Music

Turn on **Apple Music** in **Editor → Extensions**. DashHub uses what is on the computer, in this order:

| App | What works |
| --- | --- |
| **Cider** (Windows, macOS, Linux) | Everything: like, shuffle, repeat, volume, playlists, songs, albums, recently played and search |
| **Music** (macOS) | Like, shuffle, repeat, volume, your playlists and a search in your library |
| **Apple Music** (Windows) | Shuffle, repeat, the position in the song and the playlists of the sidebar |

- **Cider** is a separate player for Apple Music. In Cider, create a token under **Settings → Connectivity → Manage External Application Access to Cider**, then paste it in the settings of the extension. A song played from a list plays alone. To play a whole playlist, open it and tap **Play**.
- **Music** on a Mac asks once whether DashHub may control it.
- **Apple Music** on Windows only lets other programs play, pause and skip. DashHub presses the other buttons in its window, so keep that window open. Minimized is fine, closed to the tray isn't. Opening a playlist on a screen opens it in the app too, and DashHub lists the songs the app shows on its page. DashHub only reads the repeat mode when Apple Music is in English.

The **Now playing** widget gets the same extra buttons while the music comes from Apple Music.
