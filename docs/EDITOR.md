# The editor, profiles and sharing

<img src="media/editor.webp" alt="The DashHub editor with a widget library on the left, a live preview of the Hub in the middle and the settings of the selected music player on the right" width="100%">

The first time you open the editor, a short tutorial walks you through it on a practice page: place a widget, move and resize it, add a page, hide the side bar. Do what the card asks and it moves on by itself. Nothing you do there touches your own pages, and you can leave it at any step.

**Settings → Tutorials** plays it again, whole or by chapter: first steps, buttons that do more, profiles, themes and screensaver, extensions, automations, macros, sequences and API requests.

Pages slide with a swipe. Widgets go anywhere on a free grid in half-button steps, from 0.5 × 2 up to 4 × 2 and beyond.

A button can run several actions in a row, branch on a condition, do something else on a long press or a double tap, and change its look when a variable changes. Automations run actions on their own at startup, at a set time, when a condition turns true, or when you press a keyboard shortcut or click a mouse button.

**New automation** asks what should start it, then what it does, then lets you try it and turn it on. **See every setting** shows everything on one page. A shortcut can be several keys at once, or a key with a mouse button, and you can limit it to some hours, some days or one app. The actions can run once, or repeat until you do the shortcut again. **Record what I do** turns your own keys and clicks into actions. [Logic](LOGIC.md#automations) has the details.

**Profiles** group pages, for streaming, work or games. A profile has a name, an icon, its pages and its own [navigation bar](SCREENS.md#the-navigation-bar) when you want one. It opens when you choose it, with an app or a game, at set times, or when something happens such as a call. **Sequences** are named action lists that several buttons can call, so you fix them in one place. A profile exports to a JSON file you can import on another PC (see [Import and export](#import-and-export)).

**Page catalogue** has more than a hundred ready-made pages, and profiles that group them. Under **Activities** you find profiles for gaming, Discord, streaming, sim racing, office work, calls, music, the smart home and more. Some open by themselves: Gamer while a game runs, Calls and presentations during a call, Bedside and desk clock from 9 PM to 7 AM. Under **Programs** there is a profile for Photoshop, Premiere Pro, After Effects, Illustrator, DaVinci Resolve, Blender, Figma, Audacity, VS Code, IntelliJ IDEA, Excel, PowerPoint, web browsers, Minecraft, BeamNG.drive and rally games, with the shortcuts of each program on big keys. It opens when the program comes to the front. If you changed a shortcut in the program, edit its key.

**Create this profile** adds the profile with the pages you ticked. A second line on a key, such as "Hold: every track", says what a long press does.

Every integration lives in its own extension folder, and you turn each one on or off in the editor. DashHub's own extensions (sound, hardware, keyboard, mouse, computer...) are on from the start and can be turned off the same way. A simple extension is a Python file of about thirty lines: start from the template in [plugins/_template/](../plugins/_template/) and read [PLUGINS.md](PLUGINS.md).

## Import and export

**Editor → Profiles → Export** saves a profile with its pages and the sequences they call, as a JSON file. **Export every page** saves the whole deck. The layout and the plain settings stay. Everything that could hold a secret is left out: header values, address parameters and any odd-looking part of an address path, request bodies, and the text of typed texts, commands and scripts. Whatever was left out shows up on import as a field to fill in again. The file isn't copied to your clipboard, and your own profile isn't changed.

To have an AI assistant build a profile for you, click **Let your AI build it**: DashHub copies a prompt for ChatGPT, Claude, Gemini or another one, and you paste the answer back in the same window. **Let your AI design it**, in the Themes store, does the same for a theme. Both are also in the first setup. The guides behind them are [HUB_CREATOR.md](../HUB_CREATOR.md) and [THEME_CREATOR.md](../THEME_CREATOR.md).

**Import** reads a profile file, or a `deck.json` from an older DashHub. Before anything changes, DashHub shows what the file holds: the pages, the extensions it needs that you don't have, and the actions it will switch off. Nothing runs during the import. The pages arrive as a new profile next to yours. Actions that run commands, open apps, sleep or shut down the PC, type text, call the network, or act on any Home Assistant device or service stay off, and so do actions from missing extensions and every imported automation, until you turn each one on in the editor.
