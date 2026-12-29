---
title: Google Home
description: Play on Nest speakers and Cast devices, run Google Home routines and more.
order: 140
---

# Google Home

Google doesn't let other apps read your Google Home devices, so the extension works in three parts. Turn it on and use whichever you need.

**Speakers and screens.** Nest speakers, Nest Hubs, Chromecasts, Google TVs and speaker groups on your network show up by themselves, with no account. The **Google speakers** widget lists them with what's playing, play and pause, mute and a volume slider. The **Google speaker player** is the DashHub player for one of them, with cover, controls, seeking and lyrics. There's also a **Speaker volume** slider, and the **Play an address on a speaker or screen** action plays a link to a song, a video or a picture.

**Everything else, through Google Assistant.** Lights, plugs, blinds, locks, vacuums, TVs and thermostats get their commands the way you would say them, like "turn on Living room lamp" or "set Bedroom to 19 degrees". Google only allows this through a project you create in your own Google account. It's free and takes about ten minutes:

1. Open [console.cloud.google.com](https://console.cloud.google.com) and sign in. In the project menu at the top, click **New project**, name it DashHub and click **Create**.
2. In the search bar at the top, type **Google Assistant API**, open it and click **Enable**.
3. Open the menu, then **APIs & Services → OAuth consent screen**. Fill in an app name (DashHub) and your email, choose **External**, and add your own Google account as a test user. While the project is private, Google only lets the accounts on that list sign in.
4. In DashHub, turn on **Google Home** in **Editor → Extensions**. Its card shows an address that ends with `/p/googlehome/callback`.
5. Back in Google Cloud, go to **Credentials → Create credentials → OAuth client ID** and choose **Web application**. Under **Authorized redirect URIs**, click **Add URI**, paste the address from step 4 and click **Create**.
6. Copy the **Client ID** and the **Client secret** into DashHub, which saves them by itself. Then open the sign-in link the card shows, on this PC, and allow access. Google warns that it hasn't verified the app: that's expected, since you made it yourself. Click **Continue**.

Name devices and rooms in DashHub exactly as they're named in the Google Home app, and pick the **Assistant language** they're named in. DashHub sends its commands in English or French.

**Rooms and devices.** In the extension settings, list your devices one per line: the room, the device, then its kind, like `Living room / Ceiling light / light`. You can leave the kind out when the name already says it (a lamp, a blind, a TV). Your rooms then fill the whole home, lights, blinds and room cards on their own, and Nest thermostats join the room they're in. A TV or a speaker that's also on your network gets its real volume and what's playing.

Widgets:

- **Google Home device:** a tile for a light, plug, fan, blind, lock, garage door, vacuum, TV, speaker, thermostat or scene. A tap does the usual thing and a long press opens its controls: brightness and colors, speed, position, volume and channels, temperature and modes.
- **Whole home**, **Google Home room**, **Lights**, **Blinds and doors**, **Scenes** and **Remote:** the same cards as Home Assistant, so both look alike on a page. The room card still takes its own list of devices if you'd rather not fill in the settings.
- **Google Home thermostat:** the target temperature and the modes of a thermostat.
- **Google Assistant:** type or tap a command, broadcast a message on every speaker, and read Google's answers.

Google doesn't tell DashHub the state of these devices, so the tiles show the last command DashHub sent. A change made by voice or in the Google Home app doesn't show up. Routines don't run from typed commands, which is a Google limit.

**Nest thermostats with their real state.** If you have a Device Access project (Google charges a one-time fee to open one), enter its ID in **Device Access project ID** under **Advanced options** and sign in again. The thermostat widget then shows the real temperature, humidity, mode and whether it's heating, and changes the target and the mode directly.
