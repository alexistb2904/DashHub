# DashHub documentation

New here? Read [Install DashHub](getting-started/install.md), then [First launch](getting-started/first-launch.md).

- [Getting started](#getting-started): install DashHub and open it for the first time.
- [Screens](#screens): what you put DashHub on: Cast displays, Android, browsers, Stream Deck and the desktop.
- [Using DashHub](#using-dashhub): the editor, profiles, automations, AI agents and privacy.
- [Apps and devices](#apps-and-devices): one page per app, device or family.
- [DashHub Server](#dashhub-server): DashHub on a machine that stays on.
- [Write an extension](#write-an-extension): a tutorial, from the template to the marketplace.
- [Reference](#reference): the extension API and the format of `deck.json`, to look things up.
- [Development](#development): for the people who build, test and release DashHub.
- [For AI agents](#for-ai-agents): dense pages to give to an AI that writes an extension or a widget.

## Getting started

Install DashHub and open it for the first time.

| Page | What it covers |
| --- | --- |
| [Install DashHub](getting-started/install.md) | Install DashHub on Windows, Linux or macOS with one command or with an installer. |
| [First launch](getting-started/first-launch.md) | What the assistant asks the first time, and where to change the look, the pages and the tray options later. |
| [Platforms and minimum versions](getting-started/platforms.md) | What works on Windows, Linux and macOS, and the oldest browsers and Android versions a screen can use. |
| [DashHub on Linux](getting-started/linux.md) | Install DashHub on Linux, update it, and set up the AppImage and the keyboard and mouse triggers. |
| [What each extension needs on Linux](getting-started/linux-integrations.md) | The programs and permissions each extension uses on Linux, SteelSeries headsets and the known limits. |
| [DashHub on macOS](getting-started/macos.md) | What works on a Mac, what does not, and the permissions DashHub asks for. |
| [Uninstall DashHub](getting-started/uninstall.md) | Remove DashHub from Windows, Linux or macOS, with or without your settings. |

## Screens

What you put DashHub on: Cast displays, Android, browsers, Stream Deck and the desktop.

| Page | What it covers |
| --- | --- |
| [Which screens work](screens/overview.md) | The kinds of screens DashHub can use, and what they show while the PC is off. |
| [Nest Hub and Google Cast displays](screens/cast.md) | Which Google Cast devices work, with or without touch, and what DashHub does when a cast stops. |
| [Browsers, tablets and Echo Show](screens/browser.md) | Open DashHub in a browser on a tablet, a phone, a Raspberry Pi or an Echo Show, and add it to the home screen. |
| [The navigation bar](screens/navigation-bar.md) | Choose when the bar that switches pages shows, on which side, and how you change pages. |
| [Android Companion](screens/android.md) | Connect an Android phone or tablet to DashHub over Wi-Fi or Bluetooth with the Companion app. |
| [Manage an Android screen from the PC](screens/android-settings.md) | Battery, brightness, sensors, shortcuts and diagnostics of a phone or tablet that runs the Companion. |
| [Dedicated Android tablet](screens/android-dedicated-tablet.md) | Turn an Android tablet into a permanent DashHub screen and look after its battery. |
| [Phone as a keyboard, mouse or remote](screens/android-keyboard-infrared.md) | Use an Android phone as a Bluetooth keyboard and mouse, or as an infrared remote. |
| [Android over USB and ADB](screens/android-usb-adb.md) | Connect an Android device over a USB cable or ADB over Wi-Fi, and wake it when DashHub starts. |
| [Android 2.3 to 4.4](screens/old-android.md) | Show your dashboard on a very old Android tablet with DashHub Viewer. |
| [Direct connection](screens/direct-connection.md) | Link a phone and a PC with a hotspot or Bluetooth when the Wi-Fi keeps devices apart. |
| [Backup address for a screen](screens/backup-address.md) | Let a screen switch to a second DashHub when its own computer goes offline. |
| [Connection problems](screens/connection-problems.md) | What to check when a screen does not show up or cannot reach the PC. |
| [Elgato Stream Deck](screens/stream-deck.md) | Put DashHub buttons and widgets on a Stream Deck, share it with the Elgato app, and see the supported models. |
| [What Stream Deck keys show](screens/stream-deck-keys.md) | What each widget draws on Stream Deck keys, with gestures, PIN codes, themes and extension widgets. |
| [Stream Deck dials and touch strip](screens/stream-deck-dials.md) | Set what the dials and the touch strip of a Stream Deck + do on each page. |
| [Desktop widgets](screens/desktop-widgets.md) | Put DashHub widgets on the desktop of your computer, above the wallpaper, and what they cost. |

## Using DashHub

The editor, profiles, automations, AI agents and privacy.

| Page | What it covers |
| --- | --- |
| [The editor](using/editor.md) | Place widgets on the grid, let a page scroll, and play the built-in tutorials. |
| [Ready-made pages](using/page-catalogue.md) | Add ready-made pages and profiles from the catalogue. |
| [Profiles](using/profiles.md) | Group pages in profiles that open by themselves with an app, at set times or on an event. |
| [Automations and sequences](using/automations.md) | Give a button several actions, or let DashHub run actions on its own. |
| [Turn extensions on and off](using/extensions.md) | Every app and device is an extension you turn on or off in the editor. |
| [The AI assistant](using/ai-assistant.md) | Ask the AI of the editor to build or change your pages, choose the model, and control what it does. |
| [Import and export](using/import-export.md) | Save a profile to a file, share it, import one, or let your own AI build one. |
| [AI coding agents](using/ai-agents.md) | Follow Claude Code, Codex and other coding agents, and answer their requests from a screen. |
| [Connect your AI agents](using/ai-agents-connect.md) | Install the hooks of each coding agent, also in WSL, on another PC or with several accounts. |
| [AI agent quotas](using/ai-agents-quotas.md) | Which agent accounts DashHub can read quotas from, and where it finds the sign-in. |
| [Activity](using/activity.md) | See your time at the PC, in games and in projects, and leave out what you don't want counted. |
| [Lines and time spent with AI](using/activity-ai-lines.md) | How Activity counts the lines your AI agents changed and the time you spent with them. |
| [Activity storage and platform support](using/activity-privacy.md) | What Activity saves, for how long, who can see it, and what each system can measure. |
| [Webhooks](using/webhooks.md) | Push values, banners and pages to your screens from any program that can send an HTTP request. |
| [Privacy and security](using/privacy.md) | Who can connect to DashHub, what it keeps, and everything that leaves your PC. |

## Apps and devices

One page per app, device or family.

| Page | What it covers |
| --- | --- |
| [Apps and devices](integrations/overview.md) | Everything the pages can show, and how to connect an extension. |
| [OBS Studio and Streamlabs Desktop](integrations/obs-streamlabs.md) | Connect OBS Studio or Streamlabs Desktop to switch scenes, stream, record and mix from a screen. |
| [Twitch](integrations/twitch.md) | Create your own Twitch app and show your channel, its chat and its alerts. |
| [Kick](integrations/kick.md) | Create your own Kick app to show your channel, and add the chat and the events. |
| [YouTube](integrations/youtube.md) | Create your own Google app and follow your YouTube live stream. |
| [Discord](integrations/discord.md) | Link Discord to see your voice channel, mute, change volumes and read messages from a screen. |
| [Slack](integrations/slack.md) | Show your unread Slack mentions and direct messages. |
| [Spotify](integrations/spotify.md) | Control the Spotify app on this computer, or link your account with the Spotify Web API. |
| [Deezer](integrations/deezer.md) | Control the Deezer desktop app from your screens. |
| [Apple Music](integrations/apple-music.md) | Control Apple Music through Cider, the Music app or the Windows app. |
| [YouTube Music](integrations/youtube-music.md) | Control YouTube Music through one of the two apps DashHub can talk to. |
| [Home Assistant](integrations/home-assistant.md) | Connect Home Assistant and put your entities, scenes and cameras on your pages. |
| [MQTT](integrations/mqtt.md) | Show and control what talks to your own MQTT broker, such as Zigbee2MQTT, Tasmota or ESPHome. |
| [Google Home](integrations/google-home.md) | Play on Nest speakers and Cast devices, run Google Home routines and more. |
| [Lights](integrations/lights.md) | Connect Philips Hue, Elgato, Govee, WiZ, LIFX, Nanoleaf, Tapo, Kasa and other lights. |
| [Lights that follow music, the PC or the screen](integrations/lights-effects.md) | Make lights follow a song, a value or the screen, correct their colors, and get warned by a light. |
| [WLED](integrations/wled.md) | Drive the LED strips and panels that run WLED on your network. |
| [Sonos](integrations/sonos.md) | Control your Sonos speakers and rooms without an account. |
| [Universal remote](integrations/universal-remote.md) | Control TVs, boxes and amplifiers from a screen, over the network, infrared or radio. |
| [What the PC is doing](integrations/computer.md) | The PC readings automations can use, and the batteries DashHub can show. |
| [Windows and layouts](integrations/windows-layouts.md) | Move the windows of your PC from a tile, and save and restore a layout. |
| [Hardware sensors and temperatures](integrations/hardware-sensors.md) | Show temperatures, loads and other hardware readings on a tile. |
| [Monitor brightness and inputs](integrations/monitors.md) | Change the brightness and the input of your monitors. |
| [Network and Wake-on-LAN](integrations/network.md) | Watch devices on your network, test your speed and wake a PC. |
| [Bluetooth keyboard and mouse](integrations/bluetooth-keyboard.md) | Use a phone or this PC as the Bluetooth keyboard and mouse of another device. |
| [Clipboard](integrations/clipboard.md) | Copy text, an image or files to the PC's clipboard, or read it when you ask. |
| [Clips](integrations/clips.md) | Save the last moments of your screen as a video when you press a key. |
| [Wallpaper Engine](integrations/wallpaper-engine.md) | Change the wallpaper of your PC with Wallpaper Engine. |
| [MIDI](integrations/midi.md) | Send and receive MIDI with your keyboards, controllers, synths and music software. |
| [OSC](integrations/osc.md) | Talk to VRChat, QLab, Resolume, TouchDesigner, REAPER and other OSC apps. |
| [Calendar](integrations/calendar.md) | Show your agenda from Google Calendar, iCloud, Outlook, Notion or an .ics file. |
| [Reminders and notes](integrations/reminders-notes.md) | Set local reminders and alarms, and keep notes on your screens. |
| [Habit Streaks](integrations/habit-streaks.md) | Tick off your habits and see how many days in a row you kept them. |
| [Mail](integrations/mail.md) | Show how many unread emails wait in up to three accounts. |
| [RSS feeds](integrations/rss.md) | Show the latest headlines of your RSS and Atom feeds. |
| [Websites](integrations/websites.md) | Watch whether your websites answer, and show a web page on a tile. |
| [GitHub](integrations/github.md) | Show your pull requests, reviews, issues, CI and notifications. |
| [GitLab](integrations/gitlab.md) | Show your pipelines, merge requests, to-dos and issues, on GitLab.com or your own server. |
| [Forgejo and Gitea](integrations/forgejo-gitea.md) | Show the CI, pull requests, notifications and issues of your Forgejo or Gitea server. |
| [Jira](integrations/jira.md) | Show your Jira issues or your team's sprint and change a status from the screen. |
| [Linear](integrations/linear.md) | Show your Linear issues, cycle and inbox, and change a status or a priority. |
| [Trello](integrations/trello.md) | Show your Trello cards by due date. |
| [Todoist](integrations/todoist.md) | Show your Todoist tasks, tick them off and add new ones. |
| [Games and Steam](integrations/games.md) | List the games installed on this PC, start them in one tap and see your Steam friends. |
| [Game servers](integrations/game-servers.md) | Show how many people play on your Minecraft Java and Steam game servers. |
| [Game state](integrations/game-state.md) | Show your match in Counter-Strike 2, Dota 2 or League of Legends. |
| [Sim racing](integrations/sim-racing.md) | Turn a phone or tablet into a racing dash with revs, gaps, tyres, fuel and a track map. |
| [Sim racing games and their setup](integrations/sim-racing-games.md) | How to set up each racing game, what DashHub changes in it, and what each game shares. |
| [Sim racing values](integrations/sim-racing-values.md) | Every value a racing game can send to your widgets and automations. |
| [A custom HTML racing dash](integrations/sim-racing-custom-dash.md) | A complete racing dash in HTML to paste in a widget and change. |
| [Jellyfin](integrations/jellyfin.md) | Show and control what plays on a Jellyfin server. |
| [Plex](integrations/plex.md) | Show and control what plays on your Plex Media Server. |
| [Kodi](integrations/kodi.md) | Show and control what plays on Kodi. |
| [Sonarr and Radarr](integrations/sonarr-radarr.md) | Follow your series and films, with what comes out soon, what downloads and what is missing. |
| [qBittorrent and Transmission](integrations/torrents.md) | Follow and control the downloads of qBittorrent or Transmission. |
| [3D printers](integrations/3d-printers.md) | Follow up to three printers with Klipper, OctoPrint or Bambu Lab. |
| [Docker](integrations/docker.md) | List your containers, read their logs, restart them and see image updates. |
| [Proxmox VE](integrations/proxmox.md) | List, start and stop the virtual machines and containers of a Proxmox VE server. |
| [NAS](integrations/nas.md) | Follow a Synology, TrueNAS or Unraid NAS, and restart or shut down some of them. |
| [Uptime Kuma](integrations/uptime-kuma.md) | Show the monitors of one Uptime Kuma status page. |
| [Grafana](integrations/grafana.md) | Show Grafana dashboards, panels and alerts on your screens. |
| [Pi-hole and AdGuard Home](integrations/ad-blockers.md) | See what your ad blocker blocks and pause it for a few minutes. |
| [Tailscale](integrations/tailscale.md) | See which devices of your tailnet are online. |

## DashHub Server

DashHub on a machine that stays on.

| Page | What it covers |
| --- | --- |
| [How DashHub Server works](server/overview.md) | What DashHub Server is, what runs on it and what still runs on your PCs. |
| [Start DashHub Server in 10 minutes](server/quick-start.md) | Run DashHub Server on a Raspberry Pi, a NAS or a Linux machine with Docker. |
| [Démarrage rapide du serveur](server/quick-start-fr.md) | Lancer DashHub Server avec Docker, ouvrir l'éditeur et lier un PC. |
| [VPS and Coolify](server/vps-coolify.md) | Run DashHub Server on a remote server, with or without Coolify. |
| [Link a PC](server/link-a-pc.md) | Link a PC to the server, and edit the server's pages from that PC. |
| [Screens of a linked PC and the relay](server/screens-and-relay.md) | Choose which pages the screens of a linked PC show, and how they reach the server. |
| [Which computer a page acts on](server/which-computer.md) | How DashHub picks the computer a button controls when a server and several PCs are linked. |
| [Move your pages to the server](server/move-pages.md) | Send your pages, extension settings and automations from a PC to the server. |
| [Rights between the server and each PC](server/rights.md) | What the server lets each PC do, and what each PC lets the server do. |
| [Server security and password](server/security.md) | How the server protects its editor, and how to reset a forgotten password. |
| [Devices](server/devices.md) | See and set every screen of the server and of its linked PCs in one list. |
| [Server settings](server/settings.md) | The environment variables and ports of DashHub Server. |
| [Docker networking and Cast](server/networking-cast.md) | Why Cast needs host networking in Docker, and what to do on a bridge network. |
| [Stream Deck, MIDI, HDMI-CEC and Docker on the server](server/hardware.md) | Give the server's container access to USB devices, MIDI, HDMI-CEC and Docker. |
| [Install the server without Docker](server/without-docker.md) | Run DashHub Server from a checkout with systemd. |
| [Update the server](server/update.md) | Update DashHub Server with Docker, Coolify or systemd. |
| [Move to the new folders](server/migrate-folders.md) | Update a source checkout, a systemd server or a fork from the folders of DashHub 0.5.6 to the new ones. |

## Write an extension

A tutorial, from the template to the marketplace.

| Page | What it covers |
| --- | --- |
| [How extensions work](extensions/overview.md) | What an extension can do, where DashHub looks for them, and how one can depend on the system. |
| [Your first extension](extensions/first-extension.md) | Start from the template and write a small extension in Python. |
| [State, settings and files](extensions/state-and-settings.md) | The life of an extension, the values it shares with screens, its settings and its files. |
| [Actions, buttons and sliders](extensions/actions-and-sliders.md) | Give an extension actions, buttons that light up, ready-made buttons and sliders. |
| [Your own widget](extensions/widgets.md) | Draw a widget in JavaScript, style it and serve images. |
| [Draw a widget on Stream Deck keys](extensions/stream-deck-keys.md) | Describe how a widget of your extension looks and reacts on a Stream Deck. |
| [HTTP routes](extensions/http-routes.md) | Serve large or slow data from an extension, and feed fields in the editor. |
| [Notifications](extensions/notifications.md) | Show a banner on the screens from an extension. |
| [Translations](extensions/translations.md) | Write the texts of an extension in every language of DashHub. |
| [Debugging and good practices](extensions/debugging.md) | Find why an extension fails, and rules that keep it fast and safe. |
| [Publish on the marketplace](extensions/publishing.md) | Prepare the repository, tag a release and submit an extension. |

## Reference

The extension API and the format of `deck.json`, to look things up.

| Page | What it covers |
| --- | --- |
| [The Plugin class](reference/plugin-class.md) | Every attribute, method and helper of the Python class an extension inherits from. |
| [field()](reference/fields.md) | Every kind of form field an extension can ask the editor to draw. |
| [Actions, controls and presets](reference/actions-controls-presets.md) | The decorators that declare actions and sliders, and the ready-made buttons. |
| [Storage](reference/storage.md) | Keep keys, values and SQL tables that outlive a restart. |
| [Sound](reference/sound.md) | Play a sound on the PC or on the screens. |
| [Local Vision](reference/vision.md) | Read values from the screen, in an extension or in an automation. |
| [Widget declarations and API](reference/widget-api.md) | Declare a widget in Python and draw it with window.DashHub in JavaScript. |
| [Shared widget code](reference/shared-code.md) | The media player and the streaming widgets that several extensions share. |
| [Icons](reference/icons.md) | The names of the icons an extension can use, and how to add one. |
| [HTTP endpoints](reference/http-endpoints.md) | The HTTP addresses of DashHub that an extension or a script can call. |
| [API changes](reference/api-changes.md) | Where DashHub lists the versions that broke the extension API. |
| [Buttons, gestures and states](reference/deck-format.md) | How deck.json records what a button does and how it looks. |
| [Conditions, loops and variables](reference/conditions-and-flow.md) | How deck.json records conditions, branches, loops, waits and variables. |
| [Automations](reference/automations.md) | How deck.json records automations, their triggers, loops and values. |
| [PC readings](reference/pc-readings.md) | The hardware values automations can read, with their units. |
| [Sequences and profiles](reference/sequences-profiles.md) | How deck.json records sequences and profiles, and when a profile opens. |
| [API requests](reference/api-requests.md) | How deck.json records API requests and what they save. |
| [Import and export format](reference/import-export-format.md) | The JSON file of an exported profile, and what an import does with it. |

## Development

For the people who build, test and release DashHub.

| Page | What it covers |
| --- | --- |
| [Architecture](development/architecture.md) | The folders of the repository, the programs they hold and how those programs talk to each other. |
| [Run from source](development/running-from-source.md) | Run DashHub from a checkout, and work on the app without building the server again. |
| [Build the desktop app](development/building-desktop.md) | Build the desktop app on Windows, Linux and macOS, and install your own build. |
| [Release the desktop app](development/releasing-desktop.md) | Tag a version of the desktop app, its update files, its keys and the updater. |
| [Release DashHub Server](development/releasing-server.md) | Tag a version of DashHub Server, and what was tested. |
| [Microsoft Store package](development/msix.md) | Build and check the MSIX package for the Microsoft Store. |
| [SourceForge mirror](development/sourceforge.md) | How the SourceForge mirror picks its default downloads. |
| [OCR pack](development/ocr-pack.md) | How the optional OCR program is built, signed, installed and checked. |
| [Build and test the Companion](development/android-testing.md) | Build the Android Companion and check it on a real phone. |
| [Activity engineering notes](development/activity-internals.md) | How Activity collects its data, and what was verified on each system. |
| [Desktop widgets internals](development/desktop-widgets-internals.md) | How DashHub draws widgets on the desktop, what was measured and what was tested. |
| [Stream Deck internals](development/stream-deck-internals.md) | The Stream Deck library, tests without a device, the Elgato SDK and what was tested. |
| [macOS internals](development/macos-internals.md) | How the macOS backend reads sound, media and temperatures, and how builds are signed. |
| [macOS test checklist](development/macos-test-checklist.md) | The automatic tests for macOS and what to check by hand on a Mac. |
| [Design note, extensions across machines](development/design-notes/extension-union.md) | The plan that let a page use the extensions of the server and of its linked PCs. |

## For AI agents

Dense pages to give to an AI that writes an extension or a widget.

| Page | What it covers |
| --- | --- |
| [DashHub extension: AI agent reference](ai/extension.md) | Everything an AI agent needs to build, test and publish an extension. |
| [DashHub Custom HTML widget: agent reference](ai/custom-html-widget.md) | Everything an AI agent needs to write the code of a Custom HTML widget. |
| [Built-in (core) widget: reference for AI agents](ai/builtin-widget.md) | Everything an AI agent needs to add a widget to the DashHub interface. |

## Guides on the website

These topics are explained on the website only: [themes](https://dashhub.alexistb.com/docs/themes), [Custom HTML widgets](https://dashhub.alexistb.com/docs/custom-html), [widgets](https://dashhub.alexistb.com/docs/widgets), [profiles to share](https://dashhub.alexistb.com/docs/profiles), [MCP](https://dashhub.alexistb.com/docs/mcp), [iPhone and iPad](https://dashhub.alexistb.com/docs/iphone-ipad) and [publishing an extension](https://dashhub.alexistb.com/publishing).

## For the AI you already use

[HUB_CREATOR.md](https://github.com/alexistb2904/DashHub/blob/main/HUB_CREATOR.md) explains to an AI how to build a profile, and [THEME_CREATOR.md](https://github.com/alexistb2904/DashHub/blob/main/THEME_CREATOR.md) how to design a theme.
