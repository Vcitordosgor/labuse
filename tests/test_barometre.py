"""Baromètre → onglet « Évolution » de Communes. Véracité (trimestre partiel), séries enrichies,
source unique du prix par commune (PDF ↔ tableau Communes), et le PDF « ne lève pas » (il n'avait
AUCUN test — canal marketing sans filet)."""
from __future__ import annotations

import pytest
from sqlalchemy import text


# ── §1a — un trimestre partiel est marqué (pas de barre courte muette), pur, sans DB ──

def test_marque_partiel():
    from labuse.api.moteurs import _marque_partiel
    partiel = [{"trimestre": "2025T4", "mutations": 100}, {"trimestre": "2025T3", "mutations": 1000},
               {"trimestre": "2025T2", "mutations": 1100}, {"trimestre": "2025T1", "mutations": 900},
               {"trimestre": "2024T4", "mutations": 1050}]
    _marque_partiel(partiel, "mutations")   # 100 < 60 % de la médiane (~1000) → partiel
    assert partiel[0]["partiel"] is True and all(not x["partiel"] for x in partiel[1:])
    complet = [dict(r) for r in partiel]
    complet[0]["mutations"] = 1000          # ≈ médiane → complet
    _marque_partiel(complet, "mutations")
    assert complet[0]["partiel"] is False


def test_tendance_pct_glissement_annuel():
    from labuse.api.moteurs import _tendance_pct
    s = [{"m": 3300, "partiel": False}, {"m": 3200, "partiel": False}, {"m": 3100, "partiel": False},
         {"m": 3050, "partiel": False}, {"m": 3000, "partiel": False}]
    assert _tendance_pct(s, "m") == 10                       # 3300 vs 3000 (4 trim = 1 an) → +10 %
    assert _tendance_pct([{"m": 9, "partiel": True}, *s], "m") == 10   # ignore le partiel en tête
    assert _tendance_pct(s[:3], "m") is None                # < 5 points → pas de tendance


# ── §3 — _barometre_data « ne lève pas ». M141 (commit 1ecba711, décision Vic) a RETIRÉ l'export PDF
#         du baromètre (route GET /barometre.pdf + générateur `barometre_pdf` supprimés en entier, bouton
#         front retiré) : il n'a plus vocation à sortir en PDF. Le test historique importait
#         `barometre_pdf` → ImportError depuis ce retrait. On teste ce qui RESTE (données de l'onglet
#         Évolution) ET on verrouille l'absence VOULUE du PDF (pas de ré-ajout silencieux). ──

@pytest.mark.db
def test_barometre_data_ne_leve_pas(db_session):
    from labuse.api import moteurs
    d = moteurs._barometre_data(db_session)   # ne lève pas
    for k in ("dvf_trimestres", "terrain_trimestres", "permis_trimestres", "tendance_ancien_pct",
              "tendance_terrain_pct", "tendance_permis_pct", "neuf_reference", "top_communes_prix",
              "top_communes_cap", "top_communes_total"):
        assert k in d
    # M141 — plus d'export PDF (ni fonction, ni route) : garde anti-ré-ajout silencieux.
    assert not hasattr(moteurs, "barometre_pdf")
    assert not any(getattr(r, "path", "").endswith("barometre.pdf") for r in moteurs.router.routes)


@pytest.mark.db
def test_retours15_b3_permis_alignes_sur_la_fenetre_dvf(db_session):
    """RETOURS-15 B3 — DVF et permis couvrent les MÊMES trimestres récents : la série permis est
    bornée au dernier trimestre DVF (le flux Sitadel est en avance → sinon 2024T1/T2 tombaient hors
    fenêtre permis et s'affichaient « — »). Le trimestre le plus récent est identique dans les deux."""
    from labuse.api import moteurs
    d = moteurs._barometre_data(db_session)
    dvf = [r["trimestre"] for r in d["dvf_trimestres"]]
    perm = [r["trimestre"] for r in d["permis_trimestres"]]
    if not dvf or not perm:
        pytest.skip("base de test sans DVF/Sitadel — alignement vérifié sur la base réelle")
    # aucune série permis ne dépasse le trimestre DVF le plus récent (axe de référence commun) :
    # c'est le correctif B3 (sans lui, Sitadel étant en avance, la fenêtre permis débordait DVF).
    assert max(perm) <= max(dvf)


# ── §1b — UN SEUL prix par commune : le PDF (baromètre) et le tableau (comparateur) lisent la
#         MÊME fonction `prix_ancien_communes`, plus une formule recopiée qui pourrait dériver. ──

@pytest.mark.db
def test_prix_ancien_source_unique_pdf_vs_comparateur(db_session):
    from labuse.api import comparateur
    from labuse.api.moteurs import prix_ancien_communes
    _wkt = "POLYGON((55.4 -21.0,55.4003 -21.0,55.4003 -20.9997,55.4 -20.9997,55.4 -21.0))"
    db_session.execute(text(
        "INSERT INTO parcels (idu, commune, section, numero, geom, geom_2975, surface_m2, centroid, bbox) VALUES "
        "('97499000TV0001','Testville','S','1', ST_GeomFromText(:w,4326),"
        " ST_Transform(ST_GeomFromText(:w,4326),2975), 500,"
        " ST_Centroid(ST_GeomFromText(:w,4326)), ST_Envelope(ST_GeomFromText(:w,4326))) ON CONFLICT (idu) DO NOTHING"),
        {"w": _wkt})
    # 100 ventes strictes à 3 000 €/m² bâti (300 000 € / 100 m²) → médiane 3 000, seuil ≥ 100 atteint
    db_session.execute(text(
        "INSERT INTO dvf_mutations (date_mutation, nature_mutation, valeur_fonciere, surface_reelle_bati, commune, geom) "
        "SELECT '2025-03-15', 'Vente', 300000, 100, 'Testville', ST_SetSRID(ST_Point(55.4,-21.0),4326) "
        "FROM generate_series(1, 100)"))
    pa = prix_ancien_communes(db_session)
    assert pa.get("Testville", {}).get("median") == 3000
    # le tableau Communes (comparateur._compute) lit la MÊME fonction → le MÊME chiffre
    # OUTIL-PERMIS-FIX-8 (LOT 3) — plus d'axe vélocité : cinq poids.
    out = comparateur._compute(db_session, {"stock": 0.3, "permis": 0.15,
                                            "deficit_sru": 0.15, "pression_zan": 0.10, "prix_neuf": 0.15})
    tv = next((r for r in out["communes"] if r["commune"] == "Testville"), None)
    assert tv is not None and tv["prix_ancien"] == 3000


# ── COMMUNE-124 (RETOUCHES-1 lot B) — garde-fou : un code qui ne résout aucune commune (code postal
#    passé pour l'INSEE, ou code hors des 24) doit lever 400, JAMAIS retomber sur l'île en silence. ──

@pytest.mark.db
def test_barometre_commune_inconnue_leve_400(db_session):
    from fastapi import HTTPException

    from labuse.api import moteurs
    _wkt = "POLYGON((55.4 -21.0,55.4003 -21.0,55.4003 -20.9997,55.4 -20.9997,55.4 -21.0))"
    db_session.execute(text(
        "INSERT INTO parcels (idu, commune, section, numero, geom, geom_2975, surface_m2, centroid, bbox) VALUES "
        "('97499000CI0001','Testville','S','1', ST_GeomFromText(:w,4326),"
        " ST_Transform(ST_GeomFromText(:w,4326),2975), 500,"
        " ST_Centroid(ST_GeomFromText(:w,4326)), ST_Envelope(ST_GeomFromText(:w,4326))) ON CONFLICT (idu) DO NOTHING"),
        {"w": _wkt})
    # (1) code introuvable (aucune parcelle left(idu,5)=ce code — ex. un code postal) → 400 explicite
    with pytest.raises(HTTPException) as ei:
        moteurs._barometre_data(db_session, insee="00000")
    assert ei.value.status_code == 400 and "inconnue" in (ei.value.detail or "").lower()
    # (2) île entière (insee None) reste servie — le défaut n'est pas cassé
    # RETOUCHES-1129 (A, n° 71) — un seul libellé du périmètre complet : « Toute l'île » (décision Vic).
    assert "Toute l'île" in moteurs._barometre_data(db_session)["perimetre"]
    # (3) un INSEE qui RÉSOUT sert SES chiffres (périmètre = nom de commune, jamais l'île)
    d = moteurs._barometre_data(db_session, insee="97499")
    assert d["insee"] == "97499" and d["commune"] == "Testville" and "Toute l'île" not in d["perimetre"]
