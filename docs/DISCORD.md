# Link Discord

<p align="center">
  <img src="media/discord.webp" alt="The Discord page on a Nest Hub: the voice channel with who's talking, the text channel, mic and output faders, and keys for mute, deafen and push to talk" width="480">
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
|---|---|
| See who is in my voice channel and who is talking, and change each person's volume | **Voice channel** widget |
| Mute my mic, deafen or leave the call | **Voice controls** widget, or a button |
| Share my screen, or stop sharing | **Share screen** button |
| Turn my camera on or off | **Camera** button |
| Play Discord's soundboard sounds | **Discord soundboard** widget, or a **Discord sound** button |
| Read a text channel | **Channel messages** widget |
| Get Discord's notifications on my screens | On by default, in **Extensions → Discord** |
| See who is in a server's voice channels and join one | **Server voice channels** widget |
| Turn noise suppression, echo cancellation or the automatic mic level on or off | **Turn a voice option on or off** button |
| Switch between my headset and my speakers, or change mic | **Change the mic or headset** button |
| Talk in push to talk without holding a key | **Talk** button: one press opens the mic, another closes it |
| Invite someone to my call | **Discord invite** button: the link lasts a day. It arrives as a notification, and in the clipboard when the Clipboard extension is on |
| Show a short text on my profile | **Discord status** button |

The Voice controls widget can also show the camera and screen share keys. Turn them on in its settings.

### Screen share

Join a voice channel, then press **Share screen**. If Discord detects a game, it shares the game at once. Otherwise Discord opens its window on the PC so you can pick what to share. The button stays lit while you share, and another press stops.

DashHub can't show what the other people in the call are sharing, because Discord doesn't give it to other apps.

### Soundboard

You can use either or both:

- The **Discord soundboard** widget plays Discord's sounds and your server's in your call. Discord's own limits still apply: its cooldown, Nitro for another server's sounds, and channels where the soundboard is off.
- The **Soundboard** widget plays your own files, with or without Discord. Add sounds in **Extensions → Sound / Soundboard**. For your friends to hear them, they have to go through the microphone Discord listens to, with a virtual cable for example.

## When Discord asks again

Discord shows its window again when you add something new, such as the soundboard, a screen share button, a camera button or a channel to read. That's normal: it asks before allowing it. Click **Authorize**.

If you click **Cancel**, everything else keeps working. To be asked again, press the button or the sound once more. You can also click **Ask Discord again** next to the Application ID in **Extensions → Discord**: Discord then asks for everything your pages need, in one go. That is the quickest way after an update.

If you press something Discord hasn't allowed yet, your screen says so and offers the same button.

While the window is open, the other Discord buttons and widgets wait for your answer.

## If something goes wrong

| What you see | What to do |
|---|---|
| Nothing happens after pasting the ID | Check that the Discord app is open on this PC, not only in a browser. Its window can also hide behind the others: look at the taskbar. |
| A message about a missing "redirect" | Step 4 is missing or has a typo. Under **Redirects**, there must be exactly `http://localhost`. Click **Save Changes**, then save the Discord settings in DashHub again. |
| "Not authenticated or invalid scope" when you tap a sound | Your DashHub is too old to ask for this permission. Update it, then click **Ask Discord again** in **Extensions → Discord** and **Authorize** in Discord's window. |
| Discord asks you to approve DashHub every week | Turn on **Public Client** (step 5). The Discord status in DashHub has a link to the right page. |
| No window after clicking Cancel the first time | Click **Ask Discord again** in **Extensions → Discord**. |
| "Push to talk is on but no key is set" | Nobody can hear you. Tap the warning to switch to voice activity, or set a key in Discord. |
| The Discord soundboard isn't available | Your version of Discord may be too old. Update it. DashHub tries again after five minutes. |

Discord installed as Flatpak or Snap, or Vesktop, works too.

## Your privacy

Your Client ID and your Discord login stay on your PC. DashHub talks to the Discord app on that PC, and asks only for the permissions of the features you use.

| Permission in Discord's window | Used for |
|---|---|
| `identify`, `rpc` | Connecting, the voice channel, mic, volumes, invites and the status |
| `rpc.notifications.read` | Notifications |
| `messages.read` | The Channel messages widget |
| `rpc.voice.write` | Soundboard sounds and the Talk button |
| `rpc.screenshare.read`, `rpc.screenshare.write` | The screen share button |
| `rpc.video.read`, `rpc.video.write` | The camera button |

Coming from an old DashHub that asked for the Client Secret? It is deleted by itself and you stay connected.
