"""RETOUCHES-1129 (D n° 19, décision Vic du 30/11/2026) — « Permis (5 ans) » sans les permis annulés.

La colonne de l'outil Communes comptait toutes les autorisations Sitadel des 5 dernières années, y compris
les permis ANNULÉS (ETAT_DAU=4). Vic : on les retire, en passant par LA règle de l'outil Permis
(`permis_classe.annule_sql`, jumelle SQL de `ingestion.permits.est_annule`), sans nouvelle règle à côté.

Valeurs attendues = le tableau « Sans annulés » mesuré le 30/11/2026 (base locale) avant le changement.
Lecture seule sur la base `labuse`.
"""
from __future__ import annotations

import pytest

pytestmark = [pytest.mark.db, pytest.mark.reel]

#: tableau « Sans annulés » (RETOUCHES-1129-FAMILLE-D.md, mesure du 30/11/2026), MIS À JOUR après le chargement
#: autorisé de Sitadel 2026-11 (+305 permis, 30/11/2026 après-midi) : la colonne reste ÉGALE à la règle de
#: l'outil Permis sur les 24 communes (vérifié), seules les quantités ont suivi la donnée.
SANS_ANNULES = {"Bras-Panon": 248, "Cilaos": 148, "Entre-Deux": 235, "L'Étang-Salé": 440, "La Plaine-des-Palmistes": 320, "La Possession": 537, "Le Port": 407, "Le Tampon": 1234, "Les Avirons": 287, "Les Trois-Bassins": 246, "Petite-Île": 422, "Saint-André": 797, "Saint-Benoît": 857, "Saint-Denis": 1216, "Saint-Joseph": 972, "Saint-Leu": 674, "Saint-Louis": 1116, "Saint-Paul": 1926, "Saint-Philippe": 154, "Saint-Pierre": 1754, "Sainte-Marie": 604, "Sainte-Rose": 169, "Sainte-Suzanne": 445, "Salazie": 170}


@pytest.fixture()
def db():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    eng = create_engine("postgresql+psycopg://openclaw@localhost:5432/labuse",
                        connect_args={"options": "-c default_transaction_read_only=on"})
    with Session(eng) as s:
        yield s


def _colonne(db) -> dict[str, int]:
    from labuse.registre.moteurs.commune import indicateurs_communes
    return {r["commune"]: r["permis"] for r in indicateurs_communes(db, None)}


def test_les_24_valeurs_servies_sont_le_tableau_sans_annules(db):
    assert _colonne(db) == SANS_ANNULES


def test_meme_compte_que_la_regle_de_l_outil_permis(db):
    """Saint-Denis 1 191 et Saint-Pierre 1 715 : la colonne = le compte des autorisations des 5 dernières
    années que la règle d'annulation de l'outil Permis (`annule_sql`) ne reconnaît PAS comme annulées."""
    from sqlalchemy import text
    from labuse import permis_classe
    col = _colonne(db)
    for commune, attendu in (("Saint-Denis", SANS_ANNULES["Saint-Denis"]), ("Saint-Pierre", SANS_ANNULES["Saint-Pierre"])):
        n = db.execute(text(
            f"""SELECT count(*) FROM sitadel_permits
                WHERE commune = :c AND date >= (CURRENT_DATE - INTERVAL '5 years')
                  AND NOT COALESCE(({permis_classe.annule_sql()}), false)"""), {"c": commune}).scalar()
        assert col[commune] == n == attendu, (commune, col[commune], n)


def test_pas_de_nouvelle_regle_d_annulation():
    """Le moteur passe par `permis_classe.annule_sql` : aucun littéral d'état « '4' » écrit à côté."""
    import inspect
    from labuse.registre.moteurs import commune
    src = inspect.getsource(commune)
    assert "annule_sql" in src
    assert "'4'" not in src and '"4"' not in src
