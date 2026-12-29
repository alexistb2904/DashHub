---
title: Elgato Stream Deck
description: Put DashHub buttons and widgets on a Stream Deck, share it with the Elgato app, and see the supported models.
order: 140
---

# Elgato Stream Deck

DashHub can put its buttons and widgets on the keys of an Elgato Stream Deck. It talks to the device over USB, the same way the Elgato app does, so only one of the two can use the keys at a time.

It was built against a simulated Stream Deck MK.2 and a simulated Stream Deck +, then tried on a real Stream Deck, where it works. [Stream Deck internals](../development/stream-deck-internals.md#what-was-tested) lists what the automated tests cover.

## Set it up

Stream Deck support is an extension, off until you turn it on. While it's off, DashHub doesn't look for a Stream Deck at all and the editor has no Stream Deck tab. Picking Stream Deck in the setup assistant turns it on. Otherwise, turn on "Stream Deck" in the extensions, and the tab appears in the editor.

1. Open the editor and pick Stream Deck in the switch at the top (next to Screens).
2. Plug the Stream Deck in. DashHub shows the model it found and its grid. Without a device, pick the model in the list, or choose "Another model (set the keys yourself)" and set the columns, the rows and the dials.
3. Choose the first page: a ready-made one (PC controls is the default) or a blank page. Then press "Create the grid". The keys appear as a grid, one square per key.
4. Add buttons and widgets from the library. Drag an item to move it, and drag an edge to spread it over more keys.

On a first install, the setup assistant offers Stream Deck next to the screens. Pick it there and DashHub creates the grid when you finish, then opens the editor on its keys.

Stream Deck pages live in the same deck as your screen pages. They use the same actions, sequences and states, and they are saved, exported and imported with the rest. Screens never show them.

The Stream Deck can have several pages. The action that changes page, placed on a key, moves the Stream Deck between them (next, previous, or a page you pick).

The page panel also lists ready-made pages: PC controls, This PC and Focus, plus Music, Discord voice and Live with OBS when their extensions (Now playing, Discord, OBS) are on and set up. A click adds the page, laid out for your grid. With dials it also gives them a job (volume, music, brightness, pages). Everything on it can be changed afterwards.

The page panel also has the settings of the device itself:

- "Key brightness". DashHub applies it when it takes the device, and again each time you move it.
- "Theme of the keys". See [The theme on the keys](stream-deck-keys.md#the-theme-on-the-keys).
- "Buttons that ask for a PIN". See [PIN codes](stream-deck-keys.md#pin-codes).
- "Turn the keys off". "Never" by default. With a delay of 5, 10, 30 or 60 minutes, the keys go dark once nobody has used the PC or the keys for that long, and also when the PC is locked. The first press lights them up again and does nothing else, so you never press a key you can't read.

## DashHub and the Elgato app

The Elgato app and DashHub both draw on the keys and read the presses, so they cannot share a Stream Deck. DashHub checks two separate things, and shows both above the keys when something keeps it from using them:

- whether the Elgato app is running
- whether DashHub can actually open the device over USB

While the Elgato app is running, DashHub writes nothing to the device, even if it could open it. You then get three choices:

- "Close the Elgato app". DashHub closes it (and the plugins it started), then takes the keys. If the system refuses, quit it yourself as below.
- "Keep the Elgato app". DashHub stays away from the device until you press "Use it with DashHub", including after the Elgato app is closed.
- "I quit it, try again". Quit the Elgato app yourself first: right click its icon near the clock, then Quit. Closing its window is not enough, it keeps running in the notification area.

DashHub closes the Elgato app only when you press that button. It never reads or writes Elgato profiles. They are files that belong to the Elgato app and DashHub does not touch them.

If another program holds the device and the Elgato app is not running, DashHub says it can't open it and tries again every few seconds.

Unplugging and plugging back needs nothing from you. DashHub lets go of the device, then repaints every key when it comes back.

## What DashHub does to the device

DashHub sends pictures (keys, touch strip, the Neo's small screen) and the brightness level, and reads key presses, dial turns and touches. That is all. It does not change the boot logo, the firmware or anything stored on the device. When DashHub lets go of the device (you remove its last page, turn the extension off, or DashHub quits), it asks the device to show its own logo again. When the Elgato app starts while DashHub is driving, DashHub stops at once and leaves the keys as they are, so it does not draw over what the Elgato app is about to show.

A Stream Deck with no Stream Deck page in DashHub is never opened for writing.

Elgato documents the USB protocol and states that using it is at the user's own responsibility and risk. The protocol pages are at <https://docs.elgato.com/streamdeck/hid/intro/>.

## Supported models

The MK.2 (15 keys) is the main target. The Stream Deck + (8 keys, 4 dials, touch strip) is driven in full. The library DashHub uses also knows the Mini, the XL, the Neo and the + XL (36 keys, 6 dials), and DashHub lists them. The automated tests cover the MK.2 and the +. The other models were not checked one by one.

On the + XL, the strip and the six dials take the first six columns of the editor, which does not match where they sit on the device. The Stream Deck Studio is not supported: its keys are not square and its dials have no strip. The Pedal has nothing to draw on and was not looked at.

DashHub drives one Stream Deck at a time, the first one it finds.

On Linux, the `.deb` and `.rpm` packages install a udev rule that gives the logged-in user access to Elgato devices. On macOS, nothing extra should be needed. Neither system was tested.
