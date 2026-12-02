#!/usr/bin/env python3
"""COUVERTURE-24 lot 4 — Saint-Philippe : ravines (« Écoulement naturel ») et zonage du PPR (4 zones DEAL).
Écritures À AUTORISER (gardées, réversibles), sur le modèle de ``couverture24_ecritures.py``.

    # preuve sur la base de travail :
    PYTHONPATH=src python scripts/couverture24_ecritures_sph.py --base labuse_scanfix --appliquer
    # sur la base servie, APRÈS autorisation :
    PYTHONPATH=src python scripts/couverture24_ecritures_sph.py --base labuse --appliquer [--etapes …]
    PYTHONPATH=src python scripts/couverture24_ecritures_sph.py --base labuse --retour-arriere

Étapes :
  sph_ravines  BD TOPO `troncon_hydrographique`, natures « Ravine » + « Écoulement naturel » dans l'emprise
               de Saint-Philippe (remplace les 35 tronçons « Ravine ») ;
  sph_ppr      DEAL Lizmap `PPR_APPROUVE`, CODE_INSEE 97417 (zones INTERDICTION / PRESCRIPTION) — remplace les
               2 périmètres de repli PM1 (GPU). Refusé si la DEAL renvoie 0 zone (rien n'est remplacé).

Sauvegarde avant la première écriture : ``spatial_layers_bak_couv24_sph`` (lignes ravine/ppr de Saint-Philippe),
conservée si elle existe déjà. Chaque étape est un commit gardé (« jamais moins de communes qu'avant ») ; seule
la disparition VOULUE du sous-type de repli PM1 de Saint-Philippe est autorisée, dans sph_ppr, une fois les
zones réglementaires insérées.
"""
from __future__ import annotations

import argparse
import json
import sys

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

COMMUNE, INSEE = "Saint-Philippe", "97417"
KINDS = ("ravine", "ppr")
ETAPES = ("sph_ravines", "sph_ppr")
BAK = "spatial_layers_bak_couv24_sph"


def empreinte(s) -> dict:
    rows = s.execute(text(
        "SELECT kind, coalesce(subtype, '') st, count(*), "
        "sum(hashtext(id::text || md5(ST_AsBinary(geom_2975))))::bigint FROM spatial_layers "
        "WHERE kind = ANY(:k) AND commune = :c GROUP BY 1, 2 ORDER BY 1, 2"), {"k": list(KINDS), "c": COMMUNE}).all()
    tot = s.execute(text(
        "SELECT kind, count(*), count(DISTINCT commune) FROM spatial_layers WHERE kind = ANY(:k) GROUP BY 1"),
        {"k": list(KINDS)}).all()
    return {"saint_philippe": {f"{k}/{st}": [int(n), int(h or 0)] for k, st, n, h in rows},
            "ile": {k: [int(n), int(c)] for k, n, c in tot}}


def sauvegarder(s, refaire: bool = False) -> bool:
    if not refaire and s.execute(text(f"SELECT to_regclass('{BAK}') IS NOT NULL")).scalar():
        return False
    s.execute(text(f"DROP TABLE IF EXISTS {BAK}"))
    s.execute(text(f"CREATE TABLE {BAK} AS SELECT * FROM spatial_layers WHERE kind = ANY(:k) AND commune = :c"),
              {"k": list(KINDS), "c": COMMUNE})
    return True


def retour_arriere(s) -> None:
    if not s.execute(text(f"SELECT to_regclass('{BAK}') IS NOT NULL")).scalar():
        sys.exit(f"aucune sauvegarde {BAK} — retour arrière impossible")
    s.connection().info["couverture_baisse_autorisee"] = True     # remise à l'état d'avant : voulue
    s.execute(text("DELETE FROM spatial_layers WHERE kind = ANY(:k) AND commune = :c"), {"k": list(KINDS), "c": COMMUNE})
    cols = [c for (c,) in s.execute(text(
        "SELECT column_name FROM information_schema.columns WHERE table_name = :b "
        "AND column_name IN (SELECT column_name FROM information_schema.columns WHERE table_name = 'spatial_layers') "
        "ORDER BY ordinal_position"), {"b": BAK})]
    cl = ", ".join(cols)
    s.execute(text(f"INSERT INTO spatial_layers ({cl}) SELECT {cl} FROM {BAK}"))


def _bbox() -> tuple:
    """Emprise 4326 des parcelles de Saint-Philippe, lue dans la base SERVIE (lecture seule) — la base de
    travail peut ne pas contenir le cadastre de la commune."""
    eng = create_engine("postgresql+psycopg://openclaw@localhost:5432/labuse")
    with eng.connect() as c:
        c.execute(text("SET TRANSACTION READ ONLY"))
        return tuple(c.execute(text(
            "SELECT ST_XMin(e), ST_YMin(e), ST_XMax(e), ST_YMax(e) FROM (SELECT ST_Extent(geom) e FROM parcels "
            "WHERE commune = :c) q"), {"c": COMMUNE}).one())


def etape(s, nom: str, log) -> None:
    from labuse.ingestion import layers_ingest as L
    sids = {n: i for i, n in s.execute(text("SELECT id, name FROM data_sources"))}
    if nom == "sph_ravines":
        s.execute(text("DELETE FROM spatial_layers WHERE kind = 'ravine' AND commune = :c"), {"c": COMMUNE})
        n = L.ingest_ravines(s, _bbox(), COMMUNE, None, sids, natures=L.NATURES_RAVINE_PAR_COMMUNE[COMMUNE])
        if n == 0:
            raise RuntimeError("BD TOPO : 0 tronçon pour Saint-Philippe — rien n'est remplacé")
        par = dict(s.execute(text("SELECT attrs->>'nature', count(*) FROM spatial_layers WHERE kind = 'ravine' "
                                  "AND commune = :c GROUP BY 1"), {"c": COMMUNE}).all())
        log(f"  sph_ravines : {n} tronçon(s) {par}")
    elif nom == "sph_ppr":
        s.execute(text("DELETE FROM spatial_layers WHERE kind = 'ppr' AND commune = :c"), {"c": COMMUNE})
        L.ingest_ppr_zone(s, None, COMMUNE, None, sids, INSEE)
        reg = s.execute(text("SELECT count(*) FROM spatial_layers WHERE kind = 'ppr' AND commune = :c "
                             "AND attrs->>'statut' = 'zonage_reglementaire' AND attrs->>'source' LIKE 'DEAL%'"),
                        {"c": COMMUNE}).scalar()
        if not reg:
            raise RuntimeError("DEAL : 0 zone PPR pour Saint-Philippe — le repli PM1 n'est pas remplacé")
        # le sous-type de repli PM1 (« i ») disparaît de Saint-Philippe : VOULU (remplacé par le zonage réglementaire)
        s.connection().info["couverture_baisse_autorisee"] = True
        par = dict(s.execute(text("SELECT subtype, count(*) FROM spatial_layers WHERE kind = 'ppr' AND commune = :c "
                                  "GROUP BY 1"), {"c": COMMUNE}).all())
        log(f"  sph_ppr : {reg} zone(s) DEAL {par}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True, choices=["labuse_scanfix", "labuse"])
    ap.add_argument("--appliquer", action="store_true")
    ap.add_argument("--retour-arriere", action="store_true")
    ap.add_argument("--etapes", default=",".join(ETAPES))
    ap.add_argument("--nouvelle-sauvegarde", action="store_true")
    a = ap.parse_args()
    from labuse.couverture import installer_garde_spatial
    eng = create_engine(f"postgresql+psycopg://openclaw@localhost:5432/{a.base}")
    installer_garde_spatial(eng)
    with Session(eng) as s:
        avant = empreinte(s)
        if a.retour_arriere:
            retour_arriere(s)
            s.commit()
            print(json.dumps({"avant": avant, "apres": empreinte(s)}, ensure_ascii=False, indent=1))
            return 0
        if not a.appliquer:
            print(json.dumps({"empreinte": avant}, ensure_ascii=False, indent=1))
            return 0
        print("sauvegarde prise" if sauvegarder(s, a.nouvelle_sauvegarde)
              else "sauvegarde existante CONSERVÉE (état d'avant la première écriture)")
        s.commit()
        for nom in [e for e in a.etapes.split(",") if e]:
            assert nom in ETAPES, nom
            etape(s, nom, print)
            s.commit()
            s.connection().info.pop("couverture_baisse_autorisee", None)
        print(json.dumps({"avant": avant, "apres": empreinte(s)}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
