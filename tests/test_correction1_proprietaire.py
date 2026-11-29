"""CORRECTION-1 — LOT 0 : le FILET. Le titulaire affiché doit être le PROPRIÉTAIRE.

Témoins relevés dans les fichiers DGFiP officiels « parcelles des personnes morales » 2025 ET 2026
(identiques pour ces parcelles, `~/Desktop/audit-outils/CORRECTION-1.md`). Écrits AVANT correction :

  · 1 à 13 (`reel`) lisent la base SERVIE `labuse` en LECTURE SEULE (connexion
    `default_transaction_read_only=on`). Ils restent ROUGES tant que la bascule (droits complets +
    millésime 2026, LOT 4) n'est pas jouée — c'est attendu.
  · 14 (unitaire, `labuse_test`) passe au vert dès le LOT 1 (point unique `proprietaire_servi`).

Famille « propriété » = P, X, U, N, B (bailleur à construction = propriétaire du sol), V.
Hors propriété : G/Q/Z (gestion, mandat), S (syndic), E (emphytéote), R (preneur), A, O, H, C…
"""
from __future__ import annotations

import json
from contextlib import contextmanager

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

APP_URL = "postgresql+psycopg://openclaw@localhost:5432/labuse"


@contextmanager
def _ro():
    """Session sur la base SERVIE, en LECTURE SEULE (toute écriture lèverait une erreur)."""
    eng = create_engine(APP_URL, connect_args={"options": "-c default_transaction_read_only=on"})
    try:
        with Session(eng) as db:
            yield db
    finally:
        eng.dispose()


def _pm(db, idu):
    from labuse.api.app import _pm_block
    return _pm_block(db, idu) or {}


reel = [pytest.mark.db, pytest.mark.reel]


# ───────────── 1 à 5 — fiche (bloc propriétaire, point unique fiche/export/Copilote) ─────────────
@pytest.mark.parametrize("idu, siren, nom, titulaire_non_proprio", [
    ("97415000HM0085", "310837133", "BATIPRO", "810061713"),            # 1 — SELARL FRANKLIN BACH = G
    ("97411000BX0085", "219740115", "COMMUNE DE SAINT DENIS", "U20545509"),  # 2 — CINOR = G
    ("97411000CH0073", "U23685077", "ETAT MIN DE L'ECONOMIE ET DES FINANCES", "U23685086"),  # 3
    ("97412000BK0403", "820529394", "GRAND SUD SAUVAGE DEVELOPPEMENT", "452038805"),  # 4 — CBO = G
    ("97410000BD0026", "310864269", "TEREOS OCEAN INDIEN", "310836309"),  # 5 — SAFER = E
])
@pytest.mark.db
@pytest.mark.reel
def test_fiche_proprietaire_est_le_proprietaire(idu, siren, nom, titulaire_non_proprio):
    with _ro() as db:
        pm = _pm(db, idu)
    assert pm.get("siren") == siren and pm.get("denomination") == nom, (
        f"{idu} : propriétaire attendu {nom} ({siren}, droit P), servi "
        f"{pm.get('denomination')!r} ({pm.get('siren')}, droit {pm.get('droit_code')})")
    assert pm.get("est_proprietaire") is True
    autres = {t.get("siren"): t for t in (pm.get("autres_titulaires") or [])}
    assert titulaire_non_proprio in autres, "l'autre titulaire (gérant/emphytéote) doit être nommé à part"


# ───────────── 6 — titulaire non propriétaire, aucun propriétaire PM au fichier ─────────────
@pytest.mark.db
@pytest.mark.reel
def test_emphyteote_seul_statut_titulaire_non_proprietaire():
    from labuse.proprietaire_servi import proprietaire_parcelle
    with _ro() as db:
        r = proprietaire_parcelle(db, "97419000AH0185")
        pm = _pm(db, "97419000AH0185")
    assert r["statut"] == "titulaire_non_proprietaire"
    assert r["proprietaire_pm"] is None
    assert any(t["siren"] == "490177250" and t["droit_code"] == "E" for t in r["autres_titulaires"])
    assert pm.get("est_proprietaire") is False, "la fiche ne doit plus dire « propriétaire » d'un emphytéote"


# ───────────── 7 à 9 — Blocs fonciers ─────────────
def _blocs(db, siren):
    from labuse.api.modules import blocs_liste
    return blocs_liste(commune=None, siren=siren, surface_min=0, sdp_min=0, n_min=2,
                       inclure_publics=True, limit=500, offset=0, db=db)


def _membres(db, bloc_id):
    from labuse.api.modules import bloc_detail
    return {m["idu"] for m in bloc_detail(bloc_id, db=db)["membres"]}


@pytest.mark.db
@pytest.mark.reel
def test_blocs_aucun_bloc_au_nom_d_un_gerant():
    with _ro() as db:
        assert _blocs(db, "810061713")["total"] == 0, "SELARL FRANKLIN BACH n'est que gérant (G)"


@pytest.mark.db
@pytest.mark.reel
def test_blocs_bk0403_sous_le_proprietaire_et_pas_sous_cbo():
    with _ro() as db:
        cbo = _blocs(db, "452038805")
        sous_cbo = any("97412000BK0403" in _membres(db, it["bloc_id"]) for it in cbo["items"])
        gssd = _blocs(db, "820529394")
        sous_gssd = any("97412000BK0403" in _membres(db, it["bloc_id"]) for it in gssd["items"])
    assert not sous_cbo, "BK0403 : CBO TERRITORIA n'est que gérant"
    assert sous_gssd, "BK0403 doit être dans un bloc de GRAND SUD SAUVAGE DÉVELOPPEMENT (P)"


@pytest.mark.db
@pytest.mark.reel
def test_blocs_aucun_bloc_fonde_sur_un_emphyteote():
    """Témoin 9, reformulé après bascule (29/11/2026) : la SAFER (310836309) est emphytéote de BD0026 mais
    PROPRIÉTAIRE (P) ou bailleur à construction (B) d'autres parcelles — ses blocs sur ces parcelles sont
    légitimes. L'invariant est : aucun bloc ne contient une parcelle où sa société n'est pas propriétaire."""
    with _ro() as db:
        safer = _blocs(db, "310836309")
        assert not any("97410000BD0026" in _membres(db, it["bloc_id"]) for it in safer["items"]), \
            "BD0026 : la SAFER n'y est qu'emphytéote"
        n = db.execute(text(
            "SELECT count(*) FROM parcel_bloc_membres m JOIN parcel_blocs b ON b.id = m.bloc_id "
            "JOIN parcelle_pm_droit d ON d.idu = m.idu AND d.siren = b.siren "
            " AND d.millesime = (SELECT max(millesime) FROM parcelle_pm_droit) "
            "WHERE NOT EXISTS (SELECT 1 FROM parcelle_pm_droit d2 WHERE d2.idu = m.idu AND d2.siren = b.siren "
            " AND d2.millesime = d.millesime AND d2.droit_code IN ('P','X','U','N','B','V'))")).scalar()
    assert n == 0, f"{n} membre(s) de bloc dont la société n'est pas propriétaire"


# ───────────── 10 — Successions ─────────────
@pytest.mark.db
@pytest.mark.reel
def test_successions_ne_listent_que_des_proprietaires():
    from labuse.api.modules import _calcul_successions
    idus = set()
    with _ro() as db:
        off = 0
        while True:
            out = _calcul_successions(db, None, 0, 500, off)
            idus |= {it["idu"] for it in out["items"]}
            off += 500
            if off >= out["total"]:
                break
    interdits = {"97422000BV1174": "S", "97415000AZ0083": "G", "97416000IB0065": "R",
                 "97406000AE0045": "E"}
    presents = {i: d for i, d in interdits.items() if i in idus}
    assert not presents, f"titulaires non propriétaires listés : {presents}"


# ───────────── 11 — Courrier ─────────────
@pytest.mark.db
@pytest.mark.reel
def test_courrier_adresse_au_proprietaire():
    from labuse import courrier_adressage as ca
    with _ro() as db:
        r = ca.resoudre_destinataire(db, "97415000HM0085")
    dest = r.get("destinataire") or ""
    assert "FRANKLIN BACH" not in dest, f"pli adressé au gérant : {dest!r}"
    assert "BATIPRO" in dest or (r.get("bloque") and r.get("motif")), (
        f"destinataire attendu BATIPRO (ou blocage motivé), obtenu {dest!r}")


# ───────────── 12 — millésime 2026 (cessions SIDR) ─────────────
@pytest.mark.db
@pytest.mark.reel
def test_millesime_2026_cessions_sidr():
    with _ro() as db:
        rows = dict(db.execute(text(
            "SELECT idu, siren FROM parcelle_personne_morale WHERE idu IN "
            "('97411000DP0355','97411000DP0361')")).all())
        mill = db.execute(text("SELECT max(millesime) FROM parcelle_personne_morale")).scalar()
    assert str(mill) == "2026", f"millésime servi attendu 2026, obtenu {mill}"
    assert all(s != "310863592" for s in rows.values()), f"parcelles cédées en 2026 encore SIDR : {rows}"


# ───────────── 13 — Étude de zone / Communes : millésimes et faux changements ─────────────
@pytest.mark.db
@pytest.mark.reel
def test_etude_zone_dernier_couple_2025_2026():
    from labuse.zone import acquisitions_pm_zone
    with _ro() as db:
        gj = db.execute(text(
            "SELECT ST_AsGeoJSON(ST_Transform(ST_Buffer(ST_Transform(p.centroid, 2975), 1000), 4326)) "
            "FROM parcels p WHERE p.idu = '97411000BH0104'")).scalar()
        out = acquisitions_pm_zone(db, json.loads(gj))
    assert (out.get("millesime_precedent"), out.get("millesime_courant")) == (2025, 2026), (
        f"couple servi {out.get('millesime_precedent')} → {out.get('millesime_courant')}")


@pytest.mark.db
@pytest.mark.reel
def test_communes_pas_de_faux_changement_pseudo_siren():
    """Conservatoire du littoral : U18885574 (2024) → 180005019 (2025), même entité (dénomination à
    l'apostrophe près). Ce n'est pas une acquisition (8 parcelles à Saint-Denis, dont BL0193)."""
    from labuse.proprietaire_historique import acquisitions_recentes
    with _ro() as db:
        out = acquisitions_recentes(db, "97411", depuis_millesime=2022, limit=5000)
    faux = [a for a in out["acquisitions"] if a["idu"] == "97411000BL0193" and a["a_millesime"] == 2025]
    assert not faux, f"faux changement U→SIREN servi : {faux}"


# ───────────── 14 — unitaire : la règle (labuse_test) ─────────────
def _ddl(db):
    db.execute(text(
        "CREATE TABLE IF NOT EXISTS parcelle_pm_droit ("
        " id bigserial PRIMARY KEY, idu varchar(14) NOT NULL, siren varchar(20),"
        " denomination varchar(200), forme_juridique varchar(20), groupe smallint,"
        " groupe_label varchar(80), droit_code varchar(4), droit_label varchar(80),"
        " ordre_titulaire smallint, millesime varchar(8), source varchar(120), url_source text,"
        " date_import timestamptz NOT NULL DEFAULT now())"))


def _d(db, idu, siren, code, ordre, denom):
    db.execute(text(
        "INSERT INTO parcelle_pm_droit (idu, siren, denomination, groupe, droit_code, droit_label, "
        " ordre_titulaire, millesime) VALUES (:i,:s,:n,0,:c,:c,:o,'2026')"),
        {"i": idu, "s": siren, "n": denom, "c": code, "o": ordre})


@pytest.mark.db
def test_regle_proprietaire_parcelle(db_session):
    from labuse.ingestion.pm_droits import FAMILLE_PROPRIETE, famille_droit
    from labuse.proprietaire_servi import proprietaire_parcelle
    s = db_session
    _ddl(s)
    _d(s, "97499000CO0001", "111111111", "G", 2, "GERANT")      # gérant listé…
    _d(s, "97499000CO0001", "222222222", "P", 1, "PROPRIO")     # …mais le propriétaire gagne
    _d(s, "97499000CO0002", "333333333", "B", 1, "BAILLEUR")    # bailleur à construction = propriété
    _d(s, "97499000CO0002", "444444444", "R", 2, "PRENEUR")
    _d(s, "97499000CO0003", "555555555", "E", 1, "EMPHYTEOTE")  # aucun propriétaire PM
    _d(s, "97499000CO0004", "666666666", "V", 1, "BAILLEUR REHA")

    assert {"P", "X", "U", "N", "B", "V"} <= FAMILLE_PROPRIETE
    for c in ("S", "E", "R", "G", "Q", "Z"):
        assert c not in FAMILLE_PROPRIETE and famille_droit(c) != "propriete"

    r1 = proprietaire_parcelle(s, "97499000CO0001")
    assert r1["statut"] == "pm_proprietaire" and r1["proprietaire_pm"]["siren"] == "222222222"
    assert [t["siren"] for t in r1["autres_titulaires"]] == ["111111111"]
    r2 = proprietaire_parcelle(s, "97499000CO0002")
    assert r2["proprietaire_pm"]["siren"] == "333333333"
    r3 = proprietaire_parcelle(s, "97499000CO0003")
    assert r3["statut"] == "titulaire_non_proprietaire" and r3["proprietaire_pm"] is None
    assert proprietaire_parcelle(s, "97499000CO0004")["proprietaire_pm"]["siren"] == "666666666"
    assert proprietaire_parcelle(s, "97499000CO0009")["statut"] == "aucune_pm"
    # déterministe : deux appels, même résultat
    assert proprietaire_parcelle(s, "97499000CO0001") == r1


# ───────────── après bascule : la règle ne fabrique pas de faux changements 2024 → 2025 ─────────────
def test_regle_seule_pas_un_changement_unitaire():
    """L'ancien titulaire (gérant) est toujours titulaire au millésime suivant : pas une cession."""
    from labuse.proprietaire_historique import changements_millesimes
    rows = [{"millesime": 2024, "siren": "810061713", "denomination": "SELARL FRANKLIN BACH"},
            {"millesime": 2025, "siren": "310837133", "denomination": "BATIPRO"}]
    assert changements_millesimes(rows, {2025: {"310837133", "810061713"}}) == []
    vraie = changements_millesimes(rows, {2025: {"310837133"}})          # le gérant n'est plus là
    assert len(vraie) == 1 and vraie[0]["non_identifiable"] is False


@pytest.mark.db
@pytest.mark.reel
def test_hm0085_historique_et_acquisitions_sans_faux_changement():
    from labuse.proprietaire_historique import acquisitions_recentes, historique
    with _ro() as db:
        h = historique(db, "97415000HM0085")
        acq = acquisitions_recentes(db, "97415", depuis_millesime=2025, limit=5000)
    assert not [c for c in h["changements"] if c["a_millesime"] == 2025], h["changements"]
    assert not [a for a in acq["acquisitions"] if a["idu"] == "97415000HM0085"]


@pytest.mark.db
@pytest.mark.reel
def test_historique_ne_presente_pas_l_emphyteote_comme_proprietaire():
    from labuse.proprietaire_historique import historique
    with _ro() as db:
        h = historique(db, "97419000AH0185")
    dernier = h["millesimes"][-1]
    assert dernier["est_proprietaire"] is False
    assert dernier["role_titulaire"] == "Emphytéote : BONNE ESPERANCE"
