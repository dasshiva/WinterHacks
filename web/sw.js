// Geyser Roster service worker: makes the app installable and quick to open.
//
// Strategy: NETWORK FIRST for the app's own files, falling back to the cached
// copy only when offline. So a new Amplify deploy shows up on the next open,
// and the app still opens on a flaky hostel connection.
//
// API calls (the Lambda function URL, a different site) are never touched:
// roster data must always be live.

const CACHE = "geyser-roster-v3"; // bump when this file's caching rules change
const APP_FILES = [
  "./",
  "index.html",
  "styles.css",
  "manifest.json",
  "js/app.js",
  "js/api.js",
  "js/config.js",
  "js/install.js",
  "js/session.js",
  "js/time.js",
  "js/ui.js",
  "js/screens/welcome.js",
  "js/screens/create.js",
  "js/screens/join.js",
  "js/screens/today.js",
  "js/screens/settings.js",
  "icons/icon-192.png",
  "icons/icon-512.png",
  "icons/favicon.png",
];

self.addEventListener("install", (event) => {
  const fresh = APP_FILES.map((file) => new Request(file, { cache: "no-cache" }));
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(fresh)));
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  // Remove caches from older versions of this file.
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  const url = new URL(request.url);
  // Leave the API alone: on Amplify it's another site; with tests/local_server.py
  // it shares this address under /groups.
  if (request.method !== "GET" || url.origin !== self.location.origin) return;
  if (url.pathname.startsWith("/groups")) return;

  // cache: "no-cache" = always check with the server, never reuse a stale
  // copy from the browser's own HTTP cache.
  event.respondWith(
    fetch(new Request(request.url, { cache: "no-cache" }))
      .then((response) => {
        if (response.ok) {
          const copy = response.clone();
          caches.open(CACHE).then((cache) => cache.put(request, copy));
        }
        return response;
      })
      .catch((err) => {
        console.warn("[sw] network failed, serving cached copy of", url.pathname, String(err));
        return caches.match(request, { ignoreSearch: true })
          .then((cached) => cached || caches.match("index.html"));
      }),
  );
});
