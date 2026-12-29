# Desktop widgets

DashHub can put its widgets on the desktop of the computer it runs on, above the wallpaper and behind every window. They are the widgets of your screens, live and clickable, and you place them with the same editor. Each monitor has its own layout.

It works on Windows, macOS and Linux with the desktop app. A DashHub server (Docker, NAS) has no desktop to draw on, so the editor doesn't offer it there. The table at the end says what was tested on each system.

## Set it up

1. Open the settings, pick Desktop widgets, and turn on "Show the widgets on the desktop". The button in the Desktop section of the editor does the same.
2. Pick Desktop in the switch at the top of the editor, next to Screens.
3. Choose a monitor. The preview shows its real wallpaper, its size, and the area taken by the taskbar, the Dock, the menu bar or the panels.
4. Drag widgets from the library. Drag an item to move it, and pull an edge or a corner to resize it.

The widgets appear on the desktop as you place them. They stay when you close the editor, as long as DashHub runs, and they come back when it starts.

If you use Wallpaper Engine, turn on its extension: the preview then shows the wallpaper it draws. See [Wallpaper Engine](INTEGRATIONS.md#wallpaper-engine).

If DashHub can't read a wallpaper, the preview has a plain background and you can pick a picture for it. That picture and the wallpaper are only served to the editor on this computer.

### The grid

Widgets line up on a grid of 64 pixels, half a button of your screens. The settings offer 8, 16, 32, 64 and 128 pixels, or no grid. Hold Alt while you drag to place a widget freely. The arrow keys move an item by one step, and by one pixel with Alt.

### Several widgets at once

Drag over an empty area of the preview to select every widget the frame touches. Drag one of them to move them all, or pull a corner of the frame to resize them all. Shift or Ctrl and a click adds or removes a widget, and Ctrl+A takes them all. Duplicate, Delete and the arrow keys act on the whole selection. The panel on the right shows the appearance settings they have in common: a new background, text size or color goes to every selected widget at once.

### Ready-made pages

"Add pages from the catalogue" puts a whole page on the monitor, small, from the top right corner. Its widgets move together, and the corners of the frame resize them all. "Separate the widgets" makes them independent.

### Without a background

In the Appearance of a widget, pick the checkered swatch of the background color, or set Opacity to Transparent, to keep only its content on the wallpaper. For lyrics, "Hide the source of the lyrics" removes the line that names the site they come from.

### With the assistant

Ask the assistant of the editor to add or change widgets on the desktop, for example "put a clock at the top right of my desktop". It sees each monitor and its size.

### The accent color

The desktop follows the accent color of your theme. Pick another one in the Desktop widgets settings and it stays, even when you change the theme. "Synced with the theme" goes back to the color of the theme.

### Desktop icons

A widget covers the desktop icons under it, as Rainmeter does. Everywhere else your icons, the right click, the double click and the selection by dragging work as before.

### Monitors

A monitor that is unplugged keeps its layout and gets it back when it returns. DashHub knows it by its own identity, not by its number. A monitor plugged in through another port, with the same model name, takes the layout of the one that is gone. When the size of a monitor changes, the widgets move and shrink to stay on it.

## What it costs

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

### One window per monitor

Two ways of drawing the widgets were measured on Windows 11, with a test page that changes every second and nothing covering it. The monitors were 2560 × 1440 and 1920 × 1080. Memory is the private memory of all the processes, the processor is in percent of one core.

| Widgets | Monitors | One window per monitor | One window per widget |
| --- | --- | --- | --- |
| 1 | 1 | 195 MB, CPU 0.3 %, GPU 0.03 % | 162 MB, CPU 0.1 %, GPU 0.02 % |
| 5 | 1 | 198 MB, CPU 0.1 %, GPU 0.02 % | 267 MB, CPU 0.4 %, GPU 0.08 % |
| 15 | 1 | 206 MB, CPU 0.1 %, GPU 0.04 % | 547 MB, CPU 5.6 %, GPU 0.24 % |
| 1 | 2 | 246 MB, CPU 0.1 %, GPU 0.04 % | 188 MB, CPU 1.3 %, GPU 0.03 % |
| 5 | 2 | 255 MB, CPU 0.4 %, GPU 0.04 % | 404 MB, CPU 2.1 %, GPU 0.15 % |
| 15 | 2 | 276 MB, CPU 0.9 %, GPU 0.10 % | 931 MB, CPU 6.3 %, GPU 0.46 % |

DashHub uses one window per monitor. A window per widget only wins with a single widget, and its cost grows with each one. The real app, with five widgets on two monitors and one of them covered, used 0.3 % of one core and about 340 MB in a debug build. Suspending a page brings its processor use to zero but does not give its private memory back.

## How it works

The server decides what goes where. It keeps one page per monitor under `desktop` in `deck.json`, apart from the pages of the screens, so a screen or an older DashHub never receives them. The options are under `desktop` in `settings.json`. The app opens a transparent window for each monitor that has widgets, on the address the server gives it (`/desktop?page=…`), and limits it to the rectangles the page reports. These windows can't call the app, like every page the server serves.

Desktop pages are left out of the profiles: changing profile changes the screens only.

Each system has one file in `apps/desktop/src-tauri/src/desktop/`:

- **Windows**: an ordinary window kept right above the desktop and cut to its widgets with `SetWindowRgn`. It is never attached to Explorer's own windows and no mouse hook is used.
- **macOS**: a borderless panel one level above the desktop icons, on every Space. It takes the mouse only while the pointer is over a widget.
- **Linux on X11**: a window kept below the others and cut to its widgets.
- **Linux on Wayland**: a surface of the bottom layer, through `gtk-layer-shell`. It works where the desktop supports layers: KDE Plasma, Sway, Hyprland. DashHub starts without the library, and the editor says that it is missing.

GNOME on Wayland doesn't let an app put anything on the desktop. The editor says so. Log in with an X11 session to use the widgets there.

## What was tested

"Ran" means that the real app did it on that system. "Test desktop" is a virtual display (Xvfb with openbox, headless sway) in Ubuntu 24.04 under WSL: the real app ran there, without a real monitor, mouse or graphics card. "KDE VM" is Fedora 44 with Plasma on Wayland in VirtualBox, with one monitor and no graphics card. X11 went through XWayland there.

| Area | Windows 11 | macOS | Linux |
| --- | --- | --- | --- |
| Compiles | Yes | Types checked only, never built or run on a Mac | Yes |
| Widgets on two monitors, transparent background | Ran, both at 100 % | Not tested | Test desktop, X11 and sway |
| Clicks go to Explorer outside of the widgets | Ran, checked with the window under the pointer | Not tested | Not tested |
| Covered widgets rest, then come back whole | Ran | Not tested | KDE VM, Wayland and X11. Test desktop, X11 and sway |
| Server restarted, on the same port and on a new one | Ran | Not tested | Not tested |
| Explorer restart, change of display | Simulated with the messages Windows sends | Does not apply | Not tested |
| Hidden during a full screen app | Ran, with a test window | Does not apply | Does not apply |
| Wallpaper in the preview | Ran | Not tested | Sway on the test desktop. Only the parsers for GNOME and KDE |
| A monitor that goes and comes back, new resolution | Automated test of the layout | The same | The same |
| Widgets stay behind a file manager that opens | Ran, with a window like the one Explorer makes | Not tested | KDE VM |
| Windows 10, Hyprland, Cinnamon, XFCE | Not tested | | Not tested |

### Checklist for a real machine

1. Click, double click and right click an icon that no widget covers. Drag a selection on an empty area.
2. Show the desktop (Win+D), then open a window again. The widgets stay on the desktop and go back behind the window.
3. Alt+Tab, Task View, Mission Control, Cmd+Tab: no DashHub widget window appears.
4. Restart Explorer from the Task Manager. The widgets come back.
5. Two monitors with different scaling: the widgets have the right size on both, and clicks land where they should.
6. Unplug a monitor, plug it back. Its layout returns.
7. Put the computer to sleep, wake it. Lock the session, unlock it.
8. Start a full screen game, with and without "Hide while a full screen app is open".
9. Click a text field in a widget and type. Then click a window and type there.
