-- Étape A (accord Vic 09/12) : scores des runs NON servis. Registres *_runs conservés.
\timing on
SET statement_timeout = '45min';
SELECT 'avant', run_label, count(*) FROM score_labuse GROUP BY 2 ORDER BY 2;
SELECT 'avant', run_id, count(*) FROM parcel_p_score_v2 GROUP BY 2 ORDER BY 2;
BEGIN;
DELETE FROM score_labuse WHERE run_label = 'q_v19';
DELETE FROM parcel_p_score_v2 WHERE run_id IN ('q_v19','q_v21');
-- garde : le run servi q_v20 reste entier
DO $$ BEGIN
  IF (SELECT count(*) FROM score_labuse WHERE run_label='q_v20') <> 433229
  OR (SELECT count(*) FROM parcel_p_score_v2 WHERE run_id='q_v20') <> 433229
  THEN RAISE EXCEPTION 'run servi q_v20 touché'; END IF; END $$;
COMMIT;
VACUUM (ANALYZE) score_labuse;
VACUUM (ANALYZE) parcel_p_score_v2;
SELECT 'apres', run_label, count(*) FROM score_labuse GROUP BY 2 ORDER BY 2;
SELECT 'apres', run_id, count(*) FROM parcel_p_score_v2 GROUP BY 2 ORDER BY 2;
