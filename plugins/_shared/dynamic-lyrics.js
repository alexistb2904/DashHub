const clamp = (x, min = 0, max = 1) => Math.min(max, Math.max(min, x));
const SPLITS = ["diagonal", "columns", "answer"];
const WORD_GAP = 0.38;
const ACCENTS = ["outline", "stamp", "cut", "stack", "hollow", "fold", "duotone", "neon", "glitch"];
const ACCENT_WEIGHTS = {
  soft: [4, 1, 1, 1, 7, 3, 7, 6, 0.2],
  balanced: [4, 3, 3, 3, 4, 4, 4, 3, 1],
  rhythm: [2, 3, 8, 5, 1, 5, 2, 3, 5],
  strong: [1, 6, 6, 6, 1, 4, 2, 2, 4],
};
const SPLIT_WEIGHTS = [3, 3, 3];
const AUDIO_CHARACTERS = { burst: "strong", pulse: "rhythm", hush: "soft", deep: "soft" };
const GENRES = [
  [/metal|punk|hardcore|hard rock/, { punch: 1.5, pump: 1.1, lean: "strong" }],
  [/rap|hip.?hop|trap|drill|grime|reggaeton/, { punch: 1.25, pump: 1.1, lean: "rhythm" }],
  [/dance|electro|house|techno|trance|disco|dubstep/, { punch: 0.95, pump: 1.5, lean: "rhythm" }],
  [/rock/, { punch: 1.25, pump: 1, lean: "strong" }],
  [/classical|jazz|folk|acoustic|ambient|singer|soul|blues|chanson|film/, { punch: 0.5, pump: 0.5, lean: "soft" }],
];
const POP = { punch: 1, pump: 1, lean: "balanced" };
const liveAccents = new WeakMap();
const liveTones = new WeakMap();
const DIRECTION = /\[[^\]]*\]/;
const canonical = (text) =>
  text
    .normalize("NFKC")
    .toLowerCase()
    .replace(/[^\p{L}\p{N}]+/gu, " ")
    .trim();
const hash = (text) => {
  let value = 2166136261;
  for (let i = 0; i < text.length; i++) value = Math.imul(value ^ text.charCodeAt(i), 16777619);
  return value >>> 0;
};

function weightedPick(options, weights, seed, previous) {
  seed = Math.imul(seed ^ (seed >>> 16), 0x7feb352d);
  seed = Math.imul(seed ^ (seed >>> 15), 0x846ca68b);
  const fraction = ((seed ^ (seed >>> 16)) >>> 0) / 4294967296;
  const weight = (i) => (options[i] === previous ? weights[i] * 0.18 : weights[i]);
  let draw = fraction * weights.reduce((sum, _, i) => sum + weight(i), 0);
  for (let i = 0; i < options.length - 1; i++) {
    draw -= weight(i);
    if (draw < 0) return options[i];
  }
  return options[options.length - 1];
}

export function pickAccent(seed, character, previous) {
  return weightedPick(ACCENTS, ACCENT_WEIGHTS[character], seed, previous);
}

// Japanese and Chinese have no spaces: without this a whole line is one word. A short ending in hiragana stays with the word before it.
function spaced(text) {
  if (/\s/.test(text.trim()) || !/[\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}]/u.test(text) || !globalThis.Intl?.Segmenter) return text;
  return [...new Intl.Segmenter(undefined, { granularity: "word" }).segment(text)].reduce(
    (out, { segment, isWordLike }) => out + (out && isWordLike && !/^\p{Script=Hiragana}{1,2}$/u.test(segment) ? " " : "") + segment,
    ""
  );
}

// Without word timing, a word lasts as long as its syllables, and a comma is a breath.
function estimate(text, start, end) {
  const parts = text.match(/\S+\s*/gu) ?? [];
  const sung = parts.map((part) => part.trim().length * 0.5 + 2 * Math.max(1, part.match(/[aeiouyà-æè-ïò-öø-üœаеёиоуыэюяіїє]+/giu)?.length ?? part.trim().length / 3));
  const breaths = parts.map((part, i) => (i < parts.length - 1 && /[,;:.!?…]\s*$/u.test(part) ? 1.5 : 0));
  const unit = (end - start) / [...sung, ...breaths].reduce((sum, value) => sum + value, 0);
  let at = start;
  return parts.map((part, i) => {
    const word = [at, at + sung[i] * unit, part];
    at = word[1] + breaths[i] * unit;
    return word;
  });
}

// What the text itself says of the voice. A stage direction only counts in square brackets, sung words can be in parentheses.
function toneOf(text, capitals) {
  if (/\[[^\]]*(?:whisper|chuchot|susurr|sussurr|flüster|fluister|szept|fısıl|viske|шеп)[^\]]*\]|\b(?:sh{2,}|psst+|chut+)\b/iu.test(text)) return "whisper";
  if (/\[[^\]]*(?:scream|shout|yell|cri[ée]|grit|schrei|крич)[^\]]*\]|!{2,}/iu.test(text)) return "shout";
  const letters = text.replace(/[^\p{Lu}\p{Ll}]/gu, "");
  return !capitals && letters.length > 3 && letters === letters.toUpperCase() ? "shout" : "";
}

// "let it go, let it go" and "run run run": where each round starts, when rounds make up the whole line.
export function roundsOf(keys) {
  for (let period = 1; period <= keys.length / 2; period++) {
    if (keys.every((key, i) => key && key === keys[i % period]) && (period > 1 || keys.length > 2)) {
      return Array.from({ length: Math.ceil(keys.length / period) }, (_, i) => i * period);
    }
  }
  return null;
}

function wordsOf(text, timed, start, end, explicit, whole) {
  const lanes = [[], []];
  const open = [null, null];
  let depth = 0;
  // With "whole line" on, a line without word timing is not spread over guessed times: every word comes in with the line.
  const together = whole && !timed.length ? Math.min(end, start + 0.2) : 0;
  let parts = timed.length ? timed : together ? (text.match(/\S+\s*/gu) ?? []).map((part) => [start, together, part]) : estimate(text, start, end);
  if (
    !explicit &&
    timed.length &&
    text.replace(/\s/g, "") ===
      timed
        .map((part) => part[2])
        .join("")
        .replace(/\s/g, "")
  ) {
    let length = 0;
    const boundaries = new Set((text.match(/\S+/gu) ?? []).map((part) => (length += part.length)));
    length = 0;
    parts = timed.map((part) => {
      length += part[2].replace(/\s/g, "").length;
      return boundaries.has(length) && !/\s$/.test(part[2]) ? [part[0], part[1], part[2] + " ", part[3]] : part;
    });
  }
  parts.forEach(([first, last, value, backing], i) => {
    if (!(last > first)) last = Math.max(first + 0.075, parts[i + 1]?.[0] ?? end);
    const tokens = value.match(explicit ? /\S+|\s+/gu : /[()]|[^\s()]+|\s+/gu) ?? [];
    const units = tokens.reduce((sum, token) => sum + (/\s/.test(token) || (!explicit && /^[()]$/.test(token)) ? 0 : token.length), 0);
    let at = first;
    for (const token of tokens) {
      if (/\s/.test(token)) {
        open.fill(null);
        continue;
      }
      if (!explicit && /^[()]$/.test(token)) {
        depth = Math.max(0, depth + (token === "(" ? 1 : -1));
        if (!depth || token === "(") open.fill(null);
        continue;
      }
      const lane = Number(Boolean(backing || depth));
      const until = at + ((last - first) * token.length) / units;
      let word = open[lane];
      if (!word || at - word.end > 0.24) {
        word = { text: "", start: at, end: until, syllables: [], repeat: 1 };
        lanes[lane].push(word);
      }
      word.text += token;
      word.end = Math.max(word.end, until);
      word.syllables.push({ start: at, end: until, endChar: word.text.length });
      open[lane] = word;
      at = until;
    }
  });
  return lanes;
}

function chorusPatterns(phrases) {
  const patterns = new Map();
  for (let length = 1; length <= 3; length++) {
    for (let i = 0; i + length <= phrases.length; i++) {
      const start = phrases[i].start;
      const section = phrases.slice(i, i + length);
      const key = section.map((phrase) => phrase.text).join("|");
      if (key.length < 5 || section.some((phrase, j) => j && phrase.start - section[j - 1].end > 3)) continue;
      const entries = patterns.get(key) ?? [];
      if (!entries.length || start - phrases[entries[entries.length - 1] + length - 1].end > 2) entries.push(i);
      patterns.set(key, entries);
    }
  }
  const refrain = new Map();
  for (const [key, entries] of patterns) {
    if (entries.length < 2) continue;
    key.split("|").forEach((_, offset) =>
      entries.forEach((start, occurrence) => {
        refrain.set(phrases[start + offset], { key, offset, occurrence });
      })
    );
  }
  return refrain;
}

function splitPoint(words) {
  const total = words.reduce((sum, word) => sum + word.text.length + 1, 0);
  let best = Infinity,
    used = 0,
    pivot = 1;
  for (let i = 1; i < words.length; i++) {
    const text = words[i - 1].text;
    used += text.length + 1;
    const balance = Math.abs(total - used * 2) - (/[,;:!?]$/.test(text) ? 5 : 0);
    if (balance < best) {
      best = balance;
      pivot = i;
    }
  }
  return pivot;
}

// Shares the words between rows so that the longest row is as short as it can be.
function balancedRows(advances, count) {
  const sums = advances.reduce((all, advance) => [...all, all[all.length - 1] + advance], [0]);
  const size = advances.length;
  let best = sums.map((sum) => [sum, []]);
  for (let row = 2; row <= count; row++) {
    best = best.map((_, end) => {
      let found = [Infinity, []];
      for (let cut = row - 1; cut < end; cut++) {
        const widest = Math.max(best[cut][0], sums[end] - sums[cut]);
        if (widest < found[0]) found = [widest, [...best[cut][1], cut]];
      }
      return found;
    });
  }
  const [widest, cuts] = best[size];
  return { widest, rows: [0, ...cuts].map((from, i) => ({ from, to: cuts[i] ?? size, size: 1 })) };
}

function biggestRows(advances, width, height, ideal) {
  let best = null;
  for (let count = 1; count <= Math.min(6, advances.length); count++) {
    const { widest, rows } = balancedRows(advances, count);
    const font = Math.min(ideal, width / widest, height / (count * 1.16));
    if (!best || font > best.font * 1.12) best = { font, rows };
  }
  return best;
}

// A poster: every row is as wide as the others, so a short row is set big. Tries each way to cut the line and keeps one that fills the widget.
export function posterLayout(advances, width, height, ideal, minimum, seed) {
  if (advances.length < 2 || advances.length > 10) return null;
  const found = [];
  for (let cuts = 0; cuts < 1 << (advances.length - 1); cuts++) {
    const rows = [];
    let from = 0,
      sum = 0;
    advances.forEach((advance, i) => {
      sum += advance;
      if (i < advances.length - 1 && !((cuts >> i) & 1)) return;
      rows.push({ from, to: i + 1, wide: sum - WORD_GAP });
      from = i + 1;
      sum = 0;
    });
    if (rows.length > 4) continue;
    const block = Math.min(width, height / rows.reduce((total, row) => total + 1.04 / row.wide, 0));
    const smallest = Math.min(ideal, ...rows.map((row) => block / row.wide));
    if (smallest < minimum) continue;
    rows.forEach((row) => (row.size = Math.min(ideal * 1.5, block / row.wide, smallest * 3) / smallest));
    const ink = rows.reduce((total, row) => total + row.wide * (row.size * smallest) ** 2, 0) / (width * height);
    found.push({ font: smallest, rows, score: ink + (smallest / height) * 1.4 });
  }
  if (!found.length) return null;
  const top = Math.max(...found.map((layout) => layout.score));
  const good = found.filter((layout) => layout.score > top * 0.9);
  const { font, rows } = good[seed % good.length];
  return { font, split: "", pages: [[0, advances.length]], rows };
}

export function layoutPhrase(advances, width, height, ideal, minimum, requestedSplit, pivot) {
  const total = advances.reduce((sum, advance) => sum + advance, 0);
  const longest = advances.reduce((max, advance) => Math.max(max, advance), 0);
  const maxFont = Math.min(ideal, width / longest, height / 1.24);
  const floor = Math.min(minimum, maxFont);
  const oneLine = Math.min(maxFont, width / total);
  const whole = [[0, advances.length]];
  if (oneLine >= floor) return { ...biggestRows(advances, width, height, ideal), split: "", pages: whole };

  function lineBreaks(font, room, from = 0, to = advances.length) {
    const breaks = [];
    let remaining = room;
    for (let i = from; i < to; i++) {
      const length = advances[i] * font;
      if (i > from && length > remaining) {
        breaks.push(i);
        remaining = room;
      }
      remaining -= length;
    }
    return breaks;
  }

  const rows = (font) => Math.max(1, Math.floor(height / (font * 1.24)));
  const breaks = lineBreaks(floor, width);
  const rowLimit = rows(floor);
  if (breaks.length + 1 > rowLimit) {
    const pages = [];
    let from = 0;
    for (let i = rowLimit - 1; i < breaks.length; i += rowLimit) {
      pages.push([from, breaks[i]]);
      from = breaks[i];
    }
    pages.push([from, advances.length]);
    return { font: floor, split: "", pages };
  }

  const fitsSplit = (font) => {
    const columns = requestedSplit === "columns";
    const room = columns ? width * 0.46 : width;
    if (longest * font > room) return false;
    const a = lineBreaks(font, room, 0, pivot).length + 1;
    const b = lineBreaks(font, room, pivot).length + 1;
    return (columns ? Math.max(a, b) : a + b) <= rows(font);
  };
  const split = requestedSplit && fitsSplit(floor) ? requestedSplit : "";
  const even = !split && biggestRows(advances, width, height, ideal);
  if (even && even.font >= floor) return { ...even, split, pages: whole };
  let low = floor,
    high = maxFont;
  for (let i = 0; i < 7; i++) {
    const mid = (low + high) / 2;
    if (split ? fitsSplit(mid) : lineBreaks(mid, width).length + 1 <= rows(mid)) low = mid;
    else high = mid;
  }
  return { font: low, split, pages: whole };
}

// The words on both sides of something round: a line crosses it from left to right, one or two short words keep to one side.
export function aroundLayout(advances, side, height, ideal, pivot, right) {
  const total = advances.reduce((sum, advance) => sum + advance, 0);
  const at = advances.length > 2 || (advances.length > 1 && total > 6.5) ? pivot : right ? 0 : advances.length;
  const halves = [advances.slice(0, at), advances.slice(at)].map((half) => (half.length ? biggestRows(half, side, height, ideal) : { font: Infinity, rows: [] }));
  return { font: Math.min(...halves.map((half) => half.font)), split: "around", pivot: at, pages: [[0, advances.length]], halves: halves.map((half) => half.rows) };
}

// The shortest silence, in seconds, that shows a note.
const PAUSE = 1.5;

export function planLyrics(data, whole = false) {
  const phrases = [];
  const explicit = Boolean(data.voices?.length);
  const genre = data.profile?.genre ?? "";
  const style = GENRES.find(([names]) => names.test(genre))?.[1] ?? POP;
  const entries = explicit ? data.voices : data.lines.map(([start, text, timed, duet]) => [start, null, text, timed, duet ? "duet" : "lead", null]);
  const ordered = entries.filter(([start, , text]) => Number.isFinite(start) && text?.replace(DIRECTION, "").trim()).sort((a, b) => a[0] - b[0]);
  const capitals = ordered.filter(([, , text]) => text === text.toUpperCase() && text !== text.toLowerCase()).length > ordered.length * 0.3;
  ordered.forEach(([start, end, raw, stamped = [], role, agent, declared], index) => {
    const tone = toneOf(raw, capitals && ordered.length > 1);
    const text = spaced(raw.replace(DIRECTION, "").trim());
    const timed = DIRECTION.test(raw) ? stamped.map((part) => [part[0], part[1], part[2].replace(DIRECTION, ""), ...part.slice(3)]).filter((part) => part[2].trim()) : stamped;
    const next = ordered[index + 1]?.[0] ?? start + 5;
    const fallback = start + clamp(0.65 + text.length * 0.094, 0.6, 4.8);
    end = Number.isFinite(end) && end > start ? end : Math.min(next > start ? next : fallback, fallback);
    const [main, back] = wordsOf(text, timed, start, end, role === "back" || declared === true, whole);
    [main, back].forEach((words, lane) => {
      if (!words.length) return;
      words.sort((a, b) => a.start - b.start);
      const before = lane || role === "back" ? words[0].start : Math.min(start, words[0].start);
      const finish = words.reduce((latest, word) => Math.max(latest, word.end), !lane && !timed.length ? end : 0);
      phrases.push({
        words,
        tone,
        start: before,
        end: finish,
        whole: whole && !timed.length,
        role: lane ? "back" : role,
        agent,
        text: canonical(words.map((word) => word.text).join(" ")),
      });
    });
  });

  const refrain = chorusPatterns(phrases.filter((phrase) => phrase.role === "lead"));
  const following = new Map();
  const splitStyles = new Map();
  const accentStyles = new Map();
  let lastSplit,
    lastAccent,
    lastZigzag = false;
  for (let i = phrases.length - 1; i >= 0; i--) {
    const phrase = phrases[i];
    const lane = phrase.role + "|" + (phrase.agent ?? "");
    phrase.next = following.get(lane);
    following.set(lane, phrase.start);
  }
  const paceOf = (phrase) => phrase.words.length / Math.max(0.25, phrase.end - phrase.start);
  const paces = phrases
    .filter((phrase) => phrase.role === "lead")
    .map(paceOf)
    .sort((a, b) => a - b);
  // Fast and slow are said of this song: in a rap nearly every line would be fast, in a ballad nearly every line slow.
  const usual = paces[paces.length >> 1] ?? 2.4;
  const fast = clamp(usual * 1.3, 2.7, 4.2),
    slow = clamp(usual * 0.65, 1, 1.9);
  const cues = [];
  let before = null;
  for (const phrase of phrases) {
    const identity = refrain.get(phrase);
    const pace = paceOf(phrase);
    const again = phrase.role === "lead" && before?.phrase.text === phrase.text && phrase.start - before.phrase.end < 4 ? before : null;
    const signature = again?.signature ?? hash(identity ? identity.key + "|" + identity.offset : phrase.text);
    const layout = identity ? "anthem" : pace > fast ? "rhythm" : pace < slow ? "drift" : phrase.words.length > 1 && signature % 2 ? "split" : "wave";
    let split = "";
    if (layout === "split" && phrase.role === "lead") {
      split = splitStyles.get(signature) ?? weightedPick(SPLITS, SPLIT_WEIGHTS, signature, lastSplit);
      splitStyles.set(signature, split);
      lastSplit = split;
    }
    const zigzag = layout === "rhythm" && phrase.role === "lead" && phrase.words.length <= 6 && !lastZigzag && signature % 4 === 0;
    if (phrase.role === "lead") lastZigzag = zigzag;
    const character = pace > fast ? "rhythm" : pace < slow ? "soft" : identity && pace > 2.4 ? "strong" : style.lean;
    const accent = accentStyles.get(signature) ?? pickAccent(signature, character, lastAccent);
    if (phrase.role !== "back") {
      accentStyles.set(signature, accent);
      lastAccent = accent;
    }
    let previous = "",
      repeat = 0;
    let previousEffect = accent;
    for (const [i, word] of phrase.words.entries()) {
      const key = canonical(word.text);
      repeat = key && key === previous ? repeat + 1 : 1;
      word.repeat = Math.min(3, repeat);
      word.seed = hash(signature + ":" + i + ":" + key);
      word.effect = repeat > 1 ? pickAccent(word.seed, character, previousEffect) : accent;
      previous = key;
      previousEffect = word.effect;
    }
    phrase.words.forEach((word, i, words) => {
      word.last = word.repeat > 1 && canonical(words[i + 1]?.text ?? "") !== canonical(word.text);
      word.held =
        (word.end - word.start >= 0.85 || (/(\p{L})\1{2}/u.test(word.text) && word.end - word.start >= 0.45)) &&
        /^[\p{Script=Latin}\p{Script=Cyrillic}\p{Script=Greek}'’!?,.…]{2,12}$/u.test(word.text);
      word.stutter = /^(\p{L}{1,2})-\1/iu.test(word.text);
      word.asks = /[?？]["'»)]*$/u.test(word.text);
      word.fades = /(?:…|\.{3})["'»)]*$/u.test(word.text);
      word.loud = /!$/.test(word.text) && word.end - word.start >= 0.2;
    });
    const rounds = roundsOf(phrase.words.map((word) => canonical(word.text)));
    const gap = (phrase.next ?? Infinity) - phrase.end;
    // A line stays until the next one, or leaves room for the note of a pause: the tile is never empty.
    const hold = gap <= 0 ? 0 : gap < PAUSE + 0.88 ? gap : 0.88;
    const { words, start, end: sungEnd, role, agent, whole: together } = phrase;
    const end = role === "back" ? Math.max(sungEnd + 0.32, start + Math.min(1.25, 0.76 + 0.09 * words.length)) : sungEnd + hold;
    cues.push({
      words,
      start,
      sungEnd,
      end: Math.max(start + 0.075, end),
      role,
      agent,
      signature,
      chorus: Boolean(identity),
      encore: Math.min(2, identity?.occurrence ?? 0),
      pace,
      layout,
      split,
      zigzag,
      pivot: split ? splitPoint(words) : words.length,
      middle: splitPoint(words),
      right: cues.length % 2 === 1,
      whole: together,
      tone: phrase.tone,
      rounds,
      turn:
        phrase.role === "lead" && before && phrase.start - before.phrase.end < 6
          ? pace > before.cue.pace * 1.7 && pace > usual
            ? "rush"
            : pace < before.cue.pace * 0.58
              ? "calm"
              : ""
          : "",
      streak: again ? again.cue.streak + 1 : 0,
      steady: Boolean(again),
    });
    if (again) again.cue.steady = true;
    if (role === "lead") before = { phrase, signature, cue: cues[cues.length - 1] };
  }

  // A voice keeps its place for as long as it is shown: moving it when another one enters makes the words jump.
  const voices = cues.filter((cue) => cue.role !== "back").sort((a, b) => a.start - b.start);
  const latest = {};
  for (const cue of voices) {
    const singing = latest.main;
    const answers = cue.role === "duet" && voices.some((other) => other.role === "lead" && other.start < cue.sungEnd && other.sungEnd > cue.start);
    const left = singing ? singing.sungEnd - cue.start : 0;
    const busy = left > 0.05 && (singing.agent !== cue.agent || singing.role !== cue.role || left > Math.min(0.8, (cue.sungEnd - cue.start) * 0.35));
    cue.place = answers || busy ? "partner" : "main";
    // Once another voice has taken its place, a finished line must not come back when that voice ends.
    const former = latest[cue.place];
    if (former) former.end = Math.min(former.end, Math.max(cue.start, former.sungEnd));
    latest[cue.place] = cue;
  }

  const events = cues
    .flatMap((cue) => [
      [cue.start, cue, true],
      [cue.end, cue, false],
    ])
    .sort((a, b) => a[0] - b[0]);
  const active = new Set(),
    timeline = [];
  const backingEnds = [-Infinity, -Infinity];
  for (const cue of cues.filter((cue) => cue.role === "back").sort((a, b) => a.start - b.start)) {
    let slot = cue.signature % 2;
    if (backingEnds[slot] > cue.start && backingEnds[1 - slot] < backingEnds[slot]) slot = 1 - slot;
    cue.slot = slot;
    backingEnds[slot] = Math.max(backingEnds[slot], cue.end);
  }
  for (let i = 0; i < events.length;) {
    const time = events[i][0];
    do {
      const [, cue, enters] = events[i++];
      if (enters) active.add(cue);
      else active.delete(cue);
    } while (events[i]?.[0] === time);
    const newest = (fits) => [...active].filter(fits).sort((a, b) => b.start - a.start)[0];
    const main = newest((cue) => cue.place === "main"),
      partner = newest((cue) => cue.place === "partner");
    const backing = [0, 1]
      .map((slot) => newest((cue) => cue.role === "back" && cue.slot === slot))
      .filter(Boolean)
      .sort((a, b) => a.start - b.start);
    if (main && partner) main.hasPartner = true;
    if (main && backing.length) main.hasBacking = true;
    timeline.push({ time, cues: [main, partner, ...backing].filter(Boolean) });
  }
  const breaks = [];
  let quiet = 0;
  for (const cue of [...cues].sort((a, b) => a.start - b.start)) {
    if (cue.start - quiet >= PAUSE) breaks.push({ start: quiet, end: cue.start });
    quiet = Math.max(quiet, cue.end);
  }
  if (cues.length) breaks.push({ start: quiet, end: quiet + 600 });
  return { cues, timeline, breaks, style, bpm: data.profile?.bpm ?? 0 };
}

const EMPTY = [];
export function compositionAt({ timeline }, pos) {
  let low = 0,
    high = timeline.length;
  while (low < high) {
    const mid = (low + high) >>> 1;
    if (timeline[mid].time <= pos) low = mid + 1;
    else high = mid;
  }
  return timeline[low - 1]?.cues ?? EMPTY;
}

function node(parent, className, tag = "span") {
  const el = document.createElement(tag);
  el.className = className;
  parent.appendChild(el);
  return el;
}

// Every movement is an animation handed to the browser once: it runs on the graphics chip, and no script runs while words move.
// What costs is each frame drawn, whatever moves in it, so nothing moves without end and the screen rests between two words.
function animate(el, frames, duration, since = 0, playing = true, easing = "linear") {
  const motion = el.animate?.(frames, { duration: Math.max(1, duration * 1000), fill: "both", easing }) ?? STILL;
  if (since > 0) motion.currentTime = Math.min(since, duration) * 1000;
  if (!playing) motion.pause();
  return motion;
}

// Moving a finished animation starts it again, even while the song is paused.
function seek(motion, seconds, playing) {
  motion.currentTime = Math.min(seconds * 1000, motion.effect.getTiming().duration);
  if (!playing) motion.pause();
}

// What a browser too old for animations gets: the words are in place, without moving.
const STILL = { pause() {}, play() {}, cancel() {}, playState: "idle", effect: { getTiming: () => ({ duration: 0 }) } };
const OUT = "cubic-bezier(.16,.84,.32,1)";
const SOFT = "cubic-bezier(.4,0,.3,1)";
const pose = (x, y, angle, scaleX, scaleY = scaleX) =>
  "translate(" + x.toFixed(3) + "em," + y.toFixed(3) + "em) rotate(" + angle.toFixed(2) + "deg) scale(" + scaleX.toFixed(3) + "," + scaleY.toFixed(3) + ")";

// How a word comes in, is held and comes to rest, as one list of frames. Distances are in em, so they follow the size of the word.
export function wordMotion(word, { index, count, ink, cue, back = false, half = 0, tone = "", energy = 0.5, punch = 1, slide = 0, faded = false }) {
  const duration = word.end - word.start;
  const side = index % 2 ? 1 : -1;
  const flip = cue.signature % 2 ? 1 : -1;
  const rest = cue.zigzag ? side * 0.14 : 0;
  const tilt = cue.zigzag ? side : back ? side * 3 : 0;
  let from = { x: 0, y: 0.34, angle: side * 3, scale: 0.86 },
    enter = 0.21,
    peak = 0.05 + (0.05 + energy * 0.08) * punch;
  if (cue.layout === "drift") [from, enter, peak] = [{ x: flip * 0.1, y: 0.22, angle: 0, scale: 0.97 }, 0.36, 0.025];
  else if (cue.layout === "rhythm") [from, enter] = [{ x: 0, y: side * 0.3, angle: 0, scale: 1.14 }, 0.12];
  else if (cue.layout === "anthem") [from, enter] = [{ x: flip * side * 0.3, y: 0.12, angle: 0, scale: 0.8 }, 0.19];
  if (half)
    from =
      cue.split === "answer"
        ? { x: 0, y: half > 0 ? 0.5 : -0.18, angle: 0, scale: 0.92 }
        : { x: half * (cue.split === "columns" ? 0.4 : 0.21), y: half * (cue.split === "columns" ? -0.13 : 0.3), angle: 0, scale: 0.94 };
  if (back) [from, enter, peak] = [{ x: 0, y: -0.26, angle: side * 3, scale: 0.92 }, 0.15, 0.04];
  if (slide) [from, enter] = [{ x: -slide, y: 0, angle: 0, scale: 1 }, 0.16];
  const shout = tone === "shout" || word.loud;
  if (tone === "whisper") [from, enter, peak] = [{ x: 0, y: 0.1, angle: 0, scale: 1.05 }, 0.5, 0];
  else if (shout) [from, enter, peak] = [{ x: 0, y: 0, angle: side * 2 * punch, scale: 1.25 + 0.25 * punch }, 0.13, 0.06 * punch];
  enter = Math.min(enter, Math.max(0.09, duration * 1.1));

  const held = clamp((duration - 0.55) / 2.1);
  const stretch = 1 + held * 0.2;
  // A word may lean on its neighbour, not cover it.
  const room = WORD_GAP * 0.33;
  const reach = Math.max(Math.abs(from.x) * 0.6, Math.abs(tilt) * 0.02 + (Math.max(peak, stretch - 1) * ink) / 2);
  const keep = count > 1 && !slide ? room / Math.max(room, reach) : 1;
  const wide = (scale) => 1 + (scale - 1) * keep;

  const end = Math.max(enter, duration, word.stutter ? enter * 0.55 + 0.2 : 0);
  const settles = held || faded || word.asks || word.fades;
  const total = end + (settles ? 0.28 : 0.001);
  const at = (seconds) => clamp(seconds / total);
  const lean = tilt * keep;
  const frames = [
    { offset: 0, opacity: 0, transform: pose(from.x * keep, rest + from.y, lean + from.angle * keep, shout ? from.scale : wide(from.scale), from.scale), easing: OUT },
    { offset: at(enter * 0.55), opacity: 1, transform: pose(0, rest, lean, wide(1 + peak), 1 + peak), easing: SOFT },
  ];
  if (tone === "whisper") {
    frames[0].filter = "blur(.12em)";
    frames[1] = { offset: at(enter * 0.7), opacity: 0.8, filter: "blur(0)", transform: pose(0, rest, lean, 1), easing: SOFT };
  }
  if (tone !== "whisper" && (word.stutter || (shout && enter + 0.24 < end))) {
    const reachX = word.stutter ? 0.09 : 0.035 * punch;
    for (let i = 1; i <= 4; i++)
      frames.push({
        offset: at(enter * 0.55 + i * 0.05),
        opacity: 1,
        transform: pose((i % 2 ? reachX : -reachX) * (1 - i / 5), rest, lean + (i % 2 ? 1 : -1) * (1 - i / 5), 1 + peak * (1 - i / 4)),
      });
  } else frames.push({ offset: at(enter), transform: pose(0, rest, lean, 1), easing: "linear" });
  const opacity = tone === "whisper" ? 0.8 : 1;
  if (held) frames.push({ offset: at(end), transform: pose(0, rest, lean, wide(stretch), 1 - held * 0.07), easing: SOFT });
  else if (settles) frames.push({ offset: at(end), transform: pose(0, rest, lean, 1), easing: SOFT });
  // A question ends on its toes, an unfinished sentence sinks.
  const [endY, endAngle] = word.asks ? [-0.07, -4 * keep] : word.fades ? [0.09, 2 * keep] : [0, 0];
  frames.push({ offset: 1, opacity: faded ? 0.42 : word.fades ? 0.6 : opacity, transform: pose(0, rest + endY, lean + endAngle, wide(1 + held * 0.06), 1) });
  for (const frame of frames.slice(1, -1)) frame.opacity ??= opacity;
  return { frames, total };
}

function laneIn(slot) {
  const el = node(slot.stage, "dy-lane dy-" + slot.kind);
  el.hidden = true;
  const lane = { slot, el, first: node(el, "dy-part"), second: node(el, "dy-part"), cue: null, words: [], shown: [], motions: [] };
  slot.lanes.push(lane);
  return lane;
}

function clearLane(lane) {
  for (const visual of lane.words) lift(visual);
  for (const motion of lane.motions) motion.cancel();
  lane.motions = [];
  lane.cue = lane.page = null;
  lane.shown = [];
  lane.leaving = false;
  lane.el.hidden = true;
  delete lane.el.dataset.ghost;
  lane.first.replaceChildren();
  lane.second.replaceChildren();
}

function lift(visual) {
  for (const motion of visual.motions) motion.cancel();
  visual.motions = [];
  visual.phase = 0;
  visual.element.dataset.phase = 0;
  visual.label.style.transform = "";
  visual.echo.hidden = true;
  delete visual.echo.dataset.kind;
  delete visual.element.dataset.effect;
}

function mount(stage, plan, latest) {
  stage.style.setProperty("--dy-word-gap", WORD_GAP + "em");
  const { style } = plan;
  const widths = new Map(),
    fits = new Map();
  const context = document.createElement("canvas").getContext("2d");
  const family = getComputedStyle(stage).fontFamily;
  const measure = (text, back, upper) => {
    const key = (back ? "back|" : upper ? "cap|" : "main|") + text;
    if (!widths.has(key)) {
      if (context) context.font = back ? "italic 700 100px Georgia" : "900 100px " + family;
      widths.set(key, context ? context.measureText(upper ? text.toUpperCase() : text).width / 100 : text.length * 0.62);
    }
    return widths.get(key);
  };
  const glows = ["low", "mid", "high"].map((band) => ({ el: node(stage, "dy-glow dy-glow-" + band, "canvas"), alpha: -1, scale: -1 }));
  const shock = node(stage, "dy-band");
  const band = node(shock, "dy-band");
  const ring = node(band, "dy-ring");
  const thump = node(stage, "dy-glow dy-glow-low", "canvas");
  const lights = [...glows.map((glow) => glow.el), thump];
  for (const light of lights) light.width = light.height = 48;
  let pulses = [];
  const slots = Object.fromEntries(["main", "partner", "back-top", "back-bottom"].map((kind) => [kind, { kind, stage: band, lanes: [], front: null }]));
  const pause = node(band, "dy-interlude");
  pause.innerHTML =
    '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M20 3V17C20 19.2091 18.2091 21 16 21C13.7909 21 12 19.2091 12 17C12 14.7909 13.7909 13 16 13C16.7286 13 17.4117 13.1948 18 13.5351V5H9V17C9 19.2091 7.20914 21 5 21C2.79086 21 1 19.2091 1 17C1 14.7909 2.79086 13 5 13C5.72857 13 6.41165 13.1948 7 13.5351V3H20ZM5 19C6.10457 19 7 18.1046 7 17C7 15.8954 6.10457 15 5 15C3.89543 15 3 15.8954 3 17C3 18.1046 3.89543 19 5 19ZM16 19C17.1046 19 18 18.1046 18 17C18 15.8954 17.1046 15 16 15C14.8954 15 14 15.8954 14 17C14 18.1046 14.8954 19 16 19Z"/></svg>';
  pause.hidden = true;
  const pauseMotions = [];
  for (const el of [...glows.map((glow) => glow.el), thump, ring, pause]) el.setAttribute("aria-hidden", "true");

  const mediaQuery = matchMedia("(prefers-reduced-motion: reduce)");
  const containers = [];
  for (let el = stage.parentElement; el; el = el.parentElement) {
    if (el.matches(".page, .sheet, [inert], [aria-hidden=true]")) containers.push(el);
  }
  const preview = Boolean(stage.closest(".lib-peek"));
  const track = stage.closest(".track");
  const sliding = () => Boolean(track?.classList.contains("moving"));
  let width = stage.clientWidth,
    height = stage.clientHeight,
    hole = 0;
  const makeRoom = () => {
    hole = latest.current.hole?.(width, height) ?? 0;
    stage.style.setProperty("--dy-hole", hole.toFixed(1) + "px");
  };
  makeRoom();
  let intersecting = false,
    releaseAudio = null,
    timer = 0,
    running = false,
    composition = null,
    lastPos = null,
    lastTime = 0,
    reduced = mediaQuery.matches,
    shownBreak = null;
  let sound = null,
    since = 0,
    mood = "",
    nextMood = "",
    moodAt = -Infinity,
    tone = "",
    whisper = 0,
    shout = 0,
    ringAt = 0,
    glowAt = 0,
    usual = 50;
  const clock = { period: 0, at: 0, strength: 0, cue: null };

  const hears = (time) => Boolean(sound && latest.current.withAudio && sound[0] === latest.current.key && time - sound[1] < 0.7);
  const energyOf = (cue) => (sound && hears(latest.current.now()) ? sound[3] / 100 : cue ? clamp((cue.pace - 0.7) / 4) * 0.65 + (cue.chorus ? 0.2 : 0) : 0);

  // A gradient as large as the widget is cut in many pieces that are all drawn again under each moving word. Stretched from 48 pixels, it is one.
  function paintLights() {
    for (const light of lights) {
      const { color } = getComputedStyle(light);
      const brush = light.color !== color && light.getContext("2d");
      if (!brush) continue;
      light.color = color;
      brush.clearRect(0, 0, 48, 48);
      const fade = brush.createRadialGradient(24, 24, 0, 24, 24, 24);
      brush.fillStyle = color;
      for (let i = 0; i <= 6; i++) fade.addColorStop(i / 6, "rgba(0,0,0," + (1 - i / 6) + ")");
      brush.fillRect(0, 0, 48, 48);
      brush.globalCompositeOperation = "destination-in";
      brush.fillStyle = fade;
      brush.fillRect(0, 0, 48, 48);
      brush.globalCompositeOperation = "source-over";
    }
  }

  function setMood(next) {
    if (mood !== next) stage.dataset.mood = mood = next;
  }

  function glow(energy, shares, time = 0.18) {
    const quiet = tone === "whisper" ? 0.45 : 1;
    glows.forEach((light, i) => {
      const alpha = clamp((0.1 + energy * shares[i] * [0.75, 0.55, 0.6][i]) * quiet);
      const scale = 0.9 + energy * shares[i] * 0.35;
      if (Math.abs(alpha - light.alpha) < 0.07 && Math.abs(scale - light.scale) < 0.07) return;
      light.alpha = alpha;
      light.scale = scale;
      light.el.style.transitionDuration = time + "s";
      light.el.style.opacity = alpha.toFixed(2);
      light.el.style.transform = "scale(" + (reduced ? 1 : scale).toFixed(2) + ")";
    });
  }

  // One blow, for a drop or a shout.
  function pulse(amount) {
    if (reduced || !running || sliding()) return;
    for (const motion of pulses) motion.cancel();
    pulses = [
      animate(
        shock,
        [
          { transform: "scale(1)", easing: SOFT },
          { offset: 0.3, transform: "scale(" + (1 + 0.022 * amount * style.pump).toFixed(4) + ")", easing: SOFT },
          { transform: "scale(1)" },
        ],
        0.28
      ),
    ];
  }

  // The beat is a single loop as long as a beat: the graphics chip repeats it, and the page only steps in when the tempo or the strength changes.
  const beat = { motions: [], period: 0, at: 0, amount: 0 };
  const BLOW = 0.28;
  function keepBeat() {
    const time = latest.current.now();
    const since = ({ at, period }) => (((time - at) % period) + period) % period;
    const amount = running && !reduced && clock.period > BLOW ? clock.strength * (0.35 + energyOf(slots.main.front?.cue) * 0.65) * style.pump : 0;
    if (beat.period) {
      const off = (((((clock.at - beat.at) / beat.period + 0.5) % 1) + 1) % 1) - 0.5;
      const same = amount > 0.15 && Math.abs(clock.period - beat.period) < beat.period * 0.012 && Math.abs(off * beat.period) < 0.035 && Math.abs(amount - beat.amount) < 0.3;
      // Only between two blows, in the old loop and in the new one: in the middle of one, the words would jump.
      if (same || (running && !reduced && (since(beat) < BLOW + 0.02 || (amount > 0.15 && since(clock) < BLOW + 0.02)))) return;
    }
    for (const motion of beat.motions.splice(0)) motion.cancel();
    beat.period = 0;
    if (amount <= 0.15) return;
    Object.assign(beat, { period: clock.period, at: clock.at, amount });
    const blow = (peak, low) => [
      { offset: 0, ...low, easing: SOFT },
      { offset: 0.09 / beat.period, ...peak, easing: SOFT },
      { offset: BLOW / beat.period, ...low },
      { offset: 1, ...low },
    ];
    beat.motions = [
      [band, blow({ transform: "scale(" + (1 + 0.022 * amount).toFixed(4) + ")" }, { transform: "scale(1)" })],
      [thump, blow({ opacity: Math.min(0.6, 0.4 * amount).toFixed(2), transform: "scale(1.15)" }, { opacity: 0, transform: "scale(1)" })],
    ].map(([el, frames]) => {
      const motion = el.animate?.(frames, { duration: beat.period * 1000, iterations: Infinity }) ?? STILL;
      motion.currentTime = since(beat) * 1000;
      return motion;
    });
  }

  function burst(time) {
    if (reduced || !running || time - ringAt < 4 || tone === "whisper" || slots.main.front?.fit.voice === "whisper") return;
    ringAt = time;
    animate(
      ring,
      [
        { opacity: 0.55 * Math.min(1, style.punch), transform: "translate(-50%,-50%) scale(.15)" },
        { opacity: 0, transform: "translate(-50%,-50%) scale(1.5)" },
      ],
      0.8,
      0,
      true,
      OUT
    );
  }

  function hear(values) {
    const { key, now, position } = latest.current;
    if (values[0] !== key || values[1] < since) return;
    sound = values;
    const [, stamp, , energy, low, mid, high, attack, tempo, swell, , sure, delta, , hush, loud, period, ago] = values;
    const cue = slots.main.front?.cue;
    // The beat already moves with the music. The light behind follows its mood, and rests in between: a light that always moves is a screen that always draws.
    if (stamp - glowAt > 1.2) {
      glowAt = stamp;
      glow((energy + swell * 0.3) / 130, [low / 100, mid / 100, high / 100], 0.45);
    }
    const drop = energy > 74 && attack > 40 && usual < 52;
    usual += (energy - usual) * 0.08;

    const next =
      energy + tempo * 0.2 + swell * 0.17 > 97
        ? "burst"
        : energy < 38 && attack < 40
          ? "hush"
          : low + (cue?.pace ?? 0) * 12 > 98
            ? "pulse"
            : high > 55
              ? "bright"
              : mid < 38
                ? "deep"
                : "lift";
    // Around a limit the mood would change with every sample, and the colors with it.
    if (next !== nextMood) nextMood = next;
    else if (next !== mood && stamp - moodAt > 0.6) {
      moodAt = stamp;
      setMood(next);
    }

    if (period && tempo > 25) {
      const length = period / 1000;
      const at = stamp - ago / 1000;
      const off = clock.period ? (((((at - clock.at) / length) % 1) + 1.5) % 1) - 0.5 : 1;
      clock.at = Math.abs(off) < 0.15 ? at - off * length * 0.5 : at;
      clock.period = length;
      clock.strength = tempo / 100;
    } else {
      clock.period = 0;
      if (attack > 55) pulse((attack / 100) * 0.7);
    }
    keepBeat();
    if (drop) {
      pulse(2.2);
      burst(now());
    }

    const at = position() - (now() - stamp);
    const word = cue && slots.main.front.shown.findIndex(({ start, end }) => start <= at && end >= at);
    if (cue && word >= 0) {
      whisper += (hush / 100 - whisper) * 0.3;
      shout += (loud / 100 - shout) * 0.3;
      const heard = tone === "whisper" ? whisper > 0.25 && tone : tone === "shout" ? shout > 0.25 && tone : "";
      tone = heard || (whisper > 0.5 ? "whisper" : shout > 0.5 ? "shout" : "");
      if (tone) liveTones.set(cue, tone);
      const visual = slots.main.front.words[word];
      // A held note that slides up or down takes its word with it.
      const { start, end } = slots.main.front.shown[word];
      if (visual.phase === 1 && !reduced && end - start > 0.5 && sure >= 68 && Math.abs(delta) > 4)
        visual.label.style.transform = "translateY(" + (clamp(delta / 24, -0.8, 1) * -0.18).toFixed(2) + "em)";
    }
  }

  // Without the sound of this computer, the tempo comes from the song's page and its place from the words around, which singers put on the beat.
  function guessBeat(cue) {
    if (clock.cue === cue || hears(latest.current.now())) return;
    clock.cue = cue;
    clock.period = 0;
    if (!plan.bpm || !cue) return;
    let period = 60 / plan.bpm;
    while (period < 0.32) period *= 2;
    let x = 0,
      y = 0,
      count = 0;
    for (const { start, end, words, role } of plan.cues) {
      if (role === "back" || end < cue.start - 8 || start > cue.end + 8) continue;
      for (const word of words) {
        const turn = (word.start / period) * 2 * Math.PI;
        x += Math.cos(turn);
        y += Math.sin(turn);
        count++;
      }
    }
    const strength = Math.hypot(x, y) / count;
    if (count < 5 || strength < 0.3) return;
    const offset = (Math.atan2(y, x) / 2 / Math.PI) * period;
    clock.period = period;
    clock.at = latest.current.now() - latest.current.position() + offset;
    clock.strength = strength;
  }

  const toneFor = (cue) => cue.tone || liveTones.get(cue) || "";

  // Where the words go is worked out once for a phrase and a widget size, then kept.
  function fitOf(cue, kind) {
    const key = cue;
    if (fits.has(key)) return fits.get(key);
    const back = kind.startsWith("back"),
      partner = kind === "partner";
    const voice = back || partner ? "" : toneFor(cue) || (tone && running ? tone : "");
    const upper = !back && !partner && (cue.layout === "anthem" || voice === "shout") && voice !== "whisper";
    const solo = !cue.hasPartner;
    const ideal = back ? Math.min(44, height * 0.13) : partner ? Math.min(60, height * 0.16) : Math.min(190, height * 0.4, width * 0.2) * (voice === "whisper" ? 0.62 : 1);
    const room = height * (back ? 0.2 : partner ? 0.22 : hole ? (solo && !cue.hasBacking ? 0.8 : 0.6) : !solo ? 0.42 : cue.hasBacking ? 0.5 : 0.8);
    const floor = clamp(ideal * 0.6, 9, back ? 24 : clamp(height * 0.12, 11, 24));
    const wide = width * (back || partner ? 0.71 : 0.76);
    // A word sung again and again grows from one time to the next.
    const run = cue.rounds && cue.rounds.length === cue.words.length;
    const sizes = cue.words.map((_, i) => (run && !back ? 0.6 + (0.4 * i) / (cue.words.length - 1) : 1));
    const ink = cue.words.map((word) => measure(word.text, back, upper) + (voice === "whisper" ? word.text.length * 0.05 : 0));
    const advance = ink.map((value, i) => (value + WORD_GAP) * sizes[i]);
    let fit = null;
    if (kind === "main" && hole) fit = aroundLayout(advance, ((width - hole) / 2) * 0.88, room, ideal, cue.middle, cue.right);
    else if (kind === "main") {
      if (cue.rounds && !run && cue.rounds.length <= 5) {
        const rows = cue.rounds.map((from, i) => ({ from, to: cue.rounds[i + 1] ?? advance.length, size: 1 }));
        const longest = Math.max(...rows.map(({ from, to }) => advance.slice(from, to).reduce((sum, value) => sum + value, 0)));
        const font = Math.min(ideal, (width * 0.84) / longest, room / (rows.length * 1.1));
        if (font >= floor) fit = { font, split: "", pages: [[0, advance.length]], rows };
      }
      if (!fit && !run && voice !== "whisper" && (upper || (cue.layout === "wave" && cue.signature % 3 === 0)))
        fit = posterLayout(advance, width * 0.84, room, ideal, floor, cue.signature);
    }
    fit ??= layoutPhrase(advance, wide, room, ideal, floor, kind === "main" ? cue.split : "", cue.pivot);
    Object.assign(fit, { ink, sizes, upper, voice });
    fits.set(key, fit);
    return fit;
  }

  function showPage(lane, page) {
    const { cue, fit } = lane;
    for (const visual of lane.words) lift(visual);
    lane.page = page;
    lane.shown = cue.words.slice(...page);
    lane.pivot = fit.pivot ?? (fit.split ? cue.pivot : lane.shown.length);
    const focus = lane.shown.reduce((best, word, i, words) => (word.end - word.start > words[best].end - words[best].start ? i : best), 0);
    const elements = lane.shown.map((word, i) => {
      let visual = lane.words[i];
      if (!visual) {
        const element = document.createElement("span");
        element.className = "dy-word";
        const echo = node(element, "dy-echo");
        const label = node(element, "dy-label");
        const tint = node(element, "dy-tint");
        tint.setAttribute("aria-hidden", "true");
        echo.setAttribute("aria-hidden", "true");
        visual = lane.words[i] = { element, echo, label, tint, motions: [] };
        lift(visual);
      }
      visual.focus = i === focus;
      visual.letters = word.held && !reduced && lane.slot.kind === "main";
      visual.echo.textContent = visual.tint.textContent = word.text;
      visual.tint.hidden = visual.letters;
      visual.label.textContent = visual.letters ? "" : word.text;
      if (visual.letters) for (const letter of word.text) node(visual.label, "dy-letter").textContent = letter;
      const size = fit.sizes[page[0] + i];
      visual.element.style.fontSize = size === 1 ? "" : size.toFixed(3) + "em";
      visual.element.classList.toggle("dy-repeat", word.repeat > 1);
      return visual.element;
    });
    const inRows = (rows, first = 0) =>
      rows.map(({ from, to, size }) => {
        const row = document.createElement("span");
        row.className = "dy-row";
        row.style.fontSize = size.toFixed(3) + "em";
        row.append(...elements.slice(first + from, first + to));
        return row;
      });
    if (fit.halves) {
      lane.first.replaceChildren(...inRows(fit.halves[0]));
      lane.second.replaceChildren(...inRows(fit.halves[1], fit.pivot));
      return;
    }
    if (fit.rows && fit.rows.length > 1 && page.length && lane.shown.length === cue.words.length) {
      lane.first.replaceChildren(...inRows(fit.rows));
      lane.second.replaceChildren();
      return;
    }
    lane.first.replaceChildren(...elements.slice(0, lane.pivot));
    lane.second.replaceChildren(...elements.slice(lane.pivot));
  }

  function land(lane, i, pos, playing) {
    const { cue, fit } = lane;
    const word = lane.shown[i],
      visual = lane.words[i];
    const back = lane.slot.kind.startsWith("back"),
      main = lane.slot.kind === "main";
    const late = pos - word.start;
    const voice = main ? fit.voice || (playing && late < 0.3 ? tone : "") : "";
    const time = latest.current.now();
    const heard = hears(time);
    if (reduced) return;

    if (
      main &&
      !liveAccents.has(word) &&
      voice !== "whisper" &&
      (word.last || (visual.focus && word.repeat < 2 && (cue.chorus || word.end - word.start >= 0.48 || mood === "burst")))
    ) {
      const character = heard && !cue.chorus && late < 0.2 ? (AUDIO_CHARACTERS[mood] ?? style.lean) : null;
      liveAccents.set(word, character ? pickAccent(word.seed, character) : word.effect);
    }
    const effect = main ? liveAccents.get(word) : "";
    if (effect) {
      visual.element.dataset.effect = effect;
      if (effect === "duotone" && visual.letters) visual.label.textContent = word.text;
      visual.echo.hidden = !["outline", "cut", "glitch"].includes(effect);
      visual.tint.hidden = true;
    }

    const index = lane.page[0] + i;
    const before = i && word.repeat > 1 ? fit.ink[index - 1] + WORD_GAP : 0;
    const round = cue.rounds && cue.rounds.length < cue.words.length ? cue.rounds.filter((from) => from <= index).length : 0;
    const { frames, total } = wordMotion(word, {
      index: i,
      count: lane.shown.length,
      ink: fit.ink[index],
      cue,
      back,
      half: fit.split ? (i < lane.pivot ? -1 : 1) : 0,
      tone: voice,
      energy: energyOf(cue),
      punch: style.punch,
      slide: before,
      faded: Boolean(round && round < cue.rounds.length && main),
    });
    const add = (el, ...rest) => visual.motions.push(animate(el, ...rest));
    add(visual.element, frames, total, late, playing);
    if (effect === "outline") {
      const far = 0.3 + 0.1 * (word.repeat + cue.encore + Math.min(2, cue.streak));
      add(
        visual.echo,
        [
          { opacity: 0.9, transform: "none", easing: OUT },
          { opacity: 0.34, transform: pose(0.04, -far, -2, 1) },
        ],
        0.45,
        late,
        playing
      );
    } else if (effect === "cut") {
      add(visual.echo, [{ transform: pose(0.12, 0, 0, 1), easing: OUT }, { transform: pose(0.03, 0, 0, 1) }], 0.24, late, playing);
      add(visual.label, [{ transform: pose(-0.1, 0, 0, 1), easing: OUT }, { transform: "none" }], 0.24, late, playing);
    } else if (effect === "fold") {
      add(visual.label, [{ transform: "perspective(3em) rotateX(80deg)", easing: OUT }, { transform: "perspective(3em) rotateX(0deg)" }], 0.32, late, playing);
    } else if (effect === "glitch") {
      const shake = [0.09, -0.06, 0.05, -0.03, 0.02].map((x, k) => ({
        transform: "translate(" + x + "em," + (k % 2 ? 0.03 : -0.03) + "em)",
        opacity: k % 2 ? 0.9 : 0.6,
        easing: "steps(1)",
      }));
      add(visual.echo, [...shake, { transform: "translate(.035em,.02em)", opacity: 0.55 }], 0.32, late, playing);
    } else if (voice === "whisper") {
      visual.echo.hidden = false;
      visual.echo.dataset.kind = "breath";
      add(
        visual.echo,
        [
          { opacity: 0.4, transform: "none", easing: OUT },
          { opacity: 0, transform: pose(0.06, -0.38, 0, 1.18) },
        ],
        1.1,
        late,
        playing
      );
    } else if ((voice === "shout" || word.loud) && (visual.focus || word.loud || word.end - word.start > 0.35)) {
      visual.echo.hidden = false;
      visual.echo.dataset.kind = "blast";
      add(
        visual.echo,
        [
          { opacity: 0.65, transform: "none", easing: OUT },
          { opacity: 0, transform: pose(0, 0, 0, 1.35 + 0.3 * style.punch, 1.6 + 0.4 * style.punch) },
        ],
        0.55,
        late,
        playing
      );
    }
    if (visual.letters && effect !== "duotone") {
      const duration = word.end - word.start;
      const letters = [...visual.label.children];
      const swings = Math.max(2, Math.round(duration / 0.42));
      letters.forEach((letter, k) => {
        const away = (k - (letters.length - 1) / 2) * 0.012 * Math.min(2, duration);
        const wave = Array.from({ length: swings + 1 }, (_, n) => ({
          transform: pose(n === swings ? 0 : (away * n) / swings, n % 2 && n < swings ? -0.07 * (1 - (n / swings) * 0.5) : 0, 0, 1),
          easing: "ease-in-out",
        }));
        add(letter, wave, duration + 0.3, late - k * 0.045, playing);
      });
    }
    if (playing && late < 0.15 && main) {
      if (voice === "shout" || word.loud) {
        pulse(style.punch);
        burst(time);
      } else if (effect && !clock.period) pulse(0.6);
    }
  }

  function step(lane, pos, jumped, playing) {
    const { cue, fit } = lane;
    const { pages } = fit;
    let page = pages[0];
    // A whole line that needs several pages has no word times to turn them on, so they share its length equally.
    const turns = (i) => (cue.whole ? cue.start + ((cue.sungEnd - cue.start) * i) / pages.length : cue.words[pages[i][0]].start);
    for (let i = 1; i < pages.length && turns(i) <= pos; i++) page = pages[i];
    if (page !== lane.page) showPage(lane, page);
    let next = Infinity;
    for (let i = 1; i < pages.length; i++) if (turns(i) > pos) next = Math.min(next, turns(i));
    lane.shown.forEach((word, i) => {
      const visual = lane.words[i];
      const phase = pos < word.start ? 0 : pos < word.end ? 1 : 2;
      if (!phase && visual.phase) lift(visual);
      else if (phase && !visual.phase) land(lane, i, pos, playing);
      else if (jumped) {
        if (phase === 1 && visual.phase === 2) visual.motions = visual.motions.filter((motion) => motion.effect.target !== visual.tint || motion.cancel());
        for (const motion of visual.motions) seek(motion, pos - (motion.effect.target === visual.tint ? word.end : word.start), playing);
      }
      if (visual.phase !== phase) {
        visual.phase = phase;
        visual.element.dataset.phase = phase;
        if (phase === 2) {
          visual.label.style.transform = "";
          if (!visual.tint.hidden && !reduced) visual.motions.push(animate(visual.tint, [{ opacity: 1 }, { opacity: 0 }], 0.16, pos - word.end, playing));
        }
      }
      if (phase < 2) next = Math.min(next, phase ? word.end : word.start);
    });
    return next;
  }

  function leave(lane, next, still) {
    if (lane.leaving) return;
    lane.leaving = true;
    const { cue } = lane;
    if (still || !lane.el.animate) return clearLane(lane);
    // The same line again lights up over what is left of the first one.
    if (next?.streak && next.signature === cue.signature) {
      lane.el.dataset.ghost = "";
      lane.motions.push(animate(lane.el, [{ opacity: 1 }, { opacity: 0.2 }], 0.25));
      return;
    }
    const voice = lane.fit.voice;
    const time = voice === "whisper" ? 0.45 : cue.layout === "rhythm" || (next && next.pace > 3.3) ? 0.13 : 0.22;
    const to = lane.at + (voice === "shout" ? " scale(1.1)" : cue.layout === "drift" ? " translateY(-.12em)" : " translateY(-.3em) scale(.97)");
    // Two animations of one transform would both fall back on the processor: this one takes over from where the other is.
    const from = getComputedStyle(lane.el);
    const start = { opacity: from.opacity, transform: from.transform };
    for (const other of lane.motions.splice(0)) other.cancel();
    const motion = animate(lane.el, [start, { opacity: 0, transform: to }], time, 0, true, SOFT);
    lane.motions.push(motion);
    motion.onfinish = () => lane.cue === cue && lane.leaving && clearLane(lane);
  }

  function place(slot, cue, pos, still, playing) {
    if (slot.front?.cue !== (cue ?? undefined)) {
      for (const lane of slot.lanes) {
        if (!lane.cue) continue;
        if (lane !== slot.front && lane.el.dataset.ghost !== undefined) clearLane(lane);
        else leave(lane, cue, still);
      }
      slot.front = null;
      if (cue) {
        const lane = slot.lanes.find((one) => !one.cue) ?? (slot.lanes.length < 2 ? laneIn(slot) : (slot.lanes.find((one) => one.el.dataset.ghost === undefined) ?? slot.lanes[0]));
        if (lane.cue) clearLane(lane);
        slot.front = lane;
        lane.cue = cue;
        const fit = (lane.fit = fitOf(cue, slot.kind));
        const back = slot.kind.startsWith("back"),
          partner = slot.kind === "partner";
        const side = cue.signature % 2 ? 1 : -1;
        const x = width * (back ? side * 0.07 : partner ? side * -0.065 : 0);
        const y = height * (back ? (slot.kind === "back-top" ? -1 : 1) * (hole ? 0.46 : 0.36) : partner ? (hole ? 0.46 : 0.24) : cue.hasPartner && !hole ? -0.14 : 0);
        // Around the cover, the other voices grow from the edge: centered so close to it, two rows would leave the widget.
        const above = !hole || slot.kind === "main" ? 50 : slot.kind === "back-top" ? 0 : 100;
        lane.at = "translate(" + x.toFixed(1) + "px,calc(" + y.toFixed(1) + "px - " + above + "%))";
        const { el } = lane;
        el.style.transform = lane.at;
        el.style.fontSize = fit.font.toFixed(1) + "px";
        el.dataset.layout = cue.layout;
        el.dataset.voice = cue.role;
        el.dir = "auto";
        el.classList.toggle("dy-upper", fit.upper);
        if (fit.voice) el.dataset.tone = fit.voice;
        else delete el.dataset.tone;
        if (fit.split) el.dataset.split = fit.split;
        else delete el.dataset.split;
        el.hidden = false;
        // The flow of the voice changes at once: the line rushes in, or settles down slowly.
        const from = { rush: " scale(1.16) skewX(-9deg)", calm: " scale(1.14)" }[cue.turn];
        if (from && slot.kind === "main" && !reduced && !cue.steady) {
          lane.motions.push(
            animate(el, [{ transform: lane.at + from }, { transform: lane.at + " scale(1) skewX(0deg)" }], cue.turn === "rush" ? 0.32 : 1.2, pos - cue.start, playing, OUT)
          );
        }
      }
    } else if (still && slot.front) for (const motion of slot.front.motions) seek(motion, pos - slot.front.cue.start, playing);
  }

  function rest(pos, jumped, playing) {
    const found = composition.length ? null : (plan.breaks.find(({ start, end }) => start <= pos && end > pos + (shownBreak ? 0 : 0.4)) ?? null);
    if (found === shownBreak && !(jumped && found)) return found;
    shownBreak = found;
    for (const motion of pauseMotions.splice(0)) motion.cancel();
    pause.hidden = !found || hole > 0;
    if (!found || reduced) return found;
    const length = found.end - found.start;
    const at = (seconds) => clamp(seconds / length);
    pauseMotions.push(
      animate(
        pause,
        [
          { offset: 0, opacity: 0 },
          { offset: at(0.6), opacity: 1 },
          { offset: at(length - 0.45), opacity: 1 },
          { offset: 1, opacity: 0 },
        ],
        length,
        pos - found.start,
        playing
      )
    );
    return found;
  }

  function everyMotion() {
    return [...pauseMotions, ...Object.values(slots).flatMap((slot) => slot.lanes.flatMap((lane) => [...lane.motions, ...lane.words.flatMap((visual) => visual.motions)]))];
  }

  function draw() {
    const { position, now } = latest.current;
    const playing = running;
    const time = now();
    let pos = position();
    const expected = lastPos === null ? pos : lastPos + (draw.playing ? time - lastTime : 0);
    const jumped = lastPos === null || Math.abs(pos - expected) > 0.35 || (!playing && !draw.playing && pos !== lastPos);
    // The player corrects its position by a few hundredths of a second: going back that little would hide a word and show it again.
    if (!jumped) pos = Math.max(pos, lastPos);
    else {
      since = time;
      sound = null;
      tone = "";
      whisper = shout = 0;
      clock.period = 0;
      clock.cue = null;
    }
    lastPos = pos;
    lastTime = time;

    const cues = compositionAt(plan, pos);
    const still = jumped || reduced;
    composition = cues;
    let lead, other, top, bottom;
    for (const cue of cues) {
      if (cue.role === "back") cue.slot ? (bottom = cue) : (top = cue);
      else if (cue.place === "partner") other = cue;
      else lead = cue;
    }
    const entering = lead && slots.main.front?.cue !== lead;
    if (entering || jumped) paintLights();
    place(slots.main, lead, pos, still, playing);
    place(slots.partner, other, pos, still, playing);
    place(slots["back-top"], top, pos, still, playing);
    place(slots["back-bottom"], bottom, pos, still, playing);
    if (!playing)
      for (const slot of Object.values(slots)) for (const lane of slot.lanes) if (lane.cue && lane !== slot.front && lane.el.dataset.ghost === undefined) clearLane(lane);
    if (!hears(time)) {
      if (entering || !mood) {
        const energy = energyOf(lead);
        setMood(toneFor(lead ?? {}) === "shout" ? "burst" : energy < 0.3 ? "hush" : energy > 0.55 ? "pulse" : "lift");
        glow(0.35 + energy * 0.7, [0.7, 0.6, 0.35], 0.9);
      }
      guessBeat(lead);
      keepBeat();
    }
    let next = Infinity;
    for (const slot of Object.values(slots)) if (slot.front) next = Math.min(next, step(slot.front, pos, jumped, playing));
    rest(pos, jumped, playing);
    if (playing !== draw.playing) {
      for (const motion of everyMotion()) {
        if (!playing) motion.playState === "running" && motion.pause();
        else if (motion.playState === "paused") {
          // play() starts an animation paused at its end from the beginning.
          const at = motion.currentTime;
          motion.play();
          motion.currentTime = at;
        }
      }
    }
    draw.playing = playing;
    return next;
  }

  function nextChange(pos) {
    const { timeline } = plan;
    let low = 0,
      high = timeline.length;
    while (low < high) {
      const mid = (low + high) >>> 1;
      if (timeline[mid].time <= pos) low = mid + 1;
      else high = mid;
    }
    return timeline[low]?.time ?? Infinity;
  }

  let wordAt = Infinity;
  function schedule() {
    clearTimeout(timer);
    const { now } = latest.current;
    const time = now();
    const pos = lastPos + time - lastTime;
    const wait = Math.min(wordAt - pos, nextChange(lastPos) - pos);
    // Capped, because a seek made on another tile moves the position without telling this one.
    timer = setTimeout(wake, clamp(wait * 1000, 4, 250));
  }

  function wake() {
    if (!running) return;
    wordAt = draw();
    schedule();
  }

  function visible() {
    return (
      intersecting &&
      !document.hidden &&
      !(pages && root.dataset.covered && getComputedStyle(pages).opacity === "0") &&
      width > 0 &&
      height > 0 &&
      (preview || containers.every((el) => !el.hasAttribute("inert") && el.getAttribute("aria-hidden") !== "true"))
    );
  }

  function refresh() {
    const on = visible();
    reduced = mediaQuery.matches;
    running = on && latest.current.playing;
    const needsAudio = running && !preview && latest.current.withAudio && !reduced;
    if (needsAudio && !releaseAudio) {
      since = latest.current.now();
      releaseAudio = window.DashHub.hearSound(hear);
    } else if (!needsAudio && releaseAudio) {
      releaseAudio();
      releaseAudio = null;
      sound = null;
    }
    clearTimeout(timer);
    if (on) wordAt = draw();
    else if (lastPos !== null) {
      for (const motion of everyMotion()) if (motion.playState === "running") motion.pause();
      lastPos = null;
      draw.playing = false;
    }
    if (!running) keepBeat();
    if (running) schedule();
  }

  function relayout() {
    makeRoom();
    fits.clear();
    for (const slot of Object.values(slots)) {
      slot.lanes.forEach(clearLane);
      slot.front = null;
    }
    lastPos = null;
    refresh();
  }

  const root = document.documentElement;
  const pages = stage.closest(".pages");
  const resize = new ResizeObserver(([entry]) => {
    const { width: wide, height: high } = entry.contentRect;
    if (wide === width && high === height) return refresh();
    width = wide;
    height = high;
    relayout();
  });
  const intersection = new IntersectionObserver((entries) => {
    // A slow screen reports several changes at once, the last one is the current one.
    intersecting = entries.at(-1).isIntersecting;
    // A page dragged into view is still inert: its phrase is laid out now, not on the frame of the release.
    if (intersecting && sliding() && !visible() && width > 0 && height > 0) draw();
    refresh();
  });
  // A theme's font can arrive after the first words were measured with another one.
  const fonts = () => {
    widths.clear();
    relayout();
  };
  const activity = new MutationObserver(refresh);
  // The deck stays visible while the screen saver fades in over it.
  let resting = 0;
  const saver = new MutationObserver(() => {
    clearTimeout(resting);
    if (root.dataset.covered) resting = setTimeout(refresh, 1500);
    else refresh();
  });
  if (pages) saver.observe(root, { attributes: true, attributeFilter: ["data-covered"] });
  for (const el of containers) activity.observe(el, { attributes: true, attributeFilter: ["inert", "aria-hidden"] });
  resize.observe(stage);
  intersection.observe(stage);
  document.addEventListener("visibilitychange", refresh);
  document.fonts?.addEventListener?.("loadingdone", fonts);
  mediaQuery.addEventListener("change", relayout);
  return {
    refresh,
    dispose() {
      running = false;
      clearTimeout(timer);
      releaseAudio?.();
      resize.disconnect();
      intersection.disconnect();
      activity.disconnect();
      saver.disconnect();
      clearTimeout(resting);
      document.removeEventListener("visibilitychange", refresh);
      document.fonts?.removeEventListener?.("loadingdone", fonts);
      mediaQuery.removeEventListener("change", relayout);
      // The browser keeps drawing for an animation without end, even once its element is gone.
      for (const motion of stage.getAnimations?.({ subtree: true }) ?? []) motion.cancel();
      stage.replaceChildren();
    },
  };
}

if (typeof window !== "undefined" && window.DashHub) {
  const { html, hooks, now } = window.DashHub;
  const plans = new WeakMap();
  window.DashHub.dynamicLyrics = function DynamicLyrics({ data, position, playing, withAudio, track, credit, whole, colors, hole }) {
    const stage = hooks.useRef(null);
    const runtime = hooks.useRef(null);
    const latest = hooks.useRef(null);
    latest.current = { position, playing, withAudio, key: track, now, hole };
    const plan = hooks.useMemo(() => {
      const key = data.voices?.length ? data.voices : data.lines;
      const made = plans.get(key) ?? [];
      plans.set(key, made);
      return (made[Number(Boolean(whole))] ??= planLyrics(data, Boolean(whole)));
    }, [data, whole]);
    hooks.useLayoutEffect(() => {
      runtime.current = mount(stage.current, plan, latest);
      return () => {
        runtime.current.dispose();
        runtime.current = null;
      };
    }, [plan, track]);
    hooks.useLayoutEffect(() => runtime.current?.refresh());
    return html`<div class=${`ly s-dynamic${colors === false ? " no-colors" : ""}`}>
				<div class="dy-stage" ref=${stage} />
			</div>
			${credit}`;
  };
}
