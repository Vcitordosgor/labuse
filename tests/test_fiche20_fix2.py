"""FICHE-20-FIX-2 — filets."""


# 1 — Taux légaux : valeur exacte, sans zéros inutiles.
def test_1_taux_exacts_sans_zeros():
    from labuse.fiscalite_libelle import _pct, lignes_taxe_fonciere
    assert _pct(41.77) == "41,77 %"
    assert _pct(16.0) == "16 %"
    assert _pct(40.70) == "40,7 %"
    assert _pct(36.735) == "36,735 %"
    l = lignes_taxe_fonciere({"tfpb_commune_pct": 41.77, "teom_pct": 16.0})[0]["ligne"]
    assert "41,77 %" in l and "TEOM 16 %" in l


# 2 — Gabarit : une seule lecture de l'emprise. Le bâti déduit est MESURÉ (bâti ∩ zone), jamais mis à
# l'échelle de la contenance (AV0342 : 175,9 m² déduits > 172 m² d'emprise totale = impossible).
def test_2_gabarit_bati_deduit_mesure():
    from shapely.geometry import box, mapping

    from labuse.gabarit._geom import to_wgs
    from labuse.gabarit.builder import deduire_bati_de_zone
    x0, y0 = 330000, 7660000
    contour = box(x0, y0, x0 + 30, y0 + 20)            # 600 m² sur plan
    zone = box(x0 + 3, y0 + 3, x0 + 27, y0 + 17)       # 336 m² après reculs
    bati = box(x0 + 2, y0 + 2, x0 + 14, y0 + 12)       # 120 m² dont 99 dans la zone

    class R:
        status = "ok"
        zoneImplantationM2 = round(336 * 1.05, 1)     # aire « avant » à l'échelle contenance (×1,05)
        zoneImplantationGeoJSON = mapping(to_wgs(zone))
        contourGeoJSON = mapping(to_wgs(contour))
        raccordement = None
        batiExistantGeoJSON = {"type": "FeatureCollection",
                               "features": [{"type": "Feature", "properties": {}, "geometry": mapping(to_wgs(bati))}]}
        batiDeduitM2 = None
    r = R()
    deduire_bati_de_zone(r)
    assert abs(r.batiDeduitM2 - 99.0) < 0.6          # mesuré, plus 99 × 1,05
    assert abs(r.batiEmpriseM2 - 120.0) < 0.6        # même lecture que la fiche (BD TOPO découpée)
    assert r.batiDeduitM2 <= r.batiEmpriseM2


# 3 — Dossier, zone AU fermée (BM0010) : la tuile SDP dit la VRAIE cause, la même qu'à l'écran.
def test_3_cause_sdp_zone_au():
    from labuse.faits_parcelle import motif_tuile_sdp
    f = {"potentiel_a_batir": {"fermeture_au": True, "zone_lib": "1AUmut", "sdp_restante_m2": None},
         "le_bien": {"emprise_batie_m2": 11525}}
    assert motif_tuile_sdp(f) == "non calculé — zone à urbaniser fermée (1AUmut)"
    assert motif_tuile_sdp({"potentiel_a_batir": {"fermeture_au": False}}) is None


# 4 — Dirigeant (décision Vic 02/12, annule le masquage) : nom, âge ET fonction servis — l'âge borné
# [18;110] comme après FIX-1, la fonction lue au registre RNE.
def test_4_dirigeant_nom_age_et_fonction():
    import os

    from labuse.api.app import _pm_dirigeant
    from labuse.db import make_engine
    from sqlalchemy.orm import Session
    with Session(make_engine("postgresql+psycopg://openclaw@localhost:5432/labuse")) as db:
        d = _pm_dirigeant(db, "310836309")
    assert d and d["nom"] and "age" in d and (d["age"] is None or 18 <= d["age"] <= 110)
    assert d["fonction"] == "Directeur général"   # code RNE 53, libellé de la source


def test_4_libelles_roles_rne():
    from labuse.roles_rne import fonction_rne
    assert fonction_rne("30") == "Gérant"
    assert fonction_rne("65") == "Administrateur"
    assert fonction_rne("29") == "fonction non précisée au RNE"
