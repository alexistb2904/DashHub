---
title: OBS Studio and Streamlabs Desktop
description: Connect OBS Studio or Streamlabs Desktop to switch scenes, stream, record and mix from a screen.
order: 20
---

# OBS Studio and Streamlabs Desktop

**OBS Studio** (version 28 or later):

1. In OBS, open **Tools → WebSocket Server Settings**, tick **Enable WebSocket server** and click **OK**.
2. In DashHub, turn on **OBS Studio** in **Editor → Extensions**.
3. If OBS runs on this PC, you're done: leave the password empty and DashHub finds it by itself. If OBS runs on another PC, click **Show Connect Info** in the same OBS window and copy the address and the password into DashHub.

**Streamlabs Desktop:**

1. In Streamlabs Desktop, open **Settings → Remote Control** and click **Show details**.
2. Turn on the websocket there. It's off until you do.
3. Copy the **API Token** shown there and paste it in DashHub, under **Editor → Extensions → Streamlabs Desktop**, once you've turned it on.

Both give you: scenes and a key that goes back to the previous one, showing or hiding a source, mic and audio source mutes, a volume slider per audio source, recording, streaming, the replay buffer (start, stop, save), studio mode with its transition, the virtual camera, switching scene collection, changing the text of a text source, refreshing a browser source, turning a filter on or off, audio monitoring, splitting the recording file, markers and screenshots.

**Filter sliders.** Both have a **Level of a filter** slider: pick a source, one of its filters and a setting, such as the opacity, the brightness, the gain or the threshold of a noise gate. To jump to a set value with a key, use the **Set the level of a filter** action, from 0 to 100.

**Actions around a recording.** The **Recording** action has two lists, **When it starts** and **When it stops**, which take any other actions, and a switch to show a notification. In OBS, the pause action has the same lists for the pause and the resume.

Both also come with five widgets:

- **Status:** stream and recording timers, dropped frames, bitrate, CPU and frame rate, with a warning line when frames drop. OBS also shows free disk space, memory, rendering lag and encoding lag.
- **Audio mixer:** one row per audio source, with its volume and mute.
- **Scenes:** a grid of your scenes, the current one lit.
- **Monitor:** the picture of the program. OBS can also show the preview or one source. In real time you pick 10, 15, 30 or 60 images per second, and it's the default at 30. A refresh every 0.5 to 5 seconds is lighter. The resolution follows the size of the widget, or you set 480p, 720p or 1080p. 1080p at 60 images per second can take a full processor core or more on the PC. A picture that doesn't move, and a screen that is asleep or on another page, cost very little.
- **History:** the **OBS history** widget lists warnings, plus the recordings, replays and screenshots OBS saved. In Streamlabs it's the **Streamlabs alerts** widget, which lists warnings and stream alerts.

OBS adds: pausing a recording, the preview scene, the transition and its duration, profiles, media sources (play, pause, restart, stop, next, previous), names for chapter markers, OBS hotkeys by name and projectors. Its mixer can show live level meters, off by default.

**The monitor in Streamlabs** reads the picture of its virtual camera, so Streamlabs and DashHub have to run on the same Windows PC. Install the camera once in Streamlabs, under **Settings → Virtual Webcam**. Then tap the widget to start it, or use the **Start or stop the virtual camera** action. While it's on, other apps can use it as a webcam too.

**Stream alerts from Streamlabs.** Follows, subs and tips don't come from the Streamlabs app on your PC but from your Streamlabs account, so they need a second code. On streamlabs.com, open **Settings → API Settings → API Tokens**, copy **Your Socket API Token** and paste it in the extension's settings. You then get follows, subscriptions, gifted subs, bits, tips, raids, hosts, Super Chats and YouTube members. Each one goes to the **Streamlabs alerts** widget, and the kinds you tick in the settings also show as a banner on every screen. The **Send a test event** action adds a made-up one, so you can see how it looks before going live.

- The ready-made keys go back to the previous scene, mute the mic, toggle recording, save a replay and show the current scene, the timers and the dropped frames. OBS also has **Go live**, which starts or stops the stream. In Streamlabs, make a button with the **Start or stop the stream** action if you want one.
- DashHub warns you when dropped frames go above the threshold you set (2% by default) and when the stream reconnects. With OBS, it also warns when the stream stops by itself. You get one warning a minute at most for each kind, and you can turn the banners off and keep the history.
- Switching profile or scene collection is refused while you stream or record. OBS also needs the replay buffer and the virtual camera off.
- In OBS, chapter markers need the **Hybrid MP4** recording format, and splitting needs **Automatic File Splitting**.
- Streamlabs Desktop doesn't let other apps use hotkeys, profiles, media controls or level meters, so those stay OBS only. Screenshots need a recent version of Streamlabs Desktop.
- Banners use the **Notifications** extension. The history holds the last 30 events and empties when DashHub restarts.
- When OBS or Streamlabs closes, the keys show nothing instead of a wrong state, and DashHub reconnects by itself when the app comes back.
- Streamlabs only has toggles for recording, streaming and the replay buffer. DashHub checks the current state first, so **Start** never stops a recording. Streamlabs can't pause a recording.
- In OBS, the replay buffer and the virtual camera have to be set up in OBS first. Until then their keys say so.
