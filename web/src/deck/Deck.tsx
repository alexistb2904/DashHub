import { signal } from "@preact/signals";
import { useEffect, useLayoutEffect, useRef, useState } from "preact/hooks";
import { t } from "../core/i18n";
import { Icon } from "../core/icons";
import { KeyboardLayer } from "../core/keyboard";
import { NumpadLayer } from "../core/numpad";
import { Boot } from "../core/logo";
import { resolve, test, testAll } from "../core/logic";
import { openNotification, TEXT_SIZES, widgetFor } from "../core/registry";
import { Approval } from "../widgets/Approval";
import { LinkLayer } from "./Link";
import { STACK_COLS, stack } from "./stack";
import { activeProfile, eligible, follow, hidesNav, pick } from "../core/profiles";
import {
  access, accentOf, ambient, banner, ink, pinnedPages, closeSheet, effectiveProfile, enabledPlugins, openProfile, openSheet, profileChoice, say, shownPages, deck, editing, goToPage, online, pageIndex, sheet, state, toast,
  type Deck as DeckConfig, type Page, type Widget,
} from "../core/store";

const companionScreen = new URLSearchParams(location.search).get("companion") === "1";

const canFullscreen = () =>
  document.fullscreenEnabled && !/CrKey|Nest ?Hub|Cast/i.test(navigator.userAgent) && !matchMedia("(display-mode: standalone), (display-mode: fullscreen)").matches;

function useFullscreen() {
  const [on, setOn] = useState(!!document.fullscreenElement);
  useEffect(() => {
    const sync = () => setOn(!!document.fullscreenElement);
    document.addEventListener("fullscreenchange", sync);
    return () => document.removeEventListener("fullscreenchange", sync);
  }, []);
  return [on, () => (on ? document.exitFullscreen() : document.documentElement.requestFullscreen()).catch(() => {})] as const;
}

type Box = { x: number; y: number; w: number; h: number };

// A phone held upright: the pages stack into a few columns and scroll, and the rail lies along the bottom unless the screen picked a side.
const upright = matchMedia("(max-width: 499px) and (orientation: portrait)");
const phone = signal(upright.matches);
upright.addEventListener("change", () => (phone.value = upright.matches));

const INTRO_MS = 1500;
const RELEASE_MS = 180;
export const SLIDE_MS: Record<string, number> = { normal: 320, fast: 150, none: 0 };

export function place(b: Box) {
  return { gridColumn: `${b.x + 1} / span ${b.w}`, gridRow: `${b.y + 1} / span ${b.h}` };
}

export function arrange(widgets: Widget[], shown: (w: Widget) => boolean): Map<string, Box> {
  const boxes = new Map<string, Box>(widgets.map((w) => [w.id, { x: w.x, y: w.y, w: w.w, h: w.h }]));
  const visible = widgets.filter(shown);
  const hidden = widgets.filter((w) => !shown(w)).sort((a, b) => a.y - b.y || a.x - b.x);
  for (const gone of hidden) {
    const g = boxes.get(gone.id)!;
    const side = (b: Box) => [
      b.y === g.y && b.h === g.h && b.x + b.w === g.x,
      b.y === g.y && b.h === g.h && g.x + g.w === b.x,
      b.x === g.x && b.w === g.w && b.y + b.h === g.y,
      b.x === g.x && b.w === g.w && g.y + g.h === b.y,
    ].indexOf(true);
    let best: Widget | null = null;
    let rank = 4;
    for (const v of visible) {
      const r = side(boxes.get(v.id)!);
      if (r >= 0 && r < rank) [best, rank] = [v, r];
    }
    if (best) {
      const b = boxes.get(best.id)!;
      const x = Math.min(b.x, g.x), y = Math.min(b.y, g.y);
      boxes.set(best.id, { x, y, w: Math.max(b.x + b.w, g.x + g.w) - x, h: Math.max(b.y + b.h, g.y + g.h) - y });
    }
  }
  return boxes;
}

export function isShown(w: Widget) {
  if (!editing.value && w.requires && !enabledPlugins.value.has(w.requires)) return false;
  const rule = w.showWhen;
  return !rule?.path || test(state.value, rule.path, rule.op ?? "true", rule.value);
}

export function tileStyle(w: Widget) {
  const scale = TEXT_SIZES[w.textSize] ?? 1;
  return { ...ink(w.bg), ...(scale !== 1 ? { "--ts": scale } : {}) };
}

export function Tile({ w, box }: { w: Widget; box?: Box }) {
  const Component = widgetFor(w.type);
  const shown = isShown(w);
  return (
    <div class={`tile${shown ? "" : " gone"}`} data-type={w.type} data-id={w.id} inert={!shown}
      style={{ ...place(box ?? w), ...tileStyle(w) }}>
      {Component ? (
        <Component w={w} />
      ) : (
        <div class="missing">
          <Icon name="alert" size={22} />
          <span>{t("editor.extension_turned_off")}</span>
        </div>
      )}
    </div>
  );
}

export function PageGrid({ page, live = true }: { page: Page; live?: boolean }) {
  const stacked = phone.value && !editing.value;
  const boxes = stacked ? stack(page.widgets.filter(isShown)) : arrange(page.widgets, isShown);
  const key = (stacked ? "s" : "") + page.widgets.map((w) => { const b = boxes.get(w.id) ?? w; return `${w.id}:${b.x},${b.y},${b.w},${b.h}`; }).join("|");
  const grid = useRef<HTMLDivElement>(null);
  const sizes = useRef(new Map<string, [number, number, number, number]>());
  useLayoutEffect(() => {
    // Measuring a page that is not drawn would force its layout: it forgets its sizes and skips the animation.
    if (!live) return void sizes.current.clear();
    const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const next = new Map<string, [number, number, number, number]>();
    for (const el of Array.from(grid.current?.children ?? []) as HTMLElement[]) {
      const now: [number, number, number, number] = [el.offsetLeft, el.offsetTop, el.offsetWidth, el.offsetHeight];
      const before = sizes.current.get(el.dataset.id ?? "");
      next.set(el.dataset.id ?? "", now);
      if (!before || calm || el.classList.contains("gone") || now[2] * now[3] <= before[2] * before[3]) continue;
      const [l, t, w, h] = now;
      const inset = `inset(${before[1] - t}px ${l + w - before[0] - before[2]}px ${t + h - before[1] - before[3]}px ${before[0] - l}px round 14px)`;
      el.animate([{ clipPath: inset }, { clipPath: "inset(0px 0px 0px 0px round 14px)" }], { duration: 420, easing: "cubic-bezier(0.16, 1, 0.3, 1)" });
    }
    sizes.current = next;
  }, [key, live]);
  return (
    <div class={`grid${stacked ? " stack" : ""}`} ref={grid} style={{ "--cols": stacked ? STACK_COLS : page.cols * 2, "--rows": page.rows * 2 }}>
      {page.widgets.map((w) => <Tile key={w.id} w={w} box={boxes.get(w.id)} />)}
    </div>
  );
}

export function useTheme(d: DeckConfig | null, accent?: string) {
  const tint = editing.value ? null : ambient.value;
  const screens = accentOf(d?.theme);
  useEffect(() => {
    if (d) document.documentElement.style.setProperty("--accent-raw", tint ?? accent ?? screens!);
  }, [screens, tint, accent]);
}

function useIdle(seconds: number, enabled: boolean, wakeOnly: boolean) {
  const [dim, setDim] = useState(false);
  const dimmed = useRef(false);
  dimmed.current = dim;
  useEffect(() => {
    if (!enabled || !seconds) return setDim(false);
    let timer = window.setTimeout(() => setDim(true), seconds * 1000);
    const touch = (e: Event) => {
      clearTimeout(timer);
      timer = window.setTimeout(() => setDim(true), seconds * 1000);
      if (dimmed.current && wakeOnly) {
        e.stopPropagation();
        e.preventDefault();
      }
      setDim(false);
    };
    window.addEventListener("pointerdown", touch, true);
    return () => {
      clearTimeout(timer);
      window.removeEventListener("pointerdown", touch, true);
    };
  }, [seconds, enabled, wakeOnly]);
  return dim;
}

function Banner() {
  const current = banner.value;
  const approvalId = current?.approval_id;
  const approval = approvalId && state.value.agents_approvals?.[approvalId];
  const last = useRef(current);
  if (current) last.current = current;
  const seconds = current?.sticky ? 45 : Number(state.value.notifications?.seconds) || 6;
  // The state may only catch up after the banner arrives: close once it was true and no longer is.
  const holds = Boolean(current?.until && resolve(state.value, current.until));
  const held = useRef<typeof current>(null);
  useEffect(() => {
    if (holds) held.current = current;
    else if (current && held.current === current) banner.value = null;
  }, [current, holds]);
  useEffect(() => {
    if (!current) return;
    const id = setTimeout(() => (banner.value = null), seconds * 1000);
    return () => clearTimeout(id);
  }, [current]);
  const n = last.current;
  const drag = useRef<{ x: number; y: number } | null>(null);
  const slide = (el: HTMLElement, dx: number, dy: number) => {
    el.style.transition = dx || dy ? "none" : "";
    el.style.transform = dx || dy ? `translate(${dx}px, ${Math.min(0, dy)}px)` : "";
    el.style.opacity = dx || dy ? String(Math.max(0.2, 1 - Math.hypot(dx, Math.min(0, dy)) / 220)) : "";
  };
  const tap = () => {
    banner.value = null;
    if (current) openNotification(current);
  };
  if (approvalId && current) return approval ? (
    <section class="banner banner-approval show" data-noswipe aria-label={t("hub.permission_request")}>
      <span class="banner-app">{current.app} · {approval.project}</span>
      <strong class="banner-title">{t("hub.permission_needed")}</strong>
      <button type="button" class="banner-close" aria-label={t("hub.hide_banner")}
        onClick={() => (banner.value = null)}><Icon name="x" size={18} /></button>
      <Approval key={approvalId} id={approvalId} />
    </section>
  ) : null;
  return (
    <button class={`banner${current ? " show" : ""}${n?.sticky ? " sticky" : ""}`} aria-live="polite" tabIndex={current ? 0 : -1}
      aria-hidden={!current} data-noswipe
      onPointerDown={(e) => { drag.current = { x: e.clientX, y: e.clientY }; e.currentTarget.setPointerCapture(e.pointerId); }}
      onPointerMove={(e) => drag.current && slide(e.currentTarget, e.clientX - drag.current.x, e.clientY - drag.current.y)}
      onPointerUp={(e) => {
        const d = drag.current;
        drag.current = null;
        slide(e.currentTarget, 0, 0);
        if (d && Math.hypot(e.clientX - d.x, e.clientY - d.y) < 8) tap();
        else if (d && (Math.abs(e.clientX - d.x) > 60 || d.y - e.clientY > 30)) banner.value = null;
      }}
      onPointerCancel={(e) => { drag.current = null; slide(e.currentTarget, 0, 0); }}
      onClick={(e) => e.detail === 0 && tap()}>
      {n && (
        <>
          <span class="banner-app">{n.app}</span>
          <span class="banner-title">{n.title}</span>
          {n.body && <span class="banner-body">{n.body}</span>}
        </>
      )}
    </button>
  );
}

const foreground = () => ({ app: String(state.value.system?.focus ?? ""), fullscreen: state.value.system?.fullscreen as boolean | undefined });

function ProfileSheet() {
  const d = deck.value!;
  const choice = profileChoice.value;
  const active = effectiveProfile.value;
  const choose = (id: string | null) => {
    profileChoice.value = pick(choice, id, foreground());
    openProfile();
    closeSheet();
  };
  const toggleLock = () => (profileChoice.value = choice.locked
    ? { ...choice, locked: false, dismissed: undefined }
    : { ...pick(choice, active), locked: true });
  const toggleFollow = () => {
    profileChoice.value = { ...choice, follow: !choice.follow, automatic: undefined, dismissed: undefined };
    if (active !== effectiveProfile.value) openProfile();
  };
  return (
    <div class="sheet-body">
      <h2 class="sheet-title">{t("hub.profiles")}</h2>
      <p class="sheet-sub">{t("hub.this_screen_shows")}</p>
      <div class="pf-keys" role="group" aria-label={t("hub.profiles")}>
        <button type="button" class={`pf-key${active ? "" : " on"}`} aria-pressed={!active} onClick={() => choose(null)}>
          <Icon name="grid" size={26} /><span>{t("hub.all_pages")}</span>
        </button>
        {(d.profiles ?? []).map((p) => (
          <button type="button" key={p.id} class={`pf-key${active === p.id ? " on" : ""}`} aria-pressed={active === p.id} onClick={() => choose(p.id)}>
            <Icon name={p.icon} size={26} /><span>{p.name}</span>
          </button>
        ))}
      </div>
      <div class="pf-keys pf-options">
        <button type="button" class={`pf-key${choice.locked ? " on" : ""}`} aria-pressed={choice.locked} onClick={toggleLock}>
          <Icon name="lock" size={22} /><span>{t("hub.keep_this_profile")}</span>
        </button>
        <button type="button" class={`pf-key${choice.follow ? " on" : ""}`} aria-pressed={choice.follow} disabled={choice.locked} onClick={toggleFollow}>
          <Icon name="app" size={22} /><span>{t("hub.follow_the_app_in_front")}</span>
        </button>
      </div>
      <p class="sheet-sub">{choice.locked ? t("hub.locked_this_screen_stays_on") : choice.follow ? t("hub.following_switches_when_you_bring") : t("hub.each_screen_keeps_its_own")}</p>
    </div>
  );
}

/** Switch profile with the app in front of the PC, never while the screen is touched, a sheet is open or an agent waits. */
function useFollow() {
  const touched = useRef(0);
  const checks = deck.value?.checks ?? "balanced";
  const every = checks === "custom" ? Math.min(Math.max((deck.value?.checks_custom?.focus ?? 0.25) * 1500, 250), 3000)
    : { minimal: 3000, light: 1500, balanced: 400, fast: 250 }[checks] ?? 400;
  useEffect(() => {
    let seen = "";
    let launches: Record<string, number> | undefined;
    const pending = new Set<string>();
    const touch = () => (touched.current = Date.now());
    window.addEventListener("pointerdown", touch, true);
    const id = setInterval(() => {
      const d = deck.value, choice = profileChoice.value;
      if (!d?.profiles?.length || editing.value || !online.value) return;
      const busy = Date.now() - touched.current < 5000 || !!sheet.value || !!banner.value?.approval_id || (state.value.agents?.attention ?? 0) > 0;
      const current = state.value.system?.profile_launches as Record<string, number> | undefined;
      if (current) {
        if (launches) {
          for (const [app, event] of Object.entries(current)) if (event && launches[app] !== event) pending.add(app);
        }
        launches = current;
      }
      if (!choice.follow || choice.locked) pending.clear();
      const front = foreground();
      const sample = JSON.stringify(front);
      const steady = sample === seen;
      seen = sample;
      if (!steady) return;
      const next = follow(eligible(d.profiles, (only) => testAll(state.value, only.conds, only.join)), { ...front, started: [...pending] }, choice, busy);
      if (!busy) pending.clear();
      if (next !== choice) {
        const switched = activeProfile(d.profiles, next, d.defaultProfile) !== effectiveProfile.value;
        profileChoice.value = next;
        if (switched) openProfile();
      }
    }, every);
    return () => {
      clearInterval(id);
      window.removeEventListener("pointerdown", touch, true);
    };
  }, [every]);
}

function SheetLayer() {
  const current = sheet.value;
  const last = useRef(current);
  if (current) last.current = current;
  useEffect(() => {
    if (!current) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && closeSheet();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [current]);
  const shown = last.current;
  const Component = shown?.component;
  return (
    <div class={`sheet${current ? " show" : ""}`} role="dialog" aria-modal="true" aria-hidden={!current} inert={!current} data-noswipe>
      {Component && <Component {...shown!.props} close={closeSheet} />}
      <button class="sheet-close" aria-label={t("editor.close")} onClick={closeSheet}>
        <Icon name="x" size={24} />
      </button>
    </div>
  );
}

let updatesTold = false;

function useUpdatesBanner() {
  const list = state.value.extension_updates as { title: string; to: { version: string } }[] | undefined;
  useEffect(() => {
    if (updatesTold || !list?.length || banner.value) return;
    updatesTold = true;
    const names = list.map((u) => `${u.title} ${u.to.version}`).join(", ");
    banner.value = { id: "extension-updates", app: "DashHub", title: t("hub.ext_updates_title"), body: t("hub.ext_updates_body", { names }), time: Date.now() / 1000 };
  }, [list, banner.value]);
}

export function Deck() {
  const d = deck.value;
  const track = useRef<HTMLDivElement>(null);
  const swipe = useRef<{ x: number; y: number; on: boolean; warm?: boolean; t?: number } | null>(null);
  useTheme(d);
  const dim = useIdle(d?.idle.seconds ?? 0, !editing.value, Boolean(d?.idle.wake_only));
  useFollow();
  useUpdatesBanner();
  const [intro, setIntro] = useState(true);
  const [navFor, setNavFor] = useState<string | null>(null);
  const profileId = effectiveProfile.value;
  useEffect(() => {
    const id = setTimeout(() => setIntro(false), INTRO_MS);
    return () => clearTimeout(id);
  }, []);
  useEffect(() => setNavFor((shown) => (shown === profileId ? shown : null)), [profileId]);
  // Only the page on screen is drawn. Its neighbours come back for the time of a swipe or a slide.
  const slideMs = SLIDE_MS[d?.transition ?? "normal"] ?? SLIDE_MS.normal;
  const [near, setNear] = useState<[number, number] | null>(null);
  const [full, toggleFull] = useFullscreen();
  const settling = useRef(0);
  const settle = () => {
    clearTimeout(settling.current);
    settling.current = window.setTimeout(() => {
      setNear(null);
      if (track.current) track.current.style.transition = "";
    }, (slideMs || RELEASE_MS) + 80);
  };
  const at = Math.min(pageIndex.value, Math.max(0, shownPages.value.length - 1));
  const from = useRef(at);
  useLayoutEffect(() => {
    const was = from.current;
    from.current = at;
    if (was === at || !slideMs) return;
    setNear((n) => [Math.min(was, at, n?.[0] ?? at), Math.max(was, at, n?.[1] ?? at)]);
    settle();
  }, [at]);
  useEffect(() => () => clearTimeout(settling.current), []);
  if (!d || intro) return <Boot text={t("hub.connecting_to_pc")} />;

  const pages = shownPages.value;
  const count = pages.length;
  const profile = d.profiles?.find((p) => p.id === profileId);
  const immersive = !editing.value && hidesNav(profile, navFor);
  const index = Math.min(pageIndex.value, count - 1);
  const shift = (dx: number, animate: boolean) => {
    const el = track.current;
    if (!el) return;
    // A released drag always glides, even with page animations off: a jump under the finger reads as a bug.
    el.style.transition = animate ? (slideMs ? "" : `transform ${RELEASE_MS}ms var(--ease)`) : "none";
    el.style.transform = `translateX(calc(${-index * 100}% + ${dx}px))`;
  };

  return (
    <div class={`deck deck-enter${immersive ? " immersive" : ""}${phone.value ? " phone" : ""}`} data-side={d.screen?.side ?? (phone.value ? "bottom" : "left")}
      style={{ "--slide": `${slideMs}ms`, "--rail": `${d.screen?.size ?? 60}px` }}>
      {immersive && (
        <button type="button" class="nav-show" data-noswipe aria-label={t("hub.show_navigation")} title={t("hub.show_navigation")}
          onClick={() => setNavFor(profile!.id)}>
          <Icon name="menu" size={20} />
          {!online.value && <span class="nav-show-off" />}
        </button>
      )}
      <nav class="rail" aria-label={t("editor.pages")} hidden={immersive}>
        {(d.profiles?.length ?? 0) > 0 && !pinnedPages.value.length && (
          <button type="button" class={`rail-btn rail-profile${profileChoice.value.locked ? " locked" : ""}`}
            aria-label={t("hub.profile_name", { name: profile?.name ?? t("hub.all_pages") })} title={profile?.name ?? t("hub.all_pages")}
            onClick={() => openSheet(ProfileSheet)}>
            <Icon name={profile?.icon ?? "layers"} size={22} />
          </button>
        )}
        {pages.map((p, i) => (
          <button key={p.id} class={`rail-btn${i === index ? " on" : ""}`} aria-label={p.name} aria-current={i === index ? "page" : undefined}
            onClick={() => goToPage(i)}>
            <Icon name={p.icon} size={24} />
          </button>
        ))}
        {canFullscreen() && (
          <button type="button" class={`rail-btn rail-fs${full ? " on" : ""}`} aria-pressed={full}
            aria-label={t("hub.fullscreen")} title={t("hub.fullscreen")} onClick={toggleFull}>
            <Icon name="fullscreen" size={22} />
          </button>
        )}
        {companionScreen && !editing.value ? (
          <a class="rail-btn rail-editor rail-companion" href="/_companion/settings" data-noswipe aria-label={t("android.screen_settings")} title={t("android.screen_settings")}>
            <Icon name="settings" size={22} />
          </a>
        ) : access.value === "admin" && (
          <a class="rail-btn rail-editor" href="/edit" aria-label={t("setup.open_the_editor")} title={t("setup.open_the_editor")}>
            <Icon name="settings" size={22} />
          </a>
        )}
        {access.value === "view" && (
          <button type="button" class="rail-btn rail-view" aria-label={t("hub.view_only_screen")} title={t("hub.view_only_screen")}
            onClick={() => say(t("hub.this_screen_can_only_view"))}>
            <Icon name="lock" size={20} />
          </button>
        )}
        {!online.value && (
          <span class="rail-off" title={t("hub.lost_connection_to_pc")}>
            <Icon name="alert" size={20} />
          </span>
        )}
        {!editing.value && profile?.immersive && navFor === profile.id && (
          <button type="button" class="rail-btn rail-immersive" aria-label={t("hub.hide_navigation")} title={t("hub.hide_navigation")}
            onClick={() => setNavFor(null)}>
            <Icon name="fullscreen" size={22} />
          </button>
        )}
      </nav>
      <main
        class="pages"
        onPointerDown={(e) => {
          if (!(e.target as HTMLElement).closest("[data-noswipe]")) swipe.current = { x: e.clientX, y: e.clientY, on: false };
        }}
        onPointerMove={(e) => {
          const s = swipe.current;
          if (!s) return;
          let dx = e.clientX - s.x;
          const dy = e.clientY - s.y, across = Math.abs(dx) > Math.abs(dy) * 1.5;
          // The neighbours are drawn a few pixels before the page moves, so that cost never lands on the first frame.
          if (!s.warm && Math.abs(dx) > 3 && across) {
            s.warm = true;
            clearTimeout(settling.current);
            setNear([index - 1, index + 1]);
          }
          if (!s.on && Math.abs(dx) > 8 && across) {
            s.on = true;
            s.t = e.timeStamp;
            s.x = e.clientX;
            dx = 0;
          }
          if (s.on) shift((index === 0 && dx > 0) || (index === count - 1 && dx < 0) ? dx / 4 : dx, false);
        }}
        onPointerUp={(e) => {
          const s = swipe.current;
          swipe.current = null;
          if (s?.warm && !s.on) settle();
          if (!s?.on) return;
          const dx = e.clientX - s.x;
          shift(0, true);
          settle();
          const far = Math.min(Math.max(e.currentTarget.clientWidth * 0.18, 60), 180);
          const flick = Math.abs(dx) > 30 && e.timeStamp - (s.t ?? 0) < 300;
          if (Math.abs(dx) > far || flick) goToPage(Math.min(count - 1, Math.max(0, index + (dx < 0 ? 1 : -1))));
        }}
        onPointerCancel={() => {
          swipe.current = null;
          shift(0, true);
          settle();
        }}
      >
        <div class="track" ref={track} style={{ transform: `translateX(${-index * 100}%)` }}>
          {pages.map((p, i) => {
            const live = i === index || (near !== null && i >= near[0] && i <= near[1]);
            return (
              <section key={p.id} class={`page${live ? "" : " away"}`} aria-label={p.name} aria-hidden={i !== index} inert={i !== index || Boolean(sheet.value)}>
                <PageGrid page={p} live={live} />
              </section>
            );
          })}
        </div>
      </main>
      <SheetLayer />
      <KeyboardLayer />
      <NumpadLayer />
      <Banner />
      <div class={`toast${toast.value ? " show" : ""}`} role="status">{toast.value}</div>
      <div class={`dim${dim && d.idle.wake_only ? " on" : ""}`} style={{ opacity: dim ? 1 - (d.idle.level ?? 0.2) : 0 }} />
      <LinkLayer />
    </div>
  );
}
