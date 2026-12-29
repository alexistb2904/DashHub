---
title: Desktop widgets
description: Put DashHub widgets on the desktop of your computer, above the wallpaper, and what they cost.
order: 170
---

# Desktop widgets

DashHub can put its widgets on the desktop of the computer it runs on, above the wallpaper and behind every window, or on top of them if you want. They are the widgets of your screens, live and clickable, and you place them with the same editor. Each monitor has its own layout.

It works on Windows, macOS and Linux with the desktop app. On Linux, it needs an X11 session, or KDE Plasma, Sway or Hyprland on Wayland with the gtk-layer-shell library. GNOME on Wayland doesn't let an app do it. A DashHub server (Docker, NAS) has no desktop to draw on, so the editor doesn't offer it there. [Desktop widgets internals](../development/desktop-widgets-internals.md) says what was tested on each system.

## Set it up

1. Open the settings, pick Desktop widgets, and turn on "Show the widgets on the desktop". "Turn on", in the Desktop section of the editor, does the same.
2. Pick Desktop in the switch at the top of the editor, next to Screens.
3. Choose a monitor. The preview shows its real wallpaper, its size, and the area taken by the taskbar, the Dock, the menu bar or the panels.
4. Drag widgets from the library. Drag an item to move it, and pull an edge or a corner to resize it.

The widgets appear on the desktop as you place them. They stay when you close the editor, as long as DashHub runs, and they come back when it starts.

If you use Wallpaper Engine, turn on its extension: the preview then shows the wallpaper it draws. See [Wallpaper Engine](../integrations/wallpaper-engine.md).

If DashHub can't read a wallpaper, the preview has a plain background and you can pick a picture for it. That picture and the wallpaper are only served to the editor on this computer.

### The grid

Widgets line up on a grid of 64 pixels, half a button of your screens. The settings offer 8, 16, 32, 64 and 128 pixels, or no grid. Hold Alt while you drag to place a widget freely. The arrow keys move an item by one step, and by one pixel with Alt.

### Several widgets at once

Drag over an empty area of the preview to select every widget the frame touches. Drag one of them to move them all, or pull a corner of the frame to resize them all. Shift or Ctrl (Cmd on a Mac) and a click adds or removes a widget, and Ctrl+A (Cmd+A) takes them all. Duplicate, Delete and the arrow keys act on the whole selection. The panel on the right shows the appearance settings they have in common: a new background, text size or color goes to every selected widget at once.

### Ready-made pages

"Add pages from the catalogue" puts a whole page on the monitor, small, from the top right corner. Its widgets move together, and the corners of the frame resize them all. "Separate the widgets" makes them independent.

### Without a background

In the Appearance of a widget, pick the checkered swatch of the background color, or set Opacity to Transparent, to keep only its content on the wallpaper. For lyrics, "Hide the source of the lyrics" removes the line that names the site they come from.

### Always on top

Turn on "Always on top" in the settings of a widget to keep it above your other windows. The other widgets stay behind them. A click on it doesn't take the keyboard from the app you are in.

**Clicks**, right below, says what a click on that widget does:

- **Clickable**: the widget takes it.
- **Clickable at times**: it takes it only while a condition is true. The condition starts as "the desktop of this monitor is visible", and you can pick any other one.
- **Not clickable**: the click goes to the window under it.

The condition is checked as often as the widgets get new values, every second unless you change it in the settings.

### Only with a game or an app

To show a widget only while a game runs, select it, open **Conditional display** and click **With an app in front**. Pick the game, then choose **is open**, which stays true while the game is in the background, or **is in front**.

### Show, hide or move a widget with an action

**Show, hide or move a desktop widget** is an action for a button, a sequence or an automation. It can show the widget at another place, on top of the windows or behind them, hide it, do one then the other each time, make it clickable or let clicks go through it, or put it back to its settings. For example, one automation starts when a game is open and shows the timer on top, at 20 pixels from the left and the top. A second one starts when the game is not open and puts the timer back to its settings.

The action doesn't change the settings of the widget, and the change stays after a restart. The panel of the widget says so, with a button to put it back. Moving the widget in the editor, or changing "Always on top", also puts it back.

Over a game on Windows, choose borderless or windowed mode in the settings of the game: nothing shows over a game in exclusive full screen. "Hide while a full screen app is open" also hides these widgets. On Linux, a full screen app covers them. On a Mac, they stay above it.

### Variables of each monitor

They are in the **Monitors** group of the variable list. Use them in a condition, an automation or a text. They cover every monitor, even one without a widget. In a file, their name starts with `windows_desktops.` and the name of the monitor.

| Variable | What it says |
| --- | --- |
| Desktop visible (`visible`) | Whether some of the desktop shows between the windows |
| Open windows (`windows`) | How many windows are open there, minimized ones left out. 0 means you only see the desktop |
| Active window is here (`focused`) | Whether the window you are using is on this monitor. After a click on the desktop, it is false on every monitor |
| App in front (`app`) | The app of the window in front on this monitor |

On a Mac, they need the Accessibility permission. On GNOME, they need the Window Calls extension.

### With the assistant

Ask the assistant of the editor to add or change widgets on the desktop, for example "put a clock at the top right of my desktop". It sees each monitor and its size.

### The accent color

The desktop follows the accent color of your theme. Pick another one in the Desktop widgets settings and it stays, even when you change the theme. "Synced with the theme" goes back to the color of the theme.

### Desktop icons

A widget covers the desktop icons under it, as Rainmeter does. Everywhere else your icons, the right click, the double click and the selection by dragging work as before.

### Monitors

A monitor that is unplugged keeps its layout and gets it back when it returns. DashHub knows it by its own identity, not by its number. A monitor plugged in through another port, with the same model name, takes the layout of the one that is gone. When the size of a monitor changes, the widgets move and change size with it.

## What it costs

Widgets that are always on top use a second page on their monitor, so more memory, and they never rest while the session is open. With none, nothing is added.

Widgets that nobody can see do nothing. When your windows cover all the widgets of a monitor, DashHub stops drawing them, cuts their connection and suspends their page. They come back as soon as one shows. The same happens while the session is locked on Windows. Each monitor rests on its own: a full screen app on one leaves the widgets of the others running. This is always on, there is nothing to turn on.

These settings are for the rest of the time:

| Setting | What it does | Default |
| --- | --- | --- |
| Update the values | How often new values reach the widgets: in real time, or every 1, 2, 5 or 10 seconds. For three seconds after a click, everything is live | Every second |
| Animations | Fades and movements inside the widgets | On |
| Animation smoothness | The most frames per second a widget draws by itself: 15, 30, 60 or as fast as the monitor. Custom HTML widgets run in their own sandbox and are not limited | 60 |
| Pictures | Light covers and photos are half as wide | Sharp |
| Hide while a full screen app is open | Takes the widgets off every monitor during a game, a film or a presentation. Windows only | Off |

The resolution of the page itself is always the one of the monitor. The web engine has no way to lower it.
