<p align="center">
  <img src="docs/media/logo.svg" alt="" width="112">
</p>

<h1 align="center">DashHub</h1>

<p align="center">
  <strong>Turn a screen on your desk into a touch control deck for your PC.</strong><br>
  Built for the Google Nest Hub, and it runs on other Cast displays and in any browser on your network.<br>
  Music, Discord, audio mixing, apps, notifications and your AI coding agents, one tap away.
</p>

<p align="center">
  <a href="https://github.com/alexistb2904/DashHub/releases/latest"><img src="https://img.shields.io/github/v/release/alexistb2904/DashHub?label=release" alt="Latest release"></a>
  <a href="https://github.com/alexistb2904/DashHub/actions/workflows/release.yml"><img src="https://img.shields.io/github/actions/workflow/status/alexistb2904/DashHub/release.yml?label=build" alt="Build status"></a>
  <a href="https://github.com/alexistb2904/DashHub/releases"><img src="https://img.shields.io/endpoint?url=https%3A%2F%2Fdashhub.alexistb.com%2Fapi%2Fv1%2Fbadge%2Fdownloads" alt="Downloads"></a>
  <img src="https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-informational" alt="Platforms: Windows, macOS, Linux">
  <a href="https://github.com/alexistb2904/DashHub/commits/main"><img src="https://img.shields.io/github/last-commit/alexistb2904/DashHub" alt="Last commit"></a>
  <a href="https://www.youtube.com/watch?v=jbH5P3Oc31g"><img src="https://img.shields.io/badge/demo-YouTube-FF0000?logo=youtube&logoColor=white" alt="Watch the demo on YouTube"></a>
</p>

<p align="center">
  <img src="docs/media/hero.webp" alt="Two Nest Hub screens running DashHub: a home page with the clock, Discord voice, weather, a music player and synced lyrics, and a work page with AI agent sessions, usage quotas and notifications" width="100%">
</p>

DashHub runs on your PC and shows a grid of widgets on another screen over your local network. That screen can be a Nest Hub or another Google Cast device, or a browser on a tablet, a phone or a second computer. You build the pages yourself in a desktop editor: drag a widget in, resize it, wire a button to a hotkey or an app, and the screen updates while you edit. Everything stays on your network, and no account is needed. The only data that leaves the PC is what an integration needs, listed under Privacy below.

## What it does

### Keep an eye on your AI agents

<img src="docs/media/agents.webp" alt="The work page with agent sessions and a pending permission request, next to the agent usage sheet with Claude and Codex quotas and two stored Codex resets" width="100%">

DashHub follows Claude Code, Codex, GitHub Copilot CLI, Gemini CLI, Cursor, Muse, Antigravity, OpenCode, Amp and Hermes Agent through their hooks. Each session shows its real name and what it's doing right now.

- Answer permission requests from the Hub: allow, deny, or allow for the rest of the session, without switching windows on the PC.
- Answer Claude Code's multiple-choice questions and review its plans from the Hub. You can approve a plan, refuse it, or send back what should change.
- Each session shows how much of its context window it has used. The usage tile shows Claude and Codex limits and when they reset, plus Gemini quotas when you turn on account reading. It warns you when a stored Codex reset expires within three days, and you can spend one from the usage sheet after a confirmation.
- Swipe a finished session away, or let it clear itself twelve hours after its last activity.
- Each request shows how long it has left. Once one screen answers, the others can't answer again. A request that times out, or whose agent went away, goes back to the agent's own dialog: it is never allowed by default.

<img src="docs/media/sessions.webp" alt="A session sheet showing a live diff of the file the agent just edited, and a sub-agent conversation with its tool calls" width="100%">

Tap a session to open its log. Every file the agent touches shows up with a live diff, and the **By file** tab adds up the changes per file and checks with git whether each one is still modified or already committed. Sub-agents get their own cards with their last tool calls. When the agent supports it, you can open a sub-agent's conversation and read what it was asked, what it ran and what it found.

### Pages for everything else

<img src="docs/media/pages.webp" alt="Four DashHub pages: Discord voice and text chat, a full cover player with synced lyrics, a SteelSeries Sonar mixer with vertical faders, and a PC page with power buttons, system load and batteries" width="100%">

- **Discord:** see who's in your voice channel and who's talking, mute, deafen or leave, and read a text channel.
- **Now playing:** cover art, controls and lyrics synced word by word when they're available. Works with Spotify and your browser. Once the Spotify extension is signed in, the same player gets like, shuffle and repeat buttons while Spotify is playing.
- **Mixing:** SteelSeries Sonar channel volumes and mutes, Windows volume and Discord output, as faders or buttons.
- **Your PC:** open and close apps, lock, sleep, turn the screen off, run commands, and watch CPU, RAM, GPU, disk and network load.
- **Notifications:** Windows or Linux desktop notifications, with a short banner and a list you can filter by app.
- **Batteries:** Bluetooth devices, Logitech G HUB, Xbox controllers and PS5 controllers.
- **Weather:** current conditions and an hourly forecast.
- **Streaming and recording:** OBS Studio and Streamlabs Desktop scenes, sources, an audio mixer, stream and recording timers, dropped frames, bitrate, replay buffer and studio mode. OBS adds a live monitor of the program, filters, transitions, chapter markers and screenshots. A change made in OBS or Streamlabs shows up on the screen too.
- **Stream alerts:** a follow, a sub, bits, a raid or a tip shows as a banner on every screen, and a widget keeps the list. They come from Twitch or from your Streamlabs account, and you pick which kinds get a banner.
- **Twitch and YouTube:** viewers, followers or subscribers, the Twitch chat on screen, stream markers, clips, polls, raids, ads, chat messages and chat modes.
- **Spotify:** like the current song, start a playlist, shuffle, repeat, volume, move playback to another device, and a player that follows your account even when the music plays on a phone or a speaker.
- **Lights and home:** Home Assistant devices of any kind with their own controls, thermostats, cameras, rooms, speakers, to-do lists and banners sent by your automations. Philips Hue and Elgato lights too.

### An editor that stays out of the way

<img src="docs/media/editor.webp" alt="The DashHub editor with a widget library on the left, a live preview of the Hub in the middle and the settings of the selected music player on the right" width="100%">

Pages slide with a swipe. Widgets go anywhere on a free grid in half-button steps, from 0.5 × 2 up to 4 × 2 and beyond.

A button can run several actions in a row, branch on a condition, do something else on a long press or a double tap, and change its look when a variable changes. Automations run actions on their own at startup, at a set time, or when a condition turns true.

**Profiles** group pages, for streaming, work or games. Each screen can select a profile manually or follow the triggers configured in the editor. **Sequences** are named action lists that several buttons can call, so you fix them in one place. A profile exports to a JSON file you can import on another PC (see [Import and export](#import-and-export)).

Every integration lives in its own extension folder, and you turn each one on or off in the editor. A simple extension is a Python file of about thirty lines: start from the template in [plugins/_template/](plugins/_template/) and read [docs/PLUGINS.md](docs/PLUGINS.md).

## Get started

Download the latest installer from the Releases page: `DashHub_x.y.z_x64-setup.exe` for Windows. It installs for your account only, without admin rights. Linux gets a `.deb`, a `.rpm` and an AppImage, set up as described in [docs/LINUX.md](docs/LINUX.md). A macOS build exists too, with fewer integrations.

On first launch, an assistant walks you through:

1. the language: English by default, French, or the same as your system
2. this PC's address and a port, picked for you
3. your screen: a Cast device found on the network, with a button to show DashHub on it right away, or the address to open in a browser and the devices allowed to use it
4. the apps and devices you want on your display, with suggestions from local detection
5. optional setup for the selected apps
6. your dashboard. Start with **General**, **Development**, **Streaming**, and **Recording**, then choose the profile to open first. You can also start with an empty page or keep your current pages when you run setup again.

The starter pages use the extensions you enabled. You can skip the app steps and connect them later in the editor's **Extensions** panel.

In **Settings → Appearance**, **Restore default pages and profiles** rebuilds the starter pages for your current extensions. It backs up the old deck in `deck.backup.json` and keeps your connections and credentials.

DashHub lives in the notification area. Closing the window doesn't stop it, so your screen keeps working. From the tray icon you can reopen the editor, cast the page to your Cast device again, restart the server or quit.

Your settings and pages are stored in `%APPDATA%\com.dashhub.desktop` on Windows, `~/.local/share/com.dashhub.desktop` on Linux and `~/Library/Application Support/com.dashhub.desktop` on macOS.

To uninstall DashHub on macOS, first turn off **Start DashHub when you sign in** in Settings, so it stops opening at login. Quit it from its menu bar icon, then drag it from Applications to the Trash. Your settings stay in `~/Library/Application Support/com.dashhub.desktop` until you delete that folder.

### Platforms

|                                                                        | Windows                       | Linux                                                     | macOS |
| ---------------------------------------------------------------------- | ----------------------------- | --------------------------------------------------------- | ----- |
| Hub, pages, editor, weather, HTTP, Discord, AI agents                  | yes                           | yes                                                       | yes   |
| Apps, keyboard, mouse, PC sound, now playing, notifications, batteries | yes                           | yes                                                       | no    |
| SteelSeries                                                            | Sonar, through SteelSeries GG | Arctis headsets, through Arctis Sound Manager or directly | no    |

On Linux, each integration uses the desktop's own services: PipeWire, MPRIS, UPower, logind, KDE or GNOME. [docs/LINUX.md](docs/LINUX.md) lists them, with the install steps.

### Screens

DashHub was designed on a first-generation Nest Hub: a 1024 × 600 touch screen. Any screen that can load a web page works too, and the grid stretches to fill it. Landscape works best.

**Google Cast displays with touch.** DashHub casts the page with DashCast, and you use it with your fingers.

| Device                                                       | Status                                                                                |
| ------------------------------------------------------------ | ------------------------------------------------------------------------------------- |
| Google Nest Hub (1st gen)                                    | Tested every day with DashHub                                                         |
| Google Nest Hub (2nd gen)                                    | Tested with DashHub, works the same as the first one                                  |
| Google Nest Hub Max                                          | Shows web pages with touch, reported by others. Not tested here                       |
| Lenovo Smart Display 7 and 10                                | Touch works on cast pages, reported by Home Assistant users. Not tested here          |
| Lenovo Smart Display 8, JBL Link View, LG XBOOM AI ThinQ WK9 | Google Assistant displays built on the same platform. Nobody has reported a test yet. |

**Google Cast devices without touch.** The page shows, and you watch it: a clock, your music, notifications, agent sessions. Use the PC or another screen for the buttons. This covers the Chromecast with a screen attached, Chromecast with Google TV, Google TV Streamer, and TVs with Chromecast built in (Google TV and Android TV sets from Sony, TCL, Philips and others). Speakers such as the Nest Mini, Nest Audio and Google Home have no screen and can't show anything.

**Any browser.** Open the address that DashHub shows (`http://<PC address>:<port>/`) in Chrome, Firefox, Safari or Edge on a tablet, a phone, an old laptop or a Raspberry Pi with a touch screen in kiosk mode. You pick which devices may do that, and whether they can only view or also control (see below).

A Nest Hub sometimes drops a cast after a while. DashHub notices and puts the page back by itself, waiting a little longer after each failure (up to two minutes). **Settings → Connection** shows where it's stuck: the device doesn't answer, the cast was refused, or the page shows but hasn't connected. When something's wrong it also shows a QR code of the page address, to open it in a browser instead. The QR code holds only the address: the device still has to be allowed in **Access**, and DashHub never opens access by itself. The Lenovo Smart Clock can't show cast web pages.

## Privacy and security

- By default, only the PC itself and the Cast device you picked can connect. Every other device on the network is refused.
- You can allow more devices by IP address, each one either **view** (it sees the pages, its taps do nothing) or **control** (it can press your keys). A device that was refused shows up in the settings, so you can allow it in one click.
- A view-only screen shows a lock in its side rail. It sees that an agent is waiting and for how long, but not the command, the files or the session log, and it can't answer.
- You can also open the pages to the whole local network, view only or with control. Both are off by default, and full control asks you to confirm first, because a key can start apps and run commands on your PC. This option only covers local addresses.
- Out of the box, DashHub only answers on your local network. It can work away from home too, if you set it up: connect the remote device through a VPN that reaches your home network (WireGuard on your router, a Tailscale subnet router and so on), open the PC's local address (`http://<PC address>:<port>/`) on it, and add the device's VPN address (IPv4) to the allowed devices. Forwarding the port on your router isn't enough. DashHub refuses any request addressed to something other than `localhost` or the PC's local address, which keeps web pages from reaching it through DNS rebinding. The pages are plain HTTP, so keep them behind a VPN rather than open to the internet.
- The editor and anything that changes your setup answer only on `127.0.0.1`, whatever you allow.
- A screen can only run the actions of widgets you set up. It can't send arbitrary commands.
- The server checks the `Host` header and the origin of each request, so a web page open on your PC can't drive it.
- Data leaves your PC only when an integration needs it: your city name goes to Open-Meteo for the weather, the track title and artist go to the lyrics sites (LRCLIB, Unison, lrc.red and lrcmux), and Discord runs its own sign-in. The Twitch, YouTube and Spotify extensions talk to those services with your own account, and only once you've signed in. The Streamlabs extension connects to sockets.streamlabs.com only if you give it a Socket API token. With no bridge address set, the Hue extension asks discovery.meethue.com where your bridge is.

The server uses about 50 MB of memory and less than 0.2% of the CPU. The compiled interface is under 20 KB compressed.

## Link Discord

Discord only talks to apps you create yourself, so you make a small one for DashHub. It's free, takes about two minutes and needs no code. Open Discord on your PC and sign in first. The developer portal is only in English, so the button names below are in English.

1. Open https://discord.com/developers/applications and sign in with your usual Discord account.
2. Click **New Application** in the top right. Name it DashHub, tick the box to accept the terms and click **Create**.
3. In the menu on the left, click **OAuth2**.
4. Under **Redirects**, click **Add Redirect**, type `http://localhost` and click **Save Changes** in the bar at the bottom.
5. Under **Client ID**, click **Copy** and paste it in DashHub: in the setup assistant, or later in the editor under **Extensions → Discord**.
6. Under **Client Secret**, click **Reset Secret**, confirm, then copy the code and paste it in DashHub too. Discord shows it only once. If you lose it, reset it again.
7. Save in DashHub. Discord opens a window on your PC asking whether DashHub can connect. Click **Authorize**.

The ID, secret and token stay on your PC. If something goes wrong, the [Discord guide on the website](https://dashhub.alexistb.com/docs/discord) covers the usual problems.

## Link your AI agents

Install the hooks in the **AI agents** step of the first run, or later in **Editor → Extensions → AI agents**. Each agent has its own card that shows the state of its hooks and lets you install, update or remove them. DashHub backs up every settings file before it changes it.

| Agent              | File changed                                    | Permissions from DashHub |
| ------------------ | ----------------------------------------------- | ------------------------ |
| Claude Code        | `~/.claude/settings.json`                       | yes                      |
| Codex              | `~/.codex/hooks.json`                           | yes                      |
| GitHub Copilot CLI | `~/.copilot/hooks/dashhub.json`                 | yes                      |
| Muse Code          | `~/.config/muse/settings.json`                  | yes                      |
| OpenCode           | `~/.config/opencode/plugins/dashhub.js`         | yes                      |
| Gemini CLI         | `~/.gemini/settings.json`                       | no, tracking only        |
| Cursor             | `~/.cursor/hooks.json`                          | no, tracking only        |
| Antigravity        | `~/.gemini/config/hooks.json` (group `dashhub`) | no, tracking only        |
| Amp                | `~/.config/amp/plugins/dashhub.ts`              | no, tracking only        |
| Hermes Agent       | `~/.hermes/plugins/dashhub/`                    | no, tracking only        |

After that, open a new Claude Code session, approve the Codex hook in `/hooks` (CLI) or **Settings → Hooks** (desktop app), turn on the Hermes extension with `hermes plugins enable dashhub`, and restart the other agents.

The banner, the **Notifications** widget and the **AI agent sessions** widget can all allow or deny a pending request. **Details and options** shows the full action and, for Claude, any suggested permission rules with their scope. **Answer in the agent** hands the request back to the agent's own dialog, as if it had timed out.

DashHub reads Codex session files for task state and usage levels, and asks the Codex app for your stored resets. The **Show Claude usage limits** switch on the Claude card adds a small Claude Code status line that passes your quotas to DashHub. It works when your plan exposes those quotas. If you already have a status line, DashHub runs it right after reading the quotas, so it looks the same, and removing the hooks puts it back as it was.

The **Read quotas from your agent accounts** option in the AI Agents settings is off by default. It reads Claude, Codex and Gemini quotas with the sign-in each agent saved on the PC, even when no session is open. These services don't document the addresses it calls, so it may stop working. DashHub never refreshes a sign-in itself: when one expires, the quota waits until the agent renews it.

## Link your other apps and devices

Each one is an extension you turn on in **Editor → Extensions**. Its card says what's missing until it's connected.

### OBS Studio and Streamlabs Desktop

**OBS Studio** (28 or later). In OBS, turn on **Tools → WebSocket Server Settings → Enable WebSocket server**. When OBS runs on the same PC, leave the password empty in DashHub: it reads the password OBS saved. For OBS on another PC, enter its address and the password from **Show Connect Info**.

**Streamlabs Desktop.** In Streamlabs, open **Settings → Remote Control**, click **Show details**, turn on the websocket and copy the API token into DashHub. The websocket is off by default in Streamlabs.

Both give you: scenes and a key that goes back to the previous one, showing or hiding a source, mic and audio source mutes, a volume slider per audio source, recording, streaming, the replay buffer (start, stop, save), studio mode with its transition, switching scene collection, changing the text of a text source and refreshing a browser source.

Both also come with four widgets:

- **Status:** stream and recording timers, dropped frames, bitrate, CPU and frame rate, with a warning line when frames drop. OBS also shows free disk space, memory, rendering lag and encoding lag.
- **Audio mixer:** one row per audio source, with its volume and mute.
- **Scenes:** a grid of your scenes, the current one lit.
- **History:** warnings, plus the recordings, replays and screenshots OBS saved. In Streamlabs it's also where stream alerts go.

OBS adds: pausing a recording, the virtual camera, the preview scene, filters, the transition and its duration, profiles, audio monitoring, media sources (play, pause, restart, stop, next, previous), chapter markers, splitting the recording file, screenshots, OBS hotkeys by name and projectors. Its **Monitor** widget shows the program, the preview or one source, refreshed every 0.5 to 5 seconds. Its mixer can show live level meters, off by default.

**Stream alerts from Streamlabs.** The local connection to Streamlabs Desktop carries no follows or subs. To get them, paste your **Socket API token** in the extension's settings (on streamlabs.com: **Settings → API Settings → API Tokens**). DashHub then connects to sockets.streamlabs.com and receives follows, subscriptions, gifted subs, bits, tips, raids, hosts, Super Chats and YouTube members. Each one goes to the **Stream events** widget, and the kinds you tick in the settings also show as a banner on every screen. The **Send a test event** action adds a made-up one, so you can see how it looks before going live.

- The ready-made keys switch scenes, mute the mic, toggle recording, save a replay and show the timers and dropped frames. None of them starts a stream: add a **Stream** action yourself if you want one.
- DashHub warns you when dropped frames go above the threshold you set (2% by default). OBS also warns when the stream reconnects or stops by itself. You get one warning a minute at most for each kind, and you can turn the banners off and keep the history.
- Switching profile or scene collection is refused while you stream or record.
- In OBS, chapter markers need the **Hybrid MP4** recording format, and splitting needs **Automatic File Splitting**.
- Streamlabs' local connection has no filters, hotkeys, profiles, media controls, screenshots or level meters, so those stay OBS only.
- Banners use the **Notifications** extension. The history holds the last 30 events and empties when DashHub restarts.
- When OBS or Streamlabs closes, the keys show nothing instead of a wrong state, and DashHub reconnects by itself when the app comes back.
- Streamlabs only has toggles for recording, streaming and the replay buffer. DashHub checks the current state first, so **Start** never stops a recording. Streamlabs can't pause a recording.
- In OBS, the replay buffer and the virtual camera have to be set up in OBS first. Until then their keys say so.

### Twitch and YouTube

**Twitch.** Create an app at [dev.twitch.tv/console](https://dev.twitch.tv/console) (client type **Public**, redirect `http://localhost`) and paste its Client ID. DashHub then shows a code to enter at twitch.tv/activate. You get the viewer count, followers, title and game, how long you've been live and the time before the next ad. The actions: a stream marker, a clip, an ad, pushing the next ad back 5 minutes, a chat message, an announcement, the chat modes (slow, emote only, followers only, subscribers only), shield mode, the stream title and category, a shoutout, a raid and a poll.

Twitch also sends your channel's events live: follows, subscriptions, gifted subs, bits, raids, channel point redemptions, hype trains, polls and predictions, plus the start and end of the stream. Each one goes to the **Twitch events** widget, and the kinds you tick in the settings also show as a banner on every screen. The **Twitch chat** widget shows the chat as it comes in. If you signed in with an earlier version, DashHub asks for a new code once, because events and chat need more permissions.

**YouTube.** In Google Cloud, turn on the **YouTube Data API v3**, create an OAuth client of type **TVs and Limited Input devices**, and paste its client ID and secret. DashHub shows a code to enter on Google's page. You get the live viewer count, likes and subscribers, and an action to post in the live chat.

- No ready-made key posts in chat, runs an ad, starts a raid or a poll, or changes the title. Those are actions you add yourself.
- Ads, polls, subscriptions and channel points need an affiliate or partner channel. Twitch refuses them otherwise.
- YouTube events (Super Chats, new members) aren't read directly, because polling them would use up the daily quota. The Streamlabs extension receives them if your YouTube channel is linked to Streamlabs.
- YouTube gives each app a daily quota. DashHub reads the numbers once a minute and stops for an hour when the quota runs out. A chat message costs far more quota than a read.
- While your Google app is in **Testing**, Google signs you out after seven days: DashHub then shows a new code.

### Spotify

Create an app at [developer.spotify.com](https://developer.spotify.com/dashboard), paste its Client ID in DashHub, and add the redirect address the extension card shows (`http://127.0.0.1:<port>/p/spotify/callback`) to the app. Then open the sign-in address from the card on this PC.

The **Now playing** widget already plays, pauses and shows the cover without any of this. The Spotify extension adds what needs your account: liking the current song, starting a playlist, adding the song to a playlist, shuffle, repeat, volume, and moving playback to another device. Playback commands need Spotify Premium, and DashHub says so when Spotify refuses.

Once you're signed in, **Now playing** gets like, shuffle and repeat buttons whenever the music comes from Spotify. They show on wide players and in the full-screen view, and they go away when another app plays. So one player is enough for everything. If you'd rather have Spotify only, the **Spotify player** widget follows your account instead of this PC: it also works when the music plays on a phone or a speaker, with the same cover, controls and lyrics.

### Home Assistant

Enter the address you open Home Assistant at, then create a token in your Home Assistant profile under **Security → Long-lived access tokens** and paste it.

Widgets:

- **Device:** a tile for any device or sensor. It shows the state or the value, a tap does the usual thing (a light turns on or off, a script runs) and a long press opens its controls: brightness, color and effect for a light, target and mode for a thermostat, position for a cover, source and volume for a speaker, and so on.
- **Thermostat**, **Camera** (a picture refreshed every few seconds) and **Room** (the devices of one Home Assistant area).
- **Speaker:** the DashHub player for a Home Assistant media player, with cover, controls, seeking and lyrics.
- **To-do list:** tick items off and add new ones.
- **Home Assistant activity:** the banners your automations sent and the answers from Assist.

Actions:

- **Lights:** on, off, a brightness slider, a color, or a white from warm to cool.
- **Scenes and scripts.**
- **Any device:** switches, fans, locks, covers, alarms, media players and so on, with one action that turns it on or off (lock or unlock, open or close, arm or disarm). If your alarm needs a code, enter it in the extension's advanced settings.
- **Send a command:** open, close or stop a cover or a valve, lock or unlock, arm an alarm in a given mode, start or dock a vacuum, play, pause or skip on a speaker, trigger an automation, press a button, start a timer.
- **Set a level:** brightness, cover position, fan speed, volume, thermostat target or a number, as an action or as a slider.
- **Set a temperature**, **Pick an option** (a select, an input source, a thermostat mode) and **Turn a room on or off**.
- **Send a notification** to a phone, **Say a text** on a speaker, **Ask Assist** a sentence, **Add to a list** and **Fire an event** that an automation can start from.
- **Call a service:** any Home Assistant service, with optional data in JSON, for what the actions above don't cover.

**Banners from Home Assistant.** An automation can show a banner on your screens, for a doorbell or a finished wash. Add this action to it:

```yaml
- event: dashhub_notify
  event_data:
    title: Doorbell
    message: Someone is at the front door
```

The event name is a setting, and the token has to come from an administrator account for DashHub to hear it. DashHub can also show the notifications Home Assistant adds to its own panel.

DashHub only follows the devices your pages use, so a big installation doesn't slow the screens down.

Locks, alarms, doors and gates work like the rest: what goes on your screens is your call. Keep in mind that anyone who can touch a screen with control access can press the key. When you import a profile from someone else, keys that act on any device, send a command, set a level or call a service arrive switched off until you check them.

### Philips Hue and Elgato lights

**Philips Hue** talks to your bridge on the local network, without a Hue account. Turn the extension on, then press the button on the bridge when DashHub asks. Lights and rooms get on and off, a brightness slider, color, white temperature and scenes.

**Elgato** Key Light, Key Light Air, Ring Light and Light Strip are found on the network by themselves. If yours doesn't show up, add its address in the settings. You get on and off, brightness, white temperature, and color on the Light Strip.

Neither needs anything plugged into the PC.

### Network and Wake-on-LAN

The **Network** extension is off until you turn it on. List the addresses to watch, one per line: an IP, a host name, or an `https://` address for services that don't answer ping. Each one gets its status, latency, a short history and the packet loss over the last probes. An address is marked down only after 3 failed probes in a row, and back up after 2 good ones. You can change both numbers. HTTPS failures are counted on their own, apart from ping loss.

Automations can react to `network.targets.<name>.up`, for example to warn you when the internet drops.

**Wake-on-LAN** wakes a device you listed (name, MAC address, broadcast address, port, and the address to ping). The key first says the packet left, then waits for the device to answer ping before saying it's awake. DashHub can't wake the PC it runs on, since it sleeps with it: for that, send the packet from something that stays on, like your router, a NAS, a Raspberry Pi or a phone app.

### Clipboard

The **Clipboard** extension copies text (variables included), an image or files to the PC's clipboard, clears it, tells you what it holds, or reads its text into a variable when you ask. It doesn't watch the clipboard unless you turn that on, and even then screens only learn the type and the length. A short preview of the text is a second setting, off by default, and view-only screens never get it.

### Habit Streaks

**Habit Streaks** keeps track of your habits. List them under **Extensions → Habit Streaks**, one per line, then add a Habit key for each one: a tap ticks it off for today, another tap undoes it, and the key shows how many days in a row you've kept it up. The Streaks widget shows the last 21 weeks, brighter on the days you did more, and the Today widget fills a ring as you go. The history stays on the PC and survives updates. Renaming a habit starts its history over.

### Web pages on a tile

The **Web page** widget shows a site inside a tile, with a zoom and an optional reload every few minutes. Some sites refuse to be shown inside another page and stay blank.

### What stays on the PC

Passwords, tokens and client secrets stay on the PC. They never reach a screen, an exported profile or the log.

## Import and export

**Editor → Profiles → Export** saves a profile with its pages and the sequences they call, as a JSON file. **Export every page** saves the whole deck. Passwords, tokens, HTTP headers and secret-looking values in addresses are left out.

To have an AI assistant build a profile for you, give it [HUB_CREATOR.md](HUB_CREATOR.md) and ask for a hub that fits you. It writes a profile file that you import here.

**Import** reads a profile file, or a `deck.json` from an older DashHub. Before anything changes, DashHub shows what the file holds: the pages, the extensions it needs that you don't have, and the actions it will switch off. Nothing runs during the import. The pages arrive as a new profile next to yours. Actions that run commands, open apps, sleep or shut down the PC, type text, call the network, or act on any Home Assistant device or service stay off, and so do actions from missing extensions and every imported automation, until you turn each one on in the editor.

## Batteries

- **Bluetooth:** read from Windows. Only connected devices that report their battery show up.
- **Logitech:** read from G HUB, which needs to be running.
- **Xbox controllers:** four levels only, which is all Windows provides.
- **PS5 controllers:** read straight from the controller, over USB or Bluetooth.

## Build from source

You need Python 3.11, Node.js with pnpm, and Rust for the desktop app.

```powershell
cd server
python -m pip install -r requirements.txt
```

```powershell
cd web
pnpm install
pnpm build
```

```powershell
cd server
python -m dashhub
```

This starts the server alone, with its data in `data/` at the root of the repository. Open `http://127.0.0.1:<port>/app` for the first-run assistant, then the editor. The port is in `data/settings.json`. To build the desktop app and the installers, see [docs/BUILD.md](docs/BUILD.md).

```
server/dashhub/           the core: web server, action engine, extension loader, casting, translations
server/dashhub/builtin/   Windows, keyboard, mouse, hardware, action chains
plugins/                  one extension per folder (plugin.py, plus widget.js when it has a widget). _template/ is a starting point, _shared/ holds what several extensions use (the player, the streaming widgets)
web/                      the interface: Hub, editor and assistant (Preact, Vite, TypeScript)
desktop/                  the desktop app (Tauri): window and tray icon
packaging/                the server bundle (PyInstaller)
data/                     your data in development, created on first launch (never committed)
```

Writing an extension is covered in [docs/PLUGINS.md](docs/PLUGINS.md), with the full reference in [docs/PLUGIN_API.md](docs/PLUGIN_API.md). Button logic is documented in [docs/LOGIC.md](docs/LOGIC.md). [docs/](docs/README.md) lists everything.
