// The film's fictional data set, shared by the mock server (server.mjs) and the web demo (apps/website/demo).
// Nova, Mika, Juno and Rafa are the puppets of promo/skit, their pictures are in public/home/avatars. The songs come from songs.ts.
// Thursday, December 3, 21:34 local time: the product is a night desk tool.
export const T0 = new Date('2026-12-03T21:34:00').getTime() / 1000;

export const cover = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 600">
<defs>
<linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#2a1140"/><stop offset=".55" stop-color="#6d1f4e"/><stop offset="1" stop-color="#c2455a"/></linearGradient>
<linearGradient id="sun" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffd9a0"/><stop offset="1" stop-color="#ff7a59"/></linearGradient>
<linearGradient id="sea" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#7a2452"/><stop offset="1" stop-color="#1b0b2a"/></linearGradient>
<filter id="b"><feGaussianBlur stdDeviation="14"/></filter>
</defs>
<rect width="600" height="600" fill="url(#sky)"/>
<circle cx="300" cy="290" r="150" fill="#ff9a6a" opacity=".55" filter="url(#b)"/>
<circle cx="300" cy="290" r="128" fill="url(#sun)"/>
<rect y="330" width="600" height="270" fill="url(#sea)"/>
<g fill="#ff8f6b" opacity=".75"><rect x="150" y="344" width="300" height="7"/><rect x="176" y="366" width="248" height="6"/><rect x="204" y="388" width="192" height="5"/><rect x="232" y="410" width="136" height="4"/><rect x="258" y="430" width="84" height="3"/></g>
<path d="M0 600 L0 470 L150 350 L262 452 L420 318 L600 478 L600 600Z" fill="#120a1c"/>
</svg>`;


export const LYRICS = [
  [30.0, 'Salt and static in the air'], [34.0, 'Every ferry leaves at three'], [38.0, 'I keep waiting on the stair'],
  [42.0, 'Neon harbor, hold the light'], [46.0, 'Paint the water gold and blue'], [50.0, 'Neon harbor, through the night'],
  [54.0, 'Every signal leads to you'], [58.0, 'Counting cranes along the pier'], [62.0, 'Radio in the passenger seat'],
  [66.0, 'Turn it up and disappear'], [70.0, 'Neon harbor, hold the light'],
];

const channel = (vol) => ({ vol, muted: false });
const mix = () => ({ master: channel(0.9), game: channel(0.72), chatRender: channel(0.8), chatCapture: channel(1), media: channel(0.55), aux: { vol: 0, muted: false, missing: true } });

export function initialState() {
  return {
    vars: {}, states: {},
    discord: {
      status: 'ready', mute: false, deaf: false, ptt: false, input: 100, output: 85, channel: 'Squad voice', user_id: 'u1', messages: true,
      input_ratio: 1, output_ratio: 0.85,
      members: ['Nova', 'Mika', 'Juno', 'Rafa'].map((name, i) => ({
        id: `u${i + 1}`, name, avatar: `/__avatar/${i}.svg`, speaking: i === 0, mute: i === 1, deaf: false, volume: 100, local_mute: false,
      })),
    },
    discord_chat: {
      c1: {
        name: 'squad',
        messages: [
          ['Juno', -1500, 'anyone up for ranked tonight?'], ['Rafa', -1320, 'after 9, need to finish this build first'],
          ['Nova', -900, 'same, the new patch notes look wild'], ['Mika', -420, "I'm in. bringing snacks to voice"],
          ['Juno', -60, "lobby's open, jump in when you can"],
        ].map(([author, dt, text], i) => ({ id: `m${i}`, author, time: new Date((T0 + dt) * 1000).toISOString(), text })),
      },
    },
    agents: {
      sessions: [
        { id: 's1', agent: 'claude', project: 'storefront', title: 'Checkout retries', status: 'working', detail: 'retry.ts +24 −6', since: T0 - 900, log: [] },
        { id: 's2', agent: 'codex', project: 'dashboard', title: 'Warn before a reset expires', status: 'working', detail: 'UsageTile.js +9 −3', since: T0 - 400, log: [] },
        { id: 's3', agent: 'gemini', project: 'docs-site', status: 'done', detail: '', since: T0 - 2400, log: [] },
        { id: 's4', agent: 'copilot', project: 'api-gateway', status: 'idle', detail: '', since: T0 - 5000, log: [] },
      ],
      attention: 0, working: 2,
      claude: { five_hour: { pct: 34, resets_at: T0 + 7200 }, seven_day: { pct: 18, resets_at: T0 + 4 * 86400 } },
      codex: { five_hour: { pct: 61, resets_at: T0 + 5400 }, seven_day: { pct: 27, resets_at: T0 + 5 * 86400 }, plan: 'plus', resets: [] },
    },
    agents_approvals: {},
    notifications: {
      list: [
        { id: 'n3', app: 'Mail', title: 'Invoice #2041 paid', body: 'Thanks, the payment went through.', time: T0 - 1800, sticky: false },
        { id: 'n2', app: 'Steam', title: 'Download complete', body: 'Your game is ready to play.', time: T0 - 3600, sticky: false },
        { id: 'n1', app: 'Calendar', title: 'Stand-up in 15 minutes', body: 'Weekly sync, voice channel.', time: T0 - 5400, sticky: false },
      ],
      apps: ['Mail', 'Steam', 'Calendar'], seconds: 6,
    },
    system: {
      cpu: 23, ram: 48, ram_used: 15.4, ram_total: 32, disk: 61, net_down: 2.4, net_up: 0.3, swap: 4, processes: 212, cores: 16, uptime: '3 h 12 min',
      disks: [{ name: 'System', percent: 61, used: 586, total: 960, system: true }], gpus: [{ name: 'GPU', gpu: 37, vram_used: 5.9, vram_total: 16, vram: 37 }], gpu: 37,
    },
    battery: (() => {
      const list = [
        { name: 'Wireless mouse', level: 78, charging: false, source: 'Bluetooth', icon: 'mouse' },
        { name: 'Earbuds', level: 54, charging: false, source: 'Bluetooth', icon: 'headphones' },
        { name: 'Controller', level: 22, charging: true, source: 'Bluetooth', icon: 'gamepad' },
      ];
      return { devices: Object.fromEntries(list.map((d, i) => [`d${i}`, d])), list, names: list.map((d) => d.name), lowest: 22 };
    })(),
    media: { has: true, title: 'Neon Harbor', artist: 'Glass Coast', playing: false, at: T0, ambient: false, offset: 0, pos: 43, dur: 214 },
    sonar: { streamer: false, monitoring: mix(), both: mix(), via: 'asm', headset: { name: 'Headset', via: 'asm', charging: false, station_volume: 100 } },
    windows: { running: {}, volume: 0.64, muted: false },
    weather: {
      city: 'Rome', temp: 17, feels: 16, condition: 'Clear', icon: 'moon', high: 19, low: 12, is_day: false,
      hours: ['22:00', '23:00', '00:00', '01:00', '02:00', '03:00'].map((time, i) => ({ time, temp: 16 - Math.floor(i / 2), icon: 'moon', rain: 0 })),
      days: [['2026-12-03', 19, 12, 'moon', 'Clear'], ['2026-12-04', 18, 11, 'sun', 'Sunny'], ['2026-12-05', 16, 10, 'cloud', 'Cloudy']]
        .map(([date, high, low, icon, condition]) => ({ date, high, low, icon, condition, rain: 5 })),
    },
  };
}
