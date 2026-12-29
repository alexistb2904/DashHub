---
title: Webhooks
description: Push values, banners and pages to your screens from any program that can send an HTTP request.
order: 140
---

# Webhooks

Any program that can send an HTTP request can put something on your screens, without writing an extension: a script, Home Assistant, a CI job, a game add-on, a Raspberry Pi in the cupboard. The **Webhooks** extension receives it. Turn it on in **Editor → Extensions** first. The [webhooks guide on the site](https://dashhub.alexistb.com/docs/webhooks) walks through the same steps.

| You want | Use |
| --- | --- |
| A value of your own on a screen (a temperature, a build state, a counter) | `POST /api/push/<key>` and the **Webhook value** widget |
| Several values in one request | `POST /api/push` |
| A banner on every screen | `POST /api/notify` |
| A screen to show a page | `POST /api/goto/<page>` |
| A sequence to run on the PC | `POST /api/run/<sequence>` |
| Another program to read the values | `GET /api/push` |
| Your own widget in HTML, CSS and JavaScript | the **Custom HTML** widget, see [below](#your-own-widget-in-html) |
| A full integration with settings, actions and its own widgets | an [extension](../extensions/first-extension.md) |

Webhooks sit next to [extensions](../extensions/first-extension.md), they don't replace them. An extension runs inside DashHub, in Python, and can read devices and run actions on the PC. A webhook is the quickest way in from anything else, in any language, from any machine.

## Push a value

```sh
curl -X POST http://127.0.0.1:<port>/api/push/temperature -d 21.5
curl -X POST http://127.0.0.1:<port>/api/push/build -H "Content-Type: application/json" \
     -d '{"value":"passed","sub":"main · 3m 12s"}'
curl -X POST "http://127.0.0.1:<port>/api/push/door?ttl=600" -d open    # gone after 10 minutes
```

`<port>` is DashHub's port, shown in **Editor → Settings → Devices → Network settings** and in the address of the Hub page. Plain text or a number is the value. A JSON object can say more:

| Field | Meaning |
| --- | --- |
| `value` | What the widget shows big. |
| `title`, `sub`, `unit`, `icon` | The caption, a line under it, a unit, an icon name from the editor's set. |
| `level` | `ok`, `warn`, `error` or `info`. A `warn` or `error` value is drawn in the light accent so it stands out. Values such as `passed`, `failed`, `running`, `up` or `down` get a level on their own. |
| `progress` | From 0 to 1, or 0 to 100: a bar under the value, or the ring of the gauge style. |
| `items` | A list of texts or of `{label, value, level}`, for the list style. |
| `add` | A number to add to the current value, for counters: `{"add": 1}`. A key with no number yet starts at 0. |
| `history` | `false` to keep no graph for this value. |
| `ttl` | Seconds until the value goes away (or `?ttl=` in the address). |

The widget follows the deck's colours, so a webhook value can't pick its own. Each number pushed to a key is kept with the 47 before it, for the **Graph** style of the widget. Pushing text to that key clears the graph.

## Several values at once

```sh
curl -X POST http://127.0.0.1:<port>/api/push -H "Content-Type: application/json" \
     -d '{"cpu": 41, "ram": {"value": 63, "unit": "%"}, "visitors": {"add": 1}}'
```

The body maps each key to what you would push to it alone, 50 keys at most. If one key or value is refused, none is kept.

## Read and remove values

`GET /api/push` lists the values, `GET /api/push/<key>` gives one and `DELETE /api/push/<key>` removes one. Values survive a restart. A key uses letters, digits, `-` and `_`, up to 64 characters; DashHub keeps up to 200 of them.

Every value is also in the live state, as `push.<key>.value`, `push.<key>.level`… so a button can show it in its label (`{push.temperature.value}°`), light up on it, and an automation can start when it changes. Buttons and automations can set or clear a value too, with **Set a webhook value** and **Remove a webhook value**.

## Show a banner

```sh
curl -X POST http://127.0.0.1:<port>/api/notify -H "Content-Type: application/json" \
     -d '{"title":"Deploy","text":"Production is live","level":"ok","page":"work"}'
```

`title` and `text` are the banner. `page` is the page a tap opens. `level` `warn` or `error` plays the sound you picked for those in **Settings → Sounds**. `"sound": false` keeps it silent, `"sticky": true` keeps it up longer. A plain-text body becomes the title.

## Show a page

```sh
curl -X POST http://127.0.0.1:<port>/api/goto/music     # a page by its id
curl -X POST http://127.0.0.1:<port>/api/goto/2         # by its number, from 1
curl -X POST http://127.0.0.1:<port>/api/goto/next      # or next / prev
```

Every screen showing the deck switches. Screens showing the editor don't move.

## Run a sequence

```sh
curl -X POST "http://127.0.0.1:<port>/api/run/Lights%20off"
```

Give the sequence's name or id. Write a space as `%20`, or use the sequence's id. From the PC, any sequence runs. From another machine, only the ones you tick under **Sequences other programs can run** in the extension's settings; the others answer 404, the same as a name that doesn't exist. A sequence does what its steps say, so tick only the ones you would let anyone on your network start.

## From another machine

From the PC itself, no key is needed. To accept webhooks from other machines on your local network, or on Tailscale:

1. Open **Editor → Extensions → Webhooks** and turn on **Accept webhooks from other machines**.
2. Copy one of the two keys shown under it:
    - the **Webhook key** pushes, removes, shows banners, changes the page and runs the sequences you allowed;
    - the **Read key** only reads the values with `GET /api/push`. Give this one to a program that only needs to read.
3. Send it with each request, as a header or in the address for senders that can't set headers:

```sh
curl -X POST http://192.168.1.10:<port>/api/push/temperature -H "Authorization: Bearer <key>" -d 21.5
curl -X POST "http://192.168.1.10:<port>/api/push/temperature?token=<key>" -d 21.5
```

The keys open the webhook endpoints only: never the editor, the screens' pages or the actions of your buttons. Requests from public addresses are always refused, key or not. The header is the better choice: an address with `?token=` can end up in a proxy's or a router's logs.

DashHub also limits what one address can send. After ten wrong keys in a minute, that address gets `429 Too Many Requests` for five minutes, even with the right key. A sender with a key can make 60 requests per 10 seconds; past that it gets `429` with a `Retry-After` header.

To change a key, clear it, save, and DashHub makes a new one. Senders using the old key are refused from then on.

### Home Assistant

```yaml
rest_command:
  dashhub_push:
    url: "http://192.168.1.10:<port>/api/push/{{ key }}"
    method: POST
    headers:
      Authorization: "Bearer <key>"
    content_type: "application/json"
    payload: '{"value": "{{ value }}", "unit": "{{ unit }}"}'
```

Then call `rest_command.dashhub_push` from an automation with `key`, `value` and `unit`.

## Your own widget in HTML

The **Custom HTML** widget is part of the core, in the library's **Essentials** section, and needs no extension. It can read webhook values like any other variable, as `dashhub.state["push.temperature"]`. The [Custom HTML guide on the site](https://dashhub.alexistb.com/docs/custom-html) covers the large editor, reading values, `dashhub.press()` and the deck's colours.
