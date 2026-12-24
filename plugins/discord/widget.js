const { html, hooks, live: state = window.DashHub.state, editing, registerWidget, Icon, run, guess, openSheet, t, locale, Empty, Key } = window.DashHub;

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
    let lo = 0, hi = Math.max(0, Math.floor(room));
    while (lo < hi) {
      const mid = Math.ceil((lo + hi) / 2);
      if (mid + text(mid) <= room) lo = mid; else hi = mid - 1;
    }
    return lo;
  };
  let best = { size: 0, cols: 1, off: Infinity };
  for (let cols = 1; cols <= n; cols++) {
    const rows = Math.ceil(n / cols);
    const size = Math.min(max, Math.floor((box.width - gap * (cols - 1)) / cols - padW), tallest((box.height - gap * (rows - 1)) / rows - padH));
    const off = Math.abs(Math.log((cols * (size + padW) / (rows * (size + padH + text(size)))) / (box.width / box.height)));
    if (size > best.size || (size === best.size && off < best.off)) best = { size, cols, off };
  }
  if (best.size < min) return { size: min, cols: Math.max(1, Math.floor((box.width + gap) / (min + padW + gap))) };
  return { size: best.size, cols: best.cols };
}

const label = (size, ts, ratio, top) => Math.round(Math.min(top, Math.max(13, size * ratio)) * ts);

function Level({ value, max, snap, label, onSet }) {
  const [drag, setDrag] = hooks.useState(null);
  const shown = drag ?? value;
  const at = (e) => {
    const r = e.currentTarget.getBoundingClientRect();
    const v = Math.round(Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)) * max);
    return snap !== undefined && Math.abs(v - snap) <= max * 0.03 ? snap : v; 
  };
  return html`
    <div class="dm-row"><span class="dm-label">${label}</span><span class="dm-value">${shown} %</span></div>
    <div class="dm-slider" role="slider" aria-label=${label} aria-valuemin="0" aria-valuemax=${max} aria-valuenow=${shown}
      onPointerDown=${(e) => { e.currentTarget.setPointerCapture(e.pointerId); setDrag(at(e)); }}
      onPointerMove=${(e) => drag !== null && setDrag(at(e))}
      onPointerUp=${(e) => { if (drag === null) return; onSet(at(e)); setTimeout(() => setDrag(null), 700); }}
      onPointerCancel=${() => setDrag(null)}>
      <span class="dm-fill" style=${{ width: `${(shown / max) * 100}%` }} />
      ${snap !== undefined && html`<span class="dm-mark" style=${{ left: `${(snap / max) * 100}%` }} />`}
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
      ${self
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
            onClick=${() => guess(["discord", "members", d.members.indexOf(m), "local_mute"], !m.local_mute, run(w, "discord.user_mute", { user: m.id, mute: !m.local_mute }))} />`}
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
    gap: 8, padW: 12, padH: 12, min: 40, max: 320, text: names ? (size) => Math.ceil(name(size) * 1.25) + 4 : undefined,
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
      ${d.members.map((m) => html`
        <li key=${m.id}>
          <button class=${`dv-member${m.speaking ? " speaking" : ""}${quiet(m) ? " quiet" : ""}`} onClick=${() => open(m)}>
            <span class="dv-pic">
              <${Avatar} m=${m} size=${size} />
              ${badge(m) && html`<span class="dv-badge" style=${{ width: `${mark}px`, height: `${mark}px` }}><${Icon} name=${badge(m)} size=${Math.round(mark * 0.58)} /></span>`}
            </span>
            <span class="dv-who" style=${{ fontSize: `${name(size)}px` }}>${m.name}</span>
          </button>
        </li>`)}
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
      ${others.length > 0 && html`
        <div class="dv-row">${others.map((m) => html`<${Face} key=${m.id} m=${m} size=${36} onClick=${() => open(m)} />`)}</div>`}
    </div>`;
}

const PttWarning = ({ w, d }) => d.ptt_nokey && html`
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
  return html`
    <div class=${`dv dv-design-${design}`}>
      ${warn}
      <div class="dv-head">
        <${Icon} name="volume" size=${18} />
        <span class="dv-name">${d.channel}</span>
        <span class="dv-count">${d.members.length}</span>
      </div>
      ${grid
        ? html`<${Grid} d=${d} open=${open} />`
        : html`<ul class="dv-list">
            ${d.members.map((m) => html`
              <li key=${m.id}>
                <button class=${`dv-member${m.speaking ? " speaking" : ""}${quiet(m) ? " quiet" : ""}`} onClick=${() => open(m)}>
                  <${Avatar} m=${m} />
                  <span class="dv-who">${m.name}</span>
                  <span class="dv-icons"><${Status} m=${m} /></span>
                </button>
              </li>`)}
          </ul>`}
    </div>`;
}

const STAMP = /<t:(-?\d{1,12})(?::([tTdDfFR]))?>/g;
const UNITS = [["year", 31536000], ["month", 2592000], ["week", 604800], ["day", 86400], ["hour", 3600], ["minute", 60], ["second", 1]];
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
    t: { timeStyle: "short" }, T: { timeStyle: "medium" }, d: { dateStyle: "short" }, D: { dateStyle: "long" },
    F: { dateStyle: "full", timeStyle: "short" },
  }[style] ?? { dateStyle: "long", timeStyle: "short" };
  return d.toLocaleString(loc, opts);
}
const rich = (text) => (text || "").replace(STAMP, (all, s, style) => stamp(Number(s), style) ?? all);

const hour = (iso) => (iso ? new Date(iso).toLocaleTimeString(locale(), { hour: "2-digit", minute: "2-digit" }) : "");

function MediaSheet({ file }) {
  return html`
    <div class="dc-view">
      ${file.kind === "video"
        ? html`<video src=${file.url} poster=${file.preview} controls autoplay playsinline />`
        : html`<img src=${file.url || file.preview} alt=${file.name || ""} />`}
    </div>`;
}

function Attachments({ m }) {
  const open = (file) => !editing.value && openSheet(MediaSheet, { file });
  return html`
    ${(m.files ?? []).map((f) => f.kind === "file"
      ? html`<span key=${f.url} class="dc-file"><${Icon} name="folder" size=${16} />${f.name}</span>`
      : html`
        <button key=${f.url} class="dc-media" aria-label=${t(f.kind === "video" ? "discord.play_video_name" : "discord.view_image_name", { name: f.name })} onClick=${() => open(f)}>
          <img src=${f.preview} alt="" loading="lazy" />
          ${f.kind === "video" && html`<span class="dc-play"><${Icon} name="play" size=${22} /></span>`}
        </button>`)}
    ${(m.embeds ?? []).map((e, i) => html`
      <div key=${i} class="dc-embed">
        <div class="dc-embed-text">
          ${e.site && html`<span class="dc-site">${e.site}</span>`}
          ${e.title && html`<span class="dc-embed-title">${e.title}</span>`}
          ${e.text && html`<span class="dc-embed-desc">${e.text}</span>`}
          ${(e.fields ?? []).map((f) => html`<span key=${f.name} class="dc-field"><b>${f.name}</b> ${f.value}</span>`)}
        </div>
        ${e.image && html`
          <button class="dc-thumb" aria-label=${t("discord.view_image")} onClick=${() => open({ kind: "image", url: e.image, name: e.title })}>
            <img src=${e.image} alt="" loading="lazy" />
            ${e.video && html`<span class="dc-play"><${Icon} name="play" size=${18} /></span>`}
          </button>`}
      </div>`)}`;
}

const MINUTES = 5 * 60 * 1000;
const follows = (m, prev) => prev && prev.author === m.author && new Date(m.time) - new Date(prev.time) < MINUTES;

function Message({ m, prev, design, media }) {
  const extra = media && html`<div class="dc-extra"><${Attachments} m=${m} /></div>`;
  if (design === "compact") {
    return html`
      <li class=${`dc-msg dc-line${m.mention ? " dc-mentioned" : ""}`}>
        <span class="dc-time">${hour(m.time)}</span>
        <span class="dc-text"><b class="dc-author">${m.author}</b> ${rich(m.text)}</span>
        ${extra}
      </li>`;
  }
  if (design === "cozy") {
    const same = follows(m, prev);
    return html`
      <li class=${`dc-msg dc-cozy${same ? " same" : ""}${m.mention ? " dc-mentioned" : ""}`}>
        ${same ? html`<span />` : html`<${Avatar} m=${{ avatar: m.avatar, name: m.author }} size=${36} />`}
        <div class="dc-body">
          ${!same && html`<div class="dc-meta"><span class="dc-author">${m.author}</span><span class="dc-time">${hour(m.time)}</span></div>`}
          ${m.text && html`<span class="dc-text">${rich(m.text)}</span>`}
          ${extra}
        </div>
      </li>`;
  }
  return html`
    <li class=${`dc-msg${m.mention ? " dc-mentioned" : ""}`}>
      <span class="dc-author">${m.author}</span>
      <span class="dc-time">${hour(m.time)}</span>
      ${m.text && html`<span class="dc-text">${rich(m.text)}</span>`}
      ${extra}
    </li>`;
}

function Latest({ m, media }) {
  return html`
    <div class="dc-latest">
      <div class="dc-meta">
        <${Avatar} m=${{ avatar: m.avatar, name: m.author }} size=${28} />
        <span class="dc-author">${m.author}</span>
        <span class="dc-time">${hour(m.time)}</span>
      </div>
      ${m.text && html`<p class="dc-big">${rich(m.text)}</p>`}
      ${media && html`<div class="dc-extra"><${Attachments} m=${m} /></div>`}
    </div>`;
}

function Page({ chat, media, design }) {
  const list = hooks.useRef(null);
  const count = chat?.messages?.length ?? 0;
  hooks.useEffect(() => {
    if (list.current) list.current.scrollTop = list.current.scrollHeight;
  }, [count, design]);
  const body = !chat
    ? html`<p class="dc-none">${t("discord.loading_channel")}</p>`
    : chat.error && !count
      ? html`<p class="dc-none">${chat.error}</p>`
    : !count
      ? html`<p class="dc-none">${t("discord.no_recent_messages_in_this_channel")}</p>`
      : design === "latest"
        ? html`<${Latest} m=${chat.messages[count - 1]} media=${media} />`
        : html`<ul class="dc-list" ref=${list}>
            ${chat.messages.map((m, i) => html`<${Message} key=${m.id} m=${m} prev=${chat.messages[i - 1]} design=${design} media=${media} />`)}
          </ul>`;
  return html`<div class="dc-page">${body}</div>`;
}

const reduced = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

// Discord ids grow with time: the longer one is newer, then the larger
const newer = (a, b) => !!a && (!b || (a.length === b.length ? a > b : a.length > b.length));

function useSeen(id) {
  const key = `discord.seen.${id}`;
  const [seen, setSeen] = hooks.useState(() => {
    try { return JSON.parse(localStorage.getItem(key)) || {}; } catch { return {}; }
  });
  const mark = (changes) => {
    const next = { ...seen };
    let changed = false;
    for (const [cid, mid] of Object.entries(changes)) {
      if (mid && newer(mid, next[cid])) { next[cid] = mid; changed = true; }
    }
    if (!changed) return;
    setSeen(next);
    try { localStorage.setItem(key, JSON.stringify(next)); } catch { /* private mode: kept for this session */ }
  };
  return [seen, mark];
}

const badgeOf = (chat, seen) => !chat ? null
  : chat.mention && newer(chat.mention, seen) ? "mention"
    : chat.latest && newer(chat.latest, seen) ? "unread" : null;

function Channel({ w }) {
  const d = state.value.discord ?? { status: "connecting" };
  const chats = state.value.discord_chat ?? {};
  const call = w.call === true && d.channel_id ? [{ value: d.channel_id, label: d.channel, call: true }] : [];
  const followed = [...call, ...(w.channels ?? []), ...(w.channel ? [{ value: w.channel, label: "" }] : [])]
    .filter((c, i, all) => all.findIndex((x) => x.value === c.value) === i);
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
    const el = tabs.current, tab = el?.children[at];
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
  const newest = (cid) => { const list = chats[cid]?.messages; return list?.length ? list[list.length - 1].id : null; };
  const marks = {};
  if (shown && !editing.value && !document.hidden) marks[shown] = newest(shown);
  for (const c of followed) if (seen[c.value] === undefined && newest(c.value)) marks[c.value] = newest(c.value);
  const markKey = JSON.stringify(marks);
  hooks.useEffect(() => { mark(marks); }, [markKey]);

  if (d.status !== "ready") return empty(MESSAGES[d.status] ?? MESSAGES.error);
  if (!followed.length) {
    return empty(w.call === true ? ["discord.not_in_a_voice_channel", "discord.the_chat_of_your_call_shows_here"] : ["discord.no_channels_followed", "discord.pick_a_server_and_channels_in"]);
  }
  if (!d.messages) {
    return empty((d.declined ?? []).includes("messages.read")
      ? ["discord.discord_refused_access_to_messages", "discord.turn_the_setting_off_and_on"]
      : ["discord.waiting_to_read_messages", "discord.accept_discords_request_on_the_pc"]);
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
                ${c.call ? html`<${Icon} name="volume" size=${16} />` : html`<i class="dc-hash">#</i>`}
                <span class="dc-label"><b>${chats[c.value]?.name || c.label || t("discord.channel_text_2")}</b>${named && c.group && html`<small>${c.group}</small>`}</span>
                ${flag && html`<i class=${`dc-badge dc-${flag}`}>${flag === "mention" ? "@" : ""}</i>`}
              </button>`;
          })}
        </div>
        <button class="dc-open" aria-label=${t("discord.open_in_discord")} onClick=${openHere}><${Icon} name="discord" size=${18} /></button>
      </div>
      <div class=${`dc-track${many ? "" : " one"}`} ref=${track} onScroll=${seenAt} data-noswipe=${many ? "" : null}>
        ${followed.map((c) => html`<${Page} key=${c.value} chat=${chats[c.value]} media=${w.media !== false} design=${w.design || "list"} />`)}
      </div>
    </div>`;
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
        ${w.share && key({ on: !!d.sharing, icon: "monitor", label: t("discord.share_screen"), what: "discord.screenshare" })}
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
              ${r.members.length > 0 && html`<span class="dl-count">${r.members.length}</span>`}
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
    try { await run(w, "discord.play_sound", { sound: s.key }); } finally { setTimeout(() => setBusy(null), 600); }
  };
  return html`
    <div class="ds">
      ${list.map((s) => html`
        <${Key} key=${s.key} label=${s.name} class=${`ds-key${busy === s.key ? " busy" : ""}`} active=${busy === s.key} onPress=${() => play(s)}>
          <span class="ds-emoji">${s.emoji || html`<${Icon} name="music" size=${22} />`}</span>
          <span class="ds-name">${s.name}</span>
        </${Key}>`)}
    </div>`;
}

registerWidget("discord.voice", Voice);
registerWidget("discord.soundboard", Soundboard);
registerWidget("discord.controls", Controls);
registerWidget("discord.lobby", Lobby);
registerWidget("discord.channel", Channel);
