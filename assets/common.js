// Outils partagés : données des bulletins, dates relatives, résumé en clair.
(function (root) {
  const COL = { 1: "#9be15d", 2: "#ffe23a", 3: "#ff9a1f", 4: "#ff3b2f", 5: "#8a1010" };
  const LV = { 1: "Faible", 2: "Limité", 3: "Marqué", 4: "Fort", 5: "Très fort" };
  const FR = { N: "N", NE: "NE", E: "E", SE: "SE", S: "S", SW: "SO", W: "O", NW: "NO" };
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const pd = s => { const [y, m, d] = s.split("-").map(Number); return new Date(y, m - 1, d); };
  const fd = (s, o = { weekday: "short", day: "numeric", month: "short" }) => pd(s).toLocaleDateString("fr-FR", o);
  const iso = x => x.getFullYear() + "-" + String(x.getMonth() + 1).padStart(2, "0") + "-" + String(x.getDate()).padStart(2, "0");
  function rel(s, long) {
    const t = new Date(), a = iso(t), tm = iso(new Date(t.getFullYear(), t.getMonth(), t.getDate() + 1)), y = iso(new Date(t.getFullYear(), t.getMonth(), t.getDate() - 1));
    return s === a ? "Aujourd'hui" : s === tm ? "Demain" : s === y ? "Hier" : fd(s, long ? { weekday: "long", day: "numeric", month: "long" } : undefined);
  }
  const store = {
    get(k, d) { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch (e) { return d; } },
    set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} }
  };
  const norm = t => String(t || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
  const bulletinsOf = (D, id) => D.bulletins.filter(b => b.massif === id).sort((a, b) => a.date < b.date ? -1 : 1);
  const latest = (D, id) => { const l = bulletinsOf(D, id); return l[l.length - 1]; };
  // Bulletin d'un massif pour une date : exact, sinon dernier connu.
  const forDate = (D, id, date) => bulletinsOf(D, id).find(b => b.date === date) || latest(D, id);
  // Résumé en clair d'un bulletin (HTML, valeurs échappées).
  function brief(b) {
    const o = b.orientations || [], all8 = o.length === 8;
    const amin = b.alt_limite || Math.min(...b.problemes.map(p => p.alt_min || Infinity));
    const alt = isFinite(amin) ? " au-dessus de " + amin + " m" : "";
    const P = [];
    if (b.risque <= 1 && !o.length) P.push("<b>Risque faible.</b> Déclenchements surtout possibles sur de rares pentes très raides. Faible ne veut pas dire nul.");
    else P.push(`<b>Où être prudent :</b> pentes raides ${all8 ? "de toutes orientations" : "orientées " + o.map(x => FR[x]).join(", ")}${alt}.`);
    const types = [...new Set(b.problemes.map(p => p.type))].filter(t => t !== "Glissement");
    if (types.length) P.push(`<b>À surveiller :</b> ${esc(types.map(t => t.toLowerCase()).join(", "))}.`);
    const t = b.tendance;
    if (t && t.risque == null && t.sens) P.push(`<b>Tendance :</b> ${esc(t.sens)}.`);
    else if (t && t.date && t.risque != null && t.risque !== b.risque) P.push(`<b>${esc(rel(t.date))} :</b> risque ${t.risque} (${t.risque > b.risque ? "en hausse" : "en baisse"}).`);
    return P.map(x => `<p>${x}</p>`).join("");
  }
  // Contours officiels des massifs (Météo-France), chargés une seule fois.
  let massifsP = null;
  function loadMassifs() {
    if (!massifsP) massifsP = Promise.all([
      fetch("assets/massifs.json").then(r => { if (!r.ok) throw 0; return r.json(); }),
      loadEurope().then(e => e[1]).catch(() => null)
    ]).then(([g, z]) => z && z.features ? { type: "FeatureCollection", features: g.features.concat(z.features) } : g)
      .catch(() => (massifsP = null, null));
    return massifsP;
  }
  // Pays voisins : bulletins (europe.json) et contours (europe-zones.json) écrits par le robot.
  let euroP = null;
  function loadEurope() {
    if (!euroP) euroP = Promise.all([
      fetch("europe.json", { cache: "no-store" }).then(r => r.ok ? r.json() : null).catch(() => null),
      fetch("europe-zones.json").then(r => r.ok ? r.json() : null).catch(() => null)
    ]);
    return euroP;
  }
  // Ajoute les régions étrangères aux massifs, au même format, pour que carte, Vérifier et Trouver s'en servent.
  function withEurope(D) {
    if (!D || D._eu) return Promise.resolve(D);
    return loadEurope().then(([E, Z]) => {
      D._eu = true;
      if (!E || !Z || !Z.features) return D;
      const G = E.groupe_pays || {}, S = E.services || {};
      D.regions = Object.assign({}, D.regions || {});
      const seen = new Set(D.massifs.map(m => m.id));
      Z.features.forEach(f => {
        const p = f.properties, sv = S[p.service] || {}, g = G[sv.pays] || "europe";
        if (seen.has(p.id)) return;
        seen.add(p.id);
        D.massifs.push({ id: p.id, nom: p.nom, region: g, centre: p.centre, etranger: true, pays: sv.pays, zones: (sv.pays || "") + " · bulletin " + (sv.nom || p.service), service: p.service, stations: (E.neige || {})[p.id] || null });
        if (E.groupes && E.groupes[g]) D.regions[g] = E.groupes[g];
      });
      Object.entries(E.jours || {}).forEach(([d, j]) => Object.entries(j.r || {}).forEach(([rid, bid]) => {
        const b = j.b[bid];
        if (b && seen.has(rid)) D.bulletins.push(Object.assign({}, b, { massif: rid, date: d, etranger: true, orientations: b.orientations || [], problemes: b.problemes || [] }));
      }));
      D.europe = { maj: E.maj, services: S };
      return D;
    });
  }
  // Liste déroulante des massifs : France d'abord, puis les pays voisins.
  function massifOptions(D) {
    const R = D.regions || {}, by = {};
    D.massifs.forEach(m => (by[m.region || "alpes"] = by[m.region || "alpes"] || []).push(m));
    return Object.keys(by).sort((a, b) => (by[a][0].etranger ? 1 : 0) - (by[b][0].etranger ? 1 : 0))
      .map(k => `<optgroup label="${esc(R[k] || k)}">${by[k].slice().sort((a, b) => by[k][0].etranger ? a.nom.localeCompare(b.nom) : 0).map(m => `<option value="${esc(m.id)}">${esc(m.nom)}</option>`).join("")}</optgroup>`).join("");
  }
  function inRing(x, y, r) {
    let ins = false;
    for (let i = 0, j = r.length - 1; i < r.length; j = i++) {
      const [xi, yi] = r[i], [xj, yj] = r[j];
      if ((yi > y) !== (yj > y) && x < (xj - xi) * (y - yi) / (yj - yi) + xi) ins = !ins;
    }
    return ins;
  }
  // Identifiant du massif qui contient le point, ou null.
  function massifAt(G, lat, lon) {
    if (!G) return null;
    const f = G.features.find(f => f.geometry.coordinates.some(p => inRing(lon, lat, p[0]) && !p.slice(1).some(h => inRing(lon, lat, h))));
    return f ? f.properties.id : null;
  }
  root.Common = { COL, LV, FR, esc, pd, fd, iso, rel, store, norm, bulletinsOf, latest, forDate, brief, loadMassifs, massifAt, loadEurope, withEurope, massifOptions };
})(typeof window !== "undefined" ? window : globalThis);
