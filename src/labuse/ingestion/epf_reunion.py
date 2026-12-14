"""EPF-1 (étape 2) — CHARGEUR des fiches d'acquisitions EPF Réunion → table `epf_portages`.

Rejouable/idempotent : pose le DDL (table + vue `v_foncier_epf`), puis RECHARGE (DELETE + INSERT)
depuis le snapshot VERSIONNÉ `data/epf_portages_2021.json` (produit par `scripts/epf/parse_epf.py`
à partir des fiches PDF + rattachement cadastre, hors git).

La table ne porte QUE les fiches 2021 (figées). La PROPRIÉTÉ ACTUELLE (statut A du produit) se lit
EN DIRECT dans `parcelle_personne_morale` (SIREN 444704977) via la vue `v_foncier_epf` et la fiche —
elle n'est JAMAIS copiée ici, pour suivre automatiquement les prochains millésimes DGFiP.

Source data_sources : « EPF Réunion, fiches d'acquisitions » (millésime 2021). 100 % lecture publique
(fiches publiées sur epf.re). Invoqué par `labuse ingest-epf-portages`.
"""
from __future__ import annotations

import json
import os

from sqlalchemy import text
from sqlalchemy.orm import Session

SOURCE_NAME = "EPF Réunion, fiches d'acquisitions"
MILLESIME = "2021"
EPF_SIREN = "444704977"          # ETS PUBLIC FONCIER DE LA REUNION (EPIC) — point unique
_SNAPSHOT = os.path.join(os.path.dirname(__file__), "data", "epf_portages_2021.json")

#: DDL ADDITIF IDEMPOTENT (table + index ; la vue est posée par `_ddl_vue`) — identique à deploy/migrations/2026-12-12-epf-portages.sql (hors OWNER,
#: posé en prod). Une instruction par entrée (text() n'exécute qu'une instruction).
DDL: tuple[str, ...] = (
    """CREATE TABLE IF NOT EXISTS epf_portages (
         idu                 varchar(14)  NOT NULL,
         convention          varchar(16)  NOT NULL,
         insee               varchar(5),
         commune             varchar(64),
         lieu_dit            text,
         statut_fiche        varchar(12)  NOT NULL,
         date_acquisition    date,
         annee_acquisition   integer,
         date_retrocession   date,
         annee_retrocession  integer,
         destination         text,
         programme           text,
         repreneur           text,
         avancement          text,
         ref_cadastrale_brute text,
         partie              boolean      NOT NULL DEFAULT false,
         source_pdf          varchar(48),
         millesime           varchar(8)   NOT NULL DEFAULT '2021',
         updated_at          timestamptz  NOT NULL DEFAULT now(),
         PRIMARY KEY (idu, convention)
       )""",
    "CREATE INDEX IF NOT EXISTS epf_portages_idu_idx ON epf_portages (idu)",
    "CREATE INDEX IF NOT EXISTS epf_portages_statut_idx ON epf_portages (statut_fiche)",
)

#: Couche « Foncier EPF Réunion » : propriété actuelle (lecture DIRECTE de parcelle_personne_morale)
#: + ancien portage (fiche non-EPF aujourd'hui). L'anomalie (fiche rétrocédé mais encore EPF) tombe
#: en propriete_actuelle, jamais en ancien_portage. `{droit}` : filtre « propriétaire » (droit P)
#: quand la table porte `droit_code` ; sinon rien — la prod n'a pas (encore) cette colonne, et le
#: fichier DGFiP 2026 ne donne à l'EPF QUE des droits P (848/848 en local, contrôlé le 13/12/2026).
_VUE = """CREATE OR REPLACE VIEW v_foncier_epf AS
         SELECT p.geom_2975, 'propriete_actuelle'::text AS statut, p.commune,
                (p.commune || ' · ' || p.section || ' ' || p.numero) AS libelle
         FROM parcels p
         WHERE EXISTS (SELECT 1 FROM parcelle_personne_morale pm
                       WHERE pm.idu = p.idu AND pm.siren = '444704977'{droit})
         UNION ALL
         SELECT p.geom_2975, 'ancien_portage'::text AS statut, p.commune,
                (p.commune || ' · ' || p.section || ' ' || p.numero) AS libelle
         FROM parcels p
         JOIN epf_portages e ON e.idu = p.idu
         WHERE NOT EXISTS (SELECT 1 FROM parcelle_personne_morale pm
                           WHERE pm.idu = p.idu AND pm.siren = '444704977'{droit})"""


def _ddl_vue(session: Session) -> str:
    """La vue, avec le filtre sur le droit SEULEMENT si la colonne existe (tolérance de schéma)."""
    a_droit = session.execute(text(
        "SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema = 'public' "
        "AND table_name = 'parcelle_personne_morale' AND column_name = 'droit_code')")).scalar()
    return _VUE.format(droit=" AND pm.droit_code = 'P'" if a_droit else "")


_COLS = ("idu", "convention", "insee", "commune", "lieu_dit", "statut_fiche",
         "date_acquisition", "annee_acquisition", "date_retrocession", "annee_retrocession",
         "destination", "programme", "repreneur", "avancement", "ref_cadastrale_brute",
         "partie", "source_pdf", "millesime")


def ensure_tables(session: Session) -> None:
    """Pose la table + la vue (idempotent). Appelable par `labuse schema-heal`."""
    for stmt in DDL:
        session.execute(text(stmt))
    session.execute(text(_ddl_vue(session)))


def declarer_source(session: Session) -> bool:
    """Déclare la SEULE ligne data_sources de l'EPF si elle manque (catalogue du code + mode/cadence
    déclarés). Ne touche aucune autre source — plus de `seed_sources.seed`, qui réécrivait tout le
    catalogue de la base cible (13/12/2026). Renvoie True si la ligne a été créée."""
    from sqlalchemy import select

    from ..models import DataSource
    from .seed_sources import MODE_ET_CADENCE, SOURCES
    if session.execute(select(DataSource.id).where(DataSource.name == SOURCE_NAME)).first():
        return False
    session.add(DataSource(**next(r for r in SOURCES if r["name"] == SOURCE_NAME)))
    session.flush()
    mode, jours, statut = MODE_ET_CADENCE[SOURCE_NAME]
    session.execute(text("UPDATE data_sources SET mode_remplissage = :m, cadence_attendue_jours = :j,"
                         " cadence_statut = :st WHERE name = :n"),
                    {"m": mode, "j": jours, "st": statut, "n": SOURCE_NAME})
    return True


def build_epf_portages(session: Session, *, fichier: str | None = None,
                       log=lambda *_: None) -> dict:
    """Recharge `epf_portages` depuis le snapshot (ou `fichier`), par INJECTION SÛRE : les lignes
    sont chargées dans une table de travail, contrôlées (non vide, écart sous seuil), puis échangées
    ATOMIQUEMENT (`injection_sure.remplacer_servie`). Jamais de `DELETE` à vif sur la table servie ;
    la vue `v_foncier_epf` (qui s'appuie sur `epf_portages`) est préservée (échange DELETE+INSERT
    dans la même transaction, pas de RENAME). Renvoie {'charges': n, 'millesime': MILLESIME}."""
    ensure_tables(session)
    chemin = fichier or _SNAPSHOT
    with open(chemin, encoding="utf-8") as fh:
        rows = json.load(fh)
    from .injection_sure import alerte_injection, remplacer_servie

    ins = ('INSERT INTO "{staging}" (' + ", ".join(_COLS) + ", updated_at) "
           "VALUES (" + ", ".join(f":{c}" for c in _COLS) + ", now())")

    def charger(conn, staging):
        stmt = text(ins.format(staging=staging))
        for r in rows:
            conn.execute(stmt, {c: r.get(c) for c in _COLS})

    remplacer_servie(
        session, table="epf_portages", charger_staging=charger, a_geometrie=False,
        couverture_974_min=0, delta_max_pct=50.0, dedup_cols=["idu", "convention"],
        alerter=alerte_injection("epf_portages", SOURCE_NAME), log=log)
    # source : touche last_sync_at si la ligne data_sources existe (seed_sources la déclare).
    session.execute(text("UPDATE data_sources SET last_sync_at = now() WHERE name = :n"),
                    {"n": SOURCE_NAME})
    session.flush()
    log(f"  epf_portages : {len(rows)} parcelles servies (millésime {MILLESIME}).")
    return {"charges": len(rows), "millesime": MILLESIME}
