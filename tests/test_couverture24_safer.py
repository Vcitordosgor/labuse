"""COUVERTURE-24 lot 3 — préemption SAFER : les libellés servis sont verrouillés (décision Vic, 01/12/2026).

Décret n° 2017-1127 du 30 juin 2017 (JO du 2 juillet 2017, texte 21), art. 1. Libellé « Préemption SAFER
possible — terrain en zone agricole ou naturelle du PLU », base légale (décret + article L. 143-1) et
réserve « sous réserve des exemptions du code rural (notamment bois et forêts) et après les droits de
préemption de la commune ». Jamais « préempté » ni « soumis à préemption ». Saint-Philippe (sans PLU) :
« non vérifié pour cette commune ».
"""
from __future__ import annotations

import os
import re
from pathlib import Path

import pytest

from labuse import preemption_safer as S

RACINE = Path(__file__).resolve().parents[1]
PHRASE = "non vérifié pour cette commune — à confirmer en mairie"


def test_libelles_exacts():
    assert S.LIBELLE == "Préemption SAFER possible — terrain en zone agricole ou naturelle du PLU"
    assert S.RESERVE == ("sous réserve des exemptions du code rural (notamment bois et forêts) et après les "
                         "droits de préemption de la commune")
    for morceau in ("n° 2017-1127", "30 juin 2017", "L. 143-1"):
        assert morceau in S.BASE_LEGALE, morceau


def test_aucune_affirmation_sans_reserve():
    for t in (S.LIBELLE, S.BASE_LEGALE, S.RESERVE, S.LIBELLE_COURT):
        for mot in S.INTERDITS:
            assert mot not in t.lower(), (mot, t)
    # aucun texte servi (back, front, script) ne dit « préempté » / « soumis à préemption » d'une SAFER
    fichiers = list((RACINE / "src/labuse").rglob("*.py")) + list((RACINE / "frontend/src").rglob("*.tsx")) \
        + list((RACINE / "frontend/src").rglob("*.ts")) + [RACINE / "scripts/couverture24_ecritures.py"]
    fautes = []
    for f in fichiers:
        if f.name == "preemption_safer.py":
            continue
        for i, ligne in enumerate(f.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
            if "safer" in ligne.lower() and re.search(r"préempté|soumise? à (?:la )?préemption", ligne, re.I):
                fautes.append(f"{f.relative_to(RACINE)}:{i}")
    assert not fautes, fautes


def test_le_script_ecrit_les_libelles_du_module():
    src = (RACINE / "scripts/couverture24_ecritures.py").read_text(encoding="utf-8")
    bloc = src[src.index('elif nom == "safer"'):src.index('elif nom == "dpu_port"')]
    # SOURCES-FIX-4 (F-03) — l'écriture vit dans le module (seul écrivain, sa ligne catalogue) ;
    # le script l'appelle et n'écrit aucun libellé en dur.
    assert "S.materialiser(" in bloc
    assert "Préemption SAFER" not in bloc, "libellé écrit en dur dans le script"
    import inspect

    from labuse import preemption_safer as S
    corps = inspect.getsource(S.materialiser)
    assert '"lib": LIBELLE' in corps and '"b": BASE_LEGALE' in corps and '"r": RESERVE' in corps


# ── base réelle (lecture seule) ─────────────────────────────────────────────────────────────────

@pytest.fixture(scope="module")
def eng():
    from sqlalchemy import create_engine, event
    url = os.environ.get("LABUSE_APP_DATABASE_URL")
    if not url:
        pytest.skip("LABUSE_APP_DATABASE_URL absent — base applicative réelle inconnue")
    e = create_engine(url)

    @event.listens_for(e, "connect")
    def _ro(dbapi_conn, rec):
        c = dbapi_conn.cursor()
        c.execute("SET default_transaction_read_only = on")
        c.close()
        dbapi_conn.commit()
    return e


def _dispositifs(eng, idu):
    from sqlalchemy.orm import Session
    from labuse.api.app import parcel_fiche
    with Session(eng) as s:
        return parcel_fiche(idu, db=s, request=None)["dispositifs"] or {}


@pytest.mark.local
@pytest.mark.reel
def test_fiche_zone_agricole(eng):
    from sqlalchemy import text
    with eng.connect() as c:
        idu = c.execute(text(
            "SELECT p.idu FROM spatial_layers s JOIN parcels p ON ST_Within(p.geom_2975, s.geom_2975) "
            "WHERE s.kind = 'safer_preemption' AND s.subtype = 'A' AND s.commune = 'Saint-Paul' LIMIT 1")).scalar()
    if not idu:
        pytest.skip("couche safer_preemption non chargée dans cette base")
    lignes = [x for x in (_dispositifs(eng, idu).get("preemption_autres") or []) if x["type"] == "safer_preemption"]
    assert len(lignes) == 1, lignes
    x = lignes[0]
    assert x["libelle"] == S.LIBELLE and x["detail"] == S.BASE_LEGALE and x["reserve"] == S.RESERVE
    assert x["etat"] == "servi"


@pytest.mark.local
@pytest.mark.reel
def test_parcelle_a_cheval_a_et_n_une_seule_ligne_additionnee(eng):
    """Sainte-Marie AT2092 : zone A (79 %) + zone N (21 %) → UNE ligne SAFER ≈ 100 % (pas 79,3 %)."""
    from sqlalchemy import text
    with eng.connect() as c:
        if not c.execute(text("SELECT 1 FROM spatial_layers WHERE kind = 'safer_preemption' LIMIT 1")).first():
            pytest.skip("couche safer_preemption non chargée dans cette base")
    lignes = [x for x in (_dispositifs(eng, "97418000AT2092").get("preemption_autres") or [])
              if x["type"] == "safer_preemption"]
    assert len(lignes) == 1, lignes
    assert lignes[0]["part_pct"] >= 99, lignes


@pytest.mark.local
@pytest.mark.reel
def test_saint_philippe_non_verifie(eng):
    lignes = [x for x in (_dispositifs(eng, "97417000BC0831").get("preemption_autres") or [])
              if x["type"] == "safer_preemption"]
    assert len(lignes) == 1, lignes
    assert lignes[0]["etat"] == "non_verifie" and PHRASE in lignes[0]["detail"]
    assert lignes[0]["part_pct"] is None


@pytest.mark.local
@pytest.mark.reel
def test_copilote_fiche_recoit_non_verifie_et_preemptions(eng):
    """Rejoué à l'écran le 01/12/2026 : le Copilote de la fiche disait « aucune donnée » sur les ER/EBC/DPU
    de Saint-André. Il reçoit maintenant les mêmes faits que la fiche."""
    from sqlalchemy.orm import Session
    from labuse.api.fiche_ask import _ask_context
    with Session(eng) as s:
        f1, _ = _ask_context(s, "97409000BI0229")
        f2, _ = _ask_context(s, "97418000AT2092")
    nv = f1["donnees_non_verifiees_dans_la_commune"].value or {}
    cle = next(k for k in nv if k.startswith("Emplacements réservés"))
    assert PHRASE in nv[cle], nv
    pre = " ".join(f2["droits_de_preemption"].value or [])
    assert S.LIBELLE in pre and S.RESERVE in pre and "DPU : non déterminé" in pre, pre
