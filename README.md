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
  <img src="docs/media/readme/hero.webp" alt="A phone in front of a PC. A tap on Discord opens the call on the PC, Gaming starts Forza Horizon 5 and the lights turn orange, Movie night opens a trailer on YouTube and dims the lights, and Work brings back the desktop with its widgets" width="100%">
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

## A clock and a song, or everything at once

<table>
  <tr>
    <td width="50%"><img src="docs/media/readme/few.webp" alt="A white phone on a stand next to a plant and a cup. It shows only the time, the date and the song that is playing" width="100%"></td>
    <td width="50%"><img src="docs/media/readme/full.webp" alt="A tablet in front of a PC with colored fans. One page shows the time, the weather, the song, the calendar, a Discord call, the PC load, the volume, eight apps and eight keys for the lights" width="100%"></td>
  </tr>
  <tr>
    <td align="center">Two widgets on a phone</td>
    <td align="center">A whole evening on a tablet</td>
  </tr>
</table>

Both are DashHub pages, made with the same editor. On first launch, pick **Minimal** for a few pages with large items, or **Complete** for more on every page. You can change every page later.

## Get started

### 1. Install DashHub on your PC

<img src="docs/media/readme/install.webp" alt="The setup assistant on a PC asks where DashHub should show up: Android phone or tablet, iPhone or iPad, Nest Hub or Cast screen, another device, or a Stream Deck" width="100%">

On Windows, in PowerShell:

```powershell
irm https://raw.githubusercontent.com/alexistb2904/DashHub/main/install.ps1 | iex
```

On Linux or macOS, in a terminal:

```sh
curl -fsSL https://raw.githubusercontent.com/alexistb2904/DashHub/main/install.sh | bash
```

The script downloads the latest release, checks its SHA-256 checksum and installs it for your account. Run it again to update. To remove DashHub, use [the uninstall command](docs/SETUP.md#uninstall). You can also download an installer from the [Releases page](https://github.com/alexistb2904/DashHub/releases/latest): `DashHub_x.y.z_x64-setup.exe` for Windows, or a `.deb`, a `.rpm` or an AppImage for Linux. A macOS build exists too, with fewer integrations.

On first launch, an assistant finds your screen, connects the apps you use and builds the pages. [Install and first launch](docs/SETUP.md) walks through it and lists the install script's options.

### 2. Pair a phone with a QR code

<img src="docs/media/readme/pair.webp" alt="A phone held up to a PC. The PC shows the DashHub pairing code, and the same code is in the phone's camera, ready to scan" width="100%">

Install the [Android app](docs/ANDROID.md), scan the code your PC shows, and the phone becomes a full-screen deck over Wi-Fi. USB and ADB over Wi-Fi are there if you want a wired panel. For an iPhone, an iPad or a Nest Hub, see [the screens below](#use-any-screen-you-have).

### 3. Tap a key

<img src="docs/media/readme/tap.webp" alt="The Gaming key is lit on the phone, and Forza Horizon 5 is running on the PC behind it, with the lights of the room in red" width="100%">

Your apps, your music and your volume are already there. In the picture, Gaming starts Forza and changes the lights. To add a key like that, open the editor on the PC and drag it onto the page.

## Use any screen you have

<img src="docs/media/readme/screens.webp" alt="The same setup on four screens: a phone, a tablet and a Google Nest Hub with DashHub pages, and the keys of a Stream Deck" width="100%">

| Screen                                            | How it connects                                                                   |
| :------------------------------------------------ | :-------------------------------------------------------------------------------- |
| **Android phone or tablet**                       | The free [Companion app](docs/ANDROID.md), from Android 5                         |
| **Older Android tablet**                          | [A small separate app](docs/ANDROID.md#android-23-to-44), from Android 2.3 to 4.4 |
| **iPad, iPhone, Echo Show, laptop, Raspberry Pi** | The address DashHub shows, opened in the browser                                  |
| **Google Nest Hub, Chromecast**                   | One click in DashHub, with no jailbreak or custom firmware                        |
| **Elgato Stream Deck**                            | [Its keys, over USB](docs/STREAMDECK.md)                                          |

Hold a phone on its side or upright: the page fits the screen either way. Each screen can show its own pages, and you choose whether it can only view or also control. [Screens](docs/SCREENS.md) lists the devices that were tested.

A phone can stay awake while it charges, then dim to a clock or go black when nobody touches it. From the PC you see each phone's battery and set its brightness, standby and volume. On a tablet that stays on the desk, DashHub can be the Android Home app.

## Put widgets on your PC desktop too

<img src="docs/media/readme/desktop.webp" alt="Six desktops, one after the other, each with DashHub widgets on its wallpaper: the PC load with the song, a calendar with the weather, a game library with friends, a work day with tasks and an AI agent, the planets in tonight's sky, and a single clock" width="100%">

No second screen at hand? The same widgets also live on the desktop of the PC, above the wallpaper and behind your windows. They are live and you can click them. Each monitor has its own layout, and widgets hidden behind your windows rest until you see them again.

1. In the settings, open **Desktop widgets** and turn on **Show the widgets on the desktop**.
2. Pick **Desktop** in the switch at the top of the editor, then a monitor. You see your real wallpaper.
3. Drag widgets onto it, or start from a page of the catalogue.

It works with the desktop app on Windows, macOS and Linux, and next to Wallpaper Engine. [Desktop widgets](docs/DESKTOP.md) says what was tested on each system.

## What you can do with it

### Launch games, change the volume, lock the PC

<img src="docs/media/readme/games.webp" alt="A tablet with twelve game covers, such as Forza Horizon 5, Hades and Cyberpunk 2077, the friends who are online, a key that picks a random game and a key that stops the game" width="100%">

A key can open an app or a game, send a hotkey, run a command, or do several things in a row. Faders set the volume of the PC, of each app or of Discord. There are pages for processor and graphics load, windows and saved window layouts, and a live dash for F1, Forza, Assetto Corsa and iRacing.

### Keep Discord in sight

<img src="docs/media/readme/discord.webp" alt="A Discord page on a tablet: the voice channels, the people in the call, the text chat, the song that is playing, and keys to mute, deafen, share the screen and leave" width="100%">

See who's talking, mute, deafen and read a text channel without leaving your game.

### Sing along

<img src="docs/media/readme/music.webp" alt="A tablet with the cover of Thriller and the controls on the left, and the words of Billie Jean in very large letters on the right, the current one in blue" width="100%">

The player shows the cover, the controls and the lyrics, in time with the song word by word. It follows Spotify, Deezer, Apple Music, YouTube Music, YouTube and whatever else plays on the PC.

### Answer Claude Code and Codex from the sofa

<img src="docs/media/readme/agents.webp" alt="Claude Code waits for a permission on a PC. The same question is on the phone in front of it, with Allow, Deny and Allow for this session" width="100%">

DashHub follows Claude Code, Codex, GitHub Copilot CLI, Cursor and eighteen other agents through their hooks. When one that supports it asks for permission, the request shows on your phone and you allow or deny it there. Each session also shows its live diffs, and a tile tracks your usage limits. See [AI agents](docs/AI_AGENTS.md).

### Run your home

<img src="docs/media/readme/home.webp" alt="A Nest Hub on a bedside table with the porch camera, the lights, the speaker and the blinds of the living room, the heating at 21.5 degrees, and keys for the lamp, movie mode and good night" width="100%">

Lights, heating, blinds, doors and cameras come from Home Assistant. Google Home, Sonos, TVs and most smart lights also work without it.

### Control your lights from your PC, phone or tablet

<img src="docs/media/readme/lights.webp" alt="A phone with three light faders and ten colored keys, such as Sunset, Ocean and Mint, in front of a PC with RGB fans and a light strip" width="100%">

Philips Hue, Govee, WiZ, LIFX, Nanoleaf, TP-Link Tapo and Kasa, Xiaomi Yeelight, Twinkly, Elgato, WLED and Lepro lights all show up in one list, next to the RGB lighting of your PC through OpenRGB. Turn them on or off, dim them, pick a color or a white, and start an effect from a key, a widget or an automation. They can also follow the music that's playing, or the colors of your screen like Ambilight. DashHub talks to these lights over your own network or Bluetooth.

#### How to control a Lepro LED strip from a PC

DashHub controls Lepro LED strips over Bluetooth, on Windows and Linux, without the Lepro app or a Lepro account:

1. Set up the strip once in the Lepro app, then close the app. The strip only takes one connection at a time, so disconnect it from Home Assistant too.
2. Keep the strip within Bluetooth range of the PC. There's nothing to pair.
3. In DashHub, turn on **Lights** in **Editor → Extensions**. The strip shows up after a few seconds.

You can then change its color, brightness and effects, color it LED by LED, or place it around your monitor so each LED takes the color of the part of the screen next to it. Some strips turn red when they show a dim white, and a color profile corrects that. Only the Lepro S1-5 has been tested so far. If you have another model, [tell us whether it works](https://github.com/alexistb2904/DashHub/issues).

[Set up your lights](docs/INTEGRATIONS.md#lights-govee-wiz-lifx-nanoleaf-tapo-kasa-yeelight-twinkly-lepro-and-openrgb) has the steps for each brand.

### Save the last 30 seconds of a game

<img src="docs/media/readme/clips.webp" alt="A phone with one very large key, Save the last 30 s, next to keys to record and to open the clips, four apps and the volume" width="100%">

Something great just happened? Press a key on your phone, or a keyboard shortcut, and the last 30 seconds land in a folder as a video. Each screen you record gets its own file.

The graphics card does the work, and nothing is written to the disk until you save a clip. On our test PC, recording a 1440p and a 1080p screen together took less than 10% of one processor core and about 125 MB of memory. Clips can run only while you play or during a Discord call. It is still experimental: [how to set up Clips](docs/INTEGRATIONS.md#clips).

### Automate the rest

<img src="docs/media/readme/automation.webp" alt="A phone with four keys, Movie night lit in red. The PC behind shows what that key does: turn off a light, open YouTube, set the Sonos volume and deafen Discord" width="100%">

Pick what starts it, such as a shortcut, a time, an app that comes to the front or a value, then what it does. One automation can turn the lights off, open YouTube and set the Sonos volume for a film. There are more than two hundred actions to pick from, and automations run on the PC even when no screen is open. Ready-made profiles bring their own, and a switch decides if they come along.

## Make it yours

<img src="docs/media/readme/editor.webp" alt="The DashHub editor on a PC, with the library on the left, the page in the middle and the settings of the player on the right. The phone in front shows the same page" width="100%">

Drag keys and widgets on a page, and the phone changes while you edit. Ready-made profiles cover gaming, streaming, sim racing, office work, music and the smart home, and programs such as Photoshop, Premiere Pro, Blender, Figma, VS Code and Minecraft. A program's profile opens by itself when the program comes to the front. See [The editor](docs/EDITOR.md) and [Button logic](docs/LOGIC.md), or [try the editor in your browser](https://dashhub.alexistb.com/demo/editor.html).

### Pick a theme, or make one

<img src="docs/media/readme/themes.webp" alt="Six screens, each in its own theme: green terminal text, purple with a game library, bright blue, candy pink, cream paper with a serif font, and deep ocean blue" width="100%">

Twelve themes come with DashHub, and [the store](https://dashhub.alexistb.com/themes) has more. Change the colors, the font and the corners to make your own, then share its code with anyone. A theme covers all your screens at once, in a light and a dark version. Set the hours for each, or let it follow the sun. It never moves your navigation bar without asking.

<table>
  <tr>
    <td width="33%"><img src="docs/media/readme/look-dashhub.webp" alt="The DashHub theme on a tablet and a phone: dark with red keys" width="100%"></td>
    <td width="33%"><img src="docs/media/readme/look-candy.webp" alt="The same pages in the Candy theme: light pink with rounded corners" width="100%"></td>
    <td width="33%"><img src="docs/media/readme/look-cobalt.webp" alt="The same pages in the Cobalt theme: bright blue with yellow" width="100%"></td>
  </tr>
  <tr>
    <td width="33%"><img src="docs/media/readme/look-paper.webp" alt="The same pages in the Paper theme: cream with a serif font" width="100%"></td>
    <td width="33%"><img src="docs/media/readme/look-terminal.webp" alt="The same pages in the Terminal theme: green text on black" width="100%"></td>
    <td width="33%"><img src="docs/media/readme/look-coral.webp" alt="The same pages in the Coral theme" width="100%"></td>
  </tr>
</table>

## More than 50 extensions, all free
<img width="100%" alt="The icons of 27 apps and games that work with DashHub, such as Spotify, Discord, Steam, Home Assistant, Claude Code, Minecraft and YouTube" src="https://github.com/user-attachments/assets/1996135a-3498-4889-8942-f1cebbd574cd" />

Spotify, Deezer, Apple Music, YouTube Music, Twitch, Kick, YouTube, OBS, Streamlabs, Streamer.bot, Home Assistant, Google Home, Sonos, Philips Hue, Elgato lights, Govee, WiZ, LIFX, Nanoleaf, Tapo, Kasa, Yeelight, Twinkly, Lepro, WLED, OpenRGB, Steam, Jellyfin, Plex, Kodi, Sonarr, Radarr, qBittorrent, Transmission, Android TV, Apple TV, Roku, LG and Samsung TVs, Denon, Yamaha, MIDI, OSC, Docker, Proxmox, Synology, TrueNAS, Unraid, Grafana, Voicemeeter, SteelSeries Sonar, Wallpaper Engine, GitHub, GitLab, Forgejo, Gitea, Jira, Linear, Todoist, Slack, Trello, your calendar, your mail and your 3D printer each have an extension that ships with DashHub. The [store](https://dashhub.alexistb.com/extensions) lists them next to the ones other people write, and the app installs those in one click. Writing your own takes a Python file of about thirty lines: start with [Writing a plugin](docs/PLUGINS.md).

## Private by default

Only the PC and the screens you allow can connect, each one as view only or with control. Data leaves the PC only when an extension needs it. [Privacy and security](docs/PRIVACY.md) says exactly what goes where.

## How it compares

|                                         |            DashHub            |                Stream Deck                |            Macro Deck            |        PhoneBox         |
| --------------------------------------- | :---------------------------: | :---------------------------------------: | :------------------------------: | :---------------------: |
| **Price**                               | **Free, everything included** |             Keys from $59.99              |      Free, phone app €8.99       |          Free           |
| **Android phone or tablet**             |        ✅ **Free app**        |                6 free keys                |      Paid app, or a browser      |           ✅            |
| **iPhone, iPad, any browser**           |              ✅               |           iOS app, 6 free keys            |                ✅                |           ✅            |
| **Widgets on the PC's desktop**         |              ✅               | A grid of keys, if you're a customer      |    With a third-party plugin     |           ❌            |
| **Built-in Bluetooth link**             |        ✅ **Android**         |                    ❌                     |                ❌                |           ❌            |
| **Google Nest Hub**                     |              ✅               |                    ❌                     |                ❌                |           ❌            |
| **Drives a Stream Deck**                |              ✅               |                    ✅                     | With a plugin, without the dials |           ❌            |
| **Live stats from CS2, Dota 2 and LoL** |              ✅               |          With plugins, some paid          |  With plugins, for a few games  | With a community add-on |
| **Allow or deny Claude Code and Codex** |              ✅               |         With a third-party plugin         |           In its beta            |           ✅            |
| **Lyrics in time with the music**       |      ✅ **Word by word**      |                    ❌                     |          With a plugin           |   Mostly line by line   |
| **Extension store**                     |        ✅ **All free**        |               Free and paid               |                ✅                |           ❌            |
| **Windows, Linux and macOS**            |              ✅               |                 No Linux                  |                ✅                |           ✅            |
| **Open source**                         |   ✅ **PC and phone apps**    |              Plugin SDK only              |        Not the phone apps        |           ✅            |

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
| **iPhone or iPad**          | iOS or iPadOS 15.4                                                                                                                  |
| **Any other browser**       | Chrome or Edge 95, Firefox 121, Safari 15.4                                                                                         |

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
| [Desktop widgets](docs/DESKTOP.md)                | Widgets on the desktop of the PC: setup, monitors, what was tested on each system                |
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
