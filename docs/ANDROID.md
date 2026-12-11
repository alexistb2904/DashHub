# DashHub Companion for Android

The companion shows your existing DashHub dashboard on an Android phone or tablet. Your computer still runs DashHub and owns profiles, widgets and automations. On Android, a small Kotlin app handles pairing preferences, full screen, brightness and standby. The desktop app still uses Tauri.

## Connect over Wi-Fi

1. Start DashHub on the PC. In **Settings → Devices**, copy the dashboard address under **Browsers**.
2. Open **DashHub Companion** on the phone and enter that address. Both devices must be on the same local network.
3. Allow the phone under **Browsers** in DashHub. Choose **View** or **Control**, just as you would for a browser.

Wi-Fi does not require developer options. If the PC gets a new address, change the saved address on the phone. Use a trusted network if your dashboard uses HTTP. Keep the existing app-pairing access rules even if you use the companion.

## Set up the screen

- Keep the display on while charging, all the time while the panel is visible, or follow Android’s normal timeout.
- Set one brightness for the dashboard and one for standby. These settings apply to the companion window, not to the rest of Android.
- Standby dims the display and covers the panel with an OLED-friendly screen. Tap to restore. The companion can reconnect to the saved dashboard if the PC was offline.
- Immersive mode hides the system bars. Android screen pinning can keep the panel in front, with an Android-controlled exit. This app does not provision a managed, locked-down kiosk and doesn't unlock a phone or promise to wake a powered-off display over normal Wi-Fi.

## Connect over USB or wireless ADB

Install the companion APK and Google's [Android SDK Platform Tools](https://developer.android.com/tools/releases/platform-tools). Make sure the DashHub process can find `adb` on its PATH (restart DashHub after changing it). On Windows, the phone may also need its USB driver. On Linux, configure your distribution's Android USB udev rules if permissions prevent detection. On macOS, if the app started from Finder cannot find adb, check the app's PATH or start DashHub from a terminal with Platform Tools configured.

- **USB:** enable USB debugging, connect a data cable and accept this computer's authorization on the phone. Under **Settings → Devices → DashHub Companion**, expand **USB and wireless debugging**. Find the device, choose a profile and select **Open DashHub**. You can turn off Wi-Fi on the phone after opening the USB panel. Use **Close the tunnel** to revoke access.
- **Wireless ADB (Android 11+):** enable **Wireless debugging** and open the pairing-code dialog. In DashHub enter the dialog's address and six-digit code, then pair. To connect, use the address on Android's main Wireless debugging screen, which may have a different port. Select the connected device and open DashHub. The ordinary Wi-Fi connection is simpler if you do not need debugging.

ADB is opt-in. The first implementation runs one reverse session at a time. After restarting DashHub or losing the reverse mapping, reopen the panel from the PC. The tunnel uses a separate PC loopback listener and a single-use two-minute ticket. The phone receives only panel control, never desktop admin rights; agent command details and view-restricted state are not promoted to admin. The ticket is removed from the URL before the dashboard loads. The ADB pairing code is sent to the local tool through stdin, not retained in DashHub. Do not expose the ADB server or its ports to the Internet.

## Build and validate

Build the Android debug APK from the Gradle project in `companion/` (see its README). The first-pass test target is an Android phone or tablet and a desktop host on the same network. Check portrait and landscape, pairing in both View and Control, restart of the PC, both brightness settings and reconnect after unplugging USB. A managed kiosk, boot launch before unlocking, QR scanning inside the app, automatic ADB reconnect, release signing and Play Store publishing are outside this first pass.

## Future: use DashHub as the home app

For a dedicated tablet, optionally let the owner select DashHub Companion as Android's default Home app. Pressing Home or reaching the home screen after unlocking at boot would reopen the saved panel. Keep access to Android Settings and make restoring the previous launcher easy. Do not opt users in by default.

This should work with ordinary Wi-Fi. Test boot with the PC both online and offline, return from another app, and switching back to the previous launcher on several Android versions. Becoming Home does not bypass the lock screen, remotely wake a display, or provide managed kiosk policy. Keep those behaviors separate.
