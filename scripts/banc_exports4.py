#!/usr/bin/env python3
"""EXPORTS-FIX-4 (Lot 0) — banc de cohérence des exports : un fait = une valeur, dans tous les documents.

Génère TOUS les documents de l'inventaire EXPORTS-AUDIT-4 sur les 3 parcelles témoins, par les MÊMES
routes que les boutons du front (API locale), extrait le texte (pdftotext -layout) et ÉCHOUE si :
  • un même fait a deux valeurs entre documents (bâti ou non, surface, nombre d'aléas, plancher mis en
    avant, reculs, prix du terrain nu, prix du neuf, charge foncière, propriétaire, emprise, hauteur) ;
  • un mot ou une tournure interdits (§4 de la relecture EXPORTS-AUDIT-4) apparaît ;
  • un refus fabrique un PDF (E13).

    # génération + contrôle (API du worktree, session du compte de test pour Bilan/Apporteur)
    python3 scripts/banc_exports4.py --base http://127.0.0.1:7730 --cookie-file /chemin/cookie.txt --out /tmp/banc
    # contrôle seul d'un dossier déjà généré (texte des PDF)
    python3 scripts/banc_exports4.py --controle-seul --out /tmp/banc

Code retour : 0 = vert ; 1 = au moins un écart. Rapport : <out>/banc.json et <out>/banc.md.
L'outil « Estimer un bien » (refonte à part, hors périmètre EXPORTS-FIX-4) est généré et contrôlé, mais
ses écarts sont rangés en « hors périmètre » (avertissements) et ne font pas échouer le banc.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

PARCELLES = [
    # (lettre, idu, voisine pour Comparatif/Assemblage)
    ("A", "97415000HM0085", "97415000HM0081"),
    ("B", "97406000AM0978", "97406000AM0977"),
    ("C", "97412000CL0347", "97412000CL0156"),
]
HORS_PERIMETRE = {"04-estimation"}   # outil Estimer un bien : refonte à part
# Faits produits par le MOTEUR de l'Étude de faisabilité (hors périmètre EXPORTS-FIX-4 : une autre session
# y travaille ; F5 « recul séparatif » n'est pas au Lot 1) : comptés en avertissement pour l'Étude seule.
HORS_PERIMETRE_FAIT = {
    "recul sur voie": {"13-etude-faisabilite"},
    "recul séparatif": {"13-etude-faisabilite"},
    "plancher mis en avant": {"13-etude-faisabilite"},   # « esquisse d'implantation », nommée
}

# ───────────────────────────── génération (mêmes routes que les boutons) ─────────────────────────────


class Client:
    def __init__(self, base: str, cookie: str | None):
        self.base = base.rstrip("/")
        self.cookie = cookie

    #: routes qui EXIGENT une session (compte) : Apporteur (signé du client) et Bilan. Les autres documents
    #: passent sans session (mode local), pour ne pas épuiser le plafond quotidien d'exports du compte de test.
    _AVEC_SESSION = ("/apporteur/", "/bilan/", "/courrier/")

    def req(self, method: str, path: str, body=None, timeout=900):
        data = json.dumps(body, ensure_ascii=False).encode() if body is not None else None
        h = {"Content-Type": "application/json"} if data else {}
        if self.cookie and path.startswith(self._AVEC_SESSION):
            h["Cookie"] = "labuse_session=" + self.cookie
        r = urllib.request.Request(self.base + path, data=data, method=method, headers=h)
        try:
            with urllib.request.urlopen(r, timeout=timeout) as resp:
                return resp.status, resp.read(), resp.headers.get("Content-Type", "")
        except urllib.error.HTTPError as e:
            return e.code, e.read(), e.headers.get("Content-Type", "")
        except Exception as e:  # noqa: BLE001
            return None, str(e).encode(), ""


def _detail(raw: bytes) -> str:
    try:
        d = json.loads(raw).get("detail")
    except Exception:  # noqa: BLE001
        return raw[:300].decode(errors="replace")
    if isinstance(d, dict):
        return d.get("message") or json.dumps(d, ensure_ascii=False)[:300]
    return d if isinstance(d, str) else json.dumps(d, ensure_ascii=False)[:300]


def generer(cli: Client, x: str, v: str, out: Path) -> list[dict]:
    """Génère les documents de la parcelle `x` dans `out` ; rend le journal (un document à la fois)."""
    out.mkdir(parents=True, exist_ok=True)
    q = urllib.parse.quote
    log: list[dict] = []

    def garde(num, nom, fichier, route, st, raw, ct, extra=None):
        e = {"num": num, "document": nom, "route": route, "http": st}
        doc = st == 200 and any(k in ct for k in ("pdf", "sheet", "zip"))
        if doc:
            (out / fichier).write_bytes(raw)
            e.update(etat="généré", fichier=fichier)
        else:
            e.update(etat="refusé", detail=_detail(raw) if raw else None)
            # E13 — un refus ne fabrique JAMAIS de PDF : un 200 « application/pdf » sur un refus serait vu
            # plus haut comme « généré » ; ici on note aussi le cas d'un 200 non-document.
        if extra:
            e.update(extra)
        log.append(e)
        return e

    def simple(num, nom, fichier, path):
        st, raw, ct = cli.req("GET", path)
        return garde(num, nom, fichier, "GET " + path, st, raw, ct)

    simple("01", "Dossier", "01-dossier.pdf", f"/dossier/{q(x)}.pdf")
    simple("02", "Gabarit", "02-gabarit.pdf", f"/gabarit/{q(x)}.pdf")
    st, raw, _ = cli.req("GET", f"/outils/gabarit/scene/{q(x)}")
    sid = json.loads(raw).get("scene_id") if st == 200 else None
    if sid:
        simple("03", "Gabarit — coupes", "03-gabarit-coupes.pdf",
               f"/outils/gabarit/scene/{q(x)}/coupes.pdf?sid={q(str(sid))}")
    else:
        log.append({"num": "03", "document": "Gabarit — coupes", "etat": "refusé", "http": st,
                    "detail": "pas de scène 3D (bouton absent)"})
    simple("04", "Estimation", "04-estimation.pdf", f"/analyse-annonce/{q(x)}.pdf")
    simple("05", "Apporteur", "05-apporteur.pdf", f"/apporteur/{q(x)}.pdf")
    simple("06", "Pré-dossier PC", "06-pre-dossier-pc.zip", f"/pre-dossier/{q(x)}.zip")
    simple("07", "Étude de zone (Docs)", "07-etude-zone.pdf", f"/etude-zone.pdf?idu={q(x)}&rayon_km=2")
    simple("08", "Étude de zone (outil)", "08-etude-zone-outil.pdf", f"/etude-zone.pdf?idu={q(x)}&rayon_km=1")
    simple("09", "Comparatif", "09-comparatif.pdf", f"/comparatif.pdf?idus={q(x + ',' + v)}")
    simple("10", "Assemblage", "10-assemblage.pdf", f"/assemblage.pdf?idus={q(x + ',' + v)}")

    # Bilan — écran pré-rempli (modèle) → calcul → « Exporter » (seulement si le bouton est actif).
    st, raw, _ = cli.req("GET", f"/bilan/{q(x)}/modele")
    if st != 200:
        for num, nom in (("11", "Bilan (PDF)"), ("12", "Bilan (Excel)")):
            log.append({"num": num, "document": nom, "etat": "refusé", "http": st, "detail": _detail(raw)})
    else:
        m = json.loads(raw)
        entrees = {
            "programme": {"terrain": (m.get("sourcee") or {}).get("terrain"), "surface_taxable": None,
                          "loyer": None, "sdp": None},
            "produits": [{"libelle": f"Produit {i}", "lots": None, "suv": None, "prix_ttc_m2_suv": None,
                          "tva": None} for i in (1, 2)],
            "postes": {pid: {"valeur": r.get("valeur"), "etat": "ratios", "tva": r.get("tva")}
                       for pid, r in (m.get("ratios_compte") or {}).items()},
            "mode": "marge", "marge_cible": None,
            "calendrier": {c["id"]: c.get("defaut") for c in (m.get("calendrier") or [])}}
        st2, raw2, _ = cli.req("POST", f"/bilan/{q(x)}/calcul", entrees)
        res = json.loads(raw2) if st2 == 200 else {}
        # Bouton actif = règle de l'écran (BilanEcran.exportDisponible), lue telle que servie.
        actif = bool(res.get("ca_ttc"))   # EXPORTS-FIX-4 (B1) — même règle que l'écran : pas de CA, pas d'export
        if not actif:
            for num, nom in (("11", "Bilan (PDF)"), ("12", "Bilan (Excel)")):
                log.append({"num": num, "document": nom, "etat": "refusé", "http": None,
                            "detail": "boutons « Exporter » grisés (chiffre d'affaires nul)"})
        else:
            st3, raw3, ct3 = cli.req("POST", f"/bilan/{q(x)}/generer", {**entrees, "empreinte": "banc"})
            if st3 != 200:
                for num, nom in (("11", "Bilan (PDF)"), ("12", "Bilan (Excel)")):
                    log.append({"num": num, "document": nom, "etat": "refusé", "http": st3,
                                "detail": _detail(raw3)})
            else:
                did = json.loads(raw3)["doc_id"]
                for num, nom, f, ext in (("11", "Bilan (PDF)", "11-bilan.pdf", "pdf"),
                                         ("12", "Bilan (Excel)", "12-bilan.xlsx", "xlsx")):
                    p = f"/bilan/{q(x)}.{ext}?doc_id={did}"
                    s4, r4, c4 = cli.req("GET", p)
                    garde(num, nom, f, "GET " + p, s4, r4, c4)

    # Étude de faisabilité — config de l'écran (collectif, maximum, 100 % T2, aérien) ; moteur NON modifié ici.
    cfg = {"idus": [x], "type_projet": "collectif", "stationnement": "aerien",
           "programme": {"mode": "maximum", "parts": {"T1": 0, "T2": 100, "T3": 0, "T4": 0},
                         "fixes": {"T1": 0, "T2": 0, "T3": 0, "T4": 0},
                         "lignes": [{"type": "T2", "nombre": 0, "surface_m2": 56}]}}
    st, raw, _ = cli.req("POST", "/modules/etude/async", cfg)
    etat = None
    if st == 200:
        sid = json.loads(raw)["study_id"]
        t0 = time.time()
        while time.time() - t0 < 600:
            s5, r5, _ = cli.req("GET", f"/modules/etude/job/{q(sid)}")
            etat = (json.loads(r5) if s5 == 200 else {}).get("etat")
            if etat in ("pret", "echec", "inconnu"):
                break
            time.sleep(2)
    if etat == "pret":
        st6, raw6, ct6 = cli.req("POST", "/modules/etude/pdf", cfg)
        garde("13", "Étude de faisabilité", "13-etude-faisabilite.pdf", "POST /modules/etude/pdf", st6, raw6, ct6)
    else:
        log.append({"num": "13", "document": "Étude de faisabilité", "etat": "refusé", "http": st,
                    "detail": f"analyse {etat}"})

    # Courrier — ajout du destinataire → relecture → « Télécharger l'aperçu PDF ».
    st, raw, _ = cli.req("POST", "/courrier/adressage", {"idus": [x]})
    res0 = ((json.loads(raw).get("resolutions") or [{}])[0]) if st == 200 else {}
    refus_ajout = {'nu', 'sans_adresse', 'sans_canal', 'inconnue', 'disparue', 'proprio_non_identifie',
                   'societe_radiee', 'siege_ferme', 'personne_publique'}
    if res0.get("bloque") and res0.get("code") in refus_ajout:
        log.append({"num": "14", "document": "Courrier", "etat": "refusé", "http": st,
                    "detail": f"ajout bloqué ({res0.get('code')})"})
    else:
        st, raw, _ = cli.req("POST", "/courrier/composer", {"idu": x})
        ap = json.loads(raw) if st == 200 else {}
        if st != 200:
            log.append({"num": "14", "document": "Courrier", "etat": "refusé", "http": st, "detail": _detail(raw)})
        else:
            modele = f"auto-{ap['ouverture']}" if ap.get("ouverture") else "auto"
            st7, raw7, ct7 = cli.req("POST", "/courrier/pdf", {"idu": x, "motif": modele,
                                                               "texte": ap.get("recto") or "(aperçu)"})
            garde("14", "Courrier", "14-courrier.pdf", "POST /courrier/pdf", st7, raw7, ct7)
    (out / "_log.json").write_text(json.dumps(log, ensure_ascii=False, indent=1))
    return log


# ───────────────────────────────────────── extraction du texte ─────────────────────────────────────────

def textes(dossier: Path) -> dict[str, str]:
    """{nom_document: texte} — PDF via pdftotext -layout ; ZIP : les PDF qu'il contient, concaténés."""
    t: dict[str, str] = {}
    for f in sorted(dossier.glob("*.pdf")):
        t[f.stem] = subprocess.run(["pdftotext", "-layout", str(f), "-"], capture_output=True,
                                   text=True).stdout
    for f in sorted(dossier.glob("*.zip")):
        parts = []
        with zipfile.ZipFile(f) as z:
            for n in z.namelist():
                if n.lower().endswith(".pdf"):
                    tmp = dossier / f"._zip_{Path(n).name}"
                    tmp.write_bytes(z.read(n))
                    parts.append(subprocess.run(["pdftotext", "-layout", str(tmp), "-"],
                                                capture_output=True, text=True).stdout)
                    tmp.unlink()
        t[f.stem] = "\n<<PDF>>\n".join(parts)   # chaque PDF du ZIP reste un document distinct
    return t


# ───────────────────────────────────────── faits ─────────────────────────────────────────

_NB = r"((?:\d{1,3}(?:[ \u00a0\u202f]\d{3})+|\d+)(?:,\d+)?)"


def _num(s: str) -> float:
    return float(s.replace(" ", "").replace(" ", "").replace(" ", "").replace(",", "."))


def _cols(ligne: str) -> list[str]:
    """Colonnes d'une ligne -layout (séparées par ≥ 2 espaces), badges sourcé/estimé retirés."""
    return [c for c in re.split(r"\s{2,}", ligne.strip())
            if c and c.lower() not in ("sourcé", "estimé", "a confirmer", "à confirmer")]


def _rangee(txt: str, libelle: str, exact: bool = False) -> list[str]:
    """Valeur de la 1re colonne (la parcelle étudiée) des rangées « libellé | val1 | val2 » (Comparatif)."""
    out = []
    for l in txt.splitlines():
        c = _cols(l)
        if len(c) >= 2 and (c[0] == libelle if exact else c[0].startswith(libelle)):
            out.append(c[1])
    return out


def fait_bati(nom: str, t: str, idu: str) -> list[str]:
    """« nu » / « bâti » / « indéterminé » tel que le document l'AFFIRME pour la parcelle étudiée."""
    v = []
    if re.search(r"Parcelle non bâtie|Aucun bâti significatif|Parcelle nue|0 bâtiment · 0 m²", t):
        v.append("nu")
    if re.search(r"Bâti détecté, à vérifier", t.split("\n\n\n")[0] if nom.startswith("04") else t):
        v.append("bâti à vérifier")
    for c in _rangee(t, "Bâti existant"):
        v.append("nu" if re.search(r"aucun|non bâti|nu\b", c, re.I) else
                 "bâti à vérifier" if "vérifier" in c else "bâti")
    return v


def fait_surface(nom: str, t: str, idu: str) -> list[float]:
    v: list[float] = []
    m = re.search(_NB + r" (m²|ha)\s+\S+\s+\S+.*\n\s*SURFACE\b", t)
    if m:
        v.append(_num(m.group(1)) * (10000 if m.group(2) == "ha" else 1))
    for c in _rangee(t, "Surface", exact=True):
        mm = re.match(_NB + r" (m²|ha)", c)
        if mm:
            v.append(_num(mm.group(1)) * (10000 if mm.group(2) == "ha" else 1))
    for mm in re.finditer(r"^\s*Terrain\s{2,}" + _NB + r" m²", t, re.M):
        v.append(_num(mm.group(1)))
    court = idu[5:7] + " " + idu[-4:]
    for mm in re.finditer(r"^\s*" + re.escape(court) + r"\s{2,}" + _NB + r" m²", t, re.M):
        v.append(_num(mm.group(1)))
    return v


def fait_surface_bornee(nom: str, t: str, idu: str, surface: float | None) -> list[str]:
    """F2 — aucune « surface … » de la parcelle ne peut dépasser la surface de la parcelle."""
    if not surface:
        return []
    bad = []
    for mm in re.finditer(r"Surface hors al[ée]a[^\n]*?" + _NB + r" m²", t):
        if _num(mm.group(1)) > surface + 0.5:
            bad.append(mm.group(0).strip())
    return bad


def fait_aleas(nom: str, t: str, idu: str) -> list[float]:
    v = []
    for mm in re.finditer(r"(\d+) al[ée]as?\b", t):
        v.append(float(mm.group(1)))
    return v


def fait_contraintes(nom: str, t: str, idu: str) -> list[float]:
    """F3 — « N contraintes relevées » (catégories de Pièges et risques), Dossier et Comparatif."""
    v = []
    for mm in re.finditer(r"^\s*Contraintes relevées\s{2,}(?:sourcé\s{2,})?(\d+)\b", t, re.M):
        v.append(float(mm.group(1)))
    return v


def fait_plancher(nom: str, t: str, idu: str) -> list[float]:
    """Le plancher MIS EN AVANT : tuile « SDP restante », ligne « Plancher possible »/« à retenir »,
    « Surface de plancher » du Bilan, « SDP du scénario » de l'Étude. Un autre nombre n'est admis que
    s'il est nommé sans ambiguïté (« en reconstruction », « esquisse », « bâti conservé »)."""
    v = []
    for mm in re.finditer(r"^\s*" + _NB + r" m²\s*$\n\s*SDP RESTANTE", t, re.M):
        v.append(_num(mm.group(1)))
    for lib in ("Surface à retenir", "Surface de plancher retenue"):
        for c in _rangee(t, lib, exact=True):
            mm = re.search(_NB + r" m²", c)
            if mm:
                v.append(_num(mm.group(1)))
    for mm in re.finditer(r"^\s*Surface de plancher\s{2,}" + _NB + r" m²", t, re.M):
        v.append(_num(mm.group(1)))
    if not nom.startswith(("09", "10")):   # Comparatif/Assemblage : 2 colonnes, lues par rangée
        for mm in re.finditer(r"Surface à retenir\s*:\s*" + _NB + r" m²", t):
            v.append(_num(mm.group(1)))
    return v


def fait_reculs(nom: str, t: str, idu: str) -> dict[str, list[float]]:
    r: dict[str, list[float]] = {"voie": [], "separatif": []}
    for mm in re.finditer(r"[Rr]ecul (?:sur|par rapport à la|à la) voie\s*:?\s+(\d+(?:,\d+)?) ?m\b", t):
        r["voie"].append(_num(mm.group(1)))
    for mm in re.finditer(r"[Rr]ecul (?:sur |par rapport aux )?limites? séparatives?\s*:?\s+(\d+(?:,\d+)?) ?m\b", t):
        r["separatif"].append(_num(mm.group(1)))
    for mm in re.finditer(r"Reculs\s+voie (\d+(?:,\d+)?) m · séparatives (\d+(?:,\d+)?) m", t):
        r["voie"].append(_num(mm.group(1)))
        r["separatif"].append(_num(mm.group(2)))
    return r


def fait_prix_terrain_nu(nom: str, t: str, idu: str) -> list[float]:
    v = []
    for mm in re.finditer(r"Terrain nu[^\n€]{0,60}?" + _NB + r" ?€/m²", t):
        v.append(_num(mm.group(1)))
    return v


def fait_prix_neuf(nom: str, t: str, idu: str) -> list[float]:
    v = []
    for mm in re.finditer(r"(?:Neuf|NEUF)[^\n€]{0,80}?" + _NB + r" ?€/m²", t):
        v.append(_num(mm.group(1)))
    return v


def fait_charge(nom: str, t: str, idu: str, voisine: str) -> dict[str, list[float]]:
    """Charge foncière par parcelle nommée (Comparatif : « IDU — charge foncière X €/m² »)."""
    r: dict[str, list[float]] = {}
    for mm in re.finditer(r"(97\d{3}000[A-Z]{2}\d{4}) — charge foncière " + _NB + r" €/m²", t):
        r.setdefault(mm.group(1), []).append(_num(mm.group(2)))
    return r


def fait_proprietaire(nom: str, t: str, idu: str) -> list[str]:
    v = []
    if nom.startswith(("09", "10")):   # Comparatif/Assemblage : la colonne de la parcelle seulement
        return [re.sub(r"^Personne morale — ", "", c.strip()) for c in _rangee(t, "Propriétaire")]
    for mm in re.finditer(r"Personne morale — ([A-Z0-9][A-Z0-9 '&.-]+?)(?: \(SIREN| —|\s{2,}|\n|$)", t):
        v.append(mm.group(1).strip())
    for c in _rangee(t, "Propriétaire"):
        v.append(re.sub(r"^Personne morale — ", "", c.strip()))
    return v


def fait_emprise(nom: str, t: str, idu: str) -> list[str]:
    v = []
    for lib in ("Emprise au sol max", "Emprise au sol maximale"):
        for mm in re.finditer(r"^\s*" + lib + r"\s{2,}(.+)$", t, re.M):
            c = _cols(mm.group(1))
            if c:
                v.append(re.sub(r"\s*(\(|Art\.).*$", "", c[0]).strip())
    return v


def fait_hauteur(nom: str, t: str, idu: str) -> list[str]:
    v = []
    for lib in ("Hauteur max", "Hauteur maximale", "Hauteur autorisée"):
        for mm in re.finditer(r"^\s*" + lib + r"\s{2,}(.+)$", t, re.M):
            c = _cols(mm.group(1))
            if c:
                h = re.findall(r"(\d+(?:,\d+)?) ?(?:m|mètres)\b", c[0])
                v.append(" · ".join(h) if h else c[0].strip())
    return v


# ───────────────────────────────────────── mots interdits (§4) ─────────────────────────────────────────

INTERDITS = [
    (r"PLACEHOLDER", "texte interne PLACEHOLDER"),
    (r"majoration_vrd_pluvial", "nom de paramètre interne"),
    (r"^\s*•?\s*catégorie \d\s*$", "« catégorie N » seul sur une ligne"),
    (r"\bversion [0-9a-f]{10,}\b", "hash de version"),
    (r"\bScène [0-9a-f]{8,}\b", "identifiant de scène"),
    (r"\bservie?s?\b", "jargon « servi(e) »"),
    (r"\bnon armée?\b", "jargon « non armé »"),
    (r"non ingéré", "jargon « non ingéré »"),
    (r"clippée", "jargon « clippée »"),
    (r"code hydro", "code hydrographique brut"),
    (r"backtest", "jargon « backtest »"),
    (r"Nord grille|EPSG", "jargon cartographique"),
    (r"^\s*Non retenue\b", "vocabulaire du classement « Non retenue »"),
    (r"\d+\.\d+ ?%", "pourcentage avec point décimal"),
    (r"\d+\.\d+ places?\b", "nombre de places avec point décimal"),
    (r"seuil de\s+déclenchement\s{2,}\d+\s*$", "seuil sans unité"),
    (r"quota de logements[^\n]*?\s(\d+)\s*$", "quota sans unité"),
    (r"\bl'recouvrement\b", "faute « l'recouvrement »"),
    (r"Voir le Dossier §\d", "renvoi de section"),
    (r"LABUSE · Gabarit · Étude de faisabilité", "pied des coupes erroné"),
    (r"Version du PLU", "jargon « version du PLU »"),
    (r"aucune Étude reliée", "« aucune Étude reliée »"),
    # E15 — noms de personnes physiques relevés à l'audit (régression) : jamais réimprimés.
    (r"STEPHANIE MASSON|BAUDIN MICHEL|BOYER DENIS|CHAN YO THU|NIRLO CORINNE", "nom de personne physique"),
    (r"préemption SAFER", "couche PAC présentée comme préemption SAFER"),
    (r"Panel millésimes 2019→2025", "millésime des personnes morales non servi (2026)"),
    (r"Règle non renseignée\s{2,}estimé", "« Règle non renseignée » étiquetée « estimé »"),
    (r"(?<!stationnement )p\.\s?103\b", "page d'annexe citée comme page d'article"),
]

# E9 — phrases sur un bâti, interdites quand la parcelle n'est pas bâtie.
BATI_SUR_NU = [
    r"Hauteur du bâti non mesurée", r"Bâti détecté par IA", r"Pente du toit", r"Marge de surélévation",
    r"bâti conservé", r"bâti existant déduit", r"BÂTI\s*CONSERVÉ",
]


def doublons_contraintes(t: str) -> list[str]:
    """Contraintes en double dans une même liste (même puce, ou même thème DPU / aléa / PPR deux fois)."""
    bad = []
    for bloc in re.split(r"\n(?=97\d{3}000[A-Z]{2}\d{4} · )|\n<<PDF>>\n", t):
        puces = [re.sub(r"\s+", " ", p).strip() for p in re.findall(r"^\s*• (.+)$", bloc, re.M)]
        themes: dict[str, int] = {}
        for p in puces:
            th = ("dpu" if "préemption" in p.lower() else
                  ("ppr_rouge" if re.search(r"\brouge\b", p) else "ppr_bleue" if re.search(r"\bbleue\b", p)
                   else None) if re.search(r"\bPPR\b", p) else
                  ("mvt:" + (re.search(r"niveau\s+(\S+)", p).group(1) if re.search(r"niveau\s+(\S+)", p) else ""))
                  if p.lower().startswith("aléa mouvement de terrain") else None)
            if th:
                themes[th] = themes.get(th, 0) + 1
        bad += [f"thème « {k} » ×{n}" for k, n in themes.items() if n > 1]
    return bad


# ───────────────────────────────────────── contrôle ─────────────────────────────────────────

def _valeurs_distinctes(par_doc: dict[str, list]) -> set:
    s = set()
    for vals in par_doc.values():
        for x in vals:
            s.add(round(x, 1) if isinstance(x, float) else x)
    return s


def controler(lettre: str, idu: str, voisine: str, t: dict[str, str], zone_constructible: bool | None) -> dict:
    ecarts: list[dict] = []
    hp: list[dict] = []

    def noter(fait, par_doc, regle="une seule valeur"):
        hp_docs = HORS_PERIMETRE | HORS_PERIMETRE_FAIT.get(fait, set())
        dedans = {d: v for d, v in par_doc.items() if v and d not in hp_docs}
        dehors = {d: v for d, v in par_doc.items() if v and d in hp_docs}
        if len(_valeurs_distinctes(dedans)) > 1:
            ecarts.append({"fait": fait, "regle": regle, "valeurs": dedans})
        if dehors and dedans and _valeurs_distinctes(dehors) - _valeurs_distinctes(dedans):
            hp.append({"fait": fait, "valeurs": {**dedans, **dehors}})

    noter("bâti ou non", {d: fait_bati(d, x, idu) for d, x in t.items()})
    surf = {d: fait_surface(d, x, idu) for d, x in t.items()}
    # tolérance d'affichage : « 1,69 ha » vs « 16 934 m² » (arrondi à la centaine)
    surf_n = {d: [float(round(s / 100)) * 100 if s >= 10000 else s for s in v] for d, v in surf.items()}
    noter("surface", surf_n)
    s_ref = next((v[0] for d, v in surf.items() if d.startswith("01") and v), None)
    for d, x in t.items():
        b = fait_surface_bornee(d, x, idu, s_ref)
        if b:
            (hp if d in HORS_PERIMETRE else ecarts).append({"fait": "surface > parcelle", "doc": d, "valeurs": b})
    noter("nombre d'aléas", {d: fait_aleas(d, x, idu) for d, x in t.items()})
    noter("plancher mis en avant", {d: fait_plancher(d, x, idu) for d, x in t.items()})
    noter("contraintes relevées", {d: fait_contraintes(d, x, idu) for d, x in t.items()})
    rc = {d: fait_reculs(d, x, idu) for d, x in t.items()}
    noter("recul sur voie", {d: v["voie"] for d, v in rc.items()})
    noter("recul séparatif", {d: v["separatif"] for d, v in rc.items()})
    noter("prix du terrain nu", {d: fait_prix_terrain_nu(d, x, idu) for d, x in t.items()})
    noter("prix du neuf", {d: fait_prix_neuf(d, x, idu) for d, x in t.items()})
    ch: dict[str, dict[str, list[float]]] = {}
    for d, x in t.items():
        for k, v in fait_charge(d, x, idu, voisine).items():
            ch.setdefault(k, {})[d] = v
    for k, par in ch.items():
        noter(f"charge foncière {k}", par)
    noter("propriétaire", {d: fait_proprietaire(d, x, idu) for d, x in t.items()})
    noter("emprise au sol", {d: fait_emprise(d, x, idu) for d, x in t.items()})
    noter("hauteur", {d: fait_hauteur(d, x, idu) for d, x in t.items()})

    mots: list[dict] = []
    nu = any("nu" in fait_bati(d, x, idu) for d, x in t.items() if d.startswith("01"))
    for d, x in t.items():
        for pat, lib in INTERDITS:
            for mm in re.finditer(pat, x, re.M):
                ligne = x[x.rfind("\n", 0, mm.start()) + 1: x.find("\n", mm.end())].strip()
                (hp if d in HORS_PERIMETRE else mots).append(
                    {"doc": d, "motif": lib, "ligne": re.sub(r"\s{2,}", " ", ligne)[:160]})
        if nu and not d.startswith(("09", "10")):   # Comparatif/Assemblage : libellés de colonne communs
            for pat in BATI_SUR_NU:
                for mm in re.finditer(pat, x):
                    ligne = x[x.rfind("\n", 0, mm.start()) + 1: x.find("\n", mm.end())].strip()
                    (hp if d in HORS_PERIMETRE else mots).append(
                        {"doc": d, "motif": "E9 bâti sur parcelle non bâtie",
                         "ligne": re.sub(r"\s{2,}", " ", ligne)[:160]})
        if zone_constructible is False and re.search(r"RTAA", x):
            (hp if d in HORS_PERIMETRE else mots).append({"doc": d, "motif": "RTAA hors zone constructible",
                                                           "ligne": "RTAA"})
        for b in doublons_contraintes(x):
            (hp if d in HORS_PERIMETRE else mots).append({"doc": d, "motif": "contrainte en double", "ligne": b})
    return {"parcelle": lettre, "idu": idu, "ecarts": ecarts, "mots": mots, "hors_perimetre": hp}


def controle_refus(log: list[dict]) -> list[dict]:
    """E13 — un refus ne fabrique jamais de document ; et un refus TECHNIQUE (plafond d'usage 429, erreur
    5xx, réseau) n'est pas un refus métier : le document manque, le banc échoue."""
    bad = [e for e in log if e.get("etat") == "refusé" and e.get("fichier")]
    bad += [{**e, "motif": "document non produit (refus technique)"} for e in log
            if e.get("etat") == "refusé" and (e.get("http") in (429,) or (isinstance(e.get("http"), int)
                                                and e["http"] >= 500))]
    return bad


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:7730")
    ap.add_argument("--cookie-file")
    ap.add_argument("--out", required=True)
    ap.add_argument("--controle-seul", action="store_true")
    ap.add_argument("--parcelles", default="ABC")
    a = ap.parse_args()
    out = Path(a.out)
    cookie = Path(a.cookie_file).read_text().strip() if a.cookie_file else None
    cli = Client(a.base, cookie)
    rapport = []
    for lettre, idu, vois in PARCELLES:
        if lettre not in a.parcelles:
            continue
        d = out / f"{lettre}-{idu[-6:]}"
        log = json.loads((d / "_log.json").read_text()) if a.controle_seul and (d / "_log.json").exists() \
            else ([] if a.controle_seul else generer(cli, idu, vois, d))
        t = textes(d)
        # E13 : un PDF « non généré » est un refus déguisé
        faux_docs = [k for k, x in t.items() if re.search(r"non généré", x, re.I)]
        zc = None
        st, raw, _ = cli.req("GET", f"/parcels/{idu}?source=q_v20") if not a.controle_seul else (None, b"", "")
        if st == 200:
            f = json.loads(raw)
            fam = ((f.get("reglement_plu") or {}).get("zone_famille") or "")
            zc = not (fam in ("A", "N") or (f.get("au_ouverture") or {}).get("bloquant"))
        r = controler(lettre, idu, vois, t, zc)
        r["refus_avec_document"] = controle_refus(log) + [{"doc": k} for k in faux_docs]
        r["log"] = log
        rapport.append(r)
    nb = sum(len(r["ecarts"]) + len(r["mots"]) + len(r["refus_avec_document"]) for r in rapport)
    out.mkdir(parents=True, exist_ok=True)
    (out / "banc.json").write_text(json.dumps(rapport, ensure_ascii=False, indent=1))
    lignes = [f"# Banc EXPORTS-FIX-4 — {'VERT' if nb == 0 else f'ROUGE ({nb} écart(s))'}", ""]
    for r in rapport:
        lignes.append(f"## {r['parcelle']} — {r['idu']}")
        for e in r["ecarts"]:
            lignes.append(f"- **{e['fait']}** : " + " ; ".join(f"{k} → {v}" for k, v in e.get("valeurs", {}).items())
                          if isinstance(e.get("valeurs"), dict) else f"- **{e['fait']}** : {e.get('doc')} {e['valeurs']}")
        for m in r["mots"]:
            lignes.append(f"- mot interdit · {m['doc']} · {m['motif']} : « {m['ligne']} »")
        for x in r["refus_avec_document"]:
            lignes.append(f"- refus avec document : {x}")
        if r["hors_perimetre"]:
            lignes.append(f"- (hors périmètre, Estimer : {len(r['hors_perimetre'])} avertissement(s))")
        lignes.append("")
    (out / "banc.md").write_text("\n".join(lignes))
    print(lignes[0])
    return 0 if nb == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
