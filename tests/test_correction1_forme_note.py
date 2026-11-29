"""CORRECTION-1 — deux derniers points (commanditaire, 29/11/2026) :

1. Successions : quand la forme juridique servie (fichier 2026) est le générique « STE », la DERNIÈRE
   forme précise connue de la même société dans les millésimes archivés fait foi (GFA GRAND MOKA :
   GFA 2019-2025, « STE » 2026). « STE » n'entre PAS au filtre ; une forme précise servie (SARL → SAS)
   n'est jamais remplacée.
2. Note du runbook (BASCULE-PROD § Classement servi) « propriétaires 2026 ; classement sur la photo
   2025 » : servie par UN point (`proprietaire_servi.note_millesimes_classement`) à la fiche, au Scan
   patrimoine et à la liste classée ; elle disparaît quand le run servi est recalculé après le chargement.

Base de TEST (`labuse_test`), transaction annulée à la fin de chaque test.
"""
from __future__ import annotations

import pytest
from sqlalchemy import text

from tests.test_correction1_titulaire import _ddl, _parcel, _titulaire

pytestmark = pytest.mark.db

TEXTE = "Propriétaires à jour (2026) ; classement encore sur la photo 2025, recalcul à venir."


def _archive(db, idu, siren, forme, millesime, denom="X"):
    db.execute(text("INSERT INTO pm_proprietaires_millesimes (millesime, idu, siren, denomination, forme_juridique)"
                    " VALUES (:m, :i, :s, :d, :f)"), {"m": millesime, "i": idu, "s": siren, "d": denom, "f": forme})


def _succession(db, idu, siren, age=80):
    db.execute(text("INSERT INTO parcel_veille_succession (parcelle_id, siren, dirigeant_age, sci_dormante) "
                    "VALUES (:i, :s, :a, false)"), {"i": idu, "s": siren, "a": age})


def test_successions_forme_generique_ste_reprend_la_derniere_forme_precise(db_session):
    from labuse.api.modules import _calcul_successions
    s = db_session
    _ddl(s)
    cas = {
        # idu : (siren, forme 2026, historique archivé, attendu dans Successions)
        "97499000TT0020": ("338509557", "STE", [(2024, "GFA"), (2025, "GFA")], True),   # GRAND MOKA
        "97499000TT0021": ("377618483", "STE", [(2021, "SCI"), (2022, "STE")], True),   # dernière PRÉCISE = SCI
        "97499000TT0022": ("538897976", "STE", [(2025, "STE")], False),                 # jamais précise
        "97499000TT0023": ("480791979", "SAS", [(2025, "SARL")], False),                # SARL → SAS : fait source
        "97499000TT0024": ("491134409", "SCI", [], True),                               # témoin inchangé
    }
    for idu, (siren, forme, hist, _) in cas.items():
        _parcel(s, idu)
        _titulaire(s, idu, siren, "P", "Propriétaire", f"SOC {siren}", forme=forme)
        for m, f in hist:
            _archive(s, idu, siren, f, m)
        _succession(s, idu, siren)
    out = _calcul_successions(s, "Titulville", 0, 500, 0)
    idus = {it["idu"] for it in out["items"]}
    for idu, (*_, attendu) in cas.items():
        assert (idu in idus) is attendu, (idu, cas[idu])


def test_forme_precise_ne_change_rien_sans_forme_generique(db_session):
    from labuse.proprietaire_servi import sql_forme_precise, sql_join_forme_precise
    s = db_session
    _ddl(s)
    _parcel(s, "97499000TT0025")
    _titulaire(s, "97499000TT0025", "999999999", "P", "Propriétaire", "SOC", forme="SARL")
    _archive(s, "97499000TT0025", "999999999", "SCI", 2025)
    f = s.execute(text(f"SELECT {sql_forme_precise(s)} FROM parcelle_personne_morale pm "
                       f"{sql_join_forme_precise(s)} WHERE pm.idu = '97499000TT0025'")).scalar()
    assert f == "SARL"


def _note_setup(s, monkeypatch, run_apres_chargement: bool):
    _ddl(s)
    _parcel(s, "97499000TT0030")
    _titulaire(s, "97499000TT0030", "310837133", "P", "Propriétaire", "BATIPRO", forme="SAS")
    _archive(s, "97499000TT0030", "310837133", "SAS", 2025, "BATIPRO")
    quand = "now() + interval '1 day'" if run_apres_chargement else "now() - interval '40 days'"
    s.execute(text("INSERT INTO p_score_v2_runs (run_id, model_version, model_sha256, computed_at) "
                   f"VALUES ('q_test_note', 'q_test', 'x', {quand})"))
    # La table de test peut porter d'autres lignes : on borne le millésime et la date servis.
    s.execute(text("DELETE FROM parcelle_personne_morale WHERE idu <> '97499000TT0030'"))
    s.execute(text("DELETE FROM pm_proprietaires_millesimes WHERE idu <> '97499000TT0030'"))
    monkeypatch.setenv("LABUSE_SERVED_RUN", "q_test_note")


def test_note_classement_meme_texte_fiche_scan_liste(db_session, monkeypatch):
    from labuse.api.app import _pm_block, proprietaires_note_classement
    from labuse.api.modules import _note_millesimes_classement
    from labuse.proprietaire_servi import note_millesimes_classement
    s = db_session
    _note_setup(s, monkeypatch, run_apres_chargement=False)
    note = note_millesimes_classement(s)
    assert note == {"texte": TEXTE, "proprietaires_millesime": 2026, "classement_millesime": 2025,
                    "run": "q_test_note"}
    assert _pm_block(s, "97499000TT0030")["note_classement"] == note          # fiche
    assert _note_millesimes_classement(s) == note                             # Scan patrimoine
    assert proprietaires_note_classement(db=s) == {"note": note}              # liste classée


def test_note_classement_disparait_apres_recalcul(db_session, monkeypatch):
    from labuse.api.app import _pm_block
    from labuse.proprietaire_servi import note_millesimes_classement
    s = db_session
    _note_setup(s, monkeypatch, run_apres_chargement=True)
    assert note_millesimes_classement(s) is None
    assert _pm_block(s, "97499000TT0030")["note_classement"] is None


def test_note_classement_portee_par_la_route_patrimoine():
    """Le Scan patrimoine (onglet Possession) sert la note dans sa réponse (lecture du code servi)."""
    import inspect
    from labuse.api import modules
    src = inspect.getsource(modules.patrimoine)
    assert '"note_classement": _note_millesimes_classement(db)' in src
