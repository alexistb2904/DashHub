---
title: API requests
description: How deck.json records API requests and what they save.
order: 170
---

# API requests

API requests live in `deck.json` under `apis`, and the editor builds them under **Automations and APIs**, on the **API requests** tab. The [guide on the site](https://dashhub.alexistb.com/docs/api-requests) covers paths, fields, JavaScript and widgets. A request runs on its own (`every` seconds, `open` when a page that reads it opens) or, with `"manual": true`, only when an action sends it:

```json
{ "do": "api.run", "source": "user" }
```

After each answer, the value it keeps is published as `api.user` and the outcome as `api_status.user`:

- `ok`: true when the API answered with a status below 400, `status`: the response code (0 when the request couldn't be sent), `error`: the message when it failed.
- `at`: when the last answer came, in seconds since 1970, so a "value changes" trigger on `api_status.user.at` runs on every answer. `ms`: how long the API took.

When a request fails, `api.run` reports an action error and the next actions still run, so a `flow.if` can check `api_status.user.ok`. The address, the headers and the body accept variables in braces, which lets a second request use the first one's answer:

```json
"apis": [
	{ "name": "user", "url": "https://api.example.com/user", "manual": true },
	{ "name": "ping", "method": "POST", "url": "https://api.example.com/users/{api.user.id}/ping", "manual": true }
]
```

```json
[
	{ "do": "api.run", "source": "user" },
	{
		"do": "flow.if",
		"branches": [{ "conds": [{ "path": "api_status.user.ok", "op": "true" }], "then": [{ "do": "api.run", "source": "ping" }] }],
		"else": [{ "do": "flow.set", "name": "error", "op": "set", "value": "unavailable" }]
	}
]
```

`api.refresh` runs one request by name, or every request that isn't manual when `source` is empty.

## Decks from before 0.3.1

DashHub 0.3.1 removed the HTTP extension. When DashHub loads a deck or imports a profile, each `http.request` and `http.get_json` action becomes a manual API request sent by `api.run`, and the variables follow:

| Before | After |
| --- | --- |
| `http.<name>.value` | `api.<name>` followed by the old `path` |
| `http.<name>.json`, `http.<name>.text` | `api.<name>` |
| `http.<name>.status`, `.ok`, `.error`, `.at` | `api_status.<name>.status`, `.ok`, `.error`, `.at` |
| `http.<name>` from "Read a JSON value" | `api.<name>` |

A request without a name gets one, such as `request_2`. `.text` no longer holds the raw text when the answer is JSON.
