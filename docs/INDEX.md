# Documentation index

Every file in `docs/` and what it is for. AI agents: start with the `ai/` files, they are dense and complete, then open the human docs only for depth.

## For AI agents

| File                                                 | Use it to                                                                                                                              |
| ---------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------- |
| [ai/extension.md](ai/extension.md)                   | Build an extension (plugin) with the plugin API: Python backend, `widget.js`, `widget.css`, locales, `dashhub.json`, tests, publishing |
| [ai/custom-html-widget.md](ai/custom-html-widget.md) | Write a custom HTML widget in the editor: sandbox, manifest, settings, state, actions, sharing                                         |
| [ai/builtin-widget.md](ai/builtin-widget.md)         | Add a built-in widget to DashHub's own code in `apps/ui/src/widgets/`: every file to touch, tests, checks                                  |

## Extensions and widgets (human docs)

| File                                             | For                                                                                                                                 |
| ------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------- |
| [PLUGINS.md](PLUGINS.md)                         | Guided tour of writing a plugin, from the template to your own widget                                                               |
| [PLUGIN_API.md](PLUGIN_API.md)                   | Plugin reference: every attribute, decorator, field kind and widget helper                                                          |
| [plugin-api-breaks.json](plugin-api-breaks.json) | Log of breaking plugin API changes, read by the marketplace                                                                         |
| [extension-union.md](extension-union.md)         | Design note: extensions across a server and its linked PCs, the `scope = "local" \| "network"` attribute (the note calls it `runs`) |
| [OCR_PACK.md](OCR_PACK.md)                       | The optional OCR pack shipped apart from the installer (`engines/ocr/`)                                                    |
| [WEBHOOKS.md](WEBHOOKS.md)                       | Webhooks: put values, banners and pages on the screens from any program                                                             |
| [LOGIC.md](LOGIC.md)                             | How buttons, conditions, states and automations are stored and run                                                                  |
| [../plugins/\_template/](../plugins/_template/)  | Working plugin template to copy                                                                                                     |

## Using DashHub

| File                                           | For                                                                               |
| ---------------------------------------------- | --------------------------------------------------------------------------------- |
| [SETUP.md](SETUP.md)                           | Installing DashHub, the first-run assistant, themes and platform support          |
| [SCREENS.md](SCREENS.md)                       | Which screens work: Cast displays, browsers, Echo Show                            |
| [ANDROID.md](ANDROID.md)                       | The Android Companion app: pairing, dedicated tablet mode, USB and ADB            |
| [EDITOR.md](EDITOR.md)                         | The editor, profiles, sequences, import and export                                |
| [AI_AGENTS.md](AI_AGENTS.md)                   | Following AI coding agents from the Hub and installing their hooks                |
| [DISCORD.md](DISCORD.md)                       | Linking Discord, step by step                                                     |
| [INTEGRATIONS.md](INTEGRATIONS.md)             | Every other app and device: streaming, music, smart home, work, NAS, windows      |
| [ACTIVITY.md](ACTIVITY.md)                     | Local activity tracking, widgets, privacy and automations                         |
| [STREAMDECK.md](STREAMDECK.md)                 | Elgato Stream Deck keys: setup, the Elgato app, what was tested                   |
| [STREAMDECK_TEST_FR.md](STREAMDECK_TEST_FR.md) | Test protocol for the Stream Deck build, in French, for testers with the hardware |
| [DESKTOP.md](DESKTOP.md)                       | Widgets on the computer's own desktop: setup, cost, what was tested               |
| [PRIVACY.md](PRIVACY.md)                       | Who can connect, and what data leaves the PC                                      |

## Platforms and server

| File                           | For                                                                    |
| ------------------------------ | ---------------------------------------------------------------------- |
| [LINUX.md](LINUX.md)           | Installing and running on Linux, and what each integration needs       |
| [MACOS.md](MACOS.md)           | Permissions, limits and the validation checklist on macOS              |
| [SERVER.md](SERVER.md)         | DashHub Server: Docker or systemd, linked PCs, rights, Cast networking |
| [SERVER_FR.md](SERVER_FR.md)   | Server quick start, in French                                          |
| [SERVER-DEV.md](SERVER-DEV.md) | Releasing and testing DashHub Server                                   |

## Building and releasing

| File                 | For                                                                        |
| -------------------- | -------------------------------------------------------------------------- |
| [BUILD.md](BUILD.md) | Running from source, building the desktop app, releasing, how updates work |
| [MSIX.md](MSIX.md)   | Building the Microsoft Store package (MSIX)                                |

## Elsewhere

- Public guides on the market site (custom HTML, widgets, publishing, API requests, MCP, themes, server): sources in `apps/website/app/routes/docs/`.
- Images used by these docs: `media/`.
