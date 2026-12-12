# DashHub Companion for Android

The companion shows your existing DashHub dashboard on an Android phone or tablet. Your computer still runs DashHub and owns profiles, widgets and automations. The Android app controls its own display, standby and audio. The desktop app still uses Tauri.

## First launch

Start with how this screen will be used. **Occasional use** follows Android's screen timeout and doesn't open the dashboard automatically. **Dedicated screen** suggests keeping the panel awake while charging, using a dim black standby screen, and opening the saved dashboard on launch. Pair over Wi-Fi first unless you need ADB.

On a dedicated screen, you can separately choose DashHub as Android's Home app. Android asks before changing that role; it isn't required for pairing. You can skip the choice and return to it later. If you're updating a configured phone, your existing preferences and pairing stay in place until you choose a different mode.

## Connect over Wi-Fi (recommended)

1. On the PC, open **Settings → Companion apps** and choose **Pair an Android device**.
2. Open **DashHub Companion** on the phone and scan the QR code. You can paste the pairing link instead. Use the same local network on both devices. A QR code works once and expires in two minutes.
3. The paired app can view the dashboard directly. To let the phone press dashboard controls, allow **Control** under **Settings → Devices → Browsers**, as you would for another screen.

The local QR scanner prefers the standard rear camera when Android exposes several lenses. It picks a preview size for the screen (up to 1080p on compatible cameras) and adjusts the preview as the screen rotates. Use +/− or pinch to zoom when supported by the camera. It does not need Google Play services. If the camera is unavailable or you don't want to grant permission, paste the pairing link instead.

You can still paste an ordinary dashboard address and approve it under Browsers, but doing that alone doesn't give the PC remote control of the phone's settings. If the PC address changes, pair again or update the saved address. Use HTTP only on a trusted local network. The app does not ignore invalid HTTPS certificates.

## Manage a phone from the PC

In **Companion apps**, select a device to see its battery level, charging, active network, Android's Internet validation, ringer and media volume. The Internet indicator and the companion's connection status are separate; an offline Internet connection does not prevent a working local connection.

Change brightness, standby, the OLED option, screen-on behavior, media volume or ringer from the same panel. The phone applies the change the next time it checks in and reports its actual state. Android may refuse a ringer change that crosses Do Not Disturb, and some devices use fixed media volume. Set those permissions and Android-wide network options on the phone, not through DashHub. Forget the device in Companion apps to revoke its companion token. If you also granted a manual browser permission, remove it separately in Browsers.

OLED protection moves the whole screen by a few pixels every minute, on the dashboard and in standby, and keeps the standby clock moving. It is on by default. Battery protection reduces screen-on time on a low, unplugged battery; it doesn't alter your Android charging limit. Standby uses the companion window's brightness, not the global phone brightness.

## Dedicated tablet

Enable **Dedicated tablet** in the companion and choose DashHub as your Home app in Android when asked. After unlocking, Home returns to DashHub, which can wait for the PC and reconnect. Use the companion settings to open Android's Home app settings and change back. This is separate from optional screen pinning and from a managed Android Enterprise kiosk. It cannot unlock Android or wake a fully powered-off display.

## USB and ADB over Wi-Fi

These alternatives are under **Settings → Companion apps** for dedicated devices. Normal Wi-Fi does not require either. Install the companion APK and Google's [Android SDK Platform Tools](https://developer.android.com/tools/releases/platform-tools). DashHub looks for ADB on the PATH and in usual Android SDK locations. Windows may require the phone's USB driver; Linux may require Android USB rules. Restart DashHub after installing Platform Tools or changing its PATH.

- **USB:** enable USB debugging, connect a data cable and accept this computer's authorization on the phone. Find the device on the PC, choose a profile, and open DashHub. Confirm the pairing on the phone. Use **Close the tunnel** to revoke this live connection.
- **ADB over Wi-Fi (Android 11+):** enable **Wireless debugging** and open the pairing-code dialog. In DashHub enter the dialog's address and six-digit code. Then connect using the address on Android's main Wireless debugging screen, which may have a different port. Select the connected device and open DashHub.

ADB is opt-in. The desktop creates one restricted tunnel at a time; reopen it from the PC after restarting DashHub or losing the reverse mapping. The companion doesn't get desktop admin rights through localhost. The Android app uses a separate, one-time native pairing ticket for telemetry and settings on each new tunnel. It never gives that token to the dashboard WebView. Disable debugging on a phone once you no longer need it. Never open ADB ports to the Internet.

## Build and validate

Build the debug APK from the Gradle project in [`companion/`](../companion/README.md). On a real phone, test QR pairing, unplug/reconnect, Wi-Fi with no Internet, different brightness levels, return from Android Home, both charge states and ringer restrictions. The launcher role needs the device owner's approval. This project does not ship a managed kiosk, silent boot unlock, or a Play Store release.

## Shortcuts and diagnostics

From a connected device's PC settings, **Open companion settings** returns that phone to the companion's local configuration. **Open Android settings** opens the Android Settings app. Neither button changes Android settings. The companion must be open on the phone; requests expire if it doesn't handle them shortly.

Expand **Diagnostics** at the bottom of the PC device sheet to see Android and SDK versions, the companion version, device uptime, the current connection duration and the time of its last check-in. Device uptime measures time since Android boot (not time spent in DashHub). An older APK may leave fields blank.

For support, open the regular DashHub log on the PC and look for lines starting with `Companion`. These record pairing, disconnect and reconnect, shortcut requests and ACKs, rejected credentials as generic errors and ADB outcomes. Repeated authentication failures are limited; successful heartbeats are not logged. The companion lines do not include pairing codes, session credentials, addresses, device names, model names or ADB serials. Android's Logcat tag is `DashHubCompanion`. Check the rest of the log for private information before sharing it.

## Battery health for permanently powered displays

For a dedicated screen, use the device's own charge limit when available (often 60–80%), a compatible wired charger and a ventilated mount away from PC exhaust. A charge limit is not the same as bypass charging. A plugged-in device that reports "not charging" is not proof of bypass. Companion never overrides the hardware's protections and cannot guarantee against swelling. Stop using a swollen, damaged or unusually hot battery.

The Battery section distinguishes discharge protection (existing setting) from adaptive cooling. On supported Android devices it reads battery temperature, voltage, charge/discharge current, cycle count and the OS thermal status. Missing values are shown as unavailable. Cooling caps the foreground panel brightness at 35/40 °C tiers and suspends the panel and releases keep-screen-on at 45 °C or Android critical thermal status. It recovers only after a cooler interval; these are conservative app heuristics, not certified safety cutoffs. The phone's own protections take precedence. No background service or wake lock is added.

The dedicated-screen preset uses lower brightness and can release keep-screen-on when the PC is offline. An optional standby setting also lets Android turn the display off when idle. Android may require the power button or its normal wake gesture to resume; DashHub does not bypass the lock screen. While the panel is covered, WebView timers are paused and restored on wake. The local companion keeps up to 24 hours of five-minute battery samples while running; missing periods are not extrapolated. Data is shared with the paired PC over the existing local sync, not with the marketplace.

Open Android battery settings from Companion. Samsung, Pixel, Lenovo, ASUS and Sony receive manufacturer-specific guidance; support varies with the model and OS. For advanced non-root control, [Amply](https://github.com/d4rken-org/amply) is an optional separate app with its own supported-device list and ADB/Shizuku setup. DashHub does not write undocumented OEM settings, automatically invoke Shizuku, or claim a verified charge limit. A compatible externally controlled USB switch or smart plug may be useful for unsupported devices, but cycling the battery can add wear. Use an independent fail-safe and do not rely on the PC being online. An experimental direct Shelly Gen2+ consumer plug controller is available from the Android Battery section, with a default 40–70% window. Use a plug dedicated solely to this charger, already configured to restore power on reboot, with Auto ON between 60 and 3600 seconds and Auto OFF disabled. DashHub verifies the outlet identity and fail-safe before each cut, sends a bounded timer, and restores power when the panel leaves the foreground. An independent hardware timer is essential because Android can kill or suspend the app. It does not force the power back off after a manual or timer override. Authenticated RPC, other relays, MQTT, arbitrary HTTP and USB power controllers are not supported here. Do not disable your plug’s security to make it compatible. This is experimental and needs physical qualification. [Shelly Switch RPC](https://shelly-api-docs.shelly.cloud/gen2/ComponentsAndServices/Switch/).

## Suggestions

A text field at the bottom of Companion settings sends a suggestion only when you tap Send. It uses the same HTTPS marketplace endpoint, rate limits and private Discord webhook as desktop. It sends the text, Companion version, language and Android version, never pairing tokens or battery history. No PC connection is required. Failed sends keep the draft in the current activity.
