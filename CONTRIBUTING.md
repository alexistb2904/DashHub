# Contributing to DashHub

Thanks for helping. Bug reports, translations, docs, extensions and code are all welcome.

## Before you start

- **Bugs and ideas** go in [Issues](https://github.com/alexistb2904/DashHub/issues/new/choose). Search first, someone may have asked already.
- **Security problems** never go in a public issue. Follow [SECURITY.md](SECURITY.md).
- **A large change** (a new screen, a new extension in this repository, a change to the plugin API) starts with an issue, so we can agree on the approach before you spend time on it.
- **An extension of your own** doesn't need to live here. Publish it from your own repository and list it on the [marketplace](https://dashhub.alexistb.com/): [How extensions work](docs/extensions/overview.md) explains how.

## The repository

| Folder       | What it holds                                                                                                     |
| ------------ | ----------------------------------------------------------------------------------------------------------------- |
| `server/`    | The Python server: web server, action engine, extension loader, casting, translations                             |
| `plugins/`   | One built-in extension per folder. `_template/` is a starting point, `_shared/` holds code several extensions use |
| `web/`       | The Hub, the editor and the setup assistant (Preact, Vite, TypeScript)                                            |
| `desktop/`   | The desktop app (Tauri 2, Rust): window, tray icon, updates                                                       |
| `companion/` | The Android app (Kotlin)                                                                                          |
| `market/`    | The website and the marketplace                                                                                   |
| `packaging/` | The server bundle, the installers and the test runner                                                             |
| `docs/`      | The guides linked from the README                                                                                 |

## Run it from source

You need Python 3.11, Node.js with pnpm 10, and Rust only if you work on the desktop app. [Run from source](docs/development/running-from-source.md) has the details.

```sh
python -m venv apps/server/.venv
apps/server/.venv/bin/python -m pip install -r apps/server/requirements.txt   # apps/server\.venv\Scripts\python on Windows
pnpm --dir web install
pnpm --dir web build
cd server && .venv/bin/python -m dashhub
```

The server keeps its data in `data/` at the root of the repository. Open `http://127.0.0.1:<port>/app`, the port is in `data/settings.json`. For the web app with live reload, run `pnpm --dir web dev` while the server runs.

For the Android app, open `companion/` in Android Studio, or run `./gradlew :app:assembleDebug` in it with JDK 17 or 21.

## Checks

Run the checks for what you touched before you open a pull request. CI runs them on Windows, macOS and Linux.

| Area                  | Command                                                                    |
| --------------------- | -------------------------------------------------------------------------- |
| Server and extensions | `python tools/checks/test_all.py`, or a single `python apps/server/tests/<area>/test_<name>.py` |
| Web app               | `pnpm --dir web check`                                                     |
| Website               | `pnpm --dir market test` and `pnpm --dir market typecheck`                 |
| Android app           | `./gradlew :app:testDebugUnitTest` in `companion/`                         |

New logic comes with a test. A server test is a plain Python script with asserts, next to the others in `server/`.

## Conventions

- **Code.** Keep the change small and follow the code around it. No comments or docstrings, except a line that explains a reason the code can't show.
- **Text people read** (the interface, the docs, the site) is plain and short. Say what to do: "Enter a city to turn on the weather", not "No city".
- **Settings with known values** are a select that also accepts a custom value, never a bare text field.
- **Translations.** English is the source. A new string goes in every language: `apps/ui/src/i18n/<lang>/`, `apps/server/dashhub/locales/`, `apps/android/app/src/main/res/values-<lang>/` and each extension's `locales/`. Native speakers can fix existing translations at any time, that kind of pull request is very welcome.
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
