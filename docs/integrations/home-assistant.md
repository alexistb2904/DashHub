---
title: Home Assistant
description: Connect Home Assistant and put your entities, scenes and cameras on your pages.
order: 120
---

# Home Assistant

1. In DashHub, turn on **Home Assistant** in **Editor → Extensions**.
2. Click the address field. DashHub looks for Home Assistant on your network for about two seconds, then lists what it found. Pick yours. If the list stays empty, type the address you open Home Assistant at, like `http://homeassistant.local:8123`.
3. In Home Assistant, click your name at the bottom left, open the **Security** tab and scroll to **Long-lived access tokens**. Click **Create token**, name it DashHub and copy it. Home Assistant shows it only once.
4. Paste it in DashHub, which saves it by itself. After a few seconds the message at the top of the extension goes away. Add a **Device or sensor** widget: its list shows your lights, plugs and sensors.

Widgets:

- **Device or sensor:** a tile for any device or sensor. It shows the state or the value, a tap does the usual thing (a light turns on or off, a script runs) and a long press opens its controls: brightness, color and effect for a light, target and mode for a thermostat or a water heater, position and slats for a blind, start and dock for a vacuum or a robot mower, source and volume for a speaker. The weather, a calendar's next event, a person or an update get a tile too. On a sensor with a number, the long press shows its last 24 hours.
- **Whole home:** every area that has devices, as a grid of rooms with the temperature and how many lights are on. A tap opens the room with its devices sorted by kind, and a long press turns its lights on or off. The top line counts what needs a look: a leak, smoke, an open door or window, an unlocked lock, a low battery, a device that went offline, and motion if you ask for it.
- **Room:** the lights of one area with a brightness slider and colors, then the area's devices. A tap uses a device and a long press opens its controls. A device you add to the area in Home Assistant shows up on its own, or you can pick the ones you want.
- **Lights** and **Blinds and doors:** every light or cover of an area, or of the whole home, each with its own slider and buttons, plus a button for all of them at once.
- **Sensors:** an area's temperature, humidity, doors, windows and leaks at a glance, with alerts in color.
- **Sensor history:** the curve of one sensor over 3 hours, 12 hours, a day or a week, with its lowest and highest value.
- **Scenes**, **Remote** (power, volume, playback, channels and inputs of a TV or a speaker), **Alarm** (arm in any mode or disarm in one tap) and **Power use** (what each meter draws right now, biggest first).
- **Thermostat:** for a thermostat, an air conditioner or a water heater.
- **Camera:** a picture refreshed every few seconds. A tap opens the camera large, live when it can.
- **Speaker or TV player:** the DashHub player for a Home Assistant media player, with cover, controls, seeking and lyrics.
- **To-do list:** tick items off and add new ones. Dates show next to the items that have one, in color once they are late.
- **Home Assistant messages:** the banners your automations sent and the answers from Assist.

Actions:

- **Lights:** on, off, a brightness slider, a color, or a white from warm to cool.
- **Scenes and scripts.**
- **Turn a Home Assistant device on or off:** one action for switches, fans, locks, covers, alarms, media players and so on (lock or unlock, open or close, arm or disarm). If your alarm needs a code, enter it in **Alarm code** under **Advanced options** in the extension's settings.
- **Send a command to a Home Assistant device:** open, close or stop a cover or a valve, tilt the slats of a blind, lock or unlock, arm an alarm in a given mode, start or dock a vacuum or a mower, play, pause or skip on a speaker, trigger an automation, press a button, start a timer.
- **Set a level on a Home Assistant device:** brightness, cover position, fan speed, volume, thermostat target or a number, as an action or as a slider.
- **Set a thermostat**, **Pick an option on a Home Assistant device** (a select, an input source, the mode, fan or swing of an air conditioner, the suction of a vacuum) and **Turn an area on or off**, which also takes a whole floor.
- **Send a Home Assistant notification** to a phone, **Say a text on a speaker**, **Ask Assist** a sentence, **Add to a to-do list** and **Fire a Home Assistant event** that an automation can start from.
- **Call a Home Assistant service:** any Home Assistant service, for what the actions above don't cover.

**Banners from Home Assistant.** An automation can show a banner on your screens, for a doorbell or a finished wash. In the automation editor, click the three dots, then **Edit in YAML**, and add this action:

```yaml
- event: dashhub_notify
  event_data:
      title: Doorbell
      message: Someone is at the front door
      camera: camera.front_door
```

The `camera` line is optional. With it, a tap on the banner opens that camera live. Replace `camera.front_door` with the name of yours, which you find in Home Assistant in **Settings → Devices & services → Entities**.

Banners only work when the token comes from an administrator account. You can change the event name under **Advanced options** in the extension's settings. Turn on **Show Home Assistant notifications** to also see the ones Home Assistant adds to its own panel.

**If it doesn't connect,** the extension says why:

| Message                                    | What to do                                                                                                                                                                     |
| ------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Home Assistant refused the access token    | Create a new token (step 3) and paste it. DashHub tries a wrong token only once, because Home Assistant can block a PC that insists.                                           |
| Home Assistant isn't answering             | Open the address in a browser on the PC that runs DashHub. If the page doesn't open there either, try the address with numbers from the list, like `http://192.168.1.20:8123`. |
| Start the address with http:// or https:// | Change the start of the address as the message says.                                                                                                                           |
| The certificate isn't trusted              | If it is your own server at home, turn on **Accept a self-signed certificate** in the advanced settings.                                                                       |
| Home Assistant blocks this PC              | Open the file `ip_bans.yaml` in Home Assistant's configuration folder, remove the lines with this PC's address, then restart Home Assistant.                                   |

**Good to know**

- DashHub only follows the devices your pages use, and the lights it counts, so a big installation doesn't slow the screens down. The **Whole home** card, and the lights, blinds, sensors and scenes cards when no area is picked, follow the devices of every area.
- Lights react right away. Sensors refresh every 2 seconds at most, and a history curve every 5 minutes.
- Four live cameras can be open at the same time. On a screen that reaches your PC through a DashHub server, a camera shows pictures instead of live video.
- The weather tile shows the current weather, without the forecast. **Power use** shows what is drawn now, without the totals of the day.

Locks, alarms, doors and gates work like the rest: what goes on your screens is your call. Keep in mind that anyone who can touch a screen with control access can press the key. When you import a profile from someone else, every Home Assistant key arrives switched off until you check it.
