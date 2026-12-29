---
title: YouTube Music
description: Control YouTube Music through one of the two apps DashHub can talk to.
order: 110
---

# YouTube Music

YouTube Music has no official way to be controlled by another program. DashHub goes through one of two free apps that people make for it. YouTube Music in a browser, or installed from the browser, only gets the play, pause and skip buttons of the **Now playing** widget.

|  | **Pear Desktop** | **YouTube Music Desktop App** |
| --- | --- | --- |
| Player, lyrics, like, dislike, shuffle, repeat, volume | Yes | Yes |
| Search, albums, artists, public playlists | Yes | Yes |
| Up next | See it, add songs, move a song next, remove songs | See it |
| Your own playlists | No | Yes |
| About this song: plays and release date | Yes | No |

1. Turn on **YouTube Music** in **Editor → Extensions** and add the **YouTube Music player** widget.
2. In Pear Desktop, turn on **Plugins → API Server**. Leave its port at 26538 and HTTPS off. In YouTube Music Desktop App, turn on **Settings → Integrations → Companion server**, then **Enable companion authorization**.
3. Tap **Connect YouTube Music** on the widget and allow DashHub in the window that opens on the computer.

A widget that only works with one of the two apps says so when you add it, and in its settings.

Likes and dislikes apply to the song playing, and need you to be signed in to YouTube Music in the app. Buttons, sequences and automations can also play a YouTube Music link, jump 15 or 30 seconds, change the volume and, with Pear Desktop, add a song to the queue. The state is under `youtubemusic.`: `youtubemusic.track`, `youtubemusic.liked`, `youtubemusic.volume`… The **Now playing** widget gets the same extra buttons while the music comes from one of these apps.

Playing an album or a playlist with Pear Desktop replaces its queue. The first song starts right away and DashHub adds the others one by one, up to the first 100. Search results and lists come from YouTube Music without your account, so DashHub can't show the songs of a private playlist, but YouTube Music Desktop App can still play it.

Both apps listen on your network, not only on this computer. They ask before they let a program in.
