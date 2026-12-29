---
title: HTTP endpoints
description: The HTTP addresses of DashHub that an extension or a script can call.
order: 100
---

# HTTP endpoints

| Path                  | Serves                                                                                     |
| --------------------- | ------------------------------------------------------------------------------------------ |
| `/p/<id>/<name>`      | The plugin's routes, any method.                                                           |
| `/ext/<id>/<file>`    | Files at the root of the plugin folder: `.js`, `.css`, `.svg`, `.png`, `.webp`.            |
| `/ext/_shared/<file>` | Files of `plugins/_shared`, served whatever extensions are on.                             |
| `/api/manifest`       | What the editor and the screens know about every plugin, translated. Useful for debugging. |

Every request goes through the access rules: the PC itself, the Cast device and the devices the user allowed. View-only devices can only `GET`. Plugin routes don't check anything else, so a route meant for the PC alone has to check `request.remote` itself.
