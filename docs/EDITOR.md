# The editor, profiles and sharing

<img src="media/editor.webp" alt="The DashHub editor with a widget library on the left, a live preview of the Hub in the middle and the settings of the selected music player on the right" width="100%">

Pages slide with a swipe. Widgets go anywhere on a free grid in half-button steps, from 0.5 × 2 up to 4 × 2 and beyond.

A button can run several actions in a row, branch on a condition, do something else on a long press or a double tap, and change its look when a variable changes. Automations run actions on their own at startup, at a set time, when a condition turns true, or when you press a keyboard shortcut or click a mouse button.

**Profiles** group pages, for streaming, work or games. Each screen can select a profile manually or follow the triggers configured in the editor. **Sequences** are named action lists that several buttons can call, so you fix them in one place. A profile exports to a JSON file you can import on another PC (see [Import and export](#import-and-export)).

Every integration lives in its own extension folder, and you turn each one on or off in the editor. DashHub's own extensions (sound, hardware, keyboard, mouse, computer...) are on from the start and can be turned off the same way. A simple extension is a Python file of about thirty lines: start from the template in [plugins/_template/](../plugins/_template/) and read [PLUGINS.md](PLUGINS.md).

## Import and export

**Editor → Profiles → Export** saves a profile with its pages and the sequences they call, as a JSON file. **Export every page** saves the whole deck. The layout and the plain settings stay. Everything that could hold a secret is left out: header values, address parameters and any odd-looking part of an address path, request bodies, and the text of typed texts, commands and scripts. Whatever was left out shows up on import as a field to fill in again. The file isn't copied to your clipboard, and your own profile isn't changed.

To have an AI assistant build a profile for you, give it [HUB_CREATOR.md](../HUB_CREATOR.md) and ask for a hub that fits you. It writes a profile file that you import here.

**Import** reads a profile file, or a `deck.json` from an older DashHub. Before anything changes, DashHub shows what the file holds: the pages, the extensions it needs that you don't have, and the actions it will switch off. Nothing runs during the import. The pages arrive as a new profile next to yours. Actions that run commands, open apps, sleep or shut down the PC, type text, call the network, or act on any Home Assistant device or service stay off, and so do actions from missing extensions and every imported automation, until you turn each one on in the editor.
