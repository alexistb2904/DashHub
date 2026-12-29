---
title: OSC
description: Talk to VRChat, QLab, Resolume, TouchDesigner, REAPER and other OSC apps.
order: 300
---

# OSC

OSC lets apps such as VRChat, QLab, Resolume, TouchDesigner and REAPER talk over the network. Turn OSC on in the app, then turn on the **OSC** extension and press **Add an app**. For VRChat, QLab, Resolume, REAPER and Ableton Live (with AbletonOSC), the ports are filled in and the common controls are listed. TouchDesigner has its ports filled in. For any other app, type the port it shows in its OSC settings.

- **Send:** press, turn on or off, set a level, or send any value to an address such as `/example/1`. You can choose the type of the value (number, whole number, text, on or off) or leave it on **Automatic**. Several values are separated with commas.
- **Receive:** make the other app send to this computer on port 9100 (**Port DashHub listens on**, under **Advanced options**). Under **What apps can control in DashHub**, press **Add a control**, move it in the other app, and choose what it does: move a slider or run actions. What an app sends back also shows on your keys and sliders.
- The **OSC mixer** page has eight faders, eight switches and eight buttons to link to any app.

OSC has no password. DashHub listens only to apps on the same computer until you choose **Every device on my network** under **Who can control DashHub with OSC**, in the **Advanced options**. It sends only to computers on your own network. An OSC or MIDI message can only start what you chose for it: its content is a value, never a command.
