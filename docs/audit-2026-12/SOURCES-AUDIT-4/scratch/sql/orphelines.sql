SET statement_timeout='120s';
SET default_transaction_read_only = on;
DO $$ DECLARE t text; n bigint; BEGIN
FOR t IN SELECT unnest(ARRAY['parcel_bati_emprise','parcel_bati_emprise_meta','parcel_emprise_bdtopo','parcel_viabilisation_meta','parcelle_pm_droit','plu_couverture','plu_layer_archive','plu_recalibrage','plu_veille_etat','etude_revisions','parcel_scenario_v2_runs','estimer3_precision','estimer_precision_calibration','commune_exposition_cache','communes_contours','agent_runs','agent_sources','fraicheur_controle_nuit','mvt_overlays','conso_baseline_commune','cadastre_historique','mobpro_commune','anc_office_eau_commune']) LOOP
  IF to_regclass(t) IS NULL THEN RAISE INFO 'CNT|%|ABSENTE', t;
  ELSE BEGIN EXECUTE format('SELECT count(*) FROM %I', t) INTO n; RAISE INFO 'CNT|%|%', t, n;
       EXCEPTION WHEN insufficient_privilege THEN RAISE INFO 'CNT|%|NON VÉRIFIÉ (permission refusée au rôle de service)', t; END; END IF;
END LOOP; END $$;
