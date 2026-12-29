---
title: MIDI
description: Send and receive MIDI with your keyboards, controllers, synths and music software.
order: 290
---

# MIDI

Turn the **MIDI** extension on, plug in your keyboard, controller or synth, or start your music software, then press **Add** next to its name. DashHub opens only the devices you add.

Three things then work:

- **Send:** keys, sliders and automations play notes, change a control (CC), choose a sound (Program Change), bend the pitch, or press play, stop and record in your music software.
- **Receive:** press **Learn a button or a fader**, move it on your controller, and choose what it does: move a DashHub slider or run actions. **Follow DashHub** sends the value back, to light a button or move a motorized fader.
- **Show:** the notes held, the controls and the pitch wheel of the device can be used in states, conditions and automations.

The **MIDI mixer** page has eight channels with volume and pan, and the **MIDI instrument** page has a piano, pads and knobs.

- On Windows, a device can be used by one program at a time. If it's busy, close the other program. To control music software on the same PC, install a virtual MIDI cable such as loopMIDI and choose it in both programs.
- On a Mac and on Linux, DashHub can show itself to your music software as a MIDI device: turn on **Lets music software on this computer see DashHub as a MIDI device**.
- Bluetooth MIDI devices show up once they're paired with the computer.
- The device must be plugged into the machine that runs DashHub. In Docker, pass `/dev/snd` to the container.
- A DashHub started from its source with Python 3.13 or later has no MIDI. The installers and the Docker image have it.
