"""CORRECTION-2 LOT 1 — chargeur de `commune_conso_enaf` (consommation d'espaces NAF, Cerema).

Il n'existait AUCUN chargeur dans le dépôt (la table avait été remplie à la main le 16/07/2026 depuis
le fichier 2009-2024 du 12/05/2025). Celui-ci lit le fichier Cerema « Consommation d'espaces
naturels, agricoles et forestiers du 1er janvier 2011 au 1er janvier 2025 » (data.gouv.fr, ressource
`conso_com.csv` du 24/07/2026, séparateur « , », UTF-8), modèle `scripts/ingest_sru.py`.

Colonnes annuelles Cerema : `nafAAartBB` = m² NAF consommés entre le 01/01/20AA et le 01/01/20BB ;
`artAAhabBB` = part destinée à l'habitat. Les DEUX périodes servies par LABUSE restent celles de la
table (la méthode ZAN de `api/rarete.py` n'est PAS changée ici) :
  · 2011-2021 = Σ naf11art12 … naf20art21 (10 ans, période de référence loi Climat & Résilience) ;
  · 2021-2024 = naf21art22 + naf22art23 + naf23art24 (3 ans, rythme récent).
La période 2024-2025 (`naf24art25`) est désormais publiée : l'étendre (2021-2025, 4 ans) change la
méthode du signal ZAN → décision (DECISIONS.md), pas fait ici.

Aucune écriture sans appel explicite à `charger` (le défaut CLI est la base d'essai si `--db` est
donné ; `--dry-run` n'écrit rien).
"""
from __future__ import annotations

import csv
import io
from pathlib import Path

URL = ("https://static.data.gouv.fr/resources/consommation-despaces-naturels-agricoles-et-forestiers-"
       "du-1er-janvier-2011-au-1er-janvier-2025/20260724-142909/conso-com.csv")
SOURCE_NOM = ("Portail national de l'artificialisation / Cerema — Fichiers fonciers (CONSOENAF, "
              "indicateurs communaux)")
MILLESIME = "consommation ENAF 2011-2025 · publié 24/07/2026 · Licence Ouverte 2.0"


def _col(a: int, b: int, kind: str = "naf") -> str:
    return f"naf{a % 100:02d}art{b % 100:02d}" if kind == "naf" else f"art{a % 100:02d}hab{b % 100:02d}"


def _somme(r: dict, debut: int, fin: int, kind: str) -> float:
    tot = 0.0
    for y in range(debut, fin):
        k = _col(y, y + 1, kind)
        if k not in r:
            raise ValueError(f"colonne Cerema absente : {k}")
        tot += float(r[k] or 0)
    return tot


def lire_conso(texte: str) -> list[dict]:
    """Rend les 24 lignes 974 (insee, commune, m² par période). ValueError si le fichier n'a pas la
    forme attendue — jamais de lecture silencieuse à vide."""
    rows = [r for r in csv.DictReader(io.StringIO(texte)) if (r.get("idcom") or "").startswith("974")]
    if len(rows) != 24:
        raise ValueError(f"attendu 24 communes 974, trouvé {len(rows)}")
    out = []
    for r in rows:
        out.append({
            "insee": r["idcom"].strip(), "commune": r["idcomtxt"].strip(),
            "conso_2011_2021_m2": _somme(r, 2011, 2021, "naf"),
            "conso_2021_2024_m2": _somme(r, 2021, 2024, "naf"),
            "hab_2011_2021_m2": _somme(r, 2011, 2021, "hab"),
            "hab_2021_2024_m2": _somme(r, 2021, 2024, "hab"),
            "conso_2024_2025_m2": _somme(r, 2024, 2025, "naf"),
        })
    return out


_UPSERT = """
INSERT INTO commune_conso_enaf (insee, commune, conso_2011_2021_m2, conso_2021_2024_m2,
       hab_2011_2021_m2, hab_2021_2024_m2, source_nom, source_url, millesime, importe_le)
VALUES (:insee, :commune, :conso_2011_2021_m2, :conso_2021_2024_m2, :hab_2011_2021_m2,
        :hab_2021_2024_m2, :source_nom, :source_url, :millesime, now())
ON CONFLICT (insee) DO UPDATE SET
    conso_2011_2021_m2 = EXCLUDED.conso_2011_2021_m2, conso_2021_2024_m2 = EXCLUDED.conso_2021_2024_m2,
    hab_2011_2021_m2 = EXCLUDED.hab_2011_2021_m2, hab_2021_2024_m2 = EXCLUDED.hab_2021_2024_m2,
    source_nom = EXCLUDED.source_nom, source_url = EXCLUDED.source_url,
    millesime = EXCLUDED.millesime, importe_le = now()
"""


def charger(session, lignes: list[dict], *, commit: bool = True) -> int:
    """Écrit les 24 lignes (upsert par insee : le NOM de commune déjà en base est gardé, il porte la
    clé étrangère vers communes_referentiel)."""
    from sqlalchemy import text
    for l in lignes:
        session.execute(text(_UPSERT), {**l, "source_nom": SOURCE_NOM, "source_url": URL,
                                        "millesime": MILLESIME})
    if commit:
        session.commit()
    return len(lignes)


def main(argv: list[str] | None = None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--fichier", required=True, help="conso-com.csv déjà téléchargé")
    ap.add_argument("--db", help="URL SQLAlchemy de la base cible (sinon : lecture seule)")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    lignes = lire_conso(Path(a.fichier).read_text(encoding="utf-8"))
    for l in lignes:
        print(l["insee"], l["commune"], round(l["conso_2011_2021_m2"] / 1e4, 1),
              round(l["conso_2021_2024_m2"] / 1e4, 1))
    if a.dry_run or not a.db:
        return 0
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    with Session(create_engine(a.db)) as s:
        n = charger(s, lignes)
    print(f"✓ commune_conso_enaf : {n} communes écrites ({MILLESIME})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
