/* Night Reels service worker (v10). Offline first.
   - install: precache the whole app (shell, fonts, icons, example reels) in one versioned cache.
   - navigations: answered from the cached index.html at once, never from the network.
   - everything else: cache first, then network (and kept for next time).
   - updates: the new worker waits until the page says "SKIP_WAITING" (the "Tap to update" bar).
   Every path is relative to this file, so it works from a subfolder such as GitHub Pages /night-reels/. */
const CACHE = "night-reels-v10";
const PRECACHE = [
  "./",
  "./index.html",
  "./rating.js",
  "./manifest.webmanifest",
  "./icons/apple-touch-icon.png",
  "./icons/favicon-32.png",
  "./icons/icon-192.png",
  "./icons/icon-512.png",
  "./icons/icon-maskable-512.png",
  "./fonts/ibm-plex-mono-normal-latin-cf8d2b.woff2",
  "./fonts/ibm-plex-mono-normal-latin-d53d00.woff2",
  "./fonts/ibm-plex-mono-normal-latin-ext-1da89f.woff2",
  "./fonts/ibm-plex-mono-normal-latin-ext-616b92.woff2",
  "./fonts/instrument-serif-italic-latin-52a6c2.woff2",
  "./fonts/instrument-serif-italic-latin-ext-fd6f40.woff2",
  "./fonts/instrument-serif-normal-latin-2d243d.woff2",
  "./fonts/instrument-serif-normal-latin-ext-28cfb3.woff2",
  "./fonts/manrope-normal-latin-66cfc0.woff2",
  "./fonts/manrope-normal-latin-ext-4f1857.woff2"
];
const SHELL = new URL("./index.html", self.location).href;

self.addEventListener("install", e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(PRECACHE.map(u => new Request(u, { cache: "reload" })))));
});

self.addEventListener("activate", e => {
  e.waitUntil(caches.keys()
    .then(keys => Promise.all(keys.filter(k => k.startsWith("night-reels-") && k !== CACHE).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});

self.addEventListener("message", e => { if (e.data && e.data.type === "SKIP_WAITING") self.skipWaiting(); });

// Videos ask for byte ranges; answer them from the cached whole file.
async function ranged(req, res) {
  const m = /bytes=(\d*)-(\d*)/.exec(req.headers.get("range") || "");
  if (!m) return res;
  const buf = await res.arrayBuffer(); const size = buf.byteLength;
  let start = m[1] === "" ? size - Number(m[2]) : Number(m[1]);
  let end = m[1] !== "" && m[2] !== "" ? Number(m[2]) : size - 1;
  start = Math.max(0, start); end = Math.min(size - 1, end);
  if (start > end) return new Response(null, { status: 416, headers: { "Content-Range": "bytes */" + size } });
  return new Response(buf.slice(start, end + 1), { status: 206, headers: {
    "Content-Type": res.headers.get("Content-Type") || "video/mp4",
    "Content-Range": `bytes ${start}-${end}/${size}`, "Content-Length": String(end - start + 1), "Accept-Ranges": "bytes" } });
}

self.addEventListener("fetch", e => {
  const req = e.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);

  if (req.mode === "navigate") {
    e.respondWith(caches.match(SHELL).then(hit => hit || fetch(req)));
    return;
  }
  if (url.origin !== self.location.origin) return;
  // films and their list change while you wait: network first, the cached copy only when offline
  if (url.pathname.includes("/renders/")) {
    e.respondWith((async () => {
      const cache = await caches.open(CACHE);
      try {
        const res = await fetch(req, { cache: "no-store" });
        if (res.ok && res.status === 200 && !req.headers.has("range") && !url.pathname.endsWith(".json")) cache.put(req, res.clone());
        return res;
      } catch (_) {
        const hit = await cache.match(req, { ignoreSearch: true });
        return hit ? (req.headers.has("range") ? ranged(req, hit) : hit) : Response.error();
      }
    })());
    return;
  }   // calls to Google go straight to the network

  e.respondWith((async () => {
    const cache = await caches.open(CACHE);
    const hit = await cache.match(req, { ignoreSearch: true });
    if (hit) return req.headers.has("range") ? ranged(req, hit) : hit;
    const res = await fetch(req);
    if (res.ok && res.status === 200 && !req.headers.has("range")) cache.put(req, res.clone());
    return res;
  })());
});
