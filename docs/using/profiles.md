---
title: Profiles
description: Group pages in profiles that open by themselves with an app, at set times or on an event.
order: 30
---

# Profiles

A profile groups pages, for streaming, work or games. It has a name, an icon, its pages and its own [navigation bar](../screens/navigation-bar.md) when you want one.

## Create a profile

1. Open **Editor → Profiles** and click **New profile**. **New profile from the catalogue** starts from [ready-made pages](editor.md#ready-made-pages-and-profiles) instead.
2. Give it a name and an icon.
3. Click **Add pages** and pick its pages. The star marks the page that opens first.
4. Under **When should it open?**, choose what brings it up.

A profile exports to a JSON file you can import on another PC: see [Import and export](import-export.md).

## When should it open?

- **When I choose it:** you pick it on the screen, from the bar.
- **With an app or a game:** your screens follow what you do on the PC. Add the apps, then choose the moment:
    - **When an app is in front:** the previous profile comes back when the app leaves the foreground.
    - **When an app is fullscreen:** the previous profile comes back when the app exits fullscreen. It goes before a profile that only needs the app in front.
    - **When any app is fullscreen:** handy for games. Add your browser or video player under **Apps left out**. A profile made for that exact app goes first.
    - **When an app launches:** the profile stays after the app closes.
- **At set times:** a start, an end and the days. A range past midnight works too.
- **When something happens:** music plays, a call starts, a light turns on. **Delay before leaving** keeps the profile for a moment, so a brief glitch doesn't switch the screen.

An app that picks a profile comes first. **Only if**, under **More options**, adds conditions, so two profiles for the same app can take turns.

## On one screen

The profile button in the side bar lists the profiles, and **All pages** shows everything.

- **Switch profiles automatically** is on by default. Turn it off, and this screen changes only when you choose.
- **Keep this profile** locks the current one on this screen. Apps, buttons and automations can't change it.

**Switch profile**, from a button or an automation, puts a profile on until another app comes to the front or another profile's conditions are met. It can act on [the screens you choose](automations.md).

To take the button away from one screen, open that screen in **Settings → Devices** and turn off **Profile button**. The screen still switches by itself when your profiles say so.

To hold a screen to a single profile, choose **A profile** under **What this screen shows** instead. It then shows only the pages of that profile, without the button, and no app or automation switches it.

A switch waits for five seconds after a touch, and while a sheet or an agent's request is open.

## How DashHub finds the app in front

| Desktop | How DashHub finds the app in front |
| --- | --- |
| Windows | The Win32 foreground window and its monitor bounds. Windows reports each new window in front as it happens. |
| macOS | `lsappinfo` identifies the front app. Fullscreen uses the window's Accessibility attribute and requires the applicable System Events and Accessibility permissions. |
| Linux, X11 | `xprop` reads the active window and its fullscreen state, and `xprop -spy` reports each new active window as it happens. `xdotool` supports foreground detection as a fallback. |
| Linux, KDE Plasma on Wayland | A KWin script reports the active window and its fullscreen state as they change. |
| Linux, Sway and Hyprland | `swaymsg` and `hyprctl`. Sway's window events and Hyprland's event socket report focus and fullscreen changes as they happen. |
| Linux, GNOME on Wayland | The [Focused Window D-Bus](https://github.com/flexagoon/focused-window-dbus) extension reports the foreground app. Its current response omits fullscreen. |
| Other Wayland compositors | On-launch and manual profiles are available. |

Only Windows has been tried on a real desktop so far. The others are written from each tool's documented output and still need a real test.
