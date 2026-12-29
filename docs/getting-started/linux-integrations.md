---
title: What each extension needs on Linux
description: The programs and permissions each extension uses on Linux, SteelSeries headsets and the known limits.
order: 50
---

# What each extension needs on Linux

| Integration                                        | On Linux                                                                                                                         |
| -------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------- |
| PC volume and mute                                 | PipeWire or PulseAudio, through `pactl`                                                                                          |
| Apps                                               | the `.desktop` entries of your menu, Flatpak included. An app shows as open when its process runs                                |
| Lock, sleep, shut down, restart, sign out          | systemd-logind, and KDE or GNOME for a clean sign-out                                                                            |
| Screen off, show desktop, close window, screenshot | KDE (KWin, Spectacle, kscreen-doctor), or GNOME and X11 equivalents                                                              |
| Move windows, window layouts, open windows         | X11, and KDE, Sway or Hyprland on Wayland. GNOME on Wayland needs the [Window Calls](https://extensions.gnome.org/extension/4724/window-calls/) extension. See [Windows and layouts](../integrations/windows-layouts.md) |
| Keyboard and mouse                                 | a virtual device on `/dev/uinput`, so it works on Wayland. Shortcuts follow your keyboard layout (AZERTY, QWERTZ…)               |
| Keyboard and mouse triggers                        | the event devices in `/dev/input`, with the [optional rule](linux.md#optional-keyboard-and-mouse-triggers). Not tried on a real desktop yet, only the reading code was tested |
| Now playing                                        | MPRIS: Spotify, Firefox, Chrome, VLC and any other player that shows up in your desktop's media controls                         |
| Notifications                                      | every notification your desktop shows                                                                                            |
| Batteries                                          | UPower: Bluetooth devices, PlayStation and Xbox controllers, Logitech devices supported by the kernel, plus SteelSeries headsets |
| Hardware                                           | CPU, RAM, disks, network, and NVIDIA (NVML) or AMD GPUs                                                                          |
| Profile that follows the app in front              | X11 (`xdotool` or `xprop`), Hyprland, Sway and KDE on Wayland. GNOME on Wayland needs the Focused Window D-Bus extension. Only the X11 parsers were tested, no desktop was tried yet |
| SteelSeries                                        | see [SteelSeries headsets](#steelseries-headsets)                                                                                |
| Discord, weather, AI agents, API requests          | the same as on Windows                                                                                                           |

## SteelSeries headsets

SteelSeries GG and Sonar don't exist on Linux. DashHub works with what you have:

- **With [Arctis Sound Manager](https://github.com/loteran/Arctis-Sound-Manager)** running, DashHub uses its Game, Chat, Media and Aux channels as Sonar's, its microphone chain for the mic, and reads the headset's battery, ChatMix and dial through it. The **Change a headset setting** action sends a setting to the headset through it. Volumes you change from the Hub are saved where Arctis Sound Manager restores them.
- **Without it**, DashHub reads the battery, ChatMix and dial straight from the headset, for the Arctis 1, 7, 7+, 9 and the Nova 3, 4, 5, 7 and Pro families. It only sends the status request the headset already answers to, and never changes a setting. The Master, Game and Chat faders drive the headset's own PipeWire outputs, and Mic its microphone.

## Known limits

- Logitech G HUB doesn't exist on Linux. Logitech batteries come from the kernel, which knows most Unifying and Lightspeed receivers but not every recent one. Solaar shows the same devices.
- On GNOME under Wayland, Screen off has no direct command and turns on the screen saver instead.
- Open apps are matched by process name. If a launcher starts a process with another name, set it in the button's advanced options.
