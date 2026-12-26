# Install and first launch

## One-line install

On Windows, paste this in a PowerShell window (a normal one, not "Run as administrator"):

```powershell
irm https://raw.githubusercontent.com/alexistb2904/DashHub/main/install.ps1 | iex
```

On Linux or macOS, paste this in a terminal:

```sh
curl -fsSL https://raw.githubusercontent.com/alexistb2904/DashHub/main/install.sh | bash
```

The script finds the latest release, checks the download against the release's SHA-256 checksums and installs DashHub for your account:

- Windows: it runs `DashHub_x.y.z_x64-setup.exe` silently, which installs in `%LOCALAPPDATA%\DashHub` without admin rights.
- macOS: it puts the app for your processor (Apple silicon or Intel) in Applications, or in `~/Applications` if your account can't write to Applications. It removes the download quarantine, so the first launch doesn't stop at Gatekeeper.
- Linux: it installs the `.deb` with apt, the `.rpm` with dnf or zypper, and the AppImage on other distributions. The AppImage goes in `~/.local/share/DashHub`, with a menu entry and a `dashhub` command in `~/.local/bin`, and the script offers to install the udev rule described in [LINUX.md](LINUX.md). Only x86_64 is built for Linux.

Run the same command again to update or repair DashHub. If DashHub is running, the script closes it, installs over it and starts it again. Your settings and pages stay.

Run it as yourself, without sudo and not as administrator. On Linux the script asks for sudo itself when apt, dnf or the udev rule needs it.

Options go after `bash -s --` on Linux and macOS, and after the script block on Windows:

```sh
curl -fsSL https://raw.githubusercontent.com/alexistb2904/DashHub/main/install.sh | bash -s -- --version 0.3.6
```

```powershell
& ([scriptblock]::Create((irm https://raw.githubusercontent.com/alexistb2904/DashHub/main/install.ps1))) -Version 0.3.6
```

| Linux and macOS | Windows | What it does |
| --- | --- | --- |
| `--version 0.3.6` | `-Version 0.3.6` | Installs that release instead of the latest |
| `--yes` | `-Yes` | Takes the default answer to every question |
| `--dry-run` | `-DryRun` | Downloads and checks everything, changes nothing |
| `--no-start` | `-NoStart` | Doesn't start DashHub at the end |
| `--format deb`, `rpm` or `appimage` | | Linux only: the package to install. By default the script keeps the one already installed |
| `--uninstall` | `-Uninstall` | Removes DashHub and its start-at-login entry |
| `--uninstall --purge` | `-Uninstall -Purge` | Also deletes your settings and pages |

Uninstalling leaves the hooks DashHub added to your AI agents' settings (`~/.claude`, `~/.codex` and the others). Remove them first in **Editor → Extensions → AI agents**.

macOS builds are signed ad hoc for now, so macOS treats each update as a new app. If the keyboard and mouse actions stop working after an update, remove DashHub from **System Settings → Privacy & Security → Accessibility** and add it again.

## Download an installer yourself

Download the latest installer from the Releases page: `DashHub_x.y.z_x64-setup.exe` for Windows. It installs for your account only, without admin rights. Linux gets a `.deb`, a `.rpm` and an AppImage, set up as described in [LINUX.md](LINUX.md). A macOS build exists too, with fewer integrations.

On first launch, an assistant walks you through:

1. the language: the same as your system by default, or one you pick
2. the look: a theme, the colors, the corners and the navigation bar, with a live preview. Everything here is optional
3. on Linux and macOS, the permissions DashHub needs there
4. your screen: an Android phone or tablet, an iPhone or iPad, a Cast device, another browser, or a Stream Deck
5. the apps you use. DashHub lists the programs on the PC and the services it knows. Each one you tick gets a button in the profiles you choose next, and its extension is turned on when there is one
6. the profiles: simple ones with a few large tiles (Essentials, Just music, Quiet work, Just play), or more complete ones for gaming, streaming, Discord, work, your home and more. Essentials is ticked at the start, and the few settings a pick needs are asked right there
7. more pages, if you want some
8. connecting the screen: a QR code and the address to open, then one button to allow the device when it shows up. If nothing shows up after 20 seconds, the assistant lists what usually stops it: another Wi-Fi, a typo in the address, or the Windows firewall

When the screen doesn't show up, check that Windows allowed DashHub on this network. Windows asks the first time DashHub starts. If you refused, open **Windows Security > Firewall & network protection > Allow an app through firewall** and tick `dashhub-server` for Private. If the network is set to Public, the screens can't reach the PC: set it to Private in **Settings > Network & internet**.

A screen needs a recent browser: Chrome or Edge 95, Firefox 121, Safari 17 (iOS or iPadOS 17). The Android app needs Android 5 or later.

The starter pages use the extensions you enabled. You can skip the app steps and connect them later in the editor's **Extensions** panel.

<img src="media/themes.webp" alt="The same DashHub page split in two: dark on the left, light on the right" width="100%">

A theme sets the colors, the font, the corners, the buttons and the navigation bar, and you can edit all of it. The editor can have its own background, handy when the screens are pure black. In a color picker, **Transparent** removes the background of the tiles or of the page. If a theme's colors hide some text or blend two parts together, DashHub adjusts them just enough to keep everything readable. Turn off **Keep everything readable** in the theme to keep its exact colors on your screens. The editor itself always stays readable.

You can choose Light or Dark mode in **Settings → Appearance**, switch between them at set hours or with sunrise and sunset, or follow your PC's choice.

In **Settings → General**, **Restore default pages and profiles** rebuilds the starter pages for your current extensions, and keeps your connections and credentials. Whenever pages are replaced this way or by the assistant, DashHub keeps the ones you had: **Get my previous pages back** in the same place puts them back. An empty page or a template you never touched is not kept.

DashHub lives in the notification area. Closing the window doesn't stop it, so your screen keeps working. From the tray icon you can reopen the editor, start or stop casting, restart the server or quit. With several Cast devices, the menu lists each one, with a check mark while DashHub casts to it.

Your settings and pages are stored in `%APPDATA%\com.dashhub.desktop` on Windows, `~/.local/share/com.dashhub.desktop` on Linux and `~/Library/Application Support/com.dashhub.desktop` on macOS.

To uninstall DashHub on macOS, first turn off **Start DashHub when you sign in** in Settings, so it stops opening at login. Quit it from its menu bar icon, then drag it from Applications to the Trash. Your settings stay in `~/Library/Application Support/com.dashhub.desktop` until you delete that folder.

## Platforms

| Feature | Windows | Linux | macOS |
| --- | --- | --- | --- |
| Hub, pages, editor, weather, API requests, Discord, AI agents | yes | yes | yes (agent/Discord integration needs testing) |
| App actions, keyboard, mouse, system sound, clipboard | yes | yes | yes, with sound device switching (Accessibility, sometimes Automation) |
| Now playing | system | MPRIS | opt-in: any app with the Now Playing helper or nowplaying-cli, else Apple Music and Spotify; media keys |
| Notifications | desktop and extensions | desktop and extensions | extensions, plus desktop once **Show the Mac's notifications** is on (Full Disk Access) |
| Batteries | Bluetooth and supported devices | UPower and supported devices | MacBook, Bluetooth devices and AirPods, game controllers, Logitech and DualSense (best effort) |
| SteelSeries | Sonar, through SteelSeries GG | Arctis headsets, through Arctis Sound Manager or directly | not supported |

On Linux, see [LINUX.md](LINUX.md). On macOS, see [MACOS.md](MACOS.md) for permissions, limitations and the validation checklist. The new native macOS backend must pass CI and manual testing before release.
