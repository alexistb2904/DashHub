<p align="center">
  <img src="docs/media/logo.svg" alt="" width="112">
</p>

<h1 align="center">DashHub</h1>

<p align="center">
  <strong>Turn a spare screen into a touch control deck for your PC.</strong><br>
  An old phone, a tablet or a Google Nest Hub: anything with a browser on your network works.<br>
  Music with synced lyrics, Discord, your audio mixer, OBS, your lights and your AI coding agents, one tap away.
</p>

<p align="center">
  <a href="https://github.com/alexistb2904/DashHub/releases/latest"><strong>Download</strong></a> ·
  <a href="https://dashhub.alexistb.com">Website</a> ·
  <a href="https://dashhub.alexistb.com/demo/editor.html">Try the editor in your browser</a> ·
  <a href="https://www.youtube.com/watch?v=jbH5P3Oc31g">Watch the demo</a>
</p>

<p align="center">
  <a href="https://github.com/alexistb2904/DashHub/releases/latest"><img src="https://img.shields.io/github/v/release/alexistb2904/DashHub?label=release" alt="Latest release"></a>
  <a href="https://github.com/alexistb2904/DashHub/actions/workflows/release.yml"><img src="https://img.shields.io/github/actions/workflow/status/alexistb2904/DashHub/release.yml?label=build" alt="Build status"></a>
  <a href="https://github.com/alexistb2904/DashHub/releases"><img src="https://img.shields.io/endpoint?url=https%3A%2F%2Fdashhub.alexistb.com%2Fapi%2Fv1%2Fbadge%2Fdownloads" alt="Downloads"></a>
  <img src="https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-informational" alt="Platforms: Windows, macOS, Linux">
  <a href="https://github.com/alexistb2904/DashHub/commits/main"><img src="https://img.shields.io/github/last-commit/alexistb2904/DashHub" alt="Last commit"></a>
</p>

<p align="center">
  <img src="docs/media/showcase-hero.webp" alt="The screen on your desk is now a control deck for your PC. A Nest Hub running DashHub with the clock, Discord voice, the weather, a music player with synced lyrics and the mic and headset keys" width="100%">
</p>

DashHub runs on your PC and shows pages of widgets on another screen over your local network. You build the pages yourself in a desktop editor. It's free and open source, it needs no account, and everything stays on your network.

<p align="center">
  <a href="market/public/home/film.mp4"><img src="docs/media/showcase.webp" alt="The DashHub film: the camera moves in on a Nest Hub on a desk at night, then its pages change one after the other: music with lyrics, Discord, the audio mixer, the stream and the PC" width="100%"></a>
</p>

<p align="center"><sub>Eleven seconds of the film. Click it to watch all thirty with sound.</sub></p>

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

The full list is in [Apps and devices](docs/INTEGRATIONS.md).

<br clear="right">

### Extensions for the tools you already use

<img src="docs/media/showcase-extensions.webp" alt="Extensions for the tools you already use. Three Nest Hubs showing the Home Assistant, Spotify and Twitch pages" width="100%">

Spotify, Twitch, YouTube, OBS, Home Assistant, Google Home, Philips Hue and Elgato lights are each an extension you turn on in the editor. Writing your own takes a Python file of about thirty lines: start with [Writing a plugin](docs/PLUGINS.md).

### Build every page yourself

<img src="docs/media/showcase-editor.webp" alt="Build every page yourself. The DashHub editor with the music player selected, and a Nest Hub showing the same page" width="100%">

Drag a widget in, resize it, point a key at a hotkey or an app, and the screen updates while you edit. A key can run several actions in a row and branch on a condition. Automations run on their own at a set time or when a condition turns true. See [The editor](docs/EDITOR.md) and [Button logic](docs/LOGIC.md).

### Any screen you own

<img src="docs/media/showcase-screens.webp" alt="Any screen you own. DashHub on a Nest Hub, a tablet and an old phone" width="100%">

A Nest Hub, a tablet, an old phone or an Echo Show: anything with a browser on your network works. Each screen can show its own profile. [Screens](docs/SCREENS.md) lists the devices that were tested.

### Dark at night, light by day

<img src="docs/media/showcase-themes.webp" alt="The same DashHub page split in two: dark on the left, light on the right" width="100%">

Pick a theme, set the hours, or let it follow the sun. The accent colour is yours to choose too.

### Private by default

Only the PC and the screens you allow can connect, each one as view only or with control. Data leaves the PC only when an extension needs it. [Privacy and security](docs/PRIVACY.md) says exactly what goes where.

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

### Android Companion

Use an Android phone or tablet as a dedicated DashHub screen. The companion pairs over Wi-Fi, can keep the screen awake while charging and lets you adjust its display settings from the PC. DashHub still runs on your computer. See the [Android setup guide](https://dashhub.alexistb.com/docs/android) or check the [download page](https://dashhub.alexistb.com/download#android-companion) for a public APK. The browser still works without the app.

## Documentation

| Guide | What's in it |
| --- | --- |
| [Install and first launch](docs/SETUP.md) | The setup assistant, themes, where your data lives, what works on each platform |
| [Screens](docs/SCREENS.md) | Cast displays, browsers, Echo Show, and what happens when the PC sleeps |
| [AI agents](docs/AI_AGENTS.md) | What the Hub shows for each agent, and how to install the hooks |
| [Link Discord](docs/DISCORD.md) | Creating the small Discord app DashHub needs, step by step |
| [Apps and devices](docs/INTEGRATIONS.md) | OBS, Streamlabs, Twitch, YouTube, Spotify, Home Assistant, Google Home, lights, network, batteries |
| [The editor](docs/EDITOR.md) | Pages, profiles, sequences, importing and exporting a profile |
| [Privacy and security](docs/PRIVACY.md) | Who can connect, view or control access, and what data leaves the PC |
| [Linux](docs/LINUX.md) and [macOS](docs/MACOS.md) | Installing on each, permissions and limits |
| [Writing a plugin](docs/PLUGINS.md) | Your own extension, with the reference in [PLUGIN_API.md](docs/PLUGIN_API.md) |
| [Webhooks](docs/WEBHOOKS.md) | Values, banners, page changes and sequences sent by scripts, Home Assistant or a CI job |
| [Build from source](docs/BUILD.md) | Running the server alone, building the desktop app and the installers |

[docs/](docs/README.md) lists everything.

## Image credits

The pictures here and in [docs/](docs/README.md) show real works under free licences. The songs are by Josh Woodward ("The Raven and the Swan", "Bloom" and "Golden Sunrise"), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), from [joshwoodward.com](https://www.joshwoodward.com/). The game on the monitor is *Chickenhare and the Treasure of Spiking Beard*, from [screenshots by Sbounzone](https://commons.wikimedia.org/wiki/File:Screenshot_of_Chickenhare_and_the_Treasure_of_Spiking_Beard_in_a_world.jpg) under CC0. The avatars and the camera picture are CC0 or public domain photos from Flickr and rawpixel. People, channels, messages and projects on screen are made up.
