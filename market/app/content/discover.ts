export const PHONE_GUIDE = {
	path: "/guides/old-phone-tablet-stream-deck",
	title: "Use an old phone or tablet as a Stream Deck for your PC",
	seoTitle: "Use an Old Phone or Tablet as a Stream Deck | DashHub",
	description: "Turn an old Android phone or tablet into a free, open source control deck for your PC, with shortcut keys, sliders and live widgets. No account needed.",
	linkText: "Old phone or tablet as a Stream Deck",
} as const;

export const PHONE_STEPS = [
	{ name: "Install DashHub on your PC", text: "It runs in the tray and needs no account. The [download page](/download) has builds for Windows, Linux and macOS." },
	{
		name: "Get the Android Companion on the phone or tablet",
		text: "Download the APK from the [download page](/download#android-companion). On an iPhone, an iPad or an older device, open the address DashHub shows in the browser instead.",
	},
	{
		name: "Pair it over Wi-Fi",
		text: "In DashHub, open Settings, then Companion Apps, choose Pair an Android device and scan the code with the app. With a browser, allow the device in Settings, Devices instead.",
	},
	{ name: "Build your first page", text: "Add a music player, an OBS scene key or a Discord widget in the editor. The screen updates while you edit." },
];

export const PHONE_QUESTIONS = [
	{ q: "Is it free?", a: "Yes. DashHub and its Android Companion app are free and open source, with no paid tier and no account." },
	{
		q: "Which phones and tablets work?",
		a: "The Companion app needs Android 5 or later. Android 2.3 to 4.4 uses [a small separate app](/docs/android#android-23-to-44). Anything else with a recent web browser on your network works too: an iPhone, an iPad or an Amazon Echo Show. The deck is designed for a 1024 × 600 screen, and landscape works best.",
	},
	{
		q: "Can it stay on all day?",
		a: "Yes, with the Companion app. Choose Dedicated screen and it stays on while plugged in, then dims to black when nobody touches it. You set its brightness and standby from your PC.",
	},
	{ q: "Does it work on an iPhone or iPad?", a: "Yes, in Safari. There is no iOS app, so you open the address DashHub shows and allow the device once. [See the browser guide](/docs/browser)." },
	{ q: "Does my PC need to be on?", a: "Yes. DashHub runs on your PC and handles every action, so the screen only works while the PC is awake." },
	{ q: "Do I need a Stream Deck?", a: "No. DashHub gives you keys, sliders and live widgets on a screen you already own, and if you have a Stream Deck, it can drive that too. [See how it compares with Stream Deck](/compare/stream-deck)." },
] as const;

export const NEST_GUIDE = {
	path: "/guides/google-nest-hub-dashboard",
	title: "Turn a Google Nest Hub into a PC control panel",
	description: "Give your Google Nest Hub a new job. Cast a dashboard for OBS, Discord and music from your PC, without a jailbreak, custom firmware or developer mode.",
	linkText: "Google Nest Hub dashboard guide",
} as const;

export const NEST_STEPS = [
	{ name: "Install DashHub on your computer", text: "The [download page](/download) lists the available builds for Windows, Linux and macOS." },
	{ name: "Connect the PC and Nest Hub to the same local network", text: "In DashHub setup, pick your Nest Hub from the Cast devices and send the dashboard to it." },
	{ name: "Build the first page in the editor", text: "Try a music player, an OBS scene button or a Discord widget. The panel updates as you edit." },
];

export const NEST_QUESTIONS = [
	{ q: "Do I need to jailbreak my Nest Hub or install a custom OS?", a: "No. DashHub uses Google Cast. There’s nothing to install on the Nest Hub, and you don’t need custom firmware or developer mode." },
	{
		q: "What if I don’t own a Nest Hub?",
		a: "Use an old phone or tablet instead. On Android, the free [Companion app](/docs/android) pairs over Wi-Fi. Any other device can open the address DashHub shows in its browser once you allow it. [See the phone and tablet guide](/guides/old-phone-tablet-stream-deck).",
	},
	{ q: "Will the dashboard control my PC while it’s asleep?", a: "No. DashHub needs your PC awake and running to handle actions and update live widgets." },
	{
		q: "Is this the same as casting Home Assistant?",
		a: "[Home Assistant Cast](https://www.home-assistant.io/integrations/cast/) is a good fit when you mainly want a Home Assistant dashboard. DashHub is built around the PC: you can put desktop shortcuts and stream controls beside your Home Assistant controls.",
	},
] as const;

export const CHECKED = "December 2026";

export type Cell = { mark: "yes" | "part" | "none"; text: string };

const yes = (text: string): Cell => ({ mark: "yes", text });
const part = (text: string): Cell => ({ mark: "part", text });
const no: Cell = { mark: "none", text: "No" };

export const VERSUS: { topic: string; dashhub: Cell; deck: Cell; macro: Cell; phonebox: Cell }[] = [
	{ topic: "Price", dashhub: yes("Free, everything included"), deck: part("Keys from $59.99, phone app free up to 6 keys"), macro: part("Free, phone app $8.99"), phonebox: yes("Free") },
	{ topic: "Android phones and tablets", dashhub: yes("Free app"), deck: part("6 free keys"), macro: part("Paid app, or a browser"), phonebox: yes("Free app") },
	{ topic: "iPad, iPhone and any browser", dashhub: yes("Free"), deck: part("iOS app, 6 free keys"), macro: yes("Free"), phonebox: yes("Free") },
	{ topic: "Google Nest Hub", dashhub: yes("Cast from your PC"), deck: no, macro: no, phonebox: no },
	{ topic: "Drives a Stream Deck", dashhub: yes("Included"), deck: yes("Yes"), macro: part("With a plugin"), phonebox: no },
	{ topic: "Health, kills and money from your match", dashhub: yes("CS2, Dota 2, League of Legends"), deck: part("With plugins, some paid"), macro: no, phonebox: no },
	{ topic: "Answers Claude Code and Codex", dashhub: yes("Allow or deny with a tap"), deck: part("With a third-party plugin"), macro: no, phonebox: yes("Yes") },
	{ topic: "Lyrics in time with the music", dashhub: yes("Word by word"), deck: no, macro: part("With a plugin"), phonebox: yes("Line by line") },
	{ topic: "Extension store", dashhub: yes("Everything is free"), deck: part("Free and paid"), macro: yes("Yes"), phonebox: no },
	{ topic: "Windows, Linux and macOS", dashhub: yes("All three"), deck: part("No Linux version"), macro: yes("All three"), phonebox: yes("All three") },
	{ topic: "Open source", dashhub: yes("PC and phone apps"), deck: part("Plugin SDK only"), macro: part("Not the phone apps"), phonebox: yes("Yes") },
];

export const RIVALS = [
	{ name: "Elgato Stream Deck", url: "https://www.elgato.com/us/en/s/stream-deck-app", os: "Windows, macOS" },
	{ name: "Macro Deck", url: "https://macro-deck.app/", os: "Windows, macOS, Linux" },
	{ name: "PhoneBox", url: "https://github.com/ersinkoc/phonebox", os: "Windows, macOS, Linux" },
] as const;

export type Shot = { src: string; small: string; alt: string; width?: number; height?: number; credit?: string };

export type Comparison = {
	slug: string;
	path: string;
	name: string;
	title: string;
	description: string;
	intro: string;
	image: Shot;
	reasons: { title: string; text: string }[];
	rows: { topic: string; dashhub: string; other: Cell }[];
	looks?: { title: string; text: string; dashhub: Shot; other: Shot; credit: string };
	scenes: { title: string; text: string; image: Shot }[];
	moveOver: { from: string; to: string }[];
	faq: { q: string; a: string }[];
	sources: { href: string; label: string }[];
};

const FAMILY: Shot = {
	src: "/home/family-1600.webp", small: "/home/family-800.webp",
	alt: "The same DashHub deck on a tablet, a phone and a Nest Hub, with its editor open on a laptop",
	width: 1600,
	height: 900,
	credit: "Music on screen: Josh Woodward, CC BY 4.0.",
};
const DESK: Shot = {
	src: "/shots/every-screen.webp", small: "/shots/every-screen-800.webp",
	alt: "A game on the monitor, with DashHub on a Nest Hub, a phone and a tablet around the keyboard",
	width: 1600,
	height: 900,
	credit: "Music on screen: Josh Woodward, CC BY 4.0. Game: Chickenhare and the Treasure of Spiking Beard, CC0.",
};
const GAMES: Shot = { src: "/shots/games.webp", small: "/shots/games-800.webp", alt: "A DashHub page for gaming: a library with Counter-Strike 2, Elden Ring, Cyberpunk 2077 and seven more games, health, armor and money from a Counter-Strike 2 match, a Discord voice channel, volume sliders and the song playing", credit: "Game covers belong to their publishers, who aren’t affiliated with DashHub." };
const HOMELAB: Shot = { src: "/shots/homelab.webp", small: "/shots/homelab-800.webp", alt: "A DashHub page for a home lab: Docker containers, Proxmox VE machines, Uptime Kuma monitors, Pi-hole blocking, network pings and a key that wakes the NAS" };
const DEVELOPER: Shot = { src: "/shots/developer.webp", small: "/shots/developer-800.webp", alt: "A DashHub page for developers: GitHub pull requests with their CI, agent sessions with a permission request to allow or deny, a focus timer and keys for the editor and terminal" };
const SECOND: Shot = { src: "/shots/second-screen.webp", small: "/shots/second-screen-800.webp", alt: "A DashHub page for the desk: clock, weather, agenda, the song playing with its lyrics, notifications, lights and app keys" };
const WORK: Shot = { src: "/shots/work.webp", small: "/shots/work-800.webp", alt: "A DashHub page for work: Microsoft Teams call keys, the current meeting and agenda, Trello cards, reminders and Slack mentions" };

export const COMPARISONS: Comparison[] = [
	{
		slug: "stream-deck",
		path: "/compare/stream-deck",
		name: "Stream Deck",
		title: "A free Stream Deck alternative for the screen you own",
		description: "DashHub vs Stream Deck: as many keys as you want on an old phone, tablet or Nest Hub, with live widgets, for free. It runs on a Stream Deck you own too.",
		intro: "Before you spend $59.99 or more on keys, try the phone in your drawer. DashHub turns it into a deck with as many keys as you want, sliders and live widgets. It’s free.",
		image: FAMILY,
		reasons: [
			{ title: "Nothing to buy", text: "An old Android phone, a tablet, an iPad or a Nest Hub becomes the deck. No key limit, no subscription, no account." },
			{ title: "A whole screen to use", text: "A pull request, a chat or the lyrics of a song don’t fit on one small key. On DashHub each gets the room it needs, beside your keys." },
			{ title: "Keep the keys you have", text: "Already own a Stream Deck? Plug it in. DashHub runs its keys, and your phone becomes the second half of the same deck." },
		],
		rows: [
			{ topic: "Price", dashhub: "Free, everything included", other: part("From $59.99 for the 6-key Mini") },
			{ topic: "Keys on a phone", dashhub: "As many as you want", other: part("6 free, up to 64 with a paid plan") },
			{ topic: "Old Android phones", dashhub: "Android 5 and later, 2.3 to 4.4 with a separate app", other: part("Android 9 and later") },
			{ topic: "iPad, laptop, any browser", dashhub: "Yes", other: part("iPhone and iPad app only") },
			{ topic: "Google Nest Hub", dashhub: "Yes, cast from your PC", other: no },
			{ topic: "Stream Deck keys, dials and touch strip", dashhub: "Yes, over USB", other: yes("Yes") },
			{ topic: "Widgets of any size", dashhub: "Chat, lyrics, calendar, cameras, graphs", other: part("One picture per key") },
			{ topic: "Answers Claude Code and Codex", dashhub: "Included", other: part("With a third-party plugin") },
			{ topic: "Linux", dashhub: "Yes", other: no },
			{ topic: "Account", dashhub: "None", other: part("Needed for the Marketplace") },
			{ topic: "Open source", dashhub: "Yes, MIT", other: part("Plugin SDK only") },
		],
		scenes: [
			{
				title: "For developers",
				text: "Your pull requests and their CI stay in view while you code. When Claude Code or Codex asks for permission, you read the command and tap Allow or Deny without leaving your editor. A failed build restarts from a key.",
				image: DEVELOPER,
			},
			{
				title: "For streamers",
				text: "Scenes, audio levels, Twitch chat and alerts share one page. You see dropped frames before your viewers tell you about them. It works with OBS and Streamlabs, and shows your viewers on Twitch, Kick and YouTube.",
				image: { src: "/shots/obs.jpg", small: "/shots/obs-800.webp", alt: "A DashHub page with the live program, scenes, audio levels and stream health" },
			},
			{
				title: "For calls",
				text: "Mute, camera, raised hand and leave for Teams, Zoom and Google Meet, with your next meeting beside them.",
				image: WORK,
			},
		],
		moveOver: [
			{ from: "A key", to: "A button with a label, an icon and its actions." },
			{ from: "Multi Action", to: "A button that runs several actions in order, with conditions and loops if you need them." },
			{ from: "Key Logic", to: "Separate actions for a tap, a double tap and a long press." },
			{ from: "Profiles and folders", to: "Pages and profiles. They can switch by themselves with the app in front." },
		],
		faq: [
			{ q: "Is there a free alternative to Stream Deck?", a: "Yes. DashHub is free and open source, and it runs on a phone, tablet or Nest Hub you already own. There’s no key limit, no paid plan and no account." },
			{ q: "Can I use my phone as a Stream Deck?", a: "Yes. Install the free DashHub Companion app on Android 5 or later, scan the code on your PC and the phone becomes a full-screen deck. Android 2.3 to 4.4 uses a small separate app. On an iPhone or iPad, open DashHub in the browser." },
			{ q: "Can DashHub control my Stream Deck?", a: "Yes. Turn on the Stream Deck extension and plug it in. DashHub draws your pages on its keys, and runs the dials and touch strip of a Stream Deck +. Most widgets have a version drawn for keys. Only one program can use the keys at a time, so DashHub offers to close the Elgato app first. The Stream Deck Studio and the Pedal aren’t supported yet." },
			{ q: "Does DashHub work on Linux?", a: "Yes. DashHub runs on Windows, Linux and macOS. Elgato’s Stream Deck software is for Windows and macOS." },
			{ q: "What do real keys do better?", a: "You can find them without looking. If that matters to you, use a Stream Deck with DashHub and keep a phone beside it for everything that needs a screen." },
		],
		sources: [
			{ href: "https://www.elgato.com/us/en/p/stream-deck-mini", label: "Elgato Stream Deck Mini" },
			{ href: "https://www.elgato.com/us/en/s/stream-deck-mobile", label: "Elgato Stream Deck Mobile" },
			{ href: "https://help.elgato.com/hc/en-us/articles/19662381509261-Stream-Deck-Mobile-Pro", label: "Elgato Stream Deck Mobile Pro" },
			{ href: "https://www.elgato.com/us/en/s/stream-deck-app", label: "Elgato Stream Deck software" },
			{ href: "https://marketplace.elgato.com/", label: "Elgato Marketplace" },
			{ href: "https://github.com/paultyng/agentsd", label: "agentsd, a third-party Claude Code plugin for Stream Deck" },
		],
	},
	{
		slug: "macro-deck",
		path: "/compare/macro-deck",
		name: "Macro Deck",
		title: "A Macro Deck alternative with a free phone app",
		description: "DashHub vs Macro Deck: a free Android app, a Nest Hub over Cast, 13 game launchers, live match stats and home lab widgets, all included and open source.",
		intro: "Macro Deck puts buttons on your phone. DashHub puts your games, your music, your servers and your home beside the buttons, and its phone app is free.",
		image: DESK,
		reasons: [
			{ title: "The phone app is free", text: "Macro Deck’s app costs $8.99 after a 7-day trial. DashHub Companion costs nothing, runs on Android 5 and later, and its code is open." },
			{ title: "Made for the evening too", text: "Start a game from any of 13 launchers, watch your health and kills on the side, and turn Discord down without leaving the match." },
			{ title: "Your servers on one page", text: "Docker, Proxmox, Uptime Kuma, Pi-hole and Tailscale come with DashHub. You turn them on, with no plugin to look for." },
		],
		rows: [
			{ topic: "Android app", dashhub: "Free", other: part("$8.99 after a 7-day trial") },
			{ topic: "Any browser", dashhub: "Yes", other: yes("Yes") },
			{ topic: "Google Nest Hub", dashhub: "Yes, cast from your PC", other: no },
			{ topic: "Stream Deck keys", dashhub: "Included", other: part("With a plugin") },
			{ topic: "Game library", dashhub: "Steam, Epic, GOG, Xbox and 9 more", other: part("Steam") },
			{ topic: "Live match stats", dashhub: "CS2, Dota 2, League of Legends", other: no },
			{ topic: "Home lab", dashhub: "Docker, Proxmox, Uptime Kuma, Pi-hole, Tailscale", other: part("AdGuard Home, ping and Wake on LAN") },
			{ topic: "Lyrics in time with the music", dashhub: "Included, word by word", other: part("With a plugin") },
			{ topic: "GitHub, Slack and Trello", dashhub: "Included", other: no },
			{ topic: "Answers Claude Code and Codex", dashhub: "Yes, allow or deny with a tap", other: no },
			{ topic: "Runs on a Raspberry Pi", dashhub: "Yes, with Docker", other: no },
			{ topic: "Conditions, loops and variables", dashhub: "Yes", other: yes("Yes") },
			{ topic: "Open source", dashhub: "PC and phone apps", other: part("Not the phone apps") },
		],
		scenes: [
			{
				title: "While you play",
				text: "Pick a game from the couch or the desk and DashHub starts it, whichever launcher it’s in. During the match, the phone shows who’s talking on Discord, your volumes, and your health, kills and money in Counter-Strike 2, Dota 2 or League of Legends.",
				image: GAMES,
			},
			{
				title: "For your home lab",
				text: "See which container stopped and restart it with a tap. Check your virtual machines, your monitors and what Pi-hole blocks, then wake the NAS over the network. DashHub can also run on the Pi or the NAS itself, so the screen stays on when your PC is off.",
				image: HOMELAB,
			},
			{
				title: "As a second screen",
				text: "Music with its lyrics, the weather, your notifications and the lights of the room. The monitor stays free for what you’re doing.",
				image: SECOND,
			},
		],
		moveOver: [
			{ from: "An action button", to: "A button with one or several actions." },
			{ from: "Folders and profiles", to: "Pages and profiles. They can switch by themselves with the app in front." },
			{ from: "Variables, conditions and loops", to: "The same, in the button editor and in automations." },
			{ from: "Plugins", to: "Extensions. Most of what you need is included, and the store has the rest." },
		],
		faq: [
			{ q: "Is DashHub a good alternative to Macro Deck?", a: "Yes. You keep buttons, sliders, widgets, variables, conditions and loops. You add a free Android app, Nest Hub support, a library for 13 game launchers, live match stats and home lab widgets." },
			{ q: "Is the DashHub Android app really free?", a: "Yes. There’s no trial and no licence to buy. It needs Android 5 or later and pairs with a QR code." },
			{ q: "Can I use DashHub on a Nest Hub?", a: "Yes. DashHub casts your deck from the PC to the Nest Hub. You install nothing on it, and its touch screen works your PC. Macro Deck has no Google Cast support." },
			{ q: "Can DashHub run on a Raspberry Pi?", a: "Yes. DashHub Server runs in Docker on a Raspberry Pi 4 or 5, a NAS or a Linux server. Your screens, schedules and automations stay on while the PC is off." },
			{ q: "Does it work on an iPhone or iPad?", a: "Yes, in Safari, for free. Open the address DashHub shows, allow the device once, and add it to the home screen." },
		],
		sources: [
			{ href: "https://macro-deck.app/integrations", label: "Macro Deck integrations" },
			{ href: "https://macro-deck.app/store", label: "Macro Deck Store" },
			{ href: "https://macro-deck.app/compare", label: "Macro Deck prices and platforms" },
			{ href: "https://docs.macro-deck.app/guide/companion-app/", label: "Macro Deck Companion documentation" },
			{ href: "https://docs.macro-deck.app/guide/compatibility/", label: "Macro Deck compatibility" },
		],
	},
	{
		slug: "phonebox",
		path: "/compare/phonebox",
		name: "PhoneBox",
		title: "A PhoneBox alternative with a cleaner look and more screens",
		description: "DashHub vs PhoneBox: cleaner pages, a Nest Hub and a Stream Deck as well as your phone, a store in one click, live match stats and lights. Free and open source.",
		intro: "Both turn an old phone into a panel for your PC, for free. DashHub looks better on your desk, works on more screens, and has a store to add to it.",
		image: FAMILY,
		reasons: [
			{ title: "Pages you want to look at", text: "One icon set, one palette and text that fits its tile. Pick your colour and the whole deck follows, or let it take the colours of the song that’s playing." },
			{ title: "More than a phone", text: "The same deck runs on your phone, a tablet, a browser, a Nest Hub and the keys of a Stream Deck, all at the same time." },
			{ title: "A store, not a folder", text: "Open the store, press install. Extensions, themes, layouts and widgets made by other people, all free." },
		],
		looks: {
			title: "See the difference",
			text: "The same idea in both: the time, the weather, the music and your shortcuts.",
			dashhub: SECOND,
			other: { src: "/shots/phonebox-dashboard.webp", small: "/shots/phonebox-dashboard-800.webp", alt: "PhoneBox’s dashboard page: a clock, a player, four gauges and twelve shortcut keys with emoji icons", width: 1560, height: 720 },
			credit: "PhoneBox picture: the Dashboard page in its own guide, MIT licence.",
		},
		rows: [
			{ topic: "Price", dashhub: "Free", other: yes("Free") },
			{ topic: "Android app, over Wi-Fi or USB", dashhub: "Yes", other: yes("Yes") },
			{ topic: "iPhone, iPad and browsers", dashhub: "Yes", other: yes("Yes") },
			{ topic: "Google Nest Hub", dashhub: "Yes, cast from your PC", other: no },
			{ topic: "Stream Deck keys", dashhub: "Yes, over USB", other: no },
			{ topic: "Store with one-click install", dashhub: "Extensions, themes, layouts, widgets", other: no },
			{ topic: "Live match stats", dashhub: "CS2, Dota 2, League of Legends", other: no },
			{ topic: "Twitch, Kick and YouTube Live", dashhub: "Viewers on all three, Twitch chat and alerts", other: no },
			{ topic: "Hue, Govee, WiZ, LIFX, Nanoleaf lights", dashhub: "Directly on your network", other: part("Through Home Assistant") },
			{ topic: "Proxmox and Tailscale devices", dashhub: "Included", other: no },
			{ topic: "Lyrics in time with the music", dashhub: "Word by word", other: part("Line by line") },
			{ topic: "Answers Claude Code and Codex", dashhub: "Yes", other: yes("Yes") },
		],
		scenes: [
			{
				title: "While you play",
				text: "Your game library, your Discord friends and your volumes on the phone, and your health, kills and money live from Counter-Strike 2, Dota 2 or League of Legends.",
				image: GAMES,
			},
			{
				title: "At home",
				text: "Turn on the lamp, warm up the living room, see who’s at the door. DashHub talks to Philips Hue, Govee, WiZ, LIFX, Nanoleaf, Sonos, Google Home and Home Assistant. Over MQTT, your PC shows up in Home Assistant too, with its sensors and buttons.",
				image: { src: "/shots/homeassistant.jpg", small: "/shots/homeassistant-800.webp", alt: "A DashHub page for the home, with the porch camera, lights, thermostats, a shopping list and music" },
			},
			{
				title: "For your home lab",
				text: "Containers, virtual machines, monitors, blocked queries and the devices of your tailnet on one page, with keys to restart or wake them.",
				image: HOMELAB,
			},
		],
		moveOver: [
			{ from: "Shortcuts and macros", to: "Buttons with one or several actions, conditions and loops." },
			{ from: "Pages and templates", to: "Pages on a free grid, and layouts from the store." },
			{ from: "Rules", to: "Automations that run when something changes, or on a schedule." },
			{ from: "Custom HTML", to: "The Custom HTML widget. It reads DashHub values and runs actions." },
		],
		faq: [
			{ q: "What is the best PhoneBox alternative?", a: "DashHub does the same job on an old phone, over Wi-Fi or USB, and it’s free too. It adds the Nest Hub, the Stream Deck, a one-click store, live match stats, stream alerts and direct control of your lights." },
			{ q: "Does DashHub work over USB like PhoneBox?", a: "Yes. Wi-Fi is the quick way: scan a code and you’re done. If you prefer a cable, turn on USB in the Companion Apps settings." },
			{ q: "Can I answer Claude Code from my phone?", a: "Yes. When Claude Code, Codex, GitHub Copilot CLI, OpenCode or another supported agent asks for permission, the request appears on the deck and you tap Allow or Deny." },
			{ q: "Can I keep PhoneBox while I try DashHub?", a: "Yes. They’re separate programs, so you can install DashHub, build a page and decide." },
		],
		sources: [
			{ href: "https://github.com/ersinkoc/phonebox", label: "PhoneBox README" },
			{ href: "https://github.com/ersinkoc/phonebox/blob/main/docs/GUIDE.md", label: "PhoneBox guide" },
			{ href: "https://github.com/ersinkoc/phonebox/blob/main/docs/CONTROL-DECK.md", label: "PhoneBox Control Deck documentation" },
			{ href: "https://github.com/ersinkoc/phonebox/blob/main/docs/COMMUNITY-ADDONS.md", label: "PhoneBox community add-ons" },
		],
	},
];

export function findComparison(slug: string | undefined) {
	return COMPARISONS.find((comparison) => comparison.slug === slug);
}

export const DISCOVERY_PATHS = [PHONE_GUIDE.path, NEST_GUIDE.path, ...COMPARISONS.map(({ path }) => path)];
