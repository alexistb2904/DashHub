---
title: Stream Deck internals
description: The Stream Deck library, tests without a device, the Elgato SDK and what was tested.
order: 120
---

# Stream Deck internals

## What the library can do

DashHub drives the device with the Python `streamdeck` library (version 0.10.0), over its own HID transport.

| Model | Keys | Dials | Touch strip or screen | Lights | In DashHub |
| --- | --- | --- | --- | --- | --- |
| Original, MK.2, 15-key module | 15 (5 × 3), 72 px |  |  |  | Yes |
| Mini, Mini MK.2, 6-key module | 6 (3 × 2), 80 px |  |  |  | Yes |
| XL, 32-key module | 32 (8 × 4), 96 px |  |  |  | Yes |
| Neo | 8 (4 × 2), 96 px, and 2 touch keys |  | Info screen 248 × 58 | Touch key LEDs | Yes |
| + | 8 (4 × 2), 120 px | 4, push and turn | Touch strip 800 × 100: tap, long press, swipe |  | Yes |
| + XL | 36 (9 × 4), 112 px | 6, push and turn | Touch strip 1200 × 100 |  | Yes |
| Studio | 32 (16 × 2), 80 × 120 px | 2, push and turn |  | Knob colour, a ring of 24 LEDs | Not yet |
| Pedal | 3 pedals, no picture |  |  |  | Not yet |

What the library gives: a picture per key, part or all of the touch strip, the Neo screen, brightness, the Elgato logo, serial and firmware numbers, and events for keys, dials and touches. A touch on the strip is reported once it ends: there is no live finger tracking.

What the hardware also does, per Elgato's protocol pages, and DashHub could add later: a plain colour on a key without sending a picture, one picture across the whole panel gaps included, the sleep timer, and the LED ring of the Studio's dials, which would make a natural level meter. Elgato documents nothing that lets two programs share a device or one take it from the other.

## Test without a Stream Deck

In the Stream Deck mode, open "Test without a Stream Deck" and switch on "Simulate a Stream Deck". Under "Simulated model", pick the MK.2 or the Stream Deck +. The pretend device goes through the same USB messages as a real one, so detection, pictures, presses, dials and touches use the real code. Its switches let you:

- unplug it and plug it back
- pretend the Elgato app is running
- pretend another program holds the device
- use the device from the editor ("A click presses the key, touches the strip or pushes the dial"). Scroll over a dial to turn it

While the simulation is on, a real Stream Deck is ignored. Switch it off before testing a real one.

## The Elgato plugin SDK

Elgato also offers a plugin SDK (<https://docs.elgato.com/streamdeck/sdk/guides/devices/>). A plugin runs inside the Elgato app, in Node.js, and adds actions the user places on keys. DashHub does not need one, and this version does not ship one. Here is what a plugin would add and where it stops.

What it would bring:

- DashHub actions on keys without quitting the Elgato app. The Elgato profiles, folders and other plugins keep working beside them. This is the only way to use both at once.
- Reliable detection. The plugin is told when a device connects or disconnects, with its name, its type and its grid size. DashHub could stop guessing whether the Elgato app is the one holding the device.
- Live state on a key. A plugin can set a key's picture and title when DashHub's state changes, and it receives key down and key up.
- Dials. An action can be placed on a dial of a Stream Deck +. The plugin then receives its turns, its pushes and the touches on its part of the strip, and draws that part with a layout (a title, an icon, a value and a bar).

Where it stops:

- The user builds the layout by hand in the Elgato app, one action at a time. A plugin cannot place keys, and it cannot read or change the user's own profiles. It can only switch to profiles shipped inside the plugin.
- No widget across several keys. Nothing in the SDK lets one action cover several keys, so a gauge or a player spread over keys would be several unrelated actions to line up by hand.
- A picture or a title the user set on the key wins over what the plugin sends.
- An action has two states at most. More states mean drawing the picture ourselves, which works.
- Windows and macOS only, with Stream Deck 7.1 or later. There is no Elgato app on Linux.
- One more thing to install and keep up to date, written in Node.js.

Recommendation: keep direct USB as the way to drive the device, because it gives DashHub's editor, widgets across keys, and dials set per page. Direct USB already covers the dials and the strip, so a plugin is not needed for them.

A bridge plugin is still worth building later for people who want to keep the Elgato app. It would be small: the plugin connects to DashHub on the same PC and offers two actions, a "DashHub button" for a key and a "DashHub dial" for a dial. Each one mirrors a DashHub button or dial job, with its live picture, and sends presses and turns back to DashHub. The layout would then be made in the Elgato app, and DashHub would leave the USB device alone, as it already does while the Elgato app runs. It would be an option beside USB. It is not built.

## What was tested

Everything below ran against the simulated MK.2 and the simulated Stream Deck +, in automated tests (`apps/server/tests/stream_deck/test_streamdeck.py`) and by hand in the editor. DashHub has since been tried on a real Stream Deck and works. The last column lists what is worth checking on each model.

| Area | With the simulated device | Worth checking on your model |
| --- | --- | --- |
| Detection | Model, grid, serial and firmware are read. The editor shows them | That Windows lets DashHub open the device, and that the MK.2 answers as the simulation does |
| Key pictures | 72 px pictures are sent for every key, rotated the way the MK.2 expects | Orientation, colours, sharpness and brightness on the real keys |
| First-run assistant | Picking Stream Deck shows the detection and the conflict choices, creates the profile and opens the editor on the keys | The same with a real device |
| Button with live state | A press runs the action, the key changes with the state. Long press and page change work | Press feel and timing, long press and double tap on real keys |
| Gauge across keys | The value is on the first key, the bar on the next follows it | That the two keys line up visually across the gap |
| Timer, slider, player, Discord | Presses reach the right command. Timer start, pause and reset checked end to end | The same on real keys. Discord, the player and the volume were only driven with stand-ins in the automated test, never on the build machine itself |
| Dials (Stream Deck +) | Each job was turned and pushed in the automated test: follow, level, music, pages, own actions. In the editor, a dial was set, reset and turned from the simulator | Turn direction, how fast a level moves per click, and the push on real dials |
| Touch strip (Stream Deck +) | An 800 × 100 picture is sent. Touches on each half, a long touch and a swipe reach the right item | Orientation and colours of the strip, where touches land, and whether a swipe is reported the same way |
| Ready-made pages | Laid out without overlap on 5 × 3, 3 × 2, 8 × 4 and 4 × 2 with dials. Added from the editor on the simulated + | How they look on real keys |
| Neo touch keys and screen, + XL | Not tested, written from the library's description of these models | Everything |
| Elgato conflict | With the app flagged as running, DashHub writes nothing. Keep and retry both work | That the real Elgato app is detected by its process name, and what Windows answers when both want the device |
| PIN, levels, timer duration | Right and wrong codes, the lock after five of them, the 3 second hold, levels and minutes typed on the keys | How the number pad reads on the real keys, and whether 3 seconds feels right |
| Themes | Corners, colours, a theme for the keys only | Light themes and wallpapers on real keys, which look brighter than a monitor |
| Turning the keys off | Dark after the delay, the first press only lights them | That it follows the PC's own idle time and its lock |
| Unplug and plug back | DashHub lets go, then repaints all keys | The same with a real cable, and after the PC sleeps |
| Other models, Linux, macOS | Not tested | Everything |

Known limits of this version: one Stream Deck at a time, and no Stream Deck Studio.
