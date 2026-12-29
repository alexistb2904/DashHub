---
title: Import and export
description: Save a profile to a file, share it, import one, or let your own AI build one.
order: 70
---

# Import and export

**Editor → Profiles → Export** saves a profile with its pages, its automations and sequences and the sequences they call and the automations they start, as a JSON file. Vision automations are left out. **Export every page** saves the whole deck. The layout and the plain settings stay. Everything that could hold a secret is left out: header values, address parameters and any odd-looking part of an address path, request bodies, and the text of typed texts, commands and scripts. The messages your automations show stay in the file, like the names of your buttons, unless they hold an address or a long code. Whatever was left out shows up on import as a field to fill in again. The file isn't copied to your clipboard, and your own profile isn't changed.

To have an AI assistant build a profile for you, click **Let your AI build it**: DashHub copies a prompt for ChatGPT, Claude, Gemini or another one, and you paste the answer back in the same window. **Let your AI design it**, in the Themes store, does the same for a theme. Both are also in the first setup. The guides behind them are [HUB_CREATOR.md](https://github.com/alexistb2904/DashHub/blob/main/HUB_CREATOR.md) and [THEME_CREATOR.md](https://github.com/alexistb2904/DashHub/blob/main/THEME_CREATOR.md).

**Import** reads a profile file, or a `deck.json` from an older DashHub. Before anything changes, DashHub shows what the file holds: the pages, the extensions it needs that you don't have, and the actions it will switch off. Nothing runs during the import. The pages arrive as a new profile next to yours. Actions that run commands, open apps, sleep or shut down the PC, type text, call the network, or act on any Home Assistant device or service stay off, and so do actions from missing extensions until you approve them. If the file has automations, one switch says whether to turn them on. Those that hold something to approve stay off until you do, and those their author had turned off stay off. In the catalogue, a profile with ready-made automations has the same kind of switch. On a profile, **Automations and sequences** lists what travels with it, and lets you add or remove some.
