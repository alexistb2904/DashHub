<p align="center">
  <img src="docs/media/logo.svg" alt="" width="96">
</p>

<h1 align="center">DashHub</h1>

<p align="center">
  <strong>Control your PC from your old phone.</strong><br>
  A free, open source Stream Deck alternative for the phones, tablets and Nest Hubs you already own.
</p>

<p align="center">
  <a href="https://github.com/alexistb2904/DashHub/releases/latest"><img src="https://img.shields.io/badge/Download-for%20PC-86393F?style=for-the-badge&logo=github&logoColor=white" alt="Download DashHub for PC"></a>
  <a href="https://dashhub.alexistb.com/download#android-companion"><img src="https://img.shields.io/badge/Android-app-2F2A2B?style=for-the-badge&logo=android&logoColor=white" alt="Android app"></a>
  <a href="https://dashhub.alexistb.com"><img src="https://img.shields.io/badge/Try%20it-in%20your%20browser-2F2A2B?style=for-the-badge&logo=googlechrome&logoColor=white" alt="Try DashHub in your browser"></a>
</p>

<p align="center">
  <img src="docs/media/room/loop.webp" alt="A finger taps a phone next to a PC. The song changes on both, Elden Ring opens on the PC, the desk light goes off, then Claude Code gets its permission" width="100%">
</p>

DashHub runs on your PC and puts your music, games, Discord, lights and AI agents on another screen, over your own network. Tap the phone and the PC reacts. There is no account to create, and if you were about to buy a Stream Deck, try the phone in your drawer first.

<p align="center">
  <a href="https://dashhub.alexistb.com"><strong>Website</strong></a> ·
  <a href="docs/README.md">Documentation</a> ·
  <a href="https://dashhub.alexistb.com/extensions">Extensions</a> ·
  <a href="https://youtu.be/D9KbH6HgBWM">Film</a> ·
  <a href="https://discord.gg/JCHJynjHPg">Discord</a> ·
  <a href="https://github.com/alexistb2904/DashHub/releases">Changelog</a>
</p>

<p align="center">
  <a href="https://github.com/alexistb2904/DashHub/releases/latest"><img src="https://img.shields.io/github/v/release/alexistb2904/DashHub?style=flat-square&label=release&color=86393F" alt="Latest release"></a>
  <a href="https://github.com/alexistb2904/DashHub/releases"><img src="https://img.shields.io/endpoint?url=https%3A%2F%2Fdashhub.alexistb.com%2Fapi%2Fv1%2Fbadge%2Fdownloads" alt="Downloads"></a>
  <a href="https://github.com/alexistb2904/DashHub/stargazers"><img src="https://img.shields.io/github/stars/alexistb2904/DashHub?style=flat-square&color=86393F" alt="GitHub stars"></a>
  <a href="https://discord.gg/JCHJynjHPg"><img src="https://img.shields.io/discord/1578777258871623722?style=flat-square&logo=discord&logoColor=white&label=discord&color=5865F2" alt="Discord members online"></a>
  <a href="https://github.com/alexistb2904/DashHub/actions/workflows/test.yml?query=branch%3Amain"><img src="https://img.shields.io/github/actions/workflow/status/alexistb2904/DashHub/test.yml?branch=main&style=flat-square&label=tests" alt="Tests"></a>
  <img src="https://img.shields.io/badge/license-MIT-informational?style=flat-square" alt="MIT license">
</p>

<p align="center">
  <img src="https://img.shields.io/badge/PC-Windows%20%7C%20macOS%20%7C%20Linux%20%7C%20Docker-555?style=flat-square" alt="Runs on Windows, macOS, Linux and Docker">
  <img src="https://img.shields.io/badge/screens-Android%202.3%2B%20%7C%20Nest%20Hub%20%7C%20Chromecast%20%7C%20any%20browser-555?style=flat-square" alt="Android 2.3 and later, Nest Hub, Chromecast, any browser">
</p>

## Get started

On Windows, in PowerShell:

```powershell
irm https://raw.githubusercontent.com/alexistb2904/DashHub/main/install.ps1 | iex
```

On Linux or macOS, in a terminal:

```sh
curl -fsSL https://raw.githubusercontent.com/alexistb2904/DashHub/main/install.sh | bash
```

The script downloads the latest release, checks its SHA-256 checksum and installs it for your account. Run it again to update. You can also download an installer from the [Releases page](https://github.com/alexistb2904/DashHub/releases/latest): `DashHub_x.y.z_x64-setup.exe` for Windows, or a `.deb`, a `.rpm` or an AppImage for Linux. A macOS build exists too, with fewer integrations.

On first launch, an assistant finds your screen, connects the apps you pick and builds your first pages. [Install and first launch](docs/SETUP.md) walks through it and lists the install script's options.

Then put it on a screen: install the [Android app](docs/ANDROID.md), cast to a Nest Hub, or open the address DashHub shows in a browser.

## Use any screen you have

<img src="docs/media/room/screens.webp" alt="The same DashHub on an Android phone, a tablet and a Google Nest Hub. Each one shows its own page" width="100%">

| Screen                                            | How it connects                                                                   |
| :------------------------------------------------ | :-------------------------------------------------------------------------------- |
| **Android phone or tablet**                       | The free [Companion app](docs/ANDROID.md), from Android 5                         |
| **Older Android tablet**                          | [A small separate app](docs/ANDROID.md#android-23-to-44), from Android 2.3 to 4.4 |
| **iPad, iPhone, Echo Show, laptop, Raspberry Pi** | The address DashHub shows, opened in the browser                                  |
| **Google Nest Hub, Chromecast**                   | One click in DashHub, with no jailbreak or custom firmware                        |

Each screen can show its own pages, and you choose whether it can only view or also control. [Screens](docs/SCREENS.md) lists the devices that were tested.

### Pair a phone with a QR code

<img src="docs/media/room/pair.webp" alt="The pairing window of DashHub on a laptop with its QR code, next to a phone that already shows apps, the PC volume and the processor load" width="100%">

Install the app, scan the code your PC shows, and the phone becomes a full-screen deck over Wi-Fi. USB and ADB over Wi-Fi are there if you want a wired panel. The screen can stay awake while it charges, then dim to a clock or go black when nobody touches it. From the PC you see each phone's battery and set its brightness, standby and volume. On a tablet that stays on the desk, DashHub can be the Android Home app.

## What you can do with it

### Launch games, change the volume, lock the PC

<img src="docs/media/room/phone.webp" alt="A phone on a desk with the icons of Spotify, Discord, Steam and Elden Ring, the PC volume, the processor and memory load, and keys to lock the PC or put it to sleep" width="100%">

A key can open an app or a game, send a hotkey, run a command, or do several things in a row. Faders set the volume of the PC, of each app or of Discord. There are pages for processor and graphics load, windows and saved window layouts, and a live dash for F1, Forza, Assetto Corsa and iRacing.

### Keep Discord and your music in sight

<img src="docs/media/room/discord.webp" alt="Discord on a phone and on a tablet: who is talking, the messages of a channel, keys for the mic and the headset, and the song that is playing" width="100%">

See who's talking, mute, deafen and read a text channel without leaving your game. The player shows the cover, the controls and the lyrics, in time with the song word by word.

### Answer Claude Code and Codex from the sofa

<img src="docs/media/room/agents.webp" alt="Claude Code waits for a permission on a laptop. The same question is on the phone, with Allow and Deny" width="100%">

DashHub follows Claude Code, Codex, GitHub Copilot CLI, Cursor and eighteen other agents through their hooks. When one that supports it asks for permission, the request shows on your phone and you allow or deny it there. Each session also shows its live diffs, and a tile tracks your usage limits. See [AI agents](docs/AI_AGENTS.md).

### Run your home

<img src="docs/media/room/home.webp" alt="A phone with the desk light, the heating and the door lock, next to a Nest Hub with the porch camera, the thermostats, the alarm and a shopping list" width="100%">

Lights, heating, blinds, doors and cameras come from Home Assistant. Google Home, Sonos, TVs and most smart lights also work without it.

### Control your lights from your PC, phone or tablet

Philips Hue, Govee, WiZ, LIFX, Nanoleaf, TP-Link Tapo and Kasa, Xiaomi Yeelight, Twinkly, Elgato, WLED and Lepro lights all show up in one list, next to the RGB lighting of your PC through OpenRGB. Turn them on or off, dim them, pick a color or a white, and start an effect from a key, a widget or an automation. They can also follow the music that's playing, or the colors of your screen like Ambilight. DashHub talks to these lights over your own network or Bluetooth.

#### How to control a Lepro LED strip from a PC

DashHub controls Lepro LED strips over Bluetooth, on Windows and Linux, without the Lepro app or a Lepro account:

1. Set up the strip once in the Lepro app, then close the app. The strip only takes one connection at a time, so disconnect it from Home Assistant too.
2. Keep the strip within Bluetooth range of the PC. There's nothing to pair.
3. In DashHub, turn on **Lights** in **Editor → Extensions**. The strip shows up after a few seconds.

You can then change its color, brightness and effects, color it LED by LED, or place it around your monitor so each LED takes the color of the part of the screen next to it. Some strips turn red when they show a dim white, and a color profile corrects that. Only the Lepro S1-5 has been tested so far. If you have another model, [tell us whether it works](https://github.com/alexistb2904/DashHub/issues).

[Set up your lights](docs/INTEGRATIONS.md#lights-govee-wiz-lifx-nanoleaf-tapo-kasa-yeelight-twinkly-lepro-and-openrgb) has the steps for each brand.

### Save the last 30 seconds of a game

Something great just happened? Press a key on your phone, or a keyboard shortcut, and the last 30 seconds land in a folder as a video. Each screen you record gets its own file.

The graphics card does the work, and nothing is written to the disk until you save a clip. On our test PC, recording a 1440p and a 1080p screen together took less than 10% of one processor core and about 125 MB of memory. Clips can run only while you play or during a Discord call. It is still experimental: [how to set up Clips](docs/INTEGRATIONS.md#clips).

### Automate the rest

<img src="docs/media/room/automations.webp" alt="The automation editor asks what should start it: a key, a mouse button, a set time, a timer, an app that comes to the front, a value or a condition" width="100%">

Pick what starts it, such as a shortcut, a time, an app that comes to the front or a value, then what it does. One automation can turn the lights off, open Jellyfin and set the Sonos volume for a film. There are more than two hundred actions to pick from, and automations run on the PC even when no screen is open.

## Make it yours

<img src="docs/media/room/editor.webp" alt="The DashHub editor on a laptop, with its library of widgets and a page being built. The phone next to it shows the music player" width="100%">

Drag keys and widgets on a page, and the phone changes while you edit. Ready-made profiles cover gaming, streaming, sim racing, office work, music and the smart home, and programs such as Photoshop, Premiere Pro, Blender, Figma, VS Code and Minecraft. A program's profile opens by itself when the program comes to the front. See [The editor](docs/EDITOR.md) and [Button logic](docs/LOGIC.md), or [try the editor in your browser](https://dashhub.alexistb.com/demo/editor.html).

<img src="docs/media/room/themes.webp" alt="DashHub in three themes: green on a phone, light on a tablet and gold on a Nest Hub" width="100%">

Pick a theme and an accent colour, set the hours, or let it follow the sun.

## More than 50 extensions, all free

<img src="docs/media/room/extensions.webp" alt="The icons of 27 apps and games that work with DashHub, such as Spotify, Discord, Steam, Home Assistant, Claude Code, Minecraft and YouTube" width="100%">

Spotify, Deezer, Apple Music, Twitch, Kick, YouTube, OBS, Streamlabs, Streamer.bot, Home Assistant, Google Home, Sonos, Philips Hue, Elgato lights, Govee, WiZ, LIFX, Nanoleaf, Tapo, Kasa, Yeelight, Twinkly, Lepro, WLED, OpenRGB, Steam, Jellyfin, Plex, Kodi, Sonarr, Radarr, qBittorrent, Transmission, Android TV, Apple TV, Roku, LG and Samsung TVs, Denon, Yamaha, MIDI, OSC, Docker, Proxmox, Synology, TrueNAS, Unraid, Grafana, Voicemeeter, SteelSeries Sonar, GitHub, GitLab, Jira, Linear, Todoist, Slack, Trello, your calendar, your mail and your 3D printer each have an extension that ships with DashHub. The [store](https://dashhub.alexistb.com/extensions) lists them next to the ones other people write, and the app installs those in one click. Writing your own takes a Python file of about thirty lines: start with [Writing a plugin](docs/PLUGINS.md).

## Private by default

Only the PC and the screens you allow can connect, each one as view only or with control. Data leaves the PC only when an extension needs it. [Privacy and security](docs/PRIVACY.md) says exactly what goes where.

## How it compares

|                                         |            DashHub            |        Stream Deck        |       Macro Deck       |   PhoneBox   |
| --------------------------------------- | :---------------------------: | :-----------------------: | :--------------------: | :----------: |
| **Price**                               | **Free, everything included** |     Keys from $59.99      | Free, phone app $8.99  |     Free     |
| **Android phone or tablet**             |        ✅ **Free app**        |        6 free keys        | Paid app, or a browser |      ✅      |
| **iPhone, iPad, any browser**           |              ✅               |   iOS app, 6 free keys    |           ✅           |      ✅      |
| **Google Nest Hub**                     |              ✅               |            ❌             |           ❌           |      ❌      |
| **Drives a Stream Deck**                |              ✅               |            ✅             |     With a plugin      |      ❌      |
| **Live stats from CS2, Dota 2 and LoL** |              ✅               |  With plugins, some paid  |           ❌           |      ❌      |
| **Allow or deny Claude Code and Codex** |              ✅               | With a third-party plugin |           ❌           |      ✅      |
| **Lyrics in time with the music**       |      ✅ **Word by word**      |            ❌             |     With a plugin      | Line by line |
| **Extension store**                     |        ✅ **All free**        |       Free and paid       |           ✅           |      ❌      |
| **Windows, Linux and macOS**            |              ✅               |         No Linux          |           ✅           |      ✅      |
| **Open source**                         |   ✅ **PC and phone apps**    |      Plugin SDK only      |   Not the phone apps   |      ✅      |

DashHub is the only one of the four that does all of this for free. Checked in December 2026.

See each one side by side: [DashHub vs Stream Deck](https://dashhub.alexistb.com/compare/stream-deck), [DashHub vs Macro Deck](https://dashhub.alexistb.com/compare/macro-deck) and [DashHub vs PhoneBox](https://dashhub.alexistb.com/compare/phonebox).

## Minimum versions

| Device                      | Minimum version                                                                                                                     |
| :-------------------------- | :---------------------------------------------------------------------------------------------------------------------------------- |
| **Windows PC**              | Windows 10, 64-bit                                                                                                                  |
| **Linux PC**                | Ubuntu 22.04, Debian 12 or another distribution at least as recent, 64-bit (x86_64)                                                 |
| **Mac**                     | Apple Silicon or Intel                                                                                                              |
| **Android phone or tablet** | Android 5 with the Companion app, and Android System WebView 95 or later                                                            |
| **Older Android device**    | Android 2.3 to 4.4 with [a small separate app](docs/ANDROID.md#android-23-to-44). The PC then needs Chrome, Edge, Brave or Chromium |
| **iPhone or iPad**          | iOS or iPadOS 17                                                                                                                    |
| **Any other browser**       | Chrome or Edge 95, Firefox 121, Safari 17                                                                                           |

## Documentation

| Guide                                             | What's in it                                                                                     |
| ------------------------------------------------- | ------------------------------------------------------------------------------------------------ |
| [Install and first launch](docs/SETUP.md)         | The setup assistant, themes, where your data lives, what works on each platform                  |
| [Screens](docs/SCREENS.md)                        | Cast displays, browsers, Echo Show, and what happens when the PC sleeps                          |
| [Android Companion](docs/ANDROID.md)              | Pairing a phone or tablet, the dedicated tablet mode, USB and ADB, managing it from the PC       |
| [AI agents](docs/AI_AGENTS.md)                    | What the Hub shows for each agent, and how to install the hooks                                  |
| [Link Discord](docs/DISCORD.md)                   | Creating the small Discord app DashHub needs, step by step                                       |
| [Apps and devices](docs/INTEGRATIONS.md)          | OBS, Twitch, Kick, YouTube, Spotify, Home Assistant, lights, work apps, sim racing, windows, NAS |
| [The editor](docs/EDITOR.md)                      | Pages, profiles, sequences, importing and exporting a profile                                    |
| [Privacy and security](docs/PRIVACY.md)           | Who can connect, view or control access, and what data leaves the PC                             |
| [Linux](docs/LINUX.md) and [macOS](docs/MACOS.md) | Installing on each, permissions and limits                                                       |
| [DashHub Server](docs/SERVER.md)                  | Hosting DashHub 24/7 on a Linux box or in Docker, with your PCs linked to it                     |
| [Writing a plugin](docs/PLUGINS.md)               | Your own extension, with the reference in [PLUGIN_API.md](docs/PLUGIN_API.md)                    |
| [Webhooks](docs/WEBHOOKS.md)                      | Values, banners, page changes and sequences sent by scripts, Home Assistant or a CI job          |
| [Build from source](docs/BUILD.md)                | Running the server alone, building the desktop app and the installers                            |

[docs/](docs/README.md) lists everything.

## Contributing

Bug reports, ideas, translations and pull requests are welcome. [CONTRIBUTING.md](CONTRIBUTING.md) explains how to run DashHub from source, which checks to run and how the code is written. Report a security problem privately, as [SECURITY.md](SECURITY.md) explains.

## Sponsor

DashHub is free, open source and built in my spare time. If it earned a spot on your desk, a sponsorship pays for the hosting of the extension store, and keeps the project moving.

<p align="center">
  <a href="https://github.com/sponsors/alexistb2904"><img src="https://img.shields.io/badge/Sponsor-alexistb2904-BF3989?style=for-the-badge&logo=githubsponsors&logoColor=white" alt="Sponsor alexistb2904 on GitHub"></a>
</p>

Not ready to give money? A star on the repository, a bug report or a word to a friend helps just as much.
