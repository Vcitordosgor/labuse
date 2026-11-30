#!/usr/bin/env python3
"""Ingestion SRU (mandat contexte-commune, vague 1) — bilan officiel DHUP par commune.

Source (vérifiée, extrait relu ligne à ligne) :
  « Communes et inventaire SRU » — data.gouv.fr, Ministère de la Transition écologique (DHUP)
  https://www.data.gouv.fr/datasets/communes-et-inventaire-sru
  Fichier 2026 du 11/08/2026 (CORRECTION-2) — inventaire LLS au 01/01/2025, cibles 2026-2028,
  prélèvement 2026 ; fichier 2025 v2 du 18/12/2025 gardé (--annee 2025). Licence Ouverte v2.0.
  Encodage Windows-1252, séparateur « ; ».

Statuts restitués (l'exemption EST un statut du fichier, pas une invention) :
  conforme | deficitaire | carencee | exemptee — et « non_soumise » si une commune 974
  n'apparaissait pas au périmètre (aucune au millésime 2025 : les 24 sont soumises).
"""
from __future__ import annotations

import csv
import json
import sys
import urllib.request
from pathlib import Path

import psycopg

DB = "postgresql://openclaw@127.0.0.1:5432/labuse"

#: CORRECTION-2 LOT 1 — un millésime = une ligne : URL, libellés et NOMS DE COLONNES du fichier
#: DHUP (ils changent d'une année à l'autre : `Taux_SRU_au_01_01_2024` → `…_2025`,
#: `Taux_cible_commune_2023_2025` → `Taux_cible_commune`, exemption 2023-2025 → 2026-2028).
#: En-têtes relevés sur les fichiers réels (Windows-1252, « ; »).
MILLESIMES = {
    "2025": {
        "url": ("https://static.data.gouv.fr/resources/communes-et-inventaire-sru/"
                "20251219-143258/donnees-sru-data-gouv-2025-v2.csv"),
        "source_nom": "Communes et inventaire SRU (DHUP) — inventaire au 01/01/2024, v2 du 18/12/2025",
        "millesime": "inventaire LLS 01/01/2024 · périmètre 01/01/2025 · prélèvement 2025",
        "col": {"taux": "Taux_SRU_au_01_01_2024", "cible": "Taux_cible_commune_2023_2025",
                "deficitaire": "commune_deficitaire", "carencee": "Commune_carencée",
                "exemptee": "Commune_exemptée_2023_2025",
                "prelevement": "Prélèvement_net_2025_dont_majoration",
                "nb_lls": "Nombre_lls_ Inventaire_au_01_01_2024",
                "population": "Population_municipale_01_01_2025",
                "soumise": "Commune_sru_au_01_01_2025"},
    },
    "2026": {
        "url": ("https://static.data.gouv.fr/resources/communes-et-inventaire-sru/"
                "20260811-123753/donnees-sru-data-gouv-2026.csv"),
        "source_nom": "Communes et inventaire SRU (DHUP) — inventaire au 01/01/2025, fichier du 11/08/2026",
        "millesime": "inventaire LLS 01/01/2025 · périmètre 01/01/2026 · cibles 2026-2028 · prélèvement 2026",
        "col": {"taux": "Taux_SRU_au_01_01_2025", "cible": "Taux_cible_commune",
                "deficitaire": "commune_deficitaire_au_01-01-2025",
                "carencee": "Commune_carencee_2023_2025",
                "exemptee": "Commune_exemptee_2026_2028",
                "prelevement": "Prelevement_net_2026_dont_majoration",
                "nb_lls": "Nombre_lls_ Inventaire_au_01_01_2025",
                "population": "Population_municipale_01_01_2026",
                "soumise": "Commune_sru_au_01_01_2026"},
    },
}
DERNIER = "2026"
URL = MILLESIMES[DERNIER]["url"]
SOURCE_NOM = MILLESIMES[DERNIER]["source_nom"]
MILLESIME = MILLESIMES[DERNIER]["millesime"]


def fnum(v: str) -> float | None:
    v = (v or "").strip().replace(" ", "").replace("\u00a0", "").replace(",", ".").replace("€", "").replace("%", "")
    try:
        return float(v)
    except ValueError:
        return None


def lire_sru(texte: str, annee: str = DERNIER) -> list[dict]:
    """Lit le CSV DHUP (texte déjà décodé) et rend les 24 lignes 974 PRÊTES À INSÉRER (aucune
    écriture). Une colonne attendue absente → ValueError (jamais de lecture silencieuse à vide)."""
    m = MILLESIMES[annee]
    col = m["col"]
    rows = list(csv.DictReader(texte.splitlines(), delimiter=";"))
    if not rows:
        raise ValueError("fichier SRU vide")
    manquantes = [c for c in col.values() if c not in rows[0]]
    if manquantes:
        raise ValueError(f"colonnes SRU {annee} absentes du fichier : {manquantes}")
    r974 = [r for r in rows if (r.get("Code_INSEE_commune") or "").strip().startswith("974")]
    if len(r974) != 24:
        raise ValueError(f"attendu 24 communes 974, trouvé {len(r974)} (source à revérifier)")
    out = []
    for r in r974:
        carencee = (r.get(col["carencee"]) or "").strip() == "1"
        deficitaire = (r.get(col["deficitaire"]) or "").strip() == "1"
        exemptee = (r.get(col["exemptee"]) or "").strip() == "1"
        statut = ("carencee" if carencee else "exemptee" if exemptee
                  else "deficitaire" if deficitaire else "conforme")
        out.append({
            "insee": r["Code_INSEE_commune"].strip(),
            "commune": r["Nom_commune"].strip().title(),
            "millesime": m["millesime"],
            "taux_lls": fnum(r.get(col["taux"], "")),
            "objectif_pct": fnum(r.get(col["cible"], "")),
            "statut": statut,
            "prelevement_eur": fnum(r.get(col["prelevement"], "")),
            # SOURCES-4 lot 2 — MAXIMUM : on garde tout ce que le fichier DHUP publie. Le
            # DÉNOMINATEUR `nb_res_principales` N'EST PAS PUBLIÉ (seul le taux l'est) : non inventé.
            "detail": {
                "nb_lls": fnum(r.get(col["nb_lls"], "")),
                "epci": (r.get("Nom_EPCI") or "").strip(),
                "population": fnum(r.get(col["population"], "")),
                "epci_sru": (r.get("EPCI_SRU") or "").strip() or None,
                "uu_sru": (r.get("UU_SRU") or "").strip() or None,
                "nom_unite_urbaine": (r.get("Nom_unité_urbaine") or "").strip() or None,
                "commune_isolee_l302_5": (r.get("Commune_isolée_article_L_302_5_CCH") or "").strip() or None,
                "soumise_sru": (r.get(col["soumise"]) or "").strip() or None,
                "fichier": annee,
            },
            "source_nom": m["source_nom"], "source_url": m["url"],
        })
    return out


def main(argv: list[str] | None = None) -> int:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--annee", default=DERNIER, choices=sorted(MILLESIMES))
    ap.add_argument("--fichier", help="CSV déjà téléchargé (sinon téléchargé dans /tmp)")
    ap.add_argument("--db", default=DB, help="base cible (essai : labuse_scanfix)")
    ap.add_argument("--dry-run", action="store_true", help="lit et affiche, n'écrit rien")
    a = ap.parse_args(argv)
    m = MILLESIMES[a.annee]
    path = Path(a.fichier or f"/tmp/sru{a.annee}.csv")
    if not path.exists():
        urllib.request.urlretrieve(m["url"], path)
    try:
        lignes = lire_sru(path.read_bytes().decode("windows-1252"), a.annee)
    except ValueError as exc:
        print(f"✗ {exc} — STOP")
        return 1
    if a.dry_run:
        for l in lignes:
            print(l["insee"], l["taux_lls"], l["objectif_pct"], l["statut"])
        return 0
    with psycopg.connect(a.db) as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM commune_contexte_sru")
        for l in lignes:
            cur.execute("""
                INSERT INTO commune_contexte_sru
                  (insee, commune, millesime, taux_lls, objectif_pct, statut, prelevement_eur,
                   detail, source_nom, source_url)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s)""", (
                l["insee"], l["commune"], l["millesime"], l["taux_lls"], l["objectif_pct"],
                l["statut"], l["prelevement_eur"], json.dumps(l["detail"]),
                l["source_nom"], l["source_url"]))
        cur.execute("SELECT statut, count(*) FROM commune_contexte_sru GROUP BY 1 ORDER BY 2 DESC")
        for st, n in cur.fetchall():
            print(f"  {st}: {n}")
        conn.commit()
    print(f"✓ SRU {a.annee} ingéré (24 communes) dans {a.db.rsplit('/', 1)[-1]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
