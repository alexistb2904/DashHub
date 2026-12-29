---
title: Twitch
description: Create your own Twitch app and show your channel, its chat and its alerts.
order: 30
---

# Twitch

Twitch only lets apps you register yourself use your channel, so you make a small one for DashHub. It's free and takes about two minutes.

1. In **Editor → Extensions**, turn on **Twitch** and open the setup page linked on its card, on the PC that runs DashHub.
2. Click **Open the Twitch console**. The page gives you each value to put in Twitch's form, with a **Copy** button. Twitch asks for two-factor authentication before it lets you register an app: the **Security settings** button takes you there if it's off.
3. Copy the app's **Client ID** back into the setup page and click **Save**.
4. The page shows a code. Click **Open Twitch**, check that Twitch shows the same code and allow DashHub. The last step turns to **Connected** by itself.

On a [DashHub Server](../server/overview.md), which has no setup page, register the app at [dev.twitch.tv/console](https://dev.twitch.tv/console) with `http://localhost` under **OAuth Redirect URLs** and **Public** as the **Client Type**. Paste its Client ID in the extension's settings, and the card shows the code.

You get three widgets:

- **Twitch live card:** viewers, how long you've been live, title, category, followers and the next ad. A line behind the numbers draws the viewers of the last hour, and you can turn it off.
- **Twitch chat:** the chat as it comes in, with bits highlighted. Tap **Write a message** to answer. Tap a line to delete it, time its author out for 10 minutes or ban them. Scroll up to read back: the chat waits for you, then returns to the latest messages after a minute.
- **Twitch events:** follows, subscriptions, gifted subs, bits, raids, channel point redemptions, hype trains, polls, predictions and the start and end of the stream. The kinds you tick in the settings also show as a banner on every screen.

The actions: a stream marker, a clip, an ad, pushing the next ad back 5 minutes, a chat message, an announcement, the chat modes (slow, emote only, followers only, subscribers only), shield mode, the stream title and category, a shoutout, a raid (start or cancel), a poll (start or end) and a test event.

- No ready-made key posts in chat, runs an ad, starts a raid or a poll, or changes the title. Those are actions you add yourself.
- Ads, polls, subscriptions and channel points need an affiliate or partner channel. Twitch refuses them otherwise.
- If you signed in with an earlier version, everything keeps working. To delete messages and ban from the chat widget, click **Sign in again** on the setup page.
- Screens with view-only access can't write or moderate.
