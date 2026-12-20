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
  <a href="https://youtu.be/j8EKNkZ57dc?si=aGhMFSSSHMhkY3u3"><img src="https://img.shields.io/badge/Watch-the%20demo-FF0000?style=for-the-badge&logo=youtube&logoColor=white" alt="Watch the demo"></a>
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
  <img src="https://img.shields.io/badge/screens-Android%20%7C%20Nest%20Hub%20%7C%20Chromecast%20%7C%20any%20browser-555?style=flat-square" alt="Android,IOS, Nest Hub, Chromecast, any browser">
</p>

<p align="center">
  <img src="docs/media/showcase-android.webp" alt="Your old Android is now a control deck for your PC. DashHub on an old Android phone, an old tablet and a Nest Hub, showing the clock, Discord voice, a music player with synced lyrics and the mic and headset keys" width="100%">
</p>

DashHub runs on your PC (Windows, Linux or macOS) and shows pages of widgets and buttons on another screen over your local network. That screen can be an Android phone or tablet with the free Companion app, an iPad, a Nest Hub, an Echo Show, or anything else with a browser. You build the pages yourself in a desktop editor. It needs no account, and everything stays on your network. If you were about to buy a Stream Deck, try the phone in your drawer first.

<p align="center">
  <a href="market/public/home/film.mp4"><img src="docs/media/showcase.webp" alt="The DashHub film: the camera moves in on a Nest Hub on a desk at night, then its pages change one after the other: music with lyrics, Discord, the audio mixer, the stream and the PC" width="100%"></a>
</p>

<p align="center"><sub>Eleven seconds of the film. Click it to watch all thirty with sound.</sub></p>

## An old Android phone or tablet as your PC dashboard

<img src="docs/media/showcase-free.webp" alt="The Android app is free. So is everything else. An Android phone showing a Claude Code permission request, with a tablet showing the audio mixer behind it" width="100%">

Install DashHub Companion on a phone or tablet running Android 5 or later, scan the QR code the PC shows, and the device becomes a full-screen deck. It pairs over Wi-Fi. USB and ADB over Wi-Fi are there if you want a wired panel. The app can keep the screen awake while it charges and dim it to a clock or a black screen when nobody touches it. On a tablet that stays on the desk, you can make DashHub the Android Home app.

<img src="docs/media/showcase-companion.webp" alt="Set the phone's screen from your PC. The Companion Apps settings in the DashHub editor list a desk phone and an old tablet, next to the display settings: full screen, keep screen awake while charging and active brightness" width="100%">

The PC shows each paired device's battery and connection, and sets its brightness, standby, ringer and media volume. The app is free, like every extension and the editor, and there's no trial that runs out. Get the APK from the [download page](https://dashhub.alexistb.com/download#android-companion) or from the [latest release](https://github.com/alexistb2904/DashHub/releases/latest), then follow the [Android setup guide](docs/ANDROID.md).

## A PC remote in any browser, on any device

<img src="docs/media/showcase-browser.webp" alt="If it has a browser, it's a deck. DashHub on an old laptop, a Nest Hub, a tablet and an old phone" width="100%">

Without the app, open the address DashHub shows in Chrome, Safari, Firefox or Edge. An iPad, an iPhone, an Echo Show, an old laptop or a Raspberry Pi with a touch screen all work, and you can add the page to the home screen. A Google Nest Hub or another Cast display gets the page in one click, with no jailbreak or custom firmware. Each screen can show its own profile, and you choose whether it can only view or also control. [Screens](docs/SCREENS.md) lists the devices that were tested.

## What it does

### Answer your AI agents with a tap

<img src="docs/media/showcase-agents.webp" alt="Answer your AI agents from your desk. A Nest Hub showing the agent sessions and a Claude Code permission request with Allow and Deny buttons" width="100%">

DashHub follows Claude Code, Codex, GitHub Copilot CLI and seven other agents through their hooks. When one asks for permission, the request shows on the screen and you allow or deny it there, without switching windows. Each session also shows its live diffs, and a tile tracks your usage limits. See [AI agents](docs/AI_AGENTS.md).

### A page for each thing you do

<img src="docs/media/showcase-discord.webp" alt="The Discord page on a Nest Hub: the voice channel, the channel messages, mic and output faders, and keys for mute, deafen and push to talk" width="360" align="right">

- Music, with lyrics synced word by word
- Discord: who's talking, mute, deafen, a text channel
- Your audio mixer as faders: SteelSeries Sonar, Windows volume, Discord output
- Streaming: OBS and Streamlabs scenes, Twitch chat, alerts for follows and subs
- Your PC: apps, power keys, CPU and GPU load
- Buttons and macros: a hotkey, an app, a command, or several actions in a row

The full list is in [Apps and devices](docs/INTEGRATIONS.md).

<br clear="right">

### 35 extensions, all free

<img src="docs/media/showcase-all.webp" alt="Your whole desk on one screen. A wall of DashHub extension pages: Discord, AI agents, OBS, Spotify, Home Assistant, Twitch, the Sonar mixer, the media player, Philips Hue, the weather, YouTube and Streamlabs" width="100%">

Spotify, Twitch, YouTube, OBS, Streamlabs, Streamer.bot, Home Assistant, Google Home, Sonos, Philips Hue, Elgato lights, Govee, WiZ, LIFX, Nanoleaf, OpenRGB, Steam, Jellyfin, Plex, Kodi, Voicemeeter, SteelSeries Sonar, GitHub, Slack, Trello, your calendar, your mail and your 3D printer each have an extension that ships with DashHub. The [store](https://dashhub.alexistb.com/extensions) lists them next to the ones other people write, and the app installs those in one click. Writing your own takes a Python file of about thirty lines: start with [Writing a plugin](docs/PLUGINS.md).

### Build every page yourself

<img src="docs/media/showcase-editor.webp" alt="Build every page yourself. The DashHub editor with the music player selected, and a Nest Hub showing the same page" width="100%">

Drag a widget in, resize it, point a key at a hotkey or an app, and the screen updates while you edit. A key can run several actions in a row and branch on a condition. Automations run on their own at a set time, when a condition turns true, or when you press a keyboard shortcut or click a mouse button in any app. See [The editor](docs/EDITOR.md) and [Button logic](docs/LOGIC.md).

### Make it look like you

<img width="3840" height="2160" alt="58ab0297-fe65-4373-abe3-719c18abfa85" src="https://github.com/user-attachments/assets/691bb38a-b96c-4b41-b0c5-70dbadb27c10" />

Pick a theme, set the hours, or let it follow the sun. The accent colour is yours to choose too.

### Full Automation Control

<img width="100%" alt="showcase-automations" src="https://github.com/user-attachments/assets/1d2aa44a-8cc6-4cd5-a687-a4a64a11131c" />

Use the DashHub automation engine to automate almost anything !

### Private by default

Only the PC and the screens you allow can connect, each one as view only or with control. Data leaves the PC only when an extension needs it. [Privacy and security](docs/PRIVACY.md) says exactly what goes where.

## How it compares

<img src="docs/media/showcase-compare.webp" alt="One deck ticks every box. A table comparing DashHub, Macro Deck and PhoneBox on the Android app, browser support, Nest Hub and Cast screens, AI agent requests, synced lyrics and the extension store" width="100%">

DashHub, [Macro Deck](https://macro-deck.app) and [PhoneBox](https://github.com/ersinkoc/phonebox) are all open source decks for a spare screen. The table shows what each project's own site and README said in December 2026. "Not listed" means those pages don't mention it.

| | DashHub | Macro Deck | PhoneBox |
| --- | --- | --- | --- |
| Android app | Free | Paid after a 7 day trial | Free |
| iPhone and iPad | Browser, added to the home screen | App, paid after a 7 day trial | Experimental, built from source |
| Any browser on your network | Yes | Yes, with fewer features than the app | Not listed |
| Nest Hub and Cast screens | Yes | Not listed | Not listed |
| Answer AI agent requests | Yes | Not listed | Yes |
| Lyrics synced to the music | Yes | Not listed | Yes |
| Extension store | Yes | Yes | Not listed |
| Licence | MIT | Apache 2.0 | MIT |

The site has longer comparisons: [DashHub vs Macro Deck](https://dashhub.alexistb.com/compare/macro-deck) and [DashHub vs Stream Deck](https://dashhub.alexistb.com/compare/stream-deck).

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

## Documentation

| Guide | What's in it |
| --- | --- |
| [Install and first launch](docs/SETUP.md) | The setup assistant, themes, where your data lives, what works on each platform |
| [Screens](docs/SCREENS.md) | Cast displays, browsers, Echo Show, and what happens when the PC sleeps |
| [Android Companion](docs/ANDROID.md) | Pairing a phone or tablet, the dedicated tablet mode, USB and ADB, managing it from the PC |
| [AI agents](docs/AI_AGENTS.md) | What the Hub shows for each agent, and how to install the hooks |
| [Link Discord](docs/DISCORD.md) | Creating the small Discord app DashHub needs, step by step |
| [Apps and devices](docs/INTEGRATIONS.md) | OBS, Streamlabs, Twitch, YouTube, Spotify, Home Assistant, Google Home, lights, network, batteries |
| [The editor](docs/EDITOR.md) | Pages, profiles, sequences, importing and exporting a profile |
| [Privacy and security](docs/PRIVACY.md) | Who can connect, view or control access, and what data leaves the PC |
| [Linux](docs/LINUX.md) and [macOS](docs/MACOS.md) | Installing on each, permissions and limits |
| [DashHub Server](docs/SERVER.md) | Hosting DashHub 24/7 on a Linux box or in Docker, with your PCs linked to it |
| [Writing a plugin](docs/PLUGINS.md) | Your own extension, with the reference in [PLUGIN_API.md](docs/PLUGIN_API.md) |
| [Webhooks](docs/WEBHOOKS.md) | Values, banners, page changes and sequences sent by scripts, Home Assistant or a CI job |
| [Build from source](docs/BUILD.md) | Running the server alone, building the desktop app and the installers |

[docs/](docs/README.md) lists everything.

## Contributing

Bug reports, ideas, translations and pull requests are welcome. [CONTRIBUTING.md](CONTRIBUTING.md) explains how to run DashHub from source, which checks to run and how the code is written. Report a security problem privately, as [SECURITY.md](SECURITY.md) explains.

## Image credits

The pictures here and in [docs/](docs/README.md) show real works under free licences. The songs are by Josh Woodward ("The Raven and the Swan", "Bloom" and "Golden Sunrise"), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), from [joshwoodward.com](https://www.joshwoodward.com/). The game on the monitor is *Chickenhare and the Treasure of Spiking Beard*, from [screenshots by Sbounzone](https://commons.wikimedia.org/wiki/File:Screenshot_of_Chickenhare_and_the_Treasure_of_Spiking_Beard_in_a_world.jpg) under CC0. The avatars and the camera picture are CC0 or public domain photos from Flickr and rawpixel. People, channels, messages and projects on screen are made up.

## Sponsor

DashHub is free, open source and built in my spare time. If it earned a spot on your desk, a sponsorship pays for the hosting of the extension store, and keeps the project moving.

<p align="center">
  <a href="https://github.com/sponsors/alexistb2904"><img src="https://img.shields.io/badge/Sponsor-alexistb2904-BF3989?style=for-the-badge&logo=githubsponsors&logoColor=white" alt="Sponsor alexistb2904 on GitHub"></a>
</p>

Not ready to give money? A star on the repository, a bug report or a word to a friend helps just as much.
