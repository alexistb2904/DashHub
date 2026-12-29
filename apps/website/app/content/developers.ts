/** What someone can ask an AI to make for DashHub, and the one link that tells it how. */
export const GIVE_TO_AI: { make: string; text: string; link: string }[] = [
	{ make: "An extension", text: "Python code with its own actions, state, settings and widgets.", link: "/developers/ai/extension.md" },
	{ make: "A Custom HTML widget", text: "HTML, CSS and JavaScript to paste in one tile. Nothing to install.", link: "/developers/ai/custom-html-widget.md" },
	{
		make: "A profile",
		text: "Whole pages of buttons and widgets, as a file to import.",
		link: "https://raw.githubusercontent.com/alexistb2904/DashHub/main/HUB_CREATOR.md",
	},
	{
		make: "A theme",
		text: "Colors, font, corners and navigation bar, as a file to import.",
		link: "https://raw.githubusercontent.com/alexistb2904/DashHub/main/THEME_CREATOR.md",
	},
	{ make: "A built-in widget", text: "A change to the DashHub interface itself, for a pull request.", link: "/developers/ai/builtin-widget.md" },
	{ make: "Something else", text: "Every page of this documentation in one long file.", link: "/developers/llms-full.txt" },
];
