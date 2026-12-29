---
title: Icons
description: The names of the icons an extension can use, and how to add one.
order: 90
---

# Icons

Icon names come from the core set, in `apps/ui/src/core/remix.ts`:

`home edit grid mic mic-wave mic-off headphones headphones-off volume volume-off play pause next prev music gamepad chat discord phone-off lock sliders plug bell clock cpu monitor memory disk app folder terminal keyboard mouse globe moon sun cloud cloud-sun rain snow fog bolt drop branch grip repeat variable note layers type puzzle star heart thumb-down thumb-down-fill power camera video record broadcast user bot battery settings alert image plus minus x check trash copy chevron-up chevron-down chevron-left chevron-right bluetooth battery-charging battery-low download upload shuffle wifi speed lightbulb thermometer lock-open door shield tv speaker fire leaf gift user-add coin megaphone trophy flag eye eye-off scissors film timer pulse rotate refresh swap stop group send list map-pin rocket chart cart key window sparkle openai search webcam screenshot bookmark windy snowflake garage sofa water siren walk menu plane backspace shift steam xbox spotify twitch youtube external store wifi-off file-zip fullscreen panel-left panel-right arrow-up arrow-down line-chart pie-chart info devices help palette funnel calendar target api ranking undo redo heart-fill queue playlist-add album history more smartphone computer tablet repeat-one user-follow user-unfollow car github slack reddit epic gog heroic lutris docker elgato googlehome grafana homeassistant hue jellyfin kick kodi obs plex proxmox steelseries sonos deezer applemusic youtubemusic streamlabs tailscale trello uptimekuma star-fill amazon riot battlenet ea ubisoft itch rockstar steering snap-left snap-right blender figma forgejo gitlab jira linear qbittorrent radarr resolve sonarr synology todoist transmission truenas unraid remote dial rewind forward subtitles android apple piano signal bowl bed shirt plant pet`

To add one, map a name to a [Remix Icon](https://remixicon.com) in `NAMES`, or to a logo of [Simple Icons](https://simpleicons.org) in `BRANDS`, in `apps/ui/scripts/icons.mjs`, then run `node apps/ui/scripts/icons.mjs` (after `pnpm --dir apps/ui install`) to regenerate `remix.ts`.
