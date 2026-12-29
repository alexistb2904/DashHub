---
title: Spotify
description: Control the Spotify app on this computer, or link your account with the Spotify Web API.
order: 80
---

# Spotify

On Windows and macOS, DashHub uses the Spotify app on the same computer. Turn Spotify on in **Editor → Extensions**. You don't need a developer app or a separate sign-in, as long as the Spotify app is open and signed in. All the Spotify widgets work this way, and three of them only work this way: **Jam**, where friends scan a code to join your session, **Your taste** and **About this song**. If you prefer the Web API, pick **Spotify Web API** under **Connection** on the same page and follow the steps below. On Linux, the Web API is the only way, so there is no **Connection** setting.

If the card in Extensions says Spotify's command-line tool is missing, update the Spotify app.

## Spotify Web API

You make a small Spotify developer app for DashHub. It's free and takes about two minutes, once. The account that owns the app needs Spotify Premium.

1. In DashHub, turn on **Spotify** in **Editor → Extensions**, then open the link on its card. A guided page opens on this PC.
2. Click **Open Spotify for Developers**, sign in and click **Create app**. The guided page shows the app name, the app description and the redirect URI to paste, each with a **Copy** button. Tick **Web API**, accept the terms and click **Save**.
3. On your app's page, copy the **Client ID** and paste it in the guided page. It saves and sends you to Spotify on its own.
4. Click **Agree**. The tab closes and every screen picks up your account.

A screen that isn't the PC shows **Connect on the PC** instead: tap it and the guided page opens on the PC. To sign out or sign in again later, open the same page from the extension's card. Signing out deletes the saved sign-in and everything DashHub kept about your account.

Up to five other Spotify accounts can use your app: add their email under **User Management** on your app's page.

**The widgets**

- **Spotify player**: the cover, the controls and the lyrics of what plays on your account, on this PC, a phone or a speaker. You choose the buttons (shuffle, repeat, like, add to playlists, up next, devices, save the album, follow the artist) and a line of details (album, what it plays from, device, next song). The full-screen view adds tabs for the queue and the devices.
- **Spotify library**: your playlists, liked songs, albums, artists, podcasts, recently played, top songs or top artists, or one playlist, as a grid, a list or a single row. Tap a song to play it, or the **⋯** button to add it to the queue, like it or add it to several playlists at once. Albums, artists and playlists open in full screen.
- **Search**: songs, artists, albums, playlists, podcasts and episodes, with the best match first. You choose which kinds it looks for.
- **Up next**: the queue, or only the next song. With the Spotify app, the songs you added are listed apart from the ones that come next from your playlist or album, and the **⋯** button can play a song next or take it out of the queue.
- **Devices**: where Spotify can play, with the volume. Tap one to move the music there.
- **Jam** (Spotify app only): start a Jam and friends scan the code on the screen with their phone to join. Tap the code to show it bigger. As the host, you can keep guests to adding songs to the queue, let them change the volume, remove someone or end the Jam.
- **Your taste** (Spotify app only): how Spotify describes what you listen to, with the artists you play most. Tap an artist to play them.
- **About this song** (Spotify app only): the tempo in BPM, the key with its Camelot code, how many times the song was played, the year, whether it's lossless, and the artist's monthly listeners and bio. Tap the song or the artist to open them in Spotify on the PC.

For buttons, sequences and automations: play anything (a song inside its album or playlist, an album, an artist, a playlist, your liked songs), add to the queue, like, save an album, follow an artist, add to playlists, remove from a playlist, create a playlist, shuffle, repeat, move to a device, set or step the volume, jump back or forward (15 s back and 30 s forward are ready-made). With the Spotify app only: change the playback speed, start or end a Jam, show a song, album, artist or playlist in Spotify on the PC. You can paste a Spotify link wherever DashHub asks for a song, an album or a playlist. The state is under `spotify.`: `spotify.track`, `spotify.liked`, `spotify.saved`, `spotify.following`, `spotify.context.name`, `spotify.device`, `spotify.volume`, `spotify.smart` (smart shuffle, Web API only)…

The **Now playing** widget already plays, pauses and shows the cover without any of this. Once Spotify is connected, it also gets like, shuffle and repeat buttons whenever the music comes from Spotify on this PC.

With the Spotify app, DashHub checks what plays every 5 seconds or less while a Spotify widget is in view, and there is no quota. It also looks once when it starts, and every 30 seconds while a **Now playing** or lyrics widget is on a page, so those widgets get Spotify's buttons as soon as the app opens. With the Web API, DashHub asks Spotify for as little as it can, because Spotify counts every request of all the apps on your developer account together. It checks what plays only while a Spotify widget is in view on a screen, an automation uses Spotify or a plugged-in Stream Deck has a Spotify widget: every 15 seconds while music plays (the progress bar moves on its own in between, and DashHub checks again right when the song ends), every 30 seconds while paused and every 45 seconds when nothing plays. Lists load only when they're on screen and every screen shares the same answers. If Spotify says the quota is used up, DashHub stops asking until the time Spotify gives. The widgets keep showing the last songs and lists they got, with a small **Out of quota until 18:13** badge, and the card in Extensions says the same. Playback commands need Spotify Premium.

When Spotify has nothing to show (you're signed out, out of quota or nothing plays on Spotify), the Spotify player shows what this PC plays instead, like the **Now playing** widget, with its play, pause and skip buttons.
