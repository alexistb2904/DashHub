# DashHub Viewer for old Android tablets

A tablet with Android 2.3 to 4.4 can't run the Companion app, and its browser can't run the dashboard. This small app shows the dashboard there anyway: DashHub draws the page in a hidden browser on the PC (Chrome, Edge, Brave or Chromium) and sends the pictures to the tablet, which sends its touches back.

It is off by default. To use it, see [Android 2.3 to 4.4](../../docs/screens/old-android.md).

## How it works

- [`apps/server/dashhub/displays/old_tablets.py`](../server/dashhub/displays/old_tablets.py) starts the browser when the first tablet connects and closes it 20 seconds after the last one leaves. Each tablet has its own private tab, at its own screen size.
- A tablet is a screen like any other. The owner allows its address in **Settings > Devices**, as **Display only** or **Display and control**. The page drawn for it comes through a separate loopback port that only knows the tablet's rights, never those of the PC.
- `GET /api/old-tablet/stream?w=1024&h=600&density=1.0` answers with an MJPEG stream (`multipart/x-mixed-replace`) and an `X-DashHub-View` header. It answers 403 when the tablet isn't allowed, 409 when the option is off, 429 when six tablets are already connected and 503 when no browser starts.
- `POST /api/old-tablet/touch?view=<X-DashHub-View>` takes `{"events": [["down", 0.5, 0.5], ["up", 0.5, 0.5]]}`. Positions are fractions of the screen, from 0 to 1. The other events are `move` and `cancel`.
- The browser draws a new picture only once the tablet took the last one, at 12 pictures per second at most (30 right after a touch).

## Build the app

```bash
./scripts/build-apk.sh
```

It needs a JDK (17 or newer) and the Android SDK with its build tools and one platform. It uses no Gradle. Without a key it signs with a throwaway one and leaves the APK in `android/build/`, which is enough to check a change.

DashHub serves the APK from `apps/server/dashhub/assets/old-tablet.apk`, because the browser of an old tablet often can't download from GitHub. After a change in `android/`, raise `versionCode` in the manifest and a maintainer rebuilds that file with the project's key (alias `dashhub`):

```bash
DASHHUB_ANDROID_KEYSTORE=dashhub.jks DASHHUB_ANDROID_KEYSTORE_PASSWORD=... ./scripts/build-apk.sh
```
