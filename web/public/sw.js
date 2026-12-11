// DashHub's service worker. Browsers only run one on a secure origin (localhost, or HTTPS), never on http://<PC address>,
// so the Hub registers it only when window.isSecureContext is true.
// It changes one thing: when the PC can't be reached, opening the Hub shows offline.html instead of the browser's error page.
// Everything else, the API and the event stream included, goes to the network as if it weren't there.
const CACHE = "dashhub-offline-1";
const OFFLINE = "/offline.html";

const keep = () => caches.open(CACHE).then((cache) => cache.add(new Request(OFFLINE, { cache: "reload" })));

self.addEventListener("install", (event) => {
  event.waitUntil(keep().then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((names) => Promise.all(names.filter((name) => name !== CACHE).map((name) => caches.delete(name))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);
  if (event.request.mode !== "navigate" || url.origin !== self.location.origin || url.pathname !== "/") return;
  event.respondWith(
    fetch(event.request).then(
      (response) => {
        // The PC answered: refresh the offline page too, so it follows the build the PC serves.
        if (response.ok) event.waitUntil(keep().catch(() => {}));
        return response;
      },
      () => caches.match(OFFLINE).then((page) => page || Response.error()),
    ),
  );
});
