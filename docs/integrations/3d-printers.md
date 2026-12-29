---
title: 3D printers
description: Follow up to three printers with Klipper, OctoPrint or Bambu Lab.
order: 560
---

# 3D printers

Shows up to three printers: state, progress, time left and finish time, layer, file name, nozzle and bed temperatures. On Klipper and OctoPrint, it can also pause, resume or cancel a print.

1. Turn on **3D printers** in **Editor → Extensions**.
2. For **Printer 1**, pick the type and enter a name and the printer's IP address (your printer's screen or your router's device list shows it). Printers 2 and 3 are under **Advanced options**.
    - **Klipper:** the address of the printer or of the small computer running Klipper. You only need a key if Moonraker asks for one.
    - **OctoPrint:** in OctoPrint, open **Settings → Application Keys**, create a key and paste it in DashHub. On OctoPi the address alone works. On another setup, add `:5000` after it, like `192.168.1.35:5000`.
    - **Bambu Lab:** enter the printer's serial number and its **LAN access code**, both shown in the printer's network settings.
3. Add the **3D printers** widget (or **One 3D printer**) to a page.

To pause, resume or cancel a print, tap the widget, then tap the button twice. **Pause the print**, **Resume the print** and **Cancel the print** are also in the library as buttons, and they ask you to confirm. With several printers, pick which one in the button's settings. On a Stream Deck, the widget has a key for each command, and with several printers (or a single key) you press the printer itself to pause or resume it. Each one asks for a second press. The OctoPrint key must belong to a user who is allowed to print. Klipper runs your own `PAUSE`, `RESUME` and `CANCEL_PRINT` macros.

Bambu Lab printers stay read only. They accept commands from other apps only in developer mode, which disconnects the printer from Bambu's cloud.

DashHub talks straight to your printers at the addresses you enter, and nothing goes to a cloud service. Keys and access codes stay on this PC, and screens only get the printer's name and job. Bambu Lab printers can't prove who they are, so DashHub only connects to one at an address on your home network.

A banner shows when a print finishes or fails (switch **Tell me when a print ends** off to stop it). For buttons and automations: `printers.printing`, `printers.any_printing`, `printers.list.0.state`, `printers.list.0.progress`…
