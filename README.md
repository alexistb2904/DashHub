<p align="center">
  <img src="docs/media/logo.svg" alt="" width="112">
</p>

<h1 align="center">DashHub</h1>

<p align="center">
  <strong>Turn an old Android phone, a tablet or a Google Nest Hub into a touch dashboard and remote for your PC.</strong><br>
  A free, open source control deck for the screens you already own: an Android app, any browser, or a cast to a smart display.<br>
  Music with synced lyrics, Discord, your audio mixer, OBS, your lights and your AI coding agents, one tap away.
</p>

<p align="center">
  <a href="https://github.com/alexistb2904/DashHub/releases/latest"><img src="https://img.shields.io/badge/Download-for%20PC-E5484D?style=for-the-badge&logo=github&logoColor=white" alt="Download DashHub for PC"></a>
  <a href="https://github.com/alexistb2904/DashHub/releases/latest"><img src="https://img.shields.io/badge/Android-app-3DDC84?style=for-the-badge&logo=android&logoColor=white" alt="Android app"></a>
  <a href="https://dashhub.alexistb.com/demo/editor.html"><img src="https://img.shields.io/badge/Try%20the-editor-111111?style=for-the-badge&logo=googlechrome&logoColor=white" alt="Try the editor in your browser"></a>
  <a href="https://youtu.be/D9KbH6HgBWM"><img src="https://img.shields.io/badge/Watch-the%20film-FF0000?style=for-the-badge&logo=youtube&logoColor=white" alt="Watch the film"></a>
  <a href="https://discord.gg/JCHJynjHPg"><img src="https://img.shields.io/badge/Join-Discord-5865F2?style=for-the-badge&logo=discord&logoColor=white" alt="Join the Discord"></a>
</p>

<p align="center">
  <a href="https://dashhub.alexistb.com"><strong>Website</strong></a> ·
  <a href="https://dashhub.alexistb.com/docs/server">DashHub Server</a> ·
  <a href="https://github.com/alexistb2904/DashHub/releases">Changelog</a>
</p>

<p align="center">
  <a href="https://github.com/alexistb2904/DashHub/releases/latest"><img src="https://img.shields.io/github/v/release/alexistb2904/DashHub?style=flat-square&label=release&color=E5484D" alt="Latest release"></a>
  <a href="https://github.com/alexistb2904/DashHub/releases"><img src="https://img.shields.io/endpoint?url=https%3A%2F%2Fdashhub.alexistb.com%2Fapi%2Fv1%2Fbadge%2Fdownloads" alt="Downloads"></a>
  <a href="https://github.com/alexistb2904/DashHub/stargazers"><img src="https://img.shields.io/github/stars/alexistb2904/DashHub?style=flat-square&color=E5484D" alt="GitHub stars"></a>
  <a href="https://discord.gg/JCHJynjHPg"><img src="https://img.shields.io/discord/1578777258871623722?style=flat-square&logo=discord&logoColor=white&label=discord&color=5865F2" alt="Discord members online"></a>
  <a href="https://github.com/alexistb2904/DashHub/actions/workflows/test.yml?query=branch%3Amain"><img src="https://img.shields.io/github/actions/workflow/status/alexistb2904/DashHub/test.yml?branch=main&style=flat-square&label=tests" alt="Tests"></a>
  <img src="https://img.shields.io/badge/license-MIT-informational?style=flat-square" alt="MIT license">
</p>

<p align="center">
  <img src="https://img.shields.io/badge/PC-Windows%20%7C%20macOS%20%7C%20Linux%20%7C%20Docker-555?style=flat-square" alt="Runs on Windows, macOS, Linux and Docker">
  <img src="https://img.shields.io/badge/screens-Android%202.3%2B%20%7C%20Nest%20Hub%20%7C%20Chromecast%20%7C%20any%20browser-555?style=flat-square" alt="Android 2.3 and later, Nest Hub, Chromecast, any browser">
</p>

<p align="center">
  <img src="docs/media/christmas/hero.webp" alt="DashHub on an old tablet, a laptop, an old phone and a Nest Hub in a room decorated for Christmas, behind a sign that reads: Any screen becomes a control panel" width="100%">
</p>

DashHub runs on your PC (Windows, Linux or macOS) and shows pages of widgets and buttons on another screen over your local network. That screen can be an Android phone or tablet with the free Companion app, an iPad, a Nest Hub, an Echo Show, or anything else with a browser. You build the pages yourself in a desktop editor. It needs no account, and everything stays on your network. If you were about to buy a Stream Deck, try the phone in your drawer first.

<p align="center">
  <a href="https://youtu.be/D9KbH6HgBWM"><img src="docs/media/christmas/film.webp" alt="The start of the DashHub film: a gift opens on a new phone, tablet and Nest Hub, then the old ones wake up one by one and show DashHub" width="100%"></a>
</p>

<p align="center"><sub>The first nine seconds of the film. Click it to watch the rest on YouTube.</sub></p>

## An old Android phone or tablet as your PC dashboard

<img src="docs/media/christmas/android.webp" alt="The pairing window of the DashHub editor with its QR code, next to an Android phone that shows a DashHub page with the time, the weather, music and lyrics" width="100%">

Install DashHub Companion on a phone or tablet running Android 5 or later, scan the QR code the PC shows, and the device becomes a full-screen deck. It pairs over Wi-Fi. USB and ADB over Wi-Fi are there if you want a wired panel. The app can keep the screen awake while it charges and dim it to a clock or a black screen when nobody touches it. On a tablet that stays on the desk, you can make DashHub the Android Home app. Older tablets, from Android 2.3 to 4.4, can show the dashboard with [a small separate app](docs/ANDROID.md#android-23-to-44).

<img src="docs/media/christmas/companion.webp" alt="The Companion Apps settings on a laptop, with the display settings of a phone enlarged: full screen, keep screen awake while charging and active brightness" width="100%">

The PC shows each paired device's battery and connection, and sets its brightness, standby, ringer and media volume. The app is free, like every extension and the editor, and there's no trial that runs out. Get the APK from the [download page](https://dashhub.alexistb.com/download#android-companion) or from the [latest release](https://github.com/alexistb2904/DashHub/releases/latest), then follow the [Android setup guide](docs/ANDROID.md).

## A PC remote in any browser, on any device

<img src="docs/media/christmas/browser.webp" alt="A tablet with the lights, a laptop with music, a phone with Discord and a Nest Hub with the weather, under a sign that reads: No app? Open a browser" width="100%">

Without the app, open the address DashHub shows in Chrome, Safari, Firefox or Edge. An iPad, an iPhone, an Echo Show, an old laptop or a Raspberry Pi with a touch screen all work, and you can add the page to the home screen. A Google Nest Hub or another Cast display gets the page in one click, with no jailbreak or custom firmware. Each screen can show its own profile, and you choose whether it can only view or also control. [Screens](docs/SCREENS.md) lists the devices that were tested.

## What it does

### Answer your AI agents with a tap

<img src="docs/media/christmas/agents.webp" alt="A tablet showing agent sessions, usage limits and a Claude Code permission request with Allow and Deny buttons, next to a toy robot" width="100%">

DashHub follows Claude Code, Codex, GitHub Copilot CLI, Cursor and eighteen other agents through their hooks. When one that supports it asks for permission, the request shows on the screen and you allow or deny it there, without switching windows. Each session also shows its live diffs, and a tile tracks your usage limits. See [AI agents](docs/AI_AGENTS.md).

### Lightweight clipping

<img src="docs/media/christmas/clips.webp" alt="The Clips settings with the two screens to record on a small map, the shortcut and the notifications, next to a Nest Hub saying that 2 clips are saved" width="100%">

Something great just happened in your game? Press a key on your screen, or a keyboard shortcut, and the last 30 seconds land in a folder as a video. Pick the screens to record on a small map, like in the Windows display settings, and each one gets its own file. Tap the notification, on the Nest Hub or on the PC, and the folder opens with the clip selected.

The graphics card does the work, and nothing is written to the disk until you save a clip. On our test PC, recording a 1440p and a 1080p screen together took less than 10% of one processor core and about 125 MB of memory. You don't need OBS or your graphics card's own app, and Clips can run only while you play or during a Discord call. It is still experimental: [how to set up Clips](docs/INTEGRATIONS.md#clips).

### Control your lights from your PC, phone or tablet

Philips Hue, Govee, WiZ, LIFX, Nanoleaf, TP-Link Tapo and Kasa, Xiaomi Yeelight, Twinkly, Elgato, WLED and Lepro lights all show up in one list, next to the RGB lighting of your PC through OpenRGB. Turn them on or off, dim them, pick a color or a white, and start an effect from a key, a widget or an automation. They can also follow the music that's playing, or the colors of your screen like Ambilight. DashHub talks to these lights over your own network or Bluetooth.

#### How to control a Lepro LED strip from a PC

DashHub controls Lepro LED strips over Bluetooth, on Windows and Linux, without the Lepro app or a Lepro account:

1. Set up the strip once in the Lepro app, then close the app. The strip only takes one connection at a time, so disconnect it from Home Assistant too.
2. Keep the strip within Bluetooth range of the PC. There's nothing to pair.
3. In DashHub, turn on **Lights** in **Editor → Extensions**. The strip shows up after a few seconds.

You can then change its color, brightness and effects, color it LED by LED, or place it around your monitor so each LED takes the color of the part of the screen next to it. Some strips turn red when they show a dim white, and a color profile corrects that. Only the Lepro S1-5 has been tested so far. If you have another model, [tell us whether it works](https://github.com/alexistb2904/DashHub/issues).

[Set up your lights](docs/INTEGRATIONS.md#lights-govee-wiz-lifx-nanoleaf-tapo-kasa-yeelight-twinkly-lepro-and-openrgb) has the steps for each brand.

### A page for each thing you do

<img src="docs/media/christmas/discord.webp" alt="The Discord page on a Nest Hub: the voice channel, the channel messages, mic and output faders, and keys for mute, deafen and push to talk" width="360" align="right">

- Music, with lyrics synced word by word
- Discord: who's talking, mute, deafen, a text channel
- Your audio mixer as faders: SteelSeries Sonar, Windows volume, Discord output
- Streaming: OBS and Streamlabs scenes, Twitch, Kick and YouTube chat, alerts for follows and subs
- Your PC: apps, windows and saved window layouts, power keys, CPU and GPU load
- Sim racing: a live dash for F1, Forza, Assetto Corsa and iRacing
- Buttons and macros: a hotkey, an app, a command, or several actions in a row

The full list is in [Apps and devices](docs/INTEGRATIONS.md).

<br clear="right">

### More than 50 extensions, all free

<img src="docs/media/christmas/extensions.webp" alt="An advent calendar with the icon of an app behind each door, under a sign that reads: 50+ extensions" width="100%">

Spotify, Deezer, Apple Music, Twitch, Kick, YouTube, OBS, Streamlabs, Streamer.bot, Home Assistant, Google Home, Sonos, Philips Hue, Elgato lights, Govee, WiZ, LIFX, Nanoleaf, Tapo, Kasa, Yeelight, Twinkly, Lepro, WLED, OpenRGB, Steam, Jellyfin, Plex, Kodi, Sonarr, Radarr, qBittorrent, Transmission, Android TV, Apple TV, Roku, LG and Samsung TVs, Denon, Yamaha, MIDI, OSC, Docker, Proxmox, Synology, TrueNAS, Unraid, Grafana, Voicemeeter, SteelSeries Sonar, GitHub, GitLab, Jira, Linear, Todoist, Slack, Trello, your calendar, your mail and your 3D printer each have an extension that ships with DashHub. The [store](https://dashhub.alexistb.com/extensions) lists them next to the ones other people write, and the app installs those in one click. Writing your own takes a Python file of about thirty lines: start with [Writing a plugin](docs/PLUGINS.md).

### Build every page yourself

<img src="docs/media/christmas/editor.webp" alt="The DashHub editor with its widget library, a page and the settings of the music player. The player widget is lifted off the page, and a phone shows the same page" width="100%">

Drag a widget in, resize it, point a key at a hotkey or an app, and the screen updates while you edit. A key can run several actions in a row and branch on a condition. The page catalogue also has ready-made profiles for gaming, streaming, sim racing, office work, music and the smart home, and for programs such as Photoshop, Premiere Pro, After Effects, DaVinci Resolve, Blender, Figma, VS Code, PowerPoint and Minecraft. A program's profile opens by itself when the program comes to the front. See [The editor](docs/EDITOR.md) and [Button logic](docs/LOGIC.md).

### Automate your PC and your home

<img src="docs/media/christmas/automations.webp" alt="The automation editor with an automation called Movie night. Its list of triggers and its five actions are enlarged: lights off, a Hue scene, an app, the Sonos volume and a message on the Google speakers" width="100%">

An automation starts at a set time, when a timer ends, when a condition turns true, or when you press a keyboard shortcut or click a mouse button in any app. It then runs its actions in order. The one above gets the room ready for a film: it turns the lights off, sets a Hue scene, opens Jellyfin, sets the Sonos volume and tells the house on the Google speakers. There are more than two hundred actions to pick from, and automations run on the PC even when no screen is open.

### Make it look like you

<img src="docs/media/christmas/themes.webp" alt="The same DashHub page in four themes: blue on a tablet, green on a laptop, pink on a phone and gold on a Nest Hub" width="100%">

Pick a theme, set the hours, or let it follow the sun. The accent colour is yours to choose too.

### Private by default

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

### Minimum versions

| Device                      | Minimum version                                                                                                                    |
| :-------------------------- | :--------------------------------------------------------------------------------------------------------------------------------- |
| **Windows PC**              | Windows 10, 64-bit                                                                                                                 |
| **Linux PC**                | Ubuntu 22.04, Debian 12 or another distribution at least as recent, 64-bit (x86_64)                                                |
| **Mac**                     | Apple Silicon or Intel                                                                                                             |
| **Android phone or tablet** | Android 5 with the Companion app, and Android System WebView 95 or later                                                           |
| **Older Android device**    | Android 2.3 to 4.4 with [a small separate app](docs/ANDROID.md#android-23-to-44). The PC then needs Chrome, Edge, Brave or Chromium |
| **iPhone or iPad**          | iOS or iPadOS 17                                                                                                                   |
| **Any other browser**       | Chrome or Edge 95, Firefox 121, Safari 17                                                                                          |

## Documentation

| Guide                                             | What's in it                                                                                       |
| ------------------------------------------------- | -------------------------------------------------------------------------------------------------- |
| [Install and first launch](docs/SETUP.md)         | The setup assistant, themes, where your data lives, what works on each platform                    |
| [Screens](docs/SCREENS.md)                        | Cast displays, browsers, Echo Show, and what happens when the PC sleeps                            |
| [Android Companion](docs/ANDROID.md)              | Pairing a phone or tablet, the dedicated tablet mode, USB and ADB, managing it from the PC         |
| [AI agents](docs/AI_AGENTS.md)                    | What the Hub shows for each agent, and how to install the hooks                                    |
| [Link Discord](docs/DISCORD.md)                   | Creating the small Discord app DashHub needs, step by step                                         |
| [Apps and devices](docs/INTEGRATIONS.md)          | OBS, Twitch, Kick, YouTube, Spotify, Home Assistant, lights, work apps, sim racing, windows, NAS   |
| [The editor](docs/EDITOR.md)                      | Pages, profiles, sequences, importing and exporting a profile                                      |
| [Privacy and security](docs/PRIVACY.md)           | Who can connect, view or control access, and what data leaves the PC                               |
| [Linux](docs/LINUX.md) and [macOS](docs/MACOS.md) | Installing on each, permissions and limits                                                         |
| [DashHub Server](docs/SERVER.md)                  | Hosting DashHub 24/7 on a Linux box or in Docker, with your PCs linked to it                       |
| [Writing a plugin](docs/PLUGINS.md)               | Your own extension, with the reference in [PLUGIN_API.md](docs/PLUGIN_API.md)                      |
| [Webhooks](docs/WEBHOOKS.md)                      | Values, banners, page changes and sequences sent by scripts, Home Assistant or a CI job            |
| [Build from source](docs/BUILD.md)                | Running the server alone, building the desktop app and the installers                              |

[docs/](docs/README.md) lists everything.

## Contributing

Bug reports, ideas, translations and pull requests are welcome. [CONTRIBUTING.md](CONTRIBUTING.md) explains how to run DashHub from source, which checks to run and how the code is written. Report a security problem privately, as [SECURITY.md](SECURITY.md) explains.

## Sponsor

DashHub is free, open source and built in my spare time. If it earned a spot on your desk, a sponsorship pays for the hosting of the extension store, and keeps the project moving.

<p align="center">
  <a href="https://github.com/sponsors/alexistb2904"><img src="https://img.shields.io/badge/Sponsor-alexistb2904-BF3989?style=for-the-badge&logo=githubsponsors&logoColor=white" alt="Sponsor alexistb2904 on GitHub"></a>
</p>

Not ready to give money? A star on the repository, a bug report or a word to a friend helps just as much.
