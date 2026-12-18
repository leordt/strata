// Mesure d'audience sans cookie (GoatCounter) : pages vues et fonctionnalités utilisées, sans identifiant personnel.
// Désactivée si le visiteur l'a refusée (page Aide), ou si son navigateur demande de ne pas être suivi.
(function (root) {
  const CODE = "labonnetrace"; // compte GoatCounter : https://labonnetrace.goatcounter.com
  let off = false;
  try { off = localStorage.getItem("stats-off") === "1"; } catch (e) {}
  if (navigator.doNotTrack === "1" || navigator.globalPrivacyControl === true) off = true;
  const local = /^(localhost|127\.|0\.0\.0\.0)/.test(location.hostname) || location.protocol === "file:" || /claude|claudeusercontent/.test(location.hostname);
  const queue = [];
  function send(path, title) {
    const gc = root.goatcounter;
    if (gc && gc.count) gc.count({ path, title, event: true });
    else queue.push([path, title]);
  }
  if (CODE && !off && !local) {
    root.goatcounter = { no_onload: false, allow_local: false };
    const s = document.createElement("script");
    s.async = true; s.src = "https://gc.zgo.at/count.js"; s.dataset.goatcounter = "https://" + CODE + ".goatcounter.com/count";
    s.onload = () => { const t = setInterval(() => { if (root.goatcounter && root.goatcounter.count) { clearInterval(t); queue.splice(0).forEach(([p, ti]) => send(p, ti)); } }, 200); setTimeout(() => clearInterval(t), 5000); };
    document.head.appendChild(s);
  }
  // Un événement = un compteur. Jamais de texte saisi, de position ou de nom de personne.
  function ev(name, detail) {
    if (off || local || !CODE) return;
    const n = String(name).toLowerCase().replace(/[^a-z0-9/_-]+/g, "-");
    send("ev/" + n + (detail ? "/" + String(detail).toLowerCase().replace(/[^a-z0-9_-]+/g, "-") : ""), name);
  }
  // Clics sur les éléments marqués data-ev="nom".
  document.addEventListener("click", e => { const el = e.target.closest && e.target.closest("[data-ev]"); if (el) ev(el.dataset.ev, el.dataset.evd); }, true);
  root.Stats = {
    ev,
    get off() { return off; },
    set(v) { off = !!v; try { localStorage.setItem("stats-off", off ? "1" : "0"); } catch (e) {} }
  };
})(window);
