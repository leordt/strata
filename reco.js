// Idées de sorties : sélection d'itinéraires Camptocamp compatibles avec le bulletin.
// Ce sont des repères à partir des caractéristiques déclarées des fiches, pas un feu vert.
(function (root) {
  const T = root.Terrain;
  const RM = 6378137;
  const toMerc = (lon, lat) => [lon * Math.PI / 180 * RM, RM * Math.log(Math.tan(Math.PI / 4 + lat * Math.PI / 360))];

  // Anneaux d'un Polygon / MultiPolygon GeoJSON (lon, lat).
  function rings(g) {
    if (!g) return [];
    if (g.type === "Feature") return rings(g.geometry);
    if (g.type === "FeatureCollection") return g.features.flatMap(rings);
    if (g.type === "Polygon") return [g.coordinates];
    if (g.type === "MultiPolygon") return g.coordinates;
    return [];
  }
  function inRing(lon, lat, r) {
    let ins = false;
    for (let i = 0, j = r.length - 1; i < r.length; j = i++) {
      const [xi, yi] = r[i], [xj, yj] = r[j];
      if ((yi > lat) !== (yj > lat) && lon < (xj - xi) * (lat - yi) / (yj - yi) + xi) ins = !ins;
    }
    return ins;
  }
  function inPoly(p, g) {
    return rings(g).some(poly => inRing(p.lon, p.lat, poly[0]) && !poly.slice(1).some(h => inRing(p.lon, p.lat, h)));
  }
  // Distance approximative (m) d'un point au contour le plus proche.
  function distToPoly(p, g) {
    const k = Math.cos(p.lat * Math.PI / 180), m = 111320;
    const X = c => [(c[0] - p.lon) * m * k, (c[1] - p.lat) * m];
    let best = Infinity;
    rings(g).forEach(poly => poly.forEach(r => {
      for (let i = 1; i < r.length; i++) {
        const [ax, ay] = X(r[i - 1]), [bx, by] = X(r[i]), dx = bx - ax, dy = by - ay, l2 = dx * dx + dy * dy;
        const t = l2 ? Math.max(0, Math.min(1, -(ax * dx + ay * dy) / l2)) : 0;
        best = Math.min(best, Math.hypot(ax + t * dx, ay + t * dy));
      }
    }));
    return best;
  }
  function bbox(g, padM) {
    let a = [Infinity, Infinity, -Infinity, -Infinity];
    rings(g).forEach(poly => poly[0].forEach(([x, y]) => { a = [Math.min(a[0], x), Math.min(a[1], y), Math.max(a[2], x), Math.max(a[3], y)]; }));
    const [x0, y0] = toMerc(a[0], a[1]), [x1, y1] = toMerc(a[2], a[3]);
    return [x0 - padM, y0 - padM, x1 + padM, y1 + padM].map(Math.round);
  }

  // Fiche de la liste Camptocamp -> objet simple.
  function route(doc) {
    const loc = (doc.locales || []).find(l => l.lang === "fr") || (doc.locales || [])[0] || {};
    let pt = null;
    try { const c = JSON.parse(doc.geometry.geom).coordinates; pt = T.merc(c[0], c[1]); } catch (e) {}
    const range = (doc.areas || []).find(a => a.area_type === "range");
    const rloc = range && ((range.locales || []).find(l => l.lang === "fr") || (range.locales || [])[0]);
    return {
      id: doc.document_id, name: [loc.title_prefix, loc.title].filter(Boolean).join(" : ") || "Itinéraire " + doc.document_id,
      pt, range: rloc ? rloc.title : "", orientations: doc.orientations || [],
      zmax: doc.elevation_max || null, zmin: doc.elevation_min || null, dplus: doc.height_diff_up || null,
      rating: doc.ski_rating || null, expo: doc.ski_exposition || null, quality: doc.quality || "medium",
      hasTrace: !!(doc.geometry && doc.geometry.has_geom_detail),
      page: "https://www.camptocamp.org/routes/" + doc.document_id
    };
  }
  const ratingInt = r => r ? parseInt(String(r), 10) : null;

  // Classement d'un itinéraire face au bulletin du massif.
  // status : "ok" (compatible), "prudence", "non" (déconseillé avec ce bulletin), "hors" (pas de bulletin suivi)
  function classify(r, b) {
    const why = [];
    if (!b) return { status: "hors", why: ["Pas de bulletin suivi pour ce secteur"] };
    const lv = T.levelAt(b, r.zmax);
    const ri = ratingInt(r.rating) ?? 2;
    if (!r.rating) why.push("Cotation non renseignée : comptée comme 2");
    const o = r.orientations.filter(x => b.orientations.includes(x));
    if (!r.orientations.length) why.push("Orientations non renseignées");
    const probs = b.problemes.filter(p => (p.orientations || p.alt_min || p.alt_max) &&
      (!p.orientations || r.orientations.some(x => p.orientations.includes(x))) &&
      (!p.alt_min || !r.zmax || r.zmax >= p.alt_min) && (!p.alt_max || !r.zmin || r.zmin <= p.alt_max));
    const expo = /E[34]/.test(r.expo || "");
    let non = false;
    if (lv >= 4) non = ri >= 2;
    else if (lv === 3) non = ri >= 3 || (ri === 2 && o.length > 0);
    else if (lv === 2) non = ri >= 3 && o.length > 0;
    else non = ri >= 4 && o.length > 0;
    if (lv >= 2 && expo && o.length) non = true;
    const serious = probs.filter(p => !/glissement/i.test(p.type));
    let prudence = !non && ((ri >= 2 && o.length > 0) || (lv >= 3 && ri >= 2) || serious.length > 0 || (lv === 2 && ri >= 3) || (!r.orientations.length && lv >= 2));
    if (o.length) why.push("Orientations " + o.join(", ") + " citées par le bulletin");
    else if (r.orientations.length) why.push("Orientations " + r.orientations.join(", ") + " hors des plus exposées");
    probs.forEach(p => why.push(p.type + " possible sur ce secteur"));
    if (expo) why.push("Exposition " + r.expo + " : une chute ou une coulée aurait de lourdes conséquences");
    why.push("Risque " + lv + (b.alt_limite ? (r.zmax && r.zmax >= b.alt_limite ? " (au-dessus de " + b.alt_limite + " m)" : " (sous " + b.alt_limite + " m)") : ""));
    return { status: non ? "non" : prudence ? "prudence" : "ok", why, level: lv, steep: ri };
  }
  const QUAL = { great: 4, fine: 3, medium: 2, draft: 1, empty: 0 };
  function rank(a, b) {
    const S = { ok: 0, prudence: 1, non: 2, hors: 3 };
    return S[a.c.status] - S[b.c.status] || (QUAL[b.quality] || 0) - (QUAL[a.quality] || 0) || (a.km || 0) - (b.km || 0);
  }

  // Fréquentation : sorties publiées sur Camptocamp, rattachées aux itinéraires par leur titre
  // (même sommet et même voie) ou, à défaut, par la proximité du point (même sommet, moins de 1,5 km).
  const norm = t => String(t || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, "");
  function outing(doc) {
    const loc = (doc.locales || []).find(l => l.lang === "fr") || (doc.locales || [])[0] || {};
    let pt = null;
    try { const c = JSON.parse(doc.geometry.geom).coordinates; pt = T.merc(c[0], c[1]); } catch (e) {}
    const title = loc.title || "";
    return { id: doc.document_id, title, key: norm(title), prefix: norm(title.split(":")[0]), date: doc.date_end || doc.date_start || "", cond: doc.condition_rating || null, pt };
  }
  function attachFreq(routes, outs, today) {
    const day = s => { const [y, m, d] = s.split("-").map(Number); return Date.UTC(y, m - 1, d) / 864e5; };
    const t0 = day(today), dates = outs.map(o => o.date).filter(Boolean).sort();
    const span = dates.length ? Math.max(1, Math.round(t0 - day(dates[0]))) : 0;
    const keys = new Set(routes.map(r => norm(r.name)));
    routes.forEach(r => {
      const key = norm(r.name), pre = norm(r.name.split(":")[0]);
      // Titre identique, ou même sommet et point proche quand la sortie ne correspond exactement à aucun autre itinéraire.
      const m = outs.filter(o => o.key === key || (!keys.has(o.key) && o.prefix && o.prefix === pre && r.pt && o.pt && T.dist(r.pt, o.pt) < 1500));
      m.sort((a, b) => a.date < b.date ? 1 : -1);
      const n30 = m.filter(o => o.date && t0 - day(o.date) <= 30).length;
      r.freq = { n30, n: m.length, span, last: m[0] || null,
        level: !outs.length ? "inconnue" : n30 >= 5 ? "forte" : n30 >= 2 ? "moyenne" : "faible" };
    });
  }
  const FQ = { forte: 3, moyenne: 2, faible: 1, inconnue: 0 };
  // Tri : le classement face au bulletin passe toujours en premier, la fréquentation départage ensuite.
  function rankWith(pref) {
    const S = { ok: 0, prudence: 1, non: 2, hors: 3 };
    return (a, b) => S[a.c.status] - S[b.c.status] ||
      (pref === "calme" ? (a.freq ? a.freq.n30 : 0) - (b.freq ? b.freq.n30 : 0) : pref === "frequente" ? (b.freq ? b.freq.n30 : 0) - (a.freq ? a.freq.n30 : 0) : 0) ||
      rank(a, b);
  }
  // Météo d'un itinéraire pour la journée de ski (8h-14h), à partir des prévisions horaires d'Open-Meteo.
  const METEO = { beau: "☀️ Beau", variable: "🌤️ Éclaircies", nuageux: "⛅ Nuageux", couvert: "☁️ Couvert", averses: "🌦️ Quelques averses", pluie: "🌧️ Pluie", neige: "🌨️ Neige", vent: "💨 Vent fort", inconnu: "Météo indisponible" };
  function meteoResume(h, date, sansBas) {
    if (!h || !h.time) return null;
    const idx = h.time.map((t, i) => [t, i]).filter(([t]) => t.slice(0, 10) === date && +t.slice(11, 13) >= 8 && +t.slice(11, 13) <= 14).map(x => x[1]);
    if (!idx.length) return null;
    const v = k => idx.map(i => (h[k] || [])[i]).filter(x => x != null && isFinite(x));
    const avg = a => a.length ? a.reduce((s, x) => s + x, 0) / a.length : null, sum = a => a.reduce((s, x) => s + x, 0);
    const cloud = sansBas ? avg(idx.map(i => Math.max((h.cloud_cover_mid || [])[i] ?? 0, (h.cloud_cover_high || [])[i] ?? 0))) : avg(v("cloud_cover")), pr = sum(v("precipitation")), sn = sum(v("snowfall")), gs = v("wind_gusts_10m"), g = gs.length ? Math.max(...gs) : null, iso = avg(v("freezing_level_height"));
    let k, score;
    if (pr >= 2) { k = sn >= 1 ? "neige" : "pluie"; score = 4; }
    else if (g != null && g >= 60) { k = "vent"; score = 3.5; }
    else if (pr >= 0.3) { k = "averses"; score = 3; }
    else if (cloud == null) { k = "inconnu"; score = 2; }
    else if (cloud < 30) { k = "beau"; score = 0; }
    else if (cloud < 60) { k = "variable"; score = 1; }
    else if (cloud < 85) { k = "nuageux"; score = 2; }
    else { k = "couvert"; score = 2.5; }
    return { k, label: METEO[k], score, bad: score >= 2.5, cloud: cloud == null ? null : Math.round(cloud), pr: Math.round(pr * 10) / 10, sn: Math.round(sn * 10) / 10, g: g == null ? null : Math.round(g), iso: iso == null ? null : Math.round(iso / 100) * 100 };
  }
  // Plaisir de descente : estimation de la qualité de la neige, d'après les sorties récentes publiées,
  // le texte du bulletin, la neige fraîche des 7 derniers jours, l'orientation et la météo. Ce n'est qu'une indication.
  const OMBRE = ["N", "NE", "NW"], SOLEIL = ["SE", "S", "SW"];
  function plaisir(r, b, n7, w, today) {
    const day = s => { const [y, m, d] = s.split("-").map(Number); return Date.UTC(y, m - 1, d) / 864e5; };
    let s = 0, k = 0, spring = false; const why = [];
    const o = r.orientations || [], ombre = o.some(x => OMBRE.includes(x)), soleil = o.some(x => SOLEIL.includes(x));
    const C = { excellent: 3, good: 2, average: 1, poor: -0.5, awful: -1.5 }, CL = { excellent: "excellentes", good: "bonnes", average: "moyennes", poor: "mauvaises", awful: "très mauvaises" };
    const last = r.freq && r.freq.last;
    if (last && last.cond && C[last.cond] != null && last.date && day(today) - day(last.date) <= 10) {
      s += C[last.cond] * 1.5; k++; why.push("Conditions " + CL[last.cond] + " dans une sortie publiée le " + last.date.slice(8, 10) + "/" + last.date.slice(5, 7));
    }
    const t = ((b && b.qualite) || "") + " " + ((b && b.enneigement) || "");
    if (/poudr|neige (fra[iî]che|l[ée]g[èe]re|froide)/i.test(t) && ombre) { s += 1; k++; why.push("Neige froide ou poudreuse citée par le bulletin, et pentes à l'ombre"); }
    if (/printemps|moquette|transform[ée]e|d[ée]caill/i.test(t) && soleil) { s += 1; k++; spring = true; why.push("Neige de printemps citée par le bulletin, en pentes au soleil"); }
    if (/cro[uû]t|carton|neige dure|durcie|gel[ée]e|verglac|soupe|lourde|pel[ée]s?/i.test(t)) { s -= 0.5; k++; why.push("Le bulletin signale aussi de la neige difficile (croûte, neige dure ou lourde) par endroits"); }
    if (n7 && n7.cumul != null) {
      if (n7.cumul >= 15 && ombre) { s += n7.cumul >= 30 ? 1.5 : 1; k++; why.push("≈ " + n7.cumul + " cm de neige fraîche en 7 jours"); }
      else if (n7.cumul < 5) { s -= 0.25; why.push("Peu de neige fraîche ces 7 derniers jours"); }
    }
    if (w) { if (w.k === "beau") s += 0.5; if (w.k === "couvert" || w.k === "averses") { s -= 0.5; why.push("Lumière plate probable : relief moins lisible à la descente"); } if (w.k === "vent") { s -= 0.5; why.push("Vent fort : neige souvent travaillée"); } }
    if (!k) return { score: null, label: "Neige : pas d'info", why };
    const label = s >= 3 ? (spring ? "Moquette probable" : "Poudre probable") : s >= 1.5 ? "Belle neige possible" : s >= -0.5 ? "Neige mitigée" : "Neige pénible";
    return { score: Math.round(s * 10) / 10, label, why };
  }
  // Point d'accès (parking) d'une fiche détaillée.
  function accessPoint(doc) {
    const w = ((doc.associations || {}).waypoints || []).find(x => x.waypoint_type === "access");
    try { if (w) { const c = JSON.parse(w.geometry.geom).coordinates; return { ...T.merc(c[0], c[1]), name: ((w.locales || [])[0] || {}).title || "" }; } } catch (e) {}
    return null;
  }
  root.Reco = { plaisir, meteoResume, METEO, outing, attachFreq, rankWith, FQ, toMerc, rings, inPoly, distToPoly, bbox, route, classify, rank, accessPoint, ratingInt };
})(typeof window !== "undefined" ? window : globalThis);
