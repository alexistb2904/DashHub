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
field("channel", "discord.channel", kind="remote", url="/p/discord/channels?guild={guild}")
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

`req["role"]` tells what the screen may do: `admin` (the PC itself), `control` or `view`. A route that shows private details, such as a diff or a log, can refuse view-only screens with `if req["role"] == "view": raise web.HTTPForbidden()`. For the state itself, override `redact(key, value)` (see [The Plugin class](../reference/plugin-class.md)): DashHub calls it before sending a change to a view-only screen. `req["see"]` is the role the screen is treated as (a device that isn't paired is always `view`, whatever the LAN setting allows), and `req["commands"]` is `False` when the owner turned off **Show agent commands** for it or the device isn't paired. A route that returns what the plugin runs can check it, and `hide_commands(key, value)` does the same for state. Both are optional, so a plugin that doesn't use them keeps working.
