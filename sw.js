// Garde le site et le dernier bulletin disponibles sans réseau.
const V = "bonnetrace-v28";
const SHELL = ["./", "index.html", "carte.html", "bulletin.html", "assets/common.js", "assets/fond.json", "assets/massifs.json", "assets/fonts.css", "assets/fonts/barlow-latin-400-normal.woff2", "assets/fonts/barlow-latin-600-normal.woff2", "assets/fonts/barlow-condensed-latin-700-normal.woff2", "itineraire.html", "sorties.html", "aide.html", "apprendre.html", "assets/formation.js", "assets/stats.js", "sortie.html", "assets/reco.js", "assets/site.css", "assets/terrain.js", "assets/map.js",
  "vendor/leaflet.js", "vendor/leaflet.css", "manifest.webmanifest", "icons/icon-192.png", "data.json"];
self.addEventListener("install", e => e.waitUntil(caches.open(V).then(c => c.addAll(SHELL)).then(() => self.skipWaiting())));
self.addEventListener("activate", e => e.waitUntil(caches.keys().then(k => Promise.all(k.filter(x => x !== V).map(x => caches.delete(x)))).then(() => self.clients.claim())));
self.addEventListener("fetch", e => {
  const u = new URL(e.request.url);
  if (e.request.method !== "GET" || u.origin !== location.origin) return; // IGN et polices : réseau direct
  // Toujours le réseau d'abord, pour ne jamais mélanger d'anciens et de nouveaux fichiers ; le cache ne sert que hors connexion.
  e.respondWith(fetch(e.request).then(r => { if (r.ok) { const c = r.clone(); caches.open(V).then(x => x.put(e.request, c)); } return r; })
    .catch(() => caches.match(e.request, { ignoreSearch: true })));
});
