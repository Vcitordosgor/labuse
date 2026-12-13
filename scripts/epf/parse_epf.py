#!/usr/bin/env python
"""EPF-1 — parseur VERSIONNÉ des fiches d'acquisitions EPF Réunion.

Chaîne rejouable : PDF (data/epf/*.pdf, hors git) + rattachement cadastre (lecture seule) →
  · data/epf/epf_terrains.json        : tous les terrains extraits (rapport de collecte) ;
  · data/epf/epf_portages.json        : forme chargeur (une ligne par parcelle ACTUELLE rattachée) ;
  · src/labuse/ingestion/data/epf_portages_2021.json : snapshot VERSIONNÉ lu par le chargeur.

Aucune écriture base. DSN lecture seule = $LABUSE_DATABASE_URL ou postgresql:///labuse.
Usage : .venv/bin/python scripts/epf/parse_epf.py
"""
from __future__ import annotations
import fitz, re, json, glob, os, unicodedata
import psycopg

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PDF_DIR = os.path.join(ROOT, "data", "epf")
OUT_TERRAINS = os.path.join(PDF_DIR, "epf_terrains.json")
OUT_PORTAGES = os.path.join(PDF_DIR, "epf_portages.json")
OUT_SNAPSHOT = os.path.join(ROOT, "src", "labuse", "ingestion", "data", "epf_portages_2021.json")
DSN = os.environ.get("LABUSE_DATABASE_URL", "postgresql:///labuse").replace("postgresql+psycopg", "postgresql")

INSEE = {
    "saint-denis": ("Saint-Denis", "97411"), "sainte-marie": ("Sainte-Marie", "97418"),
    "sainte-suzanne": ("Sainte-Suzanne", "97420"), "salazie": ("Salazie", "97421"),
    "saint-andre": ("Saint-André", "97409"), "bras-panon": ("Bras-Panon", "97402"),
    "saint-benoit": ("Saint-Benoît", "97410"), "sainte-rose": ("Sainte-Rose", "97419"),
    "la-plaine-des-palmistes": ("La Plaine-des-Palmistes", "97406"),
    "saint-philippe": ("Saint-Philippe", "97417"), "saint-joseph": ("Saint-Joseph", "97412"),
    "petite-ile": ("Petite-Île", "97405"), "saint-pierre": ("Saint-Pierre", "97416"),
    "le-tampon": ("Le Tampon", "97422"), "saint-louis": ("Saint-Louis", "97414"),
    "entre-deux": ("L'Entre-Deux", "97403"), "cilaos": ("Cilaos", "97424"),
    "etang-sale": ("L'Étang-Salé", "97404"), "les-avirons": ("Les Avirons", "97401"),
    "saint-leu": ("Saint-Leu", "97413"), "trois-bassins": ("Les Trois-Bassins", "97423"),
    "saint-paul": ("Saint-Paul", "97415"), "le-port": ("Le Port", "97407"),
    "la-possession": ("La Possession", "97408"),
}
DATE = r"(\d{2}/\d{2}/\d{4})"
CONV = re.compile(r"\b(\d{2})\s+(\d{2})\s+(\d{2})\b")


def norm(t):
    return t.replace("\xa0", " ").replace("‑", "-")


def field(txt, label):
    m = re.search(label + r"\s*:?\s*", txt, re.I)
    if not m:
        return None
    rest = txt[m.end():]
    cut = re.search(r"\n[A-ZÉÀ][^\n]{0,40}\n?\s*:", rest)
    val = rest[:cut.start()] if cut else rest[:200]
    return " ".join(val.split()).strip(" :-") or None


# Nettoie un champ DESCRIPTIF (destination/programme/repreneur/avancement) du « bruit » de bas de
# fiche : (1) le n° de convention + ce qui suit (commune/numéro de page) ; (2) l'étiquette du champ
# SUIVANT quand le champ courant est VIDE (ex. « Programme : » vide → capte « Durée du portage… »).
# Les mots ambigus (COMMUNE/Repreneur/Équipements) ne coupent QUE sous leur forme d'étiquette (« : »)
# ou de phrase longue, jamais une valeur légitime (« Commune » repreneur, « Équipements publics »).
_DESC_STOP = re.compile(
    r"(Dur[ée]e du portage|Subventions accord|Situation au PPR|[ÉE]quipements environnants|"
    r"Caract[ée]ristiques g[ée]n[ée]rales|Informations compl[ée]|Nature du terrain|"
    r"Mode d['’]acquisition|FOND\s*:|Source\s*:|COMMUNE\s*:|LIEU-?DIT\s*:|Acquis le|"
    r"R[ée]troc[ée]d[ée] le|Zonage|Surface acquise|Repreneur\s*:|Avancement)", re.I)


def _clean_desc(v):
    if not v:
        return None
    v = re.split(r"\s*\d{2}\s+\d{2}\s+\d{2}\b", v, 1)[0]   # coupe le n° de convention et la suite
    m = _DESC_STOP.search(v)
    if m:
        v = v[:m.start()]                                  # coupe à l'étiquette suivante
    return v.strip(" :-") or None


def parse_refs(raw):
    """raw -> [(section, numero, partie, plage)], + flag plage. Anti-devinette :
    'a - b' (espaces) = plage (2 bornes seulement) ; 'a-b' collé = 2 parcelles ; (ex …p) = partie."""
    if not raw:
        return [], False
    raw = re.sub(r"\d{2}\s+\d{2}\s+\d{2}\s*[A-Za-z]?\s*$", "", raw).strip()
    had_ex = bool(re.search(r"\bex\b", raw, re.I))
    raw = re.sub(r"\(?\bex\b[^)]*\)?", " ", raw, flags=re.I)
    out, plage = [], False
    tokens = re.findall(r"([A-Z]{1,2})\s*((?:\d+\s*-\s*\d+|\d+-\d+|\d+)(?:\s*(?:p|pie|partie))?(?:\s*[,;&]\s*|\s+et\s+|\s+)*)+", raw)
    for sec, nums in tokens:
        for chunk in re.split(r"[,;]|\bet\b|&", nums):
            chunk = chunk.strip()
            if not chunk:
                continue
            partie = bool(re.search(r"\b(p|pie|partie)\b", chunk, re.I)) or had_ex
            m_sp = re.match(r"(\d+)\s+-\s+(\d+)", chunk)
            if m_sp:
                plage = True
                out.append((sec, m_sp.group(1), partie, True))
                out.append((sec, m_sp.group(2), partie, True))
                continue
            for n in re.findall(r"\d+", chunk):
                out.append((sec, n, partie, False))
    seen, uniq = set(), []
    for s, n, p, pl in out:
        if (s, n) in seen:
            continue
        seen.add((s, n))
        uniq.append({"section": s, "numero": n, "partie": p, "plage": pl})
    return uniq, plage


def idu(insee, section, numero):
    return f"{insee}000{section:>2}{int(numero):04d}"


def parse_pdfs():
    records = []
    for f in sorted(glob.glob(os.path.join(PDF_DIR, "*.pdf"))):
        base = os.path.basename(f)[:-4]
        d = fitz.open(f)
        for i in range(d.page_count):
            t = norm(d[i].get_text())
            acq = re.search(r"(?:Acquis le|Date d[’'`]acquisition)\s*:?\s*" + DATE, t, re.I)
            if not acq:
                continue
            rec = {"source_pdf": base, "page": i + 1,
                   "commune_fichier": INSEE.get(base, (None, None))[0],
                   "_commune_champ": field(t, r"Commune"),
                   "lieu_dit": field(t, r"(?:LIEU-DIT|Lieu-dit|Lieu‐dit|Lieu dit)"),
                   "date_acquisition": acq.group(1)}
            retro = re.search(r"R[ée]trocéd[ée] le\s*:?\s*" + DATE, t, re.I)
            retro_an = re.search(r"Ann[ée]e de r[ée]trocession\s*:?\s*(\d{4})", t, re.I)
            if retro:
                rec["date_retrocession"] = retro.group(1)
            elif retro_an and retro_an.group(1) not in ("", "0000"):
                rec["date_retrocession"] = retro_an.group(1)
            else:
                rec["date_retrocession"] = None
            rec["statut"] = "retrocede" if rec["date_retrocession"] else "en_portage"
            rec["repreneur"] = _clean_desc(field(t, r"Repreneur") or field(t, r"Dur[ée]e du portage\s*/\s*repreneur"))
            rec["destination"] = _clean_desc(field(t, r"Destination(?:\s*principale)?"))
            rec["programme"] = _clean_desc(field(t, r"(?:Programme|Projet)"))
            rec["avancement"] = _clean_desc(field(t, r"Avancement(?:\s*(?:projet|du projet))?"))
            rec["surface"] = field(t, r"Surface acquise")
            STOP = r"(?=\n\s*(?:Surface|Zonage|Destination|Nature|Situation|Projet|Informations|Source)\b|$)"
            refm = re.search(r"R[ée]f[ée]rence cadastrale\s*\n?\s*:\s*(.*?)" + STOP, t, re.S | re.I) \
                or re.search(r"\bCadastre\s*\n?\s*:\s*(.*?)" + STOP, t, re.S | re.I)
            raw = " ".join(refm.group(1).split()) if refm else None
            rec["ref_cadastrale_brute"] = raw
            conv = None
            if raw:
                cm = re.search(r"(\d{2})\s+(\d{2})\s+(\d{2})\s*[A-Za-z]?\s*$", raw)
                if cm:
                    conv = f"{cm.group(1)} {cm.group(2)} {cm.group(3)}"
            if not conv:
                allc = CONV.findall(t)
                conv = " ".join(allc[-1]) if allc else None
            rec["convention"] = conv
            rec["partie_mention"] = bool(
                (raw and re.search(r"\d+\s*p(ie)?\b", raw, re.I))
                or (raw and re.search(r"\(?\bex\b[^)]*\d+\s*p", raw, re.I))
                or re.search(r"(?:acqui|acquis|r[ée]troc[ée]?d?|r[ée]trocession)\w*[^.\n]{0,40}\ben partie\b", t, re.I))
            rec["refs"], rec["ref_plage"] = parse_refs(raw)
            records.append(rec)
    return records


def attacher_insee(records):
    nom_par_insee = {v[1]: v[0] for v in INSEE.values()}

    def _n(s):
        if not s:
            return ""
        s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
        s = re.sub(r"^(l['’ ]|les |le |la )", "", s)
        return re.sub(r"[^a-z]", "", s)
    insee_par_nom = {_n(v[0]): v[1] for v in INSEE.values()}
    for r in records:
        if r["source_pdf"] != "realisations":
            ins = INSEE.get(r["source_pdf"], (None, None))[1]
        else:
            ins = insee_par_nom.get(_n(r.get("_commune_champ")))
            if not ins and r["convention"]:
                cand = "974" + r["convention"].split()[0]
                ins = cand if cand in nom_par_insee else None
        r["insee"] = ins
        r["commune"] = nom_par_insee.get(ins) or r.get("commune_fichier")


def rattacher(records):
    """Lecture seule : résout chaque référence vers parcels (actuel) puis cadastre_historique."""
    c = psycopg.connect(DSN, connect_timeout=5)
    c.execute("SET default_transaction_read_only=on")
    cur = c.cursor()
    all_idus = set()
    for r in records:
        if not r["insee"]:
            continue
        for ref in r["refs"]:
            try:
                all_idus.add(idu(r["insee"], ref["section"], ref["numero"]))
            except Exception:
                pass
    all_idus = list(all_idus)
    present, hist = set(), set()
    for j in range(0, len(all_idus), 2000):
        batch = all_idus[j:j + 2000]
        cur.execute("SELECT idu FROM parcels WHERE idu = ANY(%s)", (batch,))
        present |= {x[0] for x in cur.fetchall()}
        cur.execute("SELECT DISTINCT idu FROM cadastre_historique WHERE idu = ANY(%s)", (batch,))
        hist |= {x[0] for x in cur.fetchall()}
    c.close()
    for r in records:
        for ref in r["refs"]:
            iu = idu(r["insee"], ref["section"], ref["numero"]) if r["insee"] else None
            ref["idu"] = iu
            ref["rattachement"] = ("actuel" if iu in present else
                                   "historique" if iu in hist else "non_rattachee")
        if not r["refs"]:
            r["rattachement_terrain"] = "ref_non_detaillee" if r["ref_cadastrale_brute"] else "aucune_ref"
        elif any(x["rattachement"] == "actuel" for x in r["refs"]):
            r["rattachement_terrain"] = "actuel"
        elif any(x["rattachement"] == "historique" for x in r["refs"]):
            r["rattachement_terrain"] = "historique"
        else:
            r["rattachement_terrain"] = "non_rattachee"
        r["a_partie"] = any(x["partie"] for x in r["refs"]) or r.get("partie_mention", False)


def _year(s):
    if not s:
        return None
    if len(s) == 4 and s.isdigit():
        return int(s)
    p = s.split("/")
    return int(p[-1]) if len(p) == 3 else None


def _iso(s):
    if not s or "/" not in s:
        return None
    d, m, y = s.split("/")
    return f"{y}-{m}-{d}"


def derive_portages(records):
    """Terrains communaux dédup. par (insee, convention) → une ligne par parcelle ACTUELLE rattachée.
    C'est la forme que charge epf_reunion.py (statut A lu en direct ailleurs, jamais ici)."""
    seen, terrains = set(), []
    for r in records:
        if r["source_pdf"] == "realisations":
            continue
        key = (r["insee"], r["convention"]) if r["convention"] else ("nc", r["source_pdf"], r["page"])
        if key in seen:
            continue
        seen.add(key)
        terrains.append(r)
    out = []
    for t in terrains:
        rp = t.get("repreneur")
        if rp:
            rp = re.sub(r"^\s*\d+\s*an\(?s?\)?\s*/\s*", "", rp).strip(" /-") or None
        for ref in t["refs"]:
            if ref.get("rattachement") != "actuel" or not ref.get("idu"):
                continue
            out.append({
                "idu": ref["idu"], "insee": t["insee"], "commune": t["commune"],
                "lieu_dit": t["lieu_dit"], "convention": t["convention"],
                "statut_fiche": t["statut"],
                "date_acquisition": _iso(t["date_acquisition"]),
                "annee_acquisition": _year(t["date_acquisition"]),
                "date_retrocession": _iso(t["date_retrocession"]) if t["date_retrocession"] and "/" in str(t["date_retrocession"]) else None,
                "annee_retrocession": _year(t["date_retrocession"]),
                "destination": t["destination"], "programme": t["programme"],
                "repreneur": rp, "avancement": t["avancement"],
                "ref_cadastrale_brute": t["ref_cadastrale_brute"],
                "partie": bool(ref.get("partie") or t.get("a_partie")),
                "source_pdf": t["source_pdf"], "millesime": "2021",
            })
    return out


def main():
    records = parse_pdfs()
    attacher_insee(records)
    rattacher(records)
    with open(OUT_TERRAINS, "w") as fh:
        json.dump(records, fh, ensure_ascii=False, indent=1)
    portages = derive_portages(records)
    for path in (OUT_PORTAGES, OUT_SNAPSHOT):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as fh:
            json.dump(portages, fh, ensure_ascii=False, indent=1)
    print(f"terrains={len(records)} -> {OUT_TERRAINS}")
    print(f"portages(idu rattaché actuel)={len(portages)} -> {OUT_PORTAGES} + {OUT_SNAPSHOT}")


if __name__ == "__main__":
    main()
