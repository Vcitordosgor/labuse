-- EPF-1 (étape 2) — fiches d'acquisitions EPF Réunion (millésime 2021) + couche « Foncier EPF Réunion ».
-- Schéma ADDITIF IDEMPOTENT (CREATE … IF NOT EXISTS). Rejouable. Aucune donnée EPF de propriété n'est
-- copiée ici : la table ne porte QUE les fiches 2021 (figées). La « propriété actuelle » (statut A) se
-- lit EN DIRECT dans parcelle_personne_morale (vue v_foncier_epf ci-dessous), pour suivre les millésimes.
-- Le chargeur (src/labuse/ingestion/epf_reunion.py) pose le même DDL — cette migration est la forme
-- canonique en production. NB 13/12/2026 : le filtre `pm.droit_code = 'P'` de la vue ci-dessous suppose
-- la colonne droit_code, absente de la prod ; le chargeur ne le pose QUE si la colonne existe (_ddl_vue). Appliquée manuellement (psql) ou via `labuse schema-heal` (ensure_tables).

CREATE TABLE IF NOT EXISTS epf_portages (
  idu                 varchar(14)  NOT NULL,                 -- parcelle cadastrale ACTUELLE rattachée
  convention          varchar(16)  NOT NULL,                 -- n° de convention EPF (ex. « 22 03 12 »)
  insee               varchar(5),
  commune             varchar(64),
  lieu_dit            text,
  statut_fiche        varchar(12)  NOT NULL,                 -- 'en_portage' | 'retrocede' (selon la fiche 2021)
  date_acquisition    date,
  annee_acquisition   integer,
  date_retrocession   date,                                  -- NULL si la fiche ne donne pas de date
  annee_retrocession  integer,
  destination         text,
  programme           text,
  repreneur           text,                                  -- repreneur PRÉVU par la fiche
  avancement          text,
  ref_cadastrale_brute text,
  partie              boolean      NOT NULL DEFAULT false,   -- parcelle « partie » signalée par la fiche
  source_pdf          varchar(48),
  millesime           varchar(8)   NOT NULL DEFAULT '2021',
  updated_at          timestamptz  NOT NULL DEFAULT now(),
  PRIMARY KEY (idu, convention)
);
CREATE INDEX IF NOT EXISTS epf_portages_idu_idx ON epf_portages (idu);
CREATE INDEX IF NOT EXISTS epf_portages_statut_idx ON epf_portages (statut_fiche);
COMMENT ON TABLE epf_portages IS
  'EPF Réunion — fiches d''acquisitions (millésime 2021). Une ligne par parcelle actuelle rattachée à une fiche. Figé ; la propriété actuelle se lit en direct dans parcelle_personne_morale.';

-- Couche « Foncier EPF Réunion », deux états, servie par le tuyau unique (déclaration
-- declarations/couches/tuyau_hors_registre.yaml, source: { table: v_foncier_epf }).
--   · propriete_actuelle : parcelles dont le PROPRIÉTAIRE ACTUEL est l'EPF (SIREN 444704977, droit P) —
--     LECTURE EN DIRECT de parcelle_personne_morale (jamais copiée) ;
--   · ancien_portage     : parcelles d'une fiche EPF qui N'APPARTIENNENT PLUS à l'EPF aujourd'hui.
-- L'anomalie (fiche « rétrocédé » mais encore EPF) tombe naturellement en propriete_actuelle (elle EST
-- propriété EPF) et JAMAIS en ancien_portage.
CREATE OR REPLACE VIEW v_foncier_epf AS
  SELECT p.geom_2975,
         'propriete_actuelle'::text AS statut,
         p.commune,
         (p.commune || ' · ' || p.section || ' ' || p.numero) AS libelle
  FROM parcels p
  WHERE EXISTS (SELECT 1 FROM parcelle_personne_morale pm
                WHERE pm.idu = p.idu AND pm.siren = '444704977' AND pm.droit_code = 'P')
  UNION ALL
  SELECT p.geom_2975,
         'ancien_portage'::text AS statut,
         p.commune,
         (p.commune || ' · ' || p.section || ' ' || p.numero) AS libelle
  FROM parcels p
  JOIN epf_portages e ON e.idu = p.idu
  WHERE NOT EXISTS (SELECT 1 FROM parcelle_personne_morale pm
                    WHERE pm.idu = p.idu AND pm.siren = '444704977' AND pm.droit_code = 'P');

-- Production : aligner le propriétaire du rôle applicatif (le rôle 'labuse' n'existe qu'en prod ;
-- en local le chargeur crée la table sans changer de propriétaire).
DO $$ BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'labuse') THEN
    EXECUTE 'ALTER TABLE epf_portages OWNER TO labuse';
    EXECUTE 'ALTER VIEW v_foncier_epf OWNER TO labuse';
  END IF;
END $$;
