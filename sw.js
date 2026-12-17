// Garde le site et le dernier bulletin disponibles sans réseau.
const V = "neige-v4";
const SHELL = ["./", "index.html", "carte.html", "bulletin.html", "assets/common.js", "assets/fond.json", "itineraire.html", "sorties.html", "aide.html", "assets/reco.js", "assets/site.css", "assets/terrain.js", "assets/map.js",
  "vendor/leaflet.js", "vendor/leaflet.css", "manifest.webmanifest", "icons/icon-192.png", "data.json"];
self.addEventListener("install", e => e.waitUntil(caches.open(V).then(c => c.addAll(SHELL)).then(() => self.skipWaiting())));
self.addEventListener("activate", e => e.waitUntil(caches.keys().then(k => Promise.all(k.filter(x => x !== V).map(x => caches.delete(x)))).then(() => self.clients.claim())));
self.addEventListener("fetch", e => {
  const u = new URL(e.request.url);
  if (e.request.method !== "GET" || u.origin !== location.origin) return; // IGN et polices : réseau direct
  // Données et pages : réseau d'abord, cache en secours. Le reste : cache d'abord.
  const fresh = u.pathname.endsWith("data.json") || u.pathname.endsWith(".html") || u.pathname.endsWith("/");
  e.respondWith(fresh
    ? fetch(e.request).then(r => { const c = r.clone(); caches.open(V).then(x => x.put(e.request, c)); return r; }).catch(() => caches.match(e.request, { ignoreSearch: true }))
    : caches.match(e.request).then(r => r || fetch(e.request)));
});
