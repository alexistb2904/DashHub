---
title: Move your pages to the server
description: Send your pages and their automations from a PC to the server, then its screens.
order: 80
---

# Move your pages to the server

**Pages.** On the linked PC, open Settings, Linked server and press "Send my pages to the server". DashHub copies each profile of the PC with its pages and the sequences they use, the same way a profile import does:

- An action that could act on its own (a command, a keyboard shortcut, an extension the server lacks) is turned off and marked for review. Check it in the server's editor and turn it back on.
- An action only the PC can run (its volume, its apps) is saved under the PC's name, so the server's screens run it on that PC.
- From the first linked PC, the copied pages follow the screen, which controls that PC by default. From another PC, the pages are pinned to it ("Always Living room PC") and its profiles follow its apps, so they keep acting on it from any screen.
- The automations attached to a profile or started by its tiles, and the API requests they use, are copied too. The automations are turned off and marked for review.
- The settings of the extensions are not copied, and a photo or video folder has to be picked again on the server.
- Pressing the button again adds another copy.
- On a fresh server, the copy replaces its single empty page, so the screens open on your pages. When the PC's pages are not all in profiles, they arrive in one profile named after the PC ("Pages from Office PC"), with all its sequences and automations.
- The message after the copy says how many actions wait for review, with a button that opens them.

The button needs the "Edit the server's pages" right. Right after linking, DashHub offers the same copy when the server is empty.

**Screens.** DashHub cannot move a screen from a PC to the server by itself yet. To keep a screen on when the PC is off, pair it to the server:

- **Phone, tablet or browser.** Open the server's screens address on it (or scan the QR code of "Connect a screen" in Settings, Devices), then allow it in the server's Settings, Devices.
- **Android app.** In the server's editor, open Settings, Companion Apps and choose "Pair an Android device", then scan the code with the app.
- **Cast.** Add the TV in the server's Settings, Devices and remove it from the PC. This needs host networking, see [Docker networking and Cast](networking-cast.md).
- **Stream Deck.** Plug it into the server, see [Stream Deck on the server](hardware.md#stream-deck-on-the-server).

Then remove the screen from the PC's Devices.
