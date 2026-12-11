import { effect } from "@preact/signals";
import { lang, locale, t } from "./i18n";

// What a phone or tablet needs once the Hub is added to its home screen. Over http://<PC address> the browser treats the page
// as insecure: no service worker and no wake lock there, only the manifest and the Apple meta tags of index.html (see docs/SCREENS.md).

const PINNED = ["profile", "pages"];
// An installed app, or a phone or tablet in its browser. A tab on the PC itself must not keep the monitor on.
const SCREEN = "(display-mode: fullscreen), (display-mode: standalone), (display-mode: minimal-ui), (pointer: coarse)";

let lock: WakeLockSentinel | null = null;

async function keepAwake() {
  if (!("wakeLock" in navigator) || document.visibilityState !== "visible" || !matchMedia(SCREEN).matches || (lock && !lock.released)) return;
  try {
    lock = await navigator.wakeLock.request("screen");
  } catch {
    // Refused by the browser, for instance in battery saver mode. The screen then sleeps on its own timer.
    lock = null;
  }
}

export function homeScreen() {
  // Only the page the PC serves links its manifest: the demo on the website runs the same Hub and must not get any of this.
  const manifest = document.querySelector<HTMLLinkElement>('link[rel="manifest"]');
  if (!manifest) return;
  // A screen pinned to a profile or to some pages keeps them when its icon opens it.
  const query = new URLSearchParams(location.search);
  const kept = new URLSearchParams(PINNED.filter((kind) => query.get(kind)).map((kind) => [kind, query.get(kind)!]));
  if (String(kept)) manifest.href = `/manifest.webmanifest?${kept}`;

  // The browser drops the lock whenever the page is hidden: take it again each time it shows.
  void keepAwake();
  document.addEventListener("visibilitychange", () => void keepAwake());

  if (!window.isSecureContext || !("serviceWorker" in navigator)) return;
  // The offline page has no strings of its own: it shows these, in the language the PC last gave.
  effect(() => {
    void lang.value;
    localStorage.setItem("dashhub.offline", JSON.stringify({ lang: lang.value, locale: locale(), title: t("hub.pc_not_reachable"), body: t("hub.tries_again") }));
  });
  navigator.serviceWorker.register("/sw.js").catch(() => {});
}
