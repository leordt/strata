#!/usr/bin/env python3
"""Bulletins d'avalanche des pays voisins (format européen CAAML v6).

Écrit deux fichiers à la racine du site :
- europe.json        : les bulletins des 3 derniers jours, région par région ;
- europe-zones.json  : les contours simplifiés des régions (rafraîchis tous les 30 jours).

Sources : SLF (Suisse), avalanche.report (Tyrol, Haut-Adige, Trentin, Carinthie…),
et le serveur commun des services européens (static.avalanche.report) pour les autres.
Contours et noms : EAWS regions (CC0).
"""
import hashlib, json, math, os, re, sys, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone

UA = {"User-Agent": "labonnetrace-robot/1.0 (+https://labonnetrace.fr)"}

# Services lus : code EAWS -> (pays, nom du service, page officielle)
SERVICES = {
    # Alpes
    "CH": ("Suisse", "SLF", "https://www.slf.ch"),
    "AT-07": ("Autriche", "Tyrol (LWD Tirol)", "https://avalanche.report"),
    "IT-32-BZ": ("Italie", "Haut-Adige (Lawinenwarndienst Südtirol)", "https://avalanche.report"),
    "IT-32-TN": ("Italie", "Trentin (Meteotrentino)", "https://avalanche.report"),
    "IT-23": ("Italie", "Val d'Aoste (Regione Valle d'Aosta)", "https://bollettini.aineva.it"),
    "IT-21": ("Italie", "Piémont (ARPA Piemonte)", "https://bollettini.aineva.it"),
    "IT-25": ("Italie", "Lombardie (ARPA Lombardia)", "https://bollettini.aineva.it"),
    "IT-34": ("Italie", "Vénétie (ARPAV)", "https://bollettini.aineva.it"),
    "IT-36": ("Italie", "Frioul-Vénétie julienne (FVG)", "https://bollettini.aineva.it"),
    "IT-57": ("Italie", "Marches, Apennins (Meteomont)", "https://bollettini.aineva.it"),
    "AT-02": ("Autriche", "Carinthie (LWD Kärnten)", "https://lawinenwarndienst.ktn.gv.at"),
    "AT-08": ("Autriche", "Vorarlberg (LWD Vorarlberg)", "https://warndienste.cnv.at/dibos/lawine/"),
    "AT-05": ("Autriche", "Salzbourg (LWD Salzburg)", "https://lawine.salzburg.at"),
    "AT-06": ("Autriche", "Styrie (LWD Steiermark)", "https://www.lawine-steiermark.at"),
    "AT-04": ("Autriche", "Haute-Autriche (LWD Oberösterreich)", "https://www.land-oberoesterreich.gv.at/lawinenwarndienst.htm"),
    "AT-03": ("Autriche", "Basse-Autriche (LWD Niederösterreich)", "https://www.lawinenwarndienst-niederoesterreich.at"),
    "DE-BY": ("Allemagne", "Bavière (Lawinenwarndienst Bayern)", "https://www.lawinenwarndienst-bayern.de"),
    "SI": ("Slovénie", "ARSO", "https://meteo.arso.gov.si/met/sl/avalanche/"),
    # Pyrénées sud
    "ES-CT": ("Espagne", "Catalogne (ICGC)", "https://www.icgc.cat/fr/Ciutada/Explora-Catalunya/Allaus"),
    "ES-CT-L": ("Espagne", "Val d'Aran (Lauegi)", "https://lauegi.report"),
    "ES": ("Espagne", "AEMET (Navarre, Aragon…)", "https://www.aemet.es/fr/eltiempo/prediccion/montana/boletin_peligro_aludes"),
    "ES-AR": ("Espagne", "Aragon (Gobierno de Aragón)", "https://www.aemet.es/fr/eltiempo/prediccion/montana/boletin_peligro_aludes"),
    "AD": ("Andorre", "Andorre (SMA)", "https://www.meteo.ad/estatneu"),
    # Nord et Est de l'Europe
    "NO": ("Norvège", "Varsom (NVE)", "https://www.varsom.no/en/"),
    "SE": ("Suède", "Lavinprognoser (Naturvårdsverket)", "https://www.lavinprognoser.se/en"),
    "FI": ("Finlande", "Ilmatieteen laitos (FMI)", "https://en.ilmatieteenlaitos.fi/avalanche-forecasts"),
    "IS": ("Islande", "Veðurstofa Íslands", "https://en.vedur.is/avalanches/forecast/"),
    "GB": ("Royaume-Uni", "Écosse (SAIS)", "https://www.sais.gov.uk"),
    "PL-12": ("Pologne", "Tatras (TOPR)", "https://lawiny.topr.pl"),
    "PL": ("Pologne", "Sudètes, Beskides (GOPR)", "https://www.gopr.pl"),
    "SK": ("Slovaquie", "SLP (HZS)", "https://www.laviny.sk"),
    "CZ": ("Tchéquie", "Horská služba", "https://www.horskasluzba.cz/cz/laviny"),
    "UA": ("Ukraine", "Carpates (UHMC)", "https://meteo.gov.ua"),
}
GROUPE = {"Suisse": "suisse", "Autriche": "autriche", "Italie": "italie", "Allemagne": "baviere", "Slovénie": "slovenie",
          "Espagne": "espagne", "Andorre": "espagne", "Norvège": "norvege", "Suède": "suede", "Finlande": "finlande",
          "Islande": "islande", "Royaume-Uni": "ecosse", "Pologne": "pologne", "Slovaquie": "slovaquie", "Tchéquie": "tchequie",
          "Ukraine": "ukraine"}
GROUPE_NOM = {"suisse": "Suisse", "autriche": "Autriche", "italie": "Italie", "baviere": "Bavière", "slovenie": "Slovénie",
              "espagne": "Espagne et Andorre", "norvege": "Norvège", "suede": "Suède", "finlande": "Finlande", "islande": "Islande",
              "ecosse": "Écosse", "pologne": "Pologne", "slovaquie": "Slovaquie", "tchequie": "Tchéquie", "ukraine": "Ukraine"}
# Massifs proches (Alpes, Pyrénées) : traduits en entier. Les autres : titres et problèmes seulement.
PROCHES = {"CH", "AT-07", "IT-32-BZ", "IT-32-TN", "IT-23", "IT-21", "IT-25", "IT-34", "IT-36", "AT-02", "AT-08", "AT-05",
           "AT-06", "AT-04", "AT-03", "DE-BY", "SI", "ES-CT", "ES-CT-L", "ES", "ES-AR", "AD"}
# Grands pays nordiques : contours plus simplifiés (côtes très découpées).
TOL = {"NO": 0.01, "SE": 0.01, "FI": 0.01, "IS": 0.01, "GB": 0.006}

NIVEAU = {"low": 1, "moderate": 2, "considerable": 3, "high": 4, "very_high": 5}
PROBLEME = {"new_snow": "Neige fraîche", "wind_slab": "Plaques à vent", "persistent_weak_layers": "Couche fragile persistante",
            "wet_snow": "Neige humide", "gliding_snow": "Glissement", "cornices": "Corniches"}
TENDANCE = {"increasing": "en hausse", "steady": "stable", "decreasing": "en baisse"}
ZONES_URLS = ["https://eaws.gitlab.io/eaws-regions/micro-regions/{p}_micro-regions.geojson.json",
              "https://eaws.gitlab.io/eaws-regions/micro-regions/latest/{p}_micro-regions.geojson.json",
              "https://eaws.gitlab.io/micro-regions/{p}_micro-regions.geojson.json",
              "https://gitlab.com/eaws/eaws-regions/-/raw/master/public/micro-regions/{p}_micro-regions.geojson.json",
              "https://regions.avalanches.org/micro-regions/{p}_micro-regions.geojson.json"]
NOMS_URLS = ["https://eaws.gitlab.io/eaws-regions/micro-regions_names/{l}.json",
             "https://eaws.gitlab.io/micro-regions_names/{l}.json",
             "https://gitlab.com/eaws/eaws-regions/-/raw/master/public/micro-regions_names/{l}.json",
             "https://regions.avalanches.org/micro-regions_names/{l}.json"]


def get(url, timeout=20):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def get_json(url, log, quiet=False):
    try:
        return json.loads(get(url).decode("utf-8"))
    except Exception as e:
        if not quiet:
            log.append(f"  {url.split('//')[1][:90]} : {type(e).__name__} {str(e)[:60]}")
        return None


def clean(s, n=None):
    if not s:
        return None
    # Restes de mise en forme Word (Suède notamment) : commentaires, styles, XML.
    s = re.sub(r"(?is)<!--.*?-->|<style.*?</style>|<xml>.*?</xml>", " ", s)
    s = re.sub(r"(?s)^\s*Normal\s+0\s+false.*?(\}\s*)+(?=[A-ZÅÄÖÉa-z])", "", s)
    s = re.sub(r"<br\s*/?>", "\n", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\n{3,}", "\n\n", s).strip()
    if n and len(s) > n:
        s = s[: n - 1].rsplit(" ", 1)[0] + "…"
    return s or None


def alt_of(v):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


# ---------- contours ----------

def dp(pts, tol):
    """Douglas-Peucker sur une liste de [lon, lat]."""
    if len(pts) < 3:
        return pts
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        a, b = stack.pop()
        ax, ay = pts[a]
        bx, by = pts[b]
        dx, dy = bx - ax, by - ay
        L = math.hypot(dx, dy) or 1e-12
        best, bi = -1, None
        for i in range(a + 1, b):
            px, py = pts[i]
            d = abs(dy * px - dx * py + bx * ay - by * ax) / L
            if d > best:
                best, bi = d, i
        if bi is not None and best > tol:
            keep[bi] = True
            stack += [(a, bi), (bi, b)]
    return [p for p, k in zip(pts, keep) if k]


def ring(r, tol):
    pts = [[round(x, 4), round(y, 4)] for x, y, *_ in r]
    if len(pts) < 4:
        return None
    # Anneau fermé : on coupe au point le plus éloigné du départ, sinon la simplification s'effondre.
    x0, y0 = pts[0]
    k = max(range(len(pts)), key=lambda i: (pts[i][0] - x0) ** 2 + (pts[i][1] - y0) ** 2)
    s = dp(pts[: k + 1], tol)[:-1] + dp(pts[k:], tol)
    if s[0] != s[-1]:
        s.append(s[0])
    return s if len(s) >= 4 else None


def centre(polys):
    # Centre approximatif : barycentre des sommets du plus grand anneau extérieur.
    big = max((p[0] for p in polys), key=len)
    xs, ys = [p[0] for p in big], [p[1] for p in big]
    return [round(sum(ys) / len(ys), 4), round(sum(xs) / len(xs), 4)]


def zones(log, today, which=None):
    names = {}
    for lang in ("en", "de", "fr"):  # le français écrase l'anglais quand il existe
        for u in NOMS_URLS:
            j = get_json(u.format(l=lang), log, quiet=True)
            if isinstance(j, dict) and j:
                names.update({k: v for k, v in j.items() if isinstance(v, str)})
                break
    feats, ok = [], []
    for p in (which or SERVICES):
        g = None
        for u in ZONES_URLS:
            g = get_json(u.format(p=p), log, quiet=True)
            if g and g.get("features"):
                break
        if not g or not g.get("features"):
            log.append(f"contours {p} : introuvables")
            continue
        n = 0
        for f in g["features"]:
            pr = f.get("properties") or {}
            rid = pr.get("id")
            if not rid:
                continue
            fin = pr.get("end_date")
            if fin and str(fin)[:10] <= today:
                continue
            deb = pr.get("start_date")
            if deb and str(deb)[:10] > today:
                continue
            geo = f.get("geometry") or {}
            raw = geo.get("coordinates") or []
            polys = raw if geo.get("type") == "MultiPolygon" else [raw]
            out = []
            for poly in polys:
                if not poly:
                    continue
                ext = ring(poly[0], TOL.get(p, 0.0025))
                if ext:
                    out.append([ext])
            if not out:
                continue
            feats.append({"type": "Feature", "properties": {"id": rid, "nom": names.get(rid) or rid, "service": p, "centre": centre(out)},
                          "geometry": {"type": "MultiPolygon", "coordinates": out}})
            n += 1
        ok.append(f"{p}:{n}")
    log.append("contours : " + " ".join(ok))
    return {"type": "FeatureCollection", "maj": today, "features": feats}


# ---------- hauteurs de neige mesurées ----------

def in_ring(x, y, ring_):
    ins = False
    j = len(ring_) - 1
    for i in range(len(ring_)):
        xi, yi = ring_[i]
        xj, yj = ring_[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-12) + xi:
            ins = not ins
        j = i
    return ins


def region_of(Z, lon, lat):
    for f in Z.get("features", []):
        for poly in f["geometry"]["coordinates"]:
            if in_ring(lon, lat, poly[0]):
                return f["properties"]["id"]
    return None


def stations(log):
    """Stations automatiques : SLF (Suisse, CC BY 4.0) et avalanche.report (Tyrol, Haut-Adige, Trentin, CC BY 4.0)."""
    out = []
    base = "https://measurement-api.slf.ch/public/api"
    st = get_json(base + "/imis/stations", log)
    ds = get_json(base + "/imis/daily-snow", log)
    if isinstance(st, list) and isinstance(ds, list):
        info = {s.get("code"): s for s in st if isinstance(s, dict)}
        n = 0
        for d in ds:
            s = info.get(d.get("station_code"))
            if not s or d.get("HS") is None or s.get("lat") is None:
                continue
            out.append({"n": s.get("label") or s.get("code"), "alt": alt_of(s.get("elevation")), "hs": round(d["HS"]),
                        "hn": round(d["HN_1D"]) if d.get("HN_1D") is not None else None,
                        "d": str(d.get("measure_date") or "")[:10], "lat": s["lat"], "lon": s["lon"], "src": "SLF"})
            n += 1
        log.append(f"stations SLF : {n}")
    g = get_json("https://static.avalanche.report/weather_stations/stations.geojson", log)
    if isinstance(g, dict):
        n = 0
        for f in g.get("features", []):
            pr = f.get("properties") or {}
            c = (f.get("geometry") or {}).get("coordinates") or []
            hs = pr.get("HS")
            if hs is None or len(c) < 2:
                continue
            try:
                hs = float(hs)
            except (TypeError, ValueError):
                continue
            if hs < 0 or hs > 1500:
                continue
            h24 = pr.get("HSD24")
            out.append({"n": pr.get("name"), "alt": alt_of(c[2]) if len(c) > 2 else None, "hs": round(hs),
                        "hn": round(float(h24)) if isinstance(h24, (int, float)) and h24 > 0 else None,
                        "d": str(pr.get("date") or "")[:10], "lat": c[1], "lon": c[0], "src": "avalanche.report",
                        "reg": pr.get("LWD-Region")})
            n += 1
        log.append(f"stations avalanche.report : {n}")
    return out


def neige_par_region(Z, sts):
    """Pour chaque région : jusqu'à 4 stations, réparties en altitude."""
    # Le SLF renvoie plusieurs jours par station : on ne garde que la mesure la plus récente.
    last = {}
    for s in sts:
        k = (s.get("src"), s.get("n"), s.get("alt"))
        if k not in last or (s.get("d") or "") > (last[k].get("d") or ""):
            last[k] = s
    sts = list(last.values())
    par = {}
    for s in sts:
        rid = region_of(Z, s["lon"], s["lat"])
        if rid:
            par.setdefault(rid, []).append(s)
    out = {}
    for rid, l in par.items():
        l = sorted([x for x in l if x.get("alt")], key=lambda x: x["alt"])
        if len(l) > 4:
            l = [l[round(i * (len(l) - 1) / 3)] for i in range(4)]
        out[rid] = [{k: x[k] for k in ("n", "alt", "hs", "hn", "d", "src")} for x in l]
    return out


# ---------- traduction (DeepL, clé facultative) ----------

LANGUE = "fr"            # langue des visiteurs ; d'autres viendront (en, de, it…)
BUDGET = 450000          # caractères par mois, sous la limite gratuite de DeepL (500 000)
COURTS = ("titre",)      # traduits en premier : titres, problèmes, tendance
LONGS = ("resume", "stabilite")


def h16(t):
    return hashlib.sha1(t.encode("utf-8")).hexdigest()[:16]


def deepl(texts, key, log):
    host = "https://api-free.deepl.com" if key.endswith(":fx") else "https://api.deepl.com"
    out = []
    for i in range(0, len(texts), 40):
        part = texts[i:i + 40]
        body = json.dumps({"text": part, "target_lang": LANGUE.upper(), "preserve_formatting": True}).encode("utf-8")
        req = urllib.request.Request(host + "/v2/translate", data=body, method="POST",
                                     headers={**UA, "Authorization": "DeepL-Auth-Key " + key, "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=40) as rsp:
            out += [(t.get("text"), (t.get("detected_source_language") or "").lower()) for t in json.loads(rsp.read().decode("utf-8")).get("translations", [])]
    return out


def traduire(jours, E, now, log):
    """Traduit en français les bulletins publiés dans une autre langue. Cache par texte, budget mensuel."""
    # Cache : les traductions déjà faites, retrouvées dans les bulletins des passages précédents.
    cache, langs = {}, {}
    for d in (E.get("jours_avant") or {}).values():
        for b in d.get("b", {}).values():
            o = b.get("orig") or {}
            for f, t in o.items():
                if b.get("lang"):
                    langs[h16(t)] = b["lang"]
                if f.startswith("p"):
                    i = int(f[1:])
                    pbs = b.get("problemes") or []
                    if i < len(pbs) and pbs[i].get("detail"):
                        cache[h16(t)] = pbs[i]["detail"]
                elif f == "tendance":
                    if b.get("tendance"):
                        cache[h16(t)] = b["tendance"]["texte"]
                elif b.get(f):
                    cache[h16(t)] = b[f]
    compte = E.get("deepl") or {}
    mois = now.strftime("%Y-%m")
    if compte.get("mois") != mois:
        compte = {"mois": mois, "car": 0}
    key = os.environ.get("DEEPL_API_KEY", "").strip()
    # Les morceaux à traduire, les courts d'abord.
    items = []  # (priorité, texte, setter)
    for d in jours.values():
        for b in d["b"].values():
            # Langue absente (Norvège, Suède, Écosse, Pologne…) : DeepL la détecte.
            if b.get("lang") == LANGUE:
                continue
            orig = b.setdefault("orig", {})
            near = b.get("service") in PROCHES
            pc = 0 if near else 1
            def put(field, idx=None, b=b, orig=orig):
                def f(fr):
                    if idx is None:
                        if field == "tendance":
                            orig.setdefault("tendance", b["tendance"]["texte"]); b["tendance"]["texte"] = fr
                        else:
                            orig.setdefault(field, b[field]); b[field] = fr
                    else:
                        orig.setdefault("p%d" % idx, b["problemes"][idx]["detail"]); b["problemes"][idx]["detail"] = fr
                return f
            for f in COURTS:
                if b.get(f) and f not in orig:
                    items.append((pc, b[f], put(f)))
            for i, pb in enumerate(b.get("problemes") or []):
                if pb.get("detail") and "p%d" % i not in orig:
                    items.append((pc, pb["detail"], put("detail", i)))
            if b.get("tendance") and b["tendance"].get("texte") and "tendance" not in orig:
                items.append((pc, b["tendance"]["texte"], put("tendance")))
            if near:  # textes longs : seulement pour les massifs proches
                for f in LONGS:
                    if b.get(f) and f not in orig:
                        items.append((2, b[f], put(f)))
    items.sort(key=lambda x: x[0])
    todo, setters, detected = [], {}, {}
    for prio, t, f in items:
        k = h16(t)
        if k in cache:
            f(cache[k])
            continue
        setters.setdefault(k, []).append(f)
        if k not in [h16(x) for x in todo]:
            # Textes courts : jusqu'au budget du mois. Textes longs : au prorata des jours écoulés,
            # pour ne pas épuiser le budget avant la fin du mois.
            lim = BUDGET if prio <= 1 else BUDGET * min(1, now.day / 30)
            if compte["car"] + sum(len(x) for x in todo) + len(t) > lim:
                continue
            todo.append(t)
    if todo and key:
        try:
            res = deepl(todo, key, log)
            for t, (fr, det) in zip(todo, res):
                if fr and det != LANGUE:
                    cache[h16(t)] = fr
                    for f in setters.get(h16(t), []):
                        f(fr)
                if det:
                    detected[h16(t)] = det
            compte["car"] += sum(len(t) for t in todo)
            log.append(f"traduction : {len(todo)} textes, {compte['car']} caractères ce mois")
        except Exception as e:
            log.append(f"traduction : {type(e).__name__} {str(e)[:80]}")
    elif todo:
        log.append("traduction : pas de clé DEEPL_API_KEY, textes laissés dans leur langue")
    # On marque les bulletins entièrement traduits ; les autres gardent leur langue d'origine.
    used = set()
    for d in jours.values():
        for b in d["b"].values():
            o = b.get("orig")
            if o is None:
                continue
            if not o:
                b.pop("orig")
                continue
            b["traduit"] = "DeepL"
            if not b.get("lang"):
                b["lang"] = next((detected.get(h16(v)) or langs.get(h16(v)) for v in o.values() if detected.get(h16(v)) or langs.get(h16(v))), None)
            for v in list(o.values()):
                used.add(h16(v))
    E["deepl"] = compte


def owner(rid):
    """Service propriétaire d'une région : le préfixe le plus long (ES-CT-L avant ES-CT avant ES)."""
    best = None
    for p in SERVICES:
        if rid == p or rid.startswith(p + "-") or (rid.startswith(p) and rid[len(p):len(p) + 1].isdigit()):
            if best is None or len(p) > len(best):
                best = p
    return best


# ---------- bulletins ----------

PARIS = timezone(timedelta(hours=1))


def jour(b, fallback):
    end = (b.get("validTime") or {}).get("endTime")
    try:
        t = datetime.fromisoformat(end.replace("Z", "+00:00")) - timedelta(hours=1)
        return t.astimezone(PARIS).date().isoformat()
    except Exception:
        return fallback


def convert(b, p):
    ratings = b.get("dangerRatings") or []
    vals = [NIVEAU.get(r.get("mainValue")) for r in ratings]
    vals = [v for v in vals if v]
    if not vals:
        return None
    risque = max(vals)
    haut = bas = None
    limite = None
    for r in ratings:
        v = NIVEAU.get(r.get("mainValue"))
        el = r.get("elevation") or {}
        if not v:
            continue
        if el.get("lowerBound") is not None:
            haut = max(haut or 0, v)
            limite = limite or el.get("lowerBound")
        elif el.get("upperBound") is not None:
            bas = max(bas or 0, v)
            limite = limite or el.get("upperBound")
    alt = alt_of(limite)
    risque_bas = bas if (bas and alt and bas < risque) else None
    if not alt:
        risque_bas = None
    probs, orient = [], []
    for pb in b.get("avalancheProblems") or []:
        t = PROBLEME.get(pb.get("problemType"))
        if not t:
            continue
        asp = [a for a in (pb.get("aspects") or []) if a in ("N", "NE", "E", "SE", "S", "SW", "W", "NW")]
        orient += [a for a in asp if a not in orient]
        el = pb.get("elevation") or {}
        item = {"type": t, "detail": clean(pb.get("comment"), 300) or "", "orientations": asp or None}
        lo, hi = alt_of(el.get("lowerBound")), alt_of(el.get("upperBound"))
        if lo:
            item["alt_min"] = lo
        elif el.get("lowerBound") == "treeline":
            item["alt_txt"] = "au-dessus de la limite de la forêt"
        if hi:
            item["alt_max"] = hi
        elif el.get("upperBound") == "treeline":
            item["alt_txt"] = "sous la limite de la forêt"
        if pb.get("validTimePeriod") == "later":
            item["moment"] = "plus tard dans la journée"
        probs.append(item)
    act = b.get("avalancheActivity") or {}
    snow = b.get("snowpackStructure") or {}
    tend = (b.get("tendency") or [{}])[0] or {}
    pub = b.get("publicationTime") or ""
    try:
        redige = datetime.fromisoformat(pub.replace("Z", "+00:00")).astimezone(PARIS).strftime("%Y-%m-%d %Hh")
    except Exception:
        redige = None
    sens = TENDANCE.get(tend.get("tendencyType"))
    ttxt = clean(tend.get("highlights") or tend.get("comment"), 300)
    return {
        "titre": clean(b.get("highlights") or act.get("highlights"), 220),
        "risque": risque, "risque_bas": risque_bas, "alt_limite": alt if risque_bas else None,
        "limite_txt": "limite de la forêt" if limite == "treeline" else None,
        "niveaux_txt": (f"{haut or risque} au-dessus de la limite de la forêt, {bas} en dessous" if limite == "treeline" and bas and bas < (haut or risque) else None),
        "orientations": orient or None, "problemes": probs,
        "resume": clean(act.get("comment"), 1500),
        "stabilite": clean(snow.get("comment"), 1500),
        "tendance": {"date": None, "risque": None, "sens": sens, "texte": (("Tendance " + sens + ". ") if sens else "") + (ttxt or "")} if (sens or ttxt) else None,
        "redige": redige, "lang": b.get("lang"),
        "service": p, "pays": SERVICES[p][0], "source_nom": SERVICES[p][1], "source": SERVICES[p][2],
    }


def sources(p, date):
    """Adresses à essayer, de la plus riche (texte en français) à la plus sûre."""
    out = []
    if p == "CH":
        # Bulletin en français valable le jour voulu (activeAt = midi ce jour-là).
        out.append(("slf", "https://aws.slf.ch/api/bulletin/caaml/fr/json?activeAt=" + urllib.parse.quote(f"{date}T12:00:00+01:00")))
    if p in ("AT-07", "IT-32-BZ", "IT-32-TN", "AT-02", "AT-08"):
        for lang in ("fr", "en"):
            out.append(("albina", f"https://avalanche.report/bulletins/{date}/{date}_{p}_{lang}_CAAMLv6.json"))
    out.append(("eaws", f"https://static.avalanche.report/eaws_bulletins/{date}/{date}-{p}.json"))
    return out


def main(root="."):
    now = datetime.now(PARIS)
    today = now.date()
    log = []
    zpath = os.path.join(root, "europe-zones.json")
    Z = None
    try:
        Z = json.load(open(zpath, encoding="utf-8"))
    except Exception:
        pass
    if not Z or not Z.get("features") or Z.get("maj", "") < (today - timedelta(days=30)).isoformat():
        nz = zones(log, today.isoformat())
        if nz["features"]:
            Z = nz
            json.dump(Z, open(zpath, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    else:
        # Services ajoutés depuis la dernière lecture des contours : on ne télécharge que les leurs.
        have = {f["properties"].get("service") for f in Z["features"]}
        missing = [p for p in SERVICES if p not in have]
        if missing:
            nz = zones(log, today.isoformat(), missing)
            if nz["features"]:
                Z["features"] += nz["features"]
                json.dump(Z, open(zpath, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    known = {f["properties"]["id"]: f["properties"] for f in (Z or {}).get("features", [])}

    epath = os.path.join(root, "europe.json")
    try:
        E = json.load(open(epath, encoding="utf-8"))
    except Exception:
        E = {}
    jours = E.get("jours", {})
    E["jours_avant"] = json.loads(json.dumps(jours))  # copie : sert de cache de traduction
    dates = [(today + timedelta(days=d)).isoformat() for d in (0, 1)]
    lus, noms = {}, {}
    for p in SERVICES:
        got = 0
        for d in dates:
            for kind, url in sources(p, d):
                j = get_json(url, log, quiet=(kind != "eaws"))
                bl = (j or {}).get("bulletins") if isinstance(j, dict) else None
                if not bl:
                    continue
                n = 0
                for b in bl:
                    regs = [r.get("regionID") for r in (b.get("regions") or []) if owner(r.get("regionID", "")) == p]
                    if not regs:
                        continue
                    c = convert(b, p)
                    if not c:
                        continue
                    jd = d
                    day = jours.setdefault(jd, {"b": {}, "r": {}})
                    # Identifiant = contenu : deux régions au bulletin identique partagent une seule copie.
                    bid = h16(json.dumps(c, sort_keys=True, ensure_ascii=False))
                    day["b"][bid] = c
                    for x in b.get("regions") or []:
                        if x.get("name") and x.get("regionID"):
                            noms[x["regionID"]] = x["name"]
                    for r in regs:
                        day["r"][r] = bid
                        if r not in known:
                            nm = next((x.get("name") for x in b.get("regions") if x.get("regionID") == r), None)
                            known[r] = {"id": r, "nom": nm or r, "service": p, "centre": None}
                    n += 1
                if n:
                    got += n
                    lus.setdefault(p, []).append(f"{d[5:]}:{kind}")
                    break
        if not got:
            log.append(f"{p} : aucun bulletin")
    # Noms manquants dans les contours : on prend ceux des bulletins.
    if Z and Z.get("features"):
        dirty = False
        for f in Z["features"]:
            pr = f["properties"]
            if pr.get("nom") in (None, "", pr["id"]) and noms.get(pr["id"]):
                pr["nom"] = noms[pr["id"]]
                dirty = True
        if dirty:
            json.dump(Z, open(zpath, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    # Purge : bulletins orphelins et jours anciens (on garde 3 jours).
    keep = sorted(jours)[-3:]
    jours = {d: jours[d] for d in keep}
    for d in jours.values():
        used = set(d["r"].values())
        d["b"] = {k: v for k, v in d["b"].items() if k in used}
    try:
        traduire(jours, E, now, log)
    except Exception as e:
        log.append(f"traduction : {type(e).__name__} {str(e)[:80]}")
    neige = E.get("neige") or {}
    try:
        sts = stations(log)
        if sts and Z:
            neige = neige_par_region(Z, sts)
    except Exception as e:
        log.append(f"stations : {type(e).__name__} {str(e)[:80]}")
    E = {"maj": now.strftime("%Y-%m-%dT%H:%M"), "groupes": GROUPE_NOM, "groupe_pays": GROUPE, "neige": neige,
         "deepl": E.get("deepl", {}),
         "services": {k: {"pays": v[0], "nom": v[1], "url": v[2]} for k, v in SERVICES.items()},
         "jours": jours}
    json.dump(E, open(epath, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    status = {"europe": {"passage": E["maj"], "lus": lus, "regions": sum(len(d["r"]) for d in jours.values()),
                         "contours": len((Z or {}).get("features", [])), "neige": len(neige), "journal": log[-30:]}}
    print(json.dumps(status, ensure_ascii=False, indent=1))
    return status


if __name__ == "__main__":
    main(*(sys.argv[1:] or ["."]))
