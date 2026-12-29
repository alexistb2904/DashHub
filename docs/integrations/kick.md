---
title: Kick
description: Create your own Kick app to show your channel, and add the chat and the events.
order: 40
---

# Kick

Kick wants an app of your own. Three steps give you the live card and the actions. A fourth one, optional, brings the chat and the events to your screens.

1. In **Editor → Extensions**, turn on **Kick** and open the setup page linked on its card.
2. Click **Open Kick's Developer tab**, create an app and copy the values the page gives you. Tick the permissions for the channel, the chat, the rewards, moderation and events. The tab only opens with two-factor authentication turned on in your Kick account.
3. Copy the **Client ID** and the **Client Secret** back into the setup page and click **Save and sign in**. Allow your app, and Kick brings you back to the page.

You get the **Kick live card** (viewers, time live, title, category, subscribers) and actions for a chat message, the title, the category, and channel rewards, which you can create and turn on or off. Kick only lets DashHub change the rewards DashHub created.

**To get the chat and the events on your screens,** go on to the last step of the page. Kick only sends them to an address on the internet, so the PC needs a tunnel, a small program that gives it one.

1. Click **Turn it on**. DashHub opens a separate entrance for the tunnel that only accepts messages signed by Kick. Your pages and settings can't be reached through it.
2. If the PC has no tunnel yet, install [Tailscale](https://tailscale.com/download) and sign in to it (free, and the address never changes), or install cloudflared (no account, but a new address at every start). Then come back to the page.
3. Copy the command the page shows and run it in a terminal. The first time, Tailscale prints a link to allow Funnel on your account. With cloudflared, leave the terminal open.
4. In your Kick app, turn on **Enable Webhooks**, paste the address and save. The page gives you the address with Tailscale. cloudflared prints it in the terminal.
5. Click **Test it**. DashHub writes a short message in your chat and waits for Kick to send it back. When it arrives, the page says so.

The **Kick chat** and **Kick events** widgets then work like the Twitch ones: follows, subs, gifted subs, Kicks, channel rewards and the start and end of the stream.

- If the PC is off for a day, Kick stops sending. DashHub asks for them again at every start, then checks once an hour.
- With cloudflared, paste the new address in your Kick app each time you start the tunnel.
- An address you already set up to `/p/kick/webhook` keeps working.
- If you signed in with an earlier version, writing in the chat, changing the title and moderating ask you to tick those permissions in your Kick app, then to sign in again.
- The page needs a browser on the PC itself, so Kick doesn't run on a DashHub Server.
