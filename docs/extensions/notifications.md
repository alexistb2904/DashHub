---
title: Notifications
description: Show a banner on the screens from an extension.
order: 80
---

# Notifications

```python
self.notify("Download finished", "movie.mkv, 2.1 GB")
self.notify("Battery low", "Controller at 5%", sticky=True)
```

This shows a banner on the screens, under the plugin's name. `sticky=True` keeps it up longer.

A tap on the banner, or on the notification in the Notifications widget, does nothing unless you say what it should do. You can combine these:

```python
self.notify("Download finished", "movie.mkv", page="downloads")
self.notify("Download finished", "movie.mkv", actions=[{"do": "downloads.open_folder"}])
self.notify("Download finished", "movie.mkv", open={"file": "movie.mkv"})
```

- `page` shows that page of the deck, by its id.
- `actions` runs these actions on the PC, as a button would. The screen sends only the notification's id, so a tap can't run anything else.
- `open` goes to the function your `widget.js` registered, which can open a sheet or anything else:

```js
const { registerOpener, openSheet } = window.DashHub;
registerOpener("downloads", ({ file }) => openSheet(DownloadSheet, { file }));
```
