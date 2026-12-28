# Apps and devices

What the pages can show, and how to connect each app or device. Discord has [its own guide](DISCORD.md), and so do the [AI agents](AI_AGENTS.md).

## What the pages show

<img src="media/pages.webp" alt="Six DashHub pages on a Nest Hub: Discord voice and chat, Spotify playlists, a SteelSeries Sonar mixer, OBS with its live view, a Home Assistant room with its camera, and a PC page with system load, power keys and the volume" width="100%">

- **Discord:** see who's in your voice channel and who's talking, mute, deafen or leave, and read a text channel, your direct messages and your groups.
- **Now playing:** cover art, controls and lyrics synced word by word when they're available. Works with Spotify and your browser. Once the Spotify, Deezer, Apple Music or YouTube Music extension is connected, the same player gets like, shuffle and repeat buttons while that app is playing.
- **Mixing:** SteelSeries Sonar channel volumes and mutes, Windows volume and Discord output, as faders or buttons.
- **Your PC:** open and close apps, move and snap windows, save a window layout and bring it back (see [Windows and layouts](#windows-and-layouts)), lock, sleep, turn the screen off, run commands, and watch CPU, RAM, GPU, disk and network load. The hardware widgets also show temperatures and fan readings where drivers expose them. On Windows, the GPU temperature uses NVIDIA NVML or the Windows display driver (WDDM). CPU temperature needs a compatible monitor. See [Windows hardware temperatures](#windows-hardware-temperatures).
- **Notifications:** Windows, Linux or Mac desktop notifications, with a short banner and a list you can filter by app. On a Mac, turn on **Show the Mac's notifications** and give DashHub Full Disk Access.
- **Batteries:** Bluetooth devices, Logitech G HUB, Xbox controllers and PS5 controllers.
- **Weather:** current conditions and an hourly forecast.
- **Streaming and recording:** OBS Studio and Streamlabs Desktop scenes, sources, an audio mixer, stream and recording timers, dropped frames, bitrate, replay buffer and studio mode. OBS adds a live monitor of the program, filters, transitions, chapter markers and screenshots. A change made in OBS or Streamlabs shows up on the screen too.
- **Stream alerts:** a follow, a sub, bits, a raid or a tip shows as a banner on every screen, and a widget keeps the list. They come from Twitch, Kick or your Streamlabs account, and you pick which kinds get a banner.
- **Twitch, Kick and YouTube:** a live card with the viewers of the last hour, and the chat on screen, where you can write, delete a message, time someone out or ban them. Keys change the title, and on Twitch add stream markers, clips, polls, raids, ads and chat modes.
- **Spotify:** like the current song, start a playlist, shuffle, repeat, volume, move playback to another device, and a player that follows your account even when the music plays on a phone or a speaker.
- **Lights and home:** Home Assistant devices of any kind with their own controls, a view of the whole home with its rooms and what needs a look, cards for lights, blinds, sensors, scenes, a TV remote, the alarm and power use, the history of a sensor, thermostats, cameras, speakers, to-do lists and banners sent by your automations. Google Home gets the same cards, with Google speakers and Nest thermostats. Sonos speakers get a player, the volume of each room and grouping. Philips Hue, Elgato, Govee, WiZ, LIFX and Nanoleaf lights too, Lepro strips over Bluetooth, WLED strips with their presets and effects, and the RGB lighting of your PC through OpenRGB. The lights can also follow the colors of your screen.
- **TVs, boxes and amplifiers:** one remote for Android TV, LG, Samsung, Apple TV, Roku, Denon, Marantz and Yamaha, plus anything that has an infrared remote. See [Universal remote](#universal-remote).
- **Music and shows:** faders, pads and a piano for anything that speaks [MIDI](#midi) or [OSC](#osc), and your controller's own buttons to drive DashHub.
- **Another computer or a TV:** a keyboard and a trackpad over Bluetooth, through an Android phone. See [Bluetooth keyboard and mouse](#bluetooth-keyboard-and-mouse).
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
- **Your own values:** anything a script, Home Assistant or a CI job sends to DashHub, see [Webhooks](WEBHOOKS.md).

## Hardware Sensors widget

Add **Sensor reading** from the Computer widget library, then choose a sensor in the tile settings. You can show a default CPU or GPU temperature or pick a specific sensor, such as a GPU hotspot or SSD temperature if your hardware reports it. Fan readings are displayed in RPM where available. To show several sensors side by side, add one tile per sensor. For the default CPU temperature, the library and tile settings list the host’s requirements. The tile shows those sources when no reading is available.

- **Windows:** DashHub uses its existing native GPU readings and can list temperature and fan sensors from LibreHardwareMonitor or OpenHardwareMonitor when either is running. It also reads HWiNFO when its DashHub extension is enabled (see below). For AIDA64, open **Preferences → Hardware Monitoring → External Applications**, enable **Shared Memory**, and select which sensors to share. DashHub never starts these programs or changes their settings.
- **Linux:** DashHub reads temperature and fan channels from the kernel's [hwmon interface](https://docs.kernel.org/hwmon/sysfs-interface.html), without running `sensors` or requesting root access. If hwmon has no readable temperature, it also checks the kernel thermal zones. Which channels exist depends on the loaded drivers and their permissions.
- **macOS:** DashHub reuses its native Apple SMC reader to list CPU and GPU temperature keys and fan speeds where the Mac exposes them. It doesn't require a third-party app. See [macOS hardware support](MACOS.md) for model and OS limitations.

The data stays on the PC and the DashHub screens you've authorized. Individual readings are also available to automations and other widgets through `sensors.items.<sensor_id>.value`.

## Windows hardware temperatures

Add **GPU temperature** from the Computer widget library. DashHub reads NVIDIA's driver directly and can also read a GPU's main temperature through Windows WDDM when the driver reports it. If neither source has a reading, the gauge shows a dash instead of 0 °C. For more than one GPU, the hardware bars can show per-card readings when available.

For CPU temperature, start [HWiNFO](https://www.hwinfo.com/) in Sensors mode, enable **Shared Memory Support** in its settings and leave it running. In DashHub, turn on **Extensions → HWiNFO**. The CPU and GPU temperature presets with “HWiNFO” in the name use that source only. On Windows, the regular CPU temperature widget tries HWiNFO when enabled, then LibreHardwareMonitor or OpenHardwareMonitor, then AIDA64. For AIDA64, enable [shared memory](https://www.aida64.com/user-manual/hardware-monitoring/external-applications) and share the **CPU Package** or **CPU** sensor. The widget shows **Unavailable** when there is no CPU reading, and its settings explain how to connect a source. The HWiNFO extension also exposes individual temperature sensors as `hwinfo.temperatures.<sensor_id>.value`.

DashHub only reads the local feed. It doesn't install or launch HWiNFO, enable sharing, or reset [its free edition's 12-hour shared-memory limit](https://www.hwinfo.com/licenses/). No DashHub admin elevation is needed to read the feed when HWiNFO permits access.

## Connect an extension

Each one is an extension you turn on in **Editor → Extensions**. Its card says what's missing until it's connected. Many services name their buttons only in English, so the button names below stay in English.

## OBS Studio and Streamlabs Desktop

**OBS Studio** (version 28 or later):

1. In OBS, open **Tools → WebSocket Server Settings**, tick **Enable WebSocket server** and click **OK**.
2. In DashHub, turn on **OBS Studio** in **Editor → Extensions**.
3. If OBS runs on this PC, you're done: leave the password empty and DashHub finds it by itself. If OBS runs on another PC, click **Show Connect Info** in the same OBS window and copy the address and the password into DashHub.

**Streamlabs Desktop:**

1. In Streamlabs Desktop, open **Settings → Remote Control** and click **Show details**.
2. Turn on the websocket there. It's off until you do.
3. Copy the **API Token** shown there and paste it in DashHub, under **Editor → Extensions → Streamlabs**.

Both give you: scenes and a key that goes back to the previous one, showing or hiding a source, mic and audio source mutes, a volume slider per audio source, recording, streaming, the replay buffer (start, stop, save), studio mode with its transition, switching scene collection, changing the text of a text source and refreshing a browser source.

Both also come with five widgets:

- **Status:** stream and recording timers, dropped frames, bitrate, CPU and frame rate, with a warning line when frames drop. OBS also shows free disk space, memory, rendering lag and encoding lag.
- **Audio mixer:** one row per audio source, with its volume and mute.
- **Scenes:** a grid of your scenes, the current one lit.
- **Monitor:** the picture of the program. OBS can also show the preview or one source. In real time you pick 10, 15, 30 or 60 images per second, and it's the default at 30. A refresh every 0.5 to 5 seconds is lighter. The resolution follows the size of the widget, or you set 480p, 720p or 1080p. 1080p at 60 images per second can take a full processor core or more on the PC. A picture that doesn't move, and a screen that is asleep or on another page, cost very little.
- **History:** warnings, plus the recordings, replays and screenshots OBS saved. In Streamlabs it's also where stream alerts go.

OBS adds: pausing a recording, the virtual camera, the preview scene, filters, the transition and its duration, profiles, audio monitoring, media sources (play, pause, restart, stop, next, previous), chapter markers, splitting the recording file, screenshots, OBS hotkeys by name and projectors. Its mixer can show live level meters, off by default.

**The monitor in Streamlabs** reads the picture of its virtual camera, so Streamlabs and DashHub have to run on the same Windows PC. Install the camera once in Streamlabs, under **Settings → Virtual Webcam**. Then tap the widget to start it, or use the **Virtual camera** action. While it's on, other apps can use it as a webcam too.

**Stream alerts from Streamlabs.** Follows, subs and tips don't come from the Streamlabs app on your PC but from your Streamlabs account, so they need a second code. On streamlabs.com, open **Settings → API Settings → API Tokens**, copy **Your Socket API Token** and paste it in the extension's settings. You then get follows, subscriptions, gifted subs, bits, tips, raids, hosts, Super Chats and YouTube members. Each one goes to the **Streamlabs alerts** widget, and the kinds you tick in the settings also show as a banner on every screen. The **Send a test event** action adds a made-up one, so you can see how it looks before going live.

- The ready-made keys switch scenes, mute the mic, toggle recording, save a replay and show the timers and dropped frames. None of them starts a stream: add a **Stream** action yourself if you want one.
- DashHub warns you when dropped frames go above the threshold you set (2% by default). OBS also warns when the stream reconnects or stops by itself. You get one warning a minute at most for each kind, and you can turn the banners off and keep the history.
- Switching profile or scene collection is refused while you stream or record.
- In OBS, chapter markers need the **Hybrid MP4** recording format, and splitting needs **Automatic File Splitting**.
- Streamlabs Desktop doesn't let other apps use filters, hotkeys, profiles, media controls, screenshots or level meters, so those stay OBS only.
- Banners use the **Notifications** extension. The history holds the last 30 events and empties when DashHub restarts.
- When OBS or Streamlabs closes, the keys show nothing instead of a wrong state, and DashHub reconnects by itself when the app comes back.
- Streamlabs only has toggles for recording, streaming and the replay buffer. DashHub checks the current state first, so **Start** never stops a recording. Streamlabs can't pause a recording.
- In OBS, the replay buffer and the virtual camera have to be set up in OBS first. Until then their keys say so.

## Twitch

Twitch only lets apps you register yourself use your channel, so you make a small one for DashHub. It's free and takes about two minutes.

1. In **Editor → Extensions**, turn on **Twitch** and open the setup page linked on its card, on the PC that runs DashHub.
2. Click **Open the Twitch console**. The page gives you each value to put in Twitch's form, with a **Copy** button. Twitch asks for two-factor authentication before it lets you register an app: the **Security settings** button takes you there if it's off.
3. Copy the app's **Client ID** back into the setup page and click **Save**.
4. The page shows a code. Click **Open Twitch**, check that Twitch shows the same code and allow DashHub. The last step turns to **Connected** by itself.

On a [DashHub Server](SERVER.md), which has no setup page, register the app at [dev.twitch.tv/console](https://dev.twitch.tv/console) with `http://localhost` under **OAuth Redirect URLs** and **Public** as the **Client Type**. Paste its Client ID in the extension's settings, and the card shows the code.

You get three widgets:

- **Twitch live card:** viewers, how long you've been live, title, category, followers and the next ad. A line behind the numbers draws the viewers of the last hour, and you can turn it off.
- **Twitch chat:** the chat as it comes in, with bits highlighted. Tap **Write a message** to answer. Tap a line to delete it, time its author out for 10 minutes or ban them. Scroll up to read back: the chat waits for you, then returns to the latest messages after a minute.
- **Twitch events:** follows, subscriptions, gifted subs, bits, raids, channel point redemptions, hype trains, polls, predictions and the start and end of the stream. The kinds you tick in the settings also show as a banner on every screen.

The actions: a stream marker, a clip, an ad, pushing the next ad back 5 minutes, a chat message, an announcement, the chat modes (slow, emote only, followers only, subscribers only), shield mode, the stream title and category, a shoutout, a raid and a poll.

- No ready-made key posts in chat, runs an ad, starts a raid or a poll, or changes the title. Those are actions you add yourself.
- Ads, polls, subscriptions and channel points need an affiliate or partner channel. Twitch refuses them otherwise.
- If you signed in with an earlier version, everything keeps working. To delete messages and ban from the chat widget, click **Sign in again** on the setup page.
- Screens with view-only access can't write or moderate.

## Kick

Kick also wants an app of your own. Three steps give you the live card and the actions. A fourth one, optional, brings the chat and the events to your screens.

1. In **Editor → Extensions**, turn on **Kick** and open the setup page linked on its card.
2. Click **Open Kick's Developer tab**, create an app and copy the values the page gives you. Tick the permissions for the channel, the chat, the rewards, moderation and events. The tab only opens with two-factor authentication turned on in your Kick account.
3. Copy the **Client ID** and the **Client Secret** back into the setup page and click **Save and sign in**. Allow your app, and Kick brings you back to the page.

You get the **Kick live card** (viewers, time live, title, category, subscribers) and actions for a chat message, the title, the category, and channel rewards, which you can create and turn on or off. Kick only lets DashHub change the rewards DashHub created.

**To get the chat and the events on your screens,** go on to the last step of the page. Kick only sends them to an address on the internet, so the PC needs a tunnel, a small program that gives it one.

1. Click **Turn it on**. DashHub opens a separate entrance for the tunnel that only accepts messages signed by Kick. Your pages and settings can't be reached through it.
2. If the PC has no tunnel yet, install [Tailscale](https://tailscale.com/download) (free, and the address never changes) or cloudflared (no account, but a new address at every start), then come back to the page.
3. Copy the command the page shows and run it in a terminal.
4. In your Kick app, turn on **Enable Webhooks**, paste the address and save. The page gives you the address with Tailscale. cloudflared prints it in the terminal.
5. Click **Test it**. DashHub writes a short message in your chat and waits for Kick to send it back. When it arrives, the page says so.

The **Kick chat** and **Kick events** widgets then work like the Twitch ones: follows, subs, gifted subs, Kicks, channel rewards and the start and end of the stream.

- If the PC is off for a day, Kick stops sending. DashHub asks for them again at every start, then checks once an hour.
- With cloudflared, paste the new address in your Kick app each time you start the tunnel.
- An address you already set up to `/p/kick/webhook` keeps working.
- If you signed in with an earlier version, writing in the chat, changing the title and moderating ask you to tick those permissions in your Kick app, then to sign in again.
- The page needs a browser on the PC itself, so Kick doesn't run on a DashHub Server.

## YouTube

Google only lets DashHub read your channel through a small project in your own Google account. It's free, Google asks for no card, and it takes about three minutes.

1. In **Editor → Extensions**, turn on **YouTube Live** and open the setup page linked on its card.
2. Click **Open Google Cloud** and sign in with the account that owns your channel. Google's page creates the project for you. Choose **Desktop app** as the application type, accept the terms and click **Continue**.
3. Google shows a client ID and a client secret, once. Copy both into the setup page and click **Save**.
4. Click **Open YouTube Data API v3**, check that your new project is selected at the top and click **Enable**.
5. Click **Sign in with Google** and allow your app. Google brings you back to the setup page.

If the page says the YouTube API is off, wait a minute after enabling it and click **Check again**.

On a [DashHub Server](SERVER.md), which has no setup page, create an OAuth client of type **TVs and Limited Input devices** in a Google Cloud project where YouTube Data API v3 is on. Paste its client ID and secret in the extension's settings, and the card shows a code to type at Google.

You get two widgets:

- **YouTube live card:** viewers, time live, title, likes and subscribers, with the viewers of the last hour drawn behind.
- **YouTube live chat:** messages, with Super Chats, Super Stickers, gifts and new members highlighted. You can write, delete a message, time someone out or ban them, as with the Twitch chat.

There are also actions to post in the live chat and to change the stream's title.

**Google signs you out every week?** That happens with a project made the older way, whose status is **Testing**. Open [Audience](https://console.cloud.google.com/auth/audience), click **Publish app** and confirm, then sign in once more. Google may warn that it hasn't verified the app: it's yours, so click **Advanced** and go on. A project made with the steps above doesn't have this limit.

**What it uses of your daily allowance.** Google gives each project 10,000 units a day, counted from midnight Pacific time.

- The numbers cost about 120 units an hour while you're live and a screen shows them.
- The chat costs up to 1,800 units an hour, and only while a screen shows it. With the slowdown described below, a day's allowance covers about eight hours of chat.
- A message you send costs 20 units, a deleted one 20, a ban 200 and a new title 2.
- Past half of the allowance the chat refreshes less often. Near the end it pauses and says until when, and the numbers go on.

## Spotify

On Windows and macOS, DashHub uses the Spotify app on the same computer. Turn Spotify on in **Editor → Extensions**. You don't need a developer app or a separate sign-in, as long as the Spotify app is open and signed in. All the Spotify widgets work this way, and two of them only work this way: **Jam**, where friends scan a code to join your session, and **Your taste**. On Linux, or if you prefer the Web API, pick **Spotify Web API** under **Connection** and follow the steps below.

If the card in Extensions says Spotify's command-line tool is missing, update the Spotify app.

### Spotify Web API

You make a small Spotify developer app for DashHub. It's free and takes about two minutes, once. The account that owns the app needs Spotify Premium.

1. In DashHub, turn on **Spotify** in **Editor → Extensions**, then open the link on its card. A guided page opens on this PC.
2. Click **Open Spotify for Developers**, sign in and click **Create app**. The guided page shows the name, the description and the redirect URI to paste, each with a **Copy** button. Tick **Web API**, accept the terms and click **Save**.
3. On your app's page, copy the **Client ID** and paste it in the guided page. It saves and sends you to Spotify on its own.
4. Click **Agree**. The tab closes and every screen picks up your account.

A screen that isn't the PC shows **Connect on the PC** instead: tap it and the guided page opens on the PC. To sign out or sign in again later, open the same page from the extension's card. Signing out deletes the saved sign-in and everything DashHub kept about your account.

Up to five other Spotify accounts can use your app: add their email under **User Management** on your app's page.

**The widgets**

- **Spotify player**: the cover, the controls and the lyrics of what plays on your account, on this PC, a phone or a speaker. You choose the buttons (shuffle, repeat, like, add to playlists, up next, devices, save the album, follow the artist) and a line of details (album, what it plays from, device, next song). The full-screen view adds tabs for the queue and the devices.
- **Spotify library**: your playlists, liked songs, albums, artists, podcasts, recently played, top songs or top artists, or one playlist, as a grid, a list or a single row. Tap a song to play it, or the **⋯** button to add it to the queue, like it or add it to several playlists at once. Albums, artists and playlists open in full screen.
- **Spotify search**: songs, artists, albums, playlists and podcasts, with the best match first.
- **Up next**: the queue, or only the next song. With the Spotify app, the songs you added are listed apart from the ones that come next from your playlist or album, and the **⋯** button can play a song next or take it out of the queue.
- **Devices**: where Spotify can play, with the volume. Tap one to move the music there.
- **Jam** (Spotify app only): start a Jam and friends scan the code on the screen with their phone to join. Tap the code to show it bigger. As the host, you can keep guests to adding songs to the queue, let them change the volume, remove someone or end the Jam.
- **Your taste** (Spotify app only): how Spotify describes what you listen to, with the artists you play most. Tap an artist to play them.
- **About this song** (Spotify app only): the tempo in BPM, the key with its Camelot code, how many times the song was played, the year, whether it's lossless, and the artist's monthly listeners and bio. Tap the song or the artist to open them in Spotify on the PC.

For buttons, sequences and automations: play anything (a song inside its album or playlist, an album, an artist, a playlist, your liked songs), add to the queue, like, save an album, follow an artist, add to playlists, remove from a playlist, create a playlist, shuffle, repeat, move to a device, set or step the volume, jump 15 s back or 30 s forward, change the playback speed, start or end a Jam, show a song, album, artist or playlist in Spotify on the PC. You can paste a Spotify link wherever DashHub asks for a song, an album or a playlist. The state is under `spotify.`: `spotify.track`, `spotify.liked`, `spotify.saved`, `spotify.following`, `spotify.context.name`, `spotify.device`, `spotify.volume`, `spotify.smart` (smart shuffle, Web API only)…

The **Now playing** widget already plays, pauses and shows the cover without any of this. Once Spotify is connected, it also gets like, shuffle and repeat buttons whenever the music comes from Spotify on this PC.

With the Spotify app, DashHub checks what plays every few seconds while a Spotify widget is in view, and there is no quota. It also looks once when it starts, and every 30 seconds while a **Now playing** or lyrics widget is on a page, so those widgets get Spotify's buttons as soon as the app opens. With the Web API, DashHub asks Spotify for as little as it can, because Spotify counts every request of all the apps on your developer account together. It checks what plays only while a Spotify widget is in view on a screen: every 15 seconds while music plays (the progress bar moves on its own in between, and DashHub checks again right when the song ends), every 30 seconds while paused and every 45 seconds when nothing plays. Lists load only when they're on screen and every screen shares the same answers. If Spotify says the quota is used up, DashHub stops asking until the time Spotify gives. The widgets keep showing the last songs and lists they got, with a small **Out of quota until 18:13** badge, and the card in Extensions says the same. Playback commands need Spotify Premium.

When Spotify has nothing to show (you're signed out, out of quota or nothing plays on Spotify), the Spotify player shows what this PC plays instead, like the **Now playing** widget, with its play, pause and skip buttons.

## Deezer

Deezer has no official way to be controlled by another program, so DashHub talks to the page inside the Deezer desktop app. You need that app on the computer, signed in. It doesn't work with Deezer in a browser.

1. Turn on **Deezer** in **Editor → Extensions** and add the **Deezer player** widget.
2. Tap **Connect Deezer** on it. Deezer closes and opens again, so the music stops for a few seconds.

Deezer stays connected until you quit it. After that, open it with **Open Deezer** on a widget. If you'd rather start it yourself, turn on **Connect each time Deezer opens** in the settings of the extension: DashHub then restarts it right after you open it.

- **Deezer player**: the cover, the controls and the lyrics, with shuffle, repeat and like.
- **Deezer library**: your playlists, liked songs, albums or artists. Tap a playlist to see its songs, and a song to play it.
- **Search**: songs, artists, albums and playlists.

Buttons, sequences and automations can also play your Flow, play a Deezer link, like, shuffle, repeat and change the volume. The state is under `deezer.`: `deezer.track`, `deezer.liked`, `deezer.volume`… Once connected, the **Now playing** widget gets the like, shuffle and repeat buttons while the music comes from Deezer.

To connect, Deezer opens a port that only this computer can reach. While it's open, another program on the PC could use it to control Deezer too. A Deezer update can break this link, since Deezer doesn't promise to keep it. DashHub doesn't show the queue.

## Apple Music

Turn on **Apple Music** in **Editor → Extensions**. DashHub uses what is on the computer, in this order:

| App | What works |
| --- | --- |
| **Cider** (Windows, macOS, Linux) | Everything: like, shuffle, repeat, volume, playlists, songs, albums, recently played and search |
| **Music** (macOS) | Like, shuffle, repeat, volume, your playlists and a search in your library |
| **Apple Music** (Windows) | Shuffle, repeat, the position in the song and the playlists of the sidebar |

- **Cider** is a separate player for Apple Music. In Cider, create a token under **Settings → Connectivity → Manage External Application Access to Cider**, then paste it in the settings of the extension. A song played from a list plays alone. To play a whole playlist, open it and tap **Play**.
- **Music** on a Mac asks once whether DashHub may control it.
- **Apple Music** on Windows only lets other programs play, pause and skip. DashHub presses the other buttons in its window, so keep that window open. Minimized is fine, closed to the tray isn't. Opening a playlist on a screen opens it in the app too, and DashHub lists the songs the app shows on its page. DashHub only reads the repeat mode when Apple Music is in English.

The **Now playing** widget gets the same extra buttons while the music comes from Apple Music.

## YouTube Music

YouTube Music has no official way to be controlled by another program. DashHub goes through one of two free apps that people make for it. YouTube Music in a browser, or installed from the browser, only gets the play, pause and skip buttons of the **Now playing** widget.

| | **Pear Desktop** | **YouTube Music Desktop App** |
| --- | --- | --- |
| Player, lyrics, like, dislike, shuffle, repeat, volume | Yes | Yes |
| Search, albums, artists, public playlists | Yes | Yes |
| Up next | See it, add songs, move a song next, remove songs | See it |
| Your own playlists | No | Yes |
| About this song: plays and release date | Yes | No |

1. Turn on **YouTube Music** in **Editor → Extensions** and add the **YouTube Music player** widget.
2. In Pear Desktop, turn on **Plugins → API Server**. Leave its port at 26538 and HTTPS off. In YouTube Music Desktop App, turn on **Settings → Integrations → Companion server**, then **Enable companion authorization**.
3. Tap **Connect YouTube Music** on the widget and allow DashHub in the window that opens on the computer.

A widget that only works with one of the two apps says so when you add it, and in its settings.

Likes and dislikes apply to the song playing, and need you to be signed in to YouTube Music in the app. Buttons, sequences and automations can also play a YouTube Music link, jump 15 or 30 seconds, change the volume and, with Pear Desktop, add a song to the queue. The state is under `youtubemusic.`: `youtubemusic.track`, `youtubemusic.liked`, `youtubemusic.volume`… The **Now playing** widget gets the same extra buttons while the music comes from one of these apps.

Playing an album or a playlist with Pear Desktop replaces its queue. The first song starts right away and DashHub adds the others one by one, up to the first 100. Search results and lists come from YouTube Music without your account, so DashHub can't show the songs of a private playlist, but YouTube Music Desktop App can still play it.

Both apps listen on your network, not only on this computer. They ask before they let a program in.

## Home Assistant

1. In DashHub, turn on **Home Assistant** in **Editor → Extensions**.
2. Click the address field. DashHub looks for Home Assistant on your network for about two seconds, then lists what it found. Pick yours. If the list stays empty, type the address you open Home Assistant at, like `http://homeassistant.local:8123`.
3. In Home Assistant, click your name at the bottom left, open the **Security** tab and scroll to **Long-lived access tokens**. Click **Create token**, name it DashHub and copy it. Home Assistant shows it only once.
4. Paste it in DashHub and save. After a few seconds the message at the top of the extension goes away. Add a **Device or sensor** widget: its list shows your lights, plugs and sensors.

Widgets:

- **Device or sensor:** a tile for any device or sensor. It shows the state or the value, a tap does the usual thing (a light turns on or off, a script runs) and a long press opens its controls: brightness, color and effect for a light, target and mode for a thermostat or a water heater, position and slats for a blind, start and dock for a vacuum or a robot mower, source and volume for a speaker. The weather, a calendar's next event, a person or an update get a tile too. On a sensor with a number, the long press shows its last 24 hours.
- **Whole home:** every area that has devices, as a grid of rooms with the temperature and how many lights are on. A tap opens the room with its devices sorted by kind, and a long press turns its lights on or off. The top line counts what needs a look: a leak, smoke, an open door or window, an unlocked lock, a low battery, a device that went offline, and motion if you ask for it.
- **Room:** the lights of one area with a brightness slider and colors, then the area's devices. A tap uses a device and a long press opens its controls. A device you add to the area in Home Assistant shows up on its own, or you can pick the ones you want.
- **Lights** and **Blinds and doors:** every light or cover of an area, or of the whole home, each with its own slider and buttons, plus a button for all of them at once.
- **Sensors:** an area's temperature, humidity, doors, windows and leaks at a glance, with alerts in color.
- **Sensor history:** the curve of one sensor over 3 hours, 12 hours, a day or a week, with its lowest and highest value.
- **Scenes**, **Remote** (power, volume, playback, channels and inputs of a TV or a speaker), **Alarm** (arm in any mode or disarm in one tap) and **Power use** (what each meter draws right now, biggest first).
- **Thermostat:** for a thermostat, an air conditioner or a water heater.
- **Camera:** a picture refreshed every few seconds. A tap opens the camera large, live when it can.
- **Speaker or TV player:** the DashHub player for a Home Assistant media player, with cover, controls, seeking and lyrics.
- **To-do list:** tick items off and add new ones. Dates show next to the items that have one, in color once they are late.
- **Home Assistant messages:** the banners your automations sent and the answers from Assist.

Actions:

- **Lights:** on, off, a brightness slider, a color, or a white from warm to cool.
- **Scenes and scripts.**
- **Any device:** switches, fans, locks, covers, alarms, media players and so on, with one action that turns it on or off (lock or unlock, open or close, arm or disarm). If your alarm needs a code, enter it in the extension's advanced settings.
- **Send a command:** open, close or stop a cover or a valve, tilt the slats of a blind, lock or unlock, arm an alarm in a given mode, start or dock a vacuum or a mower, play, pause or skip on a speaker, trigger an automation, press a button, start a timer.
- **Set a level:** brightness, cover position, fan speed, volume, thermostat target or a number, as an action or as a slider.
- **Set a thermostat**, **Pick an option** (a select, an input source, the mode, fan or swing of an air conditioner, the suction of a vacuum) and **Turn an area on or off**, which also takes a whole floor.
- **Send a notification** to a phone, **Say a text** on a speaker, **Ask Assist** a sentence, **Add to a to-do list** and **Fire an event** that an automation can start from.
- **Call a service:** any Home Assistant service, for what the actions above don't cover.

**Banners from Home Assistant.** An automation can show a banner on your screens, for a doorbell or a finished wash. In the automation editor, click the three dots, then **Edit in YAML**, and add this action:

```yaml
- event: dashhub_notify
  event_data:
      title: Doorbell
      message: Someone is at the front door
      camera: camera.front_door
```

The `camera` line is optional. With it, a tap on the banner opens that camera live. Replace `camera.front_door` with the name of yours, which you find in Home Assistant in **Settings → Devices & services → Entities**.

Banners only work when the token comes from an administrator account. You can change the event name in the extension's settings. DashHub can also show the notifications Home Assistant adds to its own panel.

**If it doesn't connect,** the extension says why:

| Message                                    | What to do                                                                                                                                                                     |
| ------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Home Assistant refused the access token    | Create a new token (step 3) and paste it. DashHub tries a wrong token only once, because Home Assistant can block a PC that insists.                                           |
| Home Assistant isn't answering             | Open the address in a browser on the PC that runs DashHub. If the page doesn't open there either, try the address with numbers from the list, like `http://192.168.1.20:8123`. |
| Start the address with http:// or https:// | Change the start of the address as the message says.                                                                                                                           |
| The certificate isn't trusted              | If it is your own server at home, turn on **Accept a self-signed certificate** in the advanced settings.                                                                       |
| Home Assistant blocks this PC              | Open the file `ip_bans.yaml` in Home Assistant's configuration folder, remove the lines with this PC's address, then restart Home Assistant.                                   |

**Good to know**

- DashHub only follows the devices your pages use, and the lights it counts, so a big installation doesn't slow the screens down. The **Whole home** card, and the lights, blinds, sensors and scenes cards when no area is picked, follow the devices of every area.
- Lights react right away. Sensors refresh every 2 seconds at most, and a history curve every 5 minutes.
- Four live cameras can be open at the same time. On a screen that reaches your PC through a DashHub server, a camera shows pictures instead of live video.
- The weather tile shows the current weather, without the forecast. **Power use** shows what is drawn now, without the totals of the day.

Locks, alarms, doors and gates work like the rest: what goes on your screens is your call. Keep in mind that anyone who can touch a screen with control access can press the key. When you import a profile from someone else, keys that act on any device, send a command, set a level or call a service arrive switched off until you check them.

## MQTT

Shows and controls anything that talks to your own MQTT broker (such as the Mosquitto add-on): Zigbee2MQTT, Tasmota, ESPHome, or your own scripts. It's separate from Home Assistant, which it doesn't need.

1. Turn on **MQTT** in **Editor → Extensions** and enter the **Broker address**, like `192.168.1.10`. Add the user name and password if your broker asks for them.
2. For an encrypted broker, turn on **Encrypted connection (TLS)**. If its certificate is one you made yourself, also turn on **Accept a self-signed certificate**, for a broker on your home network only.
3. Save. The extension's page says **Connected** and how many devices it found.

**Devices that announce themselves** show up on their own: sensors, switches, lights with their brightness, buttons, numbers, lists and blinds. In Zigbee2MQTT, turn on the **Home Assistant** integration in its settings for this, even without Home Assistant. Add the **MQTT device list** widget for all of them, or one room or device, and **MQTT device** for a single key. A tap switches it, and a long press opens its controls. Light colors aren't supported, and neither are lights announced with their own templates. DashHub follows up to 2,000 of these entities, and the extension's page says when there are more.

**Anything else** you can follow by its topic. Add the **MQTT value** widget and pick the topic in **What to show**. The list holds the topics your broker has kept or that arrive while you look, and you can also type one. If the message is JSON, **Value in the JSON** picks one part of it.

**Named values** are for conditions and automations. In the extension's settings, pick a topic under **Value 1**, give it a name and, if you like, a unit. The next one appears once the first is filled in, up to 16. `+` in a topic stands for one level and `#` for everything after it: the value is then the last message that matched.

Actions for buttons, sliders and automations:

- **Publish an MQTT message**, with `{variables}` in the message and the option to keep it on the broker.
- **Switch a topic on or off**, with your own messages. Pick a named value in **Value that shows the state** so the button lights up and toggles from the real state.
- **Slider that publishes to a topic**, between the minimum and maximum you set.
- **Switch an MQTT device**, set its level, move a blind or pick one of its options.

A message only shows when it arrives, or when the broker kept it. "Last update" counts from the moment DashHub received it. When you import a profile from someone else, its MQTT keys arrive switched off until you check them.

## What the PC is doing

The built-in **Computer** extension also tells automations what the PC is doing, under `windows.*` (its name on every system). Its settings are in **Editor → Extensions → Computer**.

- `windows.locked`, `windows.idle` (seconds without keyboard or mouse) and `windows.away`, true once the PC is locked or idle for longer than **Away after**.
- `windows.slept_at` and `windows.woke_at`, the time of the last sleep and wake. A `change` trigger on `windows.woke_at` runs something each time the PC wakes up.
- `windows.mic` and `windows.camera`, with the apps using them in `windows.mic_apps` and `windows.camera_apps`. Windows, Linux and macOS 14 or later name the apps using the microphone. A Mac tells when a camera is on, but not which app holds it.
- `windows.commands.<name>`, the output of your **Command sensors**, one per line like `updates = checkupdates | wc -l`. They run on this PC at the interval you pick, and only you can change the list.

It also adds actions: turn the screens back on, switch Wi-Fi or Bluetooth, and set or mute the volume of one app, also as a slider (Windows and Linux). The **App mixer** widget shows a slider and a mute button for each app playing sound, with its icon.

In its settings, **Show this PC in Home Assistant** publishes the sensors you pick to an MQTT broker, often the Mosquitto add-on, with Home Assistant's discovery, so the PC shows up as a device with its sensors and buttons. The buttons can lock the PC, put it to sleep, turn the screens off or on, or run the sequences you pick. Anyone who can publish on the broker can press them, so only pick what you would run from your phone. Taking a sensor or a button off the list removes it from Home Assistant, and the device reads as unavailable while DashHub is closed.

## Windows and layouts

The built-in **Computer** extension also moves the windows of your PC from a tile. There's nothing to install on Windows.

1. In the editor, open **Computer** in the widget library and add **Left half**, **Right half** or **Next screen**. For the rest, add a **Button** and choose one of the actions below.
2. Leave **Window** empty to act on the window you're using, or pick an app.
3. Press the tile.

**Move, snap or minimize a window** puts it on a half, a third, two thirds or a quarter of the screen. It can also center it, give it the full height, maximize, minimize or restore it, and send it to another screen. A window sent to another screen keeps its place, so a right half stays a right half.

**Bring an app to the front** shows the window of an app and opens the app only when it's closed. When the app is already in front, another press shows its next window, minimizes it or does nothing, as you prefer.

**Keep a window on top** turns it on or off for one window.

The **Open windows** widget lists what's open, with the icon of each app. Tap a window to show it, and tap the one in front to minimize it. View-only screens see the names of the apps but not the window titles.

### Save and restore a layout

1. Place your windows the way you like them.
2. Run **Save the window layout** with a name, like `Work`.
3. Add a button with **Restore a window layout** and pick that name.

Turn on **Open the apps that are closed** to have DashHub start the missing apps first. Each one gets up to 25 seconds to show its window. If a screen is unplugged, its windows go to the main one, at the same place. A layout holds the apps and the positions of their windows. Titles aren't saved, only a scrambled fingerprint that tells two windows of the same app apart. You can keep 30 layouts.

### What each system allows

- **Windows**: a window that runs as administrator can't be moved unless DashHub runs as administrator too. Windows on another virtual desktop are left alone.
- **macOS**: allow DashHub in **System Settings → Privacy & Security → Accessibility**. macOS doesn't let an app keep another app's window on top.
- **Linux with X11, or KDE Plasma on Wayland**: everything works.
- **GNOME on Wayland**: GNOME hides windows from other apps. Install the [Window Calls](https://extensions.gnome.org/extension/4724/window-calls/) extension, then log out and back in.
- **Sway and Hyprland**: a window you place becomes a floating window. There's no minimize and no always on top.
- **Other Wayland desktops**: they give apps no way to move windows, and the tile says so.

## Google Home

Google doesn't let other apps read your Google Home devices, so the extension works in three parts. Turn it on and use whichever you need.

**Speakers and screens.** Nest speakers, Nest Hubs, Chromecasts, Google TVs and speaker groups on your network show up by themselves, with no account. The **Google speakers** widget lists them with what's playing, play and pause, mute and a volume slider. The **Google speaker player** is the DashHub player for one of them, with cover, controls, seeking and lyrics. There's also a volume slider preset and an action that plays a link to a song, a video or a picture.

**Everything else, through Google Assistant.** Lights, plugs, blinds, locks, vacuums, TVs and thermostats get their commands the way you would say them, like "turn on Living room lamp" or "set Bedroom to 19 degrees". Google only allows this through a project you create in your own Google account. It's free and takes about ten minutes:

1. Open [console.cloud.google.com](https://console.cloud.google.com) and sign in. In the project menu at the top, click **New project**, name it DashHub and click **Create**.
2. In the search bar at the top, type **Google Assistant API**, open it and click **Enable**.
3. Open the menu, then **APIs & Services → OAuth consent screen**. Fill in an app name (DashHub) and your email, choose **External**, and add your own Google account as a test user. While the project is private, Google only lets the accounts on that list sign in.
4. In DashHub, turn on **Google Home** in **Editor → Extensions**. Its card shows an address that ends with `/p/googlehome/callback`.
5. Back in Google Cloud, go to **Credentials → Create credentials → OAuth client ID** and choose **Web application**. Under **Authorized redirect URIs**, click **Add URI**, paste the address from step 4 and click **Create**.
6. Copy the **Client ID** and the **Client secret** into DashHub and save. Then open the sign-in link the card shows, on this PC, and allow access. Google warns that it hasn't verified the app: that's expected, since you made it yourself. Click **Continue**.

Name devices and rooms in DashHub exactly as they're named in the Google Home app, and pick the Assistant language they're named in.

**Rooms and devices.** In the extension settings, list your devices one per line: the room, the device, then its kind, like `Living room / Ceiling light / light`. You can leave the kind out when the name already says it (a lamp, a blind, a TV). Your rooms then fill the whole home, lights, blinds and room cards on their own, and Nest thermostats join the room they're in. A TV or a speaker that's also on your network gets its real volume and what's playing.

Widgets:

- **Google Home device:** a tile for a light, plug, fan, blind, lock, garage door, vacuum, TV, speaker, thermostat or scene. A tap does the usual thing and a long press opens its controls: brightness and colors, speed, position, volume and channels, temperature and modes.
- **Whole home**, **Room**, **Lights**, **Blinds and doors**, **Scenes** and **Remote:** the same cards as Home Assistant, so both look alike on a page. The room card still takes its own list of devices if you'd rather not fill in the settings.
- **Google Home thermostat** and **Google Assistant:** type or tap a command, broadcast a message on every speaker, and read Google's answers.

Google doesn't tell DashHub the state of these devices, so the tiles show the last command DashHub sent. A change made by voice or in the Google Home app doesn't show up. Routines don't run from typed commands, which is a Google limit.

**Nest thermostats with their real state.** If you have a Device Access project (Google charges a one-time fee to open one), enter its project ID in the advanced settings and sign in again. The thermostat widget then shows the real temperature, humidity, mode and whether it's heating, and changes the target and the mode directly.

## Philips Hue and Elgato lights

**Philips Hue** works without a Hue account. Turn the extension on, then press the round button on top of your Hue bridge when DashHub asks. Lights and rooms get on and off, a brightness slider, color, white temperature and scenes.

**Elgato** Key Light, Key Light Air, Ring Light and Light Strip are found by themselves. If yours doesn't show up, enter its IP address in the settings (the Elgato Control Center app shows it). You get on and off, brightness, white temperature, and color on the Light Strip.

Neither needs anything plugged into the PC.

## Lights: Govee, WiZ, LIFX, Nanoleaf, Tapo, Kasa, Yeelight, Twinkly, Lepro and OpenRGB

The **Lights** extension drives these brands on your local network, and Lepro over Bluetooth. Only Tapo asks for an account. Each light gets on and off, a brightness slider, color and white temperature when it has them.

- **Govee:** turn on **LAN Control** for each light in the Govee Home app. Lights without it can't be reached this way.
- **WiZ**, **LIFX**, **TP-Link Kasa** and **Twinkly** are found by themselves.
- **TP-Link Tapo:** enter the email and password of your Tapo app in the settings of the extension. The lights check them on your own network, nothing goes to the internet. If the status line says that a light doesn't accept other apps, update it in the Tapo app and turn on **Third-Party Compatibility**.
- **Xiaomi Yeelight:** turn on **LAN Control** for each light in the Yeelight app. Xiaomi lights that only work with the Mi Home app can't be reached.
- **Lepro strips:** the PC needs Bluetooth and has to be near the strip. Close the Lepro app first, and disconnect the strip from Home Assistant if you use it there, because the strip only takes one connection at a time. It then shows up by itself after a few seconds, without an account. There is nothing to pair, in Windows or on the strip: don't hold its button to reset it, that would likely remove it from the Lepro app. If DashHub can't hear a strip you already use, it says so in the settings and keeps looking. DashHub stays connected to the strip so that it reacts at once. To share it with the Lepro app or Home Assistant, turn off **Stay connected to the strip** in the settings: DashHub then lets go of it after a minute without use, and the next press takes a few seconds. You can also hand it over from a button or an automation, with the action **Connect to the Lepro strip**. Only the S1-5 has been tested, already set up in the Lepro app. Lepro strips don't work with DashHub on macOS, and a future update of the strip could stop DashHub from reaching it.
- **Nanoleaf:** when the status line asks, hold the power button of the panels for 5 to 7 seconds, until they flash. DashHub keeps the key it gets and never asks again.
- **OpenRGB:** turn on the SDK server in OpenRGB (**SDK Server → Start Server**). Each device (keyboard, mouse, RAM…) shows up as one light. To switch profiles, save them in OpenRGB, then add the **OpenRGB profiles** widget, or give a button the action **Load an OpenRGB profile**. If OpenRGB runs on another computer, enter its address in the settings.

If a light is missing, add its IP address in the settings. The pencil next to a light in that list gives it another name.

If you also use Philips Hue, WLED or Elgato lights, turn on their own extension: their lights then show up in **Lights** too, next to the others. If they don't, tick them under **Brands** in the settings.

### Widgets

- **One light:** on and off, brightness and quick colors.
- **Light list:** all your lights, or the ones you pick.
- **Light color:** a full color picker.
- **Light effects:** moods such as Relax or Movie night, moving effects such as Rainbow or Fireplace, and the effects built into your lights.
- **OpenRGB profiles:** your saved profiles, one press each.

Press the name of a light in a widget to see everything it can do.

### Make the lights follow the music or your PC

Open a light, then **Follow**. You can also use the action **Make a light follow the music or a value** on a button or in an automation.

- **The cover of the song:** the light takes the colors of the cover, then gets its look back when the music stops.
- **The rhythm of the music:** for Lepro strips and OpenRGB devices that have a Direct mode.
- **The colors of the screen:** see below.
- **A value of DashHub:** the light goes from one color to another, for example from green to red as the processor heats up. On a keyboard or a strip, it can fill up like a gauge.

You can choose this for one light, for a brand or for all of them. The closest choice wins: a light with its own choice ignores the one made for all the lights. A light that is off stays off.

### Make the lights follow the screen

Each light takes the colors of the part of the screen it sits next to. Set it up once in **Editor → Extensions → Lights**, under **Follow the screen**:

1. Pick the **Screen**, then press **Add a light** under **Lights around the screen**. A strip shows up as a row of LEDs, a bulb as a single one.
2. Pick a side, such as **Top**, then press or drag over the LEDs that are on it. The real strip shows the same colors, so you can see where each LED is. It keeps them until you press **Turn preview off** or leave the settings. **Behind or in front** gives the average color of the whole screen, and **Dark** leaves the LEDs off.
3. Check the drawing. DashHub works out which way the strip runs from its corners, and how far it goes when it stops halfway along a side. Pull the round handles to correct where it stops, past the edge of the screen if your strip is longer, or press the name of a section to reverse it.
4. Drag a strip away from the screen, or a lamp to where it stands in the room. The farther a light is, the more of the screen it follows and the more its colors blend. To choose the part yourself, select the light, then drag its colored area or the corners of that area. **Back to the automatic area** undoes that. For an exact size, zoom in with **+** or Ctrl and the wheel, or type the values under the drawing.
5. Press **Play the test**. A moving picture fills the screen and the lights follow it.
6. Press **Follow the screen**.

The preview, the test and **Follow the screen** turn the lights on if they are all off. If you turn one off while it follows, it stays off.

The action **Lights follow the screen** starts it, stops it, or switches between the two, for all the lights or only one. Put it on a button, which stays lit while the lights follow, or use it in an automation.

The other settings:

- **Updates per second:** 15 suits a Lepro strip, 25 is the most. Bulbs stay slower, each brand has its own limit.
- **Smoothness** and **Color intensity**.
- **Minimum brightness:** at very low power, the white of some strips turns red. Raise this until dark scenes keep their color. The lights then never go fully dark, except the LEDs you marked **Dark**.
- **Pixels to ignore at each edge**, for a taskbar or a border that shouldn't count.
- **Ignore the black bars of films**.

Games in borderless or windowed fullscreen work. A game in exclusive fullscreen or a protected video such as Netflix can come out black. On Windows, the graphics card does nearly all the work. Windows only lets four programs capture the screen that way at once, so if recording apps take every place, DashHub says so and uses a slower way until one is free.

### Correct the colors of a light

Two lights rarely show the same white, and some strips turn red when they are dim. A color profile corrects what DashHub sends to a light, whether you pick a color, play an effect or follow the screen. In **Editor → Extensions → Lights**, under **Color correction**, press **Calibrate** next to a light:

1. The light shows white. Hold a white sheet of paper near it and move **Red**, **Green** and **Blue** until you see no tint. **Without correction** shows the color as it was, to compare.
2. Do the same with two dimmer whites, then look for the dimmest one the light can show.
3. Match red, green and blue with the square on the screen.
4. Give the profile a name and save it. The light uses it at once.

The last window is also the advanced mode, which **Edit profile** opens later. **Color** adds any color you want to get right, **Try a color** shows what the whole profile makes of one, and the settings below change the dimmest white, how far the correction of the whites reaches, the saturation and the contrast.

One profile can serve several lights: pick it in the list under each one. **Lepro S1-5** comes ready made, measured with a camera on one strip, and Lepro strips use it unless you choose something else. Whites chosen by temperature and the effects built into a light are not corrected.

### Be warned by a light

Create an automation, choose when it runs (a doorbell, a download that ends, a temperature that is too high), then add the action **Flash the lights**. The light flashes, then goes back to what it was doing.

### Color part of a light

The action **Paint a gradient** colors OpenRGB devices, LIFX and Lepro strips and Nanoleaf panels with one or two colors, on the whole light or on one zone, such as the logo of a keyboard.

## WLED

Drives LED strips and panels that run [WLED](https://kno.wled.ge), over your local network and without an account.

1. Set up the light with the WLED app first, so it's on the same network as the PC.
2. In **Editor → Extensions → WLED**, turn the extension on. Your lights show up under **Detected lights** after a few seconds.
3. If one is missing, enter its IP address under **Light addresses**. WLED shows it on its own page, under **Info**. A name like `wled-desk.local` works too.
4. Add a widget:
    - **WLED strip** shows one light with its real colors. Slide a finger along the strip to change the brightness, and tap a preset to play it. Tap the name of the light to open the colors, the effects, the palettes, the speed and intensity, the night light, sync and the segments. A light with a single segment doesn't show that last part.
    - **WLED lights** lists all your lights, to switch each one or all of them.

Buttons and automations can switch a light, set its brightness, color or white, play a preset, a playlist, an effect or a palette, go to the next preset, change one segment, start the night light and turn sync on or off. Pick **All WLED lights** to act on every light. With a preset, each light then plays its own preset of that name. The brightness, the effect speed and the effect intensity can also go on a slider or a knob.

A few things to know:

- Save your presets in WLED first. DashHub plays them but doesn't create or change them. It lists the first 60 of each light.
- While an effect runs, the strip shows a fresh picture of the LEDs every 2 seconds. WLED only sends this picture to one screen at a time, so the **Peek** preview on its own page stops. Turn off **Moving colors** in the widget to leave it alone.
- With **sync** on, your other WLED lights copy this one if they're set to receive in WLED.
- The night light fades out over the time you pick, then turns the light off.
- DashHub follows up to 32 lights. It connects to them only while a screen or an automation uses them.

DashHub talks straight to your lights. Nothing goes through the internet.

## Sonos

Turn the **Sonos** extension on and your speakers are found on your local network, with no account. Add the **Sonos player** widget for what plays in a room, with its artwork, controls and lyrics, and the **Sonos rooms** widget for the volume and mute of each room. On a room, the group button picks which other rooms play along.
If no speaker shows up, enter the IP address of one of them in the settings (the Sonos app shows it under **Settings → System → About my system**). Artwork comes from the speaker, or from the music service when the speaker points there.

## Universal remote

Turn the **Universal remote** extension on, then turn on your TV, box or amplifier. The devices DashHub recognizes show up in the settings of the extension: press **Add** next to one and follow what its screen says.

If yours isn't there, press **Add a device**. DashHub looks at every machine on your network for about ten seconds and lists them under **IP address**. Pick yours: when DashHub recognizes it, the kind of device and its name are filled in. You can also type the address yourself.

The **Universal remote** page is ready to use. For your own page, add **Full remote**, **Arrows**, **Group of buttons** or **Apps or inputs**, and choose the device in each one. A full remote can send the sound to your amplifier (**Sound goes to**) and turn it on and off with the TV (**Also turn on and off**). Keys and automations get the same buttons.

### What each device can do

| Device | How it lets DashHub in | Read back | Good to know |
| --- | --- | --- | --- |
| Android TV, Google TV, Nvidia Shield, Freebox Pop Player | Type the code the TV shows | On or off, app, volume | The device doesn't list its apps, so DashHub offers the common ones and you can type the name of another. A box that leaves the sound to the TV shows no volume. |
| LG (webOS) | Accept the message on the TV | On or off, volume, input, app | To turn the TV on, it must allow being turned on by the network. |
| Samsung (Tizen, 2016 and later) | Accept the message on the TV | On or off, and the volume on most models | The current app isn't shown. |
| Apple TV | Type one or two codes shown on the TV | On or off, app, what plays | Buttons and volume depend on the model and on what the Apple TV is plugged into. |
| Roku | Nothing to accept | Input, app, play or pause, and on or off for a Roku TV | Volume, channels and power exist only on a Roku TV. |
| Denon, Marantz | Nothing to accept | On or off, volume, input | Turn on network control in standby on the amplifier, or DashHub can't turn it on. |
| Yamaha MusicCast | Nothing to accept | On or off, volume, input, play or pause | Turn on network standby to turn it on from DashHub. |
| TV over HDMI (CEC) | Nothing to accept | On or off, when the TV answers | Needs the `cec-client` program and a machine whose HDMI port speaks CEC: a Raspberry Pi, or a PC with a USB-CEC adapter. Most PC graphics cards don't. |
| Infrared or radio remote | Learn the buttons, or start from a brand | Nothing | Sent by a Broadlink box, or by an Android phone with an infrared emitter while DashHub Companion is open on it. Radio needs a Broadlink box that does radio. |

DashHub shows only what the device really reports. An infrared remote never says if the TV is on, so its power key has no state.

### When a device refuses

- **Samsung says no:** a TV that was told no once stops asking. Open **Settings → General → External Device Manager → Device Connection Manager** on the TV, allow DashHub in the device list, and add the TV again.
- **Samsung TVs from 2014 and 2015** want an encrypted link that DashHub doesn't speak. Use an infrared remote for those.
- **Apple TV:** open **Settings → AirPlay and HomeKit → Allow Access** and choose **Anyone on the Same Network**. After several wrong codes, it asks you to wait a few minutes.
- **Android TV:** if you closed the code on the TV, type anything and confirm. The TV shows a new code.
- **Roku:** open **Settings → System → Advanced system settings → Control by mobile apps** and choose **Enabled**.
- **Must be connected again:** the device forgot DashHub, often after a reset or an update. Press **Connect again** next to it.

### Infrared and radio

In the settings of an infrared remote, **Learn a button** listens to your real remote through a Broadlink box. You can also start from the ready-made buttons of a TV brand, or paste codes: a whole Flipper `.ir` file, a Pronto code or a Broadlink code. A phone can send infrared but can't learn it.

DashHub talks straight to your devices. There is no account and nothing goes through the internet. On a DashHub server in Docker, use host networking: with a bridge, DashHub can't look at your network, so type the address of the device.

## MIDI

Turn the **MIDI** extension on, plug in your keyboard, controller or synth, or start your music software, then press **Add** next to its name. DashHub opens only the devices you add.

Three things then work:

- **Send:** keys, sliders and automations play notes, change a control (CC), choose a sound (Program Change), bend the pitch, or press play, stop and record in your music software.
- **Receive:** press **Learn a button or a fader**, move it on your controller, and choose what it does: move a DashHub slider or run actions. **Follow DashHub** sends the value back, to light a button or move a motorized fader.
- **Show:** the notes held, the controls and the pitch wheel of the device can be used in states, conditions and automations.

The **MIDI mixer** page has eight channels with volume and pan, and the **MIDI instrument** page has a piano, pads and knobs.

- On Windows, a device can be used by one program at a time. If it's busy, close the other program. To control music software on the same PC, install a virtual MIDI cable such as loopMIDI and choose it in both programs.
- On a Mac and on Linux, DashHub can show itself to your music software as a MIDI device: turn on **Lets music software on this computer see DashHub as a MIDI device**.
- Bluetooth MIDI devices show up once they're paired with the computer.
- The device must be plugged into the machine that runs DashHub. In Docker, pass `/dev/snd` to the container.
- A DashHub started from its source with Python 3.13 or later has no MIDI. The installers and the Docker image have it.

## OSC

OSC lets apps such as VRChat, QLab, Resolume, TouchDesigner and REAPER talk over the network. Turn OSC on in the app, then turn on the **OSC** extension and press **Add an app**. For VRChat, QLab, Resolume and REAPER, the ports are filled in and the common controls are listed. For any other app, type the port it shows in its OSC settings.

- **Send:** press, turn on or off, set a level, or send any value to an address such as `/example/1`. You can choose the type of the value (number, whole number, text, on or off) or leave it on **Automatic**. Several values are separated with commas.
- **Receive:** under **What apps can control in DashHub**, add a control, move it in the other app, and choose what it does: move a slider or run actions. What an app sends back also shows on your keys and sliders.
- The **OSC mixer** page has eight faders, eight switches and eight buttons to link to any app.

OSC has no password. DashHub listens only to apps on the same computer until you choose **Every device on my network** under **Who can control DashHub with OSC**. It sends only to computers on your own network. An OSC or MIDI message can only start what you chose for it: its content is a value, never a command.

## Bluetooth keyboard and mouse

An Android phone or tablet can be the keyboard and mouse of a computer, a TV or a console, with nothing to install on that device. It works without DashHub running anywhere: see [Keyboard and mouse](ANDROID.md#keyboard-and-mouse).

When the phone is also paired with DashHub, turn on the **Bluetooth keyboard and mouse** extension. DashHub then drives that keyboard from any screen or automation: the **Trackpad** and **Keyboard** widgets, shortcuts, text, media keys, clicks, and the choice of the device to control. The **Keyboard and trackpad** page has them all. DashHub can sit on one computer and type on another.

The phone must have Android 9 or later, and **Keyboard and mouse** must stay on in DashHub Companion. Set the keyboard layout of the other device there, or some letters come out wrong. Text that this layout can't type is skipped.

## Network and Wake-on-LAN

The **Network** extension is off until you turn it on. List what to watch, one per line: an IP address, a device name, or a website address starting with `https://` for things that don't answer a simple check. Each one gets its status, how long it takes to answer, a short history and how many checks failed lately. Something is marked down only after 3 failed checks in a row, and back up after 2 good ones. You can change both numbers.

Automations can react to `network.targets.<name>.up`, for example to warn you when the internet drops.

**Wake-on-LAN** turns on a device that's asleep or off, if the device allows it. Under **Devices to wake**, write one line per device: a name without spaces and its MAC address (the device's settings or your router's device list show it), like `NAS AA:BB:CC:DD:EE:FF`. To also see when it's awake, add the usual wake-up settings and the device's IP address, like `NAS AA:BB:CC:DD:EE:FF 192.168.1.255 9 192.168.1.20`. In `192.168.1.255`, keep the first three numbers of your device's address. The key first says the wake-up signal left, then waits for the device to answer before saying it's awake. DashHub can't wake the PC it runs on, since it sleeps with it: for that, use something that stays on, like your router, a NAS, a Raspberry Pi or a phone app.

## Clipboard

The **Clipboard** extension copies text (variables included), an image or files to the PC's clipboard, clears it, tells you what it holds, or reads its text into a variable when you ask. It doesn't watch the clipboard unless you turn that on, and even then screens only learn the type and the length. A short preview of the text is a second setting, off by default, and view-only screens never get it.

## Clips

**Clips** keeps the last moments of your screen in memory, with the sound you choose, and saves them as a video when you press a key. Nothing is written to the disk until then. The extension is experimental: tell us if something goes wrong on your PC.

1. Turn on **Clips** in **Editor → Extensions**. A line under its name says what it records.
2. Add **Save clip** to a page, from the **Clips** part of the library.
3. Press it after something worth keeping. The video lands in the **Clips folder** you see in the settings, named after the game when DashHub knows it.
4. Tap the notification, on your screen or on the PC, to open the folder with the clip selected.

### Settings

- **My microphone** is off at first. Flip its switch to be heard in the clip, and pick another microphone if you have several.
- **Audio sources** starts with what you hear on the PC. **Add a sound** adds another output or a single app. Each one has its own switch and volume. With SteelSeries Sonar, you can add Gaming and Chat, then turn off the first one to leave Media out.
- **When to record** decides when Clips runs: all the time, while you play a game, during a Discord call, or only when you start it. The rest of the time its recorder is closed and uses nothing. For any other moment, make an automation that runs **Turn clip recording on or off**.
- **Screens to record** shows your screens where they stand on your desk, with their numbers. Click one to record it or leave it out. At first only the main one is on. With several, a clip is one video per screen, and a screen you unplug is recorded again when it comes back.
- **Performance** sets the length, resolution, frame rate and quality together. **Automatic** adapts to your PC. **Ultimate** records at the full size and rate of your screen for one minute. Change any of these yourself and it becomes **Custom**.
- **Video format**, in the advanced options: H.264 plays everywhere. H.265 makes smaller files and shows up only if your graphics card can record it.

- **Shortcut to save a clip** works in every app, full screen games included. It is empty until you choose one. Linux needs [one more permission](LINUX.md#optional-keyboard-and-mouse-triggers) for it.
- **Also show a notification on the PC** is on at first. Turn it off to keep only the banner on your screens.

Windows lets only a few programs record a screen at the same time. If Clips says the screen can't be recorded, close another recorder.

Clips turned off in **Extensions** costs nothing at all.

### What each system needs

| System | What to know |
| --- | --- |
| Windows 10 and 11 | Nothing to install. A single app can be recorded from Windows 10 version 2004. The "N" editions of Windows need the Media Feature Pack, in the optional features of Windows. |
| macOS 13 and later | macOS asks for the screen recording permission, and for the microphone if you turn it on. |
| Linux | Clips uses GPU Screen Recorder, a free program. If it is missing, the settings of the extension offer to install it. On Wayland, the system asks which screen to share the first time, and Clips records only that one. |

When the graphics card cannot record video, the processor does it, at 720p and 30 frames per second. Protected videos, such as Netflix in some browsers, stay black.

## Wallpaper Engine

1. Start Wallpaper Engine on your PC.
2. Turn on **Wallpaper Engine** in **Editor → Extensions**.
3. Add **Wallpapers** from the library and tap one. The wallpaper of your PC changes.

**Current wallpaper** shows what is on a monitor. A tap opens the gallery, or picks another one at random.

Buttons and automations can set a wallpaper, pick one at random among those you choose, start a playlist, go to the next one, pause and mute. For another wallpaper in the evening, create an automation with **At a set time** under **When** and **Change the wallpaper** under **Then**.

If Wallpaper Engine shows the same wallpaper on every monitor, or stretches one across them, a change applies to all of them.

The [desktop widgets](DESKTOP.md) show your real wallpaper in the editor. To get that picture, Wallpaper Engine draws the wallpaper once, for about a second, in a window outside your monitors. DashHub keeps the picture and draws it again only for another wallpaper or other settings. It waits while a game is in full screen.

On Linux, install [linux-wallpaperengine](https://github.com/Almamu/linux-wallpaperengine), and have Wallpaper Engine and its wallpapers in your Steam library. Playlists are not available there, and pictures are the small previews of the authors. If your desktop draws its own background, as GNOME and KDE do, linux-wallpaperengine may not be able to show anything.

## Habit Streaks

**Habit Streaks** keeps track of your habits. List them under **Extensions → Habit Streaks**, one per line, then add a Habit key for each one: a tap ticks it off for today, another tap undoes it, and the key shows how many days in a row you've kept it up. The Streaks widget shows the last 21 weeks, brighter on the days you did more, and the Today widget fills a ring as you go. The history stays on the PC and survives updates. Renaming a habit starts its history over.

## Web pages on a tile

The **Web page** widget shows a site inside a tile, with a zoom and an optional reload every few minutes. Some sites refuse to be shown inside another page and stay blank.

## Calendar

Shows your agenda from Google Calendar, iCloud, Outlook, Notion or an .ics file. DashHub only reads your calendars, it never changes them.

### Connect an account or add a file

In **Editor → Extensions → Calendar**, turn it on and click **Connect a calendar**. A page opens with one block per service. Once connected, tick the calendars you want to see. Then add the **Agenda**, **Next up** or **Month** widget from the library.

- **Google Calendar:** the page walks you through a small free Google project of your own, about three minutes, then you sign in. The private link below is quicker to set up. Signing in only works on the PC that runs DashHub, so a DashHub Server uses the private link.
- **iCloud:** create an app-specific password on Apple's page and paste it with your Apple email. Your usual Apple password doesn't work here. The same block takes Nextcloud, Fastmail and other CalDAV servers: replace the server's address.
- **Notion:** create a token on Notion's page and paste it. DashHub lists the databases that have a date, and you tick the ones to show. The Notion Calendar app can't be read: connect the Google or iCloud account it shows instead.
- **Calendar file:** pick an .ics file. DashHub keeps a copy, so add it again when the file changes.

You know it worked when the calendar appears under **Your calendars**, at the top of the page. To disconnect an account, click **Remove** there.

### Use a private link

A link needs no account, and it's the way to go for Outlook.

1. Copy the calendar's private link:
    - **Google Calendar:** Settings, click the calendar on the left, then **Integrate calendar**, and copy **Secret address in iCal format**.
    - **Outlook:** Settings, Calendar, **Shared calendars**, **Publish a calendar**, then copy the **ICS** link.
    - **iCloud:** share the calendar as a **Public Calendar** and copy its link.
2. In **Editor → Extensions → Calendar**, turn it on and add one row per calendar: a name if you like, and the link.
3. Add the **Agenda**, **Next up** or **Month** widget from the library.

DashHub checks each calendar every 15 minutes (you can change this). Anyone with one of these links can read that calendar, so keep them to yourself. If one leaks, make a new one in the calendar's settings. The links stay on the PC and never reach the screens. A banner shows 10 minutes before an event (set 0 to turn it off). `calendar.now`, `calendar.minutes_to_next` and `calendar.today_count` can drive buttons and automations.

## Reminders

Local reminders and alarms. Nothing leaves the PC.

Add one from the Reminders widget (+, then a quick time), with an **Add a reminder** button or automation step (in N minutes, or at a time such as 18:30, repeating daily, on weekdays, weekly or monthly), or list daily ones as `08:30 Take my pills` under **Extensions → Reminders**. When a reminder is due, a banner stays on the screens until you tap it, which marks the reminder done. In the widget, tap a reminder to mark it done and hold it to snooze it. `reminders.due_count` counts the reminders waiting.

## Notes

Notes and checklists kept on the PC. Nothing leaves it.

Add a Notes widget and pick a list, or type a new name to start one. Tap + to add an item and tap an item to tick it, then the bin in the corner clears what's done. Set the widget to show the note instead, and a tap opens the free text to edit. The **Add an item**, **Tick or untick an item**, **Clear done items** and **Write the note** actions work from buttons and automations too. `notes.left` counts the items left on every list, and `notes.lists.shopping_list.left` on a list named Shopping list.

## Screen brightness

Add **Screen brightness** from **Computer** in the widget library. In the slider settings, choose one display or **All displays**. The same choice is available on the **Set brightness**, **Increase brightness**, and **Decrease brightness** actions. The last two change each selected display by 10 points.

- **Windows:** a laptop screen works as is. For an external monitor, open the monitor's own menu with the buttons on the monitor and turn on **DDC/CI** if it has that option. It's what lets the PC change the monitor's brightness.
- **Linux:** install `brightnessctl` (for a laptop screen) and `ddcutil` (for external monitors) from your software center or package manager. For external monitors, some distributions also need your account in the `i2c` group: run `sudo usermod -aG i2c $USER`, then sign out and back in.
- **macOS:** the built-in screen and Apple displays work as is. On a Mac with Apple silicon, external monitors work over **DDC/CI** too, so turn it on in the monitor's own menu if it has that option. On an Intel Mac, install the `brightness` tool with `brew install brightness` for external monitors.

When DashHub can't adjust a display, the display list says why.

## GitHub

Shows your open pull requests with their checks and reviews, the reviews asked of you, the issues assigned to you, the CI of your repositories, your unread notifications and your contributions. Buttons can also re-run a failed CI, start a workflow and mark notifications as read. DashHub changes nothing on GitHub until you press one of those buttons.

1. Turn on **GitHub** in **Editor → Extensions**.
2. Sign in one of three ways:
    - **With GitHub CLI** (simplest, everything works): install it from https://cli.github.com, open a terminal, type `gh auth login` and answer its questions. Leave the token field empty in DashHub: it uses that sign-in.
    - **With a classic token** (everything works): open https://github.com/settings/tokens/new, name it DashHub, tick **repo**, pick an expiry and click **Generate token**. Copy it and paste it in the **Personal access token** field.
    - **With a fine-grained token** (only the repositories you pick, no notifications): open https://github.com/settings/personal-access-tokens and click **Generate new token**. Name it DashHub and pick the repositories. Under **Permissions**, set **Metadata**, **Contents**, **Pull requests**, **Issues** and **Commit statuses** to **Read-only**, and **Actions** to **Read and write** if you want the re-run and workflow buttons. Click **Generate token**, copy it and paste it in DashHub. This kind of token can't see notifications, so that list and its count stay empty.
3. Add the widgets you want:
    - **GitHub pull requests**: yours, the ones waiting for your review and the issues assigned to you. At one button it shows the counts and opens the full list.
    - **GitHub CI**: the state of the main branch of the repositories you pushed to last, or of the ones you pick. A red one gets a button that re-runs its failed jobs.
    - **GitHub notifications**: your unread threads. Mark one or all of them as read from the widget.
    - **GitHub contributions**: your year as a grid, with today, the week and your streak.
    - **GitHub repository**: pick a repository, then Actions and CI, commits, pull requests, issues or releases. A failed run gets a re-run button.
    - **GitHub stars**: pick a public repository.
4. For keys, pick these actions: **Open a GitHub page on the PC** (notifications, pull requests, reviews, issues or a repository), **Re-run failed CI** (a repository and a branch, the main one if you leave it empty), **Run a GitHub workflow** (a repository and one of its workflows) and **Mark all GitHub notifications as read**. A workflow can only be started this way when its file lists `workflow_dispatch` under `on:`.

A tap on a row opens it in the PC's browser. DashHub checks GitHub every 3 minutes (you can change this under Advanced) and star counts every 20 minutes. The token stays on this PC. For GitHub Enterprise, enter your server's address under Advanced, like `https://your-server/api/v3`. Banners for failing checks or a new review request can be turned off. Screens that can only view get no links.

## GitLab

Shows the pipelines of your projects with the stage and the job that failed, the merge requests waiting for your review, your own ones, your to-dos and the issues assigned to you. It works with GitLab.com and with your own GitLab server.

1. Create a token. Open https://gitlab.com/-/user_settings/personal_access_tokens?name=DashHub&scopes=read_api. The name and the **read_api** box are already filled in. With your own server, replace `gitlab.com` with its address.
    - If GitLab asks which kind of token you want, pick **Legacy token**.
    - **read_api** is enough to see everything, and DashHub can't change anything with it.
    - Tick **api** instead if you want the buttons that retry, cancel or run a pipeline and mark to-dos as done.
2. Click **Generate token** and copy it. GitLab shows it only once.
3. In **Editor → Extensions → GitLab**, turn it on and paste the token. For your own server, also enter its address, like `https://gitlab.example.com`.
4. Add a widget:
    - **GitLab pipelines** shows the latest pipeline on the main branch of each project: a dot for each stage, and the job to look at when one fails. Pick up to 12 projects, or leave the list empty to follow your 8 most recently active ones. **My pipelines** shows the ones you started instead, on any branch.
    - **Merge requests** lists the ones you still have to review, then yours, with what holds each one back: a conflict, open threads, a missing approval.
    - **To-dos** is your GitLab to-do list. A check mark removes a line.
    - **Assigned issues** lists yours, with their due date.
5. For keys, pick these actions: **Open a GitLab page on the PC**, **Run a GitLab pipeline** (a project, a branch and variables if it needs some), **Retry a failed GitLab pipeline**, **Cancel a GitLab pipeline** and **Mark all GitLab to-dos as done**.

Tap a line to open it in the PC's browser. On the smallest tile, each widget shows one number or one state, and a tap opens the list. A narrow tile leaves out the retry, cancel and check buttons.

A banner tells you when a pipeline fails on the main branch of a project, when the pipeline of one of your merge requests fails, and when someone asks you for a review. You can turn banners off in the settings.

DashHub checks GitLab every 2 minutes, every 30 seconds while a pipeline runs, and every 5 minutes when only the banners need it. A project whose main branch has no pipeline is checked every 10 minutes.

**In your automations.** `gitlab.red` is the number of projects whose pipeline failed, `gitlab.running` the number of pipelines running, `gitlab.to_review` the reviews you owe, `gitlab.todos` your to-dos and `gitlab.failing` your merge requests with a failed pipeline.

**If something is missing**

- GitLab tokens expire, after a year at most by default. The extension warns you two weeks before.
- "The certificate of this server isn't trusted": if it's your own server, turn on **Accept a self-signed certificate** under Advanced.
- An address in plain `http` only works on your own network.
- GitLab 17.6 or newer is best. Before that, reviews you have already done stay in the list. Before GitLab 16, the extension may not work.

The token stays in DashHub and only goes to your GitLab.

## Forgejo and Gitea

Shows the CI of your repositories with the job that failed, the pull requests waiting for your review, your own ones, your notifications and the issues assigned to you. It works with your own Forgejo or Gitea server and with Codeberg.

1. On your server, click your picture, then **Settings → Applications**. On Forgejo 17, also click **New access token**.
2. Type a name, like DashHub. If the page asks which repositories the token can reach, pick **All**.
3. Under the permissions, set **issue**, **notification**, **repository** and **user** to **Read**. If you want the buttons that re-run or cancel CI, start a workflow and mark notifications as read, set **repository** and **notification** to **Read and write**.
4. Click **Generate token** and copy it. Your server shows it only once.
5. In **Editor → Extensions → Forgejo / Gitea**, turn it on, enter the address of your server, like `https://git.example.com`, and paste the token.
6. Add a widget:
    - **Repository CI** shows the last commit on the main branch of each repository: a dot for each check, and the job to look at when one fails. Pick up to 12 repositories, or leave the list empty to follow your 8 most recently active ones. Woodpecker, Drone and any other CI that reports to your server show up too.
    - **Pull requests** lists the ones you still have to review, then yours, with their CI and whether they can be merged.
    - **Notifications** lists what you haven't read. A check mark removes a line.
    - **Assigned issues** lists yours, the ones with a due date first.
7. For keys, pick these actions: **Open a Forgejo / Gitea page on the PC**, **Re-run failed CI**, **Cancel a running CI**, **Run a Forgejo / Gitea workflow** and **Mark all Forgejo / Gitea notifications as read**. A workflow can only be started this way when its file lists `workflow_dispatch` under `on:`.

Tap a line to open it in the PC's browser. On the smallest tile, each widget shows one number or one state, and a tap opens the list.

A banner tells you when CI fails on the main branch of a repository or on one of your pull requests, and when someone asks you for a review. You can turn banners off in the settings.

DashHub checks your server every 2 minutes, every 30 seconds for the repositories whose CI is running, and every 5 minutes when only the banners need it. A repository without CI is checked every 10 minutes.

**In your automations.** `forgejo.red` is the number of repositories whose CI failed, `forgejo.running` the number where it's running, `forgejo.to_review` the reviews you owe, `forgejo.unread` your unread notifications and `forgejo.failing` your pull requests with a failed CI.

**If something is missing**

- The re-run button needs Forgejo 17 or Gitea 1.26, and the cancel button Forgejo 16 or Gitea 28. Both only work on runs of Actions. With Woodpecker or Drone, tap the line to open the page of the commit.
- A mirror is left out of the automatic list. Pick it in the widget if you want it.
- "The certificate of this server isn't trusted": if it's your own server, turn on **Accept a self-signed certificate** under Advanced.
- An address in plain `http` only works on your own network.

The token stays in DashHub and only goes to your server.

## Slack

Shows your unread Slack mentions and direct messages, through a small Slack app you create in your own workspace. It only reads, it's free and it takes about three minutes.

1. Open https://api.slack.com/apps and click **Create New App**, then **From a manifest**. Pick your workspace and choose **JSON**.
2. In DashHub, under **Editor → Extensions → Slack**, copy the text shown under **User OAuth Token** and paste it in Slack. This text tells Slack which permissions the app needs, all read-only, so you don't have to tick them one by one. Click **Next**, then **Create**.
3. Click **Install to Workspace**, then **Allow**. Some workspaces need an admin to approve the app first.
4. Copy the **User OAuth Token**, the one that starts with `xoxp-` (not the bot token that starts with `xoxb-`), and paste it in DashHub. Save.
5. Add the **Slack mentions** widget. Tapping a message opens it on the PC.

DashHub checks Slack every minute. The token stays on this PC. Screens that can only view see who wrote and where, never the text or links, and banners never show message text. The token can read every message you can see, so delete the app in Slack when you stop using it.

## Trello

Shows your Trello cards by due date (overdue, today, this week, later). It only reads.

1. Open https://trello.com/power-ups/admin and click **New**. Give it any name, pick your workspace, fill in the contact fields it asks for, leave **Iframe connector URL** empty and click **Create**. Trello only hands out keys this way, even if you never use it as a Power-Up.
2. Open **API key** and click **Generate a new API key**. Copy the **API key** (not the secret) into DashHub, under **Editor → Extensions → Trello**, and save.
3. The Trello card now shows a link. Open it, click **Allow**, and paste the code Trello shows in the **Token** field. Save.
4. If you like, pick boards, "only cards assigned to me" and how many days ahead. Then add the **Trello cards** widget. Tapping a card opens it on the PC.

DashHub checks your boards every 5 minutes. The key and the token stay on this PC. Screens that can only view get no card links.

## Todoist

Your Todoist tasks on your screens. Tick them off with a tap, add new ones in plain words, and see what comes next.

1. Open Todoist in a browser or on your computer. Click your picture, then **Settings → Integrations → Developer**, and click **Copy API token**. The phone app doesn't show the token.
2. In DashHub, under **Editor → Extensions → Todoist**, turn it on, paste the token and save.
3. Add the **Todoist tasks** widget to a page. Choose what it shows: today and overdue, the next 7 days, one project, or a filter. The projects and the filters you saved in Todoist are in the lists. You can also type a filter yourself, like `p1 & today`.
4. For one big key, add **Next Todoist task**. For a number, add the value tiles: today, overdue, done today.

What you can do:

- **Tap a task** to tick it. You have 5 seconds to tap it again and undo. Todoist only hears about it after that, so an undo never breaks a repeating task. A repeating task moves on to its next date.
- **Hold a task** to move it to today, tomorrow or next week, or to open it on the PC. Its time and its repeat stay the same.
- **Tap +** and write as you would in Todoist: `Call the dentist tomorrow at 10`, `Water the plants every Monday #Home`. Use the language of your Todoist account. The buttons set the day and the priority without typing.
- **Add a task** is also an action for a button, handy for something you write down often.

The circles use the Todoist colors: red for priority 1, orange for 2, blue for 3. When a task with a time is due, a banner shows up, as long as a Todoist widget is on one of your pages. Tap the banner to tick the task.

DashHub asks Todoist once a minute for what changed, and only while a screen uses it. A list shows 50 tasks at most. In today and the next 7 days, tasks given to someone else in a shared project are left out. The token stays on this PC, but it opens your whole Todoist account, so don't share it. **Issue a new API token** in Todoist cancels the old one, and also signs you out of Todoist everywhere. This extension is not created by, affiliated with, or supported by Todoist.

## Jira

Shows your open Jira issues, a saved filter or your team's sprint, and lets you change an issue's status from the screen. Works with Jira Cloud and with a company server (Data Center 8.14 or later).

For Jira Cloud (your address ends in `atlassian.net`):

1. Open https://id.atlassian.com/manage-profile/security/api-tokens and click **Create API token**. Give it a name and an end date (a year at most), then copy it.
2. In **Editor → Extensions → Jira**, enter your Jira address (`mycompany.atlassian.net`), the email you sign in with, and the token. Save.
3. Add the **Jira issues** or **Jira sprint or board** widget.

For a company server:

1. In Jira, click your picture, open **Profile**, then **Personal access tokens**, and click **Create token**.
2. In **Editor → Extensions → Jira**, set **Where your Jira runs** to **A company server**, enter its address and the token. Save.
3. If DashHub says it doesn't know the server's certificate, turn on **Accept a self-signed certificate**, only if the server is your company's.

**Jira issues** shows one list: your open issues, what is due within 7 days, what you reported, watch or finished this week, or one of your saved filters. You can also type a JQL search. **Jira sprint or board** shows how much is done, the days left and the issues. The small upright mark on the bar is today: if it's ahead of the filled part, the sprint is running late. A Kanban board shows its issues without days.

Tap an issue to move it to another status, assign it to yourself or open it on the PC. Only the statuses Jira allows at that moment are listed. When Jira wants more details for a move, the button has an arrow and opens the issue on the PC.

You can also add a button that moves the issue you're working on (your first issue in progress) to a status you choose, and tiles for the number of open, late and in progress issues.

A banner shows up when an issue is assigned to you. In the settings, choose whether that works only while Jira is on one of your pages, always, or never. It needs a connected screen.

DashHub reads your issues every 2 minutes and a sprint every 5 minutes, and nothing while no page uses Jira. A list shows its first 40 issues and counts up to 100, a sprint counts up to 1,000. When a board has several sprints running, the first one is shown. The token stays on this PC and is only sent to your Jira, or to Atlassian's own address if you made a token with scopes. Screens that can only view see the titles but can't change anything.

## Linear

Shows your Linear issues, your team's cycle and your inbox, and lets you change a status or a priority from the screen.

1. In Linear, open https://linear.app/settings/account/security and create a personal API key with read and write access. With read access only, you can look but not change anything.
2. Paste it in **Editor → Extensions → Linear** and save.
3. Add the **Linear issues**, **Linear cycle** or **Linear inbox** widget.

**Linear issues** shows your open issues, what is due within 7 days, what you created, follow or finished this week, a team or one of your saved views. **Linear cycle** shows how much is done, the days left and the issues. The small upright mark on the bar is today: if it's ahead of the filled part, the cycle is running late. If you don't pick a team, it shows your first team with a cycle running. **Linear inbox** shows your notifications, with a tap to open one on the PC and a check to mark it as read.

Tap an issue to change its status or its priority, assign it to yourself or open it on the PC. You can also add a button that moves the issue you're working on (your first issue in progress) to a status you choose, and tiles for the number of open, late and unread items.

A banner shows up when someone assigns you an issue or mentions you. It follows your Linear inbox, so a notification you turned off in Linear gives no banner. In the settings, choose whether that works only while Linear is on one of your pages, always, or never. It needs a connected screen.

DashHub reads everything in one request every 2 minutes, and nothing while no page uses Linear. Lists show their first 40 issues. A list of yours counts up to 100, a team or view up to 50, a cycle up to 750. The key stays on this PC and is only sent to Linear. Screens that can only view see the titles but can't change anything.

## Websites

Shows whether your websites answer, how fast, and warns you when one goes down.

1. Turn on **Websites** in **Editor → Extensions**.
2. In **Sites to watch**, add one site per line: `https://example.com`, `Shop | shop.example.com`, or `Shop | shop.example.com | Add to cart` to also check that a word appears on the page.
3. Add the **Website status** widget (or **Websites up** for one button, or **Website alert**, which only appears while a site is down).

DashHub opens each site from your PC, like a browser would, and checks its security certificate twice a day so it can warn you before it expires. A site counts as down after two failed checks in a row. Only the site's name shows on the screens.

## RSS feeds

The latest headlines from RSS and Atom feeds, newest first.

Under **Extensions → RSS feeds**, add one feed per row, with a name if you want one and the feed's link. Add the **Headlines** widget, for every feed or one of them, and tap a headline to open the article in the PC's browser. The PC downloads each feed every 15 minutes (you can change this), and asks the site whether anything changed so an unchanged feed isn't downloaded again. A feed that fails waits twice as long before each new try, up to 6 hours. `rss.count` counts the headlines and `rss.errors` the feeds that can't be read.

## Game servers

Shows how many people play on your Minecraft Java and Steam game servers.

1. Open **Game** in **Editor → Extensions** and turn on **Game servers**.
2. In **Servers to watch**, add one server per line: `mc.example.com`, `Survival | play.example.com:25566`, or `Retakes | 203.0.113.5:27015 | source` for a Steam server (Counter-Strike, Team Fortress, Garry's Mod, Rust, Valheim and other games that answer Steam's server queries). For a Steam server, give the query port, which some games keep apart from the game port.
3. Add the **Game server status** widget, or **Players online** for one button. Tap the widget for each server's details, hold it to check again.
   DashHub asks each server every 30 seconds from your PC, the same way the game's server list does. Give the port when it isn't 25565 for Minecraft or 27015 for Steam: DashHub doesn't follow the SRV records some Minecraft addresses rely on.

## Game state

Shows what happens in your match while you play Counter-Strike 2, Dota 2 or League of Legends on this PC.

1. Open **Game** in **Editor → Extensions** and turn on **Game state**.
2. Add the **Game state** widget and tap it on the PC. For Counter-Strike 2 and Dota 2, tap **Set up**: DashHub writes a small file named `gamestate_integration_dashhub.cfg` in the game's `cfg` folder, which it finds through your Steam libraries. It never replaces a file it didn't write. If the game isn't found, the same screen shows the file's text to save there yourself.
3. For Dota 2, add `-gamestateintegration` to its launch options in Steam. Restart the game.
   League of Legends needs no setup: during a match, DashHub reads the game's own data at `127.0.0.1:2999`. Nothing leaves the PC for any of the three games.
   The values are in the `gamestate` state, for the **Value**, **Gauge** and **Stat** widgets and for automations: `game`, `live`, `health`, `health_percent`, `armor`, `money` (CS2), `gold` (Dota 2, League), `kills`, `deaths`, `assists`, `kda`, `level`, `alive`, `respawn`, `map`, `phase`, and per game `round_phase`, `bomb`, `weapon`, `ammo` (CS2), `mana`, `last_hits`, `gpm`, `clock` (Dota 2, League). The library also has a health gauge and keys for K/D/A, money and gold.

## Sim racing

Turns a phone or tablet into a racing dash: gear, revs, shift lights, the gap to your best lap, tyres, fuel, flags, a track map and the cars around you. DashHub finds the running game by itself.

1. Turn on **Sim racing** in **Editor → Extensions**.
2. Under **Games on this PC**, press the button next to your game. DashHub finds Assetto Corsa, Competizione, F1 23 to F1 25, DiRT Rally 2.0 and BeamNG.drive by itself and sets them up. For the other games, follow the list below, or tap an empty dash to read the same steps on the screen.
3. Add the **Racing dash** widget. For a phone on a wheel stand, give it a page of its own and make it fill the page. It works upright and on its side.
4. No game at hand? Set **Demo drive** to a GT race, a formula race or a rally stage, and place your widgets while it runs. A real game takes over as soon as it starts.

### Games and their setup

| Game                                         | What to do                                                                                                                                                                                                                                                        |
| -------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Assetto Corsa                                | Nothing for your own car. To see the other cars, press **Install** under **Games on this PC**, then restart the game.                                                                                                                                             |
| Assetto Corsa EVO, Assetto Corsa Rally       | Nothing to set.                                                                                                                                                                                                                                                   |
| Assetto Corsa Competizione                   | Nothing for your own car. To see the other cars, open `Documents\Assetto Corsa Competizione\Config\broadcasting.json`, set `updListenerPort` to `9000` (the name is spelled that way), keep the connection password of the file as it is, and restart ACC.        |
| iRacing                                      | Nothing to set.                                                                                                                                                                                                                                                   |
| Le Mans Ultimate                             | In **Settings → Gameplay**, turn **Enable Plugins** on.                                                                                                                                                                                                           |
| RaceRoom                                     | Nothing to set.                                                                                                                                                                                                                                                   |
| Automobilista 2, Project CARS 2              | In **Options → System**, set **Shared Memory** to **Project CARS 2**.                                                                                                                                                                                             |
| F1 23, F1 24, F1 25 and its 2026 season pack | In **Game Options → Settings → Telemetry Settings**, turn **UDP Telemetry** on and **UDP Broadcast Mode** off. Enter `127.0.0.1` as the **UDP IP Address** and `20777` as the **UDP Port**, set **UDP Send Rate** to 60 Hz and **UDP Format** to the newest year. |
| Forza Motorsport                             | In **Settings → Gameplay & HUD**, under **UDP Race Telemetry**, turn **Data Out** on, enter `127.0.0.1` and `20777`, and set **Data Out Packet Format** to **Dash**.                                                                                              |
| Forza Horizon                                | In **Settings → HUD and Gameplay**, at the bottom, turn **Data Out** on, then enter `127.0.0.1` and `20777`.                                                                                                                                                      |
| DiRT Rally 2.0                               | Close the game, open `Documents\My Games\DiRT Rally 2.0\hardwaresettings\hardware_settings_config.xml`, and make the `udp` line read `enabled="true" extradata="3" ip="127.0.0.1" port="20777"`.                                                                  |
| BeamNG.drive                                 | In **Options → Protocols**, turn on the **OutGauge UDP protocol**, then enter `127.0.0.1` and `20777`.                                                                                                                                                            |

F1, Forza, DiRT Rally 2.0 and BeamNG.drive send their data to an address, so they can run on another machine. The other games only share it inside the Windows PC they run on, so DashHub has to run there too.

**The game runs on a console or another PC?** Set **The game runs on** to **A console or another PC**, and enter this PC's address in the game instead of `127.0.0.1`. The setup screen of the widget shows it. Your firewall may ask you to let DashHub receive data.

**You also use SimHub?** The games that need no address can feed both programs at once. The others (F1, Forza, DiRT Rally 2.0 and BeamNG.drive) send to one port, which only one program can listen on. For F1, DiRT Rally 2.0 and BeamNG.drive, press **Share** under **Games on this PC**: the game then sends to DashHub, which passes everything on to the port SimHub listens on, even with no screen on. If both used the same port, DashHub moves to another one by itself, and a game you set by hand must then send to that new port. Keep DashHub running while you play, and decline if SimHub offers to change the game's settings. **Stop sharing** sends the game back to SimHub.

For Forza, or if you prefer SimHub to receive the data first, add DashHub's **Telemetry port** as a target in [SimHub's UDP forwarding](https://github.com/SHWotever/SimHub/wiki/Sharing-UDP-data-with-other-applications). The two programs need different ports. You can also let DashHub listen and enter SimHub's port in **Also send it to port**.

### What DashHub changes in your games

DashHub writes nothing in a game until you press its button, and it asks you to close a game that rewrites its settings when it closes.

- **Assetto Corsa:** the game only shares your own car. DashHub adds a small Lua app in `apps\lua\DashHub` that shares the position, name and lap times of every car with DashHub on this PC. It needs [Custom Shaders Patch](https://acstuff.club/patch/). DashHub looks for the game in your Steam libraries, and the folder button lets you choose it yourself. **Remove** deletes the app.
- **Competizione, F1, DiRT Rally 2.0 and BeamNG.drive:** DashHub changes the few values listed above in the game's settings file. The file as it was stays next to it, with `.dashhub-backup` at the end of its name. If the game already sends its data to another program on this PC, DashHub offers to share it. If it sends to another device, DashHub says so before you replace it.

Forza, Le Mans Ultimate and Automobilista 2 are set up in their own menus.

### What each game shares

DashHub leaves out what a game doesn't send, and it clears the live values when you pause or watch a replay. Your lap times and your fuel use stay if you're back within half an hour.

| Game                            | Car                                | Track                                                | Other cars                  | Tyres                                                                     |
| ------------------------------- | ---------------------------------- | ---------------------------------------------------- | --------------------------- | ------------------------------------------------------------------------- |
| Assetto Corsa                   | name, class                        | name, map from the game's files                      | yes, with the DashHub app   | temperatures in three places, pressures, wear                             |
| Assetto Corsa Competizione      | name, class                        | name                                                 | yes, with the setting above | temperature, pressures, brakes                                            |
| Assetto Corsa EVO               | name                               | name, layout                                         | positions on track only     | temperatures in three places, pressures, brakes                           |
| Assetto Corsa Rally             | name                               | name                                                 | no                          | temperature, pressures, brakes                                            |
| iRacing                         | name, class                        | name, layout                                         | yes                         | only as they were at your last stop                                       |
| Le Mans Ultimate                | name, class                        | name                                                 | yes                         | temperatures in three places, pressures, wear, brakes                     |
| RaceRoom                        | a number                           | name, layout                                         | yes                         | temperatures in three places, pressures, wear, brakes                     |
| Automobilista 2, Project CARS 2 | name, class                        | name, layout                                         | yes                         | temperature, pressures, wear, brakes, and three places in Automobilista 2 |
| F1 23 to F1 25                  | team                               | name                                                 | yes                         | core and surface temperatures, pressures, wear, brakes                    |
| Forza                           | a number, and the class in Horizon | a number in Motorsport                               | no                          | temperature, and wear in Motorsport                                       |
| DiRT Rally 2.0                  | a mark made of its revs and gears  | a mark made of the length and the start of the stage | no                          | brakes                                                                    |
| BeamNG.drive                    | no                                 | no                                                   | no                          | no                                                                        |

### Widgets

- **Racing dash:** four designs. **Digital** and **Race car** have up to nine values to pick, **Analog** has a rev counter and a speedometer, and **Rev arc** fits a small tile. The rev counter takes its range from the car, the speedometer starts at 320 km/h or 200 mph and grows for a faster car, and the shift lights follow its own shift point when the game gives it. A change to the traction control, the ABS, the engine map or the brake bias shows large for a moment.
- **Track map:** the **Full track**, a close view that can **Follow my car**, a **Ring**, a **Line** and a bare **Outline**. Colour the track by sector times, by your speed or by the time you win and lose. A rally stage shows as your way to the finish.
- **Opponents:** the cars around you on track with their gap in seconds, or the race order.
- **Radar:** the cars beside you.
- **Flags and pit limiter:** fills its tile with the colour of the flag.
- **Tyres**, **Fuel and battery**, **Timing and sectors**, **Lap times** and **Stints**.

**Track map:** in Assetto Corsa, the drawing comes from the game's own files. Everywhere else, DashHub draws the track during your first clean lap, then keeps it on this PC for next time. A lap that the game invalidates, or with a trip to the pits or a jump, doesn't count. Forza Horizon doesn't say which track you're on, so its map isn't kept for next time. BeamNG.drive has no map.

**Fuel:** the use per lap is the average of your last five full laps. Out laps, in laps, laps that don't count and laps behind the safety car are left out. **Laps of fuel to keep** is added to the fuel to put in. In a timed race, the number of laps left is worked out from your own pace, so it can be one lap off. If you are a lap down, your race ends sooner than DashHub thinks and the fuel to add is too high by that lap. F1 cars can't refuel, so nothing to add shows there. In a car with virtual energy, the laps left follow whichever runs out first.

**Gap to your best lap:** the usual one compares you with your best valid lap since you got on track, at the same place on the track. It appears after your first full lap. On a rally stage, it compares you with your best run on that stage with the same car, as long as you keep playing. When the game has a delta of its own, you can pick it too, as **Game's delta**.

**Sectors:** green is your own best and yellow is slower. Purple is the best of your class, so it only shows in games that share the times of the others, or when you drive alone.

### Smoothness

**Updates** sets how often the needles, the speed and the rev lights move: 10, 20, 30 or 60 times a second. 20 is the default and moves smoothly, because the screen fills in between two updates. 60 is quicker to react and uses more battery. Tyres, fuel and times keep their own slower pace, and a screen only receives what its page shows.

DashHub listens to the game only while a screen shows one of these widgets, or while an automation or another part of your setup uses its values. If you filled in **Also send it to port**, it keeps listening so the other program gets everything. Nothing leaves this PC, except to your own screens.

### Pages that follow the car or the track

Every value below works in the **Value**, **Gauge** and **Stat** widgets as `{simracing.car}`, in the rules of a button and in automations. In **Automations and APIs**, use one as the condition that opens a page or a profile. For example:

- `simracing.on` is true: open your racing page when a race starts.
- `simracing.game` is `acc`: the page made for Competizione.
- `simracing.car_id` is `ferrari_296_gt3`, or `simracing.car_class` is `GT3`: the page of that car or class.
- `simracing.track_id` is `spa`: the notes you keep for that track.
- `simracing.session` is `qualifying`: the big delta instead of the fuel.

To know the exact text for your car or track, put `{simracing.car_id}` and `{simracing.track_id}` in a **Value** tile and drive.

### Every value

A name is always there, and empty (`null` in HTML) when the game doesn't give it. Speeds, temperatures, pressures and volumes follow the units of the settings. A screen receives a group only when its page uses it.

| Group               | Names                                                                                                                                                                                                                                                                                                                                            |
| ------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `simracing`         | `on`, `status` (off, driving, paused, replay, watching), `demo`, `game` (ac, acc, ace, acr, iracing, lmu, raceroom, ams2, pc2, f1, forza, horizon, dr2, beamng), `title`                                                                                                                                                                         |
|                     | `car`, `car_id`, `car_class`, `track`, `track_id`, `layout`, `length` (metres), `session` (practice, qualifying, race, hotlap, time_attack, drift, drag, stage, cruise), `driver`                                                                                                                                                                |
|                     | `position`, `cars`, `class_position`, `class_cars`, `gap` and `gap_behind` (seconds)                                                                                                                                                                                                                                                             |
|                     | `lap`, `laps`, `laps_to_go`, `time_left`, `distance_left` (metres, in a stage), `last`, `best`, `valid`, `lap_kind` (out, in), `sectors` (how many), `driver_time_left`                                                                                                                                                                          |
|                     | `flag` (yellow, blue, white, green, red, black, orange, checkered, penalty, sc, vsc, formation, slippery), `yellow_sectors`, `pit` (limiter, lane), `pits`, `pits_to_do`, `incidents`, `warnings`, `penalties`, `beside` (left, right, both, two_left, two_right), `aid` (drs, overtake), `aid_on`                                               |
|                     | `unit`, `temp`, `pressure`, `volume` (the units of the settings), `problem`                                                                                                                                                                                                                                                                      |
| `simracing_live`    | `gear`, `speed`, `rpm`, `lights` (0 to 15), `shift`, `time`, `delta` (to your best lap), `delta_last` (to the lap before), `delta_game`, `predicted`, `spot` (0 to 1 along the lap), `throttle`, `brake`, `clutch`, `steer` (-100 to 100), `boost`                                                                                               |
| `simracing_motion`  | `g_lateral`, `g_longitudinal`, `g_vertical`, `x`, `y` (metres, as on the map), `heading` (degrees). The side a positive `g_lateral` points to depends on the game.                                                                                                                                                                               |
| `simracing_car`     | `max_rpm`, `shift_rpm`, `max_boost`, `tc`, `tc_cut`, `tc_on`, `abs`, `abs_on`, `map`, `bias` (front, in %), `water`, `oil`, `oil_pressure`, `damage` (%), `lights`, `wiper`, `tyre_set`, `power`, `torque`                                                                                                                                       |
| `simracing_tyres`   | `compound`, `age`, `stop` (true when they date from your last stop), `cold`, `hot`, `low`, `high`, then `fl`, `fr`, `rl` and `rr`, and the same four in `wheels`. Each has `temp`, `inner`, `middle`, `outer`, `surface`, `pressure`, `wear` (%), `brake` and `heat` (1 is ideal, in Assetto Corsa EVO). Example: `simracing_tyres.fl.pressure`. |
| `simracing_fuel`    | `level`, `unit`, `percent`, `capacity`, `per_lap`, `last_lap`, `laps`, `margin` (laps to spare), `to_finish`, `add`, `battery` (%), `energy` (virtual energy, in %)                                                                                                                                                                              |
| `simracing_sectors` | `number`, `now` and `last` (lists of `time` and `mark`: best, own, slow, or empty on a lap that doesn't count), `best`, `ideal`                                                                                                                                                                                                                  |
| `simracing_weather` | `air`, `track`, `sky`, `rain`, `rain_10` and `rain_30` (in ten and thirty minutes), `rain_percent`, `wetness` (1 to 7, iRacing), `grip`, `grip_level`, `wind`                                                                                                                                                                                    |
| `simracing_cars`    | `me`, `classes` and `list`. Each car has `id`, `me`, `number`, `driver`, `short`, `car`, `class`, `color`, `position`, `class_position`, `lap`, `laps_ahead`, `to_leader` and `laps_down` (races only), `spot`, `gap`, `metres`, `pit`, `pace`, `last`, `best`, `compound`.                                                                      |
| `simracing_spots`   | `me`, `heading` and `cars`, ten times a second: one `[id, x, y, spot]` for each car                                                                                                                                                                                                                                                              |
| `simracing_track`   | `id`, `name`, `layout`, `length`, `closed`, `source` (file, learned), `learning` (%), `box` (`[x, y, width, height]`), `path` (an SVG path in metres), `points` (`[x, y, spot]`), `sectors`, `corners` (`[name, start, end]`)                                                                                                                    |
| `simracing_laps`    | the last 30 laps: `[number, seconds, 1 or 0 when it doesn't count, "out", "in" or null]`                                                                                                                                                                                                                                                         |
| `simracing_stints`  | one entry for each stint: `n`, `laps`, `time`, `best`, `average`                                                                                                                                                                                                                                                                                 |
| `simracing_raw`     | everything else the game holds, under the game's own fields. Put `{simracing_raw}` in a **Value** tile to look at it. It can change with the game, and it's only sent while something reads it.                                                                                                                                                  |

View-only screens don't see the names of the drivers.

### A custom HTML dash

Paste this in an **HTML** widget. It shows the gear, the speed, the delta and the track with every car on it, takes the colour of your car or class, and flashes blue at the shift point. `dashhub.on` runs again each time one of the values you name changes, up to 60 times a second, and nothing is drawn twice. Write each name in full and between quotes, since that's how DashHub knows which values to send.

```html
<style>
	#dash {
		display: grid;
		grid-template: 1fr auto / 1fr 1fr;
		gap: 3%;
		height: 100%;
		box-sizing: border-box;
		padding: 4%;
		border-top: 1.5vh solid var(--team, var(--accent));
		font-variant-numeric: tabular-nums;
	}
	#gear {
		font: 700 min(58vh, 30vw) / 1 system-ui;
		text-align: center;
	}
	#dash.shift #gear {
		color: #4a7dff;
	}
	#map {
		width: 100%;
		height: 100%;
		min-height: 0;
		overflow: visible;
	}
	#map path {
		fill: none;
		stroke: var(--text-2);
		stroke-width: 6;
		vector-effect: non-scaling-stroke;
	}
	#map circle {
		fill: var(--text);
	}
	#map .me {
		fill: var(--team, var(--accent));
	}
	#low {
		grid-column: 1 / -1;
		display: flex;
		justify-content: space-between;
		font: 600 min(9vh, 5vw) system-ui;
	}
</style>
<div id="dash">
	<div id="gear"></div>
	<svg id="map">
		<path />
		<g></g>
	</svg>
	<div id="low"><span id="speed"></span><span id="delta"></span><span id="where"></span></div>
</div>
<script>
	// One colour per car or per class. Read simracing.car_id on a Value tile to know yours.
	const TEAMS = { ferrari_296_gt3: "#e0202a", GT4: "#4a90ff" };
	const $ = (id) => document.getElementById(id);
	const road = document.querySelector("#map path"),
		cars = document.querySelector("#map g");
	let drawn, spots;

	dashhub.on((s) => {
		const dash = $("dash");
		dash.classList.toggle("shift", s["simracing_live.shift"] === true);
		$("gear").textContent = s["simracing_live.gear"] ?? "-";
		$("speed").textContent = `${s["simracing_live.speed"] ?? "-"} ${s["simracing.unit"] === "mph" ? "mph" : "km/h"}`;
		const delta = s["simracing_live.delta"];
		$("delta").textContent = delta == null ? "" : (delta > 0 ? "+" : "") + delta.toFixed(2);
		$("where").textContent = s["simracing.track"] ?? "";
		const team = TEAMS[s["simracing.car_id"]] ?? TEAMS[s["simracing.car_class"]];
		team ? dash.style.setProperty("--team", team) : dash.style.removeProperty("--team");

		// The drawing of the track changes with the track, so it is only set when it is a new one
		const path = s["simracing_track.path"],
			box = s["simracing_track.box"];
		if (path !== drawn) {
			drawn = path;
			road.setAttribute("d", path ?? "");
			if (box) $("map").setAttribute("viewBox", `${box[0] - 60} ${box[1] - 60} ${box[2] + 120} ${box[3] + 120}`);
		}
		// The cars move ten times a second: [id, x, y, share of the lap]
		const list = s["simracing_spots.cars"] ?? [],
			me = s["simracing_spots.me"],
			now = JSON.stringify(list);
		if (now === spots) return;
		spots = now;
		while (cars.children.length < list.length) cars.append(document.createElementNS("http://www.w3.org/2000/svg", "circle"));
		[...cars.children].forEach((dot, i) => {
			const [id, x, y] = list[i] ?? [];
			dot.style.display = x == null ? "none" : "";
			if (x == null) return;
			dot.setAttribute("cx", x);
			dot.setAttribute("cy", y);
			dot.setAttribute("r", id === me ? 32 : 20);
			dot.setAttribute("class", id === me ? "me" : "");
		});
	});
</script>
```

Set **Demo drive** to a GT race to try it without a game.

## Mail

Shows how many unread emails wait in up to three accounts. Counts only: DashHub never opens a message and never marks anything as read.

1. Turn on **Mail** in **Editor → Extensions**.
2. Pick your mail service (Gmail, Outlook/Hotmail, iCloud, Yahoo, Fastmail or Other) and enter your address.
3. Enter an **app password**, not your usual password. It's a separate password you make for one app, and these services refuse your usual one from other apps:
    - **Gmail:** turn on 2-Step Verification in your Google account, then make one at myaccount.google.com/apppasswords.
    - **iCloud:** account.apple.com, **Sign-In and Security**, **App-Specific Passwords**.
    - **Yahoo:** **Account security**, **Generate app password**.
    - **Fastmail:** **Settings**, **Privacy & Security**, **App passwords**.
    - **Outlook and Hotmail:** Microsoft has turned this off for most accounts and DashHub can't use Microsoft's own sign-in, so it may not work.
4. Add the **Unread mail** widget (or **Mail by account** for one count per account). To open your mailbox from a button, add the **Open a file, folder or website** action with your webmail address.

The password stays on this PC, and the connection to your mail service is encrypted. Screens only show the account's name and its counts, never your address. If the password is refused, DashHub stops trying until you save the settings again.

## Jellyfin

Shows what plays on a Jellyfin server, with play/pause/next for players that allow it, and posters of one user's Continue watching and Latest additions.

1. In Jellyfin, open **Dashboard → API Keys** and add a key named DashHub. Anyone with this key can control the server, so keep it like a password.
2. In **Editor → Extensions → Jellyfin**, turn it on, enter the address you open Jellyfin at (like `http://192.168.1.10:8096` or `https://jellyfin.example.com`) and the key, then save.
3. Pick the **User** whose lists to show (or type a name).
4. Add the **Playing on Jellyfin**, **Continue watching** or **Latest additions** widget.

DashHub only talks to your Jellyfin server, and the key stays on this PC. For a server outside your home, use an address that starts with `https`, so the key can't be read on the way. Screens never see the address or the key, and view-only screens don't see who watches or on which device.

## Plex

Shows what plays on your Plex Media Server, with its artwork, a progress bar and play/pause, next, previous and seek for the players that allow it.

1. Find your Plex token: in Plex Web, open any movie or song, pick **Get Info**, then **View XML**. The address of the page that opens ends with `X-Plex-Token=`, followed by the token.
2. In **Editor → Extensions → Plex**, turn it on, enter the server address (like `http://192.168.1.10:32400`) and the token, then save.
3. Add the **Plex player** widget. Leave its player empty to follow whatever plays, or pick one.

The buttons go through your server to the player, so they only work on players that turn on **Advertise as player** in their Plex settings and are on the same network as the server, like Plexamp or Plex for Android TV. Players that don't, such as Plex Web, still show what they play. The token stays on this PC and only goes to your server, and screens never see it.

## Kodi

Shows what plays on Kodi, with its artwork, and play/pause, next, previous and seek.

1. In Kodi, open **Settings → Services → Control**, turn on **Allow remote control via HTTP** and set a username and password.
2. In **Editor → Extensions → Kodi**, turn it on, enter the address with its port (like `http://192.168.1.20:8080`), the username and the password, then save.
3. Add the **Kodi player** widget.

DashHub needs Kodi 18 or later.

## Sonarr and Radarr

Follows your library of series (Sonarr) and films (Radarr): what comes out soon, what is on the way, what was just added and what is missing. You can connect both apps or only one.

1. In Sonarr, open **Settings → General** and copy the **API Key**. Anyone with this key can control the app, so keep it like a password.
2. In **Editor → Extensions → Sonarr and Radarr**, turn it on and pick the address in the list. The list shows the app if DashHub finds it on this PC or on the server you already entered for the other app. Otherwise, type the address you open in your browser, like `http://192.168.1.10:8989`, or `http://192.168.1.10/sonarr` if it has something after the port.
3. Paste the key and save. Do the same for Radarr, which usually answers on port 7878.
4. Add a widget:
    - **Coming up** shows the episodes of the next two weeks and the films of the next two months, as posters, a list or a week calendar. A check mark means it's already in your library.
    - **On the way** shows each download with its progress and time left. Stuck ones come first, with the reason. Tap the widget to check again, or to remove a stuck download and let the app look for another one.
    - **Recently added** shows the latest episodes and films in your library.
    - **Missing** counts what you follow and don't have yet. Tap it to search for one title or for everything.
    - **Library health** shows the warnings of both apps, and can refresh your library.

Turn on **Banner when something is added** to be told when an episode or a film reaches your library. Buttons and automations can also search for a missing title, search for everything missing or refresh the apps, and a value widget or an automation can use `arr.queue`, `arr.stuck`, `arr.missing`, `arr.warnings` or `arr.out_today`.

A few things to know:

- The app only looks at its downloads once a minute, so the progress moves in steps.
- DashHub reads the queue every 30 seconds and the other lists every 10 minutes, or as soon as something is added.
- Radarr counts films that aren't out yet as missing. They come last in the list, marked **Not out yet**.
- After you remove a stuck download, the app only searches for another one if **Redownload Failed** is on in its **Settings → Download Clients**.
- If your server uses a certificate you made yourself, turn on **Accept a self-signed certificate** in the advanced settings.

DashHub only talks to your own Sonarr and Radarr, and the keys stay on this PC. Posters go through DashHub, so screens never see the address or the keys. View-only screens don't see the reasons and warnings, which can name folders.

## Games and Steam

Lists the games installed on this PC and starts them in one tap: Steam's, the non-Steam games added to Steam, those of Epic Games, GOG, Xbox, Heroic, Lutris, the Riot Client, Battle.net, the EA app, Ubisoft Connect, Amazon Games, itch.io and Rockstar Games, and any program you add yourself. With a Steam key, it also shows which friends are online and what they play.

In **Editor → Extensions**, **Game** holds the library, and each launcher is an extension of its own: **Steam**, **Epic Games**, **GOG**, **Xbox**, **Heroic**, **Lutris**, **Riot Client**, **Battle.net**, **EA app**, **Ubisoft Connect**, **Amazon Games**, **itch.io** and **Rockstar Games**. While a launcher is on, its games are in the library. Turn it off to leave them out. GOG and the Riot Client are listed on Windows and macOS. Xbox (PC Game Pass and the Microsoft Store), Battle.net, the EA app, Ubisoft Connect, Amazon Games and Rockstar Games are on Windows only, and Lutris on Linux only. itch.io is read on every system. Epic Games is read on Windows and macOS, and also on Linux with Epic's rebuilt launcher. Heroic (its Epic, GOG and added games) is read on every system.

1. Turn on **Game** and the launchers you use. DashHub finds Steam by itself (if it doesn't, set **Steam folder** under Steam's advanced settings).
2. Add the **Game library** widget, or a ready-made button for a recently played game. The widget shows every game.
    - **Launcher** keeps the games of one launcher. Each launcher also has its own tab in the widget library, with a library that holds only its games.
    - **Show the games added to Steam**, in Steam's settings, covers the non-Steam games you added to Steam.
    - Both Epic launchers work, the classic one and the one Epic rebuilt in 2026. Covers come from the launcher's files when it keeps one: the art you set in Steam for a non-Steam game, the cover Epic's rebuilt launcher already downloaded, the logo of an Xbox game, Lutris's cover. The others show their name.
    - **Use my libraries** shows only the libraries you pick. **Manage libraries** opens a window where you make them: give each a name, pick the launchers whose games it holds, add programs (an app of this PC, a file you browse to, or a link that starts a game in its launcher, such as one from Battle.net or the EA app) with a cover you upload, and hide the games you don't want. One widget can hold Steam, Epic and a few programs, another only your programs.
3. The **Dock** widget, in **Essentials**, holds your programs and opens them. It shows those of the libraries you pick, or of every library, in the order you gave them. Set **Layout** to **Dock** for a single row of icons, like the bar at the bottom of a computer screen, and turn **Show names** off to keep only the icons.
4. To change how a game looks, click its pencil in **Manage libraries**, or **Edit games** in **Game**'s settings.
    - Give it another name, your own cover, wide picture, logo and icon, a description, tags, a star rating and a note. The arrow next to a field puts it back to automatic.
    - If DashHub took the game for another one, pick the right one under **Steam game**: search by name, paste a Steam store link, or say it isn't on Steam.
    - Your rating and your note show on the game's page, on every screen that can see your games.
    - For games no store sells, you can add a free **SteamGridDB** key in **Game**'s settings to get covers from there.
5. For friends:
    1. Open steamcommunity.com/dev/apikey, type `localhost` as the domain name, agree to the terms and click **Register**. Copy the key into DashHub.
    2. Enter your Steam profile link (or your custom name) in Steam's settings in DashHub.
    3. In Steam, set your friends list to **Public** in your profile's privacy settings.
    4. Add the **Steam friends** widget.

Your library is read from this PC, and nothing about it is sent. Only the editor on this PC can see a program's path or change a library. With a key, DashHub asks Steam about once a minute, while a Steam widget is on screen, for your friends and what they play. Covers and game pages missing on this PC come from Steam's, GOG's or Microsoft's store only if **Get missing covers and game details online** is on in **Game**'s settings: then a game from Epic, GOG, Xbox, Heroic, Lutris or one you added gets a page like Steam's, with its cover, description and screenshots, matched by name on Steam's store when no other store knows it. What they send is kept on this PC, so the pages still show offline. Epic's descriptions come from the catalog Epic's launcher or Heroic keeps on this PC. If you rename a game, the new name is the one searched, and SteamGridDB is asked only with your key.

## 3D printers (Klipper, OctoPrint, Bambu Lab)

Shows up to three printers: state, progress, time left and finish time, layer, file name, nozzle and bed temperatures. On Klipper and OctoPrint, it can also pause, resume or cancel a print.

1. Turn on **3D printers** in **Editor → Extensions**.
2. For **Printer 1**, pick the type and enter a name and the printer's IP address (your printer's screen or your router's device list shows it). Printers 2 and 3 are under **Advanced options**.
    - **Klipper:** the address of the printer or of the small computer running Klipper. You only need a key if Moonraker asks for one.
    - **OctoPrint:** in OctoPrint, open **Settings → Application Keys**, create a key and paste it in DashHub. On OctoPi the address alone works. On another setup, add `:5000` after it, like `192.168.1.35:5000`.
    - **Bambu Lab:** enter the printer's serial number and its **LAN access code**, both shown in the printer's network settings.
3. Add the **3D printers** widget (or **One 3D printer**) to a page.

To pause, resume or cancel a print, tap the widget, then tap the button twice. **Pause the print**, **Resume the print** and **Cancel the print** are also in the library as buttons, and they ask you to confirm. With several printers, pick which one in the button's settings. On a Stream Deck, the widget has a key for each command, and with several printers (or a single key) you press the printer itself to pause or resume it. Each one asks for a second press. The OctoPrint key must belong to a user who is allowed to print. Klipper runs your own `PAUSE`, `RESUME` and `CANCEL_PRINT` macros.

Bambu Lab printers stay read only. They accept commands from other apps only in developer mode, which disconnects the printer from Bambu's cloud.

DashHub only talks to your printers on your home network, and nothing goes to the internet. Keys and access codes stay on this PC, and screens only get the printer's name and job. Bambu Lab printers can't prove who they are, so DashHub only connects to one at an address on your home network.

A banner shows when a print finishes or fails (switch **Tell me when a print ends** off to stop it). For buttons and automations: `printers.printing`, `printers.any_printing`, `printers.list.0.state`, `printers.list.0.progress`…

## Docker

Lists your Docker containers with their state, health, CPU and memory, shows their logs, restarts, stops or starts them, and tells you when an image has an update.

1. Turn on **Docker** in **Editor → Extensions**.
2. Leave **Docker host** empty for Docker on the machine that runs DashHub: Docker Desktop on Windows and macOS, or Docker Engine on Linux. On Linux, DashHub's user must be allowed to open `/var/run/docker.sock`, usually by joining the `docker` group. That group is as powerful as root, so prefer a socket proxy (below) on a shared machine.
3. Add the **Docker containers** widget. Tap it to see every container, with **Restart**, **Stop** and **Start**. Restart and Stop ask for a second tap.

**Logs** shows the last 200 lines of a container and adds the new ones while it is open. Logs can hold private details, so view-only screens can't read them. A container whose logging driver sends its logs elsewhere may have none to show.

Twice a day, Docker asks the registry of each image if its tag now points to another image. Containers with an update are marked in the widget, and **Check for updates** asks again right away. DashHub never installs an update: pull the image and recreate the container the way you made it, for example with `docker compose pull` then `docker compose up -d`. Images that need a sign-in, that you built yourself or that are pinned to a digest can't be checked. To stop asking the registries, turn off **Look for image updates**. For buttons and automations: `docker.updates`, `docker.unhealthy`, `docker.stopped`…

For Docker on another machine, enter its address, like `tcp://192.168.1.10:2375`. Docker on a TCP port has no password: anyone who can reach that port controls the machine, so only use it on your home network, ideally through a socket proxy. TLS client certificates aren't supported.

Restarting, stopping and starting are marked as sensitive: on a page you import, these buttons stay off until you approve them.

### DashHub Server in Docker

The server's container sees the host's Docker only if you give it the socket. Add to the `dashhub` service in your compose file:

```yaml
volumes:
    - dashhub-data:/data
    - /var/run/docker.sock:/var/run/docker.sock:ro
group_add:
    - "999" # the docker group's id on the host: getent group docker | cut -d: -f3
```

The container runs as user 1000, which is why it needs the docker group. `:ro` keeps the socket file from being replaced, but it does **not** make Docker read-only: whoever opens the socket can still restart, stop or create containers. To really limit what DashHub can do, put a socket proxy between them, such as [tecnativa/docker-socket-proxy](https://github.com/Tecnativa/docker-socket-proxy), and set **Docker host** to the proxy's address:

```yaml
docker-proxy:
    image: tecnativa/docker-socket-proxy
    restart: unless-stopped
    environment:
        CONTAINERS: 1
    volumes:
        - /var/run/docker.sock:/var/run/docker.sock:ro
    ports:
        - 127.0.0.1:2375:2375
```

With the root `docker-compose.yaml` (host networking), **Docker host** is then `tcp://127.0.0.1:2375`. This proxy only lets DashHub read the containers and their logs. To look for updates, also set `IMAGES: 1` and `DISTRIBUTION: 1`. For the Restart, Stop and Start buttons, also set `POST: 1`, `ALLOW_RESTARTS: 1`, `ALLOW_STOP: 1` and `ALLOW_START: 1`. DashHub then shows "Docker refused it" for anything the proxy blocks.

## Uptime Kuma

Shows the monitors of one Uptime Kuma status page: which are up, how fast they answer, their last checks and their uptime over 24 hours.

1. In Uptime Kuma, open **Status Pages**, create a page and add the monitors you want to see.
2. Turn on **Uptime Kuma** in **Editor → Extensions**, enter the address you open Uptime Kuma at (like `http://192.168.1.10:3001`) and the end of the status page's address (`home` for `http://192.168.1.10:3001/status/home`).
3. Add the **Uptime Kuma monitors** widget, or **Uptime Kuma alert**, which only appears while a monitor is down.

DashHub reads the status page once a minute, the same public page anyone with its address can open, so it needs no password.

## Pi-hole and AdGuard Home

Shows how many DNS queries your ad blocker handled and blocked, and pauses blocking for a few minutes when a site breaks.

1. Turn on **Pi-hole and AdGuard Home** in **Editor → Extensions** and pick your **Ad blocker**.
2. Enter the address you open its web page at, like `http://192.168.1.2` or `http://pi.hole`.
3. Enter the password:
    - **Pi-hole** (version 6 or later): in Pi-hole, open **Settings → Web interface / API**, make an **app password** and paste it. Your own password then stays yours, and you can revoke the app password alone. Leave it empty if your Pi-hole has no password.
    - **AdGuard Home:** the user name and password you sign in with.
4. Add the **Ad blocking** widget. Its button pauses blocking for 5 minutes (change it in the widget's settings), and resumes it if it's already paused. The **Pause ad blocking** action does the same from any button or automation.

The counts cover the period your blocker shows on its own dashboard, usually the last 24 hours. The password stays on this PC and only goes to your blocker. For a blocker outside your home, use an address that starts with `https`, so the password can't be read on the way. Pi-hole 5 and older aren't supported, since their API is gone in version 6.

## qBittorrent and Transmission

Shows what your download client is doing, on your PC or NAS: total speed, time left, the progress of each download, what just finished and the free disk space. Pause everything or one torrent, slow it all down during a call or a game, add a magnet link, and get a banner when a download ends.

1. Turn on remote access in your client:
    - **qBittorrent**: open **Tools → Options → WebUI** and tick **Web User Interface (Remote control)**. Note the port (8080 unless you changed it) and set a user name and password. With qBittorrent 5.2 or later, you can also click **Generate API key** under **Authentication** and copy the key.
    - **Transmission**: open **Preferences → Remote** and tick **Allow remote access**. The port is 9091 unless you changed it. If you set a user name and password there, note them. From another PC, also allow the address of the PC DashHub runs on.
2. In **Editor → Extensions → Downloads (qBittorrent and Transmission)**, turn it on and pick your **Download client**.
3. Open the **Address** list. A client running on the same computer as DashHub is already in it. For a NAS or another PC, type the address you open its web page at, like `http://192.168.1.20:8080`.
4. Paste the **API key**, or enter the **User name** and **Password**. Leave them all empty if the web page opens without asking.
5. Add the **Downloads** widget. On a large tile, each download is a bar that fills up, with **Pause all** and **Slow mode** below. On a small tile, the whole tile fills up. Tap it for the full list, where you can pause or remove one torrent and paste a magnet link.

There are also four actions for buttons and automations:

- **Pause or resume downloads**, for all of them or the torrent you pick. Finished torrents keep sharing.
- **Slow mode** turns on the alternative speed limits set in your client. Transmission calls this turtle mode.
- **Add a magnet link**.
- **Remove a torrent** keeps the files on the disk, unless you turn on **Also delete the files**.

By default, the banner at the end of a download appears while a page or an automation uses the extension. Set **Tell me when a download ends** to **Always** to get it without a widget. A banner needs a screen that is connected.

qBittorrent and Transmission can lock out a computer that sends too many wrong passwords. DashHub tries a refused password once, then waits until you save the settings again. If qBittorrent says you are banned, wait an hour or restart it.

The password and the key stay on this PC and only go to your client. Names of downloads are hidden on view-only screens. If your client is outside your home, use an address that starts with `https`. If your own client has a certificate that browsers warn about, turn on **Accept a self-signed certificate**. DashHub shows up to 40 downloads and the 12 latest finished ones, works with qBittorrent 4.1 or later and Transmission 3.00 or later, and only adds magnet links, not `.torrent` files.

## Proxmox VE

Lists the virtual machines and containers of a Proxmox VE server or cluster, with their state, CPU and memory, and starts, shuts down or reboots them.

1. In Proxmox, open **Datacenter → Permissions → API Tokens** and add a token for your user, named `dashhub`. Copy the secret: Proxmox shows it only once.
2. A token with **Privilege Separation** ticked (the default) can do nothing until you give it a role. Under **Datacenter → Permissions**, add an **API Token Permission**: the `PVEAuditor` role on `/` to see your guests. For the buttons, also add `PVEVMUser` on `/vms`, which allows starting and stopping them.
3. In **Editor → Extensions → Proxmox VE**, turn it on and enter the address (like `https://192.168.1.20:8006`), the **Token ID** (like `root@pam!dashhub`) and the secret.
4. Proxmox comes with a certificate that only it vouches for. If the address is your own server on your home network, tick **Accept a self-signed certificate**. Leave it off for a server outside your home, or give Proxmox a real certificate.
5. Add the **Proxmox guests** widget. Tap it to see every guest with **Start**, or **Reboot** and **Shut down**, which ask for a second tap. **Start or stop a Proxmox guest** is also an action for buttons, with **Stop now** for a guest that won't shut down.

The token stays on this PC and only goes to your server. Starting and stopping are marked as sensitive: on a page you import, these buttons stay off until you approve them. Templates are left out.

## NAS (Synology, TrueNAS, Unraid)

Shows up to four NAS: free space, state of each volume, temperature and health of each disk, processor, memory, network speed and alerts. It can also restart or shut down a Synology or a TrueNAS.

First prepare an account or a key on the NAS, made only for DashHub:

- **Synology (DSM 7).** In DSM, open **Control Panel → User & Group → Create** and make an account named `dashhub` with a long password. Put it in the **administrators** group, because DSM shows its disks to nobody else. On the next pages, choose **No access** for every shared folder and **Deny** for every application. DashHub can't type a 2-step code, so leave 2-step sign-in off for this account. If DSM asks every administrator for one, take this account out of that rule under **Control Panel → Security → Account**.
- **TrueNAS (25.04 or newer).** Open **Credentials → Users** and add a user with the **Readonly Admin** role. Sign in as that user, open the menu at the top right, then **My API Keys → Add**, and copy the key: TrueNAS shows it only once. The **Restart** and **Shut down** buttons need the **Full Admin** role instead.
- **Unraid (7.2 or newer).** Open **Settings → Management Access → API Keys**, create a key with the **Viewer** role and copy it.

Then, in DashHub:

1. Turn on **NAS** in **Editor → Extensions** and choose the brand for **NAS 1**.
2. Pick the NAS in the **Address** list, or type its address, like `192.168.1.20`. If you open it with another port in your browser, paste the whole address, like `https://192.168.1.20:5051`.
3. Enter the account and its password for a Synology, the user and the key for a TrueNAS, or the key for an Unraid.
4. A NAS usually comes with a certificate that only it vouches for. If the address is your own NAS on your home network, tick **Accept a self-signed certificate**.
5. NAS 2 to 4 are under **Advanced options**.

There are three widgets. **NAS overview** shows one NAS, or all of them in a list, with the front of the machine and one light per disk. **NAS volumes** shows how full each volume or pool is. **NAS disks** shows each disk with its temperature. When there isn't room for everything, the ones that need a look come first. Tap a widget for the details, the apps and the two power buttons, which ask for a second tap. **Restart or shut down a NAS** is also an action for buttons, and it is marked as sensitive: on a page you import, it stays off until you approve it.

A banner shows once for a damaged volume, a failing or hot disk, or a volume that is almost full. The limits (90 % and 55 °C, 15 °C more for an SSD) are under **Advanced options**. DashHub only looks while a screen shows a NAS. To be told the rest of the time, turn on **Keep checking when no widget shows a NAS**: it then looks every half hour while a screen is on.

Good to know:

- While a widget is shown, DashHub reads the disks every minute, which can keep them from going to sleep. Leave the widget off a page that stays on all night if you want your disks to rest.
- Unraid has no way to let another app restart it or shut it down, so it has no power buttons.
- Apps and containers are listed for TrueNAS and Unraid, not for Synology.
- A NAS that refuses the password is asked again after half an hour, so that it doesn't block your PC. Save the settings to try at once.
- If a Synology did block it, open **Control Panel → Security → Protection** in DSM and remove your PC from the block list.

The password and the keys stay on this PC and only go to your NAS. DashHub signs out of DSM two minutes after the last look. Nothing goes to an online service, and the serial numbers never reach your screens.

For buttons and automations: `nas.ok`, `nas.trouble` (how many NAS have a problem), `nas.online`, `nas.list.0.pct` (space used), `nas.list.0.temp`, `nas.list.0.health`…

## Grafana

Shows your Grafana dashboards on your screens: a whole dashboard, a single panel, or the alerts that are firing.

1. In Grafana, open **Administration → Users and access → Service accounts** and click **Add service account**. Name it `dashhub` and give it the **Viewer** role, which can read dashboards but not change them.
2. On the page of that account, click **Add service account token**, then **Generate token**, and copy it. Grafana shows it only once. If your Grafana opens without signing in, you can skip these two steps.
3. In **Editor → Extensions → Grafana**, turn it on, enter the address you open Grafana at (like `http://192.168.1.20:3000`) and paste the token.
4. Add a widget:
    - **Grafana dashboard** shows all the panels of a dashboard, laid out as in Grafana. Scroll through them, and tap one to enlarge it.
    - **Grafana panel** shows one panel. Pick the dashboard, then the panel.
    - **Grafana value** shows one number from a panel, such as a temperature or the space left on a disk. It fits a small tile. Tap it to open the whole panel.
    - **Grafana alerts** lists the alerts that are firing.
    - **Grafana alert rules** shows the state of each alert rule, even when all is well. Pick the ones to follow, or leave the list empty to see them all.
5. If the dashboard has lists at the top in Grafana, such as a server, **Variables** sets them for this widget. You can place the same panel twice, once for each server.

To show several dashboards in turn, put them in a stack and set it to rotate. The value, alerts and alert rules widgets also work on a Stream Deck, where a new value can take 30 seconds to show.

In full screen, the buttons at the top change the time range. On a chart, slide your finger to read the values.

Turn on **Show a banner when an alert fires** in the extension's settings to see new alerts on any page. The number of alerts is also a variable, `{grafana.firing}`, for a button or an automation.

**In your automations.** Under **Automations and APIs**, an automation can watch these values, and a button or a label can show them:

- `grafana.firing` is the number of alerts firing, and `grafana.alerts.0.name` is the name of the latest one. The **Grafana alert** template is ready to use.
- `grafana.rule` holds the state of each alert rule: `firing`, `pending`, `ok`, `nodata`, `error` or `paused`. For example, `grafana.rule.disk_almost_full` is equal to `firing`.
- To watch a number from a panel, open the extension's settings, pick the dashboard under **Value for automations**, then the panel and the value, and give it a name. A value named `CPU` becomes `grafana.values.cpu`. You can add up to 8.

Automations and buttons can also **check Grafana now**, **add a note to a Grafana dashboard** and **silence a Grafana alert**. The last two write to Grafana, so they need a service account with the **Editor** role instead of Viewer.

DashHub draws the panels itself, so a few differ from Grafana. Maps, canvases and node graphs don't show, and a note in full screen names the data changes DashHub left out. If a panel says that its data can't be read, open it in Grafana to see whether it works there.

The token stays on this PC and only goes to your Grafana. A view-only screen can only read the panels that are on your pages. For a Grafana outside your home, use an address that starts with `https`.

## Tailscale

Lists the devices of your tailnet, which are online, and when the others were last seen.

1. Turn on **Tailscale** in **Editor → Extensions**.
2. Pick where DashHub reads the devices:
    - **Tailscale on this machine** needs nothing else. DashHub asks the Tailscale client running on the same machine, through its local socket, and nothing leaves the machine. It works with Tailscale on Linux and Windows, and on a Mac with the open source `tailscaled` (Homebrew). The Mac app from the App Store or from Tailscale's site doesn't open this socket to other apps: use the API there.
    - **Tailscale API** works anywhere. In the Tailscale admin console, open **Settings → Keys**, generate an **API access token** and paste it. DashHub then asks `api.tailscale.com` once a minute. The token expires after 90 days at most, so set a reminder to replace it.
3. Add the **Tailscale devices** widget.

View-only screens see the devices but not their Tailscale addresses. For a DashHub Server in Docker, mount the host's socket and point **Tailscale socket** (under the advanced settings) at it, for example `- /var/run/tailscale/tailscaled.sock:/var/run/tailscale/tailscaled.sock`.

## Webhooks

Scripts, Home Assistant, a CI job or any program that can send a web request can put values, banners and page changes on the screens, and run the sequences you allow. [Webhooks](WEBHOOKS.md) explains how.

## What stays on the PC

The passwords, codes and keys you paste in DashHub stay on the PC. They never reach a screen, an exported profile or the log.

## Batteries

- **Bluetooth:** read from Windows. Only connected devices that report their battery show up.
- **Logitech:** read from G HUB, which needs to be running.
- **Xbox controllers:** four levels only, which is all Windows provides.
- **PS5 controllers:** read straight from the controller, over USB or Bluetooth.
