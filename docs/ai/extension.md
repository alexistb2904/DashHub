---
title: "DashHub extension: AI agent reference"
description: Everything an AI agent needs to build, test and publish an extension.
order: 10
---

# DashHub extension: AI agent reference

Covers: build, test, publish an extension (`plugin.py`, `widget.js`, `widget.css`, `locales/`, `dashhub.json`). Sample: [`plugins/_template/`](https://github.com/alexistb2904/DashHub/tree/main/plugins/_template). One short extension per subject: [examples](https://github.com/alexistb2904/DashHub/blob/main/examples/README.md). Depth: [The Plugin class](../reference/plugin-class.md) (reference), [Write your first extension](../extensions/first-extension.md) (tour). Truth: `apps/server/dashhub/api.py` (Plugin, decorators), `apps/server/dashhub/extensions/host.py` `discover()` (loader), `apps/ui/src/core/registry.ts` (`window.DashHub`).

## Layout and loading

```
<id>/plugin.py  locales/en.json (required, fallback)  locales/<lang>.json  widget.js  widget.css  dashhub.json  test_<id>.py  *.svg|png|webp
```

- Roots: `plugins/` (repo, dev) and `<data>/extensions/` (installed). Data: `%APPDATA%\com.dashhub.desktop`, `~/.local/share/com.dashhub.desktop`, `~/Library/Application Support/com.dashhub.desktop`, `data/` from source, or `DASHHUB_DATA`.
- Skipped: folders starting `_` or `.`. Same name in both roots: `plugins/` wins.
- `plugins/`: every `Plugin` subclass in `plugin.py` loads. `extensions/`: MUST have exactly one subclass with `id == folder name`.
- Import exception: plugin skipped, traceback in `dashhub.log`. Python change: restart server. JS/CSS change: reload page.
- Id MUST match `^[a-z][a-z0-9_]{1,39}$` and equal folder name, `dashhub.json` id, market name. It prefixes every action, state key, widget type, locale key, CSS class.

## dashhub.json

`{"id": "my_ext", "dashhub": "0.4.2"}`. `id`: mismatch means tag not listed and install refused. `dashhub`: oldest DashHub version the release runs on (tested one). Older DashHub gets the previous release. Checked against `docs/plugin-api-breaks.json`.

## Plugin attributes

`from dashhub.api import Plugin, action, control, field, button, preset, slider, read_capped`

| Attr | Default | Notes |
| --- | --- | --- |
| `id`, `name`, `description` | `""` | name/description are locale keys |
| `icon` | `"puzzle"` | core icon (`apps/ui/src/core/remix.ts`, see [Icons](../reference/icons.md)) |
| `interval` | `None` | seconds between `poll()`, `None` = push only |
| `always` | `False` | poll with no screen |
| `on_demand` | `False` | poll only while something uses it. Off if it watches events itself |
| `reads` | `None` | plugin ids it reads (`("*",)`), for `on_demand` |
| `scope` | `"local"` | `"network"` if it needs only network (web API, LAN device): a DashHub Server runs it once for all screens, started only while used. `"local"` for apps, files, audio, hardware, OAuth to `127.0.0.1` |
| `opt_in` | `False` | off until enabled. Use if it contacts a service/device by itself |
| `experimental` | `False` | Experimental tag in Extensions. New after 0.4.7 |
| `settings`, `widgets`, `presets` | `()` | see below |
| `extends` | `()` | other plugins' widget types allowed to run its actions |
| `category`, `system` | `None`, `False` | id of the plugin this one is a sub-category of, list with built-ins |
| `keywords` | `()` | brands and products the searches find it with. `button`/`slider`/`preset`/`@action`/widgets take `keywords=` and `section=` (heading inside the category). The attribute and `section=` are new after 0.4.8 |
| `private_storage` | `False` | block `storage.of(id)`. Set when storing tokens or history |
| `private_state` | `False` | state never sent to remote screens |
| `shown_only` | `False` | only screens use its state: polled every 12 s at most while every open page is hidden |
| `vision_zones` | `{}` | screen regions the owner calibrates (see [Local Vision](../reference/vision.md)) |
| `credits` | `()` | `(name, url)` pairs shown under Credits |
| `setup_help` | `None` | locale key shown when a widget is added |
| `retired` | `()` | setting keys erased on load |
| `stream_deck_support` | none | `{"<type>": "full"\|"keys"\|"simple"}` + `stream_deck(self, w, wide, high)` (see [Draw a widget on Stream Deck keys](../extensions/stream-deck-keys.md)) |

NEVER name a method `settings`, `presets`, `widgets`.

## Lifecycle and threads

| Method | When | Rule |
| --- | --- | --- |
| `async start()` | start or enable | init state here, NEVER in `__init__`. Raise: stays off |
| `async poll()` | every `interval`, after any button press, after `self.refresh()` | return dict = new state, `None` = unchanged. Raise: `self.error`, cleared on success |
| `async configure()` | after settings save, then poll | `self.config` already new |
| `async stop()` | stop or disable | close sockets, cancel tasks |
| `status()` | editor lists it (sync) | `None`, `"text"`, `(level, text[, setting_key])`, level `ok`/`warn`/`error`. Say what to do |
| `redact(key, value)` | before view-only screens | return copy minus private data |
| `hide_commands(key, value)` | screens hiding agent commands | strip command text |
| `wanted()`, `watching()` | `on_demand` extras |  |
| `shortcuts()` | `[(keys, action id)]` run from any app, `keys` from a `keys` setting. NEVER listen to the keyboard yourself. New after 0.4.8 |  |

All on the server asyncio loop. MUST keep `poll()` and actions fast: blocking work in `await asyncio.to_thread(fn)`, long connections in a task from `start()` cancelled in `stop()`.

## self helpers

- `self.config`: settings (defaults + saved). `self.error`, `self.folder`, `self.host.state` (all live state, read-only).
- `self.publish(state, part=None)`: replace state `<id>` or `<id>_<part>`, sent on change.
- `self.refresh()`: poll now.
- `self.notify(title, body="", app=None, sticky=False, until=None, open=None, page=None, actions=None, kind=None, safe=None)`: banner. `kind`: `attention`, `done`, `error`. Tap: `page`, `actions`, or `open` (to JS `registerOpener`).
- `self.record(icon, title, body="", banner=True)`: feed `<id>_feed` (last 30), draw with `Feed`.
- `self.t(key, **values)`: translate.
- `self.storage` (await all): `get(k, d)`, `set(k, v)`, `delete(k)`, `keys()`, `sql(q, params)`, `transaction(fn)`, `of(pid)` read-only peer. SQLite `storage/<id>.db`, JSON values, 10 MB. Keep id stable.
- `self.http`: shared aiohttp session, 8 s timeout. NEVER open your own. Body: `await read_capped(resp, limit)`, NEVER `r.content.read(n)`.
- `self.data_dir`: shared folder, prefix files with id, NEVER write `<id>.json`.
- `self.deck_widgets("type")`: placed widgets of that type.

## State

- Paths `<id>.key`, `<id>.a.b`, `<id>.list.0.name`, parts `<id>_<part>` for big rare data. Removed when plugin stops.
- Core widgets (button, value `{<id>.key}`, gauge, graph, slider) show any path: many plugins need no `widget.js`.
- Control values MUST be 0..1.

## field(key, label, kind="text", default=None, choices=None, help=None, **extra)

Extras: `quick=True` (setting also in widget settings), `required=True`, `setup=True`, `when="k"` / `when="k=a|b"`, `advanced=True`, `custom=True` (select/remote accept typed value), `placeholder`. Labels, help, choice labels are locale keys.

| kind | value / params |
| --- | --- |
| `text`, `textarea`, `code` | `str` (`code`: HTML editor with preview) |
| `number`, `range` | number. `range`: `min max step plus minus zero percent` |
| `datetime` | ms epoch |
| `bool` | switch |
| `select`, `variant`, `multi` | `choices=[[v, label(, group)]]`, multi gives a list. `select` with `sets={v: {field: value}}`: picking `v` fills those fields, editing one sets it to `custom` (new after 0.4.7) |
| `levels` | sources with a switch and a volume: `url` like `remote`, gives `[{value,label,level,on}]`, level 0 to 200, no `on` means on. `single=True` keeps one row. `icon`, `icon_off`. New after 0.4.7 |
| `screens` | map of the PC's screens: `url` gives `[{value,number,label,note,primary,width,height,area}]`, saves a list of `value`, empty = the main one. New after 0.4.8 |
| `remote` | `url="/p/<id>/<route>?x={other}"`, route returns `[{"value","label","group"?,"icon"?}]`. `{query}` = server search (`debounce`, `min_chars`). `multi=True` gives `[{value,label}]`. Saves `<key>_label`. NEVER name a field `query` |
| `list`, `entries` | `list[str]` (`source` state path), rows (`choices` columns, default `name`,`url`) |
| `link` | button that opens `url`, a page of the plugin, in a new tab. No value. New after 0.5.3 |
| `order` | every one of `choices`, in the user's order, gives a list. New after 0.5.3 |
| `installs` | settings only: what the plugin can install in other programs, rows from `url`. New after 0.4.7. See [field()](../reference/fields.md) |
| `secret` | never sent to browser, empty save keeps it. MUST hold every token/password |
| `palette`, `namecolors` | colors of a chart: palette name or list of colors, `[{name,color}]` (names from `url`, like `remote`). Draw with `DashHub.colorOf(w, name, index)`. New after 0.5.8 |
| `keys`, `app`, `process`, `path`, `paths`, `page`, `icon`, `sound`, `bgcolor`, `inkcolor`, `image`, `images`, `videos`, `folder`, `folders`, `actions` | pickers |

MUST: knowable values (devices, channels, rooms, accounts, containers) use `kind="remote"` from a plugin route with `custom=True`. NEVER a bare text input for them. Ex: `field("container", "docker.container", kind="remote", url="/p/docker/containers", custom=True)`.

## Actions, controls, presets

`@action(id, label, fields=(), active=None, icon=None, short=None, icon_on=None, hidden=False, select=False, keywords=(), section=None, guess=True)`

- Id `<plugin>.<id>`. Fields arrive as kwargs, give each a default. Prefer `async`.
- `active`: state path lighting the button (`{field}` substituted). `select`: lit on press, never off. `guess=False`: lit only once the state says so, for a press that may be refused or needs a next step. `short`: library button. `hidden`: only own widgets.
- Return `None` or `{"errors": [...], "client": [{"do": "flow.page", "page": "next"}]}`. Client `{"do": "flow.open", "plugin": "<id>", "params": {...}}` calls the plugin's `registerOpener` function. Raise `RuntimeError`/`ValueError`: screen shows `"<label>: <msg>"`, write msg for users. `OSError` and its children (`FileNotFoundError`, `ConnectionError`, `TimeoutError`, most aiohttp errors): msg goes to the log, screen shows a general sentence.

`@control(id, label, fields=(), value=None, muted=None, tap=None, icon=None, pool=None, section=None)`: method `(self, value, **fields)`, value 0..1. `pool`: state path of the keys active now. With it, declare fields `target` (`app|group|others`), `app`, `apps` (list), `skip` (kind `hidden`, filled by DashHub from the page's other sliders), and use `{app}` in `value`/`muted`. Example: `windows.app_level` in `apps/server/dashhub/platform/pc/integration.py`.

`button(label, icon, do, icon_on=None, **params)`, `slider(label, icon, control, w=2, h=6, **params)`, `preset(label, icon, type, /, w=2, h=2, **props)`.

## Widget declaration

`widgets = [dict(type="<id>.big", may=["<id>.add"], label="<id>.big", icon="plus", w=4, h=2, needs=["token"], fields=[...])]`

- `type` MUST start `<id>.` and match `registerWidget`. `w`,`h` in half buttons (2x2 = one button). Field values arrive as `w.<key>`.
- `may` MUST list every action `run()` calls (full ids), `[]` if none. Server refuses others.
- `needs`: settings the widget requires (opens setup dialog).

## Data routes

```python
from aiohttp import web

def routes(self):
    return [("GET", "devices", self.devices)]

async def devices(self, req):
    return web.json_response([{"value": d.id, "label": d.name} for d in self.found])
```

- `/p/<id>/<name>`, one segment. Reachable by every allowed screen, view-only = GET only. `req["role"]`: `admin`, `control`, `view`.
- MUST: private or PC-changing routes check `req.remote in {"127.0.0.1", "::1"}` or `req["role"] != "view"`, else `raise web.HTTPForbidden()`.
- Static `/ext/<id>/<file>`. Debug `/api/manifest`.

## widget.js

- ES module at `/ext/<id>/widget.js`. NEVER `import`: use `window.DashHub`.
- `registerWidget(type, Component)`, props `{ w }` (`id type x y w h` + fields).
- Read `state.value.<id>` inside the component (signal, redraws). Missing state: render `Empty`.
- `t(key, values)` MUST be called inside components, never at load.
- `run(w, "<id>.act", params)`. Skip side effects while `editing.value`.
- Globals: `html` (htm+Preact), `h`, `hooks`, `state`, `deck`, `editing`, `ambient`, `effect`, `lookup`, `resolve`, `render`, `test`, `locale`, `now`, `openSheet(C, props, w.id?)`/`closeSheet` (classes `sheet-body sheet-title sheet-sub`), `registerOpener`, `openNotification`, `keyboard`, `numpad`, `sound`, `useCoverGrid`, `player`, `studio`.
- Components: `Key` (`label` required, `onPress onHold onDouble holdMs active background class`, MUST wrap tappables), `Icon`, `Bar`, `Meters`, `Empty`, `Feed`, `TextField`, `Markdown`, `Approval`.

## CSS

- MUST prefix classes with `<id>-` (shared page). Theme vars only: `--tile --raise --line --text --text-2 --accent --accent-hi --on-accent --ease`.
- Tile is a container: `@container (max-width: 200px) {...}`.
- Never-cut one-liners: `data-fit` (floor `data-fit="0.8"`) + `white-space: nowrap; overflow: hidden; min-width: 0`. Labels wrap. Ellipsis only for unbounded user text.

## Locales

- Flat `locales/<lang>.json`, keys `<id>.<short_english>`, `{name}` placeholders. Langs: `de en es fr id it ja ko nb nl pl pt ru tr uk zh`.
- Keys, never text, in name, description, labels, help, choices. Runtime: `self.t()`, JS `t()`. Missing key: English, then the key.
- Check: `python apps/server/tests/i18n/test_i18n.py` (bundled: same keys as en, every `t("...")` exists, none unused).

## OS-specific

Top of `plugin.py`: `if sys.platform != "win32": raise ImportError("Windows only")`. Multi-OS backends: pick by `sys.platform` when first used (`make_backend` in `plugins/media/plugin.py`).

## Minimal example

```python
from dashhub.api import Plugin, action, field


class Counter(Plugin):
    id = "counter"
    name = "counter.name"
    description = "counter.description"
    icon = "plus"
    scope = "network"
    widgets = [dict(type="counter.big", may=["counter.add"], label="counter.big", icon="plus", w=2, h=2, fields=[])]

    async def start(self):
        self.total = await self.storage.get("total", 0)
        self.publish({"total": self.total})

    @action("add", "counter.add", icon="plus", short="counter.add", fields=[field("step", "counter.step", kind="number", default=1)])
    async def add(self, step=1):
        self.total += int(step or 1)
        await self.storage.set("total", self.total)
        self.publish({"total": self.total})
```

```js
const { html, state, registerWidget, run, Key, Empty, t } = window.DashHub;

function Big({ w }) {
  const s = state.value.counter;
  if (!s) return html`<${Empty} icon="plus" title=${t("counter.off")} />`;
  return html`<${Key} class="counter-big" label=${t("counter.add")} onPress=${() => run(w, "counter.add", { step: 1 })}><span data-fit>${s.total}</span><//>`;
}

registerWidget("counter.big", Big);
```

`locales/en.json`: `{"counter.name": "Counter", "counter.description": "A counter a button adds to.", "counter.big": "Big counter", "counter.add": "Add", "counter.step": "Step", "counter.off": "Counter is off"}`

## Testing

`plugins/<id>/test_<id>.py`: plain script, asserts, no pytest. `tools/checks/test_all.py` runs each in its own process (temp `DASHHUB_DATA`, 180 s).

```python
import asyncio, importlib.util, os, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
os.environ["DASHHUB_DATA"] = str(Path(tempfile.mkdtemp()).resolve())
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
spec = importlib.util.spec_from_file_location("counter_plugin", HERE / "plugin.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


class FakeHost:
    def __init__(self):
        self.data, self.state, self.plugins = Path(os.environ["DASHHUB_DATA"]), {}, {}

    def set_state(self, key, value):
        self.state[key] = value


async def main():
    host = FakeHost()
    p = mod.Counter(host, HERE)
    host.plugins[p.id], p.config = p, {}
    await p.start()
    await p.add(step=3)
    assert host.state["counter"]["total"] == 3


asyncio.run(main())
print("counter: ok")
```

- Run with `apps/server/.venv` python (MUST, system cryptography too old): `apps/server/.venv/Scripts/python plugins/<id>/test_<id>.py` (Windows) or `apps/server/.venv/bin/python`. All: `tools/checks/test_all.py`.
- Fake `self.http`, OS APIs, hardware. NEVER call real services.
- CI = Ubuntu, Windows, macOS 15, macOS 15 Intel. MUST: temp dirs via `Path(tempfile.mkdtemp()).resolve()` and compare resolved paths, pin `mod.sys.platform` when code branches on it (OS-only plugin: skip elsewhere), waits in seconds on the final state, wide margins on measured numbers, long distinctive fixture secrets (`token=abc123xyz`).

## Publishing

1. Public GitHub/GitLab repo, root = plugin folder.
2. Release = tag `v1.0.0`, `1.2.3` or `v2.0.0-beta.1` whose commit has a valid `dashhub.json` (matching `id`). Seen tags are frozen: every fix needs a new tag. Notes from the forge release.
3. Sign in (GitHub/Discord), submit at `/submit`: name, title, one-line summary, Markdown description, square logo (SVG or 256 px+), pictures, video, dependencies. First version is moderated, later tags auto-publish (about 30 min, or "Check for new versions").
4. Review rejects: behavior unlike the description, undisclosed data leaving the PC, downloading code to run.
5. Install: `dashhub://install/<id>`, `/edit?install=<id>`, Editor > Extensions > Store. Limits 2000 files, 20 MB zipped, 80 MB unpacked.

## API breaks (core changes)

A change to `dashhub.api`, `window.DashHub` or the loader that breaks existing plugins MUST be logged in `docs/plugin-api-breaks.json` (`{"breaks": [...]}`, version + one-line summary), and `plugins/_template/dashhub.json` MUST stay current. Additive changes with old defaults are not breaks.

## Pre-ship checklist

- Id valid and identical everywhere. `dashhub` = oldest tested version.
- No state in `__init__`, blocking work in threads, tasks cancelled in `stop()`.
- `scope`, `interval`, `on_demand`, `opt_in` chosen on purpose.
- Secrets in `secret`. Knowable values: `remote` + `custom=True`.
- Every widget has `may` covering its `run()` calls, tappables are `Key` with `label`.
- Private routes check `req.remote`/`req["role"]`, private state `redact()`.
- All text in locales, `en.json` complete, `test_i18n.py` passes.
- CSS prefixed, theme vars only. `status()` says what to set up.
- `test_<id>.py` passes with `apps/server/.venv` python and follows CI rules.
- Data leaves the PC only when needed, stated in the setting help.
