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
		a: "The Companion app needs Android 5 or later. Anything else with a web browser on your network works too: an iPhone, an iPad, an older Android device or an Amazon Echo Show. The deck is designed for a 1024 × 600 screen, and landscape works best.",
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

export const COMPARISONS = [
	{
		slug: "stream-deck",
		path: "/compare/stream-deck",
		name: "Stream Deck",
		title: "A free Stream Deck alternative for the screen you own",
		description: "Compare DashHub with Elgato Stream Deck and Stream Deck Mobile. Use a phone, a tablet or a Nest Hub as a free PC control deck, or run your Stream Deck with DashHub.",
		intro: "If you want a control deck beside your keyboard, start with the screen that’s already there. DashHub puts OBS scene buttons, audio sliders and live status on a tablet, phone or Google Nest Hub.",
		answer: "DashHub is free and open source, and it runs on a screen you already own: an Android phone or tablet with the DashHub Companion app, a browser on a tablet, phone or second computer, or a Google Nest Hub over Cast. You can build a deck with keys, sliders and live status without buying hardware. If you already own a Stream Deck, DashHub can drive it over USB in place of the Elgato app, with the same actions as your screens and most widgets spread across its keys (web pages and camera pictures only show their name there).",
		fits: {
			dashhub: "You have a spare screen, you want live widgets beside your keys, you run Linux, or you own a Stream Deck and want DashHub on its keys.",
			other: "You want the Elgato app with its plugins and marketplace, or Stream Deck Mobile on an iPhone.",
		},
		image: { src: "/shots/obs.jpg", alt: "An OBS dashboard in DashHub with scenes, audio levels and stream stats", caption: "An OBS layout in DashHub." },
		scenes: [
			{
				title: "At a streaming desk",
				text: "Put your OBS scenes and mic control on one page. Leave room for dropped frames and an audio meter so you can check the stream without switching windows.",
				image: { src: "/shots/obs.jpg", alt: "An OBS dashboard in DashHub with scenes, audio levels and stream stats", caption: "An OBS layout in DashHub." },
			},
			{
				title: "Mixing audio while you play",
				text: "Put your SteelSeries Sonar channels on tall sliders, with mute keys beside them. Pull Game down in the middle of a match without leaving it.",
				image: { src: "/shots/sonar.jpg", alt: "A DashHub audio page with five tall sliders for Master, Game, Chat, Media and Mic, and mute and volume keys beside them", caption: "Audio sliders and mute keys on a DashHub page." },
			},
		],
		rows: [
			{
				topic: "What you pay to start",
				dashhub: "Nothing. DashHub is free and open source under the MIT licence, with no paid edition, no subscription and no account.",
				other: "The Stream Deck software is free, and the hardware starts around $100 (the Neo was listed at $99.99 on elgato.com in December 2026). Stream Deck Mobile includes 6 free keys and unlocks up to 64 with an upgrade.",
			},
			{
				topic: "Which screen it runs on",
				dashhub: "The DashHub Companion app on an Android phone or tablet, any browser on your network (a tablet, an iPad, a spare phone, a second computer or a second monitor), a Google Nest Hub or another Cast display, or the keys, dials and touch strip of an Elgato Stream Deck over USB.",
				other: "Elgato’s own keys, or the Stream Deck Mobile app on iOS 15 and Android 9 or newer, connected over Wi-Fi. Google Cast and browser access aren’t listed on Elgato’s pages.",
			},
			{
				topic: "Which systems it runs on",
				dashhub: "Windows, Linux and macOS on Apple silicon.",
				other: "Elgato lists Windows and macOS. Linux isn’t listed on the Stream Deck pages we checked.",
			},
			{
				topic: "How you lay it out",
				dashhub: "Pages with a free grid. Widgets come in half-button steps, so a music player or a voice channel gets room beside your keys.",
				other: "A fixed grid of keys on the hardware. Stream Deck Mobile Pro offers vertical, horizontal or square layouts, from a full grid of 64 keys to one big button.",
			},
			{
				topic: "What it can show live",
				dashhub: "Now playing with synced lyrics, Discord voice, notifications, weather, system load, and Claude and Codex sessions, all as widgets that sit beside your keys.",
				other: "Keys can show live data through plugins, for example CPU, GPU and RAM usage from third-party hardware monitors.",
			},
			{
				topic: "Adding integrations",
				dashhub: "Extensions are Python plugins. Install one in a click from this site’s marketplace, free.",
				other: "The Elgato Marketplace lists plugins, profiles and icon packs, from free to paid.",
			},
		],
		moveOver: [
			{ from: "A key", to: "A button with a label and its actions." },
			{ from: "Multi Action", to: "A button with several actions chained in order." },
			{ from: "Key Logic, press and hold", to: "A tap runs one list of actions. A long press runs a second list." },
			{ from: "Profiles and pages", to: "Pages on a free grid. Profiles you export can be shared and imported." },
		],
		faq: [
			{
				q: "Is DashHub a free alternative to Stream Deck?",
				a: "DashHub is free and open source under the MIT licence, and it runs on a screen you already own. It gives you keys, sliders and live widgets on a phone, a tablet or a Nest Hub. For physical keys, it can also drive an Elgato Stream Deck you already own.",
			},
			{
				q: "Can DashHub control my Stream Deck?",
				a: "Yes. Turn on the Stream Deck extension and plug the Stream Deck in. DashHub draws your pages on its keys, with the same actions as your screens, and on a Stream Deck + it runs the dials and the touch strip too. Most widgets have a version drawn for keys. Web pages, camera pictures and a few lists only show their name. Only one program can use the device at a time, so DashHub offers to close the Elgato app first. The Stream Deck Studio and the Pedal aren’t supported yet.",
			},
			{
				q: "Do I need to buy anything to use DashHub?",
				a: "No. You need a PC running Windows, Linux or macOS on Apple silicon, and a screen on the same network: a Google Cast display, an Android device with the companion app, or anything with a browser. There is no paid tier and no account.",
			},
			{
				q: "Can DashHub control OBS?",
				a: "Yes. The OBS extension puts scenes, audio levels and stream stats on a page, beside the keys you use most.",
			},
			{
				q: "Does DashHub run on Linux?",
				a: "Yes. DashHub has builds for Windows, Linux and macOS on Apple silicon. The macOS build has fewer integrations than the other two.",
			},
		],
		sources: [
			{ href: "https://www.elgato.com/us/en/s/stream-deck-mobile", label: "Elgato Stream Deck Mobile" },
			{ href: "https://www.elgato.com/us/en/s/stream-deck-app", label: "Elgato Stream Deck software" },
			{ href: "https://www.elgato.com/us/en/p/stream-deck-neo-black", label: "Elgato Stream Deck Neo" },
			{ href: "https://marketplace.elgato.com/", label: "Elgato Marketplace" },
		],
	},
	{
		slug: "macro-deck",
		path: "/compare/macro-deck",
		name: "Macro Deck",
		title: "A Macro Deck alternative for Android, tablets and Nest Hub",
		description: "Compare DashHub and Macro Deck for a PC control deck. See how Google Cast, Sonar, AI agent approvals and Discord widgets fit your desk.",
		intro: "Looking for a Macro Deck alternative? DashHub puts its deck on an Android phone or tablet with a free companion app, in any browser on your network, or on a Google Nest Hub cast straight from the PC.",
		answer: "Both are free, open source and run on Windows, Linux and Apple silicon Macs. DashHub adds a documented route to a Google Nest Hub over Cast, SteelSeries Sonar sliders, a Discord widget with per-member volume, and permission requests from AI coding agents on the deck.",
		fits: {
			dashhub: "A Nest Hub or another Cast display is your screen, you use Sonar, or you want Claude Code and Codex requests on the deck.",
			other: "You want an iOS app or a USB connection, or you write your plugins in .NET.",
		},
		image: { src: "/shots/discord.jpg", alt: "DashHub’s Discord dashboard showing voice controls and channel activity", caption: "A Discord layout in DashHub." },
		scenes: [
			{
				title: "A dashboard you can glance at",
				text: "Keep your Discord voice channel and who’s talking in view while you work. Add the buttons you use most, then put music or stream controls on a page of their own.",
				image: { src: "/shots/discord.jpg", alt: "DashHub’s Discord dashboard showing voice controls and channel activity", caption: "A Discord layout in DashHub." },
			},
			{
				title: "Watching your coding agents",
				text: "Keep your Claude Code or Codex sessions on a page of their own. When an agent asks for permission, the request shows up on the deck and you answer with a tap: allow, deny, or allow for the rest of the session.",
				image: { src: "/shots/agents.jpg", alt: "A DashHub page listing agent sessions, with a permission request offering Allow, Deny and Allow for this session, beside usage meters and system load", caption: "Agent sessions and a permission request in DashHub." },
			},
		],
		rows: [
			{
				topic: "What it costs",
				dashhub: "Free and open source under the MIT licence. Every way of showing the deck is included, with nothing to unlock.",
				other: "Macro Deck and its web client are free and open source under Apache 2.0. The Android and iOS Companion apps are optional and need a one-time licence after a 7-day trial.",
			},
			{
				topic: "Connecting a screen",
				dashhub: "Install the free DashHub Companion app on an Android phone or tablet and pair it over Wi-Fi, open the deck in any browser on your local network, or pick a Nest Hub in setup and DashHub casts the deck from the PC.",
				other: "A web client in any modern browser on your network, or the Companion app over Wi-Fi or USB. Macro Deck’s documentation doesn’t mention Google Cast.",
			},
			{
				topic: "What it can show live",
				dashhub: "A Discord widget with the voice channel and each member’s volume, plus synced lyrics, notifications, weather, batteries and system load.",
				other: "Built-in integrations include Discord, OBS Studio, Twitch, Spotify and Home Assistant, with widgets such as a clock, weather, a music player and gauges.",
			},
			{
				topic: "Audio mixing",
				dashhub: "Sliders for SteelSeries Sonar, with a monitoring mix and a streaming mix for every channel.",
				other: "Voicemeeter is among its built-in integrations. SteelSeries Sonar isn’t listed on the pages we read.",
			},
			{
				topic: "AI coding agents",
				dashhub: "Permission requests from Claude Code, Codex, GitHub Copilot CLI, Muse Code and OpenCode appear on the deck, and you allow or deny them with a tap.",
				other: "Agent approvals aren’t among the integrations we found.",
			},
			{
				topic: "Writing your own",
				dashhub: "Extensions are Python. Put one in a public repository, push a tag and submit it once. It reaches the marketplace after review.",
				other: "Plugins use a .NET SDK, and the plugin store reviews every plugin before listing it.",
			},
			{
				topic: "Who can open the deck",
				dashhub: "By default only the PC and your chosen Cast device can connect. You can allow other devices by IP, view only or with control, and the editor answers on the PC itself.",
				other: "The documentation describes opening the host’s address in a browser on your local network. We didn’t find per-device access rules in the pages we read.",
			},
		],
		moveOver: [
			{ from: "An action button", to: "A button with one or several actions." },
			{ from: "Folders and profiles", to: "Pages on a free grid. Profiles you export can be shared and imported." },
			{ from: "Variables and conditions", to: "Variables that a button can branch on." },
			{ from: "Plugins", to: "Extensions, installed from the editor in one click." },
		],
		faq: [
			{
				q: "Is DashHub a good Macro Deck alternative for a Nest Hub?",
				a: "If the Nest Hub is your screen, yes. DashHub casts the deck from your PC, and there is nothing to install on the Nest Hub. Macro Deck’s documentation describes a web client and a Companion app, and doesn’t mention Google Cast.",
			},
			{
				q: "Is DashHub free?",
				a: "Yes. DashHub is free and open source under the MIT licence, with no paid edition and no account. The Android Companion app is free too.",
			},
			{
				q: "Is there a DashHub app for phones?",
				a: "Yes, on Android. The free DashHub Companion app (Android 5 or later) pairs over Wi-Fi. On an iPhone or iPad, open the address DashHub shows in the browser.",
			},
			{
				q: "Does DashHub run on Linux and macOS?",
				a: "Yes. DashHub has builds for Windows, Linux and macOS on Apple silicon. The macOS build has fewer integrations than the other two.",
			},
		],
		sources: [
			{ href: "https://macro-deck.app/", label: "Macro Deck homepage" },
			{ href: "https://docs.macro-deck.app/guide/companion-app/", label: "Macro Deck Companion documentation" },
			{ href: "https://docs.macro-deck.app/guide/compatibility/", label: "Macro Deck compatibility" },
			{ href: "https://github.com/Macro-Deck-App/Macro-Deck", label: "Macro Deck on GitHub" },
		],
	},
] as const;

export type Comparison = (typeof COMPARISONS)[number];

export function findComparison(slug: string | undefined) {
	return COMPARISONS.find((comparison) => comparison.slug === slug);
}

export const DISCOVERY_PATHS = [PHONE_GUIDE.path, NEST_GUIDE.path, ...COMPARISONS.map(({ path }) => path)];
