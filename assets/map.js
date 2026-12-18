// Fonds de carte IGN (Géoplateforme) partagés par la carte et l'itinéraire.
(function (root) {
  const wmts = (layer, fmt) => "https://data.geopf.fr/wmts?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0&LAYER=" + layer +
    "&STYLE=normal&TILEMATRIXSET=PM&TILEMATRIX={z}&TILEROW={y}&TILECOL={x}&FORMAT=" + fmt;
  const ATTR = '© <a href="https://www.ign.fr/">IGN</a> – Géoplateforme';
  function layers(L) {
    return {
      plan: L.tileLayer(wmts("GEOGRAPHICALGRIDSYSTEMS.PLANIGNV2", "image/png"), { maxZoom: 18, maxNativeZoom: 18, attribution: ATTR }),
      ortho: L.tileLayer(wmts("ORTHOIMAGERY.ORTHOPHOTOS.BDORTHO", "image/jpeg"), { maxZoom: 18, maxNativeZoom: 18, attribution: ATTR }),
      pentes: L.tileLayer(wmts("GEOGRAPHICALGRIDSYSTEMS.SLOPES.MOUNTAIN", "image/png"), { maxZoom: 18, maxNativeZoom: 17, opacity: 0.6, attribution: ATTR + " · carte des pentes" })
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
  root.IGNMap = { layers, watchTiles, pref, setBase, switcher };
})(window);
