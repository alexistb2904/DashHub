---
title: Publish on the marketplace
description: Prepare the repository, tag a release and submit an extension.
order: 110
---

# Publish on the marketplace

The marketplace lists extensions and installs them in one click: its Install button opens DashHub, which shows what it's about to install and asks first. It reads everything from your public Git repository, on GitHub or GitLab.

## The repository

The root of the repository is the plugin folder: `plugin.py` sits at the top, next to `locales/` and a `dashhub.json` file.

```json
{
  "id": "counter",
  "dashhub": "0.2.3"
}
```

- `id` is the plugin id. It's also the folder name DashHub installs into and the name of the extension on the marketplace, so the three must match.
- `dashhub` is the oldest DashHub this release runs on, usually the one you built and tested it with. DashHub never offers this release to an older version. If your release uses something added in DashHub 0.2.9, set `"dashhub": "0.2.9"`, and people still on 0.2.8 keep getting your previous release (as an install and as an update). The marketplace also compares it with the versions where the plugin API changed ([`plugin-api-breaks.json`](../plugin-api-breaks.json)): when someone runs a DashHub on the other side of such a change, it warns them and offers the last release that fits their version instead. The editor warns too, before it installs such a release.

## Releases are tags

Each release is a Git tag, such as `v1.2.0`. The tag's content is what people install, so it must contain `dashhub.json`. A tag without one, or with an `id` that doesn't match, isn't listed. A GitHub or GitLab release on that tag adds its notes to the marketplace page.

A release can't change once the marketplace has seen it. It keeps the commit its tag pointed at, so moving the tag or force-pushing over it changes nothing. To publish any change, even a one-line fix, push a new tag.

## Submitting

1. Sign in on the marketplace with GitHub or Discord.
2. Submit the repository link, a title, a description and, if you want, screenshots and a YouTube video.
3. The first submission is reviewed by hand before it goes public.

After that, every new tag is picked up and published on its own within about 30 minutes. There is no second review.

## Installing without the marketplace page

In **Editor → Extensions → Store**, paste the extension's name or its marketplace link in the search box, press Enter, then choose **Install**. **Install from a .zip** on the same page takes a file or a link, for an extension that isn't on the marketplace. DashHub does not look for updates of that one. The same page opens when a link `dashhub://install/<id>` reaches the desktop app, or when the editor opens at `/edit?install=<id>`.
