---
title: macOS test checklist
description: The automatic tests for macOS and what to check by hand on a Mac.
order: 140
---

# macOS test checklist

The shared `test.yml` workflow runs all server and extension tests, Chromium UI tests and dependency checks on Ubuntu, Windows, macOS ARM and Intel. Three files cover macOS: `apps/server/tests/platform/test_macos_parsers.py` runs CoreAudio, SMC, `nowplaying-cli`, the Now Playing helper protocol and `system_profiler` parsing against fakes on every OS; `apps/server/tests/platform/test_macos.py`, the native part (input, permissions, clipboard, audio actions with a mocked CoreAudio, media backends with mocked players) runs on macOS only and never changes the volume, the default device or the clipboard. `test_macos_loopback.py`, beside them, is the loopback check below.

`test-macos.yml` runs on Apple silicon and Intel runners: WebKit UI tests, the native tests, on Apple silicon a soundboard and microphone check through a BlackHole loopback device installed on the runner only, the Now Playing helper build and smoke run, the PyInstaller server and its startup, Rust compilation and, on Apple silicon, an ad hoc signed DMG whose architecture and contents are checked. `release.yml` checks and starts the app on both before it publishes. It publishes nothing.

Before a release, on a real Mac:

- [ ] Install the DMG into Applications, start it from Finder, check that a browser or Cast client works, quit and reopen.
- [ ] Close the editor with the red button; the server stays reachable; reopen from the menu bar or Dock.
- [ ] Turn on start at sign-in, log out and in, test hidden start and Quit.
- [ ] Wake from sleep, change networks, reconnect Cast, test Discord IPC/auth/voice actions.
- [ ] Shortcuts on US and non-US layouts, Unicode text, mouse; with Accessibility denied, no event is posted.
- [ ] Keyboard and mouse triggers: Ctrl + F1, a shortcut with Shift on a digit, three wheel clicks. With Accessibility denied the run shows as failed and no prompt appears. A key sent by a DashHub action triggers nothing.
- [ ] Volume slider and mute on built-in speakers, AirPods, a USB headset and an HDMI display. On HDMI, check in Activity Monitor that `osascript` does not run more than about every 10 s.
- [ ] Switch output and input devices, including a USB headset with both directions; microphone mute on the built-in mic and a USB mic.
- [ ] Now Playing with the helper on (Safari, Chrome, Music, Spotify, Podcasts), with only `nowplaying-cli`, and with neither; media keys with Accessibility granted and denied; seek and artwork; no app opens unexpectedly.
- [ ] CPU and GPU temperatures and fan speeds on Apple silicon and Intel; AirPods and Magic Mouse batteries.
- [ ] Soundboard to the speakers, to a headset and into BlackHole set as the default input, heard in a Discord call.
- [ ] Radio on the Mac's speakers for an hour, then stop. Activity Monitor shows no process left over.
- [ ] Microphone and camera sensors during a FaceTime, Zoom, Teams and Google Meet call in Safari and Chrome. The meetings widget shows the call.
- [ ] Brightness of the built-in screen, a Studio Display and a third-party monitor over USB-C and HDMI on Apple silicon.
- [ ] Bluetooth on and off, then on again with headphones connected.
- [ ] A command run as administrator, with the password typed and with the prompt cancelled.
- [ ] Show the Mac's notifications with Full Disk Access granted and denied; a tap opens Mail or Slack.
- [ ] Keynote and PowerPoint slide shows show the slide number and notes. GOG Galaxy games start.
- [ ] Use this Mac's calendars from the DMG build: macOS asks, the calendars of iCloud and Google are listed, an all-day event and a repeating one land on the right day. Refuse once, and check the message and that System Settings opens. A change in Calendar reaches the screen within a minute.
- [ ] Apple reminders: macOS asks when the settings of Reminders open, a tap marks one done on the iPhone, a repeating one comes back.
- [ ] An Apple note shows its text, follows an edit within a minute, and Notes doesn't open again after it is quit.
- [ ] Run an Apple shortcut from a button: one that controls HomeKit, one that asks a question, one that fails.
- [ ] Internal notifications, agent hooks/approvals/timeouts, Logitech and DualSense batteries.
- [ ] Updater from the previous release: Accessibility is kept when both releases carry the DashHub certificate. Gatekeeper with the real distribution signature.

The release workflow builds separate Apple silicon (aarch64) and Intel (x64) DMGs and signed updater archives. Both must pass the native build and smoke tests before a release is published.
