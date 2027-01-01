# DashHub Companion

Turn an Android 5 (API 21) or newer phone or tablet into a dedicated DashHub screen. The PC runs DashHub and serves the dashboard. The companion controls its own display and can reconnect to the same PC. The PC host works on Windows, Linux and macOS.

## Build a test APK

Install Android Studio or Android SDK Platform 36 and Build Tools 36.0.0, with a JDK 17 or newer. Open this directory as a project in Android Studio, or run:

```sh
./gradlew :app:testDebugUnitTest :app:assembleDebug
```

On Windows use `gradlew.bat`. The debug APK is written to `app/build/outputs/apk/debug/app-debug.apk`. This is a test build, not a Play Store release.

The release workflow builds `DashHub-Companion.apk` with `:app:assembleRelease` and attaches it to each GitHub release. It is signed when `DASHHUB_ANDROID_KEYSTORE` points to the release keystore (alias `dashhub`) and `DASHHUB_ANDROID_KEYSTORE_PASSWORD` holds its password. Without them Gradle writes an unsigned APK that Android refuses to install. When `versionCode` in `app/build.gradle.kts` is the same as in the previous release's APK, the workflow attaches that APK again instead of rebuilding, so bump `versionCode` (and `versionName`) whenever the app changes.

To ship a new APK alone, bump both, then push an annotated tag `android-v<versionName>` (`android-v0.3.7` for example), or create that release on GitHub. The companion release workflow builds the APK, attaches it to that release (with the tag's message as notes when it creates it), and replaces the APK, the `android` entry of `latest.json` and `SHA256SUMS.txt` in the latest DashHub release, which is where the app, the download page and the PC look for it.

While open, Companion checks for a new version on the DashHub site, or on GitHub Releases if the site doesn't answer. In **Settings → About**, you can also check manually and download a newer APK. The shared `latest.json` describes the APK's own `versionCode`, so a desktop release carrying the same Companion version does not trigger an Android download. Android requires permission to install from Companion and confirmation in the system installer.

## Check on a real phone

- [ ] Pair with the QR code. Unplug and reconnect.
- [ ] Use a Wi-Fi with no Internet.
- [ ] Try different brightness levels, both charge states and the ringer restrictions.
- [ ] Return from Android Home. The launcher role needs the device owner's approval.
- [ ] Wake over Wi-Fi, on a tablet on its charger set as **Dedicated screen**: shut the PC down, let the tablet's screen go off, turn the PC back on. The dashboard returns without touching the tablet.
- [ ] The same over USB, with **Wake over USB when DashHub starts** on.
- [ ] The same with a PIN set: the lock screen must stay.
- [ ] The same over Wi-Fi, unplugged from the charger: the screen must stay off.

This project does not ship a managed kiosk, a silent boot unlock, or a Play Store release.

## Connect

For normal Wi-Fi, open **Settings → Companion Apps** on the PC, click **Pair an Android device**, choose **With the app**, then **Yes, it's installed** to see a QR code. On Android, tap **Scan the code**, grant camera permission, scan, check the PC address and tap **Pair**. The camera is used only on the scan screen. You can paste the same one-use pairing link under **Enter a link or address**, or enter the ordinary dashboard address to use it without native device sync. No Android debugging needed.

For USB or wireless debugging, open **Settings → Companion Apps** on the PC, then **With a USB cable** or **ADB over Wi-Fi**. If the app isn't on the device yet, DashHub offers to download the latest APK from GitHub Releases and install it over ADB. Android requires authorizing the PC, and the app asks again before opening the tunnel. Wireless ADB requires Android 11 or later and is separate from ordinary Wi-Fi. USB resumes in the same process while the tunnel is active. Reopen from the PC after restarting either app or losing the tunnel.

## Device and display settings

- Keep the display on while plugged in (a full battery or a charge limit still counts), while in the app, or follow Android’s timeout.
- Once paired, launching the app opens the dashboard. Coming back to the app, or the network coming back, checks the PC at once. The loaded dashboard stays in memory for up to 30 minutes, so returning from another app or from settings shows it without loading it again.
- **Discharge protection** restores the Android timeout on battery, below a level you choose (30% by default, from 5% to 95%). It cannot prevent charging past a percentage.
- Standby reduces the window’s brightness and displays black or a clock. OLED protection (on by default) shifts the panel and clock without changing Android’s global brightness. Tap to restore. The screen is still on, not locked.
- **Dashboard size** (80% to 200%) makes the dashboard bigger or smaller on this device only, for a screen whose Android density draws everything small.
- **Graphics** (Automatic, Quality, Normal or Performance) makes the dashboard lighter on a slow device. The app sets `data-graphics` on the page's root element, which the styles and widgets read.
- **Hide Android bars** gives the whole screen to the dashboard. Android screen pinning can keep the panel in front, with an Android-controlled exit.
- **Make DashHub the Home app**, in **Settings → This device**, is an optional role approved through Android. Press Home to go back to DashHub, or open **Settings → This device → Use another Home app** and choose your old one. If the PC is unreachable, use the device settings button on the fallback screen. This is not a managed kiosk, and it does not unlock the phone or force boot launches. In the app list, hold an app to pin it to the top, put it in a folder or rearrange the list.

When a paired dashboard is open, it reports battery, charge, network, Internet validation, ringer and media volume, and sends ambient light, proximity and motion for automations (see [Manage an Android screen from the PC](../../docs/screens/android-settings.md#light-proximity-and-motion)). Settings changed on the PC reach the phone within a second or two while the app is open. Switching to or from silent needs Do Not Disturb access (called Modes on recent Android). Without it, the app opens that settings page instead. The PC sees the resulting state. The Home app role cannot be set by the PC.

The Wi-Fi pairing credential stays in private app storage. USB management uses a separate in-memory session. The dashboard runs in its own Android WebView with no bridge into native code. If your PC address uses HTTP, connect only on a trusted local network. The app does not ignore invalid HTTPS certificates.

ZXing Core 3.5.3 decodes the QR code. Its Apache 2.0 license and attribution are packaged in `assets/licenses`.

## Bluetooth keyboard and mouse, infrared

`InputActivity` and `InputService` use Android's `BluetoothHidDevice` (Android 9 and later). Nothing of it loads on older versions. The permission for nearby devices is asked only when that screen opens. The infrared emitter goes through `ConsumerIrManager`. The app tells the PC which of the two the phone has, and refuses the matching commands otherwise. See [Phone as a keyboard, mouse or remote](../../docs/screens/android-keyboard-infrared.md#keyboard-and-mouse).

## Find a connection issue

The PC shows Android version, API level, Companion version and device uptime for a paired dashboard. The PC can ask a foreground Companion to open its own settings or Android Settings. These shortcuts open a screen only. They do not change Android settings or exit screen pinning.

For a debug build connected to an authorized computer, run `adb logcat -s DashHubCompanion` to see connection transitions. The app does not log addresses, pairing codes, session credentials, media volume or ringer state.

## Language and permissions

The app follows the device language, in the same 16 languages as DashHub on the PC. **Settings → About → Language** picks another one (on Android 13 and later, the system per-app language setting works too).

On first launch the app asks for the camera (to scan the pairing code) and Do Not Disturb access (so the PC can switch the device to silent). As a **Dedicated screen**, it also asks to turn the screen on and to run in the background. All of them can be granted later from **Settings → This device**. Bluetooth asks for its own permission when you first use it. The rest (network, media volume, vibration on key presses, keeping the screen on, brightness, light, proximity and motion sensors) is granted at install without a prompt.
