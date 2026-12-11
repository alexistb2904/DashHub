import { readdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const NAMES = {
  home: "home-line", grid: "layout-grid-line", mic: "mic-line", "mic-wave": "voiceprint-line", "mic-off": "mic-off-line",
  headphones: "headphone-line", "headphones-off": "volume-mute-line", volume: "volume-up-line", "volume-off": "volume-mute-line",
  play: "play-fill", pause: "pause-fill", next: "skip-forward-line", prev: "skip-back-line", music: "music-2-line",
  gamepad: "gamepad-line", chat: "chat-1-line", discord: "discord-line", "phone-off": "phone-line", lock: "lock-line",
  sliders: "equalizer-line", plug: "plug-line", bell: "notification-3-line", clock: "time-line", cpu: "cpu-line",
  monitor: "computer-line", memory: "ram-line", disk: "hard-drive-2-line", app: "apps-2-line", folder: "folder-line",
  terminal: "terminal-box-line", keyboard: "keyboard-line", mouse: "mouse-line", globe: "global-line", moon: "moon-line",
  sun: "sun-line", cloud: "cloud-line", "cloud-sun": "sun-cloudy-line", rain: "rainy-line", snow: "snowy-line", fog: "foggy-line",
  bolt: "flashlight-line", drop: "drop-line", branch: "git-branch-line", grip: "draggable", repeat: "repeat-line",
  variable: "braces-line", note: "sticky-note-line", layers: "stack-line", type: "font-size", puzzle: "puzzle-line",
  star: "star-line", heart: "heart-line", power: "shut-down-line", camera: "camera-line", video: "video-line",
  record: "record-circle-line", broadcast: "broadcast-line", user: "user-line", bot: "robot-2-line", battery: "battery-2-line",
  settings: "settings-3-line", alert: "alert-line", image: "image-line", plus: "add-line", minus: "subtract-line", x: "close-line",
  check: "check-line", trash: "delete-bin-line", copy: "file-copy-line",
  "chevron-up": "arrow-up-s-line", "chevron-down": "arrow-down-s-line", "chevron-left": "arrow-left-s-line", "chevron-right": "arrow-right-s-line",
  bluetooth: "bluetooth-line", "battery-charging": "battery-2-charge-line", "battery-low": "battery-low-line",
  download: "download-2-line", upload: "upload-2-line", shuffle: "shuffle-line", wifi: "wifi-line", speed: "speed-line",
  lightbulb: "lightbulb-line", thermometer: "temp-hot-line", "lock-open": "lock-unlock-line", door: "door-open-line", shield: "shield-line", tv: "tv-line",
  speaker: "speaker-line", fire: "fire-line", leaf: "leaf-line", gift: "gift-line", "user-add": "user-add-line", coin: "coin-line",
  megaphone: "megaphone-line", trophy: "trophy-line", flag: "flag-line", eye: "eye-line", "eye-off": "eye-off-line", scissors: "scissors-line",
  film: "film-line", timer: "timer-line", pulse: "pulse-line", refresh: "refresh-line", swap: "swap-line", stop: "stop-fill",
  group: "group-line", send: "send-plane-line", list: "list-check", "map-pin": "map-pin-line", rocket: "rocket-line", chart: "bar-chart-line",
  cart: "shopping-cart-line", key: "key-line", window: "window-line", sparkle: "sparkling-line", search: "search-line", webcam: "webcam-line",
  screenshot: "screenshot-2-line", bookmark: "bookmark-line", windy: "windy-line", snowflake: "snowflake-line", garage: "home-gear-line", sofa: "sofa-line",
  water: "water-flash-line", siren: "alarm-warning-line", walk: "walk-line",
  menu: "menu-line", plane: "plane-line",
  backspace: "delete-back-2-line", shift: "arrow-up-line",
  steam: "steam-line", spotify: "spotify-line", twitch: "twitch-line", youtube: "youtube-line",
  external: "external-link-line", store: "store-2-line", "wifi-off": "wifi-off-line", "file-zip": "file-zip-line",
  fullscreen: "fullscreen-line", "panel-left": "layout-left-line", "panel-right": "layout-right-line",
  "arrow-up": "arrow-up-line", "arrow-down": "arrow-down-line", "line-chart": "line-chart-line", "pie-chart": "pie-chart-line",
  info: "information-line", devices: "device-line", help: "question-line", palette: "palette-line",
  funnel: "filter-3-line", calendar: "calendar-line", target: "focus-3-line", api: "code-s-slash-line", ranking: "bar-chart-horizontal-line",
  undo: "arrow-go-back-line", redo: "arrow-go-forward-line",
  "heart-fill": "heart-fill", queue: "play-list-2-line", "playlist-add": "play-list-add-line", album: "album-line",
  history: "history-line", more: "more-fill", smartphone: "smartphone-line", computer: "computer-line", tablet: "tablet-line",
  "repeat-one": "repeat-one-line", "user-follow": "user-follow-line", "user-unfollow": "user-unfollow-line", car: "car-line",
};

const root = join(import.meta.dirname, "..", "node_modules", "remixicon", "icons");
const files = new Map();
for (const dir of readdirSync(root)) for (const f of readdirSync(join(root, dir))) files.set(f.replace(/\.svg$/, ""), join(root, dir, f));

const out = {};
for (const [ours, remix] of Object.entries(NAMES)) {
  const file = files.get(remix);
  if (!file) throw new Error(`Remix Icon has no "${remix}" (for ${ours})`);
  out[ours] = [...readFileSync(file, "utf8").matchAll(/ d="([^"]+)"/g)].map((m) => m[1]).join("");
}

const lines = Object.entries(out).map(([k, d]) => `  ${/^[a-z]+$/.test(k) ? k : `"${k}"`}: "${d}",`);
writeFileSync(
  join(import.meta.dirname, "..", "src", "core", "remix.ts"),
  `// Generated by scripts/icons.mjs from Remix Icon 4 (Apache 2.0, remixicon.com). Do not edit by hand.\n\nexport const REMIX: Record<string, string> = {\n${lines.join("\n")}\n};\n`,
);
console.log(`${lines.length} icons written`);
