# DashHub Companion for Android

The companion shows your existing DashHub dashboard on an Android phone or tablet with Android 5 or later. Your computer still runs DashHub and owns profiles, widgets and automations. The Android app controls its own display, standby and audio. The desktop app still uses Tauri.

On Android 5, update Android System WebView from the Play Store before you open the dashboard. The dashboard needs WebView 95 or later. If yours is older, it shows a message asking you to update.

## First launch

Start with how this screen will be used. **Occasional use** follows Android's screen timeout and doesn't open the dashboard automatically. **Dedicated screen** suggests keeping the panel awake while charging, using a dim black standby screen, and opening the saved dashboard on launch. Pair over Wi-Fi first unless you need ADB.

On a dedicated screen, you can separately choose DashHub as Android's Home app. Android asks before changing that role; it isn't required for pairing. You can skip the choice and return to it later. If you're updating a configured phone, your existing preferences and pairing stay in place until you choose a different mode.

## Connect over Wi-Fi (recommended)

1. On the PC, open **Settings → Companion apps** and choose **Pair an Android device**.
2. **Say whether the app is installed.** If it isn't, scan the **download code** with the phone's own camera app, open the downloaded file and install it. Android may ask you to allow installs from your browser. Then click **The app is installed**. For a device on Android 4.4 or older, see [Android 2.3 to 4.4](#android-23-to-44).
3. **Scan the code.** Open DashHub Companion, tap **Scan the code** and point the camera at the **pairing code**. The download code only downloads the app: if you scan that one with DashHub Companion, the app tells you to go to the next code. You can paste the pairing link instead. Both devices must be on the same local network. A code works once and expires in two minutes.
4. **Choose what it can do.** Pick whether the phone's taps control this PC or only show the pages. You can change it later in **Settings → Devices**.

The local QR scanner prefers the standard rear camera when Android exposes several lenses. It picks a preview size for the screen (up to 1080p on compatible cameras) and adjusts the preview as the screen rotates. When it sees a code that is too small to read, it zooms in by itself. When it sees none, it tries a closer view, a wider one, then the other rear cameras. Use +/− or pinch to zoom yourself when the camera supports it. It does not need Google Play services. If the camera is unavailable or you don't want to grant permission, paste the pairing link instead.

Pairing and browser access are separate. If you forget a device on the PC but its address is still allowed, its dashboard keeps opening while the app says the PC can no longer manage it. Tap **Scan the code** there and scan a new code to pair it again.

You can still paste an ordinary dashboard address and allow it in **Settings → Devices**, but doing that alone doesn't give the PC remote control of the phone's settings. If the PC gets a new address on your home network, a phone paired over Wi-Fi looks for it and reconnects by itself, usually within a minute. The PC announces itself on the local network for that, only while a phone is paired over Wi-Fi, and the phone checks that it is the same PC before it connects. If your network blocks these announcements (mDNS), pair again or update the saved address. You can enter the PC's name instead of its address, such as `http://my-pc.lan:47615`: the app looks the name up each time it connects, so it keeps working when the address changes. Use HTTP only on a trusted local network. The app does not ignore invalid HTTPS certificates.

## Manage a phone from the PC

In **Companion apps**, select a device to see its battery level, charging, active network, Android's Internet validation, ringer and media volume. The Internet indicator and the companion's connection status are separate; an offline Internet connection does not prevent a working local connection.

Change brightness, standby, the OLED option, screen-on behavior, media volume or ringer from the same panel. The phone applies the change the next time it checks in and reports its actual state. A ringer or media volume change is held for ten minutes. If the phone checks in after that, DashHub drops the change and the phone keeps its current setting. Android may refuse a ringer change that crosses Do Not Disturb, and some devices use fixed media volume. Set those permissions and Android-wide network options on the phone, not through DashHub. Forget the device in Companion apps to revoke its companion token. If you also allowed its address as a browser, remove it separately in **Settings → Devices**.

OLED protection moves the whole screen by a few pixels every minute, on the dashboard and in standby, and keeps the standby clock moving. It is on by default. Battery protection reduces screen-on time on a low, unplugged battery; it doesn't alter your Android charging limit. Standby uses the companion window's brightness, not the global phone brightness.

## Light, proximity and motion

While the dashboard is open, a paired phone sends its ambient light, proximity and motion to the PC. They appear as `phones.<name>.light` (lux), `phones.<name>.near` and `phones.<name>.moving`, where `<name>` is the device name in lowercase with underscores (`phones.kitchen_tablet.near`). Use them in states, conditions and automations like any other value, for example a `change` trigger on `phones.kitchen_tablet.light` or a `when` trigger on `near`. A phone without one of these sensors leaves that value out.

The phone sends a value only when it really changes, and stops reading the sensors as soon as the dashboard leaves the screen. The PC then drops its values, as it does when the phone stops checking in. A hand over the proximity sensor also wakes a dimmed standby screen. Turn this off in **Settings → This device → Light, proximity and motion**. The values go only to the paired PC.

This needs the Android app. Browsers don't give web pages these sensors, so a phone or tablet that shows the dashboard in a browser has none of them.

## Keyboard and mouse

A phone or tablet with Android 9 or later can be the Bluetooth keyboard and mouse of a computer, a TV or a console. The other device needs no app, and DashHub doesn't have to run.

1. In DashHub Companion, open **Keyboard and mouse** and allow nearby devices when Android asks.
2. Tap **Make visible**. On the computer or TV, open the Bluetooth settings, add a device and choose the name of your phone. Accept on both sides.
3. Slide on the trackpad to move the pointer and tap to click. Two fingers scroll, or tap for a right click. The keyboard button opens the phone's own keyboard.

Under **More options**, choose the **Keyboard of the other device** (its layout, such as French or US). A Bluetooth keyboard sends key positions, so with the wrong layout some letters change. **Stay on outside this screen** keeps the connection when you open another app, with a notification to turn it off.

If a device you paired earlier refuses to connect, remove the phone from its Bluetooth settings and pair it again: it learned the phone before it was a keyboard. Some makers turn this part of Android off, and the app then says so. On Android 5 to 8, the rest of DashHub Companion works as before.

When the phone is paired with DashHub on a PC, the dashboard and your automations can use this keyboard too. See [Bluetooth keyboard and mouse](INTEGRATIONS.md#bluetooth-keyboard-and-mouse).

## Infrared

If your phone has an infrared emitter, the **Universal remote** extension of DashHub can use it to send the buttons of an old TV or amplifier. DashHub Companion must be open on the phone, close to the device and pointed at it. See [Universal remote](INTEGRATIONS.md#universal-remote).

## Dedicated tablet

Enable **Dedicated tablet** in the companion and choose DashHub as your Home app in Android when asked. After unlocking, Home returns to DashHub, which can wait for the PC and reconnect. Use the companion settings to open Android's Home app settings and change back. This is separate from optional screen pinning and from a managed Android Enterprise kiosk. A dedicated tablet left on its charger turns its screen back on when the PC comes back, and skips Android's swipe screen. While the screen is off, a notification shows that it is waiting for the PC. This stops as soon as the tablet is unplugged. DashHub never bypasses a PIN, pattern or password, so leave the tablet without a screen lock if it should come back by itself.

How the Wi-Fi wake works and where it stops:

- It starts when the dashboard leaves the screen because the display turned off, in **Dedicated screen** mode, on a Wi-Fi connection, with the charger plugged in. A USB tunnel never starts it.
- The tablet asks the PC every 10 seconds. It lights the screen once it has seen the PC away and then answering again, so a PC that only restarts DashHub between two checks won't wake it.
- Unplugging the charger ends the wait for good. Plugging it back in doesn't restart it: turn the screen on once.
- It needs the **Turn the screen on** and **Run in the background** permissions that the companion asks for in Dedicated screen mode. Some brands still stop background apps aggressively. Exclude DashHub from battery optimization on those.
- The wait keeps Wi-Fi and the processor awake for up to 24 hours. After that Android may delay the checks.

## Android 2.3 to 4.4

These tablets are too old for the Companion app. They can still show your dashboard with a small separate app, DashHub Viewer. Your PC does the work: it opens the dashboard in a hidden browser and sends the picture to the tablet.

This is off by default because it slows the PC down. While a tablet is connected, expect about 500 MB of memory, plus a lot of processor time on pages with animations. When no tablet is connected, nothing runs.

You need Google Chrome, Microsoft Edge, Brave or Chromium on the PC. On Linux, the snap version of Chromium does not work.

1. On the PC, open **Settings → Companion apps** and turn on **Show the dashboard on old tablets**. An address appears below the switch.
2. On the tablet, open that address in the browser. The first time, the tablet says it doesn't have access yet: on the PC, allow it in **Settings → Devices**. The page on the tablet continues by itself.
3. Tap **Download the app** and install it. Android may ask you to allow unknown sources in its security settings.
4. Go back to the page and tap **Open the app**. Your dashboard appears.

Press the tablet's Back button to change the address or quit. The tablet has no sound: DashHub's sounds play on the PC. This option isn't available on a DashHub server.

## USB and ADB over Wi-Fi

These alternatives are under **Settings → Companion apps** for dedicated devices. Normal Wi-Fi does not require either. Install the companion APK and Google's [Android SDK Platform Tools](https://developer.android.com/tools/releases/platform-tools). DashHub looks for ADB on the PATH and in usual Android SDK locations. Windows may require the phone's USB driver; Linux may require Android USB rules. Restart DashHub after installing Platform Tools or changing its PATH.

On Linux, `adb devices -l` must list the phone as `device` without `sudo`. **no permissions** means the Android udev rules are missing: install them from your distribution (`android-sdk-platform-tools-common` on Debian and Ubuntu, `android-udev` on Arch), then plug the phone in again. Fedora already has them in systemd.

- **USB:** enable USB debugging, connect a data cable and accept this computer's authorization on the phone. Find the device on the PC, choose a profile, and open DashHub. Confirm the pairing on the phone. Use **Close the tunnel** to revoke this live connection.
- **ADB over Wi-Fi (Android 11+):** enable **Wireless debugging** and open the pairing-code dialog. In DashHub enter the dialog's address and six-digit code. Then connect using the address on Android's main Wireless debugging screen, which may have a different port. Select the connected device and open DashHub.

ADB is opt-in. The desktop creates one restricted tunnel at a time. Reopen it from the PC after losing the reverse mapping, or after restarting DashHub unless the tablet wakes over USB (below). The companion doesn't get desktop admin rights through localhost. The Android app uses a separate, one-time native pairing ticket for telemetry and settings on each new tunnel. It never gives that token to the dashboard WebView. Disable debugging on a phone once you no longer need it. Never open ADB ports to the Internet.

### Wake a USB tablet when DashHub starts

Open the tablet under **Settings → Companion apps** and turn on **Wake over USB when DashHub starts**. The switch only appears for a tablet paired over a USB cable, and it is off by default. Tablets without it behave as before.

Each time DashHub starts, it looks for that tablet among the ADB devices for about three minutes. It only takes a device that is plugged in by cable, already authorized for USB debugging on this PC and has the same serial number as the one that was paired. It then rebuilds the USB tunnel, sends `KEYCODE_WAKEUP` to turn the screen on and opens the dashboard with the profile chosen the last time the tunnel was opened from the PC.

Limits:

- It never unlocks Android. With no screen lock, a dedicated tablet shows the dashboard directly. With a PIN, pattern or password, the screen lights up on the lock screen and the dashboard is behind it. Unlock within two minutes, or the phone's settings and battery reports won't pair for that tunnel (the dashboard itself still loads).
- Only one tablet is woken, since DashHub runs one USB tunnel at a time. If several tablets have the option on, the first one found wins.
- A tablet that is not plugged in, not yet authorized, or only reachable over ADB over Wi-Fi is skipped. Nothing is retried after the first three minutes.
- Companion 0.3.7 and older still open, but behind the usual confirmation on the phone. Newer versions skip it because only ADB and system apps may call the entry point DashHub uses.
- ADB trusts the serial number a USB device reports. Someone with physical access to the PC who plugs in a device faking the tablet's serial within those three minutes would get its tunnel and its dashboard profile. Leave the option off on a PC in a shared space.
- A PC USB port often stops powering the tablet while the PC is off. The tablet then runs on battery until DashHub starts again.

## Build and validate

Build the debug APK from the Gradle project in [`companion/`](../companion/README.md). On a real phone, test QR pairing, unplug/reconnect, Wi-Fi with no Internet, different brightness levels, return from Android Home, both charge states and ringer restrictions. The launcher role needs the device owner's approval. For the wake features, also test on a tablet on its charger in Dedicated screen mode: shut the PC down, let the tablet's screen go off, turn the PC back on and check that the dashboard returns without touching the tablet. Repeat over USB with **Wake over USB when DashHub starts** on, then with a PIN set (the lock screen must stay), then unplugged from the charger over Wi-Fi (the screen must stay off). This project does not ship a managed kiosk, silent boot unlock, or a Play Store release.

## Shortcuts and diagnostics

From a connected device's PC settings, **Open companion settings** returns that phone to the companion's local configuration. **Open Android settings** opens the Android Settings app. Neither button changes Android settings. The companion must be open on the phone; requests expire if it doesn't handle them shortly.

Expand **Diagnostics** at the bottom of the PC device sheet to see Android and SDK versions, the companion version, device uptime, the current connection duration and the time of its last check-in. Device uptime measures time since Android boot (not time spent in DashHub). An older APK may leave fields blank.

For support, open the regular DashHub log on the PC and look for lines starting with `Companion`. These record pairing, disconnect and reconnect, shortcut requests and ACKs, rejected credentials as generic errors and ADB outcomes. A failed ADB command writes a `Companion ADB` line with ADB's own error. Repeated authentication failures are limited; successful heartbeats are not logged. The companion lines do not include pairing codes, session credentials, addresses, device names, model names or ADB serials. Android's Logcat tag is `DashHubCompanion`. Check the rest of the log for private information before sharing it.

## Battery health for permanently powered displays

For a dedicated screen, use the device's own charge limit when available (often 60–80%), a compatible wired charger and a ventilated mount away from PC exhaust. A charge limit is not the same as bypass charging. A plugged-in device that reports "not charging" is not proof of bypass. Companion never overrides the hardware's protections and cannot guarantee against swelling. Stop using a swollen, damaged or unusually hot battery.

The Battery section distinguishes discharge protection (existing setting) from adaptive cooling. On supported Android devices it reads battery temperature, voltage, charge/discharge current, cycle count and the OS thermal status. Missing values are shown as unavailable. Cooling caps the foreground panel brightness at 35/40 °C tiers and suspends the panel and releases keep-screen-on at 45 °C or Android critical thermal status. It recovers only after a cooler interval; these are conservative app heuristics, not certified safety cutoffs. The phone's own protections take precedence. Outside the dedicated tablet's wait for the PC, no background service or wake lock is used.

The dedicated-screen preset uses lower brightness and can release keep-screen-on when the PC is offline. An optional standby setting also lets Android turn the display off when idle. Android may require the power button or its normal wake gesture to resume; DashHub does not bypass the lock screen. While the panel is covered, WebView timers are paused and restored on wake. The local companion keeps up to 24 hours of five-minute battery samples while running; missing periods are not extrapolated. Data is shared with the paired PC over the existing local sync, not with the marketplace.

Open Android battery settings from Companion. Samsung, Pixel, Lenovo, ASUS and Sony receive manufacturer-specific guidance; support varies with the model and OS. For advanced non-root control, [Amply](https://github.com/d4rken-org/amply) is an optional separate app with its own supported-device list and ADB/Shizuku setup. DashHub does not write undocumented OEM settings, automatically invoke Shizuku, or claim a verified charge limit. A compatible externally controlled USB switch or smart plug may be useful for unsupported devices, but cycling the battery can add wear. Use an independent fail-safe and do not rely on the PC being online. An experimental direct Shelly Gen2+ consumer plug controller is available from the Android Battery section, with a default 40–70% window. Use a plug dedicated solely to this charger, already configured to restore power on reboot, with Auto ON between 60 and 3600 seconds and Auto OFF disabled. DashHub verifies the outlet identity and fail-safe before each cut, sends a bounded timer, and restores power when the panel leaves the foreground. An independent hardware timer is essential because Android can kill or suspend the app. It does not force the power back off after a manual or timer override. Authenticated RPC, other relays, MQTT, arbitrary HTTP and USB power controllers are not supported here. Do not disable your plug’s security to make it compatible. This is experimental and needs physical qualification. [Shelly Switch RPC](https://shelly-api-docs.shelly.cloud/gen2/ComponentsAndServices/Switch/).

## Suggestions

In **About → Suggestions**, send feedback, read replies and write back in **My feedback**. The app sends your message, Companion version, language and Android version only when you tap Send. The site stores a private ticket and can notify the team in Discord. Only this installation can read the conversation, with no account or PC pairing required. A ticket closes five days after the last DashHub reply if you don't write back, and is deleted after 90 days. Failed sends keep your draft, and feedback from older versions won't appear retroactively.
