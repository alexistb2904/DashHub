---
title: YouTube
description: Create your own Google app and follow your YouTube live stream.
order: 50
---

# YouTube

Google only lets DashHub read your channel through a small project in your own Google account. It's free, Google asks for no card, and it takes about three minutes.

1. In **Editor → Extensions**, turn on **YouTube Live** and open the setup page linked on its card.
2. Click **Open Google Cloud** and sign in with the account that owns your channel. Google's page creates the project for you. Choose **Desktop app** as the application type, accept the terms and click **Continue**.
3. Google shows a client ID and a client secret, once. Copy both into the setup page and click **Save**.
4. Click **Open YouTube Data API v3**, check that your new project is selected at the top and click **Enable**.
5. Click **Sign in with Google** and allow your app. Google brings you back to the setup page.

If the page says the YouTube API is off, wait a minute after enabling it and click **Check again**.

On a [DashHub Server](../server/overview.md), which has no setup page, create an OAuth client of type **TVs and Limited Input devices** in a Google Cloud project where YouTube Data API v3 is on. Paste its client ID and secret in the extension's settings, and the card shows a code to type at Google.

You get two widgets:

- **YouTube live card:** viewers, time live, title, likes and subscribers, with the viewers of the last hour drawn behind.
- **YouTube live chat:** messages, with Super Chats, Super Stickers, gifts and new members highlighted. You can write, delete a message, time someone out or ban them, as with the Twitch chat.

There are also actions to post in the live chat and to change the stream's title.

**Google signs you out every week?** That happens with a project made the older way, whose status is **Testing**. Open [Audience](https://console.cloud.google.com/auth/audience), click **Publish app** and confirm, then sign in once more. Google may warn that it hasn't verified the app: it's yours, so click **Advanced** and go on. A project made with the steps above doesn't have this limit.

**What it uses of your daily allowance.** Google gives each project 10,000 units a day, counted from midnight Pacific time.

- The numbers cost about 120 units an hour while you're live and a screen shows them.
- The chat costs up to 1,800 units an hour, and only while a screen shows it. With the slowdown described below, a day's allowance covers about eight hours of chat.
- A message you send costs 20 units, a deleted one 20, a ban 200 and a new title 2.
- Past half of the allowance the chat refreshes less often. Near the end it pauses and says until when, and the numbers go on.
