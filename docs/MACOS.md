# DashHub on macOS

The macOS backend runs the same Python server as Windows and Linux. The native parts are new and have only run in CI and on a few Macs: check the CI jobs and the checklist below before publishing a release.

## What works

- Editor, hub, profiles, sequences, automations, extensions, HTTP API and network access controls are shared with Windows and Linux.
- Computer actions keep the `windows.*` IDs: app picker and icons, open/quit apps, open files and websites, user-level commands, volume and mute, microphone mute, sound device switching, screen sleep, sleep, lock, screenshot shortcut, close window, show desktop, Activity Monitor, Finder, System Settings, shut down/restart/log out and empty Trash. Power and Trash actions may need Automation permission or an OS confirmation.
- Keyboard and mouse actions post Quartz events and need Accessibility. `cmd`, `command`, `win` and `super` mean Command; `ctrl` stays Control. Shortcuts follow the active keyboard layout (TIS/UCKeyTranslate), AZERTY and QWERTZ included; with no Unicode layout, ANSI key codes are used. IMEs, unusual layouts and physical keyboards need manual testing. Text is typed as Unicode events.
- Keyboard and mouse triggers (**A shortcut is pressed**, **A mouse button is clicked**) use a listen-only event tap, created only when Accessibility is granted so macOS shows no prompt of its own. Volume and media keys cannot be triggers. Not run on a Mac yet.
- Clipboard: text, images and file URLs through NSPasteboard. Reading and watching stay opt-in; view-only screens never receive the content.
- Batteries: the MacBook battery, Bluetooth HID devices that report a level in IORegistry (Magic Mouse, Keyboard, Trackpad), AirPods and other headphones listed by `system_profiler SPBluetoothDataType` (read at most once a minute, in the background; the lowest bud is shown, the case is left out), game controllers through Apple's GameController framework, Logitech G HUB and DualSense over HID (both need device testing).
- System metrics: CPU, memory, disk, network and swap. GPU load comes from IORegistry performance counters when the driver publishes them; shared GPU memory is shown as such and no dedicated VRAM figure is made up. CPU and GPU temperatures come from the SMC (see below).
- Notifications show DashHub's own banners and, once **Show the Mac's notifications** is on and DashHub has Full Disk Access, the Mac's own ones. They are read from Notification Center's database, read-only, only when the database file changes, and a tap can open the app that sent them.
- Sleep and wake use NSWorkspace notifications to recover Cast, and a shutdown counts as sleep, as on Linux. Discord IPC discovery searches the macOS temporary folders.
- The soundboard plays through AVFoundation, loaded from the system at run time. **The PC's microphone** means the default input when it is also an output, as a loopback device such as BlackHole is, so the apps that record it hear the sound. Any other output can be picked by name. MP3, WAV, AAC, M4A and FLAC play, OGG and Opus don't.
- The radio streams through AVFoundation too, so no player has to be installed. AVPlayer only moves forward while the main run loop turns, which the server does a few times a second while a station plays.
- The microphone and camera sensors name the apps recording audio, from CoreAudio's process list on macOS 14 and later (a helper process counts as the app it works for, so a browser call shows the browser). macOS doesn't say which app holds a camera, only that one is on, through CoreMediaIO. During a call, the meetings extension takes a camera that is on as the call's. Neither reading needs the microphone or camera permission.
- Brightness drives built-in screens and Apple displays through Apple's own DisplayServices, and external screens on Apple silicon over DDC/CI through the display controller's I2C service, with no extra tool. External screens on an Intel Mac still need the Homebrew `brightness` command.
- Fan speeds come from the SMC (`FNum` and `F<n>Ac`), as `system.fan_rpm`, for automations.
- Bluetooth turns on and off through the same IOBluetooth switch System Settings uses. `blueutil` is only a fallback.
- **Run as administrator** asks for the password through macOS's own prompt each time the command runs. **Lock** locks the screen at once, without sending a shortcut.
- Media keys from the keyboard extension work without the music extension, except stop, which has no Mac key.
- The presentation remote reads the slide number and speaker notes of Keynote and PowerPoint slide shows through Apple events, in the server's own process and only while the app runs. macOS asks once for Automation.
- The game library lists the games GOG Galaxy installed, from Galaxy's own database, and starts their app.
- With no language set, DashHub follows the Mac's preferred languages, also when it starts from the Finder.

### Volume, mute and sound devices

Volume and mute of the default output, and the gain of the default input, are read and set in-process through CoreAudio (ctypes against the public CoreAudio and CoreFoundation frameworks). The server reads the virtual main volume first (the level shown in the menu bar), then the main element, then the average of the left and right channels; a write to separate channels keeps their balance.

AppleScript (`osascript`) is only a fallback for an output CoreAudio cannot read, such as a display's own volume over HDMI. Every `osascript` launch registers a client with WindowServer, and launching one every couple of seconds for days leaks WindowServer Mach ports until the session ends. The fallback therefore runs at most every 10 seconds; after a reading that returns nothing it waits 20 s, 40 s and so on, up to 5 minutes. Choosing another device starts over at once.

The microphone action sets the input gain to zero and restores it, as before. An input with a mute switch but no gain uses the switch. Neither is a hardware privacy switch.

The "Switch the sound device" action (`windows.audio_device`) lists outputs and inputs with their CoreAudio names and stores the device UID, which stays the same across reboots. An input is stored as `in:<UID>`, because a USB headset is often one CoreAudio device with both directions. The second-device option toggles between two devices, as on Windows and Linux.

### Now Playing and media keys

Now Playing is opt-in (enable the Now Playing extension). The server asks these sources in order and uses the first that answers:

1. The system Now Playing helper, if "Read Now Playing from every app" is on in the extension's settings. It shows what any app is playing, browsers and Podcasts included, and controls it. See below.
2. [`nowplaying-cli`](https://github.com/kirtan-shah/nowplaying-cli), if you installed it (`brew install nowplaying-cli`). DashHub looks for it on PATH, in `/opt/homebrew/bin` and in `/usr/local/bin`, reads `get-raw` (or `get title artist ...` on older versions) and sends `togglePlayPause`, `next`, `previous`, `pause` and `seek`. DashHub never installs or downloads it; the one-line installer offers it before macOS 15.4. On recent macOS versions it may return nothing; DashHub then moves on.
3. AppleScript for the running Apple Music and Spotify apps (Automation permission). Stop becomes pause on Spotify. When Now Playing gives Music or Spotify without a usable position, which is common since macOS 15.4, the app's own AppleScript reading is used for the position.
4. When nothing above finds a player, play/pause, next and previous are sent as system media keys (NX_KEYTYPE_PLAY, NEXT and PREVIOUS through `NSEvent` system-defined events and `CGEventPost`). This needs Accessibility and works with whatever app macOS routes media keys to. If no app owns Now Playing, macOS may open Apple Music on play, exactly as the keyboard key does. Seek and stop have no media key.

Artwork comes from the Now Playing source when it has one, else from Apple Music's scripting dictionary or Spotify's HTTPS CDN.

#### System Now Playing helper

Since macOS 15.4, MediaRemote, the private framework behind Control Center's Now Playing, only answers processes signed by Apple. The helper (`plugins/media/native/DashHubMedia.m`) is a small Foundation-only library that the build compiles to `libDashHubMedia.dylib`. When the setting is on, the server starts `/usr/bin/perl`, which is signed by Apple, loads the library with DynaLoader and runs it. The helper subscribes to MediaRemote change notifications, answers JSON lines on stdin/stdout and exits when DashHub closes its stdin. It links no AppKit, so it opens no WindowServer connection.

It is off by default because it uses a private API that a macOS update can change or close. If the library is missing, Perl cannot load it, MediaRemote refuses, or the helper does not answer within 2 seconds, DashHub falls back to `nowplaying-cli`, then AppleScript, and does not start the helper again: after a refusal, until DashHub restarts or the setting is turned off and on; after a crash or timeout, for a pause that grows from 2 seconds to a minute.

The PyInstaller spec builds the library on macOS with the Xcode command line tools and ships it in the server bundle. From a source checkout, build it once with `python plugins/media/mediaremote.py build`. The macOS CI job builds it, runs it once (`mediaremote.py smoke`) and checks that the DMG contains it for the right architecture.

### Temperatures

CPU and GPU temperatures and fan speeds are read from the System Management Controller through its IOKit user client, without root. On Apple silicon the CPU value is the average of the `Tp*`, `Te*` and `Ts*` float keys (the `Ts?P` keys do not follow the load) and the GPU value the average of the `Tg*` keys; macOS 14 and later expose them. Intel Macs use the fixed-point `TC0P`/`TC0D`... and `TG0P`/`TG0D` keys. Sensors that read 10 °C or less, or above 150 °C, are ignored. Apple documents neither the keys nor the user client, so a Mac that exposes none simply shows no temperature. After a failure the SMC is opened again at most once a minute. The GPU temperature is attached to the GPU card only on a Mac with a single GPU.

## Not available on macOS

- SteelSeries Sonar and Voicemeeter: both are Windows-only programs with Windows-only APIs. The Linux Arctis mixer is also left out.
- Wallpaper Engine: it does not exist on macOS, so the extension does not load there.
- **Keep a window on top**: macOS doesn't let an app keep another app's window on top.
- Per-app volume: macOS has no per-app volume API. It needs either Core Audio process taps (macOS 14.2 and later), which means a dedicated audio engine with device switching and safe restoration, or a virtual audio driver. Both are large projects; neither is started, and none should ship without an explicit opt-in and real-device testing. FineTune (process taps) and Background Music (driver) are reference designs, not dependencies.
- Claude account usage when the credentials live only in the Keychain: DashHub does not read the Keychain.
- Hibernate: macOS chooses on its own when to hibernate, and changing that needs root.

## Permissions

On first launch the macOS onboarding step explains each permission, requests Accessibility explicitly and can request Music/Spotify Automation while the target app is open. It checks Accessibility for real and links to the System Settings panes. Network access is checked in the screen discovery step, not inferred from the TCC database. Reopen the guide from Editor > Settings > macOS permissions; your layout stays. Grant only what the features you use need:

- Local Network: device discovery and Cast.
- Accessibility: keyboard and mouse events, media keys, moving windows and restoring layouts, some other window actions and the keyboard and mouse triggers. If a trigger still reports that DashHub cannot listen, also allow DashHub under Input Monitoring.
- Automation: Apple Music/Spotify and System Events/Finder commands, when macOS asks.
- Screen & System Audio Recording: lets Dynamic lyrics react to local playback on macOS 13 or later. Restart DashHub after granting it. Timed lyrics still drive the animation without it.
- The same permission, and Microphone if you add one, for the **Clips** extension. The recorder is a separate program, `dashhub-clip`, written with ScreenCaptureKit and VideoToolbox. It has been compiled for both architectures but still needs testing on real Macs.
- Full Disk Access: only for **Show the Mac's notifications**.
- Bluetooth: when DashHub switches Bluetooth, or when you turn on the Bluetooth connection for an Android device. That connection goes through IOBluetooth in a separate process, and still needs testing on a real Mac.

DashHub or its bundled server may appear as the requesting process. The app never modifies TCC, grants itself access or asks for sudo. A denied permission produces an error and the action is not run.

### Signing and Accessibility across updates

macOS ties the Accessibility permission to the app's designated requirement. An ad hoc signature makes that requirement a hash of the build, so each update asks for Accessibility again. With DashHub's own certificate, every release has the requirement `identifier "com.dashhub.desktop"` plus that certificate, and the permission carries over.

What the owner has to do, once:

1. Run `tools/release/make-macos-signing-cert.sh --set-secrets` (needs OpenSSL and the GitHub CLI), or run it without `--set-secrets` and add the two repository secrets by hand: `MACOS_SIGNING_P12_BASE64` (the `.p12` file in base64) and `MACOS_SIGNING_P12_PASSWORD`. The certificate is self-signed, for code signing only, and valid for 30 years.
2. Keep the `.p12` and its password in a password manager. Never make a new certificate without need: a new one makes every user grant Accessibility again.

With the secrets set, `release.yml` imports the certificate into a temporary keychain, signs the bundled server's Mach-O files with it (no hardened runtime, since a certificate without an Apple team would make library validation refuse the Python extension modules), lets Tauri sign the app with it, checks the designated requirement and deletes the keychain. Without the secrets the release stays ad hoc signed, with a warning in the log.

This certificate is not an Apple Developer ID, so Gatekeeper still blocks the first launch of a downloaded copy until the user clicks Open Anyway (the install script removes the quarantine flag). Users upgrading from an ad hoc build grant Accessibility once more; later updates keep it. Notarization still needs a paid Developer ID (`APPLE_*` secrets in `release.yml`).

## Testing

The shared `test.yml` workflow runs all server and extension tests, Chromium UI tests and dependency checks on Ubuntu, Windows, macOS ARM and Intel. Two files cover macOS: `apps/server/tests/platform/test_macos_parsers.py` runs CoreAudio, SMC, `nowplaying-cli`, the Now Playing helper protocol and `system_profiler` parsing against fakes on every OS; `apps/server/tests/platform/test_macos.py`, the native part (input, permissions, clipboard, audio actions with a mocked CoreAudio, media backends with mocked players), runs on macOS only and never changes the volume, the default device or the clipboard.

`test-macos.yml` runs on Apple silicon and Intel runners: WebKit UI tests, the native tests, on Apple silicon a soundboard and microphone check through a BlackHole loopback device installed on the runner only, the Now Playing helper build and smoke run, the PyInstaller server and its startup, Rust compilation and an ad hoc signed DMG whose architecture and contents are checked. It publishes nothing.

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
- [ ] Internal notifications, agent hooks/approvals/timeouts, Logitech and DualSense batteries.
- [ ] Updater from the previous release: Accessibility is kept when both releases carry the DashHub certificate. Gatekeeper with the real distribution signature.

The release workflow builds separate Apple silicon (aarch64) and Intel (x64) DMGs and signed updater archives. Both must pass the native build and smoke tests before a release is published.

## Dependencies

The only runtime dependency family added for macOS is PyObjC (Cocoa, Quartz, ApplicationServices and GameController bindings), installed on macOS only. CoreAudio, CoreFoundation, CoreMediaIO and IOKit are called through the standard library's ctypes. AVFoundation is loaded from the system with PyObjC's `loadBundle`, so no extra binding ships. DisplayServices, IOAVService, `IOBluetoothPreference*`, `SACLockScreenImmediate` and `responsibility_get_pid_responsible_for_pid` are undocumented: each is looked up at run time, and DashHub falls back to the previous behaviour when one is missing. The Now Playing helper is compiled from source in this repository and runs in the system Perl. `nowplaying-cli` is optional, installed by the user, and never downloaded by DashHub. No Rust or JS runtime package was added. psutil, Pillow and hidapi are unchanged.

Before adopting a new dependency, check its maintenance history, recent releases, adoption, license, OS and Python support, security advisories and native CI coverage. A recent one-off repository is not adopted just because it fills a gap, and stars are no security guarantee. Prefer the standard library and public platform APIs, and record the source and the reason for any exception before merging.

- PyObjC: https://github.com/ronaldoussoren/pyobjc (bindings, actively maintained)
- Stats: https://github.com/exelban/stats (GPU and Bluetooth reference; not installed or vendored; driver keys may change)
- FineTune: https://github.com/ronitsingh10/FineTune (per-app audio with process taps; reference only)
- Background Music: https://github.com/kyleneideck/BackgroundMusic (audio driver design; reference only, its licence and invasive install need a separate review)
