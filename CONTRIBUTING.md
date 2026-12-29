# Contributing to DashHub

Thanks for helping. Bug reports, translations, docs, extensions and code are all welcome.

## Before you start

- **Bugs and ideas** go in [Issues](https://github.com/alexistb2904/DashHub/issues/new/choose). Search first, someone may have asked already.
- **Security problems** never go in a public issue. Follow [SECURITY.md](SECURITY.md).
- **A large change** (a new screen, a new extension in this repository, a change to the plugin API) starts with an issue, so we can agree on the approach before you spend time on it.
- **An extension of your own** doesn't need to live here. Publish it from your own repository and list it on the [marketplace](https://dashhub.alexistb.com/): [Write your first extension](docs/extensions/first-extension.md) explains how.

## The repository

| Folder | What it holds |
| --- | --- |
| `apps/server/` | The Python server: web server, actions, extension loader, casting, translations |
| `apps/ui/` | The Hub, the editor and the setup assistant (Preact, Vite, TypeScript) |
| `apps/desktop/` | The desktop app (Tauri 2, Rust) |
| `apps/android/`, `apps/android-legacy/` | The Android app (Kotlin), and the one for very old tablets |
| `apps/website/` | The website and the marketplace |
| `plugins/` | One built-in extension per folder |
| `engines/` | The screen recorder and the text recognition, run beside the server |
| `tools/`, `deploy/` | Scripts to build and check, and the files to host and package DashHub |
| `examples/`, `docs/` | Small working examples, and the documentation |

[Architecture](docs/development/architecture.md) goes further: the packages of the server, the folders of the interface, and how the programs talk to each other.

## Run it from source

You need Python 3.11 and Node.js with pnpm 10, plus Rust if you work on the desktop app.

```sh
./start.sh        # .\start.ps1 on Windows
```

It installs what is missing, then starts the server and the web app with live reload: the Hub at `http://localhost:5173/`, the editor at `http://localhost:5173/edit.html`. Your data goes in `data/` at the root of the repository, which Git ignores. [Run from source](docs/development/running-from-source.md) has the separate steps.

For the Android app, open `apps/android/` in Android Studio, or run `./gradlew :app:assembleDebug` in it with JDK 17 or 21.

## Checks

Run the checks for what you touched before you open a pull request. CI runs them on Windows, macOS and Linux. Python here is the one of `apps/server/.venv`.

| Area | Command |
| --- | --- |
| Server and extensions | `python tools/checks/test_all.py`, or with the files to run after it |
| Interface | `pnpm --dir apps/ui check` and `node --test "apps/ui/tests/unit/*.test.mjs"` |
| Interface in a browser | `pnpm --dir apps/ui build`, then `python tools/checks/test_all.py apps/ui/tests/browser/test_ui.py` (needs `playwright`) |
| Translations | `python apps/server/tests/i18n/test_i18n.py` |
| Documentation | `python tools/checks/test_docs.py` |
| Formatting | `npx prettier@3.10.3 --check .`, or `--write .` to fix it |
| Website | `pnpm --dir apps/website test` and `pnpm --dir apps/website typecheck` |
| Android app | `./gradlew :app:testDebugUnitTest` in `apps/android/` |

New logic comes with a test. Put it here:

| What you test | Where |
| --- | --- |
| The server | `apps/server/tests/<area>/test_<name>.py`, in the area named after the part you test |
| An extension | `plugins/<folder>/test_<name>.py` |
| A function of the interface | `apps/ui/tests/unit/<name>.test.mjs` |
| The Hub or the editor in a browser | `apps/ui/tests/browser/` |
| The website | `apps/website/tests/<name>.test.ts` |

A Python test is a plain script with asserts. It never calls a real service or a real device.

## Add something

**An extension in this repository**

1. Copy `plugins/_template/` to `plugins/<id>/`, and replace `template` with your id everywhere. [Write your first extension](docs/extensions/first-extension.md) and the pages after it explain each part.
2. Write its texts in the 16 languages, in `locales/`, and a `test_<id>.py`.
3. Add its page in `docs/integrations/` and its entry in `apps/website/server/extensions/builtin.json`, which the marketplace reads.

**A core widget**, one that comes with the interface: follow the list of files in [Built-in widget](docs/ai/builtin-widget.md). If the widget needs data or actions of its own, write an extension instead.

**A language**

1. Declare it in `ALL_LANGUAGES`, in `apps/server/dashhub/core/i18n.py`.
2. Add `apps/server/dashhub/locales/<language>.json` and an `apps/ui/src/i18n/<language>/` folder, with one file per area as in `en/`.
3. Add a `locales/<language>.json` for every extension of `plugins/`.

**A page of the documentation**

1. Create a file with a short name in lowercase and hyphens, in the folder of its readers: `getting-started`, `screens`, `using`, `integrations`, `server`, `extensions`, `reference` or `development`.
2. Start it with this, then write the same title as the only `#` heading:

    ```md
    ---
    title: Nest Hub and Google Cast displays
    description: One sentence of less than 160 characters.
    order: 20
    ---
    ```

    `order` places the page in its folder and is used once per folder.

3. Add its line to [docs/README.md](docs/README.md), the only index.
4. Link to other pages with relative paths, and to code with its GitHub address. `python tools/checks/test_docs.py` checks all of this.

The website publishes `extensions`, `reference`, `development` and `ai` at [/developers](https://dashhub.alexistb.com/developers). It reads the files when it is built, so there is nothing to do there.

## Conventions

- **Code.** Keep the change small and follow the code around it. A comment says why, when the code can't show it. It never repeats what the code does. Names are in English.
- **Text people read** (the interface, the docs, the site) is plain and short. Say what to do: "Enter a city to turn on the weather", not "No city".
- **Settings with known values** are a select that also accepts a custom value, never a bare text field.
- **Translations.** English is the source. A new string goes in every language: `apps/ui/src/i18n/<lang>/`, `apps/server/dashhub/locales/`, `apps/android/app/src/main/res/values-<lang>/` and each extension's `locales/`. `python tools/translations.py status` shows what is missing, except in the Android app. `test_i18n.py` checks that each language has the same keys as English and that every `t("…")` points to an existing key, and warns about unused keys. Native speakers can fix existing translations at any time, that kind of pull request is very welcome.
- **The plugin API.** A breaking change is logged in [docs/plugin-api-breaks.json](docs/plugin-api-breaks.json), and `plugins/_template/dashhub.json` stays current.
- **Privacy.** Data leaves the PC only when a feature needs it, and the setting's help text says so. Secrets go in `secret` fields, never in code or logs.

## Pull requests

1. Fork the repository and branch from `main`.
2. Make one change per pull request. A bug fix and a refactor are two pull requests.
3. Write commit messages as a short sentence in the imperative ("Let a profile switch on a state"), with a body that explains why when it isn't obvious.
4. Run the checks above, then fill in the pull request template.
5. For anything visible, add a screenshot or a short clip.

The maintainer reviews every pull request, often with questions or small change requests that keep the code consistent.

By contributing, you agree that your work is released under the [MIT License](LICENSE).

## Code of conduct

Everyone here follows the [code of conduct](CODE_OF_CONDUCT.md).
