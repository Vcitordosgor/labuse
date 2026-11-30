#!/usr/bin/env python3
"""COUVERTURE-24 — les écritures À AUTORISER, en un seul script (idempotent, gardé, réversible).

    # preuve (déjà jouée) sur la base de travail :
    PYTHONPATH=src python scripts/couverture24_ecritures.py --base labuse_scanfix --appliquer
    # sur la base servie, APRÈS autorisation de Vic :
    PYTHONPATH=src python scripts/couverture24_ecritures.py --base labuse --appliquer [--etapes …]
    # retour arrière (depuis la sauvegarde prise au début) :
    PYTHONPATH=src python scripts/couverture24_ecritures.py --base labuse --retour-arriere

Étapes (``--etapes`` pour en choisir) :
  mvt_sd    aléa mouvement de terrain de Saint-Denis (DEAL, PAC du 26/11/2026) — MOUVEMENT DE TERRAIN SEUL :
            la DEAL ne renvoie plus l'inondation de Saint-Denis ce jour, un rechargement complet la perdrait
            (la garde le refuse) ;
  gpu       info-surf GPU : ZAD (05) et préemption ENS (03) gardés, PEB sans doublon, Pierrefonds conservé ;
  cdl       périmètres d'intervention du Conservatoire du littoral (Géoplateforme) ;
  safer     préemption SAFER sur les zones A et N (décret n° 2017-1127 du 30 juin 2017) ;
  dpu_port  DPU renforcé du Port d'après la délibération du 28/10/2004 (zones U, 1AU, 2AU) ;
  note_peb  note de couverture de la source 108 (PEB) : Pierrefonds est servi.

Chaque étape passe par la garde « jamais moins de communes qu'avant » (couche, sous-type). Avant toute
écriture : sauvegarde ``spatial_layers_bak_couv24`` (lignes des kinds touchés) et ``data_sources_bak_couv24``.
"""
from __future__ import annotations

import argparse
import json
import sys

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

KINDS = ("georisque_alea", "dpu", "peb", "zad", "ens_preemption", "cdl_intervention", "safer_preemption")
ETAPES = ("mvt_sd", "gpu", "cdl", "safer", "dpu_port", "note_peb")

NOTE_PEB = ("Plans d'exposition au bruit des deux aérodromes de l'île : Roland-Garros (zones A, B, C, D, via les "
            "annexes du Géoportail de l'urbanisme) et Pierrefonds (zones A, B, C, D, DGAC/STAC, arrêté préfectoral "
            "du 29/03/2017). Une parcelle hors de ces zones n'est exposée à aucun PEB.")
BASE_SAFER = ("Décret n° 2017-1127 du 30 juin 2017 (SAFER de La Réunion, sans condition de durée ni de superficie "
              "minimale) ; art. L143-1 du code rural et de la pêche maritime (terrains à vocation agricole : zones A "
              "et N des documents d'urbanisme)")
PORT = {
    "etiquette": "d'après la délibération du 28 octobre 2004 (Le Port)",
    "citation": ("Droit de Préemption Urbain renforcé — Partie du territoire situées en zone U, 1Au et 2Au du PLU — "
                 "délibération du Conseil Municipal du 28 octobre 2004"),
    "source_citation": ("Annexes du PLU du Port (GPU, 97407_annexes_1ersupautres_20241209.pdf, § 5 « Droit de "
                        "Préemption Urbain et Commercial ») ; délibération n° 2024-008 du 01/02/2024 (mise en "
                        "conformité, ID 974-219740073-20240201-DL_2024_008-DE)"),
    "lien": ("https://file.ville-port.re/app/actes/contenu/D%C3%A9lib%C3%A9rations/Ville/2024/(CM%2002%20FEVRIER)"
             "%2001-02-2024/2024-008%20Mise%20en%20conformit%C3%A9%20des%20droits%20de%20pr%C3%A9emption%20de%20la"
             "%20Commune%20-%20modification%20n%C2%B0%202%20du%20PLU.pdf"),
}


def empreinte(s) -> dict:
    rows = s.execute(text(
        "SELECT kind, coalesce(subtype, '') st, count(*), count(DISTINCT commune), "
        "sum(hashtext(id::text || md5(ST_AsBinary(geom_2975))))::bigint "
        "FROM spatial_layers WHERE kind = ANY(:k) GROUP BY 1, 2 ORDER BY 1, 2"), {"k": list(KINDS)}).all()
    note = s.execute(text("SELECT couverture_note FROM data_sources WHERE id = 108")).scalar()
    return {"couches": {f"{k}/{st}": [int(n), int(c), int(h or 0)] for k, st, n, c, h in rows},
            "note_peb": note}


def sauvegarder(s) -> None:
    s.execute(text("DROP TABLE IF EXISTS spatial_layers_bak_couv24"))
    s.execute(text("CREATE TABLE spatial_layers_bak_couv24 AS SELECT * FROM spatial_layers WHERE kind = ANY(:k)"),
              {"k": list(KINDS)})
    s.execute(text("DROP TABLE IF EXISTS data_sources_bak_couv24"))
    s.execute(text("CREATE TABLE data_sources_bak_couv24 AS SELECT * FROM data_sources WHERE id = 108"))


def retour_arriere(s) -> None:
    if not s.execute(text("SELECT to_regclass('spatial_layers_bak_couv24') IS NOT NULL")).scalar():
        sys.exit("aucune sauvegarde spatial_layers_bak_couv24 — retour arrière impossible")
    s.connection().info["couverture_baisse_autorisee"] = True     # remise à l'état d'avant : voulue
    s.execute(text("DELETE FROM spatial_layers WHERE kind = ANY(:k)"), {"k": list(KINDS)})
    cols = [c for (c,) in s.execute(text(
        "SELECT column_name FROM information_schema.columns WHERE table_name = 'spatial_layers_bak_couv24' "
        "AND column_name IN (SELECT column_name FROM information_schema.columns WHERE table_name = 'spatial_layers') "
        "ORDER BY ordinal_position"))]
    cl = ", ".join(cols)
    s.execute(text(f"INSERT INTO spatial_layers ({cl}) SELECT {cl} FROM spatial_layers_bak_couv24"))
    s.execute(text("UPDATE data_sources d SET couverture_note = b.couverture_note FROM data_sources_bak_couv24 b "
                   "WHERE d.id = b.id"))


def etape(s, nom: str, log) -> None:
    if nom == "mvt_sd":
        from labuse.ingestion import layers_ingest as L
        sids = {n: i for i, n in s.execute(text("SELECT id, name FROM data_sources"))}
        s.execute(text("DELETE FROM spatial_layers WHERE kind = 'georisque_alea' AND subtype = 'mouvement_terrain' "
                       "AND commune = 'Saint-Denis'"))
        ancien = L._ALEA_LAYERS
        L._ALEA_LAYERS = (("ALEA_MOUVEMENT_TERRAIN", "mouvement_terrain"),)
        try:
            n = L.ingest_georisque_alea(s, None, "Saint-Denis", None, sids, "97411")
        finally:
            L._ALEA_LAYERS = ancien
        if n == 0:
            raise RuntimeError("DEAL : 0 zone d'aléa mouvement de terrain pour Saint-Denis — rien n'est remplacé")
        log(f"  mvt_sd : {n} zone(s)")
    elif nom == "gpu":
        from labuse.ingestion import gpu_infos
        sid_dpu = s.execute(text("SELECT id FROM data_sources WHERE name = :n"), {"n": gpu_infos.SOURCE_DPU}).scalar()
        sid_peb = s.execute(text("SELECT id FROM data_sources WHERE name = :n"), {"n": gpu_infos.SOURCE_PEB}).scalar()
        r = gpu_infos.ingest_gpu_infos(s, source_id_dpu=sid_dpu, source_id_peb=sid_peb, log=log)
        log(f"  gpu : DPU {r['dpu']}, PEB {r['peb']} {r['peb_zones']}, ZAD/ENS {r['zad_ens']}")
    elif nom == "cdl":
        from labuse.ingestion.cdl_perimetres import ingest_cdl_perimetres
        ingest_cdl_perimetres(s, log=log)
    elif nom == "safer":
        s.execute(text("DELETE FROM spatial_layers WHERE kind = 'safer_preemption'"))
        n = s.execute(text(
            "INSERT INTO spatial_layers (kind, subtype, name, geom, attrs, data_source_id, commune) "
            "SELECT 'safer_preemption', attrs->>'typezone', 'Préemption SAFER possible (zone ' || (attrs->>'typezone') "
            "|| ' du PLU)', geom, jsonb_build_object('zone', attrs->>'libelle', 'typezone', attrs->>'typezone', "
            "'idurba', attrs->>'idurba', 'base_legale', CAST(:b AS text), 'source', "
            "'règle LABUSE sur le zonage GPU — COUVERTURE-24 lot 3'), 3, commune "
            "FROM spatial_layers WHERE kind = 'plu_gpu_zone' AND attrs->>'typezone' IN ('A', 'N')"),
            {"b": BASE_SAFER}).rowcount
        log(f"  safer : {n} zone(s) A/N")
    elif nom == "dpu_port":
        s.execute(text("DELETE FROM spatial_layers WHERE kind = 'dpu' AND attrs->>'origine' = 'deliberation' "
                       "AND commune = 'Le Port'"))
        n = s.execute(text(
            "INSERT INTO spatial_layers (kind, subtype, name, geom, attrs, data_source_id, commune) "
            "SELECT 'dpu', 'dpu_renforce', 'DPU renforcé — d''après la délibération du 28/10/2004', geom, "
            "jsonb_build_object('origine', 'deliberation', 'zone', attrs->>'libelle', 'typezone', attrs->>'typezone', "
            "'idurba', attrs->>'idurba', 'etiquette', CAST(:e AS text), 'deliberation_date', '2004-10-28', "
            "'citation', CAST(:c AS text), 'source_citation', CAST(:sc AS text), 'lien', CAST(:l AS text)), "
            "107, 'Le Port' FROM spatial_layers WHERE kind = 'plu_gpu_zone' AND commune = 'Le Port' "
            "AND (attrs->>'typezone' = 'U' OR attrs->>'typezone' LIKE 'AU%')"),
            {"e": PORT["etiquette"], "c": PORT["citation"], "sc": PORT["source_citation"], "l": PORT["lien"]}).rowcount
        log(f"  dpu_port : {n} zone(s) U/AU")
    elif nom == "note_peb":
        s.execute(text("UPDATE data_sources SET couverture_note = :n, updated_at = now() WHERE id = 108"),
                  {"n": NOTE_PEB})
        log("  note_peb : mise à jour")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True, choices=["labuse_scanfix", "labuse"])
    ap.add_argument("--appliquer", action="store_true")
    ap.add_argument("--retour-arriere", action="store_true")
    ap.add_argument("--etapes", default=",".join(ETAPES))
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
        sauvegarder(s)
        s.commit()
        for nom in [e for e in a.etapes.split(",") if e]:
            assert nom in ETAPES, nom
            etape(s, nom, print)
            s.commit()                    # une étape = un commit gardé (refusé si une commune est perdue)
        print(json.dumps({"avant": avant, "apres": empreinte(s)}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
