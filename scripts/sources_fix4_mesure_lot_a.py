"""SOURCES-FIX-4 · Lot A — MESURE avant toute écriture.

Sur 20 parcelles témoins (12 témoins de cohérence + 97408000AP0762 + 7 parcelles en limite de
commune touchant un bâtiment dupliqué), calcule la fiche servie (`_q_v2_fiche`) AVANT puis APRÈS
la correction du lot A appliquée dans une transaction locale qui est ANNULÉE à la fin (ROLLBACK) :

  1. doublons stricts (même kind, géométrie binaire, sous-type, nom, attributs) supprimés en
     gardant la ligne référencée par `parcel_couche_intersection` / `rnb_rattachement_bdtopo`
     (sinon le plus petit id) ;
  2. colonne `commune` recalculée par la géométrie (commune qui porte la plus grande part :
     surface pour un polygone, longueur pour une ligne, point contenu sinon commune la plus proche),
     sur le référentiel `communes_contours` (geo.api.gouv.fr), comme `voirie_communes.py`.

La correction est limitée aux objets situés à moins de 3 km des témoins (tout ce qu'une fiche peut
lire : distances, reculs, intersections). Rien n'est écrit : la session finit par ROLLBACK.

Sortie : tableau avant/après de chaque valeur de fiche qui change, par parcelle (JSON + Markdown).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from labuse.db import make_engine

TEMOINS_COHERENCE = [
    "97411000IN0347", "97411000IE0241", "97411000HC0139", "97424000AE0050",
    "97424000AM0893", "97421000AB0133", "97411000AO0753", "97411000EY0173",
    "97417000BI0076", "97411000AB0785", "97411000HN0074", "97411000DR0042",
]
TEMOINS_LIMITE = [  # en limite de commune, touchant un bâtiment présent 2 fois sous une autre commune
    "97403000AH0244", "97408000AB0327", "97422000AD1249", "97401000AD0875",
    "97411000AV0466", "97419000AD0229", "97421000AB0368",
]
TEMOINS = TEMOINS_COHERENCE + ["97408000AP0762"] + TEMOINS_LIMITE

#: kinds `spatial_layers` du lot A (fiches 3, 6, 8, 9, 10, 15, 17, 19, 20, 22, 25, 28, 32, 33, 34,
#: 36, 38, 44, 105, 106, 107, 112, 113, 115, 116, 118, 145).
KINDS = [
    "plu_gpu_zone", "plu_gpu_prescription", "pente", "foret_publique", "potentiel_foncier", "sar",
    "safer", "batiment", "voirie", "water", "ravine", "cimetiere", "construction_lineaire",
    "construction_surfacique", "zone_activite", "bassin_versant", "amenite", "osm_faux_positif",
    "amenite_bpe", "ocs_ge", "ens", "trait_de_cote", "sol_pollue", "cavite", "icpe", "mvt", "qpv",
    "tva_primo", "sup", "dpu", "zone_humide", "endiguement",
]
#: tables à colonne commune + géométrie (fiches 5, 16, 18, 86, 126, 154).
TABLES_COMMUNE = {
    "dvf_mutations": "id", "sitadel_permits": "id", "adresses": "id_ban",
    "sirene_etablissements": "siret", "arcep_immeubles": "imb_id", "lieux_dits": "id",
}
#: tables à doublons de lignes (fiches 5, 84, 88).
TABLES_DOUBLONS = ["dvf_mutations_parcelle", "dvf_mutations_histo", "pige_prix_historique", "trafic_rn"]

BUFFER_M = 3000




def aplatir(obj, prefixe="", out=None):
    out = {} if out is None else out
    if isinstance(obj, dict):
        for k, v in obj.items():
            aplatir(v, f"{prefixe}.{k}" if prefixe else str(k), out)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            aplatir(v, f"{prefixe}[{i}]", out)
    else:
        out[prefixe] = obj
    return out


def fiches(s, idus):
    from labuse.api.app import _q_v2_fiche
    out = {}
    for idu in idus:
        sp = s.begin_nested()  # une fiche en échec ne doit pas empoisonner la transaction
        try:
            out[idu] = aplatir(json.loads(json.dumps(_q_v2_fiche(s, idu), default=str)))
            sp.commit()
        except Exception as e:  # noqa: BLE001 — parcelle non servie : notée telle quelle
            sp.rollback()
            out[idu] = {"__erreur__": f"{type(e).__name__}: {getattr(e, 'detail', e)}"}
    return out


def appliquer_correction(s, idus) -> dict:
    """Correction du lot A limitée à la zone des témoins, avec la MÊME fonction de rattachement que le
    correctif (`labuse_commune_geo`, posée dans la transaction puis annulée avec elle)."""
    from labuse.ingestion import rattachement_commune as rc
    stats = {}
    s.execute(text("SET LOCAL statement_timeout = '1800s'"))
    rc.construire_referentiel(s)
    s.execute(text(rc.FONCTION_COMMUNE))
    s.execute(text("""CREATE TEMP TABLE _zone ON COMMIT DROP AS
        SELECT ST_Buffer(geom_2975, :b) AS g FROM parcels WHERE idu = ANY(:idus)"""),
              {"b": BUFFER_M, "idus": idus})
    s.execute(text("CREATE INDEX ON _zone USING gist (g)"))
    s.execute(text("""CREATE TEMP TABLE _ref ON COMMIT DROP AS
        SELECT DISTINCT layer_id::int AS id FROM parcel_couche_intersection
        UNION SELECT layer_id::int FROM rnb_rattachement_bdtopo"""))
    s.execute(text("CREATE UNIQUE INDEX ON _ref (id)"))
    for kind in KINDS:
        s.execute(text("DROP TABLE IF EXISTS _cand"))
        s.execute(text("""CREATE TEMP TABLE _cand ON COMMIT DROP AS
            SELECT DISTINCT s.id FROM spatial_layers s JOIN _zone z
              ON s.geom_2975 && z.g AND ST_Intersects(s.geom_2975, z.g)
            WHERE s.kind = :k"""), {"k": kind})
        # doublons : toutes les copies de la même ligne (même hors zone) sont regroupées
        n_dup = s.execute(text("""
            WITH cle AS (SELECT s.id, md5(ST_AsBinary(s.geom)::text || '|' || coalesce(s.subtype,'') || '|'
                                || coalesce(s.name,'') || '|' || coalesce(s.attrs::text,'')) AS k
                         FROM spatial_layers s JOIN _cand USING (id)),
                 rang AS (SELECT c.id, row_number() OVER (PARTITION BY c.k
                                 ORDER BY (r.id IS NOT NULL) DESC, c.id) AS r
                          FROM cle c LEFT JOIN _ref r ON r.id = c.id)
            DELETE FROM spatial_layers WHERE id IN (SELECT id FROM rang WHERE r > 1)""")).rowcount
        n_com = s.execute(text("""
            UPDATE spatial_layers s SET commune = x.nom
            FROM (SELECT s2.id, labuse_commune_geo(s2.geom_2975) AS nom
                  FROM spatial_layers s2 JOIN _cand USING (id) WHERE s2.commune IS NOT NULL) x
            WHERE s.id = x.id AND x.nom IS NOT NULL AND s.commune IS DISTINCT FROM x.nom""")).rowcount
        stats[f"kind:{kind}"] = {"doublons_supprimes": n_dup, "commune_corrigee": n_com}
        print(f"  {kind}: -{n_dup} doublons, {n_com} communes", flush=True)
    for t, pk in TABLES_COMMUNE.items():
        n_com = s.execute(text(f"""
            UPDATE {t} t SET commune = x.nom
            FROM (SELECT DISTINCT t2.{pk} AS pk, labuse_commune_geo(ST_Transform(t2.geom, 2975)) AS nom
                  FROM {t} t2 JOIN _zone z ON ST_Intersects(ST_Transform(t2.geom, 2975), z.g)
                  WHERE t2.geom IS NOT NULL) x
            WHERE t.{pk} = x.pk AND x.nom IS NOT NULL AND t.commune IS DISTINCT FROM x.nom""")).rowcount
        stats[f"table:{t}"] = {"commune_corrigee": n_com}
    for t in TABLES_DOUBLONS:
        cols = [c for (c,) in s.execute(text(
            "SELECT column_name FROM information_schema.columns WHERE table_schema='public' "
            "AND table_name=:t AND column_name NOT IN ('id','created_at') ORDER BY ordinal_position"),
            {"t": t})]
        cle = " || '|' || ".join(f"coalesce({c}::text,'')" for c in cols)
        n_dup = s.execute(text(f"""
            DELETE FROM {t} WHERE id IN (
              SELECT id FROM (SELECT id, row_number() OVER (PARTITION BY md5({cle}) ORDER BY id) r
                              FROM {t}) x WHERE r > 1)""")).rowcount
        stats[f"table:{t}"] = {"doublons_supprimes": n_dup}
    return stats


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="docs/audit-2026-12/SOURCES-FIX-4/lot-a-mesure")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    eng = make_engine()
    s = sessionmaker(bind=eng, future=True)()
    try:
        s.execute(text("SET statement_timeout = '600s'"))
        avant1 = fiches(s, TEMOINS)
        print("fiches avant (1) calculées", flush=True)
        avant2 = fiches(s, TEMOINS)  # bruit : valeurs qui changent d'un calcul à l'autre (horodatages…)
        print("fiches avant (2) calculées", flush=True)
        (out / "avant.json").write_text(json.dumps(avant1, ensure_ascii=False, default=str))
        stats = appliquer_correction(s, TEMOINS)
        print("correction appliquée (non validée)", json.dumps(stats), flush=True)
        apres = fiches(s, TEMOINS)
        print("fiches après calculées", flush=True)
    finally:
        s.rollback()  # RIEN n'est écrit
        s.close()
    changements = {}
    for idu in TEMOINS:
        a1, a2, b = avant1[idu], avant2[idu], apres[idu]
        bruit = {k for k in set(a1) | set(a2) if a1.get(k) != a2.get(k)}
        diff = {k: {"avant": a1.get(k), "apres": b.get(k)}
                for k in sorted(set(a1) | set(b)) if k not in bruit and a1.get(k) != b.get(k)}
        changements[idu] = {"bruit_ignore": sorted(bruit), "changements": diff}
    (out / "mesure.json").write_text(json.dumps({"stats_correction": stats, "parcelles": changements},
                                                ensure_ascii=False, indent=1, default=str))
    lignes = ["# Lot A — mesure avant/après (transaction annulée)", "",
              f"Témoins : {len(TEMOINS)} · rayon de correction {BUFFER_M} m · base locale.", "",
              "## Correction appliquée dans la zone (puis annulée)", "",
              "| objet | doublons supprimés | commune corrigée |", "|---|---:|---:|"]
    for k, v in stats.items():
        lignes.append(f"| `{k}` | {v.get('doublons_supprimes', '—')} | {v.get('commune_corrigee', '—')} |")
    lignes += ["", "## Chiffres de fiche qui changent", "",
               "| parcelle | champ | avant | après |", "|---|---|---|---|"]
    total = 0
    for idu, c in changements.items():
        for k, v in c["changements"].items():
            total += 1
            lignes.append(f"| {idu} | `{k}` | {str(v['avant'])[:80]} | {str(v['apres'])[:80]} |")
    lignes += ["", f"**Total : {total} valeur(s) de fiche changée(s).**"]
    (out / "MESURE.md").write_text("\n".join(lignes) + "\n")
    print(f"{total} changement(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
