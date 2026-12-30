---
title: Apps and devices
description: Connect an extension, what the pages can show, and the guide of each app and device.
order: 10
---

# Apps and devices

Every app and device is an extension that you turn on or off in the editor.

## Connect an extension

1. Open **Editor → Extensions** and turn on the extension.
2. Read its card: it says what's missing, such as a token or an address, until it's connected. DashHub saves each setting as you change it, so there is no save button.
3. Add its widget or its buttons to a page.

DashHub's own extensions (sound, hardware, keyboard, mouse, computer...) are on from the start and turn off the same way. These guides give the button names in English, for DashHub and for each service.

## What the pages show

<img src="../media/pages.webp" alt="Six DashHub pages on a Nest Hub: Discord voice and chat, Spotify playlists, a SteelSeries Sonar mixer, OBS with its live view, a Home Assistant room with its camera, and a PC page with system load, power keys and the volume" width="100%">

The apps and devices of the [next section](#guides) each have a page. These have none:

- **Now playing:** cover art, controls and lyrics synced word by word when they're available. Works with Spotify and your browser. Once the Spotify, Deezer, Apple Music or YouTube Music extension is connected, the same player gets like, shuffle and repeat buttons while that app is playing. The variable `media.has_lyrics` tells conditions and automations which lyrics the song has: `word`, `line`, `plain` (without timing) or `false`. It is empty while they are searched.
- **Mixing:** SteelSeries Sonar channel volumes and mutes, Windows volume and Discord output, as faders or buttons. On Linux, see [SteelSeries headsets](../getting-started/linux-integrations.md#steelseries-headsets).
- **Notifications:** Windows, Linux or Mac desktop notifications, with a short banner and a list you can filter by app. On a Mac, turn on **Show the Mac's notifications** and give DashHub Full Disk Access.
- **Weather:** current conditions and an hourly forecast.
- **Stream alerts:** a follow, a sub, bits, a raid or a tip shows as a banner on every screen, and a widget keeps the list. They come from Twitch, Kick or your Streamlabs account, and you pick which kinds get a banner.
- **Presentations:** next and previous slide, a black screen and a talk timer for PowerPoint, Keynote, Google Slides and PDFs, with the slide number and the speaker notes of a PowerPoint slide show on Windows or a Mac and of a Keynote slide show.
- **Video calls:** mute, camera, raised hand and leave in Microsoft Teams, Zoom and Google Meet (which has no shortcut to leave), sent as each app's own keyboard shortcut to its window, and whether you're in a call, read from the apps using the microphone and the camera. Teams removed its local API for outside controls in June 2026, so DashHub can't read whether you're muted.

## Guides

- **Music:** [Spotify](spotify.md), [Deezer](deezer.md), [Apple Music](apple-music.md), [YouTube Music](youtube-music.md), [Sound visualizer](visualizer.md), [Sonos](sonos.md), [MIDI](midi.md), [OSC](osc.md)
- **Streaming and chat:** [OBS Studio and Streamlabs](obs-streamlabs.md), [Twitch](twitch.md), [Kick](kick.md), [YouTube](youtube.md), [Discord](discord.md), [Clips](clips.md)
- **Home:** [Home Assistant](home-assistant.md), [Google Home](google-home.md), [Lights](lights.md), [Light effects](lights-effects.md), [WLED](wled.md), [MQTT](mqtt.md), [Universal remote](universal-remote.md), [3D printers](3d-printers.md)
- **Work and day:** [Calendar](calendar.md), [Reminders and notes](reminders-notes.md), [Habit Streaks](habit-streaks.md), [Mail](mail.md), [Slack](slack.md), [GitHub](github.md), [GitLab](gitlab.md), [Forgejo and Gitea](forgejo-gitea.md), [Jira](jira.md), [Linear](linear.md), [Trello](trello.md), [Todoist](todoist.md), [RSS feeds](rss.md), [AI agents](../using/ai-agents.md)
- **Games, films and shows:** [Games and Steam](games.md), [Game servers](game-servers.md), [Game state](game-state.md), [Pet](pet.md), [Sim racing](sim-racing.md), [Jellyfin](jellyfin.md), [Plex](plex.md), [Kodi](kodi.md), [Sonarr and Radarr](sonarr-radarr.md)
- **Home lab:** [Docker](docker.md), [Proxmox VE](proxmox.md), [NAS](nas.md), [Torrents](torrents.md), [Uptime Kuma](uptime-kuma.md), [Grafana](grafana.md), [Pi-hole and AdGuard Home](ad-blockers.md), [Tailscale](tailscale.md), [Websites](websites.md)
- **Your PC:** [What the PC is doing](computer.md), [Windows and layouts](windows-layouts.md), [Hardware sensors](hardware-sensors.md), [Monitors](monitors.md), [Network and Wake-on-LAN](network.md), [Clipboard](clipboard.md), [Bluetooth keyboard and mouse](bluetooth-keyboard.md), [Wallpaper Engine](wallpaper-engine.md)
- **Your own values:** [Webhooks](../using/webhooks.md), from a script, Home Assistant or a CI job
