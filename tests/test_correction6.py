"""CORRECTION-6 — LOT 0 : filet des défauts propres à un outil (sous-lots traités dans cette session).

Base `labuse` en LECTURE SEULE (DDL idempotentes neutralisées, cf. scripts/api_lecture_seule.py).
Sous-lots couverts ici : 6.G (G2, G3, G5), 6.E (E3), 6.B (B1), 6.C (C1), 6.H (H1), 6.K (K1), 6.L (L2, L3), 6.A (A5).
Les autres lignes du mandat sont listées dans le compte rendu (non faites, à autoriser ou à décider).
"""
from __future__ import annotations

import re
import sys
from contextlib import contextmanager
from pathlib import Path

import pytest
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session

APP_URL = "postgresql+psycopg://openclaw@localhost:5432/labuse"


@contextmanager
def _ro():
    eng = create_engine(APP_URL, connect_args={"options": "-c default_transaction_read_only=on"})
    sys.path.insert(0, "scripts")
    from api_lecture_seule import _DDL_IDEMPOTENTE

    @event.listens_for(eng, "before_cursor_execute", retval=True)
    def _n(conn, cursor, statement, parameters, context, executemany):  # noqa: ARG001
        if _DDL_IDEMPOTENTE.match(statement or ""):
            return "SELECT 1", ({} if isinstance(parameters, dict) else ())
        return statement, parameters
    try:
        with Session(eng) as db:
            db.execute(text("SET statement_timeout = 0"))
            yield db
    finally:
        eng.dispose()


# ───────────── 6.G — Pièges et risques ─────────────
@pytest.mark.db
@pytest.mark.reel
def test_G2_prescription_37_information_neutre():
    """Décision C6-D3 (30/11/2026) : la mixité du Port n'est PAS une contrainte pour un promoteur privé →
    information neutre, avec l'article du règlement ; ni carte de contrainte, ni compteur."""
    from labuse.api.servitudes import servitudes_invisibles
    with _ro() as db:
        r = servitudes_invisibles("97407000AS0029", db=db)
    assert not any("logements libres" in (s.get("effet") or "") for s in r["servitudes"]), r["servitudes"]
    assert r["n_contraintes"] == len(r["servitudes"]) + (1 if r.get("procedure_plu") else 0)
    infos = r.get("informations") or []
    assert [i["texte"] for i in infos] == [
        "Mixité sociale : 100 % logements libres et intermédiaires (pas de logement social à prévoir)"], infos
    assert re.match(r"Article U[a-d] 3$", infos[0]["article"]) and infos[0]["page"], infos


@pytest.mark.db
@pytest.mark.reel
def test_G3_G5_procedure_plu_citation_propre_et_comptee():
    from labuse.api.servitudes import servitudes_invisibles
    with _ro() as db:
        r = servitudes_invisibles("97414000EL0444", db=db)
    p = r.get("procedure_plu")
    assert p, "Saint-Louis : procédure PLU attendue"
    assert "FIX-1" not in (p.get("source") or "") and "LOT" not in (p.get("source") or ""), p.get("source")
    assert r.get("n_contraintes") == len(r["servitudes"]) + 1


# ───────────── 6.E — Assemblage : parcelles non contiguës ─────────────
@pytest.mark.db
@pytest.mark.reel
def test_E3_assemblage_non_contigu_aucun_chiffre():
    from fastapi import HTTPException
    from labuse.api import moteurs
    with _ro() as db:
        with pytest.raises(HTTPException) as e:
            moteurs.assemblage(moteurs.AssemblageIn(idus=["97412000CK0451", "97420000BD0329"]), db=db)
    assert e.value.status_code == 422 and e.value.detail["code"] == "parcelles_non_reliees"
    assert set(e.value.detail["isolees"]) == {"97412000CK0451", "97420000BD0329"}


# ───────────── 6.B — Permis : une seule fenêtre 12 mois ─────────────
@pytest.mark.db
@pytest.mark.reel
@pytest.mark.parametrize("commune", ["La Plaine-des-Palmistes", "Saint-Benoît", "Le Tampon"])
def test_B1_fenetre_12_mois_outil_egal_fiche_commune(commune):
    from labuse import permis_classe
    from labuse.api import modules
    with _ro() as db:
        outil = modules.permis(db=db, commune=commune, months=12, nature=None, limit=1, offset=0,
                               count_only=True, etats=False, geo="tous")["total"]
        fiche = permis_classe.compter_fenetre(db, commune, 12)
    assert outil == fiche, (commune, outil, fiche)


def test_B1_structurel_fenetre_unique():
    src = Path("src/labuse/api/fiche_commune.py").read_text(encoding="utf-8")
    assert "interval '12 months'" not in src, "fiche commune : fenêtre 12 mois écrite à la main"


# ───────────── 6.C — Communes : SRU exemptée neutre ─────────────
@pytest.mark.db
@pytest.mark.reel
def test_C1_deficit_sru_exemptee_non_compte():
    from labuse.api import comparateur
    with _ro() as db:
        rows = comparateur.raw_rows(db)
    cil = next(r for r in rows.values() if r.get("insee") == "97424" or r.get("commune") == "Cilaos")
    assert cil.get("deficit_sru") is None, cil.get("deficit_sru")   # Cilaos, exemptée : non compté


# ───────────── 6.H — Étude de zone : permis annulés à part ─────────────
@pytest.mark.db
@pytest.mark.reel
def test_H1_zone_permis_36_mois_egal_ventilation():
    import json
    from labuse import zone
    with _ro() as db:
        g = db.execute(text("SELECT ST_AsGeoJSON(ST_Transform(ST_Buffer(ST_Centroid(geom_2975), 1000), 4326)) "
                            "FROM parcels WHERE idu='97414000EO0955'")).scalar()
        m = zone.marche_zone(db, json.loads(g))
        v = zone.permis_par_type_zone(db, json.loads(g))
    vent = sum(t["n"] for t in v["types"])
    assert m["permis_36m"] == vent, (m["permis_36m"], v)


# ───────────── 6.K — Remonter le temps : années de prise de vue ─────────────
def test_K1_millesimes_annees_pas_periodes():
    src = Path("frontend/src/components/map/basemaps.ts").read_text(encoding="utf-8")
    bloc = src[src.index("TEMPS_MILLESIMES"):][:1500]
    assert not re.search(r"label: '(19[7-9]|20)\d{2}\s*[-–]\s*\d{4}'", bloc), "libellés de période (2016-2020)"
    for an in ("2003", "2008", "2013", "2017", "2022"):
        assert f"'{an}'" in bloc


# ───────────── 6.L — Solaire ─────────────
@pytest.mark.db
@pytest.mark.reel
def test_L2_L3_solaire_hypothese_et_pente():
    from labuse.api import modules
    with _ro() as db:
        s = modules.prospection_solaire_parcelle("97413000DI0361", db=db)
    assert "15°" in (s.get("hypothese") or "") and "nord" in s["hypothese"]
    t = s.get("toiture") or {}
    if t.get("verdict") == "non_determine":
        assert t.get("pente_etiquette") == "Estimé", t


# ───────────── 6.A — PLU : libellé de la date du lot ─────────────
def test_A5_libelle_approbation():
    src = Path("frontend/src/components/outils/PluAnnuaire.tsx").read_text(encoding="utf-8")
    assert "dépôt GPU" not in src and "approbation de la dernière évolution" in src


# ───────────── 6.J J2 — code secteur « 99 » (décision C6-D2 du 30/11/2026) ─────────────
def test_J2_secteur_99_taux_general_dit_non_publie(db_session):
    """Option 1 : la parcelle en code 99 garde le TAUX GÉNÉRAL (aucun montant ne bouge) et le dit :
    « taux de secteur non publié — taux général à titre indicatif »."""
    from labuse.ingestion import taxe_amenagement_delta as ta
    from labuse.taxe_amenagement import taux_parcelle, taux_secteur

    def _sec(section, parcelle, taux):
        return {"departement": "974", "commune": "13", "prefixe": "000", "section": section,
                "parcelle": parcelle, "taux": taux, "date_effet": "2022-01-01", "date_fin": None,
                "def_prov": "DEFINITIF", "zone_application": "Communale", "libelle_commune": "SAINT-LEU"}
    res = ta.ingest_taxe_amenagement(
        db_session,
        records_communaux=[{"departement": "974", "commune": "13", "taux": 5.0, "date_effet": "2022-01-01",
                            "date_fin": None, "def_prov": "DEFINITIF", "zone_application": "Communale",
                            "libelle_commune": "SAINT-LEU"}],
        records_secteurs=[_sec("AV", "0226", 99.0), _sec("AB", "0001", 14.0)])
    assert res["secteurs"] == 1 and res["secteurs_non_publies"] == 1
    t = taux_parcelle(db_session, "97413000AV0226")
    assert t["part_communale_pct"] == 5.0 and t["secteur_majore"] is False      # montant inchangé
    assert t["secteur_non_publie"] is True
    assert "taux de secteur non publié — taux général à titre indicatif" in t["millesime"]
    assert taux_secteur(db_session, "97413000AV0226") is None                    # 99 jamais servi comme taux
    assert taux_parcelle(db_session, "97413000AB0001")["part_communale_pct"] == 14.0
