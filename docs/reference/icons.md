---
title: Icons
description: The names of the icons an extension can use, and how to add one.
order: 90
---

# Icons

Icon names come from the core set, in `apps/ui/src/core/remix.ts`:

`home grid mic mic-wave mic-off headphones headphones-off volume volume-off play pause next prev music gamepad chat discord phone-off lock sliders plug bell clock cpu monitor memory disk app folder terminal keyboard mouse globe moon sun cloud cloud-sun rain snow fog bolt drop branch grip repeat variable note layers type puzzle star heart power camera video record broadcast user bot battery settings alert image plus minus x check trash copy chevron-up chevron-down chevron-left chevron-right bluetooth battery-charging battery-low download upload shuffle wifi speed lightbulb thermometer lock-open door shield tv speaker fire leaf gift user-add coin megaphone trophy flag eye eye-off scissors film timer pulse refresh swap stop group send list map-pin rocket chart cart key window sparkle search webcam screenshot bookmark windy snowflake garage sofa water siren walk`

To add one, map a name to a [Remix Icon](https://remixicon.com) in `NAMES` in `apps/ui/scripts/icons.mjs`, then run `node apps/ui/scripts/icons.mjs` (after `pnpm --dir apps/ui install`) to regenerate `remix.ts`.
