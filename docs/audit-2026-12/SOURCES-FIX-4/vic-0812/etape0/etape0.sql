\set ON_ERROR_STOP 1
\pset footer off
BEGIN;
SET LOCAL statement_timeout = '300s';
SET LOCAL lock_timeout = '30s';
\echo == bande par commune AVANT (m², union par commune)
SELECT commune, round(ST_Area(ST_Union(geom_2975))) FROM spatial_layers
 WHERE kind='trait_de_cote' AND subtype IN ('bande_courte','bande_longue') GROUP BY 1 ORDER BY 1;
\if :reel
CREATE TABLE :bak AS SELECT * FROM spatial_layers WHERE kind = 'trait_de_cote';
SELECT count(*) AS sauvegarde FROM :bak;
\endif
UPDATE spatial_layers SET subtype = 'inec_' || subtype
 WHERE kind = 'trait_de_cote' AND attrs->>'src' LIKE 'GéoLittoral/Cerema — INEC%'
   AND subtype NOT LIKE 'inec\_%';
INSERT INTO spatial_layers (kind, subtype, name, geom, attrs, data_source_id, commune)
  SELECT kind, subtype, name, geom, attrs, data_source_id, commune FROM sourcesfix4_bande_2018;
UPDATE data_sources SET last_sync_at = now() WHERE id = 28;
\echo == sous-types APRÈS
SELECT subtype, count(*), count(geom_2975) FROM spatial_layers WHERE kind='trait_de_cote' GROUP BY 1 ORDER BY 1;
\echo == bande par commune APRÈS
SELECT commune, round(ST_Area(ST_Union(geom_2975))) FROM spatial_layers
 WHERE kind='trait_de_cote' AND subtype IN ('bande_courte','bande_longue') GROUP BY 1 ORDER BY 1;
SELECT round(sum(a)) AS bande_totale_m2 FROM (SELECT ST_Area(ST_Union(geom_2975)) a FROM spatial_layers
 WHERE kind='trait_de_cote' AND subtype IN ('bande_courte','bande_longue') GROUP BY commune) x;
\if :reel
COMMIT;
\else
ROLLBACK;
\endif
