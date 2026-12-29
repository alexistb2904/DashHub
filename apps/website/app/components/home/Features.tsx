import { rich, t } from "../../i18n";
import { Link } from "../../link";
import { AppIcon } from "../ui/AppIcon";

const GROUPS: { id: string; icons: string[]; items: [id: string, to?: string][] }[] = [
	{
		id: "pc",
		icons: ["windows11", "linux", "apple", "visualstudiocode", "googlechrome", "steelseries"],
		items: [
			["open"],
			["volume"],
			["audio", "/extensions/sonar"],
			["macros"],
			["clipboard", "/extensions/clipboard"],
			["power", "/extensions/network"],
			["monitor", "/extensions/hwinfo"],
			["battery", "/extensions/battery"],
			["trackpad", "/extensions/bthid"],
		],
	},
	{
		id: "music",
		icons: ["spotify", "deezer", "applemusic", "youtubemusic", "soundcloud", "tidal", "sonos", "plex", "jellyfin", "kodi"],
		items: [
			["player", "/extensions/media"],
			["lyrics", "/extensions/media"],
			["services", "/extensions/spotify"],
			["sonos", "/extensions/sonos"],
			["radio", "/extensions/radio"],
			["films", "/extensions/plex"],
		],
	},
	{
		id: "games",
		icons: [
			"steam",
			"epic-games",
			"gogdotcom",
			"xbox",
			"battledotnet",
			"ea",
			"ubisoft",
			"counter-strike-2",
			"dota-2",
			"leagueoflegends",
			"minecraft",
			"rust",
			"valheim",
			"f1",
			"iracing",
			"assetto-corsa",
			"forza",
		],
		items: [
			["library", "/extensions/games"],
			["stats", "/extensions/gamestate"],
			["racing", "/extensions/simracing"],
			["servers", "/extensions/gameservers"],
			["clips", "/extensions/clips"],
		],
	},
	{
		id: "chat",
		icons: ["discord", "microsoft-teams", "zoom", "googlemeet", "gmail", "microsoftoutlook", "slack"],
		items: [
			["discord", "/extensions/discord"],
			["meetings", "/extensions/meetings"],
			["notifications", "/extensions/notifications"],
			["soundboard", "/extensions/soundboard"],
			["mail", "/extensions/mail"],
		],
	},
	{
		id: "house",
		icons: ["home-assistant", "philips-hue", "google-home", "lifx", "samsung", "lg", "appletv", "googletv", "roku", "mqtt"],
		items: [
			["ha", "/extensions/homeassistant"],
			["lights", "/extensions/lights"],
			["ambient", "/extensions/lights"],
			["google", "/extensions/googlehome"],
			["tv", "/extensions/remotes"],
			["mqtt", "/extensions/mqtt"],
		],
	},
	{
		id: "work",
		icons: [
			"claude-code",
			"codex",
			"githubcopilot",
			"googlegemini",
			"cursor",
			"github",
			"gitlab",
			"jira",
			"linear",
			"google-calendar",
			"icloud",
			"todoist",
			"trello",
			"microsoftpowerpoint",
			"googleslides",
		],
		items: [
			["agents", "/extensions/agents"],
			["mcp", "/extensions/mcp"],
			["code", "/extensions/github"],
			["calendar", "/extensions/calendar"],
			["slides", "/extensions/presentation"],
		],
	},
	{
		id: "live",
		icons: ["obsstudio", "streamlabs", "twitch", "youtube", "kick", "elgato", "midi"],
		items: [
			["obs", "/extensions/obs"],
			["chat", "/extensions/twitch"],
			["bot", "/extensions/streamerbot"],
			["light", "/extensions/elgato"],
			["deck", "/extensions/streamdeck"],
			["midi", "/extensions/midi"],
		],
	},
	{
		id: "lab",
		icons: [
			"docker",
			"proxmox",
			"synology",
			"truenas",
			"unraid",
			"grafana",
			"uptimekuma",
			"pihole",
			"adguard",
			"tailscale",
			"qbittorrent",
			"transmission",
			"sonarr",
			"radarr",
			"bambulab",
			"octoprint",
			"klipper",
		],
		items: [
			["docker", "/extensions/docker"],
			["nas", "/extensions/nas"],
			["watch", "/extensions/uptimekuma"],
			["network", "/extensions/network"],
			["sites", "/extensions/websites"],
			["torrents", "/extensions/torrents"],
			["printers", "/extensions/printers"],
			["api", "/docs/api-requests"],
		],
	},
	{
		id: "daily",
		icons: ["rss", "bitcoin"],
		items: [
			["weather", "/extensions/weather"],
			["notes", "/extensions/notes"],
			["habits", "/extensions/habits"],
			["activity", "/extensions/activity"],
			["markets", "/extensions/markets"],
			["news", "/extensions/rss"],
		],
	},
	{
		id: "own",
		icons: ["android", "apple", "googlechrome", "firefoxbrowser", "googlecast", "amazonalexa", "html5", "raspberrypi"],
		items: [
			["android", "/docs/android"],
			["apple", "/docs/iphone-ipad"],
			["browser", "/docs/browser"],
			["cast", "/docs/cast"],
			["automations"],
			["profiles", "/docs/profiles"],
			["themes", "/docs/themes"],
			["server", "/docs/server"],
		],
	},
];

/* Closed at first. The texts are in the page all the same, for a search engine or a search in the page. */
export function Features() {
	return (
		<details className="more">
			<summary className="button">{t("features.more")}</summary>
			<div>
				{GROUPS.map((g) => (
					<section key={g.id}>
						<h3>{t(`features.${g.id}`)}</h3>
						{g.icons.length > 0 && (
							<p className="more-icons">
								{g.icons.map((icon) => (
									<AppIcon key={icon} icon={icon} />
								))}
							</p>
						)}
						<ul>
							{g.items.map(([id, to]) => (
								<li key={id}>{rich(`features.${g.id}_${id}`, [to ? <Link key={0} to={to} /> : <b key={0} />])}</li>
							))}
						</ul>
					</section>
				))}
			</div>
		</details>
	);
}
