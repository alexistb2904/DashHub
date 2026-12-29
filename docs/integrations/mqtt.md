---
title: MQTT
description: Show and control what talks to your own MQTT broker, such as Zigbee2MQTT, Tasmota or ESPHome.
order: 130
---

# MQTT

Shows and controls anything that talks to your own MQTT broker (such as the Mosquitto add-on): Zigbee2MQTT, Tasmota, ESPHome, or your own scripts. It's separate from Home Assistant, which it doesn't need.

1. Turn on **MQTT** in **Editor → Extensions** and enter the **Broker address**, like `192.168.1.10`. Add the user name and password if your broker asks for them.
2. For an encrypted broker, turn on **Encrypted connection (TLS)**. If its certificate is one you made yourself, also turn on **Accept a self-signed certificate**, for a broker on your home network only.
3. After a few seconds, the extension's page says **Connected** and how many devices it found.

**Devices that announce themselves** show up on their own: sensors, switches, lights with their brightness, buttons, numbers, lists and blinds. In Zigbee2MQTT, turn on the **Home Assistant** integration in its settings for this, even without Home Assistant. Add the **MQTT device list** widget for all of them, or one room or device, and **MQTT device** for a single key. A tap switches it, and a long press opens its controls. Light colors aren't supported, and neither are lights announced with their own templates. DashHub follows up to 2,000 of these entities, and the extension's page says when there are more.

**Anything else** you can follow by its topic. Add the **MQTT value** widget and pick the topic in **What to show**. The list holds the topics your broker has kept or that arrive while you look, and you can also type one. If the message is JSON, **Value in the JSON** picks one part of it.

**Named values** are for conditions and automations. In the extension's settings, pick a topic under **Value 1: topic**, give it a name and, if you like, a unit. The next one appears once the first is filled in, up to 16. `+` in a topic stands for one level and `#` for everything after it: the value is then the last message that matched.

Actions for buttons, sliders and automations:

- **Publish an MQTT message**, with `{variables}` in the message and the option to keep it on the broker.
- **Switch a topic on or off**, with your own messages. Pick a named value in **Value that shows the state** so the button lights up and toggles from the real state.
- **Slider that publishes to a topic**, between the minimum and maximum you set.
- **Switch an MQTT device**, set its level, move a blind or pick one of its options.

A message only shows when it arrives, or when the broker kept it. "Last update" counts from the moment DashHub received it. When you import a profile from someone else, its MQTT keys arrive switched off until you check them.
