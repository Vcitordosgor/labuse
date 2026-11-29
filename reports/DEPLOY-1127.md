# DEPLOY-1127 — 27 novembre 2026

Déploiement CODE SEUL terminé depuis le Mac avec `deploy/scripts/deploy_app.sh labuse-vps`, sans push GitHub. Révision servie : `deploy:621b76be4d19`. Redémarrage à 10:54:06 Réunion ; readyz vert après 31 secondes. Préchauffage terminé à 11:01:19, code 0. Dernière vérification à 11:08:38 : ready=true. Aucun rollback de cette reprise.

Les hashes de served_manifest.json et served_run.txt sont inchangés (contrôle OK) : classement q_v20 préservé. LABUSE_CALCUL_NUIT_PROMEUT=0. Les crons gelés sont préservés par le script. Aucune phase Sitadel, pc_caducs, PLU ou bascule propriétaires lancée sur cette reprise. Les données de fond restent celles de production. Aucun remplacement des données clients depuis le Mac.

## Fumées navigateur

- Fiche 97415000DP0016 : ouverte, 3 pièges et risques, 1 961 m² de SDP restante.
- Fiche 97411000AB0006 : ouverte, 6 pièges et risques, 2 468 m² de SDP restante.
- Les Trois-Bassins : fiche ouverte, 5 341 parcelles, 7 221 habitants, 46 permis/an.
- PLU : écran limité au titre, sans liste des communes après deux ouvertures. Saint-Joseph U3ar non validé ; anomalie à diagnostiquer, sans attribution certaine aux anciennes données.
- Permis : accueil fonctionnel, 51 062 autorisations datées ; Les Avirons 929, filtre dormant 0. Réserve sur ce résultat, données non reconstruites ; filtre caducs non validé séparément.
- Scan patrimoine Saint-Pierre : 329 opérations, 1 412 logements, distinction propriétaire cadastral/pétitionnaire affichée. Millésime 2026 non basculé.
- Assemblage CP1639 + CP1640 : contiguïté 132 m ; AU3st fermée exclue ; aucun bilan financier retenu.
- Bilan DP0016 : éditeur chargé, 45 postes, programme à renseigner. Export PDF non exécuté.
- Étude Saint-Leu, Taxe d’aménagement, Copilote : non testés.

Arrêt des fumées supplémentaires à la demande explicite de l’utilisateur (crédits limités). La validation fonctionnelle complète n’est pas revendiquée.

## Copies conservées sur le serveur

Filet code/environnement de retour arrière : `/opt/labuse/deploy-1127-filet` (app, venv, cron, unités systemd, schéma initial et empreintes des pointeurs servis).

Copies de tables créées avant cette reprise, suffixe `_bak_1127_r3`, comptes vérifiés : source_veille 107 ; data_sources 130 ; bilan_params 12 ; notif_prefs 5 ; event_log 10054 ; veilles 9 ; match_profiles 2 ; api_keys 1 ; pige_depots 556 ; fiche_cache 236 ; comparateur_raw_cache 28 ; commune_contexte_cache 24 ; job_runs 19523 ; via_permits_geo 39294.

Copies avant fumées, suffixe `_bak_1127_fumees`, comptes vérifiés : utilisateurs 26 ; sessions_auth 101 ; consultation_log 1804 ; usage_compteurs 212 ; usage_events 2158 ; etude_revisions 3 ; documents_generes 30 ; copilote_conversations 12 ; copilote_messages 30 ; copilote_telemetrie 288 ; ia_ask_quota 26 ; ia_log 5990 ; ia_cache 22. Les anciennes copies `_bak_1127`, `_bak_1127_r2` et `_bak_1127_permis` restent conservées.

## Reste à faire, sur mandat ultérieur

Réparer/vérifier la sauvegarde complète ; diagnostiquer PLU ; reprendre les fumées manquantes ; exécuter séparément les migrations et phases de données du plan autorisées ultérieurement. Aucun push ni commit effectué. Le script local contient les corrections de chargement de l’environnement, de conservation des crons gelés et d’attente readyz jusqu’à huit minutes ; elles ont été utilisées pour ce déploiement.
