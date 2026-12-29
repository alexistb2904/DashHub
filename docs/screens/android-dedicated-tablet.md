---
title: Dedicated Android tablet
description: Turn an Android tablet into a permanent DashHub screen and look after its battery.
order: 70
---

# Dedicated Android tablet

## Set it up

1. [Pair the tablet](android.md) with the PC.
2. In DashHub Companion, choose **Dedicated screen** when it asks how you use the device, or later in **Settings → This device**.
3. Allow **Turn the screen on** and **Run in the background** when the companion asks. The second one takes DashHub out of Android's battery optimization. Some brands have a list of their own that still stops background apps: allow DashHub there too.
4. To make the Home button bring back the dashboard, tap **Make DashHub the Home app** in **Settings → This device**. Android asks you to confirm. This is optional.
5. If the tablet should come back by itself, leave it without a screen lock. DashHub never bypasses a PIN, pattern or password.

To change back, tap **Use another Home app** in the same place: it opens Android's own settings. This is separate from optional screen pinning and from a managed Android Enterprise kiosk.

## Wake with the PC

A dedicated tablet left on its charger turns its screen back on when the PC comes back, and skips Android's swipe screen. While the screen is off, a notification shows that it is waiting for the PC.

- The wait starts when the dashboard leaves the screen because the display turned off, in **Dedicated screen** mode, on a Wi-Fi connection, with the charger plugged in. A USB tunnel never starts it: see [Wake a USB tablet](android-usb-adb.md#wake-a-usb-tablet-when-dashhub-starts).
- The tablet asks the PC every 10 seconds. It lights the screen once it has seen the PC away and then answering again, so a PC that only restarts DashHub between two checks won't wake it.
- Unplugging the charger ends the wait for good. Plugging it back in doesn't restart it: turn the screen on once.
- The wait keeps Wi-Fi and the processor awake for up to 24 hours. After that Android may delay the checks.

## Look after the battery

**Stop using a swollen, damaged or unusually hot battery.** The companion never overrides the hardware's protections and cannot guarantee against swelling.

- **Set a charge limit.** Use the tablet's own limit when it has one, often 60 to 80%. **Settings → Battery** in the companion has advice for Samsung, Pixel, Lenovo, ASUS and Sony, and **Open Android battery settings**. What is available depends on the model and the Android version.
- **Keep it cool.** Use a compatible wired charger and a ventilated mount, away from the PC's exhaust.
- **Adaptive cooling** lowers the brightness of the dashboard at 35 °C, and again at 40 °C. At 45 °C, or when Android reports a critical temperature, the companion covers the dashboard with a black screen and a warning, and lets the screen sleep. This last step works even with **Adaptive cooling** off. The dashboard comes back once the tablet has been cooler for two minutes. These are careful values, not certified safety limits, and the tablet's own protections come first.
- **Discharge protection** is another setting: on battery, the screen stays on only above the level you pick.
- **Let the screen turn off.** In **Settings → Standby**, **Allow screen to turn off in standby** and **Allow screen to turn off when PC is offline** let Android turn it off. You may then need the power button or Android's usual gesture to wake it.
- **Read the values with care.** On the PC, the window of the device in **Settings → Companion Apps** shows the temperature, voltage, current, charge cycles and thermal conditions that Android reports. A missing value shows as **Not reported**. The app itself shows only the temperature and the charge state. "Not charging" on a plugged-in tablet does not prove that the power bypasses the battery, and a charge limit is not a bypass either.

For more control without root, [Amply](https://github.com/d4rken-org/amply) is a separate app with its own list of supported devices and its own setup with ADB or Shizuku.

## Cut the charger with a Shelly plug (experimental)

For a tablet without a charge limit, the companion can switch a Shelly Gen2+ plug by itself, between 40 and 70% by default (35 to 60% for the low level, 60 to 85% for the high one, at least 15 points apart). Charging and discharging can wear the battery more, so prefer the tablet's own limit when it has one.

1. Use a plug that powers only this charger.
2. In the plug's settings, turn on **Auto ON**, between 60 and 3600 seconds. This timer in the plug brings the power back even if Android stops the app, so it is essential.
3. Set its power-on state to ON, so that power comes back after a reboot.
4. Turn off **Auto OFF**.
5. Check that the plug already accepts local commands without a password. **Do not disable your plug's security to make it compatible.**
6. Turn the plug on. In the companion, open **Settings → Battery → Advanced → External charging (experimental)**, enter the plug's address and the two levels, then tap **Validate and enable**.

DashHub checks the plug and its timer before each cut, and restores power when the dashboard leaves the screen. If you or the timer turn the plug back on, it does not force it off again. It works only while the dashboard is active.

**This mode is experimental and still needs tests on real hardware.** Plugs with a password, other relays, MQTT, other HTTP devices and USB power controllers are not supported. If you cut the charger with another device, use an independent fail-safe and do not rely on the PC being on. Reference: [Shelly Switch RPC](https://shelly-api-docs.shelly.cloud/gen2/ComponentsAndServices/Switch/).
