---
title: Discord
description: Link Discord to see your voice channel, mute, change volumes and read messages from a screen.
order: 60
---

# Discord

<p align="center">
  <img src="../media/discord.webp" alt="The Discord page on a Nest Hub: the voice channel with who's talking, the text channel, mic and output faders, and keys for mute, deafen and push to talk" width="480">
</p>

Discord wants you to create a small app of your own before DashHub can connect. It sounds technical, but you only click and paste. There is no code to write and nothing to pay, and you do it once. It takes about two minutes.

## Connect in 7 steps

Before you start, open the Discord app on your PC and sign in. The Discord page below is only in English, so the button names are in English here too.

1. Open https://discord.com/developers/applications and sign in with your usual Discord account.
2. Click **New Application** in the top right. Type `DashHub` as the name, tick the box to accept the terms and click **Create**.
3. In the menu on the left, click **OAuth2**.
4. Under **Redirects**, click **Add Redirect**. Type `http://localhost` and click **Save Changes** at the bottom.
5. On the same page, turn on **Public Client** and click **Save Changes** again. Without it, Discord asks you to approve DashHub again about once a week.
6. Under **Client ID**, click **Copy**. Paste it in DashHub, in the setup assistant or in the editor under **Extensions → Discord**.
7. Discord opens a window on your PC and asks whether DashHub can connect. Click **Authorize**.

DashHub stays connected after a restart. You can ignore everything else on the Discord page: the **Client Secret** isn't needed, and there are no permission boxes to tick.

## What you can do

Add these from the editor, or start from a ready-made page: **Discord voice**, **Discord call**, **Discord chat** or **Game night**.

| I want to | Add this |
| --- | --- |
| See who is in my voice channel and who is talking, and change each person's volume | **Voice channel** widget |
| Mute my mic, deafen or leave the call | **Voice controls** widget, or a button |
| Share a screen or a program, or stop sharing | **Share screen** button |
| Turn my camera on or off | **Camera** button |
| Play Discord's soundboard sounds | **Discord soundboard** widget, or a **Discord sound** button |
| Read a text channel | **Channel messages** widget |
| Read my direct messages and groups, and join their calls | **Direct messages** widget |
| Open a channel or a conversation in Discord | **Open conversation** button |
| Get Discord's notifications on my screens | On by default, in **Extensions → Discord**. Tap one to read the conversation |
| See who is in a server's voice channels and join one | **Server voice channels** widget |
| Turn noise suppression, echo cancellation or the automatic mic level on or off | A button with the **Turn a voice option on or off** action |
| Switch between my headset and my speakers, or change mic | A button with the **Change the mic or headset Discord uses** action |
| Set the mic sensitivity, or the left/right balance of each person | **Microphone settings** and **Call mixer** widgets. Turn on **Voice tuning widgets** in **Extensions → Discord** first |
| Talk in push to talk without holding a key | **Talk** button: one press opens the mic, another closes it |
| Invite someone to my call | **Discord invite** button. Choose when the link expires and how many people can use it. It arrives as a notification, and in the clipboard when the Clipboard extension is on |
| Show what I'm doing on my profile, with a timer, a picture or links | **Discord status** button |

The Voice controls widget can also show the camera and screen share keys. Turn them on in its settings.

### Screen share

Join a voice channel or a call, then press **Share screen**. On Windows, your screen asks what to share:

- **A program:** if Discord recognizes it as a game, sharing starts at once, with the sound. For any other program, Discord opens its window on the PC and DashHub picks the program there for you, which takes a few seconds. If it can't find the program, the window stays open so you can choose yourself. To skip that window, add the program in Discord under **Settings → Registered Games**.
- **A screen or a window:** Discord opens its window on the PC. That's also where you choose whether to share the sound, because Discord doesn't let other apps choose it. If Discord sees a game running, it can share that game straight away.

To skip the question, choose the program in the button's settings. The button lights up once Discord is really sharing, and another press stops.

DashHub can't show what the other people in the call are sharing, because Discord doesn't give it to other apps.

### Direct messages and groups

Discord doesn't give other apps the list of your conversations. DashHub adds each one when it notifies you or when you're in its call, and remembers it. Keep **Read messages** on in **Extensions → Discord** for that. It also works with **Show Discord notifications** off, as long as the Direct messages widget is on a page.

To add a conversation yourself, turn on **Developer Mode** in Discord (**Settings → Advanced**), right-click the conversation and choose **Copy Channel ID**. Then paste the ID under **Pinned conversations** in the widget's settings.

Tap a conversation to read its latest messages. If someone is in a call there, you can join it. Discord doesn't let other apps send messages, react or mark a conversation as read, so replying and answering a game invite happen in Discord. The widget opens the right conversation for you.

If other people can see the screen, turn off **Show the last message** in the widget's settings. View-only screens never get this list or what's inside your conversations. Discord's notifications still show on every screen, with the start of the message, unless you turn them off.

### Soundboard

You can use either or both:

- The **Discord soundboard** widget plays Discord's sounds and your server's in your call. Without Nitro, it shows Discord's own sounds and those of the server you're in, because Discord refuses the others. Discord's other limits still apply: its cooldown, and channels where the soundboard is off.
- The **Soundboard** widget plays your own files, with or without Discord. Add sounds in **Extensions → Sound / Soundboard**. For your friends to hear them, they have to go through the microphone Discord listens to, with a virtual cable for example.

## When Discord asks again

Discord shows its window again when you add something new, such as the soundboard, a screen share button, a camera button or a channel to read. That's normal: it asks before allowing it. Click **Authorize**.

If you click **Cancel**, everything else keeps working. To be asked again, press the button or the sound once more. You can also click **Ask Discord again** next to the Application ID in **Extensions → Discord**: Discord then asks for everything your pages need, in one go. That is the quickest way after an update.

If you press something Discord hasn't allowed yet, your screen says so and offers the same button.

While the window is open, the other Discord buttons and widgets wait for your answer.

## If something goes wrong

| What you see | What to do |
| --- | --- |
| Nothing happens after pasting the ID | Check that the Discord app is open on this PC, not only in a browser. Its window can also hide behind the others: look at the taskbar. |
| A message about a missing "redirect" | Step 4 is missing or has a typo. Under **Redirects**, there must be exactly `http://localhost`. Click **Save Changes**, then click **Ask Discord again** in **Extensions → Discord**. |
| "Not authenticated or invalid scope" when you tap a sound | Your DashHub is too old to ask for this permission. Update it, then click **Ask Discord again** in **Extensions → Discord** and **Authorize** in Discord's window. |
| Discord asks you to approve DashHub every week | Turn on **Public Client** (step 5). The Discord status in DashHub has a link to the right page. |
| No window after clicking Cancel the first time | Click **Ask Discord again** in **Extensions → Discord**. |
| "Push to talk is on but no key is set" | Nobody can hear you. Tap the warning to switch to voice activity, or set a key in Discord. |
| The Discord soundboard isn't available | Your version of Discord may be too old. Update it. DashHub tries again after five minutes. |

Discord installed as Flatpak or Snap, or Vesktop, works too.

## Your privacy

Your Client ID and your Discord login stay on your PC. DashHub talks to the Discord app on that PC, and asks only for the permissions of the features you use. It contacts Discord's website for the login, and to check whether you have Nitro when you use the soundboard. Your screens load profile pictures, images and videos from Discord's servers.

DashHub keeps the name and picture of your conversations on the PC, never their messages.

| Permission in Discord's window | Used for |
| --- | --- |
| `identify`, `rpc` | Connecting, the voice channel, mic, volumes, invites, the status, and checking whether you have Nitro |
| `rpc.notifications.read` | Notifications |
| `messages.read` | The Channel messages and Direct messages widgets, and reading a conversation from its notification |
| `rpc.voice.write` | Soundboard sounds and the Talk button |
| `rpc.screenshare.read`, `rpc.screenshare.write` | The screen share button |
| `rpc.video.read`, `rpc.video.write` | The camera button |

Coming from an old DashHub that asked for the Client Secret? It is deleted by itself and you stay connected.
