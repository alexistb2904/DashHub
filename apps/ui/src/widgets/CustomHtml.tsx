import { effect } from "@preact/signals";
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "preact/hooks";
import { autoAccent, light, photoUrl } from "../core/appearance";
import { lang, locale, t } from "../core/i18n";
import { Icon } from "../core/icons";
import { lookIndex, lookOf, resolve } from "../core/logic";
import { registerWidget, type WidgetProps } from "../core/registry";
import {
	askKeyboard,
	aimOf,
	ambient,
	now as clockNow,
	covered,
	deck,
	desktopOptions,
	everyPage,
	editing,
	send,
	live as state,
	enabledPlugins,
	hostPlatform,
	plugins,
} from "../core/store";
import { keepPages, pagePlaying, pageVolume, playPage, stopPage } from "../core/sound";
import { plainColor } from "../core/theme";
import { swipeFrom } from "../hub/Deck";
import { Empty } from "./core";
import { TEXT_SIZES } from "./definitions";
import { blockedBy, noDeclarativeRoots, nonced, reporter, RTC_LOCK, sharedPolicy, sharedShell } from "./htmlIsolation";
import { neededBy, readManifest, settingValues, sharedPaths, systemNames, systemsOf, wrongSystem } from "./htmlManifest";

// The page gets `dashhub.state` (the values it may read), `dashhub.settings` (the values of the settings its code declares),
// `dashhub.theme` (the tile's colours and whether it is in light or dark mode), `dashhub.tile` (how the owner dressed the tile),
// `dashhub.on(fn)`, called with all four at once and on every change, `dashhub.press()`, which runs the actions set on the widget
// (all of them, or the one whose number it gives), and `dashhub.now()`, the PC's clock in milliseconds, which the times in the
// state are measured on. `dashhub.play()` hands a sound over, which goes on when a change of profile unloads the page and comes out
// where the owner chose, and `dashhub.save()` keeps something for the next time it is loaded. The frame is sandboxed without same-origin, so it can't reach DashHub itself.
const bridge = (settings: string, theme: string, tile: string, up: string, now: string) => `<script>
  (function () {
    var l = [],
      o = 0,
      d = window.dashhub = {
        state: {},
        settings: ${settings},
        theme: ${theme},
        tile: ${tile},
        ${now},

        on: function (f) {
          l.push(f);
          run(f);
        },

        press: function (n, value) {
          ${up}.postMessage({ dashhub: "press", only: n, value: value }, "*");
        },

        now: function () {
          return Date.now() + o;
        },

        play: function (b, how) {
          how = how || {};
          var delay = how.in > 0 ? +how.in : 0;
          d.playing = { name: String(how.name || ""), at: d.now() + delay * 1000, until: null };
          tellHub("play", {
            samples: b.getChannelData(0).slice(0, 1e6),
            rate: b.sampleRate,
            name: d.playing.name,
            loop: !!how.loop,
            volume: how.volume == null ? 1 : +how.volume,
            delay: delay
          });
        },

        stop: function (how) {
          how = how || {};
          if (!(how.in > 0)) d.playing = null;
          else if (d.playing) d.playing.until = how.in === Infinity ? null : d.now() + how.in * 1000;
          tellHub("stop", { delay: +how.in || 0, fade: +how.fade || 0 });
        },

        volume: function (v) {
          tellHub("volume", { volume: +v });
        },

        save: function (v) {
          d.saved = v;
          tellHub("save", { data: v });
        }
      };

    // A page that draws without end follows the hub's pace, not a fast monitor's. A pace of 0 waits, as in a hidden tab.
    var next = requestAnimationFrame.bind(window), frames = new Map(), turn = 0, due = 0, asked = false, pace = 60;

    function ask() {
      if (asked || !pace || !frames.size) return;
      asked = true;
      next(function (at) {
        asked = false;
        if (!pace || at < due - 1) return ask();
        // At 30 or less a frame never comes early: a page that counts 33 ms by itself would skip it.
        due = (pace > 30 ? Math.max(due, at - 1000 / pace) : at) + 1000 / pace;
        var list = Array.from(frames.values());
        frames.clear();
        list.forEach(function (f) {
          try {
            f(at);
          } catch (e) {
            console.error(e);
          }
        });
      });
    }

    window.requestAnimationFrame = function (f) {
      frames.set(++turn, f);
      ask();
      return turn;
    };

    window.cancelAnimationFrame = function (id) {
      frames.delete(id);
    };

    function tellHub(what, more) {
      more.dashhub = what;
      ${up}.postMessage(more, "*");
    }

    function run(f) {
      try {
        f(d.state, d.settings, d.theme, d.tile);
      } catch (e) {
        console.error(e);
      }
    }

    function tell() {
      l.forEach(run);
    }

    addEventListener("message", function (e) {
      var m = e.data;
      if (!m) return;

      if (m.dashhub === "theme") {
        document.documentElement.style.cssText = m.css;
        if (m.theme) {
          d.theme = m.theme;
          tell();
        }
        return;
      }

      if (m.dashhub === "pace") {
        pace = m.fps;
        return ask();
      }

      if (m.dashhub !== "state") return;

      o = m.now - Date.now();
      d.state = m.state;
      d.settings = m.settings;
      d.tile = m.tile;
      tell();
    });

    // The deck never sees a touch made in this frame, so a swipe nothing here uses is passed on to change the page.
    var from = null;

    addEventListener("touchstart", function (e) {
      var t = e.touches[0];
      from = e.touches.length > 1 ? null : { x: t.clientX, y: t.clientY, el: e.target };
    }, { passive: true });

    addEventListener("touchmove", function (e) {
      if (e.defaultPrevented) from = null;
    }, { passive: true });

    addEventListener("touchend", function (e) {
      var s = from, t = e.changedTouches[0];
      from = null;
      if (!s || e.defaultPrevented) return;

      var x = t.clientX - s.x, y = t.clientY - s.y, tall = Math.abs(y) > Math.abs(x);
      for (var n = s.el; n && n.nodeType === 1; n = n.parentElement) {
        var c = getComputedStyle(n), flow = tall ? c.overflowY : c.overflowX;
        if (c.touchAction === "none" || n.matches("input[type=range]")) return;
        if ((n === document.documentElement ? flow !== "hidden" : /auto|scroll/.test(flow)) &&
          (tall ? n.scrollHeight > n.clientHeight + 1 : n.scrollWidth > n.clientWidth + 1)) return;
      }
      ${up}.postMessage({ dashhub: "swipe", x: x, y: y }, "*");
    }, { passive: true });

    addEventListener("focusin", function (e) {
      if (e.target.isContentEditable || (e.target.matches && e.target.matches("input,textarea"))) ${up}.postMessage({ dashhub: "typing" }, "*");
    });

    ${up}.postMessage({ dashhub: "ready" }, "*");
  })();
</script>`;

// The tile's colours as CSS variables, each resolved to a plain colour first (the deck's own variables refer to others the
// page doesn't have). Only plain colour text is copied, so nothing can break out of the style block.
// Read inside the tile, so the text, icon and background colours the owner picked, or a matching look, reach the page.
const THEME = ["--accent", "--accent-hi", "--on-accent", "--ground", "--tile", "--tile-bg", "--raise", "--line", "--text", "--text-2", "--icon"];
const FALLBACK: Record<string, string> = { "--tile-bg": "var(--tile)", "--icon": "var(--text)" };
// Whatever form the browser computes (oklch, color()), the page reads plain rgb() it can parse.
let pixel: CanvasRenderingContext2D | null = null;
function asRgb(value: string) {
	pixel ??= document.createElement("canvas").getContext("2d", { willReadFrequently: true });
	if (!pixel) return value;
	pixel.clearRect(0, 0, 1, 1);
	pixel.fillStyle = value;
	pixel.fillRect(0, 0, 1, 1);
	const [r, g, b, a] = pixel.getImageData(0, 0, 1, 1).data;
	return a === 255 ? `rgb(${r}, ${g}, ${b})` : `rgba(${r}, ${g}, ${b}, ${Math.round((a / 255) * 100) / 100})`;
}

function palette(at?: Element | null) {
	// One probe for each colour: on a page that isn't shown, Chromium can keep answering with the first colour of a reused one.
	const probes = THEME.map((name) => {
		const probe = document.createElement("i");
		probe.style.display = "none";
		probe.style.color = `var(${name}${FALLBACK[name] ? `, ${FALLBACK[name]}` : ""})`;
		return probe;
	});
	(at ?? document.body).append(...probes);
	const colours = probes
		.map((probe, i) => [THEME[i], getComputedStyle(probe).color])
		.filter(([, value]) => /^[a-z]+\([\d\s.,%/a-z-]*\)$/i.test(value));
	probes.forEach((probe) => probe.remove());
	const look = getComputedStyle(at ?? document.documentElement);
	const ts = Math.min(3, Math.max(0.5, parseFloat(look.getPropertyValue("--ts")) || 1));
	const out = colours.map(([name, value]) => `${name}:${value};`).join("") + `--ts:${ts};`;
	// A frame whose colour scheme differs from the deck's gets an opaque white backdrop, so the page takes the deck's.
	const scheme = look.colorScheme;
	const css = /^[a-z ]+$/.test(scheme) ? `${out}color-scheme:${scheme};` : out;
	const info = { mode: light.peek() ? "light" : "dark", ...Object.fromEntries(colours.map(([name, value]) => [name.slice(2).replace("-", "_"), asRgb(value)])) };
	return { css, info };
}

const MAX_SAVED = 20_000;
const savedKey = (id: string) => `dashhub.html.${id}`;

function savedBy(id: string) {
	try {
		return (localStorage.getItem(savedKey(id)) ?? "null").replace(/</g, "\\u003c");
	} catch {
		return "null";
	}
}

function keepSaved(id: string, data: unknown) {
	try {
		const text = JSON.stringify(data) ?? "null";
		if (text.length <= MAX_SAVED) localStorage.setItem(savedKey(id), text);
		else console.error(`dashhub.save: over ${MAX_SAVED} characters`);
	} catch {
		// Private browsing or a full storage: the page goes on without it.
	}
}

const level = (v: unknown, or = 1) => (typeof v === "number" && v >= 0 ? Math.min(v, 1) : or);
const seconds = (v: unknown) => (typeof v === "number" && v > 0 ? v : 0);

function soundAsked(id: string, m: any, elsewhere: boolean) {
	if (m?.dashhub === "play" && m.samples instanceof Float32Array && m.samples.length && m.rate >= 8000 && m.rate <= 96000)
		playPage(id, m.samples, m.rate, { name: String(m.name).slice(0, 500), loop: m.loop === true, volume: level(m.volume), delay: Math.min(seconds(m.delay), 86400) }, clockNow() * 1000, elsewhere);
	else if (m?.dashhub === "stop") stopPage(id, seconds(m.delay), Math.min(seconds(m.fade), 30), clockNow() * 1000);
	else if (m?.dashhub === "volume") pageVolume(id, level(m.volume));
	else return false;
	return true;
}

// A sound outlives its page, not its widget.
effect(() => {
	if (deck.value) keepPages(new Set(everyPage().flatMap((p) => p.widgets.flatMap((w) => [w.id, ...((w.children as { id: string }[] | undefined) ?? []).map((c) => c.id)]))));
});

function HtmlTile(props: WidgetProps) {
	const { w, data } = props;
	const platform = ((data ?? state.value).system as { platform?: string } | undefined)?.platform ?? (aimOf(w.machine) ? undefined : hostPlatform.value);
	const wrong = useMemo(() => wrongSystem(w, platform), [w.html, JSON.stringify(w.os), platform]);
	const needs = useMemo(() => neededBy(w), [w.html, JSON.stringify(w.needs)]);
	// The list of extensions arrives after the deck: an empty one says nothing yet.
	const lacks = w.anyway || !plugins.value.length ? [] : needs.filter((id) => !enabledPlugins.value.has(id));
	if (w.anyway || (!wrong && !lacks.length)) return <CustomHtml {...props} />;
	return (
		<div class="missing">
			<Icon name={wrong ? "computer" : "puzzle"} size={22} />
			<span>
				{wrong
					? t("hub.html_os_tile", { list: systemNames(systemsOf(w)) })
					: t("hub.html_needs_tile", { list: lacks.map((id) => plugins.value.find((p) => p.id === id)?.name ?? id).join(", ") })}
			</span>
		</div>
	);
}

// The picture of the current track, for a page that names `media.cover`. A frame without an origin can't load it from DashHub, so it gets a small copy.
function useCover(wanted: boolean) {
	const media = (state.value as any).media;
	const url = wanted && media?.has && media.title ? `/p/media/art?t=${encodeURIComponent(`${media.title}|${media.artist ?? ""}`)}` : "";
	const [cover, setCover] = useState<string>();
	useEffect(() => {
		if (!url) return setCover(undefined);
		let left = false;
		const img = new Image();
		img.src = url;
		img.decode()
			.then(() => {
				const scale = Math.min(1, 480 / Math.max(img.width, img.height));
				const canvas = Object.assign(document.createElement("canvas"), { width: Math.round(img.width * scale), height: Math.round(img.height * scale) });
				canvas.getContext("2d")!.drawImage(img, 0, 0, canvas.width, canvas.height);
				return canvas.toDataURL("image/jpeg", 0.85);
			})
			.catch(() => undefined)
			.then((data) => !left && setCover(data));
		return () => void (left = true);
	}, [url]);
	return cover;
}

function CustomHtml({ w }: WidgetProps) {
	const frame = useRef<HTMLIFrameElement>(null);
	// Read once for the page itself: a new value there would reload it. Later colours (the accent follows the album cover) are sent to it.
	const { css: colours, info: firstTheme } = useMemo(palette, []);
	const inner = () => {
		const win = frame.current?.contentWindow;
		return w.shared ? (win?.length ? win[0] : undefined) : win;
	};
	const paint = () => {
		const { css, info } = palette(frame.current?.parentElement);
		new Set([frame.current?.contentWindow, inner()]).forEach((win) => win?.postMessage({ dashhub: "theme", css, theme: win === inner() ? info : undefined }, "*"));
	};
	const tint = ambient.value ?? autoAccent.value;
	const look = JSON.stringify(deck.value?.theme ?? null);
	const mode = light.value;
	const at = lookIndex(w.looks, state.value);
	const dress = at < 0 ? w : lookOf(w, state.value);
	const picked = (c: unknown) => typeof c === "string" && !!plainColor(c);
	// Which colours the owner picked. The colours as drawn are in `theme`, measured inside the tile.
	const tile = {
		transparent: !!w.transparent,
		own_background: !w.transparent && picked(dress.bg),
		own_text_color: picked(dress.textColor),
		own_icon_color: picked(dress.iconColor),
		photo: !w.transparent && !!photoUrl(w.bgImage),
		text_size: TEXT_SIZES[w.textSize] ?? 1,
		opacity: Number(dress.opacity) > 0 ? Math.min(1, Number(dress.opacity)) : null,
		corners: dress.corners !== undefined && dress.corners !== "" && Number(dress.corners) >= 0 ? Math.min(40, Number(dress.corners)) : null,
		look: at < 0 ? null : at + 1,
		look_name: at < 0 ? null : String(w.looks[at]?.name ?? "") || null,
	};
	const dressed = JSON.stringify(tile);
	const drawn = JSON.stringify([dress.bg, dress.textColor, dress.iconColor, w.textSize, w.transparent, w.bgImage]);
	useEffect(() => {
		const later = requestAnimationFrame(paint);
		return () => cancelAnimationFrame(later);
	}, [tint, look, mode, drawn]);
	// The accent glides to its new colour (styles/deck/tokens.css), so the colours read when it starts are still the old ones.
	useEffect(() => {
		const settled = (e: TransitionEvent) => e.propertyName === "--accent-raw" && paint();
		document.addEventListener("transitionend", settled);
		return () => document.removeEventListener("transitionend", settled);
	}, [w.shared]);
	const code: string = w.html ?? "";
	const own = JSON.stringify([w.paths, w.settings, w.denied]);
	const { paths, settings, asks } = useMemo(() => {
		const manifest = readManifest(code);
		return { paths: sharedPaths(w).shared, settings: settingValues(manifest.settings, w.settings), asks: manifest.permissions };
	}, [code, own]);
	// Only the first settings are written in the page, so a new value reaches it as a message instead of a reload.
	const first = useMemo(() => JSON.stringify(settings).replace(/</g, "\\u003c"), [code]);
	const firstTile = useMemo(() => dressed.replace(/</g, "\\u003c"), [code]);
	const cover = useCover(paths.includes("media.cover"));
	const values = Object.fromEntries(paths.map((p) => [p, p === "media.cover" ? cover : resolve(state.value, p)]));
	const json = JSON.stringify([values, settings, tile]);
	const post = () => inner()?.postMessage({ dashhub: "state", state: values, settings, tile, now: clockNow() * 1000 }, "*");
	useEffect(post, [json]);
	// The editor only previews the page, and nobody sees it behind the screen saver.
	const pace = covered.value && frame.current?.closest(".pages") ? 0 : editing.value ? 30 : desktopOptions.value?.fps || 60;
	const slow = () => inner()?.postMessage({ dashhub: "pace", fps: pace }, "*");
	useEffect(slow, [pace]);
	const greet = useRef(post);
	greet.current = () => {
		slow();
		paint();
		post();
	};
	const pressable = (w.actions ?? []).length > 0;
	// Before the frame loads: shared code can be refused something in its first instant, and that report must not be lost.
	useLayoutEffect(() => {
		const onMessage = (e: MessageEvent) => {
			if (w.shared && e.data?.dashhub === "blocked" && (e.source === inner() || e.source === frame.current?.contentWindow)) {
				const url = String(e.data.url).slice(0, 300);
				const seen = blockedBy.peek()[w.id] ?? [];
				if (/^(?:https?|wss?):/i.test(url) && !seen.includes(url) && seen.length < 50) blockedBy.value = { ...blockedBy.peek(), [w.id]: [...seen, url] };
				return;
			}
			// The load event waits for every image and script of the page, so the page asks for its values as soon as it can take them.
			if (e.source === inner() && e.data?.dashhub === "ready") return greet.current();
			if (e.source === inner() && e.data?.dashhub === "swipe") return swipeFrom(frame.current!, e.data.x, e.data.y);
			if (e.source === inner() && e.data?.dashhub === "typing") return askKeyboard();
			if (e.source === inner() && e.data?.dashhub === "save") return keepSaved(w.id, e.data.data);
			if (e.source === inner() && !editing.value && soundAsked(w.id, e.data, !!w.soundWhere)) return;
			if (e.source !== inner() || e.data?.dashhub !== "press" || editing.value || !pressable) return;
			const only = Number.isInteger(e.data.only) && e.data.only > 0 ? `?only=${e.data.only}` : "";
			const { value } = e.data;
			void send(`/api/press/${encodeURIComponent(w.id)}${only}`, typeof value === "number" || typeof value === "boolean" ? { value } : undefined, w.label || t("hub.custom_html"));
		};
		addEventListener("message", onMessage);
		return () => removeEventListener("message", onMessage);
	}, [w.id, pressable, w.shared]);
	// A changed list of approved origins is a new policy: the page reloads under it.
	const allowKey = Array.isArray(w.allow) ? w.allow.join(" ") : "";
	const lock = !!w.shared && !(asks.includes("webrtc") && Array.isArray(w.grants) && w.grants.includes("webrtc"));
	const language = `lang: ${JSON.stringify(lang.value)}, locale: ${JSON.stringify(locale())}`;
	const doc = useMemo(() => {
		const now = `${language}, saved: ${savedBy(w.id)}, playing: ${JSON.stringify(pagePlaying(w.id)).replace(/</g, "\\u003c")}`;
		const plain = `<!doctype html><html lang="${lang.value}"><head>${w.shared ? sharedPolicy(w.allow, lock) + reporter("parent.parent") + (lock ? RTC_LOCK : "") : ""}<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<style>:root{${colours}}html,body{margin:0;height:100%;background:transparent;color:var(--text);font-family:system-ui,sans-serif}</style>${bridge(first, JSON.stringify(firstTheme).replace(/</g, "\\u003c"), firstTile, w.shared ? "parent.parent" : "parent", now)}</head><body>${lock ? noDeclarativeRoots(code) : code}</body></html>`;
		const page = lock ? nonced(plain) : plain;
		return w.shared ? sharedShell(page, colours, sharedPolicy(w.allow)) : page;
	}, [code, first, firstTile, allowKey, lock, w.shared, language]);
	if (!code.trim()) return <Empty icon="window" title={t("hub.custom_html")} hint={t("hub.write_some_html")} />;
	return (
		<iframe
			ref={frame}
			class="html-frame"
			key={`${allowKey}|${lock}`}
			srcdoc={doc}
			title={w.label || t("hub.custom_html")}
			sandbox="allow-scripts"
			onLoad={() => greet.current()}
		/>
	);
}

registerWidget("html", HtmlTile);
