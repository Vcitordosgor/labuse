"""CORRECTION-1 — le titulaire DGFiP NON propriétaire (gérant, emphytéote, syndic, preneur…).

Exigence (commanditaire, 29/11/2026) : sur la fiche, l'export, le Courrier et les Successions, le
titulaire connu RESTE affiché avec son VRAI rôle (« Emphytéote : X », « Gérant / mandataire : X »), il
n'est JAMAIS présenté comme propriétaire et n'est JAMAIS destinataire d'un courrier de propriétaire.

Base de TEST (`labuse_test`), transaction annulée à la fin de chaque test : la base `labuse` n'est pas lue.
"""
from __future__ import annotations

import pytest
from sqlalchemy import text

pytestmark = pytest.mark.db

_WKT = "POLYGON((55.50 -21.10,55.5003 -21.10,55.5003 -21.0997,55.50 -21.0997,55.50 -21.10))"


def _ddl(db):
    db.execute(text(
        "CREATE TABLE IF NOT EXISTS parcelle_pm_droit ("
        " id bigserial PRIMARY KEY, idu varchar(14) NOT NULL, siren varchar(20),"
        " denomination varchar(200), forme_juridique varchar(20), groupe smallint,"
        " groupe_label varchar(80), droit_code varchar(4), droit_label varchar(80),"
        " ordre_titulaire smallint, millesime varchar(8), source varchar(120), url_source text,"
        " date_import timestamptz NOT NULL DEFAULT now())"))
    db.execute(text("ALTER TABLE parcelle_personne_morale ADD COLUMN IF NOT EXISTS droit_code varchar(4)"))
    db.execute(text("ALTER TABLE parcelle_personne_morale ADD COLUMN IF NOT EXISTS droit_label varchar(80)"))


def _parcel(db, idu):
    db.execute(text(
        "INSERT INTO parcels (idu, commune, section, numero, geom, geom_2975, surface_m2, centroid, bbox) VALUES "
        "(:i,'Titulville','TT','1', ST_GeomFromText(:w,4326), ST_Transform(ST_GeomFromText(:w,4326),2975), 900,"
        " ST_Centroid(ST_GeomFromText(:w,4326)), ST_Envelope(ST_GeomFromText(:w,4326)))"), {"i": idu, "w": _WKT})


def _titulaire(db, idu, siren, code, label, denom, ordre=1, forme="SCI"):
    db.execute(text(
        "INSERT INTO parcelle_pm_droit (idu, siren, denomination, forme_juridique, groupe, droit_code, "
        " droit_label, ordre_titulaire, millesime) VALUES (:i,:s,:n,:f,0,:c,:l,:o,'2026')"),
        {"i": idu, "s": siren, "n": denom, "f": forme, "c": code, "l": label, "o": ordre})
    if ordre == 1:   # principal servi (comme le flip de la bascule)
        db.execute(text(
            "INSERT INTO parcelle_personne_morale (idu, siren, denomination, forme_juridique, groupe, "
            " droit_code, droit_label, millesime) VALUES (:i,:s,:n,:f,0,:c,:l,'2026')"),
            {"i": idu, "s": siren, "n": denom, "f": forme, "c": code, "l": label})


# ───────────────────────── fiche (point unique fiche / export / Copilote) ─────────────────────────
@pytest.mark.parametrize("code, label, denom, role", [
    ("E", "Emphytéote", "BONNE ESPERANCE", "Emphytéote : BONNE ESPERANCE"),
    ("G", "Gérant, mandataire, gestionnaire", "SELARL FRANKLIN BACH", "Gérant / mandataire : SELARL FRANKLIN BACH"),
    ("S", "Syndic de copropriété", "SYNDIC PENINSULA", "Syndic de copropriété : SYNDIC PENINSULA"),
    ("R", "Preneur à construction", "DRAGON 0312", "Preneur à bail à construction : DRAGON 0312"),
])
def test_fiche_titulaire_affiche_avec_son_role_jamais_proprietaire(db_session, code, label, denom, role):
    from labuse.api.app import _pm_block
    s = db_session
    _ddl(s)
    _parcel(s, "97499000TT0001")
    _titulaire(s, "97499000TT0001", "123456789", code, label, denom)
    pm = _pm_block(s, "97499000TT0001")
    assert pm["est_proprietaire"] is False
    assert pm["denomination"] is None and pm["siren"] is None     # jamais présenté comme propriétaire
    assert pm["role_titulaire"] == role                              # le titulaire RESTE affiché, vrai rôle
    assert "n'est pas le propriétaire" in pm["mention"]
    assert pm["titulaire_non_proprietaire"]["denomination"] == denom
    assert pm.get("identite") is None and pm.get("dirigeant") is None   # pas d'identité « de propriétaire »


# ───────────────────────── export (Markdown + HTML) et registre des documents ─────────────────────────
def _fiche_non_proprio():
    return {"idu": "97499000TT0001", "commune": "Titulville",
            "proprietaire_moral": {"denomination": None, "siren": None, "est_proprietaire": False,
                                   "role_titulaire": "Emphytéote : BONNE ESPERANCE",
                                   "mention": "n'est pas le propriétaire — propriétaire non identifié dans "
                                              "le fichier des personnes morales (DGFiP)"}}


def test_export_markdown_et_html_role_jamais_proprietaire():
    """Le bloc propriétaire des exports (Markdown ET HTML lisent `lignes_proprietaire_export`)."""
    from labuse.api.export import lignes_proprietaire_export
    lignes = lignes_proprietaire_export(_fiche_non_proprio()["proprietaire_moral"])
    assert lignes == [("Titulaire (non propriétaire)",
                       "Emphytéote : BONNE ESPERANCE — n'est pas le propriétaire — propriétaire non "
                       "identifié dans le fichier des personnes morales (DGFiP)")]
    assert all(lab != "Propriétaire (société)" for lab, _ in lignes)
    # contrôle : un propriétaire PM reste nommé comme tel
    assert lignes_proprietaire_export({"denomination": "BATIPRO", "siren": "310837133"})[0][0] == \
        "Propriétaire (société)"


def test_registre_documents_type_proprietaire():
    from labuse.exports.robinet_fiche import EXTRACTEURS
    out = EXTRACTEURS["type_proprietaire"](None, "97499000TT0001", _fiche_non_proprio())
    assert out == "Propriétaire non identifié (Emphytéote : BONNE ESPERANCE)"


# ───────────────────────── Courrier : jamais un pli de propriétaire au titulaire ─────────────────────────
def test_courrier_titulaire_non_proprietaire_jamais_destinataire(db_session, monkeypatch):
    from labuse import courrier, courrier_adressage as ca
    s = db_session
    _ddl(s)
    # siège déclaré du gérant : il ne doit JAMAIS servir d'adresse d'envoi
    s.execute(text("INSERT INTO owner_enrichment (siren, denomination, source, payload, fetched_at) VALUES "
                   "('810061713','SELARL FRANKLIN BACH','test',"
                   " '{\"siege\": {\"adresse\": \"49 RUE SAINTE MARIE 97400 SAINT-DENIS\"}}'::jsonb, now())"))
    # 1) terrain NU : bloqué, motif « propriétaire non identifié », aucun destinataire
    _parcel(s, "97499000TT0002")
    _titulaire(s, "97499000TT0002", "810061713", "G", "Gérant, mandataire, gestionnaire", "SELARL FRANKLIN BACH",
               forme="SLRL")
    monkeypatch.setattr(courrier, "adresse_ban_parcelle", lambda db, idu: "1 rue du Test, 97400 Saint-Denis")
    r = ca.resoudre_destinataire(s, "97499000TT0002")
    assert r["bloque"] is True and r["code"] == "proprio_non_identifie"
    assert not r.get("destinataire") and not r.get("adresse_envoi")
    # 2) terrain BÂTI : pli non nominatif « À l'occupant » à l'adresse du bien, JAMAIS au gérant
    _parcel(s, "97499000TT0003")
    _titulaire(s, "97499000TT0003", "810061713", "G", "Gérant, mandataire, gestionnaire", "SELARL FRANKLIN BACH",
               forme="SLRL")
    s.execute(text("INSERT INTO parcel_filtre_bati (parcel_id, idu, ratio_pct, emprise_max_m2, etage, "
                   " annee_etiquette, passoire, decision, motif) "
                   "SELECT id, idu, 40, 120, 1, 'inconnue', false, 'bati', 'test' FROM parcels "
                   "WHERE idu = '97499000TT0003'"))
    r = ca.resoudre_destinataire(s, "97499000TT0003")
    assert r["type"] == "occupant" and r["destinataire"] == "À l'occupant"
    assert "FRANKLIN" not in (r["destinataire"] or "") and "SAINTE MARIE" not in (r["adresse_envoi"] or "")
    # 3) contrôle : le PROPRIÉTAIRE, lui, reste destinataire nominatif
    _parcel(s, "97499000TT0004")
    _titulaire(s, "97499000TT0004", "310837133", "P", "Propriétaire", "BATIPRO", forme="SAS")
    _titulaire(s, "97499000TT0004", "810061713", "G", "Gérant, mandataire, gestionnaire",
               "SELARL FRANKLIN BACH", ordre=2, forme="SLRL")
    r = ca.resoudre_destinataire(s, "97499000TT0004")
    assert "BATIPRO" in (r["destinataire"] or "") and "FRANKLIN" not in (r["destinataire"] or "")


# ───────────────────────── Successions : seule une société PROPRIÉTAIRE est listée ─────────────────────────
def test_successions_excluent_le_titulaire_non_proprietaire(db_session):
    from labuse.api.modules import _calcul_successions
    s = db_session
    _ddl(s)
    for idu in ("97499000TT0010", "97499000TT0011"):
        _parcel(s, idu)
    _titulaire(s, "97499000TT0010", "111111111", "P", "Propriétaire", "SCI PROPRIO")
    _titulaire(s, "97499000TT0011", "222222222", "E", "Emphytéote", "SCI EMPHYTEOTE")
    for idu, siren in (("97499000TT0010", "111111111"), ("97499000TT0011", "222222222")):
        s.execute(text("INSERT INTO parcel_veille_succession (parcelle_id, siren, dirigeant_age, sci_dormante) "
                       "VALUES (:i, :s, NULL, true)"), {"i": idu, "s": siren})
    out = _calcul_successions(s, "Titulville", 0, 500, 0)
    idus = {it["idu"] for it in out["items"]}
    assert "97499000TT0010" in idus            # propriétaire : listé
    assert "97499000TT0011" not in idus        # emphytéote : jamais « succession » d'un non-propriétaire


# ───────────────────────── Dossier PDF : identité (verdict + frise) ─────────────────────────
def test_dossier_identite_frise_et_anciennete():
    from types import SimpleNamespace as V
    from labuse.exports.miroir import _r_timeline, _verdict_factuel
    tl = [{"millesime": 2019, "siren": "810061713", "denomination": "SELARL FRANKLIN BACH"},
          {"millesime": 2024, "siren": "810061713", "denomination": "SELARL FRANKLIN BACH"},
          {"millesime": 2025, "siren": "310837133", "denomination": "BATIPRO", "est_proprietaire": True},
          {"millesime": 2026, "siren": "310837133", "denomination": "BATIPRO", "est_proprietaire": True}]
    assert _r_timeline(tl) == "SELARL FRANKLIN BACH (2019–2024) · BATIPRO (2025–2026)"
    v = {"type_proprietaire": V(valeur="Personne morale — BATIPRO (SIREN 310837133)"),
         "proprietaire_timeline_liste": V(valeur=tl)}
    assert _verdict_factuel("identite", v)[0] == "Personne morale — BATIPRO — propriétaire depuis au moins 2025."
    # titulaire non propriétaire : rôle dans la frise, jamais « propriétaire depuis »
    tl2 = [{"millesime": 2019, "siren": "490177250", "denomination": "BONNE ESPERANCE"},
           {"millesime": 2026, "siren": "490177250", "denomination": "BONNE ESPERANCE",
            "est_proprietaire": False, "role_titulaire": "Emphytéote : BONNE ESPERANCE"}]
    assert _r_timeline(tl2) == "BONNE ESPERANCE (2019) · Emphytéote : BONNE ESPERANCE (2026)"
    v2 = {"type_proprietaire": V(valeur="Propriétaire non identifié (Emphytéote : BONNE ESPERANCE)"),
          "proprietaire_timeline_liste": V(valeur=tl2)}
    assert "propriétaire depuis" not in _verdict_factuel("identite", v2)[0]


def test_principal_fichier_ancien_libelle_complete():
    """Fichiers 2019-2023 : le code droit est seul (« P », « G ») ; le libellé est complété du code."""
    import pathlib
    import pytest as _pt
    from labuse.ingestion.pm_droits import LIBELLES_DROIT, principaux_depuis_csv
    f = pathlib.Path("/tmp/dgfip_pm_millesimes/PM_2019_974.csv")
    if not f.exists():
        _pt.skip("fichier DGFiP 2019 absent du cache local")
    p = principaux_depuis_csv(f)["97415000HM0085"]
    assert (p["siren"], p["denomination"], p["droit_code"], p["droit_label"]) == \
        ("310837133", "BATIPRO", "P", "Propriétaire")
    assert LIBELLES_DROIT["G"] == "Gérant, mandataire, gestionnaire"
