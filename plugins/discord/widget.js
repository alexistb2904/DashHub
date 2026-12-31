const {
  html,
  hooks,
  live: state = window.DashHub.state,
  editing,
  registerWidget,
  registerOpener,
  Icon,
  run,
  guess,
  openSheet,
  closeSheet,
  access,
  t,
  locale,
  Empty,
  Key,
} = window.DashHub;

const MESSAGES = {
  no_app: ["discord.discord_isnt_connected", "discord.connect_it_from_the_editor_on"],
  connecting: ["discord.connecting_to_discord_2", ""],
  need_auth: ["discord.discord_needs_your_ok", "discord.accept_the_request_in_the_window"],
  closed: ["discord.discord_is_closed_2", "discord.dashhub_will_connect_as_soon_as"],
  error: ["discord.discord_isnt_responding", "discord.check_that_its_running_on_the"],
  refused: ["discord.discord_login_refused", "discord.see_the_discord_extension_on_the_pc"],
};

const empty = ([title, hint]) => html`<${Empty} icon="discord" title=${t(title)} hint=${hint && t(hint)} />`;

// Discord serves avatars at any power of two up to 1024: ask for one sharp enough for the size shown
const sharp = (url, px) => {
  if (!px || !url?.startsWith("https://cdn.discordapp.com/")) return url;
  const want = 2 ** Math.ceil(Math.log2(Math.min(1024, Math.max(16, px * (devicePixelRatio || 1)))));
  return url.replace(/([?&]size=)\d+/, `$1${want}`);
};

function Avatar({ m, size = 32 }) {
  const style = size ? { width: `${size}px`, height: `${size}px` } : null;
  return m.avatar
    ? html`<img class="dv-avatar" style=${style} src=${sharp(m.avatar, size)} alt="" />`
    : html`<span class="dv-avatar dv-initial" style=${size ? { ...style, fontSize: `${Math.round(size * 0.42)}px` } : null}>${(m.name || "?").slice(0, 1).toUpperCase()}</span>`;
}

function useSize() {
  const [el, setEl] = hooks.useState(null);
  const [size, setSize] = hooks.useState(null);
  hooks.useLayoutEffect(() => {
    if (!el) return;
    const watch = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect;
      const ts = parseFloat(getComputedStyle(el).getPropertyValue("--ts")) || 1;
      setSize((old) => (old && old.width === width && old.height === height && old.ts === ts ? old : { width, height, ts }));
    });
    watch.observe(el);
    return () => watch.disconnect();
  }, [el]);
  return [setEl, size];
}

// Tries every column count and keeps the one that gives each avatar the most room, then the one shaped most like the widget
function fit(n, box, { gap, padW, padH, min, max, text = () => 0 }) {
  if (!box || !n) return { size: min, cols: Math.max(1, n) };
  const tallest = (room) => {
    let lo = 0,
      hi = Math.max(0, Math.floor(room));
    while (lo < hi) {
      const mid = Math.ceil((lo + hi) / 2);
      if (mid + text(mid) <= room) lo = mid;
      else hi = mid - 1;
    }
    return lo;
  };
  let best = { size: 0, cols: 1, off: Infinity };
  for (let cols = 1; cols <= n; cols++) {
    const rows = Math.ceil(n / cols);
    const size = Math.min(max, Math.floor((box.width - gap * (cols - 1)) / cols - padW), tallest((box.height - gap * (rows - 1)) / rows - padH));
    const off = Math.abs(Math.log((cols * (size + padW)) / (rows * (size + padH + text(size))) / (box.width / box.height)));
    if (size > best.size || (size === best.size && off < best.off)) best = { size, cols, off };
  }
  if (best.size < min) return { size: min, cols: Math.max(1, Math.floor((box.width + gap) / (min + padW + gap))) };
  return { size: best.size, cols: best.cols };
}

// A closed sheet stays mounted: the next one must not start from what it held.
let sheets = 0;
const Fresh = ({ of, n, props }) => html`<${of} key=${n} ...${props} />`;
const openFresh = (of, props) => openSheet(Fresh, { of, n: ++sheets, props });

// A sheet opened by a notification or by a button has no widget to run its actions from.
async function act(w, name, params) {
  if (w) return (await run(w, `discord.${name}`, params)) ? "" : t("discord.discord_error");
  try {
    const r = await fetch("/p/discord/act", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ do: name, ...params }) });
    return r.ok ? ((await r.json()).errors?.[0] ?? "") : t("discord.discord_is_not_connected");
  } catch {
    return t("discord.discord_is_not_connected");
  }
}

const label = (size, ts, ratio, top) => Math.round(Math.min(top, Math.max(13, size * ratio)) * ts);

const percent = (v) => `${v} %`;
const sides = (v) => (v ? t(v < 0 ? "discord.left_n" : "discord.right_n", { n: Math.abs(v) }) : t("discord.centered"));

function Level({ value, min = 0, max, snap, label, inline, format = percent, onSet }) {
  const [drag, setDrag] = hooks.useState(null);
  const shown = drag ?? value;
  const span = max - min;
  const near = (v) => (snap !== undefined && Math.abs(v - snap) <= span * 0.03 ? snap : v);
  const at = (e) => {
    const r = e.currentTarget.getBoundingClientRect();
    return near(Math.round(min + Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)) * span));
  };
  const step = { ArrowLeft: -1, ArrowDown: -1, ArrowRight: 1, ArrowUp: 1 };
  const spot = (v) => ((v - min) / span) * 100;
  const middle = min < 0 && max > 0;
  const text = html`<span class="dm-label">${label}</span><span class="dm-value">${format(shown)}</span>`;
  return html`
    ${!inline && html`<div class="dm-row">${text}</div>`}
    <div class=${`dm-slider${inline ? " dm-inline" : ""}${middle ? " dm-middle" : ""}`} role="slider" tabindex="0" aria-label=${label} aria-valuemin=${min} aria-valuemax=${max} aria-valuenow=${shown}
      aria-valuetext=${format(shown)}
      onKeyDown=${(e) => {
        if (!step[e.key]) return;
        e.preventDefault();
        onSet(Math.min(max, Math.max(min, shown + step[e.key] * Math.max(1, Math.round(span / 20)))));
      }}
      onPointerDown=${(e) => {
        if (editing.value) return;
        e.currentTarget.setPointerCapture(e.pointerId);
        setDrag(at(e));
      }}
      onPointerMove=${(e) => drag !== null && setDrag(at(e))}
      onPointerUp=${(e) => {
        if (drag === null) return;
        onSet(at(e));
        setTimeout(() => setDrag(null), 700);
      }}
      onPointerCancel=${() => setDrag(null)}>
      <span class="dm-fill" style=${middle ? { left: `${Math.min(spot(0), spot(shown))}%`, width: `${Math.abs(spot(shown) - spot(0))}%` } : { width: `${spot(shown)}%` }} />
      ${snap !== undefined && html`<span class="dm-mark" style=${{ left: `${spot(snap)}%` }} />`}
      ${inline && html`<span class="dm-in">${text}</span>`}
    </div>`;
}

const Toggle = ({ on, icon, iconOn, label, onClick }) => html`
  <button class=${`dm-mute${on ? " on" : ""}`} aria-pressed=${on} onClick=${onClick}>
    <${Icon} name=${on ? iconOn : icon} size=${24} />${label}
  </button>`;

function MemberSheet({ w, id }) {
  const d = state.value.discord ?? {};
  const m = (d.members ?? []).find((x) => x.id === id);
  if (!m) return html`<div class="sheet-body"><h2 class="sheet-title">${t("discord.this_person_left_the_channel")}</h2></div>`;
  const self = m.id === d.user_id;
  return html`
    <div class="sheet-body dm">
      <div class="dm-head">
        <${Avatar} m=${m} size=${72} />
        <div>
          <h2 class="sheet-title">${m.name}</h2>
          <p class="dm-state">${t(m.deaf ? "discord.deafened" : m.mute ? "discord.mic_muted" : m.speaking ? "discord.speaking" : "discord.in_the_channel")}</p>
        </div>
      </div>
      ${
        self
          ? html`
          <div class="dm-pair">
            <${Toggle} on=${d.mute} icon="mic" iconOn="mic-off" label=${t(d.mute ? "discord.mic_muted" : "discord.mute_my_mic")} onClick=${() => guess(["discord", "mute"], !d.mute, run(w, "discord.mute"))} />
            <${Toggle} on=${d.deaf} icon="headphones" iconOn="headphones-off" label=${t(d.deaf ? "discord.deafened" : "discord.deafen_me")} onClick=${() => guess(["discord", "deaf"], !d.deaf, run(w, "discord.deafen"))} />
          </div>
          <${Level} label=${t("discord.my_mic_volume")} value=${d.input ?? 100} max=${100} onSet=${(v) => run(w, "discord.set_volume", { side: "input", value: v })} />
          <${Level} label=${t("discord.volume_of_what_i_hear")} value=${d.output ?? 100} max=${100} onSet=${(v) => run(w, "discord.set_volume", { side: "output", value: v })} />`
          : html`
          <${Level} label=${t("discord.their_volume_for_you")} value=${m.volume} max=${200} snap=${100} onSet=${(v) => run(w, "discord.user_volume", { user: m.id, volume: v })} />
          <${Toggle} on=${m.local_mute} icon="volume" iconOn="volume-off" label=${t(m.local_mute ? "discord.muted_for_you_tap_to_unmute" : "discord.mute_this_person_for_you")}
            onClick=${() => guess(["discord", "members", d.members.indexOf(m), "local_mute"], !m.local_mute, run(w, "discord.user_mute", { user: m.id, mute: !m.local_mute }))} />
          ${d.tuning && html`<${Level} label=${t("discord.balance")} value=${m.balance ?? 0} min=${-100} max=${100} snap=${0} format=${sides} onSet=${(v) => run(w, "discord.balance", { user: m.id, value: v })} />`}`
      }
      <button class="dm-mute" onClick=${() => run(w, "discord.open_call")}>
        <${Icon} name="discord" size=${24} />${t("discord.open_the_call_in_discord")}
      </button>
      <p class="dm-note">${t("discord.streams_and_cameras_play_in_discord")}</p>
    </div>`;
}

const quiet = (m) => m.mute || m.deaf || m.local_mute;

const Status = ({ m, size = 18 }) => html`
  ${m.local_mute ? html`<${Icon} name="volume-off" size=${size} />` : null}
  ${m.deaf ? html`<${Icon} name="headphones-off" size=${size} />` : m.mute ? html`<${Icon} name="mic-off" size=${size} />` : null}`;

const badge = (m) => (m.deaf ? "headphones-off" : m.mute ? "mic-off" : m.local_mute ? "volume-off" : null);

function Face({ m, size, name, onClick }) {
  return html`
    <button class=${`dv-face${m.speaking ? " speaking" : ""}${quiet(m) ? " quiet" : ""}`} aria-label=${m.name} onClick=${onClick}>
      <span class="dv-ring" style=${{ padding: `${Math.max(3, Math.min(6, Math.round(size * 0.03)))}px` }}><${Avatar} m=${m} size=${size} /></span>
      ${name && html`<span class="dv-face-name" style=${{ maxWidth: `${size + 12}px`, fontSize: `${name}px` }}>${m.name}</span>`}
    </button>`;
}

function Faces({ d, names, open, warn }) {
  const [ref, box] = useSize();
  const ts = box?.ts ?? 1;
  const name = (size) => label(size, ts, 0.12, 30);
  const { size, cols } = fit(d.members.length, box, {
    gap: 8,
    padW: 12,
    padH: 12,
    min: 40,
    max: 320,
    text: names ? (size) => Math.ceil(name(size) * 1.25) + 4 : undefined,
  });
  return html`
    <div class="dv dv-compact">
      ${warn}
      <div class="dv-faces" ref=${ref}>
        <div class="dv-face-set" style=${{ maxWidth: `${cols * (size + 12) + (cols - 1) * 8}px` }}>
          ${d.members.map((m) => html`<${Face} key=${m.id} m=${m} size=${size} name=${names && name(size)} onClick=${() => open(m)} />`)}
        </div>
      </div>
    </div>`;
}

function Grid({ d, open }) {
  const [ref, box] = useSize();
  const ts = box?.ts ?? 1;
  const name = (size) => label(size, ts, 0.11, 26);
  const { size, cols } = fit(d.members.length, box, { gap: 4, padW: 40, padH: 30, min: 56, max: 220, text: (size) => Math.ceil(name(size) * 1.25) });
  const mark = Math.round(Math.min(40, Math.max(24, size * 0.26)));
  return html`
    <ul class="dv-list" ref=${ref} style=${{ gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))` }}>
      ${d.members.map(
        (m) => html`
        <li key=${m.id}>
          <button class=${`dv-member${m.speaking ? " speaking" : ""}${quiet(m) ? " quiet" : ""}`} onClick=${() => open(m)}>
            <span class="dv-pic">
              <${Avatar} m=${m} size=${size} />
              ${badge(m) && html`<span class="dv-badge" style=${{ width: `${mark}px`, height: `${mark}px` }}><${Icon} name=${badge(m)} size=${Math.round(mark * 0.58)} /></span>`}
            </span>
            <span class="dv-who" style=${{ fontSize: `${name(size)}px` }}>${m.name}</span>
          </button>
        </li>`
      )}
    </ul>`;
}

function Spotlight({ d, open }) {
  const last = hooks.useRef(null);
  const talking = d.members.find((m) => m.speaking);
  if (talking) last.current = talking.id;
  const star = talking ?? d.members.find((m) => m.id === last.current) ?? d.members[0];
  if (!star) return null;
  const others = d.members.filter((m) => m !== star);
  return html`
    <div class="dv dv-spot">
      <button class=${`dv-star${star.speaking ? " speaking" : ""}`} onClick=${() => open(star)}>
        <${Avatar} m=${star} size=${0} />
        <span class="dv-star-text">
          <span class="dv-star-name">${star.name}</span>
          <span class="dv-star-state"><${Status} m=${star} size=${16} /><span>${d.channel}</span></span>
        </span>
      </button>
      ${
        others.length > 0 &&
        html`
        <div class="dv-row">${others.map((m) => html`<${Face} key=${m.id} m=${m} size=${36} onClick=${() => open(m)} />`)}</div>`
      }
    </div>`;
}

const PttWarning = ({ w, d }) =>
  d.ptt_nokey &&
  html`
  <button class="dv-warn" onClick=${() => !editing.value && run(w, "discord.ptt")}>
    <${Icon} name="alert" size=${18} />
    <span>${t("discord.push_to_talk_has_no_key")}</span>
    <b>${t("discord.use_voice_activity")}</b>
  </button>`;

function Voice({ w }) {
  const d = state.value.discord ?? { status: "connecting", members: [] };
  if (d.status !== "ready") return empty(MESSAGES[d.status] ?? MESSAGES.error);
  if (!d.channel) return empty(["discord.not_in_a_voice_channel", "discord.join_a_channel_and_it_will"]);
  const open = (m) => !editing.value && openSheet(MemberSheet, { w, id: m.id });
  const design = w.design || (w.compact ? "faces" : "list");
  const warn = html`<${PttWarning} w=${w} d=${d} />`;
  if (design === "spotlight") return html`<div class="dv-wrap"><${Spotlight} d=${d} open=${open} />${warn}</div>`;
  if (design === "faces") return html`<${Faces} d=${d} names=${w.names === true} open=${open} warn=${warn} />`;
  const grid = design === "grid";
  const details = w.details === true && [d.guild?.name, d.bitrate && `${Math.round(d.bitrate / 1000)} kbps`, d.ping != null && `${d.ping} ms`].filter(Boolean).join(" · ");
  return html`
    <div class=${`dv dv-design-${design}`}>
      ${warn}
      <div class="dv-head">
        ${details && d.guild?.icon ? html`<img class="dv-server" src=${d.guild.icon} alt="" />` : html`<${Icon} name="volume" size=${18} />`}
        <span class="dv-title">
          <span class="dv-name">${d.channel}</span>
          ${details && html`<span class="dv-details">${details}</span>`}
        </span>
        <span class="dv-count">${d.members.length}${d.limit > 0 && `/${d.limit}`}</span>
      </div>
      ${
        grid
          ? html`<${Grid} d=${d} open=${open} />`
          : html`<ul class="dv-list">
            ${d.members.map(
              (m) => html`
              <li key=${m.id}>
                <button class=${`dv-member${m.speaking ? " speaking" : ""}${quiet(m) ? " quiet" : ""}`} onClick=${() => open(m)}>
                  <${Avatar} m=${m} />
                  <span class="dv-who">${m.name}</span>
                  <span class="dv-icons"><${Status} m=${m} /></span>
                </button>
              </li>`
            )}
          </ul>`
      }
    </div>`;
}

const STAMP = /<t:(-?\d{1,12})(?::([tTdDfFR]))?>/g;
const UNITS = [
  ["year", 31536000],
  ["month", 2592000],
  ["week", 604800],
  ["day", 86400],
  ["hour", 3600],
  ["minute", 60],
  ["second", 1],
];
function stamp(seconds, style) {
  const d = new Date(seconds * 1000);
  if (Number.isNaN(d.getTime())) return null;
  const loc = locale();
  if (style === "R") {
    const diff = seconds - Date.now() / 1000;
    const [unit, size] = UNITS.find(([, s]) => Math.abs(diff) >= s) ?? UNITS[UNITS.length - 1];
    return new Intl.RelativeTimeFormat(loc, { numeric: "auto" }).format(Math.round(diff / size), unit);
  }
  const opts = {
    t: { timeStyle: "short" },
    T: { timeStyle: "medium" },
    d: { dateStyle: "short" },
    D: { dateStyle: "long" },
    F: { dateStyle: "full", timeStyle: "short" },
  }[style] ?? { dateStyle: "long", timeStyle: "short" };
  return d.toLocaleString(loc, opts);
}
const rich = (text) => (text || "").replace(STAMP, (all, s, style) => stamp(Number(s), style) ?? all);

const hour = (iso) => (iso ? new Date(iso).toLocaleTimeString(locale(), { hour: "2-digit", minute: "2-digit" }) : "");

function MediaSheet({ file }) {
  return html`
    <div class="dc-view">
      ${
        file.kind === "video"
          ? html`<video src=${file.url} poster=${file.preview} controls autoplay playsinline />`
          : html`<img src=${file.url || file.preview} alt=${file.name || ""} />`
      }
    </div>`;
}

function Attachments({ m }) {
  const open = (file) => !editing.value && openSheet(MediaSheet, { file });
  return html`
    ${(m.files ?? []).map((f) =>
      f.kind === "file"
        ? html`<span key=${f.url} class="dc-file"><${Icon} name="folder" size=${16} />${f.name}</span>`
        : html`
        <button key=${f.url} class=${`dc-media${f.sticker ? " dc-sticker" : ""}`} aria-label=${t(f.kind === "video" ? "discord.play_video_name" : "discord.view_image_name", { name: f.name })} onClick=${() => open(f)}>
          <img src=${f.preview} alt="" loading="lazy" />
          ${f.kind === "video" && html`<span class="dc-play"><${Icon} name="play" size=${22} /></span>`}
        </button>`
    )}
    ${(m.embeds ?? []).map(
      (e, i) => html`
      <div key=${i} class="dc-embed">
        <div class="dc-embed-text">
          ${e.site && html`<span class="dc-site">${e.site}</span>`}
          ${e.title && html`<span class="dc-embed-title">${e.title}</span>`}
          ${e.text && html`<span class="dc-embed-desc">${e.text}</span>`}
          ${(e.fields ?? []).map((f) => html`<span key=${f.name} class="dc-field"><b>${f.name}</b> ${f.value}</span>`)}
        </div>
        ${
          e.image &&
          html`
          <button class="dc-thumb" aria-label=${t("discord.view_image")} onClick=${() => open({ kind: "image", url: e.image, name: e.title })}>
            <img src=${e.image} alt="" loading="lazy" />
            ${e.video && html`<span class="dc-play"><${Icon} name="play" size=${18} /></span>`}
          </button>`
        }
      </div>`
    )}`;
}

function Poll({ poll }) {
  const total = poll.answers.reduce((n, a) => n + a.votes, 0);
  return html`
    <div class="dc-poll">
      <b>${poll.question}</b>
      ${poll.answers.map(
        (a, i) => html`
        <span key=${i} class="dc-answer">
          <i style=${{ width: `${total ? (a.votes / total) * 100 : 0}%` }} /><span>${a.text}</span><span>${a.votes}</span>
        </span>`
      )}
    </div>`;
}

const Game = ({ m, reply }) => html`
  <div class="dc-game">
    ${m.game.icon ? html`<img src=${m.game.icon} alt="" />` : html`<${Icon} name="gamepad" size=${26} />`}
    <span><b>${m.game.name || t("discord.a_game")}</b><small>${t("discord.game_invite")}</small></span>
    <button onClick=${() => !editing.value && reply(m)}>${t("discord.answer_in_discord")}</button>
  </div>`;

const Extra = ({ m, media, reply }) => html`
  ${m.game && html`<${Game} m=${m} reply=${reply} />`}
  ${m.poll && html`<${Poll} poll=${m.poll} />`}
  ${media && html`<${Attachments} m=${m} />`}
  ${
    m.reactions?.length > 0 &&
    html`
    <span class="dc-reactions">
      ${m.reactions.map(
        (r) => html`
        <span key=${r.image ?? r.emoji} class=${`dc-reaction${r.me ? " on" : ""}`}>${r.image ? html`<img src=${r.image} alt=${r.emoji} />` : r.emoji}<b>${r.count}</b></span>`
      )}
    </span>`
  }`;

const Author = ({ m }) => html`<span class="dc-author" style=${m.color ? { "--name": m.color } : null}>${m.author}</span>`;
const Time = ({ m }) => html`
  <span class="dc-time">${m.pinned && html`<${Icon} name="bookmark" size=${13} />`}${m.edited && html`<span>${t("discord.edited")}</span>`}${hour(m.time)}</span>`;

const MINUTES = 5 * 60 * 1000;
const follows = (m, prev) => prev && prev.author === m.author && new Date(m.time) - new Date(prev.time) < MINUTES;

function Message({ m, prev, design, media, reply }) {
  const extra = html`<div class="dc-extra"><${Extra} m=${m} media=${media} reply=${reply} /></div>`;
  if (design === "compact") {
    return html`
      <li class=${`dc-msg dc-line${m.mention ? " dc-mentioned" : ""}`}>
        <${Time} m=${m} />
        <span class="dc-text"><${Author} m=${m} /> ${rich(m.text)}</span>
        ${extra}
      </li>`;
  }
  if (design === "cozy") {
    const same = follows(m, prev);
    return html`
      <li class=${`dc-msg dc-cozy${same ? " same" : ""}${m.mention ? " dc-mentioned" : ""}`}>
        ${same ? html`<span />` : html`<${Avatar} m=${{ avatar: m.avatar, name: m.author }} size=${36} />`}
        <div class="dc-body">
          ${!same && html`<div class="dc-meta"><${Author} m=${m} /><${Time} m=${m} /></div>`}
          ${m.text && html`<span class="dc-text">${rich(m.text)}</span>`}
          ${extra}
        </div>
      </li>`;
  }
  return html`
    <li class=${`dc-msg${m.mention ? " dc-mentioned" : ""}`}>
      <${Author} m=${m} />
      <${Time} m=${m} />
      ${m.text && html`<span class="dc-text">${rich(m.text)}</span>`}
      ${extra}
    </li>`;
}

function Latest({ m, media, reply }) {
  return html`
    <div class="dc-latest">
      <div class="dc-meta">
        <${Avatar} m=${{ avatar: m.avatar, name: m.author }} size=${28} />
        <${Author} m=${m} />
        <${Time} m=${m} />
      </div>
      ${m.text && html`<p class="dc-big">${rich(m.text)}</p>`}
      <div class="dc-extra"><${Extra} m=${m} media=${media} reply=${reply} /></div>
    </div>`;
}

function Page({ chat, media, design, reply }) {
  const list = hooks.useRef(null);
  const count = chat?.messages?.length ?? 0;
  hooks.useEffect(() => {
    if (list.current) list.current.scrollTop = list.current.scrollHeight;
  }, [count, design]);
  const body = !chat
    ? html`<p class="dc-none">${t("discord.loading_channel")}</p>`
    : chat.hidden
      ? html`<p class="dc-none">${t("discord.hidden_on_view_only")}</p>`
      : chat.error && !count
        ? html`<p class="dc-none">${chat.error}</p>`
        : !count
          ? html`<p class="dc-none">${t("discord.no_recent_messages_in_this_channel")}</p>`
          : design === "latest"
            ? html`<${Latest} m=${chat.messages[count - 1]} media=${media} reply=${reply} />`
            : html`<ul class="dc-list" ref=${list}>
            ${chat.messages.map((m, i) => html`<${Message} key=${m.id} m=${m} prev=${chat.messages[i - 1]} design=${design} media=${media} reply=${reply} />`)}
          </ul>`;
  return html`<div class="dc-page">${body}</div>`;
}

const reduced = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

// Discord ids grow with time: the longer one is newer, then the larger
const newer = (a, b) => !!a && (!b || (a.length === b.length ? a > b : a.length > b.length));

function useSeen(id) {
  const key = `discord.seen.${id}`;
  const [seen, setSeen] = hooks.useState(() => {
    try {
      return JSON.parse(localStorage.getItem(key)) || {};
    } catch {
      return {};
    }
  });
  const mark = (changes) => {
    const next = { ...seen };
    let changed = false;
    for (const [cid, mid] of Object.entries(changes)) {
      if (mid && newer(mid, next[cid])) {
        next[cid] = mid;
        changed = true;
      }
    }
    if (!changed) return;
    setSeen(next);
    try {
      localStorage.setItem(key, JSON.stringify(next));
    } catch {
      /* private mode: kept for this session */
    }
  };
  return [seen, mark];
}

const badgeOf = (chat, seen) => (!chat ? null : chat.mention && newer(chat.mention, seen) ? "mention" : chat.latest && newer(chat.latest, seen) ? "unread" : null);

function Channel({ w }) {
  const d = state.value.discord ?? { status: "connecting" };
  const chats = state.value.discord_chat ?? {};
  const call = w.call === true && d.channel_id ? [{ value: d.channel_id, label: d.channel, call: true }] : [];
  const followed = [...call, ...(w.channels ?? []), ...(w.channel ? [{ value: w.channel, label: "" }] : [])].filter((c, i, all) => all.findIndex((x) => x.value === c.value) === i);
  const many = followed.length > 1;
  const named = new Set(followed.map((c) => c.group).filter(Boolean)).size > 1;
  const [current, setCurrent] = hooks.useState(0);
  const at = Math.max(0, Math.min(current, followed.length - 1));
  const [seen, mark] = useSeen(w.id);
  const track = hooks.useRef(null);
  const tabs = hooks.useRef(null);
  const now = hooks.useRef(0);
  const touched = hooks.useRef(0);
  now.current = at;

  const go = (i) => track.current?.scrollTo({ left: i * track.current.clientWidth, behavior: reduced() ? "auto" : "smooth" });
  const seenAt = (e) => {
    const i = Math.round(e.currentTarget.scrollLeft / (e.currentTarget.clientWidth || 1));
    if (i !== now.current) setCurrent(i);
  };
  hooks.useEffect(() => {
    const el = tabs.current,
      tab = el?.children[at];
    if (tab) el.scrollTo({ left: tab.offsetLeft - (el.clientWidth - tab.offsetWidth) / 2, behavior: reduced() ? "auto" : "smooth" });
  }, [at]);
  hooks.useEffect(() => {
    if (w.rotate !== true || followed.length < 2) return;
    const every = Math.max(3, Number(w.every) || 10) * 1000;
    const timer = setInterval(() => {
      if (editing.value || document.hidden || Date.now() - touched.current < every) return;
      go((now.current + 1) % followed.length);
    }, every);
    return () => clearInterval(timer);
  }, [w.rotate, w.every, followed.length]);
  const shown = followed[at]?.value;
  const newest = (cid) => {
    const list = chats[cid]?.messages;
    return list?.length ? list[list.length - 1].id : null;
  };
  const marks = {};
  if (shown && !editing.value && !document.hidden) marks[shown] = newest(shown);
  for (const c of followed) if (seen[c.value] === undefined && newest(c.value)) marks[c.value] = newest(c.value);
  const markKey = JSON.stringify(marks);
  hooks.useEffect(() => {
    mark(marks);
  }, [markKey]);

  if (d.status !== "ready") return empty(MESSAGES[d.status] ?? MESSAGES.error);
  if (!followed.length) {
    return empty(
      w.call === true ? ["discord.not_in_a_voice_channel", "discord.the_chat_of_your_call_shows_here"] : ["discord.no_channels_followed", "discord.pick_a_server_and_channels_in"]
    );
  }
  if (!d.messages) {
    return empty(
      (d.declined ?? []).includes("messages.read")
        ? ["discord.discord_refused_access_to_messages", "discord.turn_the_setting_off_and_on"]
        : ["discord.waiting_to_read_messages", "discord.accept_discords_request_on_the_pc"]
    );
  }
  const touch = () => (touched.current = Date.now());
  const openHere = () => !editing.value && shown && run(w, "discord.open_channel", { channel: shown });
  return html`
    <div class="dc" onPointerDown=${touch} onWheel=${touch} onKeyDown=${touch}>
      <div class=${`dc-bar${many ? "" : " one"}`}>
        <div class="dc-tabs" role="tablist" ref=${tabs}>
          ${followed.map((c, i) => {
            const flag = i === at ? null : badgeOf(chats[c.value], seen[c.value]);
            return html`
              <button key=${c.value} role="tab" aria-selected=${i === at} class=${`dc-tab${i === at ? " on" : ""}`} onClick=${() => go(i)}
                aria-label=${flag ? t(flag === "mention" ? "discord.name_mentions_you" : "discord.name_new_messages", { name: chats[c.value]?.name || c.label || t("discord.channel_text_2") }) : null}>
                ${
                  c.call
                    ? html`<${Icon} name="volume" size=${16} />`
                    : chats[c.value]?.private
                      ? html`<${Avatar} m=${{ avatar: chats[c.value].avatar, name: chats[c.value].name || c.label }} size=${20} />`
                      : html`<i class="dc-hash">#</i>`
                }
                <span class="dc-label"><b>${chats[c.value]?.name || c.label || t("discord.channel_text_2")}</b>${named && c.group && html`<small>${c.group}</small>`}</span>
                ${flag && html`<i class=${`dc-badge dc-${flag}`}>${flag === "mention" ? "@" : ""}</i>`}
              </button>`;
          })}
        </div>
        <button class="dc-open" aria-label=${t("discord.open_in_discord")} onClick=${openHere}><${Icon} name="discord" size=${18} /></button>
      </div>
      ${w.topic === true && chats[shown]?.topic && html`<p class="dc-topic">${chats[shown].topic}</p>`}
      <div class=${`dc-track${many ? "" : " one"}`} ref=${track} onScroll=${seenAt} data-noswipe=${many ? "" : null}>
        ${followed.map(
          (c) => html`<${Page} key=${c.value} chat=${chats[c.value]} media=${w.media !== false} design=${w.design || "list"}
          reply=${(m) => run(w, "discord.open_message", { guild: chats[c.value]?.guild_id ?? "", channel: c.value, message: m.id })} />`
        )}
      </div>
    </div>`;
}

const DAY = 86400000;
function when(iso) {
  const at = iso ? new Date(iso) : null;
  if (!at || Number.isNaN(at.getTime())) return "";
  const today = new Date();
  if (at.toDateString() === today.toDateString()) return hour(iso);
  return at.toLocaleDateString(locale(), today - at < 6 * DAY ? { weekday: "short" } : { day: "numeric", month: "short" });
}

function gist(m) {
  if (!m) return "";
  const what = m.game
    ? t("discord.game_invite")
    : m.poll
      ? m.poll.question
      : rich(m.text) || (m.files?.[0]?.kind === "image" ? t("discord.sent_a_picture") : m.files?.length ? m.files[0].name : (m.embeds?.[0]?.title ?? ""));
  return m.self ? t("discord.you_said", { text: what }) : what;
}

function ConversationSheet({ w, id, note }) {
  const d = state.value.discord ?? {};
  const known = (state.value.discord_chat ?? {})[id];
  const [error, setError] = hooks.useState("");
  const box = hooks.useRef(null);
  hooks.useEffect(() => {
    const peek = () => !box.current?.closest("[inert], [aria-hidden=true]") && !document.hidden && act(w, "peek", { channel: id });
    peek();
    const timer = setInterval(peek, 20000);
    return () => clearInterval(timer);
  }, [id]);
  const chat = known?.messages?.length
    ? known
    : { ...known, error: null, messages: note?.body ? [{ id: note.message, author: note.title, text: note.body, time: note.time }] : [] };
  const name = known?.name ? `${known.private ? "" : "#"}${known.name}` : (note?.title ?? t("discord.direct_messages"));
  const calling = (known?.call ?? []).filter((m) => m.id !== d.user_id);
  const go = async (what, params) => setError(await act(w, what, { channel: id, ...params }));
  const reply = (m) => go("open_message", { guild: known?.guild_id ?? note?.guild ?? "", message: m?.id ?? "" });
  return html`
    <div class="sheet-body dq" ref=${box}>
      <div class="dq-head">
        <${Avatar} m=${{ avatar: known?.avatar, name: name.replace("#", "") }} size=${48} />
        <div>
          <h2 class="sheet-title">${name}</h2>
          ${calling.length > 0 && html`<p class="dm-state">${t("discord.names_in_call", { names: calling.map((m) => m.name).join(", ") })}</p>`}
        </div>
      </div>
      <${Page} chat=${known || note ? chat : null} media design="cozy" reply=${reply} />
      ${error && html`<p class="dq-error" role="alert">${error}</p>`}
      <div class="dq-keys">
        <button class="dm-mute" onClick=${() => reply(chat.messages[chat.messages.length - 1])}><${Icon} name="discord" size=${24} />${t("discord.open_in_discord")}</button>
        ${
          calling.length > 0 &&
          d.channel_id !== id &&
          html`
          <button class="dm-mute on" onClick=${() => go("join")}><${Icon} name="headphones" size=${24} />${t("discord.join_the_call")}</button>`
        }
      </div>
    </div>`;
}

function Dms({ w }) {
  const d = state.value.discord ?? { status: "connecting" };
  const chats = state.value.discord_chat ?? {};
  const list = state.value.discord_dms ?? [];
  const [seen, mark] = useSeen(w.id);
  const lastOf = (id) => chats[id]?.messages?.[chats[id].messages.length - 1];
  const first = {};
  for (const c of list) if (seen[c.id] === undefined && lastOf(c.id)) first[c.id] = lastOf(c.id).id;
  const firstKey = JSON.stringify(first);
  hooks.useEffect(() => {
    mark(first);
  }, [firstKey]);
  if (d.status !== "ready") return empty(MESSAGES[d.status] ?? MESSAGES.error);
  if (access.value === "view") return empty(["discord.direct_messages", "discord.hidden_on_view_only"]);
  if (!d.messages) {
    return empty(
      (d.declined ?? []).includes("messages.read")
        ? ["discord.discord_refused_access_to_messages", "discord.turn_the_setting_off_and_on"]
        : ["discord.waiting_to_read_messages", "discord.accept_discords_request_on_the_pc"]
    );
  }
  if (!list.length) return empty(["discord.no_conversations_yet", "discord.a_conversation_shows_up_when"]);
  const pinned = (w.pinned ?? []).map((c) => c.value);
  const names = Object.fromEntries((w.pinned ?? []).map((c) => [c.value, c.label !== c.value && c.label]));
  const rank = (c) => (pinned.includes(c.id) ? pinned.indexOf(c.id) : pinned.length);
  const rows = [...list].sort((a, b) => rank(a) - rank(b) || (newer(lastOf(a.id)?.id ?? a.last, lastOf(b.id)?.id ?? b.last) ? -1 : 1));
  const open = (c) => {
    if (editing.value) return;
    if (lastOf(c.id)) mark({ [c.id]: lastOf(c.id).id });
    openFresh(ConversationSheet, { w, id: c.id });
  };
  return html`
    <div class="dd">
      ${rows.map((c) => {
        const chat = chats[c.id],
          last = lastOf(c.id);
        const name = chat?.name || c.name || names[c.id] || t("discord.conversation");
        const unread = last && !last.self && badgeOf(chat, seen[c.id]);
        const calling = chat?.call?.length > 0;
        return html`
          <button key=${c.id} class=${`dd-row${unread ? " unread" : ""}`} onClick=${() => open(c)} aria-label=${unread ? t("discord.name_new_messages", { name }) : name}>
            <span class="dd-face">
              ${
                chat?.avatar || c.avatar || !(chat?.group ?? c.group)
                  ? html`<${Avatar} m=${{ avatar: chat?.avatar || c.avatar, name }} size=${40} />`
                  : html`<span class="dv-avatar dv-initial dd-group"><${Icon} name="group" size=${20} /></span>`
              }
              ${unread && html`<i class="dd-dot" />`}
            </span>
            <span class="dd-text">
              <span class="dd-name">${name}</span>
              ${
                calling
                  ? html`<span class="dd-last dd-call"><${Icon} name="headphones" size=${15} /><span>${t("discord.call_in_progress")}</span></span>`
                  : w.preview !== false && last && html`<span class="dd-last">${gist(last)}</span>`
              }
            </span>
            <span class="dd-time">${when(last?.time)}</span>
          </button>`;
      })}
    </div>`;
}

const Program = ({ p, busy, onPick }) => {
  const [failed, setFailed] = hooks.useState(false);
  return html`
    <button class=${`dp-key${busy === p.value ? " on" : ""}`} disabled=${busy !== null} aria-busy=${busy === p.value} onClick=${onPick}>
      ${failed ? html`<${Icon} name="app" size=${28} />` : html`<img src=${`/p/discord/program_icon?process=${encodeURIComponent(p.value)}`} alt="" onError=${() => setFailed(true)} />`}
      <span>${p.label}</span>
    </button>`;
};

function ShareSheet({ step: first, pass }) {
  const d = state.value.discord ?? {};
  const [step, setStep] = hooks.useState(first);
  const [programs, setPrograms] = hooks.useState(null);
  const [busy, setBusy] = hooks.useState(null);
  const [error, setError] = hooks.useState("");
  hooks.useEffect(() => {
    if (first === "ask")
      fetch("/p/discord/programs")
        .then((r) => (r.ok ? r.json() : []))
        .then(setPrograms, () => setPrograms([]));
  }, []);
  const send = async (key, params, next) => {
    if (busy !== null) return;
    setBusy(key);
    const problem = await act(null, "screenshare", { ...params, key: pass });
    if (key === "stop" && !problem) return closeSheet();
    setBusy(null);
    setError(problem);
    if (!problem) setStep(next);
  };
  const failed = error && html`<p class="dq-error" role="alert">${error}</p>`;
  if ((d.sharing && busy === null) || busy === "stop") {
    return html`
      <div class="sheet-body dp dp-now">
        <span class="dp-sign"><${Icon} name="monitor" size=${44} /></span>
        <h2 class="sheet-title">${d.sharing_app ? t("discord.you_are_sharing_name", { name: d.sharing_app }) : t("discord.you_are_sharing_your_screen")}</h2>
        ${failed}
        <button class="dm-mute on" onClick=${() => send("stop", { source: "screen" })}><${Icon} name="stop" size=${22} />${t("discord.stop_sharing")}</button>
      </div>`;
  }
  if (step === "pc") {
    return html`
      <div class="sheet-body dp dp-now">
        <span class="dp-sign"><${Icon} name="monitor" size=${44} /></span>
        <h2 class="sheet-title">${t("discord.finish_on_the_pc")}</h2>
        <p class="dp-text">${t("discord.finish_on_the_pc_text")}</p>
      </div>`;
  }
  return html`
    <div class="sheet-body dp">
      <h2 class="sheet-title">${t("discord.what_do_you_want_to_share")}</h2>
      ${failed}
      <div class="dp-cols">
        <section>
          <h3>${t("discord.share_screen_or_window")}</h3>
          <button class=${`dp-screen${busy === "screen" ? " on" : ""}`} disabled=${busy !== null} onClick=${() => send("screen", { source: "screen" }, "pc")}>
            <${Icon} name="monitor" size=${40} /><span>${t("discord.choose_on_the_pc")}</span>
          </button>
          <p>${t("discord.share_screen_sound")}</p>
        </section>
        <section class="dp-programs">
          <h3>${t("discord.share_a_program")}</h3>
          <div class="dp-grid" aria-busy=${programs === null}>
            ${
              programs === null
                ? html`<p class="dc-none">${t("discord.looking_for_programs")}</p>`
                : !programs.length
                  ? html`<p class="dc-none">${t("discord.no_program_open")}</p>`
                  : programs.map((p) => html`<${Program} key=${p.value} p=${p} busy=${busy} onPick=${() => send(p.value, { source: "program", program: p.value }, "pc")} />`)
            }
          </div>
          <p>${t("discord.share_program_sound")}</p>
        </section>
      </div>
    </div>`;
}

const TUNING_OFF = ["discord.tuning_is_off", "discord.turn_tuning_on"];

function Tuning({ w }) {
  const d = state.value.discord ?? { status: "connecting" };
  if (d.status !== "ready") return empty(MESSAGES[d.status] ?? MESSAGES.error);
  if (!d.tuning) return empty(TUNING_OFF);
  const set = (key, value) => !editing.value && guess(["discord", key], value, run(w, "discord.tune", { key, value }));
  const mode = (ptt, icon, text) => html`
    <button role="radio" aria-checked=${d.ptt === ptt} class=${`dt-key${d.ptt === ptt ? " on" : ""}`} onClick=${() => !editing.value && d.ptt !== ptt && guess(["discord", "ptt"], ptt, run(w, "discord.ptt"))}>
      <${Icon} name=${icon} size=${20} /><span>${text}</span>
    </button>`;
  const option = (key, text) => html`
    <button aria-pressed=${!!d[key]} class=${`dt-key${d[key] ? " on" : ""}`} onClick=${() => set(key, !d[key])}><span>${text}</span></button>`;
  return html`
    <div class="dt">
      <div class="dt-pair" role="radiogroup" aria-label=${t("discord.mic_opens")}>
        ${mode(false, "mic-wave", t("discord.voice_activity"))}
        ${mode(true, "keyboard", t("discord.push_to_talk"))}
      </div>
      ${
        d.ptt
          ? html`<${Level} inline label=${t("discord.release_delay")} value=${d.delay ?? 20} max=${2000} format=${(v) => `${v} ms`} onSet=${(v) => set("delay", v)} />`
          : html`
          ${option("auto_threshold", t("discord.automatic_sensitivity"))}
          ${!d.auto_threshold && html`<${Level} inline label=${t("discord.opens_above")} value=${d.threshold ?? -60} min=${-100} max=${0} format=${(v) => `${v} dB`} onSet=${(v) => set("threshold", v)} />`}`
      }
      <div class="dt-options">
        ${option("noise_suppression", t("discord.noise_suppression"))}
        ${option("echo_cancellation", t("discord.echo_cancellation"))}
        ${option("automatic_gain_control", t("discord.automatic_gain_control"))}
        ${option("silence_warning", t("discord.silence_warning"))}
        ${option("qos", t("discord.network_priority"))}
      </div>
    </div>`;
}

function Mixer({ w }) {
  const d = state.value.discord ?? { status: "connecting" };
  if (d.status !== "ready") return empty(MESSAGES[d.status] ?? MESSAGES.error);
  if (!d.tuning) return empty(TUNING_OFF);
  if (!d.channel) return empty(["discord.not_in_a_voice_channel", "discord.join_a_channel_and_it_will"]);
  const people = (d.members ?? []).filter((m) => m.id !== d.user_id);
  if (!people.length) return empty(["discord.nobody_else_here", "discord.people_show_up_when_they_join"]);
  return html`
    <ul class="dx">
      ${people.map(
        (m) => html`
        <li key=${m.id}>
          <span class=${`dv-ring${m.speaking ? " speaking" : ""}`}><${Avatar} m=${m} size=${36} /></span>
          <span class="dv-who">${m.name}</span>
          <button class=${`dx-mute${m.local_mute ? " on" : ""}`} aria-pressed=${m.local_mute} aria-label=${t(m.local_mute ? "discord.muted_for_you_tap_to_unmute" : "discord.mute_this_person_for_you")}
            onClick=${() => !editing.value && guess(["discord", "members", d.members.indexOf(m), "local_mute"], !m.local_mute, run(w, "discord.user_mute", { user: m.id, mute: !m.local_mute }))}>
            <${Icon} name=${m.local_mute ? "volume-off" : "volume"} size=${20} />
          </button>
          <div class="dx-levels">
            <${Level} inline label=${t("discord.volume")} value=${m.volume} max=${200} snap=${100} onSet=${(v) => run(w, "discord.user_volume", { user: m.id, volume: v })} />
            ${w.balance !== false && html`<${Level} inline label=${t("discord.balance")} value=${m.balance ?? 0} min=${-100} max=${100} snap=${0} format=${sides} onSet=${(v) => run(w, "discord.balance", { user: m.id, value: v })} />`}
          </div>
        </li>`
      )}
    </ul>`;
}

const Stack = ({ members, max = 4 }) => html`
  <span class="dx-stack">
    ${members.slice(0, max).map((m) => html`<span key=${m.id} class=${`dx-dot${m.speaking ? " speaking" : ""}`}><${Avatar} m=${m} size=${0} /></span>`)}
    ${members.length > max && html`<span class="dx-dot dx-more">+${members.length - max}</span>`}
  </span>`;

function Controls({ w }) {
  const d = state.value.discord ?? { status: "connecting", members: [] };
  if (d.status !== "ready") return empty(MESSAGES[d.status] ?? MESSAGES.error);
  const go = (what) => !editing.value && run(w, what);
  const key = ({ on, icon, label, what }) => html`
    <button class=${`dk-key${on ? " on" : ""}`} aria-pressed=${on === undefined ? null : on} onClick=${() => go(what)}>
      <${Icon} name=${icon} size=${26} /><span>${label}</span>
    </button>`;
  return html`
    <div class="dk">
      <div class="dk-head">
        <span class="dk-name">${d.channel ?? t("discord.not_in_a_voice_channel")}</span>
        ${d.channel && html`<${Stack} members=${d.members ?? []} />`}
      </div>
      <div class="dk-keys">
        ${key({ on: d.mute, icon: d.mute ? "mic-off" : "mic", label: t(d.mute ? "discord.mic_muted" : "discord.mute_text"), what: "discord.mute" })}
        ${key({ on: d.deaf, icon: d.deaf ? "headphones-off" : "headphones", label: t(d.deaf ? "discord.deafened" : "discord.deafen_text"), what: "discord.deafen" })}
        ${w.camera && key({ on: !!d.camera, icon: "webcam", label: t("discord.camera"), what: "discord.camera" })}
        ${w.share && key({ on: !!d.sharing, icon: "monitor", label: t(d.sharing ? "discord.stop_sharing" : "discord.share_screen"), what: "discord.screenshare" })}
        ${d.channel && key({ icon: "phone-off", label: t("discord.leave_voice"), what: "discord.leave" })}
      </div>
    </div>`;
}

function Lobby({ w }) {
  const d = state.value.discord ?? { status: "connecting" };
  if (d.status !== "ready") return empty(MESSAGES[d.status] ?? MESSAGES.error);
  if (!w.guild) return empty(["discord.no_server_picked", "discord.pick_a_server_in_the_editor"]);
  const rooms = (state.value.discord_lobby ?? {})[w.guild];
  if (!rooms) return empty(["discord.loading_voice_channels", ""]);
  const pinned = (w.favorites ?? []).slice(0, 30).map((c) => c.value);
  const rank = (r) => (pinned.includes(r.id) ? pinned.indexOf(r.id) : pinned.length);
  const ordered = pinned.length ? [...rooms].sort((a, b) => rank(a) - rank(b)) : rooms;
  const shown = w.hide_empty ? ordered.filter((r) => r.members.length || r.id === d.channel_id || pinned.includes(r.id)) : ordered;
  if (!shown.length) return empty(["discord.nobody_in_voice", "discord.voice_channels_with_people_show_up_here"]);
  const join = (r) => !editing.value && r.id !== d.channel_id && run(w, "discord.join", { channel: r.id });
  return html`
    <div class="dl">
      ${shown.map((r) => {
        const here = r.id === d.channel_id;
        return html`
          <button key=${r.id} class=${`dl-key${here ? " on" : ""}${r.members.length ? "" : " idle"}`} aria-pressed=${here} onClick=${() => join(r)}
            aria-label=${t(here ? "discord.you_are_in_name" : "discord.join_name", { name: r.name })}>
            <span class="dl-name">${r.name}</span>
            <span class="dl-foot">
              <${Stack} members=${r.members} />
              ${r.members.length > 0 && html`<span class="dl-count">${r.members.length}${r.limit > 0 && `/${r.limit}`}</span>`}
            </span>
          </button>`;
      })}
    </div>`;
}

function Soundboard({ w }) {
  const d = state.value.discord ?? { status: "connecting" };
  const board = state.value.discord_sounds ?? null;
  const [busy, setBusy] = hooks.useState(null);
  if (d.status !== "ready") return empty(MESSAGES[d.status] ?? MESSAGES.error);
  if (!d.channel_id) return empty(["discord.not_in_a_voice_channel", "discord.join_a_channel_to_play_sounds"]);
  if (!board) return empty(["discord.loading_sounds", ""]);
  if (board.error && !board.sounds.length) return empty(["discord.soundboard_unavailable", board.error]);
  const picked = (w.sounds ?? []).map((s) => s.value);
  const rank = (s) => (picked.length ? picked.indexOf(s.key) : !s.guild ? 0 : s.guild === d.guild_id ? 1 : 2);
  const list = board.sounds.filter((s) => !picked.length || picked.includes(s.key)).sort((a, b) => rank(a) - rank(b));
  if (!list.length) return empty(["discord.no_sounds", "discord.pick_sounds_in_the_editor"]);
  const play = async (s) => {
    if (editing.value || busy) return;
    setBusy(s.key);
    try {
      await run(w, "discord.play_sound", { sound: s.key });
    } finally {
      setTimeout(() => setBusy(null), 600);
    }
  };
  return html`
    <div class="ds">
      ${list.map(
        (s) => html`
        <${Key} key=${s.key} label=${s.name} class=${`ds-key${busy === s.key ? " busy" : ""}`} active=${busy === s.key} onPress=${() => play(s)}>
          <span class="ds-emoji">${s.emoji || html`<${Icon} name="music" size=${22} />`}</span>
          <span class="ds-name">${s.name}</span>
        </${Key}>`
      )}
    </div>`;
}

registerWidget("discord.voice", Voice);
registerWidget("discord.soundboard", Soundboard);
registerWidget("discord.controls", Controls);
registerWidget("discord.lobby", Lobby);
registerWidget("discord.channel", Channel);
registerWidget("discord.dms", Dms);
registerWidget("discord.tuning", Tuning);
registerWidget("discord.mixer", Mixer);
registerOpener("discord", (p) => (p.share ? openFresh(ShareSheet, { step: p.share, pass: p.key }) : openFresh(ConversationSheet, { id: p.channel, note: p })));
