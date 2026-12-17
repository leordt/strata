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
  root.IGNMap = { layers, watchTiles };
})(window);
