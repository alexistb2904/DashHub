# DashHub Companion

Turn an Android phone or tablet into a dedicated DashHub screen. The desktop app still serves dashboards; the companion adds display settings and reconnects to the saved screen address. It runs on Android 8 (API 26) or newer. Windows, Linux and macOS can all host it through DashHub.

## Build a test APK

Install Android Studio or Android SDK Platform 36 and Build Tools 36.0.0, with a JDK 17 or newer. Open this directory as a project in Android Studio, or run:

```sh
./gradlew :app:testDebugUnitTest :app:assembleDebug
```

On Windows use `gradlew.bat`. The debug APK is written to `app/build/outputs/apk/debug/app-debug.apk`. This is a test build, not a Play Store release.

## Connect

For Wi-Fi, copy the dashboard address from DashHub's Devices settings and enter it in the Android app. Save, then allow the phone in the desktop app. No Android debugging needed.

For USB, install the APK first. Follow the **DashHub Companion** instructions under Devices on the computer. This path requires Android's USB debugging permission. The optional wireless ADB flow requires Android 11 or later and is separate from ordinary Wi-Fi. Both paths still use the same DashHub pages.

The companion's settings stay on the phone. The dashboard runs in its own Android WebView with no bridge into native code. If your PC address uses HTTP, connect only on a trusted local network. The app does not ignore invalid HTTPS certificates. It never keeps the USB bootstrap ticket in its settings.

The default display mode keeps the panel awake only while charging. Standby uses a low window-brightness setting and shows black or a moving clock. It does not turn off or unlock the device. Screen pinning is optional and can be exited using Android's own controls. It does not enroll the device in a managed kiosk.
