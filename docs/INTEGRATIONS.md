# Apps and devices

What the pages can show, and how to connect each app or device. Discord has [its own guide](DISCORD.md), and so do the [AI agents](AI_AGENTS.md).

## What the pages show

<img src="media/pages.webp" alt="Six DashHub pages on a Nest Hub: Discord voice and chat, Spotify playlists, a SteelSeries Sonar mixer, OBS with its live view, Home Assistant rooms, and a PC page with power keys and system load" width="100%">

- **Discord:** see who's in your voice channel and who's talking, mute, deafen or leave, and read a text channel.
- **Now playing:** cover art, controls and lyrics synced word by word when they're available. Works with Spotify and your browser. Once the Spotify extension is signed in, the same player gets like, shuffle and repeat buttons while Spotify is playing.
- **Mixing:** SteelSeries Sonar channel volumes and mutes, Windows volume and Discord output, as faders or buttons.
- **Your PC:** open and close apps, lock, sleep, turn the screen off, run commands, and watch CPU, RAM, GPU, disk and network load. It also shows the graphics card's temperature and fan speed (NVIDIA on Windows and Linux, AMD on Linux) and the CPU temperature on Linux and macOS. Windows doesn't give the CPU temperature to apps without a driver, so DashHub doesn't show one there.
- **Notifications:** Windows or Linux desktop notifications, with a short banner and a list you can filter by app.
- **Batteries:** Bluetooth devices, Logitech G HUB, Xbox controllers and PS5 controllers.
- **Weather:** current conditions and an hourly forecast.
- **Streaming and recording:** OBS Studio and Streamlabs Desktop scenes, sources, an audio mixer, stream and recording timers, dropped frames, bitrate, replay buffer and studio mode. OBS adds a live monitor of the program, filters, transitions, chapter markers and screenshots. A change made in OBS or Streamlabs shows up on the screen too.
- **Stream alerts:** a follow, a sub, bits, a raid or a tip shows as a banner on every screen, and a widget keeps the list. They come from Twitch or from your Streamlabs account, and you pick which kinds get a banner.
- **Twitch and YouTube:** viewers, followers or subscribers, the Twitch chat on screen, stream markers, clips, polls, raids, ads, chat messages and chat modes.
- **Spotify:** like the current song, start a playlist, shuffle, repeat, volume, move playback to another device, and a player that follows your account even when the music plays on a phone or a speaker.
- **Lights and home:** Home Assistant devices of any kind with their own controls, a view of the whole home with its rooms and what needs a look, cards for lights, blinds, sensors, scenes, a TV remote, the alarm and power use, thermostats, cameras, speakers, to-do lists and banners sent by your automations. Google Home gets the same cards, with Google speakers and Nest thermostats. Philips Hue and Elgato lights too.
- **Calendar and reminders:** your agenda from Google Calendar, Outlook or iCloud, a "next up" key with a countdown, a month view, and local reminders that stay on screen until you tap them.
- **Work:** GitHub pull requests, CI, notifications and contributions, with buttons to re-run CI and start workflows, Slack mentions and direct messages, Trello cards by due date, and unread counts for up to three mail accounts.
- **Games and films:** the Steam library with one-tap launch and friends in game, and what plays on a Jellyfin server.
- **3D printers:** progress, time left and temperatures from Klipper, OctoPrint and Bambu Lab printers, with a banner when a print ends.
- **Websites:** whether your sites answer, how fast, and when their certificate expires.
- **Your own values:** anything a script, Home Assistant or a CI job sends to DashHub, see [Webhooks](WEBHOOKS.md).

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

Both also come with four widgets:

- **Status:** stream and recording timers, dropped frames, bitrate, CPU and frame rate, with a warning line when frames drop. OBS also shows free disk space, memory, rendering lag and encoding lag.
- **Audio mixer:** one row per audio source, with its volume and mute.
- **Scenes:** a grid of your scenes, the current one lit.
- **History:** warnings, plus the recordings, replays and screenshots OBS saved. In Streamlabs it's also where stream alerts go.

OBS adds: pausing a recording, the virtual camera, the preview scene, filters, the transition and its duration, profiles, audio monitoring, media sources (play, pause, restart, stop, next, previous), chapter markers, splitting the recording file, screenshots, OBS hotkeys by name and projectors. Its **Monitor** widget shows the program, the preview or one source, refreshed every 0.5 to 5 seconds. Its mixer can show live level meters, off by default.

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

## Twitch and YouTube

**Twitch.** Twitch only lets apps you register yourself use your channel, so you make a small one for DashHub. It's free and takes about two minutes.

1. Open [dev.twitch.tv/console](https://dev.twitch.tv/console), sign in with your Twitch account and click **Register Your Application**.
2. Name it DashHub. If Twitch says the name is taken, add something to it, like DashHub Sam.
3. Under **OAuth Redirect URLs**, type `http://localhost`. Twitch won't create the app without one, even though DashHub never opens it.
4. Pick any **Category**, set **Client Type** to **Public** and click **Create**.
5. Click **Manage** next to your new app, copy the **Client ID** and paste it in DashHub, under **Editor → Extensions → Twitch**. Save.
6. The Twitch card shows a short code. Open twitch.tv/activate, type the code and click **Authorize**.

You get the viewer count, followers, title and game, how long you've been live and the time before the next ad. The actions: a stream marker, a clip, an ad, pushing the next ad back 5 minutes, a chat message, an announcement, the chat modes (slow, emote only, followers only, subscribers only), shield mode, the stream title and category, a shoutout, a raid and a poll.

Twitch also sends your channel's events as they happen: follows, subscriptions, gifted subs, bits, raids, channel point redemptions, hype trains, polls and predictions, plus the start and end of the stream. Each one goes to the **Twitch events** widget, and the kinds you tick in the settings also show as a banner on every screen. The **Twitch chat** widget shows the chat as it comes in. If you signed in with an earlier version, DashHub shows a new code once, because events and chat need you to approve more.

**YouTube.** Google only lets DashHub read your channel through a project you create in your own Google account. It's free and takes about five minutes.

1. Open [console.cloud.google.com](https://console.cloud.google.com) and sign in. In the project menu at the top, click **New project**, name it DashHub and click **Create**.
2. In the search bar at the top, type **YouTube Data API v3**, open it and click **Enable**.
3. Open the menu, then **APIs & Services → OAuth consent screen**. Fill in an app name (DashHub) and your email, choose **External**, and add your own Google account as a test user. While the project is private, Google only lets the accounts on that list sign in.
4. Go to **Credentials → Create credentials → OAuth client ID**, choose **TVs and Limited Input devices** and click **Create**.
5. Copy the **Client ID** and the **Client secret** into DashHub, under **Editor → Extensions → YouTube**. Save.
6. The YouTube card shows a code and an address. Open the address, type the code and choose your account. Google warns that it hasn't verified the app: that's expected, since you made it yourself. Click **Continue**.

You get the live viewer count, likes and subscribers, and an action to post in the live chat.

- No ready-made key posts in chat, runs an ad, starts a raid or a poll, or changes the title. Those are actions you add yourself.
- Ads, polls, subscriptions and channel points need an affiliate or partner channel. Twitch refuses them otherwise.
- DashHub doesn't show YouTube Super Chats and new members by itself, because checking for them often would use up your daily YouTube allowance. If your YouTube channel is linked to Streamlabs, the Streamlabs extension shows them.
- YouTube limits how much each project can ask per day. DashHub checks your numbers once a minute and pauses for an hour if the limit runs out. Sending a chat message uses far more of it than reading.
- While your Google project is in **Testing**, Google signs you out after seven days. DashHub then shows a new code.

## Spotify

Spotify only lets apps you create yourself control your account, so you make a small one for DashHub. It's free and takes about two minutes, once. The account that owns the app needs Spotify Premium.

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
- **Up next**: the queue, or only the next song.
- **Devices**: where Spotify can play, with the volume. Tap one to move the music there.

For buttons, sequences and automations: play anything (a song inside its album or playlist, an album, an artist, a playlist, your liked songs), add to the queue, like, save an album, follow an artist, add to playlists, remove from a playlist, create a playlist, shuffle, repeat, move to a device, set or step the volume, jump 15 s back or 30 s forward. You can paste a Spotify link wherever DashHub asks for a song, an album or a playlist. The state is under `spotify.`: `spotify.track`, `spotify.liked`, `spotify.saved`, `spotify.following`, `spotify.context.name`, `spotify.device`, `spotify.volume`…

The **Now playing** widget already plays, pauses and shows the cover without any of this. Once you're signed in, it also gets like, shuffle and repeat buttons whenever the music comes from Spotify on this PC.

DashHub asks Spotify for as little as it can, because Spotify counts every request of all the apps on your developer account together. It checks what plays only while a Spotify widget is in view on a screen: every 15 seconds while music plays (the progress bar moves on its own in between, and DashHub checks again right when the song ends), every 30 seconds while paused and every 45 seconds when nothing plays. Lists load only when they're on screen and every screen shares the same answers. If Spotify says the quota is used up, DashHub stops asking until the time Spotify gives. The widgets keep showing the last songs and lists they got, with a small **Out of quota until 18:13** badge, and the card in Extensions says the same. Playback commands need Spotify Premium.

When Spotify has nothing to show (you're signed out, out of quota or nothing plays on Spotify), the Spotify player shows what this PC plays instead, like the **Now playing** widget, with its play, pause and skip buttons.

## Home Assistant

1. In DashHub, turn on **Home Assistant** in **Editor → Extensions** and enter the address you open Home Assistant at, like `http://homeassistant.local:8123`.
2. In Home Assistant, click your name at the bottom left, open the **Security** tab and scroll to **Long-lived access tokens**. Click **Create token**, name it DashHub and copy it. Home Assistant shows it only once.
3. Paste it in DashHub and save.

Widgets:

- **Device:** a tile for any device or sensor. It shows the state or the value, a tap does the usual thing (a light turns on or off, a script runs) and a long press opens its controls: brightness, color and effect for a light, target and mode for a thermostat, position for a cover, source and volume for a speaker, and so on.
- **Whole home:** every area that has devices, as a grid of rooms with the temperature and how many lights are on. A tap opens the room with its devices sorted by kind, and a long press turns its lights on or off. The top line counts what needs a look: a leak, smoke, an open door or window, an unlocked lock, a low battery, a device that went offline, and motion if you ask for it.
- **Room:** the lights of one area with a brightness slider and colors, then the area's devices. A tap uses a device and a long press opens its controls. A device you add to the area in Home Assistant shows up on its own, or you can pick the ones you want.
- **Lights** and **Blinds and doors:** every light or cover of an area, or of the whole home, each with its own slider and buttons, plus a button for all of them at once.
- **Sensors:** an area's temperature, humidity, doors, windows and leaks at a glance, with alerts in color.
- **Scenes**, **Remote** (power, volume, playback, channels and inputs of a TV or a speaker), **Alarm** (arm in any mode or disarm in one tap) and **Power use** (what each meter draws right now, biggest first).
- **Thermostat** and **Camera** (a picture refreshed every few seconds).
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
- **Call a service:** any Home Assistant service, for what the actions above don't cover.

**Banners from Home Assistant.** An automation can show a banner on your screens, for a doorbell or a finished wash. In the automation editor, click the three dots, then **Edit in YAML**, and add this action:

```yaml
- event: dashhub_notify
  event_data:
    title: Doorbell
    message: Someone is at the front door
```

This only works when the token comes from an administrator account. You can change the event name in the extension's settings. DashHub can also show the notifications Home Assistant adds to its own panel.

DashHub only follows the devices your pages use, so a big installation doesn't slow the screens down. The whole home card, and the lights, blinds, sensors and scenes cards when no area is picked, follow the devices of every area.

Locks, alarms, doors and gates work like the rest: what goes on your screens is your call. Keep in mind that anyone who can touch a screen with control access can press the key. When you import a profile from someone else, keys that act on any device, send a command, set a level or call a service arrive switched off until you check them.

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

## Network and Wake-on-LAN

The **Network** extension is off until you turn it on. List what to watch, one per line: an IP address, a device name, or a website address starting with `https://` for things that don't answer a simple check. Each one gets its status, how long it takes to answer, a short history and how many checks failed lately. Something is marked down only after 3 failed checks in a row, and back up after 2 good ones. You can change both numbers.

Automations can react to `network.targets.<name>.up`, for example to warn you when the internet drops.

**Wake-on-LAN** turns on a device that's asleep or off, if the device allows it. Under **Devices to wake**, write one line per device: a name without spaces and its MAC address (the device's settings or your router's device list show it), like `NAS AA:BB:CC:DD:EE:FF`. To also see when it's awake, add the usual wake-up settings and the device's IP address, like `NAS AA:BB:CC:DD:EE:FF 192.168.1.255 9 192.168.1.20`. In `192.168.1.255`, keep the first three numbers of your device's address. The key first says the wake-up signal left, then waits for the device to answer before saying it's awake. DashHub can't wake the PC it runs on, since it sleeps with it: for that, use something that stays on, like your router, a NAS, a Raspberry Pi or a phone app.

## Clipboard

The **Clipboard** extension copies text (variables included), an image or files to the PC's clipboard, clears it, tells you what it holds, or reads its text into a variable when you ask. It doesn't watch the clipboard unless you turn that on, and even then screens only learn the type and the length. A short preview of the text is a second setting, off by default, and view-only screens never get it.

## Habit Streaks

**Habit Streaks** keeps track of your habits. List them under **Extensions → Habit Streaks**, one per line, then add a Habit key for each one: a tap ticks it off for today, another tap undoes it, and the key shows how many days in a row you've kept it up. The Streaks widget shows the last 21 weeks, brighter on the days you did more, and the Today widget fills a ring as you go. The history stays on the PC and survives updates. Renaming a habit starts its history over.

## Web pages on a tile

The **Web page** widget shows a site inside a tile, with a zoom and an optional reload every few minutes. Some sites refuse to be shown inside another page and stay blank.

## Calendar

Shows your agenda from Google Calendar, Outlook or iCloud. DashHub reads each calendar through its private link, so there's nothing to sign in to and it can't change your calendar.

1. Copy the calendar's private link:
   - **Google Calendar:** Settings, click the calendar on the left, then **Integrate calendar**, and copy **Secret address in iCal format**.
   - **Outlook:** Settings, Calendar, **Shared calendars**, **Publish a calendar**, then copy the **ICS** link.
   - **iCloud:** share the calendar as a **Public Calendar** and copy its link.
2. In **Editor → Extensions → Calendar**, turn it on and add one line per calendar: the link, or a name, a `|` and the link, like `Work | https://…`. A calendar file saved on the PC works too.
3. Add the **Agenda**, **Next up** or **Month** widget from the library.

DashHub checks each calendar every 15 minutes (you can change this). Anyone with one of these links can read that calendar, so keep them to yourself. If one leaks, make a new one in the calendar's settings. The links stay on the PC and never reach the screens. A banner shows 10 minutes before an event (set 0 to turn it off). `calendar.now`, `calendar.minutes_to_next` and `calendar.today_count` can drive buttons and automations.

## Reminders

Local reminders and alarms. Nothing leaves the PC.

Add one from the Reminders widget (+, then a quick time), with an **Add a reminder** button or automation step (in N minutes, or at a time such as 18:30, repeating daily, on weekdays, weekly or monthly), or list daily ones as `08:30 Take my pills` under **Extensions → Reminders**. When a reminder is due, a banner stays on the screens until you tap it, which marks the reminder done. In the widget, tap a reminder to mark it done and hold it to snooze it. `reminders.due_count` counts the reminders waiting.

## Screen brightness

Add **Screen brightness** from **Computer** in the widget library. In the slider settings, choose one display or **All displays**. The same choice is available on the **Set brightness**, **Increase brightness**, and **Decrease brightness** actions. The last two change each selected display by 10 points.

- **Windows:** a laptop screen works as is. For an external monitor, open the monitor's own menu with the buttons on the monitor and turn on **DDC/CI** if it has that option. It's what lets the PC change the monitor's brightness.
- **Linux:** install `brightnessctl` (for a laptop screen) and `ddcutil` (for external monitors) from your software center or package manager. For external monitors, some distributions also need your account in the `i2c` group: run `sudo usermod -aG i2c $USER`, then sign out and back in.
- **macOS:** install the `brightness` tool with `brew install brightness`. It works with displays whose brightness macOS can change.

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

## Websites

Shows whether your websites answer, how fast, and warns you when one goes down.

1. Turn on **Websites** in **Editor → Extensions**.
2. In **Sites to watch**, add one site per line: `https://example.com`, `Shop | shop.example.com`, or `Shop | shop.example.com | Add to cart` to also check that a word appears on the page.
3. Add the **Website status** widget (or **Websites up** for one button, or **Website alert**, which only appears while a site is down).

DashHub opens each site from your PC, like a browser would, and checks its security certificate twice a day so it can warn you before it expires. A site counts as down after two failed checks in a row. Only the site's name shows on the screens.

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

## Steam

Lists the Steam games installed on this PC and starts them in one tap. With a Steam key, it also shows which friends are online and what they play.

1. Turn on **Steam** in **Editor → Extensions**. DashHub finds Steam by itself (if it doesn't, set **Steam folder** under the advanced settings).
2. Add the **Steam library** widget, or a ready-made button for a recently played game.
3. For friends:
   1. Open steamcommunity.com/dev/apikey, type `localhost` as the domain name, agree to the terms and click **Register**. Copy the key into DashHub.
   2. Enter your Steam profile link (or your custom name) in DashHub.
   3. In Steam, set your friends list to **Public** in your profile's privacy settings.
   4. Add the **Steam friends** widget.

Your library is read from this PC, and nothing about it is sent. With a key, DashHub asks Steam about once a minute, while a Steam widget is on screen, for your friends and what they play. Covers missing on this PC come from Steam only if **Get missing covers from Steam** is on.

## 3D printers (Klipper, OctoPrint, Bambu Lab)

Shows up to three printers: state, progress, time left and finish time, layer, file name, nozzle and bed temperatures. It only reads: it never starts, pauses or stops a print.

1. Turn on **3D printers** in **Editor → Extensions**.
2. For **Printer 1**, pick the type and enter a name and the printer's IP address (your printer's screen or your router's device list shows it). Printers 2 and 3 are under **Advanced options**.
   - **Klipper:** the address of the printer or of the small computer running Klipper. You only need a key if Moonraker asks for one.
   - **OctoPrint:** in OctoPrint, open **Settings → Application Keys**, create a key and paste it in DashHub. On OctoPi the address alone works. On another setup, add `:5000` after it, like `192.168.1.35:5000`.
   - **Bambu Lab:** enter the printer's serial number and its **LAN access code**, both shown in the printer's network settings.
3. Add the **3D printers** widget (or **One 3D printer**) to a page.

DashHub only talks to your printers on your home network, and nothing goes to the internet. Keys and access codes stay on this PC, and screens only get the printer's name and job. Bambu Lab printers can't prove who they are, so DashHub only connects to one at an address on your home network.

A banner shows when a print finishes or fails (switch **Tell me when a print ends** off to stop it). For buttons and automations: `printers.printing`, `printers.any_printing`, `printers.list.0.state`, `printers.list.0.progress`…

## Webhooks

Scripts, Home Assistant, a CI job or any program that can send a web request can put values, banners and page changes on the screens, and run the sequences you allow. [Webhooks](WEBHOOKS.md) explains how.

## What stays on the PC

The passwords, codes and keys you paste in DashHub stay on the PC. They never reach a screen, an exported profile or the log.

## Batteries

- **Bluetooth:** read from Windows. Only connected devices that report their battery show up.
- **Logitech:** read from G HUB, which needs to be running.
- **Xbox controllers:** four levels only, which is all Windows provides.
- **PS5 controllers:** read straight from the controller, over USB or Bluetooth.
