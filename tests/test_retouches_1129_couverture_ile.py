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

ILE = {"50 pas géométriques (bande littorale)", "ZNIEFF — zone naturelle d'intérêt écologique",
       "Ravines et reculs (domaine public fluvial)", "Zone humide", "Mesure compensatoire biodiversité (ERC)"}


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


def test_peb_couvert_partout_quand_les_deux_aerodromes_sont_servis(db):
    """FICHE-20-FIX-1 B9 (décision 02/12) — les DEUX PEB de l'île (Roland-Garros, Pierrefonds) sont servis :
    hors de leurs zones, « hors zone » est un fait. Le tiroir Risques dit donc « aucune intersection »
    comme le tiroir Urbanisme (« hors zone »), plus « couverture inconnue » d'un côté et « hors zone » de l'autre."""
    from labuse.api import servitudes as sv
    assert "Bruit aéroportuaire" in sv.couverture_familles(db, "Saint-Paul")
    assert "Bruit aéroportuaire" in sv.couverture_familles(db, "Saint-Pierre")


def test_couche_ile_absente_reste_inconnue(db, monkeypatch):
    """Une couche île déclarée mais ABSENTE de la base ne prouve rien : elle reste inconnue."""
    from labuse.api import servitudes as sv
    monkeypatch.setattr(sv, "COUCHES_ILE_ENTIERE", frozenset({"kind_jamais_charge"}))
    couv = sv.couverture_familles(db, "Saint-Paul")
    assert not (ILE & couv)
