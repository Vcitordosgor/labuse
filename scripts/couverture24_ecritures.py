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
  dpu_port  DPU renforcé du Port d'après les annexes du PLU en vigueur (zones U, 1AU, 2AU ; délibérations 2004/2018/2024) ;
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
#: noms des tables de sauvegarde ; `--fenetre f2` → `spatial_layers_bak_couv24_f2` (une sauvegarde PAR fenêtre
#: d'écriture : le retour arrière d'une fenêtre ne défait pas les fenêtres précédentes).
BAK = {"sl": "spatial_layers_bak_couv24", "ds": "data_sources_bak_couv24"}
ETAPES = ("mvt_sd", "gpu", "cdl", "safer", "dpu_port", "note_peb")

NOTE_PEB = ("Plans d'exposition au bruit des deux aérodromes de l'île : Roland-Garros (zones A, B, C, D, via les "
            "annexes du Géoportail de l'urbanisme) et Pierrefonds (zones A, B, C, D, DGAC/STAC, arrêté préfectoral "
            "du 29/03/2017). Une parcelle hors de ces zones n'est exposée à aucun PEB.")
PORT = {
    # Base corrigée le 01/12/2026 (question de Vic « pourquoi Le Port et pas Saint-Benoît ») : la règle par
    # zones est écrite dans les ANNEXES DU PLU EN VIGUEUR (approuvé le 02/10/2018, modifié les 17/12/2019 et
    # 01/02/2024), pas seulement dans la délibération de 2004 (qui visait le PLU du 29/07/2004).
    # libellé décidé par Vic (01/12/2026) : la base est l'ANNEXE du PLU EN VIGUEUR (approuvé le 02/10/2018)
    "etiquette": "d'après les annexes du PLU approuvé le 02/10/2018",
    "citation": ("Droit de Préemption Urbain renforcé — Partie du territoire situées en zone U, 1Au et 2Au du PLU — "
                 "délibération du Conseil Municipal du 28 octobre 2004 ; plan des périmètres particuliers : "
                 "« DPU (zones 1AU, 2AU et U du PLU) »"),
    "source_citation": ("Annexes du PLU du Port publiées au GPU le 09/12/2024 : 97407_annexes_1ersupautres_20241209.pdf "
                        "p. 248 (§ 5 « Droit de Préemption Urbain et Commercial ») et "
                        "97407_annexes_51planperimparticuliers_20241209.pdf (vignette 3.3 DPU) ; délibérations "
                        "n° 2004-172 du 28/10/2004, n° 2018-144 du 02/10/2018 (adaptation au PLU révisé) et "
                        "n° 2024-008 du 01/02/2024 (mise en conformité avec la modification n° 2, ID "
                        "974-219740073-20240201-DL_2024_008-DE)"),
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


def sauvegarder(s, refaire: bool = False) -> bool:
    """Sauvegarde AVANT la première écriture. Une sauvegarde déjà prise est CONSERVÉE (une seconde série
    d'étapes ne doit pas écraser l'état d'origine : le retour arrière ramène toujours l'avant-première-
    écriture). ``refaire`` (``--nouvelle-sauvegarde``) seulement après un retour arrière complet."""
    if not refaire and s.execute(text(f"SELECT to_regclass('{BAK['sl']}') IS NOT NULL")).scalar():
        return False
    s.execute(text(f"DROP TABLE IF EXISTS {BAK['sl']}"))
    s.execute(text(f"CREATE TABLE {BAK['sl']} AS SELECT * FROM spatial_layers WHERE kind = ANY(:k)"),
              {"k": list(KINDS)})
    s.execute(text(f"DROP TABLE IF EXISTS {BAK['ds']}"))
    s.execute(text(f"CREATE TABLE {BAK['ds']} AS SELECT * FROM data_sources WHERE id = 108"))
    return True


def retour_arriere(s) -> None:
    if not s.execute(text(f"SELECT to_regclass('{BAK['sl']}') IS NOT NULL")).scalar():
        sys.exit(f"aucune sauvegarde {BAK['sl']} — retour arrière impossible")
    s.connection().info["couverture_baisse_autorisee"] = True     # remise à l'état d'avant : voulue
    s.execute(text("DELETE FROM spatial_layers WHERE kind = ANY(:k)"), {"k": list(KINDS)})
    cols = [c for (c,) in s.execute(text(
        f"SELECT column_name FROM information_schema.columns WHERE table_name = '{BAK['sl']}' "
        "AND column_name IN (SELECT column_name FROM information_schema.columns WHERE table_name = 'spatial_layers') "
        "ORDER BY ordinal_position"))]
    cl = ", ".join(cols)
    s.execute(text(f"INSERT INTO spatial_layers ({cl}) SELECT {cl} FROM {BAK['sl']}"))
    s.execute(text(f"UPDATE data_sources d SET couverture_note = b.couverture_note FROM {BAK['ds']} b "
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
        from labuse import preemption_safer as S
        s.execute(text("DELETE FROM spatial_layers WHERE kind = 'safer_preemption'"))
        n = s.execute(text(
            "INSERT INTO spatial_layers (kind, subtype, name, geom, attrs, data_source_id, commune) "
            "SELECT 'safer_preemption', attrs->>'typezone', CAST(:lib AS text), geom, "
            "jsonb_build_object('zone', attrs->>'libelle', 'typezone', attrs->>'typezone', "
            "'idurba', attrs->>'idurba', 'base_legale', CAST(:b AS text), 'reserve', CAST(:r AS text), "
            "'source', 'règle LABUSE sur le zonage GPU (zones A et N) — COUVERTURE-24 lot 3'), 3, commune "
            "FROM spatial_layers WHERE kind = 'plu_gpu_zone' AND attrs->>'typezone' IN ('A', 'N')"),
            {"lib": S.LIBELLE, "b": S.BASE_LEGALE, "r": S.RESERVE}).rowcount
        log(f"  safer : {n} zone(s) A/N")
    elif nom == "dpu_port":
        s.execute(text("DELETE FROM spatial_layers WHERE kind = 'dpu' AND attrs->>'origine' = 'deliberation' "
                       "AND commune = 'Le Port'"))
        n = s.execute(text(
            "INSERT INTO spatial_layers (kind, subtype, name, geom, attrs, data_source_id, commune) "
            "SELECT 'dpu', 'dpu_renforce', 'DPU renforcé — d''après les annexes du PLU approuvé le 02/10/2018', geom, "
            "jsonb_build_object('origine', 'deliberation', 'zone', attrs->>'libelle', 'typezone', attrs->>'typezone', "
            "'idurba', attrs->>'idurba', 'etiquette', CAST(:e AS text), 'deliberation_date', '2024-02-01', "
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
    ap.add_argument("--fenetre", default="",
                    help="suffixe de la sauvegarde (ex. f2) : une sauvegarde et un retour arrière PAR fenêtre")
    ap.add_argument("--nouvelle-sauvegarde", action="store_true",
                    help="refaire la sauvegarde (seulement après un retour arrière complet)")
    a = ap.parse_args()
    if a.fenetre:
        assert a.fenetre.isalnum(), a.fenetre
        BAK["sl"], BAK["ds"] = f"spatial_layers_bak_couv24_{a.fenetre}", f"data_sources_bak_couv24_{a.fenetre}"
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
            s.commit()                    # une étape = un commit gardé (refusé si une commune est perdue)
        print(json.dumps({"avant": avant, "apres": empreinte(s)}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
