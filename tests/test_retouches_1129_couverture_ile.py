"""RETOUCHES-1129 (C, n° 48, accord Vic) — Pièges et risques : « Couverture inconnue » FAUSSE.

Cause : une famille muette n'est « sans intersection » que si sa couche est enregistrée POUR LA COMMUNE de
la parcelle (`spatial_layers.commune`). Or cinq couches sont chargées d'un seul tenant pour TOUTE L'ÎLE,
sans commune (convention documentée : commune=NULL = île entière) : 50 pas géométriques, ZNIEFF,
ravines/domaine public fluvial, zones humides, mesures compensatoires. Elles tombaient donc en
« Couverture inconnue » sur 100 % des parcelles, alors qu'elles ont bien été contrôlées.
Correction : ces cinq couches, NOMMÉES (chacune chargée île entière par son module d'ingestion), couvrent
les 24 communes dès qu'elles sont présentes en base. Les autres règles ne bougent pas : le bruit
aéroportuaire (lignes sans commune = PEB de Roland Garros déposé au PLU de Sainte-Marie, pas une couche
île) et la préemption (4 communes) restent « Couverture inconnue » là où rien ne prouve la couverture.
Aucun chiffre servi ne change : seules des familles passent de « Couverture inconnue » à « sans
intersection détectée ». Lecture seule sur la base `labuse`.
"""
from __future__ import annotations

import pytest

pytestmark = [pytest.mark.db, pytest.mark.reel]

# COUVERTURE-24 lot 1 — la liste « île entière » écrite à la main est remplacée par le REGISTRE de
# couverture (labuse.couverture). Deux attendus changent, par décision : la ZONE HUMIDE sort de la liste
# (inventaires DEAL par secteurs : jamais « aucune intersection » par absence) ; le PEB est un zonage
# publié pour toute l'île (Roland-Garros + Pierrefonds, tous deux en base) : « aucune intersection » à
# Saint-Paul est un fait, plus une « couverture inconnue ».
ILE = {"50 pas géométriques (bande littorale)", "ZNIEFF — zone naturelle d'intérêt écologique",
       "Ravines et reculs (domaine public fluvial)", "Mesure compensatoire biodiversité (ERC)"}


@pytest.fixture()
def db():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    eng = create_engine("postgresql+psycopg://openclaw@localhost:5432/labuse",
                        connect_args={"options": "-c default_transaction_read_only=on"})
    with Session(eng) as s:
        yield s


def test_couches_ile_entiere_controlees_partout(db):
    """Le cas de la capture (Saint-Paul, CP0755) : les 5 couches île sont « sans intersection »."""
    from labuse.api import servitudes as sv
    out = sv.servitudes_invisibles("97415000CP0755", db=db)
    assert not (ILE & set(out["couverture_inconnue"])), out["couverture_inconnue"]
    assert ILE <= set(out["verifie"])


@pytest.mark.parametrize("commune", ["Saint-Paul", "Cilaos", "Saint-Philippe", "Le Port"])
def test_couverture_ile_vaut_pour_toutes_les_communes(db, commune):
    from labuse.api import servitudes as sv
    assert ILE <= sv.couverture_familles(db, commune)


def test_zone_humide_et_peb(db):
    """COUVERTURE-24 — zone humide jamais « vérifiée » par absence ; PEB couvert partout (les deux PEB
    de l'île sont en base)."""
    from labuse.api import servitudes as sv
    couv = sv.couverture_familles(db, "Saint-Paul")
    assert "Zone humide" not in couv
    assert "Bruit aéroportuaire" in couv
    assert "Bruit aéroportuaire" in sv.couverture_familles(db, "Saint-Pierre")


def test_couche_ile_absente_reste_inconnue(db, monkeypatch):
    """Une famille île déclarée mais ABSENTE de la base ne prouve rien : elle reste inconnue."""
    from labuse import couverture as cv
    from labuse.api import servitudes as sv
    cv.vider_cache()
    fam = cv.FAMILLES["znieff"]
    monkeypatch.setitem(cv.FAMILLES, "znieff", cv.Famille(**{**fam.__dict__, "sql": "s.kind = 'kind_jamais_charge'"}))
    try:
        couv = sv.couverture_familles(db, "Saint-Paul")
        assert "ZNIEFF — zone naturelle d'intérêt écologique" not in couv
    finally:
        cv.vider_cache()
