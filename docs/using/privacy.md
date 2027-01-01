---
title: Privacy and security
description: Who can connect to DashHub, what it keeps, and everything that leaves your PC.
order: 150
---

# Privacy and security

## Who can connect

- By default, only the PC itself and the Cast device you picked can connect. Every other device on the network is refused.
- You can allow more devices by IP address, each one either **Display only** (it sees the pages, its taps do nothing) or **Display and control** (it can press your keys). A device that was refused shows up in the settings, so you can allow it in one click. A phone paired with a code from DashHub Companion gets **Display and control** from the start, because the code only shows on your PC. You can change it to **Display only** at the end of the pairing or in **Settings → Devices**.
- Each allowed browser gets a random secret in a cookie, so the device keeps its access when your router gives it a new address. The old address then loses that access. If another browser is still using the old address, DashHub asks you on the PC whether it's the same device before it changes anything. DashHub stores only a digest of the secret. Removing the device from the list cancels it.
- While an Android device is paired over Wi-Fi, DashHub announces its addresses and port on your local network (mDNS), so the phone can find the PC again. The announcement holds neither the PC's name nor anything about your setup.
- The Bluetooth connection is off until you turn it on. The phone and the PC then prove to each other that they know the pairing key, and everything between them is encrypted with AES-256-GCM. A phone linked that way has the rights you gave it, and can't open the editor.
- **Direct connection** can turn your PC into a Wi-Fi hotspot, only when you ask. A device that joins it still has to be allowed before it sees a page.
- A view-only screen shows a lock in its side rail. It sees that an agent is waiting and for how long, but not the command, the files or the session log, and it can't answer.
- Screens you added show what each agent is running by default. In **Settings → Devices**, or in a cast screen's settings, turn off **Show agent commands** to hide it on that screen. The activity, the time and the result stay, and the setting never gives the right to approve anything. A device you didn't add never receives a command, even when you open the pages to the local network.
- You can also open the pages to the whole local network, view only or with control. Both are off by default, and full control asks you to confirm first, because a key can start apps and run commands on your PC. This option only covers local addresses.
- Out of the box, DashHub only answers on your local network. To use it from elsewhere, see [Use DashHub away from home](#use-dashhub-away-from-home).
- The editor and anything that changes your setup answer only on the PC itself (`127.0.0.1`), whatever you allow. [DashHub Server](../server/security.md) has its own rules.
- A screen can only run the actions of widgets you set up. It can't send arbitrary commands.
- The server checks the `Host` header and the origin of each request, so a web page open on your PC can't drive it.

## Use DashHub away from home

1. Connect the remote device and the PC through a VPN: Tailscale or WireGuard on the PC itself, WireGuard on your router, a Tailscale subnet router and so on.
2. On the device, open the PC's address on that network: `http://<PC address>:<port>/`. In **Settings → Devices → Network settings**, **Automatic** already gives each device the address of its own network, and **Choose** limits DashHub to the connections you tick, such as Wi-Fi and Tailscale.
3. On the PC, add the device's VPN address (IPv4) to the allowed devices.

**Never open DashHub to the internet.** The pages are plain HTTP, so keep them behind a VPN. Forwarding the port on your router isn't enough anyway: DashHub refuses any request addressed to something other than `localhost`, the PC's name or one of the PC's own addresses, which keeps web pages from reaching it through DNS rebinding.

## What DashHub keeps

- DashHub has no analytics, no advertising and no account. Your layouts, keys, activity history and sign-ins stay on your PC. [What leaves your PC](#what-leaves-your-pc) lists the rest.
- Activity is off until you turn it on. It saves times and the names of apps, games, projects and languages (file names only if you turn that on), never window titles, file contents, prompts or the keys you press. To count the lines an AI agent changed, DashHub compares the file before and after in memory and keeps only the two numbers. What you put in **Don't count** leaves no name in the history. [Activity](activity.md) has the details.
- The AI assistant sends nothing until you connect an AI and write to it. Your key or your ChatGPT sign-in stays in a file on your PC that only your account can read. It reads without asking, and shows you each change before it makes it, unless you choose **Allow everything**. If Codex on this PC uses the same ChatGPT account, DashHub asks it for your 5-hour and weekly limits. Dictation runs on your PC: your voice is turned into text there and is never saved or sent.
- DashHub only listens to your keyboard and mouse while one of your automations starts on a shortcut or a click, or while an extension has a shortcut you chose, such as the one that saves a clip. It compares each press with those shortcuts, on your PC, and keeps or sends nothing.
- Clips is off until you turn it on. It then keeps the last seconds of your screen, and the sounds you added, in the memory of your PC, and writes them to your clips folder only when a key or an automation asks. A video you start is written there until you stop it. Your microphone is left out unless you turn it on. Nothing is sent anywhere. If you turn on automatic clips, it also listens to your microphone while it records, to notice a laugh, a shout or your words. That happens on your PC, and what you say is not kept.
- The Sound visualizer only listens while one of its widgets is on a screen. It keeps nothing, and sends that screen only the height of the bars. It hears a microphone only if you add one to a widget.
- A chart with a period, and a state timeline, make DashHub keep the values they show for up to 30 days, in the file `storage/history.db` of its data folder. Values that no page shows over time are not kept. A screen that may not see a value now can't see its past either.

## What leaves your PC

The website and its store have their own [privacy policy](https://getdashhub.app/privacy).

**DashHub itself**

| When | Where | What |
| --- | --- | --- |
| At startup and every six hours, unless you turn automatic updates off. The Android app does the same while it is open. A DashHub server checks once a day | getdashhub.app, or GitHub if the site doesn't answer. A DashHub server always asks GitHub | A request for the latest version. After an update, the editor also reads its release notes on GitHub |
| At startup and every 15 minutes, if you installed something from the store | getdashhub.app | The names and versions of those extensions, themes and widgets, and your DashHub version |
| When you open the store or install from it | getdashhub.app, then GitHub or GitLab for the files | What you open or install, and your DashHub version |
| When you install the Companion app or a text recognition pack from DashHub | GitHub | A download request |
| When you ask the editor's AI assistant something | The provider you chose: ChatGPT, OpenAI, OpenRouter or the address you typed. An AI on your PC keeps it there | Your message, the page you are on, and what the assistant looks up to answer: your pages, extensions and their settings without passwords or tokens, what the widgets show, and the names of your devices, apps and Home Assistant entities |
| When you download a dictation model | Hugging Face | A download request |
| When you send a suggestion or read the replies | getdashhub.app | Your text, the app version, your language and a short description of your setup: the system and its version (on Linux, the distribution and the desktop), the kind of package, the processor type and the web engine |

DashHub up to 0.5.7 and Companion up to 0.3.17 reach the same site at its previous address, dashhub.alexistb.com.

**Extensions included with DashHub**, only while you use them

| Extension | Where | What |
| --- | --- | --- |
| Weather | Open-Meteo | Your city name, then its coordinates. While the PC is off, the screen asks Open-Meteo itself |
| Media, for lyrics | LRCLIB, Unison, lrc.red, lrcmux, ReccoBeats and iTunes | The track title, artist and length |
| Games | Steam, GOG, Epic Games, Microsoft and Wikipedia, plus SteamGridDB if you add a key | The games you have, to find covers, descriptions and ratings. Turn off **Get missing covers and game details online** to stop it. If you add a Steam key, Steam also gets that key and your account, to list your friends |
| AI Agents, for quotas | The provider of each agent you use, such as Anthropic, OpenAI, GitHub, Google, xAI or Mistral | A usage request made with the sign-in that agent already keeps on your PC. Turn off **Read quotas from your agent accounts** to stop it |
| Discord, Twitch, YouTube, Spotify, Kick, Slack, Trello, Todoist, Jira, Linear, GitHub, GitLab, Forgejo, Gitea, Tailscale | That service | What the widget or key needs, with the account or token you gave |
| Deezer | Deezer, through its app on your computer | Your searches, likes and the lists a screen opens, with the account signed in to the app. Covers load from Deezer |
| Apple Music | Apple, through Cider, Apple Music or Music on your computer | Your searches, likes and the lists a screen opens, with the account signed in to the app. With Cider, covers load from Apple |
| YouTube Music | YouTube Music, directly and through Pear Desktop or YouTube Music Desktop App | Your searches and the lists a screen opens, sent without your account. Likes and what you play go through the app, with the account signed in to it. Covers load from Google |
| Google Home | Google | The commands you give it, once you've signed in. It finds Google speakers on the local network without any account |
| Streamlabs | sockets.streamlabs.com | Your Socket API token, only if you give one |
| Hue | discovery.meethue.com | A request for your bridge's address, only when you haven't set one |
| Markets | CoinGecko and Twelve Data | The coins and symbols you follow, and your Twelve Data key |
| Radio | Radio Browser and the station | Your search and the station you play |
| Soundboard | myinstants.com | Your search and the sounds you download |
| Network, for the speed test | Cloudflare | Test data |
| Docker, for image updates | The registry of each image, such as Docker Hub or GitHub | The name of the image, asked by Docker itself twice a day. Turn off **Look for image updates** to stop it |
| Google Calendar, iCloud, Notion or a CalDAV server | That service, only if you connect an account | A read of the calendars or databases you ticked, with the sign-in you gave. A copy of the events stays on your PC |
| Calendars, reminders and notes of a Mac | None | DashHub reads the calendars, lists and notes you picked in Apple's own apps, on the Mac. A copy of the events and notes stays there. A reminder you mark done is saved in Apple Reminders |
| Mail, calendar links, RSS, websites and API requests | The addresses you enter | What that server needs, including the sign-in you typed |
| Home Assistant, Jellyfin, Plex, Kodi, Docker, Proxmox, Grafana, your MQTT broker and other services you host | The address you enter | Your commands and the sign-in you typed. If you turn on **Show this PC in Home Assistant**, the sensors you pick go to your own MQTT broker |

Any service you contact sees your IP address. HTML and web page widgets, and extensions made by other people, can contact any address they contain, so read what they do before you add them.

## Android Companion battery data and suggestions

- **Battery data.** Measurements and the rolling 24-hour sample history stay on the Android device and are sent only to its paired DashHub PC, through the existing local Companion sync. They are collected while Companion is running.
- **Suggestions.** They are optional. Tapping Send, on a suggestion or on a reply in My feedback, transfers the message, Companion version, language and Android version to the DashHub website and its private Discord feedback channel. No pairing token, battery measurements or device identifiers are attached.
- **Replies to your suggestions.** New versions keep a private access key on the Android or desktop installation that sent the suggestion, so it can read replies and write back without an account. The site stores only the key's hash and deletes private feedback tickets and replies after 90 days. The Discord notification does not include that key. The site uses the existing IP-based hourly feedback rate limit.
- **Shelly plug.** The optional local control stores the plug's private address and device ID only on Android. The paired PC receives only the control mode, thresholds and last reported status.
