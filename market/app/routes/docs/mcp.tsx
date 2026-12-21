import { Link } from "react-router";
import { env } from "../../../server/env";
import { DocCodeBlock } from "../../components/DocCodeBlock";
import { DocPage, DocTable } from "../../components/DocPage";
import { article, crumbs, howTo, seo } from "../../seo";
import type { Route } from "./+types/mcp";

const ADDRESS = "http://127.0.0.1:PORT/p/mcp/rpc?key=YOUR-KEY";
const LEVELS = [
	["Look", "Only look"],
	["Use", "Look, press your buttons and show messages"],
	["Change", "All of that, plus change the deck and its extensions"],
];

const TITLE = "Connect Claude or another AI app to DashHub with MCP";
const DESCRIPTION = "Turn on DashHub's MCP server and an AI app on your PC can build pages for you, press your buttons and read what your screens show. Setup for Claude Code, Claude Desktop and other apps.";

const STEPS = [
	{ name: "Turn the extension on", text: "In the DashHub editor, open Extensions, find AI assistants (MCP) and turn it on. It is off until you do." },
	{ name: "Choose what the AI may do", text: "Pick one of the three levels: only look, look and use the deck, or also change the deck and its extensions." },
	{ name: "Copy the address", text: "The extension shows an address that starts with http://127.0.0.1 and ends with a key. Copy all of it." },
	{ name: "Add it to your AI app", text: "Give the address to your AI app as an MCP server of the HTTP kind. In Claude Code, run claude mcp add --transport http dashhub followed by the address." },
	{ name: "Ask for something", text: "Ask the AI what is on your deck, or ask it to build a page. It reads your deck first, then makes the change." },
];

const CLAUDE_CODE = `claude mcp add --transport http dashhub "${ADDRESS}"`;

const CLAUDE_DESKTOP = `{
  "mcpServers": {
    "dashhub": {
      "command": "npx",
      "args": ["mcp-remote", "${ADDRESS}", "--allow-http"]
    }
  }
}`;

const OTHER = `{
  "mcpServers": {
    "dashhub": {
      "type": "http",
      "url": "${ADDRESS}"
    }
  }
}`;

const TOOLS: [level: string, tool: string, does: string][] = [
	["Look", "get_deck", "Every page and the widgets on it, with what each button runs."],
	["Look", "get_page", "One page with every field of every widget."],
	["Look", "get_state", "What the deck shows right now: the song playing, whether the mic is muted, your variables."],
	["Look", "list_actions", "The actions a button can run and the controls a slider can drive, with their settings."],
	["Look", "list_widget_types", "The widgets a page can hold, and the ready-made ones each extension ships."],
	["Look", "get_options", "The real values a setting accepts on your PC: your OBS scenes, your sound devices, your apps."],
	["Look", "list_extensions", "Every extension, whether it is on, and its status line."],
	["Look", "get_extension", "One extension's settings. Passwords and tokens come back empty."],
	["Use", "press_button", "Press a button as a finger would: tap, long press or double tap."],
	["Use", "set_slider", "Move a slider."],
	["Use", "set_variable", "Set a deck variable."],
	["Use", "show_message", "Show a banner on your screens."],
	["Change", "run_actions", "Run actions without a button."],
	["Change", "add_widgets", "Add one or several widgets to a page. It finds a free spot when none is given."],
	["Change", "update_widget", "Edit a widget, move it, resize it or send it to another page."],
	["Change", "remove_widget", "Remove a widget."],
	["Change", "add_page", "Add an empty page."],
	["Change", "update_page", "Rename a page, change its icon or move it in the list."],
	["Change", "remove_page", "Remove a page and what is on it."],
	["Change", "configure_extension", "Turn an extension on or off, or change its settings."],
	["Change", "undo", "Put the deck back as it was before the AI's last change, up to 20 changes back."],
];

export const loader = () => ({ origin: env.publicUrl });

export function meta({ loaderData: data }: Route.MetaArgs) {
	const origin = data?.origin ?? "";
	return seo({
		title: TITLE,
		description: DESCRIPTION,
		origin,
		path: "/docs/mcp",
		type: "article",
		jsonLd: [
			article(origin, { title: TITLE, description: DESCRIPTION, path: "/docs/mcp" }),
			howTo("Connect an AI app to DashHub with MCP", STEPS, "PT3M"),
			crumbs(origin, [
				["DashHub", "/"],
				["Docs", "/docs"],
				["AI assistants (MCP)", "/docs/mcp"],
			]),
		],
	});
}

export default function McpGuide() {
	return (
		<DocPage
			crumb="AI assistants (MCP)"
			title="AI assistants (MCP)"
			lede="DashHub has a built-in MCP server. Turn it on and an AI app on your PC, such as Claude, can read your deck, build buttons and whole pages on it, press them and tell you what your screens show. It is off until you turn it on."
			toc={[
				["what", "What you can ask"],
				["on", "Turn it on"],
				["connect", "Connect your AI app"],
				["levels", "What the AI may do"],
				["tools", "Everything the AI can do"],
				["safe", "What keeps it safe"],
				["limits", "What it can't do"],
				["trouble", "If something goes wrong"],
			]}
		>
			<h2 id="what">What you can ask</h2>
			<p>Once the AI app is connected, you talk to it as usual and it works on the deck. A few requests that work:</p>
			<ul>
				<li>"Make me a Stream page with one button per OBS scene and a slider for the mic."</li>
				<li>"Add a button that switches the sound between my headset and my speakers."</li>
				<li>"What is on my Music page? Tidy it up and put the player on the left."</li>
				<li>"Show a banner on my screens when the build is done."</li>
				<li>"Undo that."</li>
			</ul>
			<p>
				The AI reads the real values from your PC before it builds anything: your OBS scenes, your sound devices, the apps you have installed. So a button it adds
				points at a scene that exists.
			</p>

			<h2 id="on">Turn it on</h2>
			<ol>
				<li>
					Open the DashHub editor and click <strong>Extensions</strong>.
				</li>
				<li>
					Find <strong>AI assistants (MCP)</strong> and turn it on.
				</li>
				<li>
					Under <strong>What the AI may do</strong>, pick a level. The <a href="#levels">three levels</a> are described below.
				</li>
				<li>
					The extension now shows an address that looks like this. Copy all of it, key included.
					<DocCodeBlock>{ADDRESS}</DocCodeBlock>
				</li>
			</ol>
			<p>
				The address is a password: an app that has it can do everything the level allows. Don't paste it in a chat, a screenshot or a public repository.
			</p>

			<h2 id="connect">Connect your AI app</h2>
			<p>
				The AI app has to run on the same PC as DashHub. In each example, replace the address with the one DashHub shows you.
			</p>

			<h3>Claude Code</h3>
			<p>Run this once in a terminal, then start Claude Code:</p>
			<DocCodeBlock>{CLAUDE_CODE}</DocCodeBlock>
			<p>
				Add <code>--scope user</code> to have it in every project. Type <code>/mcp</code> in Claude Code to check that <code>dashhub</code> is connected.
			</p>

			<h3>Claude Desktop</h3>
			<p>
				Claude Desktop starts local servers as programs, so it needs a small bridge, <a href="https://github.com/geelen/mcp-remote">mcp-remote</a>, which needs{" "}
				<a href="https://nodejs.org">Node.js</a> on the PC. In Claude Desktop, open <strong>Settings</strong>, <strong>Developer</strong>,{" "}
				<strong>Edit Config</strong>, add this to <code>claude_desktop_config.json</code> and restart Claude Desktop:
			</p>
			<DocCodeBlock>{CLAUDE_DESKTOP}</DocCodeBlock>
			<p>
				A connector added from Claude's website won't work here: it is called from the internet, and DashHub only answers apps on your PC.
			</p>

			<h3>Other apps</h3>
			<p>
				Any app that takes an MCP server by its address works, as long as it supports the HTTP kind (also called Streamable HTTP). Most of them read a block like
				this one from their MCP settings file:
			</p>
			<DocCodeBlock>{OTHER}</DocCodeBlock>
			<p>
				If your app has no place for an address and only takes a command to start, use the <code>mcp-remote</code> bridge shown for Claude Desktop.
			</p>

			<h2 id="levels">What the AI may do</h2>
			<DocTable label="AI permission levels">
				<thead>
					<tr>
						<th>Level</th>
						<th>The AI can</th>
					</tr>
				</thead>
				<tbody>
					<tr>
						<td>Only look</td>
						<td>Read your deck, your extensions and what your screens show. It changes nothing and runs nothing.</td>
					</tr>
					<tr>
						<td>Look, press your buttons and show messages</td>
						<td>All of the above, plus press the buttons you placed, move your sliders, set variables and show banners.</td>
					</tr>
					<tr>
						<td>All of that, plus change the deck and its extensions</td>
						<td>All of the above, plus add, edit and remove widgets and pages, run any action, and turn extensions on or change their settings.</td>
					</tr>
				</tbody>
			</DocTable>
			<p>
				At the last level the AI can run any action DashHub has, and that includes opening apps and running commands on your PC. Pick it when you want the AI to
				build your deck, and go back to a lower level if you only want it to use what you built.
			</p>

			<h2 id="tools">Everything the AI can do</h2>
			<p>Each level can do everything the levels above it can, plus what's listed under it.</p>
			{LEVELS.map(([level, name]) => (
				<div key={level}>
					<h3>{name}</h3>
					<ul>
						{TOOLS.filter((t) => t[0] === level).map(([, tool, does]) => (
							<li key={tool}>{does}</li>
						))}
					</ul>
				</div>
			))}

			<h2 id="safe">What keeps it safe</h2>
			<ul>
				<li>The extension is off until you turn it on, and you choose the level.</li>
				<li>Only apps on the PC that runs DashHub can connect. Your phone, your tablet and other computers on the network are refused.</li>
				<li>The address holds a key that DashHub makes on your PC. A request without it is refused.</li>
				<li>Web pages are refused, even ones open in a browser on the same PC.</li>
				<li>The AI never gets the passwords and tokens saved in your extensions' settings. They come back empty.</li>
				<li>
					Every change the AI makes to the deck can be undone: ask it to undo, up to 20 changes back. Once you edit the deck yourself, its older changes can no
					longer be undone that way.
				</li>
			</ul>
			<p>Nothing goes through this site. The AI app talks to DashHub directly, on your PC.</p>

			<h2 id="limits">What it can't do</h2>
			<ul>
				<li>It can't change which page a screen is showing. It can show a banner that opens a page when you tap it.</li>
				<li>It doesn't create or edit automations and sequences. It can see their names.</li>
				<li>It can't sign in to an extension for you. Extensions such as Discord or Twitch still need you for that step.</li>
				<li>Live values such as the song playing only refresh while a screen is showing the deck.</li>
			</ul>

			<h2 id="trouble">If something goes wrong</h2>
			<h3>The AI app says DashHub refused it</h3>
			<p>
				The address is incomplete or out of date. Copy it again from <strong>Extensions</strong>, key included. The number after <code>127.0.0.1:</code> changes if
				DashHub had to move to another port.
			</p>
			<h3>The AI app can't reach the server at all</h3>
			<p>Check that DashHub is running, that the extension is on, and that the AI app runs on the same PC.</p>
			<h3>The AI says an action or a widget doesn't exist</h3>
			<p>
				Its extension is probably off. Turn it on under <strong>Extensions</strong>, or ask the AI to do it if you chose the last level.
			</p>
			<h3>The AI says it is not allowed</h3>
			<p>
				The level you picked doesn't cover that request. Change it under <strong>Extensions</strong>, <strong>AI assistants (MCP)</strong>. The AI can't change
				this setting itself.
			</p>
			<h3>My changes in the editor disappeared</h3>
			<p>
				The editor and the AI both save the whole deck. If the editor was open while the AI worked, reload it before you edit, so you start from the AI's version.
			</p>
			<h3>Still stuck?</h3>
			<p>
				Look at the other <Link to="/docs/faq">questions and answers</Link>, or <a href="https://github.com/alexistb2904/DashHub/issues">open an issue on GitHub</a>.
				Leave the key out of anything you post.
			</p>
		</DocPage>
	);
}
