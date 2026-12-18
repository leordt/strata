// Fonds de carte IGN (Géoplateforme) partagés par la carte et l'itinéraire.
(function (root) {
  const wmts = (layer, fmt) => "https://data.geopf.fr/wmts?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0&LAYER=" + layer +
    "&STYLE=normal&TILEMATRIXSET=PM&TILEMATRIX={z}&TILEROW={y}&TILECOL={x}&FORMAT=" + fmt;
  const ATTR = '© <a href="https://www.ign.fr/">IGN</a> – Géoplateforme';
  function layers(L) {
    return {
      plan: L.tileLayer(wmts("GEOGRAPHICALGRIDSYSTEMS.PLANIGNV2", "image/png"), { maxZoom: 18, maxNativeZoom: 18, attribution: ATTR }),
      ortho: L.tileLayer(wmts("ORTHOIMAGERY.ORTHOPHOTOS.BDORTHO", "image/jpeg"), { maxZoom: 18, maxNativeZoom: 18, attribution: ATTR }),
      pentes: L.tileLayer(wmts("GEOGRAPHICALGRIDSYSTEMS.SLOPES.MOUNTAIN", "image/png"), { maxZoom: 18, maxNativeZoom: 17, opacity: 0.6, zIndex: 3, attribution: ATTR + " · carte des pentes" }),
      // Hors de France, l'IGN ne couvre pas : carte topographique OpenTopoMap.
      topo: L.tileLayer("https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png", { maxZoom: 18, maxNativeZoom: 17, subdomains: "abc", zIndex: 2, attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>, SRTM · style © <a href="https://opentopomap.org">OpenTopoMap</a> (CC-BY-SA)' })
    };
  }
  // Signale quand les tuiles ne chargent pas (aperçu hors ligne, réseau bloqué).
  function watchTiles(layer, onFail) {
    let ok = 0, bad = 0, told = false;
    layer.on("tileload", () => ok++);
    layer.on("tileerror", () => { bad++; if (!told && bad >= 4 && ok === 0) { told = true; onFail(); } });
  }
  // Plan IGN ou photo aérienne ; le choix est retenu sur l'appareil.
  const KEY = "fond";
  function pref() { try { return localStorage.getItem(KEY) === "ortho" ? "ortho" : "plan"; } catch (e) { return "plan"; } }
  function setBase(map, Ly, kind) {
    const on = kind === "ortho" ? Ly.ortho : Ly.plan, off = kind === "ortho" ? Ly.plan : Ly.ortho;
    if (map.hasLayer(off)) map.removeLayer(off);
    if (!map.hasLayer(on)) { on.addTo(map); on.bringToBack(); }
    try { localStorage.setItem(KEY, kind); } catch (e) {}
    return kind;
  }
  // Bouton Plan / Satellite posé sur la carte (Vérifier).
  function switcher(L, map, Ly, onChange) {
    let kind = setBase(map, Ly, pref());
    const C = L.Control.extend({
      options: { position: "topright" },
      onAdd() {
        const b = L.DomUtil.create("button", "basebtn");
        b.type = "button";
        const lab = () => { b.textContent = kind === "ortho" ? "Plan" : "Satellite"; b.setAttribute("aria-label", kind === "ortho" ? "Afficher le plan IGN" : "Afficher la photo aérienne"); };
        lab();
        L.DomEvent.disableClickPropagation(b);
        L.DomEvent.on(b, "click", () => { kind = setBase(map, Ly, kind === "ortho" ? "plan" : "ortho"); lab(); onChange && onChange(kind); });
        return b;
      }
    });
    new C().addTo(map);
    return () => kind;
  }
  // Bascule seule sur OpenTopoMap quand la carte est centrée hors de France (zoom 8 et plus).
  let frP = null;
  function inPoly(x, y, polys) {
    return polys.some(p => {
      let ins = false;
      const r = p[0];
      for (let i = 0, j = r.length - 1; i < r.length; j = i++) {
        const [xi, yi] = r[i], [xj, yj] = r[j];
        if ((yi > y) !== (yj > y) && x < (xj - xi) * (y - yi) / (yj - yi) + xi) ins = !ins;
      }
      return ins;
    });
  }
  function abroad(map, Ly, onChange) {
    if (!frP) frP = fetch("assets/fond.json").then(r => r.json()).then(g => {
      const f = g.features.find(f => f.properties && f.properties.fr);
      return f ? (f.geometry.type === "Polygon" ? [f.geometry.coordinates] : f.geometry.coordinates) : null;
    }).catch(() => null);
    let out = false;
    const check = () => frP.then(P => {
      if (!P) return;
      const c = map.getCenter(), o = map.getZoom() >= 8 && !inPoly(c.lng, c.lat, P);
      if (o === out) return;
      out = o;
      if (o) Ly.topo.addTo(map); else map.removeLayer(Ly.topo);
      onChange && onChange(o);
    });
    map.on("moveend", check);
    check();
    return () => out;
  }
  root.IGNMap = { layers, watchTiles, pref, setBase, switcher, abroad };
})(window);
