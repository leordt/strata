"""Robot du soir : met à jour data.json avec les bulletins avalanche (BERA) de Météo-France.

Sources, dans l'ordre :
1. L'archive ouverte de Météo-France sur data.gouv.fr (fichiers XML, sans clé) :
   https://files.data.gouv.fr/meteofrance/data/BULLETIN/BRA/AAAA/MM/JJ/xml/
2. En secours, l'API DonneesPubliquesBRA du portail Météo-France, si une clé est
   fournie dans le secret MF_API_KEY du dépôt.

Le robot ne touche qu'aux bulletins, au vent et à la neige des 7 derniers jours.
Les autres rubriques de data.json (couches fragiles, journal, bilans) restent telles quelles.
Il écrit aussi robot.json, un petit compte rendu du dernier passage.

Bibliothèque standard Python uniquement : rien à installer.
"""

import json
import os
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone

ARCHIVE = "https://files.data.gouv.fr/meteofrance/data/BULLETIN/BRA"
API = "https://public-api.meteofrance.fr/public/DPBRA/v1/massif/BRA?id-massif={id}&format=xml"
UA = {"User-Agent": "labonnetrace-robot/1.0 (+https://labonnetrace.fr)"}
DIRS = {"N": "N", "NE": "NE", "E": "E", "SE": "SE", "S": "S", "SO": "SW", "SW": "SW", "O": "W", "W": "W", "NO": "NW", "NW": "NW"}
ORDRE = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
# Codes de « temps sensible » du bulletin (descriptif technique Météo-France).
CIEL = {0: "clair", 1: "peu nuageux", 2: "nuageux", 3: "très nuageux", 4: "couvert", 6: "voilé", 7: "mer de nuages",
        32: "brouillard", 38: "brouillard givrant", 51: "pluie faible", 53: "pluie forte", 58: "pluie et neige mêlées",
        59: "pluie verglaçante", 61: "neige faible", 63: "neige forte", 70: "averses", 71: "rares averses",
        77: "averses de pluie et neige mêlées", 80: "averses de neige", 85: "averses de grêle", 90: "orages", 99: "orages violents"}


def get(url, headers=None, timeout=40):
    req = urllib.request.Request(url, headers={**UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # suit les redirections (302 vers le stockage)
        return r.read()


def is_xml(b):
    return b.lstrip().lstrip(b"\xef\xbb\xbf").lstrip()[:5] == b"<?xml"


def txt(el):
    return re.sub(r"[ \t]+", " ", (el.text or "")).strip() if el is not None else ""


def brut(el):
    """Texte avec ses paragraphes, pour l'afficher tel quel."""
    if el is None or not (el.text or "").strip():
        return None
    t = re.sub(r"[ \t]+", " ", el.text).strip()
    return re.sub(r"\n\s*\n+", "\n\n", t)


def num(v):
    try:
        n = int(float(v))
        return n if n >= 0 else None
    except (TypeError, ValueError):
        return None


def day(s):
    return (s or "")[:10]


def phrase(s):
    s = (s or "").strip().rstrip(".")
    if s.isupper():
        s = s.capitalize()
    return s or None


# ---------- Lecture d'un bulletin XML ----------

def parse(raw):
    root = ET.fromstring(raw)
    A = root.attrib
    r = root.find("CARTOUCHERISQUE/RISQUE")
    if r is None:
        return None
    R = r.attrib
    rmax = num(R.get("RISQUEMAXI"))
    if not rmax:
        return None  # risque non estimé (début ou fin de saison)
    r1, r2, alt = num(R.get("RISQUE1")), num(R.get("RISQUE2")), num(R.get("ALTITUDE"))
    risque_bas, alt_limite = None, None
    if r1 and r2 and alt:
        loc1 = R.get("LOC1", "")
        bas = r1 if "<" in loc1 else r2 if "<" in R.get("LOC2", "") else min(r1, r2)
        if bas != rmax:
            risque_bas, alt_limite = bas, alt
    p = root.find("CARTOUCHERISQUE/PENTE")
    orient = [o for o in ORDRE if p is not None and p.attrib.get(o, "false") == "true"]

    stab = root.find("STABILITE")
    titre = phrase(txt(stab.find("TITRE"))) if stab is not None and stab.find("TITRE") is not None else None
    corps = txt(stab.find("TEXTESANSTITRE")) if stab is not None and stab.find("TEXTESANSTITRE") is not None else (txt(stab.find("TEXTE")) if stab is not None else "")
    sat = []
    if stab is not None and stab.find("SitAvalTyp") is not None:
        sat = [num(stab.find("SitAvalTyp").attrib.get(k)) for k in ("SAT1", "SAT2")]

    # Qualité et enneigement : le texte est découpé en rubriques « Enneigement : », « Limites skiables : », « État de la neige : ».
    q = txt(root.find("QUALITE/TEXTE"))
    # Les intitulés varient : « Qualité de la neige ce vendredi : », « État de la neige de surface : »…
    LAB = r"(Enneigement|Limites?[^:\n]{0,40}skiables?|[ÉE]tat de la neige[^:\n]{0,30}|Qualit[ée] de la neige[^:\n]{0,30}|Donn[ée]es observ[ée]es)\s*:"
    rub, parts = {}, re.split(LAB, q, flags=re.I)
    if parts and parts[0].strip():
        rub["enne"] = re.sub(r"\s+", " ", parts[0]).strip()
    for lab, val in zip(parts[1::2], parts[2::2]):
        k = "enne" if lab.lower().startswith("enn") else "limi" if lab.lower().startswith("lim") else "obs" if lab.lower().startswith("don") else "qual"
        v = re.sub(r"\s+", " ", val).strip()
        rub[k] = (rub[k] + " " + v).strip() if k in rub else v
    en = root.find("ENNEIGEMENT")
    hs, lim_txt = None, ""
    if en is not None:
        ln, ls = num(en.attrib.get("LimiteNord")), num(en.attrib.get("LimiteSud"))
        if ln or ls:
            lim_txt = "Limite d'enneigement : " + ", ".join(x for x in [f"{ln} m au nord" if ln else "", f"{ls} m au sud" if ls else ""] if x) + "."
        nv = {n.attrib.get("ALTI"): (num(n.attrib.get("N")), num(n.attrib.get("S"))) for n in en.findall("NIVEAU")}
        if nv and any(v[0] is not None or v[1] is not None for v in nv.values()):
            hs = {"nord": {a: v[0] for a, v in nv.items() if v[0] is not None},
                  "sud": {a: v[1] for a, v in nv.items() if v[1] is not None},
                  "approx": False, "date": day(en.attrib.get("DATE"))}
    enneigement = " ".join(x for x in [rub.get("enne", ""), ("Skiable : " + rub["limi"]) if rub.get("limi") else "", ("Observé : " + rub["obs"]) if rub.get("obs") else "", lim_txt] if x) or None
    qualite = rub.get("qual") or None

    valid = day(A.get("DATEVALIDITE") or txt(root.find("DateValidite")))
    redige = A.get("DATEBULLETIN", "")
    met = root.find("METEO")
    vent_prevu, iso0, meteo = None, None, None
    if met is not None:
        ech = [e.attrib for e in met.findall("ECHEANCE") if day(e.attrib.get("DATE")) == valid] or [e.attrib for e in met.findall("ECHEANCE")]
        a1, a2 = num(met.attrib.get("ALTITUDEVENT1")), num(met.attrib.get("ALTITUDEVENT2"))
        f1 = [num(e.get("FF1")) for e in ech if num(e.get("FF1")) is not None]
        f2 = [num(e.get("FF2")) for e in ech if num(e.get("FF2")) is not None]
        rng = lambda v: (f"{min(v)} à {max(v)} km/h" if min(v) != max(v) else f"{v[0]} km/h") if v else "?"
        dd = [DIRS.get(e.get("DD2", "").upper()) for e in ech if DIRS.get(e.get("DD2", "").upper())]
        vent_prevu = {"niveaux": [f"{a1} m" if a1 else "bas", f"{a2} m" if a2 else "haut"], "bas": rng(f1), "haut": rng(f2),
                      "direction": max(set(dd), key=dd.count) if dd else None}
        iso = [(e.get("DATE", "")[11:13], num(e.get("ISO0"))) for e in ech if num(e.get("ISO0"))]
        if iso:
            iso0 = " · ".join(f"{v} m ({int(h)}h)" for h, v in iso)
        meteo = {"alt": [a1, a2], "commentaire": txt(met.find("COMMENTAIRE")) or None, "echeances": []}
        for e in met.findall("ECHEANCE"):
            E = e.attrib
            if day(E.get("DATE")) != valid:
                continue
            code = num(E.get("TEMPSSENSIBLE"))
            meteo["echeances"].append({"h": int(E.get("DATE", "T00")[11:13] or 0), "ciel": code, "lib": CIEL.get(code),
                                       "iso0": num(E.get("ISO0")), "pluie_neige": num(E.get("PLUIENEIGE")), "mer_nuages": num(E.get("MERNUAGES")),
                                       "vent": [[num(E.get("FF1")), DIRS.get((E.get("DD1") or "").upper())], [num(E.get("FF2")), DIRS.get((E.get("DD2") or "").upper())]]})
    neige_prevue = None
    for n in root.findall("NEIGEFRAICHE/NEIGE24H"):
        if day(n.attrib.get("DATE")) == valid:
            mn, mx = num(n.attrib.get("SS24Min")), num(n.attrib.get("SS24Max"))
            if mx:
                alt_ss = root.find("NEIGEFRAICHE").attrib.get("ALTITUDESS", "1800")
                neige_prevue = f"{mn} à {mx} cm à {alt_ss} m" if mn != mx else f"{mx} cm à {alt_ss} m"

    j2 = None
    if num(R.get("RISQUEMAXIJ2")):
        j2 = {"date": day(R.get("DATE_RISQUE_J2")), "risque": num(R.get("RISQUEMAXIJ2")),
              "texte": txt(root.find("CARTOUCHERISQUE/CommentaireRisqueJ2")) or txt(root.find("CARTOUCHERISQUE/RisqueJ2"))}

    return {
        "id": num(A.get("ID")), "diffusion": A.get("DATEDIFFUSION", ""), "valid": valid,
        "bulletin": {
            "date": valid,
            "redige": redige[:10] + " " + str(int(redige[11:13] or 16)) + "h" if len(redige) >= 13 else redige,
            "titre": titre, "risque": rmax, "risque_bas": risque_bas, "alt_limite": alt_limite,
            "orientations": orient,
            "problemes": problemes(corps, sat, orient, alt_limite if risque_bas and risque_bas < rmax else None),
            "qualite": qualite, "enneigement": enneigement, "hs": hs,
            "vent_prevu": vent_prevu, "iso0": iso0, "neige_prevue": neige_prevue, "tendance": j2, "meteo": meteo,
            "stabilite": brut(stab.find("TEXTESANSTITRE") if stab is not None and stab.find("TEXTESANSTITRE") is not None else (stab.find("TEXTE") if stab is not None else None)),
            "resume": brut(root.find("CARTOUCHERISQUE/RESUME")),
        },
        "bsh": bsh(root),
    }


# Types de problèmes, repérés phrase par phrase dans le texte de stabilité du bulletin.
# Les codes SAT du XML ne sont pas documentés par Météo-France : on ne s'en sert pas.
TYPES = [
    ("Plaques à vent", r"plaques? (à|a) vent|neige (souffl[ée]e|vent[ée]e)|plaques? friables?|transport[ée]*s? par le vent|accumulations?|congères?|plaques?[^.]{0,40}(sous le )?vent"),
    ("Neige fraîche", r"(coul[ée]es?|avalanches?|plaques?|d[ée]parts?|purges?)[^.]{0,50}neige (fra[iî]che|r[ée]cente|nouvelle)|neige (fra[iî]che|r[ée]cente)[^.]{0,40}(instable|peu li[ée]e|mal li[ée]e|sans coh[ée]sion)"),
    ("Couche fragile persistante", r"couches? (fragiles?|faibles?)|persistant|grains? anguleux|faces planes|gobelets|givre de surface|sous-couches?[^.]{0,30}(fragile|sans coh|faible)|vieille neige[^.]{0,30}(sans coh|faible|fragile)"),
    ("Neige humide", r"neige (humide|mouill[ée]e)|(coul[ée]es?|avalanches?|d[ée]parts?)[^.]{0,60}humid"),
    ("Glissement", r"glissement|plaques? de fond|avalanches? de fond|partent du sol"),
]


def problemes(corps, sat, orient, alt_min):
    texte = re.sub(r"[ \t]+", " ", corps or "")
    # On lit d'abord les déclenchements provoqués (ce qui concerne le skieur), puis le reste.
    blocs = re.split(r"(?=D[ée]clenchements provoqu|D[ée]parts spontan|Autres\s*:)", texte, flags=re.I)
    blocs.sort(key=lambda b: 0 if re.match(r"D[ée]clenchements provoqu", b.strip(), re.I) else 1)
    phrases = []
    for b in blocs:
        b = re.sub(r"^\s*(D[ée]clenchements provoqu[ée]s|D[ée]parts spontan[ée]s|Autres)\s*:\s*", "", b.strip(), flags=re.I)
        phrases += [re.sub(r"^[*•\-–]\s*", "", x.strip()) for x in re.split(r"(?<=[.!?])\s+|\n+", b) if len(x.strip()) > 3]
    out = []
    for i, ph in enumerate(phrases):
        for nom, rx in TYPES:
            if any(o["type"] == nom for o in out) or not re.search(rx, ph, re.I):
                continue
            d = ph if len(ph) > 90 or i + 1 >= len(phrases) else ph + " " + phrases[i + 1]
            if len(d) > 300:
                d = d[:297].rsplit(" ", 1)[0] + "…"
            item = {"type": nom, "detail": d, "orientations": orient or None}
            if alt_min and nom not in ("Neige humide", "Glissement"):
                item["alt_min"] = alt_min
            out.append(item)
    # Rien de reconnu alors que le bulletin parle de plaques ou d'instabilités : on le signale sans deviner le type.
    if not out:
        ph = next((x for x in phrases if re.search(r"plaques?|instab|d[ée]clench", x, re.I)), None)
        if ph:
            out.append({"type": "Plaques", "detail": ph if len(ph) <= 300 else ph[:297].rsplit(" ", 1)[0] + "…", "orientations": orient or None, **({"alt_min": alt_min} if alt_min else {})})
    return out


def bsh(root):
    """Vent et neige fraîche des 7 derniers jours (bloc BSH)."""
    jours = {}
    for e in root.findall("BSH/METEO/ECHEANCE") + root.findall("METEO/ECHEANCE"):
        d, f1, f2, dd = day(e.attrib.get("DATE")), num(e.attrib.get("FF1")), num(e.attrib.get("FF2")), DIRS.get(e.attrib.get("DD2", "").upper())
        if not d or f2 is None:
            continue
        j = jours.setdefault(d, [d, 0, 0, None])
        j[1] = max(j[1], f1 or 0)
        if f2 >= j[2]:
            j[2], j[3] = f2, dd
    neige = [(day(n.attrib.get("DATE")), num(n.attrib.get("SS24Min")), num(n.attrib.get("SS24Max"))) for n in root.findall("BSH/NEIGEFRAICHE/NEIGE24H")]
    alt = (root.find("BSH/NEIGEFRAICHE").attrib.get("ALTITUDESS", "1800") if root.find("BSH/NEIGEFRAICHE") is not None else "1800")
    return {"vent": [jours[k] for k in sorted(jours)], "neige": neige, "alt": alt}


# ---------- Récupération ----------

def from_archive(days, log):
    found = []
    for d in days:
        url = f"{ARCHIVE}/{d:%Y/%m/%d}/xml/"
        try:
            html = get(url).decode("utf-8", "replace")
        except Exception as e:  # dossier pas encore publié
            log.append(f"archive {d}: {type(e).__name__} {getattr(e, 'code', '')}".strip())
            continue
        # Liste au format page web (href) ou au format stockage S3 (<Key>).
        cands = re.findall(r'href="([^"]+\.xml)"', html, re.I) + re.findall(r"<Key>([^<]+\.xml)</Key>", html, re.I)
        names = sorted({c.rsplit("/", 1)[-1] for c in cands})
        log.append(f"archive {d}: {len(names)} fichiers")
        if not names:
            log.append("  réponse : " + re.sub(r"\s+", " ", html)[:400])
        for n in names:
            try:
                raw = get(url + n)
                if is_xml(raw):
                    found.append(raw)
            except Exception as e:
                log.append(f"  {n}: {type(e).__name__}")
    return found


def from_api(ids, key, log):
    found = []
    for i in ids:
        try:
            raw = get(API.format(id=i), {"apikey": key, "accept": "*/*"})
            if is_xml(raw):
                found.append(raw)
        except Exception as e:
            body = ""
            try:
                body = re.sub(r"\s+", " ", e.read().decode("utf-8", "replace"))[:200]
            except Exception:
                pass
            log.append(f"api {i}: {type(e).__name__} {getattr(e, 'code', '')} {body}".strip())
    log.append(f"api: {len(found)} bulletins")
    return found


def main(path="data.json"):
    D = json.load(open(path, encoding="utf-8"))
    bynum = {m["num"]: m for m in D["massifs"]}
    paris = timezone(timedelta(hours=1))
    now = datetime.now(paris)
    today = now.date()
    log = []
    raws = from_archive([today - timedelta(days=1), today], log)
    src = "archive data.gouv.fr"
    parsed = {}
    for raw in raws:
        try:
            b = parse(raw)
        except ET.ParseError:
            continue
        if b and b["id"] in bynum:
            k = (b["id"], b["valid"])
            if k not in parsed or b["diffusion"] > parsed[k]["diffusion"]:
                parsed[k] = b
    # Bulletin attendu : celui du lendemain après 16h, sinon celui du jour.
    target = (today + timedelta(days=1 if now.hour >= 16 else 0)).isoformat()
    have = {k[0] for k in parsed if k[1] == target}
    key = os.environ.get("MF_API_KEY", "").strip()
    if not key:
        log.append("api: pas de clé MF_API_KEY")
    if key and len(have) < len(bynum):
        for raw in from_api([n for n in bynum if n not in have], key, log):
            try:
                b = parse(raw)
            except ET.ParseError:
                continue
            if b and b["id"] in bynum:
                k = (b["id"], b["valid"])
                if k not in parsed or b["diffusion"] > parsed[k]["diffusion"]:
                    parsed[k] = b
                    src = "archive data.gouv.fr + API Météo-France"

    changed = 0
    for (i, valid), b in sorted(parsed.items(), key=lambda kv: kv[1]["diffusion"]):
        m = bynum[i]
        nb = {"massif": m["id"], **b["bulletin"], "source": f"https://skitour.fr/neige/bulletin_avalanche_{m['num']}.pdf"}
        old = next((x for x in D["bulletins"] if x["massif"] == m["id"] and x["date"] == valid), None)
        if old == nb:
            continue
        D["bulletins"] = [x for x in D["bulletins"] if not (x["massif"] == m["id"] and x["date"] == valid)] + [nb]
        changed += 1
        # Vent et neige des 7 derniers jours, depuis le bulletin le plus récent.
        h = b["bsh"]
        if h["vent"]:
            v = D.setdefault("vent", {}).setdefault(m["id"], {"niveaux": nb["vent_prevu"]["niveaux"] if nb["vent_prevu"] else ["bas", "haut"], "jours": []})
            v["niveaux"] = nb["vent_prevu"]["niveaux"] if nb["vent_prevu"] else v["niveaux"]
            seen = {j[0]: j for j in v["jours"]}
            for j in h["vent"]:
                if j[0] <= valid:
                    seen[j[0]] = j
            v["jours"] = [seen[k] for k in sorted(seen)][-14:]
        if h["neige"]:
            tot = sum(x[2] or 0 for x in h["neige"])
            D.setdefault("neige7j", {})[m["id"]] = {"cumul": tot, "note": f"Cumul des 7 derniers jours à {h['alt']} m (fourchette haute du bulletin)"}

    # Ne garder que 60 jours d'historique.
    lim = (today - timedelta(days=60)).isoformat()
    D["bulletins"] = sorted([x for x in D["bulletins"] if x["date"] >= lim], key=lambda x: (x["date"], x["massif"]))
    if changed:
        D["maj"] = now.strftime("%Y-%m-%dT%H:%M")
        D["limites"] = [l for l in D.get("limites", []) if "PDF relayés par Skitour" not in l]
        note = "Les bulletins sont lus automatiquement dans les données ouvertes de Météo-France (XML) : épaisseurs de neige exactes. Les types de problèmes d'avalanche sont repérés dans le texte du bulletin."
        if note not in D["limites"]:
            D["limites"].insert(0, note)
        json.dump(D, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    status = {"passage": now.strftime("%Y-%m-%dT%H:%M"), "source": src if parsed else None, "bulletins_lus": len(parsed),
              "mis_a_jour": changed, "dates": sorted({k[1] for k in parsed}), "journal": log[-40:]}
    # Pays voisins (Suisse, Autriche, Tyrol du Sud…) : fichiers séparés, une panne ici ne bloque pas la France.
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import europe
        status.update(europe.main(os.path.dirname(os.path.abspath(path)) or "."))
    except Exception as e:
        status["europe"] = {"erreur": f"{type(e).__name__}: {e}"[:200]}
    json.dump(status, open("robot.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(status, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
