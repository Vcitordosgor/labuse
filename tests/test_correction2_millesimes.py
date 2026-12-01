"""CORRECTION-2 — LOT 0 : le FILET « millésimes publiés » et « bâti compté une seule fois ».

Valeurs officielles relevées le 29-30/11/2026 sur les fichiers publiés (géo-DVF 2026-S1 du 20/10/2026,
DHUP SRU 2026 du 11/08/2026, Cerema conso ENAF 2011-2025 du 24/07/2026, INSEE RP 2023 IRIS) et sur
la BD TOPO (union des empreintes). Écrits AVANT correction.

  · Les tests `reel` lisent la base SERVIE `labuse` en LECTURE SEULE. Ceux qui portent sur une DONNÉE
    restent ROUGES tant que le lot d'écriture correspondant n'est pas autorisé et joué
    (`~/Desktop/audit-outils/A-AUTORISER.md`) — c'est attendu. L'APRÈS est prouvé sans écrire par
    `scripts/correction2_mesure.py` (session ombre).
  · Les tests de CODE (registre DVF honnête, millésime RP lu en base, règle union, chargeurs) passent
    au vert dès le LOT 1.
"""
from __future__ import annotations

import re
from contextlib import contextmanager
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

APP_URL = "postgresql+psycopg://openclaw@localhost:5432/labuse"
reel = [pytest.mark.db, pytest.mark.reel]


@contextmanager
def _ro():
    eng = create_engine(APP_URL, connect_args={"options": "-c default_transaction_read_only=on"})
    try:
        with Session(eng) as db:
            db.execute(text("SET statement_timeout = 0"))
            yield db
    finally:
        eng.dispose()


# ───────────── 1 à 4 — DVF par parcelle ─────────────
@pytest.mark.db
@pytest.mark.reel
def test_01_dvf_parcelle_porte_2026_s1():
    with _ro() as db:
        n = db.execute(text("SELECT count(DISTINCT id_mutation) FROM dvf_mutations_parcelle "
                            "WHERE date_mutation >= '2026-01-01'")).scalar()
    # géo-DVF 2026-S1 : 2 351 mutations avec parcelle 974 (fichier recompté)
    assert n >= 2300, f"dvf_mutations_parcelle : {n} mutations 2026 (attendu ≈ 2 351, géo-DVF 2026-S1)"


@pytest.mark.db
@pytest.mark.reel
def test_02_estimer_he0354_periode_2022_2026():
    from labuse.api.app import parcel_fiche
    from labuse.pige import estimer3
    with _ro() as db:
        r = estimer3.rapport3(db, "97414000HE0354", parcel_fiche("97414000HE0354", db=db))
    desc = (r.get("estimation") or {}).get("comparables_desc") or ""
    assert "2022–2026" in desc, f"Estimer HE0354 : « {desc} » (attendu période 2022–2026)"


@pytest.mark.db
@pytest.mark.reel
def test_03_communes_terrain_nu_2026_servi():
    from labuse.api import moteurs
    with _ro() as db:
        d = moteurs._barometre_data(db, None)
    t = {x["trimestre"]: x for x in d.get("terrain_trimestres") or []}
    for q in ("2026T1", "2026T2"):
        assert q in t and (t[q].get("mutations") or 0) > 0, f"terrain nu île {q} : {t.get(q)} (attendu servi)"


@pytest.mark.db
@pytest.mark.reel
def test_04_registre_dvf_lu_sur_les_tables_servies():
    """CODE (vert dès le LOT 1) : l'horizon DVF servi = le plus ancien des max(date_mutation) des
    tables réellement lues ; le libellé ne dit « millésime X » que si TOUTES atteignent la fin de X."""
    from labuse.api.modules import _fraicheur_couche
    from labuse.ingestion import dvf_etalab
    with _ro() as db:
        f = _fraicheur_couche(db, "DVF / valeurs foncières")
        m1 = db.execute(text("SELECT max(date_mutation)::date FROM dvf_mutations")).scalar()
        m2 = db.execute(text("SELECT max(date_mutation)::date FROM dvf_mutations_parcelle")).scalar()
    assert f["horizon"] == min(m1, m2).isoformat(), f
    m = re.search(r"millésime (\d{4})(?:-S(\d))?", f["millesime"] or "")
    if m:
        fin = dvf_etalab.periode_bornes(int(m.group(1)), int(m.group(2)) if m.group(2) else None)[1]
        assert min(m1, m2) >= fin, f"registre : « {f['millesime']} » alors que la table par parcelle " \
                                   f"s'arrête au {m2}"


# ───────────── 5 à 7 — SRU 2026 ─────────────
def _sru(db):
    return {r[0]: (float(r[1]), float(r[2]), float(r[3])) for r in db.execute(text(
        "SELECT insee, objectif_pct, taux_lls, greatest(objectif_pct - taux_lls, 0) "
        "FROM commune_contexte_sru"))}


@pytest.mark.db
@pytest.mark.reel
def test_05_sru_saint_joseph_2026():
    with _ro() as db:
        cible, taux, deficit = _sru(db)["97412"]
    assert (cible, taux, round(deficit + 1e-9, 1)) == (25.0, 14.13, 10.9), (cible, taux, deficit)


@pytest.mark.db
@pytest.mark.reel
@pytest.mark.parametrize("insee", ["97411", "97418", "97409", "97420"])
def test_06_sru_cibles_25(insee):
    with _ro() as db:
        assert _sru(db)[insee][0] == 25.0


@pytest.mark.db
@pytest.mark.reel
@pytest.mark.parametrize("insee, deficit", [("97406", 3.6), ("97405", 17.8), ("97422", 7.5)])
def test_07_sru_deficits(insee, deficit):
    with _ro() as db:
        d = _sru(db)[insee][2]
    assert round(d + 1e-9, 1) == deficit, (insee, d)


# ───────────── 8 — conso ENAF Cerema 2011-2025 ─────────────
@pytest.mark.db
@pytest.mark.reel
@pytest.mark.parametrize("insee, ha", [("97411", 43.2), ("97410", 12.9), ("97402", 12.0)])
def test_08_enaf_2021_2024(insee, ha):
    with _ro() as db:
        v = db.execute(text("SELECT conso_2021_2024_m2 FROM commune_conso_enaf WHERE insee=:i"),
                       {"i": insee}).scalar()
    assert round(v / 1e4, 1) == ha, (insee, v)


# ───────────── 9 — Étude de zone : millésime RP lu en base ─────────────
def _zone_bh0104(db):
    import json
    from labuse import zone
    g = db.execute(text("SELECT ST_AsGeoJSON(ST_Transform(ST_Buffer(ST_Centroid(geom_2975), 1000), 4326)) "
                        "FROM parcels WHERE idu='97411000BH0104'")).scalar()
    return zone.age_structure_zone(db, json.loads(g))


@pytest.mark.db
@pytest.mark.reel
def test_09a_zone_millesime_lu_en_base():
    """CODE (vert dès le LOT 1) : plus de « RP 2022 » écrit en dur."""
    from labuse.ingestion.iris_rp import millesime_iris_rp
    with _ro() as db:
        age, mill = _zone_bh0104(db), millesime_iris_rp(db)
    assert age["millesime"].startswith(mill + " "), (age["millesime"], mill)


@pytest.mark.db
@pytest.mark.reel
def test_09b_zone_rp_2023():
    with _ro() as db:
        age = _zone_bh0104(db)
    assert age["millesime"].startswith("RP 2023"), age["millesime"]


def test_09c_zone_sans_millesime_en_dur():
    src = Path("src/labuse/zone.py").read_text(encoding="utf-8")
    assert '"RP 2022 (INSEE' not in src and "INSEE RP2022 par IRIS" not in src


# ───────────── 10 — RNE ─────────────
@pytest.mark.db
@pytest.mark.reel
def test_10_rne_recharge():
    with _ro() as db:
        d = db.execute(text("SELECT max(ingested_at)::date FROM pm_dirigeants")).scalar()
    assert d > date(2026, 7, 5), f"dernier chargement RNE le {d}"


# ───────────── 11 à 13 — bâti BD TOPO compté une fois ─────────────
@pytest.mark.db
@pytest.mark.reel
@pytest.mark.parametrize("idu, lo, hi", [("97401000AL0157", 100, 130), ("97414000EO0638", 4.0, 4.6)])
def test_11_12_parcel_bati_emprise_union(idu, lo, hi):
    with _ro() as db:
        v = db.execute(text("SELECT bati_m2 FROM parcel_bati_emprise WHERE idu=:i"), {"i": idu}).scalar()
    assert lo <= v <= hi, f"{idu} : {v:.1f} m² (attendu {lo}-{hi}, union des empreintes)"


@pytest.mark.db
@pytest.mark.reel
def test_13_dormants_893_dont_la_plaine_31():
    from labuse.api import modules
    kw = dict(count_only=True, etats=True, months=24, nature=None, limit=300, offset=0, geo="tous")
    with _ro() as db:
        ile = modules.permis(db=db, commune=None, **kw)["etats"]["dormant"]
        lp = modules.permis(db=db, commune="La Plaine-des-Palmistes", **kw)["etats"]["dormant"]
    # 893 / 31 mesurés juste après le lot `bati` (30/11/2026 13:52), AVANT Sitadel 2026-11 ; Sitadel (+305
    # permis, joué ensuite) porte l'île à 907, La Plaine inchangée à 31.
    assert (ile, lp) == (907, 31), (ile, lp)


# ───────────── 14 · 15 — Sitadel, BODACC ─────────────
@pytest.mark.db
@pytest.mark.reel
def test_14_sitadel_publication_2026_11():
    with _ro() as db:
        # millésime SERVI (registre `data_sources`, écrit par la chaîne) — `raw->>'sdes_millesime'` n'est
        # rempli que par un chargement épinglé (`--millesime`), pas par la réconciliation mensuelle.
        m = db.execute(text("SELECT source_millesime FROM data_sources "
                            "WHERE name = 'SITADEL (autorisations d''urbanisme)'")).scalar()
        n = db.execute(text("SELECT count(*) FROM sitadel_permits")).scalar()
    assert m >= "2026-11" and n >= 52281, (m, n)


@pytest.mark.db
@pytest.mark.reel
def test_15_bodacc_procedures_recentes():
    with _ro() as db:
        d = db.execute(text("SELECT max(date_annonce) FROM bodacc_procedures")).scalar()
    assert d >= date(2026, 11, 1), d


# ───────────── 16 — unitaire : deux empreintes identiques superposées comptent UNE fois ─────────────
@pytest.mark.db
def test_16_bati_fill_union_doublon(db_session):
    from labuse.faisabilite import viabilisation_build as vb
    carre = "POLYGON((55.45 -20.90, 55.4502 -20.90, 55.4502 -20.9002, 55.45 -20.9002, 55.45 -20.90))"
    bat = "POLYGON((55.4500 -20.9000, 55.4501 -20.9000, 55.4501 -20.9001, 55.4500 -20.9001, 55.4500 -20.9000))"
    idu = "97499000ZZ0016"
    db_session.execute(text(
        "INSERT INTO parcels (idu, commune, geom, geom_2975) VALUES (:i, 'Test', "
        "ST_SetSRID(ST_GeomFromText(:w),4326), ST_Transform(ST_SetSRID(ST_GeomFromText(:w),4326),2975)) "
        "ON CONFLICT (idu) DO NOTHING"), {"i": idu, "w": carre})
    for _ in range(2):   # la BD TOPO chargée deux fois (deux communes) : même géométrie, deux lignes
        db_session.execute(text(
            "INSERT INTO spatial_layers (kind, subtype, name, geom) VALUES "
            "('batiment', 'test', 'doublon', ST_SetSRID(ST_GeomFromText(:w),4326))"), {"w": bat})
    db_session.execute(text(
        "INSERT INTO sitadel_permits (permit_id, type, date, commune, idu_codes) "
        "VALUES ('PC97499ZZ016', 'PC', now(), 'Test', CAST(:c AS jsonb))"), {"c": f'["{idu}"]'})
    db_session.execute(text(vb._BATI_CREATE))
    db_session.execute(text(vb._BATI_FILL))
    servi = db_session.execute(text("SELECT bati_m2 FROM parcel_bati_emprise WHERE idu=:i"), {"i": idu}).scalar()
    une = db_session.execute(text(
        "SELECT ST_Area(ST_Transform(ST_SetSRID(ST_GeomFromText(:w),4326),2975))"), {"w": bat}).scalar()
    assert servi == pytest.approx(une, rel=1e-6), f"{servi:.2f} m² servis pour {une:.2f} m² de bâti réel"


# ───────────── structurel : toute emprise bâtie BD TOPO passe par ST_Union ─────────────
#: lecteurs qui ADDITIONNENT encore des intersections de `kind='batiment'` sans ST_Union ni DISTINCT
#: géométrique, laissés EN L'ÉTAT parce que les corriger bouge un chiffre décidé ailleurs (Bilan,
#: scoring) : chacun renvoie à sa question dans ~/Desktop/audit-outils/DECISIONS.md (C2-D1).
EXEMPTES_SUM_BATIMENT = {
    "src/labuse/faisabilite/residuel.py": "C2-D1 — bâti retranché du Bilan (résiduel) : bouge des bilans",
    "src/labuse/scoring/score_v.py": "C2-D1 — entrée de scoring (q_v20 figé ; prochain run seulement)",
    "src/labuse/cascade/context.py": "C2-D1 — cascade gelée (tuiles)",
    "src/labuse/ingestion/division_or.py": "C2-D1 — Division en or (masquée)",
    "src/labuse/ingestion/ortho_piscines.py": "C2-D1 — détection piscines (part bâtie d'une détection)",
}


def test_structurel_emprise_batiment_union():
    fautifs = []
    for f in sorted(Path("src/labuse").rglob("*.py")):
        lignes = f.read_text(encoding="utf-8").splitlines()
        for i, l in enumerate(lignes):
            if not re.search(r"sum\(\s*(round\()?\s*ST_Area\(\s*ST_Intersection", l, re.I):
                continue
            ctx = "\n".join(lignes[max(0, i - 12):i + 12])
            # DISTINCT géométrique (doublons de chargement écartés) = déjà dédoublonné
            if "batiment" not in ctx or "SELECT DISTINCT" in ctx.upper():
                continue
            if str(f) not in EXEMPTES_SUM_BATIMENT:
                fautifs.append(f"{f}:{i + 1}")
    assert not fautifs, f"emprise bâtie additionnée sans ST_Union (double compte BD TOPO) : {fautifs}"


def test_structurel_bati_fill_meme_regle_que_producteur_unique():
    from labuse.faisabilite import viabilisation_build as vb
    assert "ST_Union(ST_Intersection(" in vb._BATI_FILL and "sum(ST_Area" not in vb._BATI_FILL
