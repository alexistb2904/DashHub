# The editor, profiles and sharing

<img src="media/editor.webp" alt="The DashHub editor with the library on the left, a live preview of the page in the middle and, on the right, the settings of the selected widget stack, which shows the call, the song or the weather" width="100%">

The first time you open the editor, a short tutorial walks you through it on a practice page: place a widget, move and resize it, add a page, hide the side bar. Do what the card asks and it moves on by itself. Nothing you do there touches your own pages, and you can leave it at any step.

**Settings → Tutorials** plays it again, whole or by chapter: first steps, buttons that do more, profiles, themes and screensaver, extensions, automations, macros, sequences and API requests.

Pages slide with a swipe. Widgets go anywhere on a free grid in half-button steps, from 0.5 × 2 up to 4 × 2 and beyond. Drop an item on another one and they trade places.

A page always fits its screen, upright phones included: add rows and everything gets smaller. To scroll instead, click an empty spot of the page and turn on **Let this page scroll** under **Grid**, then choose how many rows show at once. With 10 rows and 5 on screen, a swipe reaches the other 5. Pick a phone in the screen list above the preview to set this for that phone alone.

A button can run several actions in a row, branch on a condition, do something else on a long press or a double tap, and change its look when a variable changes. Automations run actions on their own at startup, at a set time, when a condition turns true, or when you press a keyboard shortcut or click a mouse button.

**New automation** asks what should start it, then what it does, then lets you try it and turn it on. **See every setting** shows everything on one page. A shortcut can be several keys at once, or a key with a mouse button, and you can limit it to some hours, some days or one app. The actions can run once, or repeat until you do the shortcut again. **Record what I do** turns your own keys and clicks into actions. [Logic](LOGIC.md#automations) has the details.

**Profiles** group pages, for streaming, work or games. A profile has a name, an icon, its pages and its own [navigation bar](SCREENS.md#the-navigation-bar) when you want one. It opens when you choose it, with an app or a game, at set times, or when something happens such as a call. **Sequences** are named action lists that several buttons can call, so you fix them in one place. A profile exports to a JSON file you can import on another PC (see [Import and export](#import-and-export)).

**Page catalogue** has more than a hundred ready-made pages, and profiles that group them. Under **Activities** you find profiles for gaming, Discord, streaming, sim racing, office work, calls, music, the smart home and more. Some open by themselves: Gamer while a game runs, Calls and presentations during a call, Bedside and desk clock from 9 PM to 7 AM. Under **Programs** there is a profile for Photoshop, Premiere Pro, After Effects, Illustrator, DaVinci Resolve, Blender, Figma, Audacity, VS Code, IntelliJ IDEA, Excel, PowerPoint, web browsers, Minecraft, BeamNG.drive and rally games, with the shortcuts of each program on big keys. It opens when the program comes to the front. If you changed a shortcut in the program, edit its key.

**Create this profile** adds the profile with the pages you ticked. A second line on a key, such as "Hold: every track", says what a long press does.

Every integration lives in its own extension folder, and you turn each one on or off in the editor. DashHub's own extensions (sound, hardware, keyboard, mouse, computer...) are on from the start and can be turned off the same way. A simple extension is a Python file of about thirty lines: start from the template in [plugins/_template/](../plugins/_template/) and read [PLUGINS.md](PLUGINS.md).

## The AI assistant

The **AI** button, at the bottom right of the editor, opens a conversation about the page you are on. Ask it to redo the page, to build one from your Home Assistant devices, or to make a profile, an automation or a sequence. It reads the real names from your PC first, then changes the deck in front of you. One **Undo** takes back everything it did for a message.

It builds pages that follow what you do: stacks that show your call, then your music, then the clock, widgets that only appear when they are useful, keys that say their state, tiles that change color when something needs you. It takes ideas from the ready-made pages of the catalog, and follows the style of your theme, by its name and its colors, unless you ask for another.

Ask it for a custom widget and it writes a Custom HTML one: "a candle that burns down with my timer", "a retro radio for my music". A few words are enough, because it picks the idea, the style and the details itself, and takes its colors from your theme. Name a style if you want one, such as pixel art, a poster or brushed metal. To change it afterward, select the widget and say what to change. The widget reaches no website until you allow it.

Choose the AI in **Settings → AI assistant**: your ChatGPT subscription, OpenAI, OpenRouter, Ollama, LM Studio, or any address that speaks the OpenAI format. Pick a model that can call tools, or it can only talk.

Choose the model and its effort under the message box, or in the settings. DashHub picks none for you: big models and a high effort answer better, but use up a plan or credit faster. Leave the effort on automatic to use the model's own.

With **Manual**, each change comes as a card that shows the result: the page drawn small, a custom widget already running, or what starts an automation and what it does, step by step. For a page, it lists what each key does, what is in the stacks and when each part shows. You accept or refuse. **Allow everything** lets it work without asking, actions and extensions included. Switch between the two under the message box or in the settings.

With a ChatGPT subscription, the panel shows how much of your 5-hour and weekly limits is used. The ChatGPT sign-in doesn't give these numbers, so they come from the Codex app on this PC when it uses the same account.

The **i** button at the top of the panel shows what the conversation has used so far: the tokens read, the ones that came from the cache, and the ones written. To use fewer, DashHub sends the open page instead of the whole deck, and only what was said in your earlier messages, without the lookups the AI made for them. Start a new conversation when you move on to something else.

The microphone writes what you say. The first time, DashHub asks before it downloads a dictation model (Nemotron 3.5 by default, about 500 MB). In the settings you can change the model, remove it or install it again.

What is sent, and to whom, is in [Privacy](PRIVACY.md#what-leaves-your-pc). To use an AI app outside DashHub instead, turn on the MCP extension.

## Import and export

**Editor → Profiles → Export** saves a profile with its pages, its automations and sequences and the sequences they call and the automations they start, as a JSON file. Vision automations are left out. **Export every page** saves the whole deck. The layout and the plain settings stay. Everything that could hold a secret is left out: header values, address parameters and any odd-looking part of an address path, request bodies, and the text of typed texts, commands and scripts. The messages your automations show stay in the file, like the names of your buttons, unless they hold an address or a long code. Whatever was left out shows up on import as a field to fill in again. The file isn't copied to your clipboard, and your own profile isn't changed.

To have an AI assistant build a profile for you, click **Let your AI build it**: DashHub copies a prompt for ChatGPT, Claude, Gemini or another one, and you paste the answer back in the same window. **Let your AI design it**, in the Themes store, does the same for a theme. Both are also in the first setup. The guides behind them are [HUB_CREATOR.md](../HUB_CREATOR.md) and [THEME_CREATOR.md](../THEME_CREATOR.md).

**Import** reads a profile file, or a `deck.json` from an older DashHub. Before anything changes, DashHub shows what the file holds: the pages, the extensions it needs that you don't have, and the actions it will switch off. Nothing runs during the import. The pages arrive as a new profile next to yours. Actions that run commands, open apps, sleep or shut down the PC, type text, call the network, or act on any Home Assistant device or service stay off, and so do actions from missing extensions until you approve them. If the file has automations, one switch says whether to turn them on. Those that hold something to approve stay off until you do, and those their author had turned off stay off. In the catalogue, a profile with ready-made automations has the same kind of switch. On a profile, **Automations and sequences** lists what travels with it, and lets you add or remove some.
