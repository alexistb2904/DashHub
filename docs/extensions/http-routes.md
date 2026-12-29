---
title: HTTP routes
description: Serve large or slow data from an extension, and feed fields in the editor.
order: 70
---

# HTTP routes

A plugin can serve its own HTTP routes under `/p/<id>/<name>`. Use them for data too large or too slow for the state (cover art, a diff, a long list), and to feed `remote` fields in the editor.

```python
from aiohttp import web

def routes(self):
    return [("GET", "devices", self.devices)]

async def devices(self, req):
    return web.json_response([{"value": d.id, "label": d.name} for d in self.found])
```

The handler gets an [aiohttp](https://docs.aiohttp.org/) request and returns a response. `name` is one path segment.

A `remote` field fills a dropdown from such a route. A field name in braces in the URL is replaced by that field's current value:

```python
field("channel", "discord.channel_or_conversation", kind="remote", url="/p/discord/channels?kind=text&guild={guild}")
```

For a list too long to send whole (every city of the world, every track of a catalog), put `{query}` in the URL. The editor then asks the route as the user types, instead of loading everything once and filtering it in the list:

```python
field("city", "weather.city", kind="remote", url="/p/weather/cities?q={query}&country={country}", debounce=300, min_chars=2)
```

- The route gets the text typed so far in `{query}` (URL encoded) and returns the matches in the same `[{"value": …, "label": …}]` shape. Other `{field}` names still work, so a search can depend on another field.
- `debounce` is the pause in milliseconds after the last key before the route is asked. `min_chars` is how many characters must be typed first. The defaults are `300` and `2`. Use `min_chars=0` to also list something before anything is typed.
- A request that is no longer needed is cancelled, and only the answer to the latest text is shown. The route should still keep an eye on its own cost, since every pause in typing is one request.
- Where a field has no `{query}`, nothing changes: the list is loaded once and the editor filters it.
- A single choice is saved as before, the value alone, plus the label next to it under `<key>_label`, so the choice keeps its name when it is not in the current results. A `multi` field already saves `{"value", "label"}` for each choice.
- `query` is reserved in a `remote` URL: do not name a field `query` if another field's URL uses it as a dependency.
- New after 0.3.6. A DashHub that does not know it asks the route with an empty `q`, so give a plugin that needs it a `dashhub` version in `dashhub.json` that includes it.

**Security.** Routes answer every screen allowed to connect, not only the PC. Screens with view-only access can only send `GET`. A route that reads private data or changes something on the PC must check where the request comes from:

```python
LOCAL = {"127.0.0.1", "::1"}

async def tokens(self, req):
    if req.remote not in LOCAL:
        raise web.HTTPForbidden()
    ...
```

The request also says what the screen may do. All three are optional, so a plugin that doesn't use them keeps working.

| Key | Value | Use it for |
| --- | --- | --- |
| `req["role"]` | `admin` (the PC itself), `control` or `view` | A route that shows private details, such as a diff or a log, can refuse view-only screens with `if req["role"] == "view": raise web.HTTPForbidden()` |
| `req["see"]` | The role the screen is treated as. A device that isn't paired is always `view`, whatever the LAN setting allows | The same check, when a device you never paired must not see the details either |
| `req["commands"]` | `False` when the owner turned off **Show agent commands** for the screen, or when the device isn't paired | A route that returns what the plugin runs |

For the state itself, override `redact(key, value)`: DashHub calls it before sending a change to a view-only screen. `hide_commands(key, value)` does the same for what the plugin runs. See [The Plugin class](../reference/plugin-class.md).

## Addresses DashHub serves for an extension

| Path                  | Serves                                                                                     |
| --------------------- | ------------------------------------------------------------------------------------------ |
| `/p/<id>/<name>`      | The plugin's routes, any method.                                                           |
| `/ext/<id>/<file>`    | Files at the root of the plugin folder: `.js`, `.css`, `.svg`, `.png`, `.webp`.            |
| `/ext/_shared/<file>` | Files of `plugins/_shared`, served whatever extensions are on.                             |
| `/api/manifest`       | What the editor and the screens know about every plugin, translated. Useful for debugging. |

Every request goes through the access rules: the PC itself, the Cast device and the devices the user allowed. View-only devices can only `GET`. Plugin routes don't check anything else, so a route meant for the PC alone has to check `request.remote` itself.
