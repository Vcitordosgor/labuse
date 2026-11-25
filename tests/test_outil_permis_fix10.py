"""OUTIL-PERMIS-FIX-10 — LOT 0 : le FILET, écrit AVANT les correctifs (il doit échouer maintenant).

Contre-audit 02-PERMIS-ASTRA-5, liste « C'est faux » (3 points) :
  1. le bloc « Activité de dépôt de permis » (`depots_recents`) compte et date sur la colonne BRUTE
     `date_depot` → pour 97401000AD0701, il compte 9744012520010 (DR_DEPOT 09/03/2026, AN_DEPOT 2025)
     comme un dépôt de 2026 et affiche « dernier = 2026-03-09 » ;
  2. l'alerte de zone garde un TITRE « Permis déposé dans… » même quand le dépôt est écarté (le détail
     ne connaît que l'autorisation) ;
  3. (traité hors test db, par la migration + preuve de non-écriture) le trigger résiduel.

+ un test STRUCTUREL : AUCUN fichier (hors `permis_classe.py`) ne doit lire la colonne Sitadel
  `date_depot` / `DR_DEPOT` pour l'afficher, la compter, la trier ou la comparer — sauf exception
  légitime inscrite NOMMÉMENT ci-dessous avec sa raison.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from sqlalchemy import text

_SRC = Path(__file__).resolve().parents[1] / "src" / "labuse"


# ───────────────────────────── test structurel (non-db, dans le hook) ─────────────────────────────

#: Fichiers AUTORISÉS à mentionner la date de dépôt Sitadel (`date_depot`/`DR_DEPOT`), avec la RAISON.
#: Tout autre fichier qui la mentionne fait ÉCHOUER le test → il doit passer par `permis_classe` ou se
#: fonder sur la date d'autorisation. (chemins relatifs à src/labuse)
EXEMPTES: dict[str, str] = {
    "permis_classe.py": "LA fonction unique de validation du dépôt (depot_affichable).",
    "ingestion/permits_sdes.py": "INGESTION — écrit la colonne brute DR_DEPOT→date_depot (stockage, pas un affichage).",
    "models.py": "SCHÉMA — déclaration ORM + migration de la colonne date_depot.",
    "ingestion/permit_delais_m10.py": "MODULE DORMANT — couche m10 décommissionnée (trigger retiré FIX-10, table non lue).",
    "filtres/sources.py": "MÉTA de fraîcheur de source (date_cols), pas un affichage/compte de dépôt.",
    "verite_terrain_capacite.py": "VÉRITÉ-TERRAIN interne (calibration, NON servie) — date d'autorisation, repli date_depot si nulle.",
    "verite_terrain_dpe_permis.py": "VÉRITÉ-TERRAIN interne (calibration DPE, NON servie) — filtre d'historique.",
    "api/modules.py": "FICHE — dépôt AFFICHÉ via permis_classe.depot_affichable_sql ; lit la valeur gatée (clé de sortie date_depot).",
    "api/site_voisinage.py": "HISTORIQUE — dépôt AFFICHÉ via permis_classe ; tri + fenêtre sur la date d'autorisation.",
    "api/moteurs.py": "FRISE — dépôt AFFICHÉ via permis_classe ; lit la valeur gatée.",
    "exports/miroir.py": "DOSSIER — consomme la valeur GATÉE du payload historique_site (pas la colonne brute).",
    "api/pdf_premium.py": "PDF premium — consomme la valeur GATÉE du payload historique_site.",
    "alertes.py": "ALERTE ZONE — clé d'ARRIVÉE (date_depot IS NOT NULL) ; détail/titre/fait_date via permis_classe (événement réel).",
    "api/events.py": "VEILLE PARCELLE — clé d'ARRIVÉE (date_depot >= since) ; détail via permis_classe ; brief sur la date d'autorisation.",
    "api/accueil.py": "Compteurs « cette semaine » fondés sur la date d'autorisation (FIX-9) ; mentions en commentaire seulement.",
    "api/app.py": "Docstrings décrivant la branche Dépôts (lecture via depots_recents→permis_classe), aucun accès à la colonne brute.",
    "registre/lectures.py": "REGISTRE — notes de déclaration des lectures (documentation servie).",
    "pige/api.py": "AUTRE TABLE pige_depots (dépôts d'annonces Pige), pas sitadel_permits.",
    "pige/tables.py": "AUTRE TABLE pige_depots (schéma).",
    "circuit_garanties.py": "AUTRE TABLE pige_depots (max date_depot des annonces).",
}

_TOKEN = re.compile(r"\bdate_depot\b|\bDR_DEPOT\b")


def test_lot0_structurel_aucune_lecture_directe_du_depot():
    """Aucun fichier hors `permis_classe.py` et hors EXEMPTES (raisons nommées) ne mentionne la date de
    dépôt Sitadel. ÉCHOUE maintenant : `ingestion/permits.py` (bloc Dépôts), `api/veille_promoteurs.py`
    et `faisabilite/marche_commune.py` lisent encore la colonne brute."""
    intrus: list[str] = []
    for f in sorted(_SRC.rglob("*.py")):
        rel = f.relative_to(_SRC).as_posix()
        if rel in EXEMPTES:
            continue
        if _TOKEN.search(f.read_text(encoding="utf-8")):
            intrus.append(rel)
    assert not intrus, (
        "Lecture directe de la date de dépôt Sitadel hors permis_classe/EXEMPTES : "
        + ", ".join(intrus) + " — passer par permis_classe ou la date d'autorisation, ou inscrire "
        "l'exception nommément dans EXEMPTES avec sa raison.")


# ───────────────────────────── témoins sur base (labuse_test) ─────────────────────────────

def _seed_parcelle(db, idu):
    wkt = "POLYGON((55.45 -20.9,55.451 -20.9,55.451 -20.901,55.45 -20.901,55.45 -20.9))"
    return db.execute(text(
        "INSERT INTO parcels (idu, commune, section, numero, geom, geom_2975, surface_m2, centroid, bbox) "
        "VALUES (:i,'Dépôtville','AD','0701', ST_GeomFromText(:w,4326), "
        " ST_Transform(ST_GeomFromText(:w,4326),2975), 500, ST_Centroid(ST_GeomFromText(:w,4326)), "
        " ST_Envelope(ST_GeomFromText(:w,4326))) RETURNING id"), {"i": idu, "w": wkt}).scalar()


def _seed_permit(db, pid, *, aut, dep, an_depot, idus):
    db.execute(text("DELETE FROM sitadel_permits WHERE permit_id = :p"), {"p": pid})
    db.execute(text(
        "INSERT INTO sitadel_permits (permit_id, type, date, date_depot, idu_codes, commune, raw) "
        "VALUES (:p,'DP',:aut,:dep,CAST(:i AS jsonb),'Dépôtville',CAST(:r AS jsonb))"),
        {"p": pid, "aut": aut, "dep": dep, "i": json.dumps(idus), "r": json.dumps({"an_depot": an_depot})})


@pytest.mark.db
def test_lot0_bloc_depots_ne_compte_pas_la_date_contradictoire(db_session):
    """Témoin 1 — 9744012520010 (DR_DEPOT 09/03/2026, AN_DEPOT 2025) ne doit PAS être compté comme un
    dépôt de 2026 ni dater le bloc « dernier = 2026-03-09 ». Un dépôt VALIDE de contrôle (09/05/2024,
    AN_DEPOT 2024) reste compté. ÉCHOUE maintenant (count=2, dernier=2026-03-09)."""
    from labuse.ingestion.permits import depots_recents
    s = db_session
    idu = "97401000AD0701"
    s.execute(text("DELETE FROM parcels WHERE idu = :i"), {"i": idu})
    pid = _seed_parcelle(s, idu)
    _seed_permit(s, "9744012520010", aut="2025-10-24", dep="2026-03-09", an_depot="2025", idus=[idu])  # écarté
    _seed_permit(s, "DEPOT-VALIDE-10", aut="2024-09-01", dep="2024-05-10", an_depot="2024", idus=[idu])  # valide
    dep = depots_recents(s, pid)
    assert dep is not None and dep.get("parcelle") is not None
    assert "2026-03-09" not in json.dumps(dep, default=str)          # la date écartée n'apparaît nulle part
    assert dep["parcelle"]["count"] == 1                             # seul le dépôt valide compte
    assert dep["parcelle"]["dernier"] == "2024-05-10"               # dernier = le dépôt valide


@pytest.mark.db
def test_lot0_alerte_de_zone_titre_annonce_l_evenement_date(db_session):
    """Témoin 2 — pour 97441626E0304 (dépôt écarté, autorisé 03/08/2026), le TITRE de l'alerte de zone
    doit annoncer l'événement réellement daté (« Permis autorisé dans… »), pas « déposé ». ÉCHOUE
    maintenant (titre toujours « Permis déposé dans… »)."""
    from labuse import alertes
    s = db_session
    commune = "Zonetitre10"
    lon, lat = 55.333, -20.999
    zone = {"type": "Polygon", "coordinates": [[
        [lon - 0.002, lat - 0.002], [lon + 0.002, lat - 0.002], [lon + 0.002, lat + 0.002],
        [lon - 0.002, lat + 0.002], [lon - 0.002, lat - 0.002]]]}
    s.execute(text("DELETE FROM alertes WHERE source_ref = '97441626E0304'"))
    s.execute(text("DELETE FROM sitadel_permits WHERE permit_id = '97441626E0304'"))
    alertes.create_watch_zone(s, "Titre FIX-10", commune, zone, None)
    alertes.compute_alertes(s, commune, None)
    s.execute(text(
        "INSERT INTO sitadel_permits (permit_id, type, date, date_depot, commune, geom, raw, idu_codes) "
        "VALUES ('97441626E0304','DP','2026-08-03','2020-06-01', :c, "
        "ST_SetSRID(ST_MakePoint(:lon,:lat),4326), CAST('{\"an_depot\":\"2026\"}' AS jsonb), '[]'::jsonb)"),
        {"c": commune, "lon": lon, "lat": lat})
    alertes.compute_alertes(s, commune, None)
    label = s.execute(text("SELECT label FROM alertes WHERE source_ref = '97441626E0304'")).scalar()
    assert "autorisé" in label.lower() and "déposé" not in label.lower()


def _watch_zone(s, name, commune, lon, lat):
    from labuse import alertes
    zone = {"type": "Polygon", "coordinates": [[
        [lon - 0.002, lat - 0.002], [lon + 0.002, lat - 0.002], [lon + 0.002, lat + 0.002],
        [lon - 0.002, lat + 0.002], [lon - 0.002, lat - 0.002]]]}
    alertes.create_watch_zone(s, name, commune, zone, None)
    alertes.compute_alertes(s, commune, None)


@pytest.mark.db
def test_fix10_lot2_titre_et_tri_alignes_sur_le_texte(db_session):
    """LOT 2 — le TITRE, le détail et `fait_date` (le tri) annoncent le MÊME événement. Dépôt AFFICHABLE
    → « Permis déposé » + fait_date = date de dépôt ; dépôt écarté → « Permis autorisé » + fait_date =
    date d'autorisation."""
    from labuse import alertes
    s = db_session
    commune = "Zonetri10"
    lon, lat = 55.21, -21.21
    _watch_zone(s, "Tri FIX-10", commune, lon, lat)
    # (a) dépôt AFFICHABLE : DR 10/05/2024 (AN_DEPOT 2024) < autorisation 01/09/2024
    s.execute(text("DELETE FROM alertes WHERE source_ref IN ('AFF-DEP','ECARTE')"))
    for pid in ("AFF-DEP", "ECARTE"):
        s.execute(text("DELETE FROM sitadel_permits WHERE permit_id = :p"), {"p": pid})
    s.execute(text(
        "INSERT INTO sitadel_permits (permit_id,type,date,date_depot,commune,geom,raw,idu_codes) "
        "VALUES ('AFF-DEP','PC','2024-09-01','2024-05-10',:c,ST_SetSRID(ST_MakePoint(:lo,:la),4326),"
        "CAST('{\"an_depot\":\"2024\"}' AS jsonb),'[]'::jsonb)"), {"c": commune, "lo": lon, "la": lat})
    # (b) dépôt ÉCARTÉ : DR 09/03/2026 mais AN_DEPOT 2025 → autorisation 24/10/2025
    s.execute(text(
        "INSERT INTO sitadel_permits (permit_id,type,date,date_depot,commune,geom,raw,idu_codes) "
        "VALUES ('ECARTE','PC','2025-10-24','2026-03-09',:c,ST_SetSRID(ST_MakePoint(:lo,:la),4326),"
        "CAST('{\"an_depot\":\"2025\"}' AS jsonb),'[]'::jsonb)"), {"c": commune, "lo": lon, "la": lat})
    alertes.compute_alertes(s, commune, None)
    aff = s.execute(text("SELECT label, payload->>'fait_date' AS fd, payload->>'detail' AS det "
                         "FROM alertes WHERE source_ref='AFF-DEP'")).mappings().first()
    assert "déposé" in aff["label"].lower() and aff["fd"] == "2024-05-10" and "déposé le 2024-05-10" in aff["det"]
    eca = s.execute(text("SELECT label, payload->>'fait_date' AS fd, payload->>'detail' AS det "
                         "FROM alertes WHERE source_ref='ECARTE'")).mappings().first()
    assert "autorisé" in eca["label"].lower() and eca["fd"] == "2025-10-24"
    assert "autorisé le 2025-10-24" in eca["det"] and "2026-03-09" not in eca["det"]   # jamais la date écartée


@pytest.mark.db
def test_fix10_lot2_aucune_alerte_double_ni_perdue(db_session):
    """LOT 2 — la clé d'arrivée est inchangée : réévaluer n'émet pas de doublon (ON CONFLICT) et ne perd
    pas l'alerte du panneau (une ligne, stable)."""
    from labuse import alertes
    s = db_session
    commune = "Zonedup10"
    lon, lat = 55.19, -21.19
    _watch_zone(s, "Dup FIX-10", commune, lon, lat)
    s.execute(text("DELETE FROM alertes WHERE source_ref = 'DUP-10'"))
    s.execute(text("DELETE FROM sitadel_permits WHERE permit_id = 'DUP-10'"))
    s.execute(text(
        "INSERT INTO sitadel_permits (permit_id,type,date,date_depot,commune,geom,raw,idu_codes) "
        "VALUES ('DUP-10','PC','2026-02-01','2026-01-05',:c,ST_SetSRID(ST_MakePoint(:lo,:la),4326),"
        "CAST('{\"an_depot\":\"2026\"}' AS jsonb),'[]'::jsonb)"), {"c": commune, "lo": lon, "la": lat})
    r1 = alertes.compute_alertes(s, commune, None)
    r2 = alertes.compute_alertes(s, commune, None)   # réévaluation
    assert r1["permis_in_zone"] == 1 and r2["permis_in_zone"] == 0   # arrivée détectée une fois
    n = s.execute(text("SELECT count(*) FROM alertes WHERE source_ref = 'DUP-10'")).scalar()
    assert n == 1                                                    # une seule ligne : ni double ni perdue
