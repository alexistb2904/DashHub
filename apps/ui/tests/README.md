# Tests of the web app

Run them from the root of the repository.

## unit/

Plain asserts on modules of `apps/ui/src`, in Node 22.18 or newer. `oldColors.test.mjs` and `useLatest.test.mjs` need `pnpm --dir apps/ui install`.

```sh
node --test "apps/ui/tests/unit/*.test.mjs"
```

## browser/

Each `test_*.py` is a script that starts the server from source in a temporary data folder and drives a browser. It needs the built interface (`pnpm --dir apps/ui build`), the requirements of `apps/server`, `playwright`, `pillow` and `playwright install chromium` (on Linux, add `--with-deps` to install the system libraries it needs).

```sh
python tools/checks/test_all.py apps/ui/tests/browser/test_ui.py
```

`harness.py` holds what they share. The `check_*.py` files are parts of `test_ui.py` and `test_widget_setup.py`: they run on the page these scripts have open, in a fixed order, and do nothing alone. `test_ui.py` ends with `test_activity.py`.

| Option | Used by |
| --- | --- |
| argument `webkit` | `test_ui.py`, to run in WebKit instead of Chromium |
| `--capture DIR`, `--chromium PATH` | `test_activity.py`, `test_companion.py` |
| `DASHHUB_TEST_SCREENSHOTS=DIR` | `test_catalogue.py`, `test_layouts.py`, `test_tour.py`, `test_widget_setup.py` |
| `DASHHUB_TEST_BROWSER=webkit` or `firefox` | `test_tour.py` |
| `DASHHUB_TEST_LYRICS_SHOT=FILE` | `test_dynamic_lyrics.py` |
