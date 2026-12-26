import { useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import { env } from "../../../server/env";
import { Icon } from "../../components/Icon";
import { Rich } from "../../components/Rich";
import { DISCORD, crumbs, faqPage, plain, seo } from "../../seo";
import faqCss from "../../styles/faq.css?url";
import type { Route } from "./+types/faq";

type Part = string | [label: string, text: string][];
type Question = { id: string; q: string; a: string; more?: Part[]; also?: string };
type Group = { id: string; title: string; questions: Question[] };

const REPO = "https://github.com/alexistb2904/DashHub";
const DOCS = `${REPO}/blob/main/docs`;

const COMMON: [id: string, label: string][] = [
	["free", "Is it free?"],
	["which-screens", "Which screens work?"],
	["apps", "Which apps?"],
	["data", "Privacy"],
	["virus", "Antivirus"],
	["refused", "My phone is refused"],
];

const GROUPS: Group[] = [
	{
		id: "start",
		title: "Before you install",
		questions: [
			{
				id: "what",
				q: "What is DashHub?",
				a: "An app for your PC that turns a phone, a tablet or another screen into a touch control deck.",
				more: [
					"You tap that screen to run your music, Discord, your stream, your lights, your apps and your AI agents. You build the pages yourself in an editor on the PC, and the screen updates while you work.",
					"You can [try the editor in your browser](/demo/editor.html) before you install anything.",
				],
			},
			{
				id: "free",
				q: "Is it free?",
				a: `Yes, all of it, with no paid edition and no subscription. The code is on [GitHub](${REPO}) under the MIT license.`,
				also: "price cost pay premium trial open source licence",
			},
			{
				id: "need",
				q: "What do I need?",
				a: "A PC with Windows 10 or 11, macOS or Linux, and a second screen on the same network.",
				more: [
					"The screen can be an Android phone or tablet with the free Companion app, anything with a recent browser (an iPad, a laptop, an Echo Show), or a Google Nest Hub or another Cast display.",
				],
				also: "requirements",
			},
			{
				id: "pc-on",
				q: "Does my PC have to stay on?",
				a: "Yes, DashHub runs on it. When the PC sleeps, your screens switch to a dim clock and come back when it wakes up.",
				more: ["If you want your screens on day and night, run [DashHub Server](#server) on a Raspberry Pi or a NAS instead."],
				also: "sleep off shutdown standby always",
			},
			{
				id: "account",
				q: "Do I need an account or admin rights?",
				a: "No account, and no admin rights on Windows.",
				more: [
					"On Windows, the installer sets DashHub up for your user only. On Linux, the .deb and .rpm packages install with sudo like any other package.",
					"Some extensions ask you to sign in to your own Twitch, YouTube or Spotify account once you turn them on. The website has its own optional [account](#site-account), for publishing and commenting.",
				],
				also: "administrator sudo login register",
			},
			{
				id: "setup",
				q: "How long does setup take?",
				a: "A few minutes. An assistant connects your screen and builds your first pages.",
				more: ["You pick the language, the screen and what to show, such as music, streaming or your lights. You can skip any step and come back to it later in the editor."],
			},
			{
				id: "stream-deck",
				q: "Do I need a Stream Deck?",
				a: "No. DashHub puts keys, sliders and live widgets on a screen you already own.",
				more: [
					"If you have a Stream Deck, DashHub can also show its pages on the keys.",
					"See how DashHub compares with [Stream Deck](/compare/stream-deck), [Macro Deck](/compare/macro-deck) or [PhoneBox](/compare/phonebox).",
				],
				also: "elgato alternative macro pad",
			},
			{
				id: "languages",
				q: "Which languages does the app speak?",
				a: "Sixteen. DashHub follows your system's language, or you choose one during setup.",
				more: ["Chinese, Dutch, English, French, German, Indonesian, Italian, Japanese, Korean, Norwegian, Polish, Portuguese, Russian, Spanish, Turkish and Ukrainian."],
				also: "translation",
			},
			{
				id: "performance",
				q: "Will it slow my PC down?",
				a: "It shouldn't. DashHub's server uses about 50 MB of memory and less than 0.2% of the processor.",
				also: "performance fps ram cpu games resources lag",
			},
		],
	},
	{
		id: "screens",
		title: "Screens and devices",
		questions: [
			{
				id: "which-screens",
				q: "Which screens work?",
				a: "Almost anything that opens a web page. Landscape works best.",
				more: [
					[
						["Android phone or tablet", "Yes, with the [Companion app](/docs/android) on Android 5 or later, or in a browser. Android 2.3 to 4.4 uses [a small separate app](/docs/android#android-23-to-44)."],
						["iPad, iPhone, laptop, second monitor", "Yes, in Safari 17, Chrome or Edge 95, Firefox 121, or anything newer."],
						["Google Nest Hub", "Yes, with touch. The 1st generation is tested every day, and the 2nd works the same."],
						["Nest Hub Max, Lenovo Smart Display 7 and 10", "Should work with touch, going by other people's reports. Not tested here."],
						["Chromecast, Google TV, TVs with Cast", "Shows your pages, but you can't tap them."],
						["Amazon Echo Show", "Yes, in its Silk browser, [with one catch](#echo-show)."],
						["Nest Mini, Nest Audio, Lenovo Smart Clock", "No. They have no screen, or can't show web pages."],
					],
				],
				also: "compatible compatibility supported devices raspberry pi",
			},
			{
				id: "tablet",
				q: "Does it work on an iPad, an iPhone or an Android tablet?",
				a: "Yes. Open the address DashHub shows in the device's browser, then allow the device on the PC.",
				more: [
					"The address and its QR code are in Settings, Devices. On an iPad or iPhone, add the page to the home screen to hide the address bar. The [browser guide](/docs/browser) has the steps.",
					"On Android, the free [Companion app](/docs/android) handles full screen, brightness and standby for you.",
				],
				also: "ios safari",
			},
			{
				id: "android-app",
				q: "What does the Android app add?",
				a: "Full screen, brightness, a standby clock, and pairing with a QR code. It's optional and free.",
				more: [
					"The PC shows the phone's battery and changes its brightness, standby, ringer and media volume. On a tablet that stays on your desk, DashHub can be the Android Home app.",
					"It connects over Wi-Fi. A USB cable works too, once you turn on USB debugging on the phone. The [Android guide](/docs/android) covers both.",
				],
				also: "companion apk usb cable wired adb",
			},
			{
				id: "without-nest",
				q: "Can I use DashHub without a Nest Hub?",
				a: "Yes. An old phone, a tablet, an iPad, a spare laptop or a second monitor all work.",
				more: ["For a second monitor on the same PC, [open DashHub in a browser window](/docs/browser#monitor) and move it over."],
			},
			{
				id: "nest-install",
				q: "Do I need a jailbreak or custom OS to use a Google Nest Hub as a dashboard?",
				a: "No. DashHub sends its pages over Google Cast, so you install nothing on the Hub.",
				more: ["You don't turn on developer mode either. The [Nest Hub guide](/guides/google-nest-hub-dashboard) shows how to set it up."],
				also: "root firmware chromecast",
			},
			{
				id: "echo-show",
				q: "Can I use DashHub on an Amazon Echo Show?",
				a: "Yes, in its Silk browser. You may have to reopen the page now and then.",
				more: [
					"Connect the Echo Show to the same network as your PC, open the address DashHub shows in Silk, then allow the device in DashHub. You don't need an Alexa skill, Google Cast or Home Assistant.",
					"Silk can go back to the Echo's home screen after a while without use, or after a restart. When that happens, open the page again. DashHub hasn't been tested on every Echo Show model.",
				],
				also: "alexa",
			},
			{
				id: "how-many",
				q: "How many screens can I use at once?",
				a: "Up to 16 Cast displays and 64 other devices.",
				more: ["Each screen can show its own profile, so the one by the keyboard can hold your keys while the one on the shelf shows music."],
				also: "multiple several",
			},
			{
				id: "view-only",
				q: "Can a screen just watch, without pressing keys?",
				a: "Yes. You set each device to view only or control.",
				more: ["On a view-only screen, taps do nothing. It can show that an AI agent is waiting, but it can't answer."],
				also: "lock kids guest read only permission",
			},
		],
	},
	{
		id: "extensions",
		title: "Apps, widgets and extensions",
		questions: [
			{
				id: "apps",
				q: "Which apps does it work with?",
				a: "More than 50 extensions come with DashHub, all free. You turn on the ones you want.",
				more: [
					[
						["Music and sound", "Spotify, media keys, synced lyrics, Sonos, SteelSeries Sonar, Voicemeeter, internet radio, a soundboard"],
						["Streaming", "OBS Studio, Streamlabs, Streamer.bot, Twitch, YouTube, Kick"],
						["Chat and calls", "Discord, Slack, Microsoft Teams, Zoom, Google Meet"],
						["Work", "Mail, calendars, reminders, notes, GitHub, Trello, slide shows"],
						["AI agents", "Claude Code, Codex, GitHub Copilot, Cursor, Gemini CLI and [others](#agents)"],
						["Home", "Home Assistant, Google Home, Philips Hue, Elgato lights, Govee, WiZ, LIFX, Nanoleaf, Tapo, Kasa, Yeelight, Twinkly, Lepro, WLED, OpenRGB, 3D printers"],
						["Games", "Steam, Epic Games, GOG, Xbox, live stats from CS2, Dota 2 and LoL, Minecraft servers"],
						["Films and series", "Plex, Jellyfin, Kodi"],
						["Your PC", "Apps, power, volume, clipboard, notifications, batteries, temperatures"],
						["Servers and network", "Docker, Proxmox, Tailscale, Uptime Kuma, Pi-hole, AdGuard Home, Wake-on-LAN"],
						["Feeds and data", "Weather, RSS, stocks and crypto, website checks, [any web API](/docs/api-requests), [webhooks](/docs/webhooks)"],
					],
					"The [store](/extensions) has more, made by other people, and the app installs them in one click.",
				],
				also: "integrations plugins compatible supported",
			},
			{
				id: "agents",
				q: "Which AI agents can I answer from the screen?",
				a: "Claude Code, Codex, GitHub Copilot CLI and several others. DashHub never allows anything by default.",
				more: [
					[
						["Allow or deny from the screen", "Claude Code, Codex, GitHub Copilot CLI, Muse Code, OpenCode, Qwen Code, WorkBuddy, ZCode, Kiro"],
						["The same, once you turn it on", "Cursor, and terminal commands in Antigravity"],
						["You only see what they do", "Gemini CLI, Amp, Hermes Agent, Grok, Kimi Code, Mistral Vibe, Cline, Command Code, Factory Droid, Auggie, Pi"],
					],
					`If you don't answer in time, the request goes back to the agent's own window. The [AI agents guide](${DOCS}/AI_AGENTS.md) explains how to connect each one.`,
				],
				also: "permission approve",
			},
			{
				id: "automations",
				q: "Can it do things on its own?",
				a: "Yes. An automation runs your actions at a set time, on a keyboard shortcut, or when something changes.",
				more: ["For example, one shortcut can turn off the lights, open Jellyfin and set the volume of your speakers. Automations run even when no screen is open."],
				also: "automate schedule macro trigger routine sequence",
			},
			{
				id: "themes",
				q: "Can I change how it looks?",
				a: "Yes. Pick a theme, or change the colors, the font and the corners yourself.",
				more: ["DashHub comes with six themes, each with a light and a dark version that can follow your PC or the sun. The [themes guide](/docs/themes) shows how to make your own and get [ones from other people](/themes)."],
				also: "color colour dark light mode customize appearance skin",
			},
			{
				id: "custom-html",
				q: "Can I build my own widget without writing an extension?",
				a: "Yes. Add a Custom HTML widget and paste your HTML, CSS and JavaScript.",
				more: ["It can read the DashHub values you share with it and run actions when you tap it. The [Custom HTML guide](/docs/custom-html) has examples to copy."],
			},
			{
				id: "write",
				q: "Can I write my own extension?",
				a: "Yes. A simple one is a Python file of about thirty lines.",
				more: [`Start with [Writing a plugin](${DOCS}/PLUGINS.md), then follow the [publishing guide](/publishing) to list it in the store.`],
				also: "plugin developer api python",
			},
			{
				id: "store",
				q: "Is what's in the store safe to install?",
				a: "Not automatically. Install only what you trust, because extensions run with the same rights as DashHub.",
				more: [
					"The first submission of every extension is reviewed before it's published. Later versions aren't, and neither are profiles, themes and most widgets. The HTML code of a widget is checked before it appears, and again each time it changes. The review is a reasonable look, not a security audit.",
					"The extensions that come with DashHub are made by the project. Everything else belongs to its author.",
				],
				also: "review reviewed malware security community trust",
			},
			{
				id: "import",
				q: "Is it safe to import someone else's profile?",
				a: "Mostly. Nothing runs during the import, and risky actions arrive switched off.",
				more: [
					"DashHub first shows what the file holds. Actions that run commands, open apps, type text, use the network or control your home stay off until you turn them on, and so does every automation.",
					"Custom HTML widgets are real code, so read them before you use the profile. The [profiles guide](/docs/profiles) shows what to check.",
				],
			},
		],
	},
	{
		id: "privacy",
		title: "Privacy and your network",
		questions: [
			{
				id: "data",
				q: "What data leaves my PC?",
				a: "Only what a feature needs to work. The app has no analytics, no ads and no account.",
				more: [
					[
						["Updates", "DashHub asks GitHub for its latest version at startup and every six hours. You can turn that off."],
						["The store", "If you installed something from it, DashHub sends the names and versions of those items, and its own version, every 15 minutes to find updates."],
						["Extensions", "Each one contacts its own service. Weather sends your city to Open-Meteo, and lyrics send the song's title, artist and length to the lyrics sites."],
						["Suggestions", "Your message, the app version, your language and a few words about your system, only when you press Send."],
					],
					`Your pages, keys, activity history and sign-ins stay on your PC. The [app's privacy page](${DOCS}/PRIVACY.md) lists every service, and the website has its own [privacy policy](/privacy).`,
				],
				also: "telemetry tracking gdpr collect personal analytics",
			},
			{
				id: "internet",
				q: "Does it need the internet?",
				a: "Not between your PC and your screens. They talk over your local network.",
				more: ["The extensions that use an online service need it, such as weather, lyrics, Twitch or Spotify. So do updates and the store."],
				also: "offline cloud",
			},
			{
				id: "wifi",
				q: "Can someone else on my Wi-Fi control my PC?",
				a: "Not unless you let them. DashHub refuses every device you haven't allowed.",
				more: [
					"You allow devices one at a time, as view only or control. You can open the pages to your whole network, but that's off by default and full control asks you to confirm.",
					"A screen can only run the keys you set up, never a command of its own. The editor only answers on the PC itself.",
				],
				also: "security hack network",
			},
			{
				id: "remote",
				q: "Can I use it away from home?",
				a: "Yes, through a VPN such as Tailscale or WireGuard. There's no cloud service in between.",
				more: [
					"Install the VPN on the PC, or use one that reaches your home network. Open the PC's address on that network from the remote device, then allow the device in DashHub.",
					"Forwarding a port on your router doesn't work. DashHub refuses it on purpose, and its pages are plain HTTP, so keep them behind the VPN.",
				],
				also: "outside internet port forward 4g",
			},
			{
				id: "secrets",
				q: "Where are my passwords and tokens kept?",
				a: "On your PC, in DashHub's own folder. Exported profiles leave them out, and DashHub never writes your passwords to its logs.",
				also: "credentials keys",
			},
		],
	},
	{
		id: "antivirus",
		title: "Antivirus and security warnings",
		questions: [
			{
				id: "virus",
				q: "My antivirus flags the installer. Is DashHub a virus?",
				a: "No. It's a false positive from a few antivirus engines.",
				more: [
					"DashHub presses keys, opens and closes apps and runs commands on your PC, which automated scanners can read as suspicious. The installers also aren't signed with a certificate Windows recognizes, which makes a flag more likely.",
					`All the code is on [GitHub](${REPO}) if you want to check what it does.`,
				],
				also: "malware trojan virustotal defender",
			},
			{
				id: "smartscreen",
				q: 'Windows shows a blue "Windows protected your PC" box. What do I do?',
				a: "Click More info, then Run anyway. SmartScreen warns about apps it hasn't seen much yet.",
				also: "unknown publisher blocked",
			},
			{
				id: "mac-blocked",
				q: "macOS won't open DashHub.",
				a: "Open System Settings, then Privacy & Security, and click Open Anyway.",
				more: ["macOS blocks the first launch because Apple hasn't checked the app."],
				also: "gatekeeper damaged notarized",
			},
		],
	},
	{
		id: "versions",
		title: "Install, update and move",
		questions: [
			{
				id: "which-download",
				q: "Which version should I download?",
				a: "The [download page](/download) picks the right one for your system.",
				more: [
					[
						["Windows 10 and 11", "The 64-bit installer (setup.exe)"],
						["Mac with Apple silicon", "The .dmg that ends in aarch64"],
						["Mac with an Intel processor", "The .dmg that ends in x64"],
						["Debian, Ubuntu, Mint, Pop!_OS", "The .deb"],
						["Fedora, openSUSE", "The .rpm"],
						["Arch, Manjaro and other Linux", "The AppImage"],
					],
				],
				also: "installer 32-bit m1 exe dmg",
			},
			{
				id: "updates",
				q: "Does it update itself?",
				a: "Yes. It downloads the new version in the background and installs it when you click Restart to update.",
				more: [
					"The button is in Settings, Updates and in the tray menu. DashHub checks the file's signature first. On Linux, the .deb and .rpm ask for your password.",
					"DashHub Server doesn't update itself. It tells you when a version is out, and you pull the new image.",
				],
				also: "upgrade version",
			},
			{
				id: "mac",
				q: "Is the macOS version complete?",
				a: "Nearly. It's newer than the others, though, and has been tried on fewer computers.",
				more: [
					"macOS asks you to allow DashHub under Accessibility before it can press keys. Reading the Mac's notifications needs Full Disk Access. Now playing is off until you turn it on, and there's no SteelSeries support.",
					`If something doesn't work on yours, [tell us on GitHub](${REPO}/issues).`,
				],
				also: "apple macbook",
			},
			{
				id: "linux",
				q: "Does Linux get the same features as Windows?",
				a: "Nearly all of them. It was tested on Manjaro with KDE Plasma 6 and Wayland, and is built for GNOME and X11 too.",
				more: ["Logitech G HUB and SteelSeries Sonar don't exist on Linux, so DashHub works with Arctis headsets directly. On GNOME with Wayland, profiles that follow the app in front need a GNOME extension."],
				also: "ubuntu arch fedora",
			},
			{
				id: "server",
				q: "Can it run without a PC?",
				a: "Yes. DashHub Server runs on a Raspberry Pi, a NAS or any small Linux box with Docker.",
				more: [
					"It keeps your screens and automations going while every PC is off. A Raspberry Pi 4 or 5 is enough. The [server guide](/docs/server) takes about ten minutes.",
					"Media keys, volume, Discord and the other things that happen on a PC still need one, which you link to the server.",
				],
				also: "docker nas synology home lab headless self-host",
			},
			{
				id: "several-pcs",
				q: "Can I control several PCs from one screen?",
				a: "Yes, by linking each PC to a DashHub Server.",
				more: ["Their actions then appear under each PC's name, and you choose what the server may do on each one. [Link a PC](/docs/server/link-pc) explains how."],
				also: "multiple computers laptop work",
			},
			{
				id: "backup",
				q: "How do I back up my pages or move to another PC?",
				a: "In the editor, open Profiles and click Export every page. Import that file on the other PC.",
				more: [
					"The file leaves out passwords, tokens, and the text of commands and scripts, so you fill those in again. Actions that run commands or open apps arrive switched off until you allow them.",
					"To get your earlier pages back after a reset, use Get my previous pages back in Settings, General.",
				],
				also: "transfer restore new computer export import save",
			},
			{
				id: "changes",
				q: "What does DashHub change on my computer?",
				a: "It installs for your user, keeps its files in one folder and starts when you sign in.",
				more: [
					[
						["Windows", "%APPDATA%\\com.dashhub.desktop"],
						["macOS", "~/Library/Application Support/com.dashhub.desktop"],
						["Linux", "~/.local/share/com.dashhub.desktop"],
					],
					"You can turn off the start at sign-in in Settings, General. If you connect an AI agent, DashHub adds its hooks to that agent's settings and keeps a copy of the original file.",
				],
				also: "startup autostart files folder data location",
			},
			{
				id: "uninstall",
				q: "How do I uninstall it, and what stays behind?",
				a: "Remove it like any other app. Your settings and pages stay until you delete DashHub's folder.",
				more: [
					"If you connected AI agents, remove the hooks first in Extensions, AI agents, because uninstalling leaves them in place.",
					[
						["Windows", "Settings, Apps, Installed apps"],
						["macOS", "Turn off the start at sign-in in DashHub's settings, quit it, then drag it to the Trash"],
						["Linux", "Your package manager, or delete the AppImage"],
					],
					"The folder's location is under [What does DashHub change on my computer?](#changes)",
				],
				also: "remove delete",
			},
		],
	},
	{
		id: "trouble",
		title: "Something isn't working",
		questions: [
			{
				id: "refused",
				q: "My tablet or phone gets refused.",
				a: "Allow it on the PC. It's waiting in Settings, Devices, under Tried to connect.",
				more: ["If it worked before, its address on your network probably changed. Allow it again, and give it a fixed address in your router so this doesn't happen again."],
				also: "access denied blocked doesn't have access",
			},
			{
				id: "blank",
				q: "The page shows on the screen but never connects.",
				a: "Your PC's firewall is probably blocking DashHub. Let it through on private networks.",
				more: [
					"On Windows, open Windows Security, then Firewall & network protection, then Allow an app through firewall, and tick dashhub-server for Private. If Windows marks your network as Public, change it to Private.",
					"Check that the screen and the PC are on the same network too. Guest Wi-Fi often keeps devices apart.",
				],
				also: "firewall white black loading connecting stuck port",
			},
			{
				id: "old-browser",
				q: "My old tablet says its browser is too old.",
				a: "Update its browser. DashHub needs Safari 17, Chrome or Edge 95, Firefox 121, or anything newer.",
				more: ["If an Android tablet can't get there, try the [Companion app](/docs/android). It works from Android 5, after you update Android System WebView in the Play Store.", "On Android 2.3 to 4.4, use [the small app for old tablets](/docs/android#android-23-to-44) instead."],
				also: "webview outdated blank",
			},
			{
				id: "cast-drops",
				q: "My Nest Hub stops showing DashHub after a while.",
				a: "Wait two minutes. DashHub notices and puts the page back by itself.",
				more: ["If it doesn't come back, Settings, Devices shows where it's stuck and has a Reconnect button. The [Cast guide](/docs/cast#troubleshoot) covers the other cases."],
				also: "chromecast disconnect drops cast",
			},
			{
				id: "spotify",
				q: "The Spotify keys don't do anything.",
				a: "They need Spotify Premium. Spotify refuses playback commands from free accounts.",
				more: ["The Now playing widget still plays and pauses without the Spotify extension."],
			},
			{
				id: "linux-keys",
				q: "Keys don't type anything on Linux.",
				a: "With the AppImage, do the one-time device step from the [download page](/download). The .deb and .rpm already handle it.",
				also: "uinput udev",
			},
			{
				id: "bug",
				q: "Where do I report a bug?",
				a: `On [GitHub](${REPO}/issues). Say which system you're on and which screen you use.`,
				also: "issue crash contact support help discord",
			},
			{
				id: "suggest",
				q: "How do I suggest a feature?",
				a: "In the app, open Settings, Updates and write it under Something to add or fix?",
				more: ["It's anonymous. Our replies show up in My feedback, in the same place, and you can write back there. A conversation closes after five days without a message from you, and stays readable for 90 days after you sent the suggestion."],
				also: "idea request feedback",
			},
		],
	},
	{
		id: "site",
		title: "This website and your account",
		questions: [
			{
				id: "site-account",
				q: "When do I need an account on this site?",
				a: "Only to publish, like, rate or comment. Browsing, downloading and installing work without one.",
				more: ["You sign in with GitHub or Discord. We don't ask for your email address and never see your password."],
				also: "sign in login register",
			},
			{
				id: "delete-account",
				q: "How do I delete my account and my data?",
				a: "Use Delete my account at the bottom of [your account page](/account). It takes effect right away.",
				more: [
					"This deletes everything you published, your likes, your ratings and your comments. People who already installed something of yours keep their copy, and the moderation log keeps your username.",
					"You can download a copy of your data first, on the same page. The [privacy policy](/privacy) has the details.",
				],
				also: "gdpr remove erase export",
			},
			{
				id: "report",
				q: "How do I report something in the store?",
				a: "Write to us with the link and the reason. The [terms of use](/terms#report) give the address and what to include.",
				also: "copyright dmca abuse illegal malware comment",
			},
		],
	},
];

type Cell = boolean | string;
const COMPARE: { feature: string; cells: [Cell, Cell, Cell] }[] = [
	{ feature: "Package", cells: ["64-bit installer", ".deb, .rpm and AppImage", ".dmg, Apple silicon or Intel"] },
	{ feature: "Tested", cells: ["Every day", "On KDE Plasma", "On a few Macs"] },
	{ feature: "Pages, editor, profiles and automations", cells: [true, true, true] },
	{ feature: "Cast to a Nest Hub, or any browser as a screen", cells: [true, true, true] },
	{ feature: "AI agents, Discord and online services", cells: [true, true, true] },
	{ feature: "Profiles that follow the app in front", cells: [true, "X11, KDE, Hyprland and Sway", true] },
	{ feature: "Keyboard, mouse, apps, lock and sleep", cells: [true, true, "With Accessibility allowed"] },
	{ feature: "Volume and clipboard", cells: [true, true, true] },
	{ feature: "Now playing", cells: [true, true, "Off until you turn it on"] },
	{ feature: "Desktop notifications", cells: [true, true, "With Full Disk Access"] },
	{ feature: "Batteries", cells: ["Bluetooth, Logitech G HUB, Xbox and PS5 controllers", "Devices your system reports, SteelSeries headsets", "The Mac, Bluetooth, AirPods, game controllers"] },
	{ feature: "SteelSeries", cells: ["Sonar, through SteelSeries GG", "Arctis headsets", false] },
	{ feature: "Updates itself", cells: [true, true, true] },
];

const flat = (part: Part) => (typeof part === "string" ? plain(part) : part.map(([label, text]) => `${label}: ${plain(text)}`).join("\n"));
const fold = (text: string) =>
	text
		.toLowerCase()
		.normalize("NFD")
		.replace(/[\u0300-\u036f]/g, "");

const INDEX = GROUPS.map((group) => ({
	...group,
	questions: group.questions.map((item) => {
		const front = fold(`${item.q} ${plain(item.a)} ${item.also ?? ""}`);
		return { ...item, front, all: `${front} ${fold((item.more ?? []).map(flat).join(" "))}` };
	}),
}));

export const loader = () => ({ origin: env.publicUrl });

export const links: Route.LinksFunction = () => [{ rel: "stylesheet", href: faqCss }];

export function meta({ loaderData: data }: Route.MetaArgs) {
	const origin = data?.origin ?? "";
	return seo({
		title: "DashHub FAQ: Phones, Tablets, Nest Hub and Setup",
		description: "Which phones, tablets, screens and apps work with DashHub, how to set it up, what leaves your PC, antivirus warnings, backups and fixes.",
		origin,
		path: "/docs/faq",
		jsonLd: [
			faqPage(GROUPS.flatMap((g) => g.questions).map((item) => ({ q: item.q, a: [item.a, ...(item.more ?? [])].map(flat).join("\n\n") }))),
			crumbs(origin, [
				["DashHub", "/"],
				["Docs", "/docs"],
				["FAQ", "/docs/faq"],
			]),
		],
	});
}

function openAnswer(hash: string) {
	const target = hash.length > 1 && document.getElementById(decodeURIComponent(hash.slice(1)));
	if (target instanceof HTMLDetailsElement) target.open = true;
}

function Mark({ cell }: { cell: Cell }) {
	if (cell === true) return <Icon name="check" size={20} label="Yes" />;
	if (cell === false) return <span className="no">No</span>;
	return <>{cell}</>;
}

function Row({ item, open, hidden }: { item: Question; open?: boolean; hidden: boolean }) {
	if (!item.more)
		return (
			<div id={item.id} className="faq-item" hidden={hidden}>
				<div className="faq-line">
					<strong>{item.q}</strong>
					<p>
						<Rich text={item.a} />
					</p>
				</div>
			</div>
		);
	return (
		<details id={item.id} className="faq-item" open={open} hidden={hidden}>
			<summary className="faq-line">
				<strong>{item.q}</strong>
				<span>{plain(item.a)}</span>
				<Icon name="chevron" size={20} />
			</summary>
			<div className="faq-answer">
				{item.more.map((part, i) =>
					typeof part === "string" ? (
						<p key={i}>
							<Rich text={part} />
						</p>
					) : (
						<dl key={i}>
							{part.map(([label, text]) => (
								<div key={label}>
									<dt>{label}</dt>
									<dd>
										<Rich text={text} />
									</dd>
								</div>
							))}
						</dl>
					)
				)}
			</div>
		</details>
	);
}

function Compare() {
	return (
		<div id="compare" className="compare">
			<h3>What each version can do</h3>
			<div className="compare-scroll" role="region" aria-labelledby="compare-caption" tabIndex={0}>
				<table>
					<caption id="compare-caption" className="sr">
						DashHub on Windows, Linux and macOS, feature by feature
					</caption>
					<thead>
						<tr>
							<td />
							<th scope="col">
								<Icon name="windows" size={18} />
								Windows
							</th>
							<th scope="col">
								<Icon name="linux" size={18} />
								Linux
							</th>
							<th scope="col">
								<Icon name="apple" size={18} />
								macOS
							</th>
						</tr>
					</thead>
					<tbody>
						{COMPARE.map((row) => (
							<tr key={row.feature}>
								<th scope="row">{row.feature}</th>
								{row.cells.map((cell, i) => (
									<td key={i} className={typeof cell === "string" ? "text" : undefined}>
										<Mark cell={cell} />
									</td>
								))}
							</tr>
						))}
					</tbody>
				</table>
			</div>
		</div>
	);
}

export default function Faq() {
	const [query, setQuery] = useState("");
	const search = useRef<HTMLInputElement>(null);
	const words = fold(query).split(/\s+/).filter(Boolean);
	const searching = words.length > 0;
	const groups = INDEX.map((g) => ({ ...g, matches: g.questions.filter((item) => words.every((w) => item.all.includes(w))) }));
	const found = groups.reduce((n, g) => n + g.matches.length, 0);

	useEffect(() => {
		const sync = () => openAnswer(location.hash);
		sync();
		addEventListener("hashchange", sync);
		return () => removeEventListener("hashchange", sync);
	}, []);

	const jump = (e: React.MouseEvent) => {
		const link = (e.target as HTMLElement).closest<HTMLAnchorElement>('a[href^="#"]');
		if (!link) return;
		setQuery("");
		openAnswer(link.hash);
	};
	const clear = () => {
		setQuery("");
		search.current?.focus();
	};

	return (
		<main id="main" className="page faq-page" onClick={jump}>
			<header className="faq-head">
				<div>
					<p className="crumbs">
						<Link to="/docs">Docs</Link> / FAQ
					</p>
					<h1>Questions and answers</h1>
				</div>
				<div className="faq-find">
					<search className="search">
						<Icon name="search" size={22} />
						<label className="sr" htmlFor="faq-q">
							Search the questions
						</label>
						<input
							ref={search}
							id="faq-q"
							type="search"
							placeholder="iPad, antivirus, backup…"
							autoComplete="off"
							value={query}
							onChange={(e) => setQuery(e.target.value)}
						/>
					</search>
					<ul className="chips" aria-label="Common questions">
						{COMMON.map(([id, label]) => (
							<li key={id}>
								<a className="chip" href={`#${id}`}>
									{label}
								</a>
							</li>
						))}
					</ul>
				</div>
			</header>

			<div className="faq-layout">
				<nav className={searching ? "faq-toc searching" : "faq-toc"} aria-label="Topics">
					<ul>
						{GROUPS.map((g) => (
							<li key={g.id}>
								<a href={`#${g.id}`}>{g.title}</a>
							</li>
						))}
						<li>
							<a href="#compare">Windows, Linux and macOS compared</a>
						</li>
					</ul>
				</nav>

				<div className="faq-body">
					<p className={searching && found ? "faq-count" : "sr"} role="status">
						{searching && (found ? `${found} ${found === 1 ? "answer" : "answers"}` : "No answers")}
					</p>
					{groups.map((g) => (
						<section key={g.id} id={g.id} hidden={!g.matches.length} className="faq-group" aria-labelledby={`${g.id}-title`}>
							<h2 id={`${g.id}-title`}>{g.title}</h2>
							{g.questions.map((item) => (
								<Row key={item.id} item={item} hidden={!g.matches.includes(item)} open={searching && !words.every((w) => item.front.includes(w)) ? true : undefined} />
							))}
							{g.id === "versions" && !searching && <Compare />}
						</section>
					))}

					{searching && !found && (
						<div className="faq-none">
							<h2>Nothing here about “{query.trim()}”</h2>
							<p>Try one word, such as the name of your device or app.</p>
							<button type="button" className="btn" onClick={clear}>
								Clear the search
							</button>
						</div>
					)}

					<aside className="faq-more">
						<div>
							<h2>Didn't find it?</h2>
							<p>Ask on Discord, or open an issue on GitHub. Say which system and which screen you use.</p>
						</div>
						<div className="actions">
							<a className="btn primary" href={DISCORD}>
								<Icon name="discord" size={18} />
								Ask on Discord
							</a>
							<a className="btn" href={`${REPO}/issues`}>
								<Icon name="github" size={18} />
								Open an issue
							</a>
						</div>
					</aside>
				</div>
			</div>
		</main>
	);
}
