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
		a: "Open the address shown by DashHub on a tablet, a spare phone or a second computer. Allow the device in DashHub first. A second monitor on your PC works too: move a browser window onto it. [See the screen options](/docs/faq#which-screens).",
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
		description: "Compare DashHub with Elgato Stream Deck and Stream Deck Mobile. Turn a Nest Hub, tablet or phone into a free PC control deck with keys and live widgets.",
		intro: "If you want a control deck beside your keyboard, start with the screen that’s already there. DashHub puts OBS scene buttons, audio sliders and live status on a tablet, phone or Google Nest Hub.",
		answer: "DashHub is free and open source, and it runs on a screen you already own: a Google Nest Hub over Cast, or a browser on a tablet, phone or second computer. You can build a deck with keys, sliders and live status without buying hardware. Keys you can find by touch are what a Stream Deck does best.",
		fits: {
			dashhub: "You have a spare screen, you want live widgets beside your keys, or you run Linux.",
			other: "You want physical keys you can press without looking, or dials and a touch strip.",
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
				dashhub: "A Google Nest Hub or another Cast display, or any browser on your network: a tablet, a spare phone, a second computer or a second monitor.",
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
				a: "DashHub is free and open source under the MIT licence, and it runs on a screen you already own. It gives you keys, sliders and live widgets on a Nest Hub, tablet or phone. It doesn’t give you physical keys, which is where a Stream Deck is strongest.",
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
		title: "A Macro Deck alternative for Google Nest Hub and tablets",
		description: "Compare DashHub and Macro Deck for a PC control deck. See how Google Cast, Sonar, AI agent approvals and Discord widgets fit your desk.",
		intro: "Looking for a Macro Deck alternative because you have a Google Nest Hub on your desk? DashHub can cast its deck straight from the PC. You can also pull up the deck in a browser on a spare phone or tablet.",
		answer: "Both are free, open source and run on Windows, Linux and Apple silicon Macs. DashHub adds a documented route to a Google Nest Hub over Cast, SteelSeries Sonar sliders, a Discord widget with per-member volume, and permission requests from AI coding agents on the deck.",
		fits: {
			dashhub: "A Nest Hub or another Cast display is your screen, you use Sonar, or you want Claude Code and Codex requests on the deck.",
			other: "You want a native Android or iOS Companion app with USB, or you write your plugins in .NET.",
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
				dashhub: "Choose your Nest Hub in setup and DashHub casts the deck from the PC. Any other device opens it in a browser on the local network.",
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
				a: "Yes. DashHub is free and open source under the MIT licence, with no paid edition and no account. There is no companion app to buy.",
			},
			{
				q: "Is there a DashHub app for phones?",
				a: "No. Open the address DashHub shows in the browser of a phone or tablet, or cast the deck to a Nest Hub. Nothing is installed on the phone.",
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

export const DISCOVERY_PATHS = [NEST_GUIDE.path, ...COMPARISONS.map(({ path }) => path)];
