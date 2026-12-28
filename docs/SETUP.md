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
- macOS: it puts the app for your processor (Apple silicon or Intel) in Applications, or in `~/Applications` if your account can't write to Applications. It removes the download quarantine, so the first launch doesn't stop at Gatekeeper. If you have Homebrew, it asks about the optional tools: `ffmpeg` for videos, `brightness` for external monitors on an Intel Mac, and `nowplaying-cli` before macOS 15.4.
- Linux: it installs the `.deb` with apt, the `.rpm` with dnf or zypper, and the AppImage on other distributions. The AppImage goes in `~/.local/share/DashHub`, with a menu entry and a `dashhub` command in `~/.local/bin`, and the script offers to install the udev rule described in [LINUX.md](LINUX.md). Only x86_64 is built for Linux. If the package can't be installed, the script offers the AppImage instead. It then offers the tools DashHub uses and the optional ones. [LINUX.md](LINUX.md#install) lists the distributions and the tools.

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
| `--uninstall --purge` | `-Uninstall -Purge` | Also deletes your settings and pages, without asking |

## Uninstall

On Windows, in PowerShell:

```powershell
irm https://raw.githubusercontent.com/alexistb2904/DashHub/main/uninstall.ps1 | iex
```

On Linux or macOS, in a terminal:

```sh
curl -fsSL https://raw.githubusercontent.com/alexistb2904/DashHub/main/uninstall.sh | bash
```

It asks before removing DashHub, then whether to delete your data too (settings, pages, uploads). Your data stays unless you answer yes. `--yes`, `--purge` and `--dry-run` (`-Yes`, `-Purge`, `-DryRun` on Windows) work here too.

Uninstalling leaves the hooks DashHub added to your AI agents' settings (`~/.claude`, `~/.codex` and the others). Remove them first in **Editor → Extensions → AI agents**.

macOS builds are signed ad hoc for now, so macOS treats each update as a new app. If the keyboard and mouse actions stop working after an update, remove DashHub from **System Settings → Privacy & Security → Accessibility** and add it again.

## Download an installer yourself

Download the latest installer from the Releases page: `DashHub_x.y.z_x64-setup.exe` for Windows. It installs for your account only, without admin rights. Linux gets a `.deb`, a `.rpm` and an AppImage, set up as described in [LINUX.md](LINUX.md). A macOS build exists too, with fewer integrations.

On first launch, an assistant walks you through:

1. the language: the same as your system by default, or one you pick
2. where you want your widgets: on another screen, on this computer's own desktop, or on both. For another screen, you say which one: an Android phone or tablet, an iPhone or iPad, a Cast device, another browser, or a Stream Deck. With the desktop only, the setup skips what is about the screens (the style, the profiles, the pages, the connection), and DashHub still makes a few pages in case you add a screen later. The question about the desktop doesn't show where it isn't available: on a DashHub server, or on a Linux desktop that can't have widgets
3. the style: **Complete** or **Minimal**. Complete is selected at the start, with the DashHub theme. Minimal starts with a plain black theme and gives you a few pages with large items (the time, your apps, your music and its lyrics, your day, your AI agents, quick controls), and the setup skips the steps about the profiles and the pages. You can also turn on the automations that come with it
4. the theme, in both styles: twelve to choose from, then the colors, the corners and the navigation bar, with a live preview. Everything here is optional
5. on Linux and macOS, the permissions DashHub needs there
6. the apps you use. DashHub lists the programs on the PC and the services it knows. Each one you tick gets a button in the profiles you choose next, and its extension is turned on when there is one. The apps DashHub finds are ticked at the start: Discord, Steam, GitHub when Git is on the PC, and the game launchers you have. OBS and Streamlabs are left for you to tick. A launcher you don't have starts off. Everyday extensions such as Calendar, Websites, Weather, Reminders and Notes are ticked too
7. the profiles: simple ones with a few large tiles (Essentials, Just music, Quiet work, Just play), or more complete ones for gaming, streaming, Discord, work, your home and more. Point at one to see its real pages. Everyday is ticked at the start
8. more pages, if you want some, one theme at a time or all of them
9. the settings: the extensions your picks use and that still need something, such as a token or an address, then the others that are on. The step doesn't show when nothing is missing
10. the desktop, if you chose it: a small ready-made set of widgets, shown on your own wallpaper before anything changes, and the monitor to put it on. You can also start empty. See [DESKTOP.md](DESKTOP.md)
11. connecting the screen: a QR code and the address to open, then one button to allow the device when it shows up. If nothing shows up after 20 seconds, the assistant lists what usually stops it: another Wi-Fi, a typo in the address, or the Windows firewall

When the screen doesn't show up, check first that it is on the same network as the PC, and that this network is your own. On a guest, public or shared one (hotel, school, residence), devices use the same Wi-Fi but can't see each other: choose [Direct connection](#direct-connection), use your own router, or a USB cable for an Android device. A VPN on either side has the same effect. A Cast device that answers but shows nothing is often busy with Spotify, YouTube or another Cast.

Then check that Windows allowed DashHub on this network. Windows asks the first time DashHub starts. If you refused, open **Windows Security > Firewall & network protection > Allow an app through firewall** and tick `dashhub-server` for Private. If the network is set to Public, the screens can't reach the PC: set it to Private in **Settings > Network & internet**.

A screen needs a recent browser: Chrome or Edge 95, Firefox 121, Safari 15.4 (iOS or iPadOS 15.4). The Android app needs Android 5 or later.

The starter pages use the extensions you enabled. You can skip the app steps and connect them later in the editor's **Extensions** panel.

<img src="media/themes.webp" alt="The same DashHub page on two phones, dark on the left and light on the right" width="100%">

A theme sets the colors, the font, the corners, the buttons and the navigation bar, and you can edit all of it. The editor can have its own background, handy when the screens are pure black. In a color picker, **Transparent** removes the background of the tiles or of the page. If a theme's colors hide some text or blend two parts together, DashHub adjusts them just enough to keep everything readable. Turn off **Keep everything readable** in the theme to keep its exact colors on your screens. The editor itself always stays readable.

You can choose Light or Dark mode in **Settings → Appearance**, switch between them at set hours or with sunrise and sunset, or follow your PC's choice.

In **Settings → General**, **Restore default pages and profiles** rebuilds the starter pages for your current extensions, and keeps your connections and credentials. Whenever pages are replaced this way or by the assistant, DashHub keeps the ones you had: **Get my previous pages back** in the same place puts them back. An empty page or a template you never touched is not kept.

DashHub lives in the notification area. Closing the window doesn't stop it, so your screen keeps working. From the tray icon you can reopen the editor, start or stop casting, restart the server or quit. With several Cast devices, the menu lists each one, with a check mark while DashHub casts to it.

Your settings and pages are stored in `%APPDATA%\com.dashhub.desktop` on Windows, `~/.local/share/com.dashhub.desktop` on Linux and `~/Library/Application Support/com.dashhub.desktop` on macOS.

To uninstall DashHub on macOS, first turn off **Start DashHub when you sign in** in Settings, so it stops opening at login. Quit it from its menu bar icon, then drag it from Applications to the Trash. Your settings stay in `~/Library/Application Support/com.dashhub.desktop` until you delete that folder.

## Direct connection

On the Wi-Fi of a school, a hotel or an office, a phone and a PC often can't reach each other, even on the same network. **Direct connection** links them without it. Choose it in the setup, on the step that connects your screen, or later in **Settings → Devices**. There are three ways:

| Way | Works with | What happens |
| --- | --- | --- |
| **This PC makes a hotspot** | iPhone, iPad, Android (even 2.3 to 4.4) and anything with Wi-Fi | The PC creates its own Wi-Fi network. Scan one code to join it, then a second one to open DashHub |
| **The phone makes the hotspot** | The same devices, when the phone can share its connection | You turn on the hotspot of the phone and connect the PC to it. The PC then uses the phone's mobile data |
| **Bluetooth** | Android, with the DashHub Companion app | No Wi-Fi at all. Slower: fine for pages, buttons and music, too slow for cameras, videos and screen mirroring |

Before it turns the hotspot on, DashHub tells you what will change: people nearby see the name of the new network, your phone leaves its current Wi-Fi, and some schools and companies don't allow personal hotspots.

- **Windows:** DashHub turns on the mobile hotspot of Windows, with the name and password you already have there. Windows needs a network connection to start it, and stops it after about five minutes with no device on it. **Keep the hotspot on** makes DashHub turn it back on.
- **Linux:** DashHub uses NetworkManager. A Wi-Fi card usually can't stay on a Wi-Fi network and make a hotspot at the same time, so the PC leaves its Wi-Fi unless it has a cable. If your firewall blocks the page, allow DashHub's TCP port for the `DashHub direct` connection.
- **macOS:** an app can't turn on Internet Sharing, so DashHub opens the right settings and shows the steps. A Mac can't share the Wi-Fi it's using. Without a cable, use the phone's hotspot or Bluetooth.

A device on the hotspot still has to be allowed, like on any other network. A device with Android 2.3 to 4.4 joins the hotspot, then opens the address DashHub shows for it in its browser. It can't use Bluetooth. For Bluetooth, see [Connect over Bluetooth](ANDROID.md#connect-over-bluetooth).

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
