---
title: Apps and devices
description: Everything the pages can show, and how to connect an extension.
order: 10
---

# Apps and devices

What the pages can show, and how to connect each app or device. Discord has [its own guide](discord.md), and so do the [AI agents](../using/ai-agents.md).

## What the pages show

<img src="../media/pages.webp" alt="Six DashHub pages on a Nest Hub: Discord voice and chat, Spotify playlists, a SteelSeries Sonar mixer, OBS with its live view, a Home Assistant room with its camera, and a PC page with system load, power keys and the volume" width="100%">

- **Discord:** see who's in your voice channel and who's talking, mute, deafen or leave, and read a text channel, your direct messages and your groups.
- **Now playing:** cover art, controls and lyrics synced word by word when they're available. Works with Spotify and your browser. Once the Spotify, Deezer, Apple Music or YouTube Music extension is connected, the same player gets like, shuffle and repeat buttons while that app is playing.
- **Mixing:** SteelSeries Sonar channel volumes and mutes, Windows volume and Discord output, as faders or buttons.
- **Your PC:** open and close apps, move and snap windows, save a window layout and bring it back (see [Windows and layouts](windows-layouts.md)), lock, sleep, turn the screen off, run commands, and watch CPU, RAM, GPU, disk and network load. The hardware widgets also show temperatures and fan readings where drivers expose them. On Windows, the GPU temperature uses NVIDIA NVML or the Windows display driver (WDDM). CPU temperature needs a compatible monitor. See [Windows hardware temperatures](hardware-sensors.md#windows-hardware-temperatures).
- **Notifications:** Windows, Linux or Mac desktop notifications, with a short banner and a list you can filter by app. On a Mac, turn on **Show the Mac's notifications** and give DashHub Full Disk Access.
- **Batteries:** Bluetooth devices, Logitech G HUB, Xbox controllers and PS5 controllers.
- **Weather:** current conditions and an hourly forecast.
- **Streaming and recording:** OBS Studio and Streamlabs Desktop scenes, sources, an audio mixer, stream and recording timers, dropped frames, bitrate, replay buffer and studio mode. OBS adds a live monitor of the program, filters, transitions, chapter markers and screenshots. A change made in OBS or Streamlabs shows up on the screen too.
- **Stream alerts:** a follow, a sub, bits, a raid or a tip shows as a banner on every screen, and a widget keeps the list. They come from Twitch, Kick or your Streamlabs account, and you pick which kinds get a banner.
- **Twitch, Kick and YouTube:** a live card with the viewers of the last hour, and the chat on screen, where you can write, delete a message, time someone out or ban them. Keys change the title, and on Twitch add stream markers, clips, polls, raids, ads and chat modes.
- **Spotify:** like the current song, start a playlist, shuffle, repeat, volume, move playback to another device, and a player that follows your account even when the music plays on a phone or a speaker.
- **Lights and home:** Home Assistant devices of any kind with their own controls, a view of the whole home with its rooms and what needs a look, cards for lights, blinds, sensors, scenes, a TV remote, the alarm and power use, the history of a sensor, thermostats, cameras, speakers, to-do lists and banners sent by your automations. Google Home gets the same cards, with Google speakers and Nest thermostats. Sonos speakers get a player, the volume of each room and grouping. Philips Hue, Elgato, Govee, WiZ, LIFX and Nanoleaf lights too, Lepro strips over Bluetooth, WLED strips with their presets and effects, and the RGB lighting of your PC through OpenRGB. The lights can also follow the colors of your screen.
- **TVs, boxes and amplifiers:** one remote for Android TV, LG, Samsung, Apple TV, Roku, Denon, Marantz and Yamaha, plus anything that has an infrared remote. See [Universal remote](universal-remote.md).
- **Music and shows:** faders, pads and a piano for anything that speaks [MIDI](midi.md) or [OSC](osc.md), and your controller's own buttons to drive DashHub.
- **Another computer or a TV:** a keyboard and a trackpad over Bluetooth, through an Android phone. See [Bluetooth keyboard and mouse](bluetooth-keyboard.md).
- **Calendar and reminders:** your agenda from Google Calendar, iCloud, Outlook or Notion, a "next up" key with a countdown, a month view, and local reminders that stay on screen until you tap them.
- **Work:** GitHub pull requests, CI, notifications and contributions, with buttons to re-run CI and start workflows, GitLab pipelines, merge requests and to-dos, the CI, pull requests and notifications of a Forgejo or Gitea server, Jira and Linear issues with the current sprint or cycle, your Todoist tasks, Slack mentions and direct messages, Trello cards by due date, and unread counts for up to three mail accounts.
- **Game state:** your health, armor, money or gold, level and kills live from Counter-Strike 2, Dota 2 and League of Legends.
- **Sim racing:** dashes, a track map, opponents, delta, tyres, fuel, stints and flags from Assetto Corsa, Competizione, AC EVO, AC Rally, iRacing, Le Mans Ultimate, RaceRoom, Automobilista 2, F1, Forza, DiRT Rally 2.0 and BeamNG.drive.
- **Games and films:** a game library with one-tap launch for Steam, Epic Games, GOG, Xbox and any other game, Steam friends in game, what plays on a Jellyfin or Plex server or on Kodi, and the episodes and films Sonarr and Radarr expect, download and add.
- **3D printers:** progress, time left and temperatures from Klipper, OctoPrint and Bambu Lab printers, with a banner when a print ends, and pause, resume and cancel on Klipper and OctoPrint.
- **Presentations:** next and previous slide, a black screen and a talk timer for PowerPoint, Keynote, Google Slides and PDFs, with the slide number and the speaker notes of a PowerPoint slide show on Windows or a Mac and of a Keynote slide show.
- **Video calls:** mute, camera, raised hand and leave in Microsoft Teams, Zoom and Google Meet, sent as each app's own keyboard shortcut to its window, and whether you're in a call, read from the apps using the microphone and the camera. Teams removed its local API for outside controls in June 2026, so DashHub can't read whether you're muted.
- **Websites:** whether your sites answer, how fast, and when their certificate expires.
- **Game servers:** who plays on a Minecraft or Steam server, its map, its message of the day and its ping.
- **Home lab:** Docker containers and Proxmox VE virtual machines with their CPU and memory, and buttons to restart, stop or start them, your Grafana dashboards and alerts, the monitors of an Uptime Kuma status page, what Pi-hole or AdGuard Home blocks, with a button to pause it, the space, disks and health of a Synology, TrueNAS or Unraid NAS, the downloads of qBittorrent or Transmission, and which Tailscale devices are online.
- **Your own values:** anything a script, Home Assistant or a CI job sends to DashHub, see [Webhooks](../using/webhooks.md).

## Connect an extension

Each one is an extension you turn on in **Editor → Extensions**. Its card says what's missing until it's connected. Many services name their buttons only in English, so the button names below stay in English.
