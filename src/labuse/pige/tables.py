"""RADAR — schéma ISOLÉ `pige_*` (P0). DDL idempotente (FIX-GB-011), zéro écriture hors `pige_*`.

Domaine transactionnel HORS runs (comme le CRM) : les tables vivent en continu, pas de bascule.
Rien n'arrose le reste de l'app en V0 — l'isolement rend l'arrosage réversible (décidé plus tard).
"""
from __future__ import annotations

import os
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

# ── Événements du domaine, journalisés dans l'event_log UNIFIÉ (kind varchar(24) — tous ≤ 24) ──
EV_NOUVELLE = "pige.nouvelle"
EV_BAISSE_PRIX = "pige.baisse_prix"
EV_STATUT_CHANGE = "pige.statut_change"
EV_VENDUE_DVF = "pige.vendue_dvf"
EV_SIGNALEMENT = "pige.signalement_client"
EV_DIGEST = "pige.digest_envoye"
EV_INTAKE_VIDE_48H = "pige.intake_vide_48h"
EV_DEPOT_HTML = "pige.depot_html"            # RADAR-HTML — un fichier de résultats déposé + ingéré
EV_A_QUALIFIER = "pige.a_qualifier"          # RADAR-HTML — annonce incohérente écartée des stats/veilles
EV_CAPTURE = "pige.capture"                  # RADAR-AUTO-1 — une passe de l'extension (nouvelles/relecture/confirmation)
EV_HAUSSE_PRIX = "pige.hausse_prix"          # RADAR-AUTO-1 — hausse de prix constatée (seuil 1 %)
EVENEMENTS = (EV_NOUVELLE, EV_BAISSE_PRIX, EV_STATUT_CHANGE, EV_VENDUE_DVF,
              EV_SIGNALEMENT, EV_DIGEST, EV_INTAKE_VIDE_48H, EV_DEPOT_HTML, EV_A_QUALIFIER,
              EV_CAPTURE, EV_HAUSSE_PRIX)

# ── Vocabulaire fermé (jamais deviné) ──
STATUTS = ("active", "en_vente_longue", "a_reverifier", "retiree", "vendue", "retiree_sans_vente")
NIVEAUX_RATTACHEMENT = ("source", "estime", "absent")   # Sourcé / Estimé / Absent
# RADAR-HTML (Lot 3) — les TROIS états de rattachement, orthogonaux au niveau Sourcé/Estimé/Absent.
ETATS_RATTACHEMENT = ("rattachee", "piste", "non_rattachee")
TYPES_BIEN = ("maison", "terrain", "immeuble", "appartement")


def captures_dir() -> Path:
    """Répertoire PRIVÉ des captures — hors racine publique, JAMAIS servi par le web (doctrine §2).
    Défaut prod `/srv/labuse/pige/captures` (HORS /opt/labuse/app : un déploiement ne l'efface pas) ;
    surchargé par LABUSE_PIGE_CAPTURES_DIR (dev/tests)."""
    from ..config import get_settings
    d = os.environ.get("LABUSE_PIGE_CAPTURES_DIR") or get_settings().pige_captures_dir
    return Path(d)


def depots_dir() -> Path:
    """RADAR-HTML — répertoire PRIVÉ d'ARCHIVAGE des pages HTML déposées (traçabilité de la source).
    Hors racine publique, jamais servi par le web. Ordre de résolution :
      1. LABUSE_PIGE_DEPOTS_DIR (surcharge explicite, dev comme prod) ;
      2. RADAR-RECETTE-1 D3 — en LABUSE_DEV_MODE=1, un défaut LOCAL INSCRIPTIBLE (`<repo>/.local/
         pige-archives`) : sur macOS, `/srv` (défaut prod des captures) est en lecture seule, tout
         dépôt échouait sans passer la variable à la main. Le chemin de PROD ne bouge pas ;
      3. prod : sous-dossier `depots_html` du répertoire des captures (même volume, mêmes droits)."""
    d = os.environ.get("LABUSE_PIGE_DEPOTS_DIR")
    if d:
        return Path(d)
    from ..config import get_settings
    if get_settings().dev_mode:
        # racine du dépôt = src/labuse/pige/tables.py → remonter de 3.
        return Path(__file__).resolve().parents[3] / ".local" / "pige-archives"
    return captures_dir() / "depots_html"


def depots_dir_writable() -> tuple[bool, str]:
    """RADAR-RECETTE-1 D4 — le répertoire d'archivage est-il créable ET inscriptible ? Retourne
    (ok, detail) ; `detail` NOMME toujours le chemin (jamais un message générique). Ne lève jamais.
    Même sonde que captures : mkdir -p puis écriture/suppression d'un témoin (seul test fiable)."""
    d = depots_dir()
    try:
        d.mkdir(parents=True, exist_ok=True)
        probe = d / ".probe_ecriture"
        probe.write_bytes(b"ok")
        probe.unlink()
        return True, str(d)
    except OSError as exc:
        return False, f"{d} — inaccessible en écriture ({type(exc).__name__}: {exc})"


def captures_dir_writable() -> tuple[bool, str]:
    """RV2-V1 — le répertoire des captures est-il créable ET accessible en ÉCRITURE ? Retourne
    (ok, detail) ; `detail` NOMME toujours le chemin (jamais un message générique). Ne lève jamais.
    Tente la création (mkdir -p) puis écrit/supprime un fichier témoin — le seul test fiable des droits."""
    d = captures_dir()
    try:
        d.mkdir(parents=True, exist_ok=True)
        probe = d / ".probe_ecriture"
        probe.write_bytes(b"ok")
        probe.unlink()
        return True, str(d)
    except OSError as exc:
        return False, f"{d} — inaccessible en écriture ({type(exc).__name__}: {exc})"


DDL = """
-- pige_biens : le BIEN physique (dédoublonné inter-portails), son rattachement, son cycle de vie.
CREATE TABLE IF NOT EXISTS pige_biens (
  bien_id serial PRIMARY KEY,
  commune varchar(60) NOT NULL,                 -- ∈ 24 communes (contrôlé à l'intake, sinon rejet)
  type_bien varchar(16),                        -- maison | terrain | immeuble | appartement
  est_copro boolean NOT NULL DEFAULT false,     -- appartement → parcelle de la copropriété, étiqueté « copro »
  idu varchar(14),                              -- parcelle rattachée (NULL = non rattachée)
  rattachement_niveau varchar(8) NOT NULL DEFAULT 'absent',  -- source | estime | absent
  rattachement_confiance numeric,               -- 0..1 (NULL si absent) — jamais un pin faussement sûr
  statut varchar(20) NOT NULL DEFAULT 'active', -- active|en_vente_longue|a_reverifier|retiree|vendue|retiree_sans_vente
  date_publication date,                        -- date PORTAIL si visible sur la vignette, sinon NULL
  date_premiere_saisie timestamptz NOT NULL DEFAULT now(),
  date_derniere_confirmation timestamptz NOT NULL DEFAULT now(),
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_pige_biens_commune ON pige_biens (commune);
CREATE INDEX IF NOT EXISTS ix_pige_biens_idu ON pige_biens (idu);
CREATE INDEX IF NOT EXISTS ix_pige_biens_statut ON pige_biens (statut);

-- pige_annonces : une OCCURRENCE portail d'un bien (deux portails → 2 annonces, même bien_id).
CREATE TABLE IF NOT EXISTS pige_annonces (
  annonce_id serial PRIMARY KEY,
  bien_id integer NOT NULL REFERENCES pige_biens(bien_id) ON DELETE CASCADE,
  portail varchar(20) NOT NULL,                 -- slug ∈ pige.portails.PORTAILS
  url_sortante text NOT NULL,                   -- lien EXACT vers la source (le bouton le réutilise)
  date_saisie timestamptz NOT NULL DEFAULT now(),
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_pige_annonces_url ON pige_annonces (url_sortante);
CREATE INDEX IF NOT EXISTS ix_pige_annonces_bien ON pige_annonces (bien_id);

-- pige_faits : les FAITS extraits + VALIDÉS. Chaque champ porte son étiquette Sourcé/Estimé/Absent
-- (jsonb `etiquettes` {champ: 'source'|'estime'|'absent'}). Rien de publiable avant `valide_at`.
CREATE TABLE IF NOT EXISTS pige_faits (
  bien_id integer PRIMARY KEY REFERENCES pige_biens(bien_id) ON DELETE CASCADE,
  prix integer,                                 -- € (NULL = Absent, jamais 0 muet)
  type_bien varchar(16),
  pieces integer,
  surface_hab numeric,
  surface_terrain numeric,
  dpe_classe varchar(2),                        -- A..G
  dpe_conso integer,                            -- kWh/m²/an
  dpe_ges integer,
  particulier_pro varchar(12),                  -- particulier | pro | NULL
  fraicheur_source varchar(12),                 -- 'publication' | 'saisie' (celle affichée)
  etiquettes jsonb NOT NULL DEFAULT '{}'::jsonb,
  valide_at timestamptz,                        -- NULL = non validé (rien de publiable)
  valide_par integer,
  updated_at timestamptz NOT NULL DEFAULT now()
);

-- pige_prix_historique : une ligne par CHANGEMENT de prix constaté → drapeau baisse + sparkline.
CREATE TABLE IF NOT EXISTS pige_prix_historique (
  id serial PRIMARY KEY,
  bien_id integer NOT NULL REFERENCES pige_biens(bien_id) ON DELETE CASCADE,
  date_constat date NOT NULL DEFAULT current_date,
  ancien_prix integer,
  nouveau_prix integer,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_pige_prix_hist_bien ON pige_prix_historique (bien_id);

-- pige_captures : MÉTADONNÉES des captures (chemin privé, hash). JAMAIS servi par le web.
CREATE TABLE IF NOT EXISTS pige_captures (
  id serial PRIMARY KEY,
  bien_id integer REFERENCES pige_biens(bien_id) ON DELETE SET NULL,
  annonce_id integer REFERENCES pige_annonces(annonce_id) ON DELETE SET NULL,
  chemin_prive text NOT NULL,                   -- /srv/labuse/pige/captures/... hors racine publique
  hash varchar(64),                             -- sha256 (dédoublonnage + intégrité)
  date_capture timestamptz NOT NULL DEFAULT now(),
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_pige_captures_bien ON pige_captures (bien_id);

-- pige_clics : chaque CLIC sortant (client, bien, date) → « usage par outil » du dashboard Produit.
CREATE TABLE IF NOT EXISTS pige_clics (
  id serial PRIMARY KEY,
  compte_id integer,
  bien_id integer REFERENCES pige_biens(bien_id) ON DELETE CASCADE,
  annonce_id integer REFERENCES pige_annonces(annonce_id) ON DELETE SET NULL,
  portail varchar(20),
  date_clic timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_pige_clics_bien ON pige_clics (bien_id);
-- RADAR P1 (V3) : champs extraits sous le seuil de confiance → surlignés « à vérifier » à la
-- validation (mauve, réservé IA). Idempotent (ADD COLUMN IF NOT EXISTS), heal-safe.
ALTER TABLE pige_faits ADD COLUMN IF NOT EXISTS a_verifier jsonb DEFAULT '[]'::jsonb;
-- RADAR P5 (D2) : cycle de vie automatisé. `retiree_le` = quand le bien a été marqué retiré (base de
-- la qualification retiree_sans_vente, JAMAIS déduite d'un lien mort). Rapprochement DVF (vendue) :
-- date/valeur/délai/écart de prix — l'écart n'est SERVI que sur un rattachement Sourcé.
ALTER TABLE pige_biens ADD COLUMN IF NOT EXISTS retiree_le timestamptz;
ALTER TABLE pige_biens ADD COLUMN IF NOT EXISTS vendue_le date;
ALTER TABLE pige_biens ADD COLUMN IF NOT EXISTS vendue_valeur integer;
ALTER TABLE pige_biens ADD COLUMN IF NOT EXISTS vendue_delai_j integer;
ALTER TABLE pige_biens ADD COLUMN IF NOT EXISTS vendue_ecart_prix integer;

-- ═══ RADAR-HTML — le chemin d'entrée devient le DÉPÔT d'une page de résultats HTML (Cmd+S) ═══
-- Remplace la collecte par captures d'écran + agent vision. Voir docs/PIGE/MANDAT-PIGE-V0.md pour
-- l'arbitrage (mesures du Lot 0 : rattachement fiable rare, 0/35 vraie nouveauté, 34/35 republications).

-- Identité stable de l'annonce portail + dates de vérité (Lot 1/Lot 5).
ALTER TABLE pige_annonces ADD COLUMN IF NOT EXISTS list_id bigint;                 -- clé d'idempotence
ALTER TABLE pige_annonces ADD COLUMN IF NOT EXISTS first_publication_date timestamptz; -- FAIT FOI (nouveauté)
ALTER TABLE pige_annonces ADD COLUMN IF NOT EXISTS index_date timestamptz;          -- republication SEULEMENT
ALTER TABLE pige_annonces ADD COLUMN IF NOT EXISTS expiration_date timestamptz;
ALTER TABLE pige_annonces ADD COLUMN IF NOT EXISTS statut_portail varchar(16);      -- active|... (portail)
-- SOURCES-FIX-4 §3.5 — dernier prix vu sur CETTE annonce : la variation de prix se mesure annonce par
-- annonce (plusieurs lots d'une résidence rattachés au même bien alternaient leurs prix, biens 299/300).
ALTER TABLE pige_annonces ADD COLUMN IF NOT EXISTS prix_vu integer;
-- un list_id = une annonce (re-déposer le même fichier ne duplique jamais).
CREATE UNIQUE INDEX IF NOT EXISTS uq_pige_annonces_list_id ON pige_annonces (list_id) WHERE list_id IS NOT NULL;

-- Position SERVIE + sa précision. location.source qualifie la précision : lisible PARTOUT où la
-- position est utilisée (address = point HERE street-level, city = quartier flouté par-annonce).
ALTER TABLE pige_biens ADD COLUMN IF NOT EXISTS source_position varchar(8);         -- address | city
ALTER TABLE pige_biens ADD COLUMN IF NOT EXISTS lat double precision;
ALTER TABLE pige_biens ADD COLUMN IF NOT EXISTS lng double precision;
ALTER TABLE pige_biens ADD COLUMN IF NOT EXISTS zipcode varchar(5);
ALTER TABLE pige_biens ADD COLUMN IF NOT EXISTS district varchar(160);              -- quartier servi
-- Les TROIS états (Lot 3), orthogonaux au niveau Sourcé/Estimé/Absent. `rattachement_pistes` = les
-- candidates quand l'état = piste (jamais un automatisme ne part d'une piste).
ALTER TABLE pige_biens ADD COLUMN IF NOT EXISTS rattachement_etat varchar(14);      -- rattachee|piste|non_rattachee
ALTER TABLE pige_biens ADD COLUMN IF NOT EXISTS rattachement_pistes jsonb NOT NULL DEFAULT '[]'::jsonb;
-- RATTACHEMENT-V2 — les critères INDÉPENDANTS qui ont convergé sur la parcelle RATTACHÉE, avec leurs
-- valeurs (auditabilité : « un rattachement dont on ne peut pas dire pourquoi il tient n'en est pas un »).
ALTER TABLE pige_biens ADD COLUMN IF NOT EXISTS rattachement_criteres jsonb NOT NULL DEFAULT '[]'::jsonb;
-- RATTACHEMENT-V2 (Lot 2) — rattachement HUMAIN : le client a tranché via l'ortho (fait foi sur le calcul).
ALTER TABLE pige_biens ADD COLUMN IF NOT EXISTS rattachement_humain boolean NOT NULL DEFAULT false;
-- À QUALIFIER (Lot 2) — champs qui se contredisent → hors stats ET hors veilles. Jamais un fait faux servi.
ALTER TABLE pige_biens ADD COLUMN IF NOT EXISTS a_qualifier boolean NOT NULL DEFAULT false;
ALTER TABLE pige_biens ADD COLUMN IF NOT EXISTS a_qualifier_motifs jsonb NOT NULL DEFAULT '[]'::jsonb;
CREATE INDEX IF NOT EXISTS ix_pige_biens_a_qualifier ON pige_biens (a_qualifier);

-- Champs enrichis conservés MÊME inutilisés : ils ne coûtent rien à stocker et coûteraient une
-- recollecte à récupérer (mandat Lot 1). `source_brute` = payload aplati intégral (traçabilité).
ALTER TABLE pige_faits ADD COLUMN IF NOT EXISTS annee_construction integer;
ALTER TABLE pige_faits ADD COLUMN IF NOT EXISTS etat_bien varchar(16);
ALTER TABLE pige_faits ADD COLUMN IF NOT EXISTS taxe_fonciere integer;
ALTER TABLE pige_faits ADD COLUMN IF NOT EXISTS prix_m2 integer;                    -- price_per_square_meter portail
ALTER TABLE pige_faits ADD COLUMN IF NOT EXISTS chauffage varchar(20);
ALTER TABLE pige_faits ADD COLUMN IF NOT EXISTS owner_siren varchar(14);
ALTER TABLE pige_faits ADD COLUMN IF NOT EXISTS ges_classe varchar(2);   -- lettre GES (dpe_ges reste l'entier)
ALTER TABLE pige_faits ADD COLUMN IF NOT EXISTS source_brute jsonb;

-- RADAR-DEPOT-2 (D1) — PROVENANCE des faits : `json_riche` (searchData / page d'annonce, tout le JSON
-- structuré) vs `dom_degrade` (variante B, vignettes DOM seules). Règle de fusion : le riche l'emporte,
-- le dégradé ne fait que combler les trous (un passage en variante B n'efface jamais une donnée riche).
ALTER TABLE pige_faits ADD COLUMN IF NOT EXISTS provenance varchar(12);   -- json_riche | dom_degrade
-- RADAR-DEPOT-2 (D2) — FAITS DÉCLARÉS par le vendeur (page d'annonce) : zone(s) PLU, COS/CES, emprise au
-- sol %, drapeaux (à rénover / à démolir / succession / lotissement / viabilisé). DÉCLARATIF vendeur,
-- pas du calibré LABUSE — affiché « déclaré dans l'annonce ». Le TEXTE de l'annonce n'est jamais stocké.
ALTER TABLE pige_faits ADD COLUMN IF NOT EXISTS declaratif jsonb;

-- RADAR-VEILLE-1 (R3) — DÉPÔT AGENCE. Une annonce DÉPOSÉE (l'agence colle son propre lien + donne
-- l'adresse exacte) diffère du COLLECTÉ : rattachement CERTAIN à la source, adresse exacte visible des
-- SEULS abonnés (jamais publique), et — contenu confié ≠ contenu collecté — photos et description
-- s'affichent (l'agence nous en confie l'affichage). Le collecté reste « faits + lien seulement ».
ALTER TABLE pige_biens ADD COLUMN IF NOT EXISTS depose_par_agence boolean NOT NULL DEFAULT false;
ALTER TABLE pige_biens ADD COLUMN IF NOT EXISTS agence_nom text;             -- l'agence déposante (badge)
ALTER TABLE pige_biens ADD COLUMN IF NOT EXISTS adresse_exacte text;         -- ABONNÉS SEULEMENT (jamais public)
ALTER TABLE pige_faits ADD COLUMN IF NOT EXISTS photos jsonb NOT NULL DEFAULT '[]'::jsonb;  -- déposé : URLs confiées
ALTER TABLE pige_faits ADD COLUMN IF NOT EXISTS description text;            -- déposé : texte confié par l'agence

-- pige_interets_agence : un abonné a cliqué « Intéressé » → ses coordonnées sont transmises à l'agence
-- (LABUSE ne s'interpose pas). On garde la trace du geste (qui, quel bien, quand) ; l'envoi est prod.
CREATE TABLE IF NOT EXISTS pige_interets_agence (
  id serial PRIMARY KEY,
  bien_id integer NOT NULL REFERENCES pige_biens(bien_id) ON DELETE CASCADE,
  compte_id integer,                             -- l'abonné intéressé (ses coordonnées → l'agence)
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_pige_interets_bien ON pige_interets_agence (bien_id);

-- radar_releves : FLUX-1 (F3.2) — RELEVÉ QUOTIDIEN des compteurs cumulés du Radar (un job de fin de
-- journée écrit la photo du jour). La courbe dans le temps se lit d'ici — elle COMMENCE au jour du
-- déploiement (première ligne), aucune reconstruction rétroactive inventée. Idempotent sur le jour.
CREATE TABLE IF NOT EXISTS radar_releves (
  jour date PRIMARY KEY,
  annonces integer NOT NULL DEFAULT 0,          -- occurrences portail collectées (cumul)
  rattachees integer NOT NULL DEFAULT 0,        -- biens rattachés à une parcelle (cumul)
  paires integer NOT NULL DEFAULT 0,            -- paires annonce ↔ vente DVF rapprochées (cumul)
  communes integer NOT NULL DEFAULT 0,          -- communes couvertes (distinct)
  types integer NOT NULL DEFAULT 0,             -- types de bien couverts (distinct)
  created_at timestamptz NOT NULL DEFAULT now()
);

-- pige_depots : chaque fichier HTML déposé, ARCHIVÉ tel quel (hash) + date de dépôt (traçabilité source).
CREATE TABLE IF NOT EXISTS pige_depots (
  id serial PRIMARY KEY,
  nom_fichier text,
  hash varchar(64) NOT NULL,                     -- sha256 du fichier (idempotence de l'archivage)
  chemin_archive text NOT NULL,                  -- répertoire PRIVÉ, jamais servi par le web
  nb_annonces integer,
  nb_nouvelles integer,
  nb_maj integer,
  nb_a_qualifier integer,
  date_depot timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_pige_depots_date ON pige_depots (date_depot);

-- ═══ RADAR-AUTO-1 — capture automatique par l'extension (le navigateur de Vic, à rythme humain) ═══
-- `last_seen_at` = dernière fois qu'une annonce a été VUE dans une page capturée (nouvelle ou re-vue).
-- Base du cycle de vie automatisé (Lot C) : « non vue depuis 8 jours → à confirmer ». Distinct de
-- date_derniere_confirmation (qui bouge aussi sur un geste admin léger) : last_seen_at ne bouge QUE
-- sur une vue réelle dans une capture/dépôt.
ALTER TABLE pige_biens ADD COLUMN IF NOT EXISTS last_seen_at timestamptz;
CREATE INDEX IF NOT EXISTS ix_pige_biens_last_seen ON pige_biens (last_seen_at);

-- pige_passes : une PASSE de l'extension (nouvelles | relecture | confirmation) = un lot de pages
-- portant le même captured_at. On agrège les compteurs au fil des pages ; le journal (event_log) porte
-- UNE ligne par passe, rafraîchie à chaque page (journaliser_passe). Idempotent sur (passe, captured_at).
CREATE TABLE IF NOT EXISTS pige_passes (
  id serial PRIMARY KEY,
  passe varchar(14) NOT NULL,                    -- nouvelles | relecture | confirmation
  captured_at timestamptz NOT NULL,              -- horodatage du soir (le même pour toutes les pages)
  n_pages integer NOT NULL DEFAULT 0,
  n_nouvelles integer NOT NULL DEFAULT 0,
  n_maj integer NOT NULL DEFAULT 0,
  n_prix_modifies integer NOT NULL DEFAULT 0,    -- baisses + hausses constatées dans la passe
  n_supprimees integer NOT NULL DEFAULT 0,       -- verdicts « supprimee » (passe confirmation)
  n_hors_perimetre integer NOT NULL DEFAULT 0,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_pige_passes ON pige_passes (passe, captured_at);
-- RADAR-FIX-2 (Lot A) — PROVENANCE du déclenchement : « auto » (l'alarme du soir, sans clic) |
-- « manuel » (bouton « Capturer maintenant ») | « test » (recette +2 min). Le défaut historique est
-- « auto » : l'ancienne audit ne pouvait PAS distinguer une capture de l'alarme d'un clic — ce champ
-- grave la signature que l'audit RADAR-ETAT-1 cherchait dans les données.
ALTER TABLE pige_passes ADD COLUMN IF NOT EXISTS source varchar(8) NOT NULL DEFAULT 'auto';
-- RADAR-FIX-3 — une page BLOQUÉE (DataDome/captcha), VIDE ou ILLISIBLE ne prouve RIEN : elle ne
-- retire aucun bien et se compte À PART. `n_non_verifiees` = liens ouverts dont le verdict n'est ni
-- « présente » ni un retrait PROUVÉ (preuve positive exigée). Sépare « on n'a pas pu voir » de
-- « l'annonce est partie » — la confusion des deux a causé 60 fausses suppressions le 28/10.
ALTER TABLE pige_passes ADD COLUMN IF NOT EXISTS n_non_verifiees integer NOT NULL DEFAULT 0;
"""


def ensure_tables(engine: Engine) -> None:
    """Crée le schéma `pige_*` (idempotent). Split FIX-GB-011 (jamais de `split(';')` naïf)."""
    from ..db import sql_statements
    with engine.begin() as c:
        for stmt in sql_statements(DDL):
            if stmt.strip():
                c.execute(text(stmt))
        ensure_idempotence(c)


def ensure_idempotence(c) -> None:
    """ORF-09 (FIX-ORFEVRE-1) — la dédup du dépôt Radar était DÉCORATIVE (colonnes remplies, jamais
    vérifiées) : état réel constaté = 19 lignes `pige_depots` pour le MÊME hash de fichier, 31 couples
    (dedup, jour) dupliqués dans `event_log` (jusqu'à ×19). On grave l'unicité EN BASE (clé naturelle :
    hash du fichier côté dépôts, dedup + jour Réunion côté journal). Auto-réparant : les doublons
    existants sont résorbés (plus ancienne ligne conservée) UNE FOIS, avant la pose de l'index."""
    # dépôts : un fichier (hash sha256) = UNE ligne. hash = '' (dépôt non archivé) exclu de l'unicité.
    if c.execute(text("SELECT to_regclass('uq_pige_depots_hash')")).scalar() is None:
        c.execute(text("DELETE FROM pige_depots a USING pige_depots b "
                       "WHERE a.hash = b.hash AND a.hash <> '' AND a.id > b.id"))
        c.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS uq_pige_depots_hash "
                       "ON pige_depots (hash) WHERE hash <> ''"))
    # journal : un événement Radar (dedup) par JOUR Réunion. Index PARTIEL (kinds pige seulement) —
    # les autres producteurs d'event_log gardent leur sémantique. Posé ici ET par api/events
    # (ensure_tables) : le premier passé gagne, l'autre est no-op.
    if (c.execute(text("SELECT to_regclass('event_log')")).scalar() is not None
            and c.execute(text("SELECT 1 FROM information_schema.columns WHERE table_name = 'event_log'"
                               " AND column_name = 'dedup'")).first()
            and c.execute(text("SELECT to_regclass('uq_event_log_pige_jour')")).scalar() is None):
        c.execute(text(
            "DELETE FROM event_log a USING event_log b "
            "WHERE a.dedup LIKE 'pige:%' AND b.dedup = a.dedup "
            "AND timezone('Indian/Reunion', a.ts)::date = timezone('Indian/Reunion', b.ts)::date "
            "AND a.id > b.id"))
        c.execute(text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_event_log_pige_jour ON event_log "
            "(dedup, (timezone('Indian/Reunion', ts)::date)) WHERE dedup LIKE 'pige:%'"))


def journaliser(db: Session, kind: str, titre: str, *, detail: str | None = None,
                idu: str | None = None, lien: str | None = None,
                compte_id: int | None = None, dedup: str | None = None) -> int:
    """Écrit un ÉVÉNEMENT de domaine Radar dans l'event_log unifié (insert direct — ce sont des faits
    de domaine, pas des notifications client ; la livraison cloche/mail au client passe par la veille,
    lot P4). `compte_id` NULL = flux pilote/admin (le rituel de Vic). `kind` ∈ EVENEMENTS.

    ORF-09 (FIX-ORFEVRE-1) — la clé `dedup` est désormais TENUE par la base (index unique partiel
    `uq_event_log_pige_jour` : un événement par dedup et par jour Réunion) : l'insert fait
    ON CONFLICT DO NOTHING et retourne 0 quand l'événement du jour existe déjà (rejeu = 0)."""
    assert kind in EVENEMENTS, f"événement Radar non déclaré : {kind!r}"
    return db.execute(text(
        "INSERT INTO event_log (kind, titre, detail, idu, lien, compte_id, source, dedup) "
        "VALUES (:k, :t, :d, :i, :l, :c, 'Radar', :dd) "
        "ON CONFLICT (dedup, (timezone('Indian/Reunion', ts)::date)) WHERE dedup LIKE 'pige:%' "
        "DO NOTHING RETURNING id"),
        {"k": kind, "t": titre, "d": detail, "i": idu, "l": lien, "c": compte_id, "dd": dedup}
    ).scalar() or 0


def journaliser_passe(db: Session, passe: str, titre: str, detail: str, dedup: str) -> int:
    """RADAR-AUTO-1 — UNE ligne de journal par PASSE (nouvelles/relecture/confirmation), RAFRAÎCHIE à
    chaque page reçue plutôt que dupliquée : l'event_log n'a pas de contrainte unique sur `dedup`, donc
    on UPDATE la ligne existante (même clé) sinon on INSERT. Le titre/detail portent les cumuls courants
    de la passe. `kind` = EV_CAPTURE."""
    assert EV_CAPTURE in EVENEMENTS
    n = db.execute(text(
        "UPDATE event_log SET titre = :t, detail = :d, ts = now() WHERE dedup = :dd"),
        {"t": titre, "d": detail, "dd": dedup}).rowcount
    if n:
        return 0
    return db.execute(text(
        "INSERT INTO event_log (kind, titre, detail, source, dedup) "
        "VALUES (:k, :t, :d, 'Radar', :dd) RETURNING id"),
        {"k": EV_CAPTURE, "t": titre, "d": detail, "dd": dedup}).scalar() or 0


def enregistrer_fraicheur(db: Session) -> str | None:
    """RADAR D4 — pose la fraîcheur du Radar au registre des sources = date de DERNIÈRE COLLECTE
    (`max(date_saisie)` de pige_annonces), JAMAIS une date de run. No-op si la source n'est pas au
    catalogue. Retourne la date posée (ISO) ou None si aucune collecte."""
    d = db.execute(text("SELECT max(date_saisie) FROM pige_annonces")).scalar()
    if d is not None:
        db.execute(text("UPDATE data_sources SET last_sync_at = :d "
                        "WHERE name = 'Radar (pige d''annonces)'"), {"d": d})
    return d.isoformat() if d is not None else None
