"""RETOUCHES-1129 (O1) — sonde des RÉPONSES RÉELLES de l'API : on interroge les routes que voit le client
(fiche parcelle, pièges et risques, vérification de procédure, PLU, communes, gabarit, solaire,
veille promoteurs, successions, blocs, procédures, marché) sur des parcelles de plusieurs communes, et on
cherche dans le JSON renvoyé les noms de tours internes (FIX-…, LOT …, RETOURS-…). Couvre aussi les
textes qui viennent de la BASE (pas seulement du code). Lecture seule (GET).

Usage : ~/Desktop/labuse/.venv/bin/python scripts/retouches_1129_sonde_api.py [http://127.0.0.1:7700]
"""
from __future__ import annotations

import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retouches_1129_noms_internes import MOTIF  # noqa: E402

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:7700").rstrip("/")

PARCELLES = ["97415000CP0755", "97414000EL0444", "97422000BW1225", "97412000AM0852", "97411000BZ1281",
             "97404000AC0853", "97406000AH0274", "97409000AZ0444", "97413000DI0361", "97416000ES1309",
             "97410000CL0047", "97419000AY0173", "97424000AB0001", "97421000AB0001", "97408000AC0731"]
COMMUNES = ["Saint-Paul", "Saint-Louis", "Le Tampon", "Saint-Joseph", "Saint-Denis", "L'Étang-Salé",
            "La Plaine-des-Palmistes", "Saint-André", "Saint-Leu", "Saint-Pierre", "Saint-Benoît",
            "Sainte-Rose", "Cilaos", "Salazie", "La Possession", "Les Trois-Bassins"]

ROUTES: list[str] = ["/modules/plu-annuaire/communes", "/communes", "/moteurs/simulplu/procedures",
                     "/radar/marche-tableau", "/outils/veille-promoteurs?limit=200",
                     "/modules/successions?limit=200", "/modules/blocs?limit=200&n_min=2"]
for idu in PARCELLES:
    ROUTES += [f"/parcels/{idu}", f"/servitudes-invisibles/{idu}", f"/modules/verif-procedure/{idu}",
               f"/outils/gabarit/{idu}", f"/modules/prospection-solaire/parcelle/{idu}",
               f"/outils/taxe-amenagement/prefill?idu={idu}"]
for c in COMMUNES:
    ROUTES.append(f"/communes/{urllib.parse.quote(c)}/contexte")
for insee in ("97404", "97406", "97409", "97411", "97413", "97414", "97415", "97423"):
    ROUTES.append(f"/modules/plu-annuaire/pack/{insee}")


def sonder() -> tuple[int, list[str]]:
    trouves, ok = [], 0
    for r in ROUTES:
        try:
            with urllib.request.urlopen(BASE + r, timeout=120) as rep:
                corps = rep.read().decode("utf-8", errors="replace")
            ok += 1
        except Exception as e:  # noqa: BLE001 — une route en erreur est notée, pas bloquante pour la sonde
            trouves.append(f"(route non lue) {r} : {str(e)[:80]}")
            continue
        texte = json.dumps(json.loads(corps), ensure_ascii=False) if corps.strip().startswith(("{", "[")) else corps
        for m in MOTIF.finditer(texte):
            a = max(0, m.start() - 60)
            trouves.append(f"{r} : {m.group(0)} · …{texte[a:m.end() + 60]}…")
    return ok, trouves


if __name__ == "__main__":
    n, t = sonder()
    for ligne in t:
        print(ligne)
    vrais = [x for x in t if not x.startswith("(route non lue)")]
    print(f"ROUTES LUES {n}/{len(ROUTES)} · OCCURRENCES {len(vrais)}")
    sys.exit(1 if vrais else 0)
