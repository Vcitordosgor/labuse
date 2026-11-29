# DEPLOY-1127 — inventaire et plan soumis à autorisation

Phase 0 du 27 novembre 2026, heure Réunion. Aucune écriture de production exécutée. Seul ce rapport local est créé. Aucun test, commit, push, déploiement ou redémarrage exécuté pendant cette phase.

## État constaté et limites

- Mac sur `main`, HEAD `621b76be4d193c8a3b872f63450677de61adab1a`, arbre propre avant ce rapport. Diff depuis la production de 722 fichiers, 62 136 ajouts et 4 749 suppressions.
- Marqueur prod `a5d53dae32dfc115311e7f1790eec6381d6f7966`, daté du 21 novembre. Manifeste servi `scoring_run=q_v20`, `mvt_run=q_v20`, `cascade_run=q_v19_sources`, `division_run=q_v19`, résiduel 19. `LABUSE_CALCUL_NUIT_PROMEUT=0` lu dans l'environnement.
- `/readyz` local VPS sur 8000 répond `ready=true`, contrôle du 27/11 à 10 h 17 Réunion. Ce contrôle ne vaut pas fumée métier publique.
- Disque VPS 96 Go, 86 Go occupés, 11 Go disponibles, 90 %. Base PostgreSQL 47 Go. Mac 3,4 Go libres, 99 % occupés.
- Dernier dump trouvé `/var/backups/labuse/labuse-labuse-20261122-092713.dump`, 6 565 201 573 octets, terminé le 22/11 à 09 h 45. Copie hebdomadaire présente du même dump. Catalogue `pg_restore --list` lisible. Contenu et restauration complète non vérifiés.
- Cinq sauvegardes quotidiennes du 22 au 26 novembre ont échoué après environ 361 secondes. Dernier succès du 22/11 à 09 h 27, durée 1 095,8 s. Cause exacte des échecs non établie. Une limite de durée est une hypothèse à vérifier.
- Timer `labuse-exonerations` déjà installé et actif toutes les 15 minutes. Dernier service terminé avec `Result=success`, `ExecMainStatus=0`.

## Conditions bloquant une autorisation globale

1. Sauvegarde récente et restauration vérifiée manquantes. La marge disque doit être chiffrée pour dump, staging, WAL et retour arrière. Un dump de 47 Go restauré ne tient pas dans les 11 Go libres du VPS ni dans les 3,4 Go du Mac.
2. `deploy_app.sh` n'est pas conforme en l'état à l'obligation de sourcer l'environnement avant chaque CLI. Les appels `jobs selftest`, `jobs crontab` et sa vérification doivent être adaptés dans une phase de préparation autorisée. Le script modifie les crons, active le timer fiscal, purge `fiche_cache`, redémarre l'app et préchauffe automatiquement. Il supprime aussi d'anciens filets app/venv. Ces effets exigent une autorisation explicite et un filet qui ne soit pas éliminé par cette rotation.
3. L'ordre « code, puis migrations » doit assurer la compatibilité avant le redémarrage inclus dans le script. Les colonnes PLU manquent en production. Préparer les ajouts rétrocompatibles avant redémarrage ou adapter le script pour séparer livraison et activation, après accord.
4. Les migrations d'alertes joignent actuellement le seul numéro du permis. Après réimport multi-type, examiner les collisions avant toute mise à jour pour éviter une association ambiguë. La migration SQL FIX-12 ne comprend pas l'annotation FIX-13 des permis annulés.
5. Les tests des fusions précédentes ne constituent pas une validation verte complète. Le hook intégral et les tests `reel` restent à lancer après accord, dans un environnement isolé avec capacité disque suffisante.
6. L'inventaire ci-dessous compare 59 tables sélectionnées dans les domaines concernés. Il ne constitue pas encore une analyse exhaustive des effets indirects des 722 fichiers. Les contraintes, vues, fonctions et droits n'ont pas tous été comparés. Les copies de fonds et leurs commandes définitives restent bloquées tant que cette analyse et les empreintes de contenu n'ont pas établi les différences à livrer.

## Sources examinées

`docs/audit-2026-11/outil-scan-fix-1/BASCULE-PROD.md`, les quatre migrations de `deploy/migrations/`, le compte-rendu Permis FIX-13 et FIX-16 et les preuves FIX-14/FIX-15, `ingestion/_rebuild.py`, les comptes-rendus PLU FIX-10, 11, 12, 13 et 15 avec le solde faisant référence à la mesure FIX-14, les comptes-rendus Communes et `veille_plu.py`, les unités fiscales, `deploy_app.sh`, `backup_postgres.sh`, `scripts/git-hooks/pre-push`. Le compte-rendu autonome PLU FIX-14 n'a pas été trouvé au chemin attendu.

## Comparaison des tables

Comptages exacts via SELECT protégés par `default_transaction_read_only=on` et timeout, effectués successivement. Ils ne constituent pas un instantané simultané des deux bases. Schéma comparé sur noms, types, nullabilité et valeurs par défaut des colonnes. Une égalité de compte ne prouve pas une égalité de contenu. La classe COPIE désigne une source admissible, jamais une autorisation de remplacement intégral.

| Table | Mac | Prod | Classe proposée | Écart colonnes |
|---|---:|---:|---|---|
| sitadel_permits | 51976 | 51063 | RECALCUL EN PROD | identiques |
| pc_caducs | 4459 | 4808 | RECALCUL EN PROD | + Mac base_legale, date_autorisation, echeance ; + prod  |
| via_permits_geo | 50719 | 39294 | RECALCUL EN PROD | + Mac acte_id, type ; + prod  |
| m10_permit_delais | 51125 | 51075 | CODE SEUL — préserver | identiques |
| fraicheur_etat | 8 | 14 | RECALCUL EN PROD | identiques |
| plu_reglement_extrait | 3378 | 3539 | COPIE DEPUIS LE MAC — conditionnelle | + Mac pdf_url, page_debut, page_fin, page_map, livret, secteurs, dossier, modif_note ; + prod  |
| spatial_layers | 1931186 | 1962295 | COPIE DEPUIS LE MAC — conditionnelle | identiques |
| parcels | 434582 | 434582 | COPIE DEPUIS LE MAC — conditionnelle | ordre différent, mêmes définitions |
| parcel_zone_plu | 430320 | 430320 | COPIE DEPUIS LE MAC — conditionnelle | identiques |
| parcel_zone_plu_version | 1 | 1 | COPIE DEPUIS LE MAC — conditionnelle | identiques |
| parcelle_personne_morale | 82701 | 84045 | COPIE DEPUIS LE MAC — conditionnelle | identiques |
| parcelle_pm_droit | absente | absente | COPIE DEPUIS LE MAC — conditionnelle | identiques |
| pm_proprietaires_millesimes | 461570 | 544271 | COPIE DEPUIS LE MAC — conditionnelle | identiques |
| parcel_blocs | 11222 | 11225 | RECALCUL EN PROD | ordre différent, mêmes définitions |
| parcel_bloc_membres | 59870 | 59835 | RECALCUL EN PROD | identiques |
| bodacc_depots | 14078 | 14078 | RECALCUL EN PROD | identiques |
| bodacc_procedures | 674 | 691 | RECALCUL EN PROD | identiques |
| bodacc_annonces_owner | 1418 | 1418 | RECALCUL EN PROD | identiques |
| dpe_records | 1123 | 1126 | RECALCUL EN PROD | identiques |
| sirene_etablissements | 155505 | 160221 | RECALCUL EN PROD | ordre différent, mêmes définitions |
| dvf_mutations | 31171 | 31079 | RECALCUL EN PROD | identiques |
| dvf_mutation_detail | 55016 | 57872 | RECALCUL EN PROD | identiques |
| dvf_mutations_parcelle | 102551 | 107385 | RECALCUL EN PROD | identiques |
| dvf_mutations_histo | 110477 | 110477 | RECALCUL EN PROD | identiques |
| dvf_secteur_medianes | 2354 | 2375 | RECALCUL EN PROD | identiques |
| dvf_prix_sortie_neuf | 12 | 12 | RECALCUL EN PROD | + Mac  ; + prod millesime_dvf |
| defisc_fenetres | 1166 | 1194 | RECALCUL EN PROD | identiques |
| plu_veille_etat | 24 | 24 | CODE SEUL — préserver | ordre différent, mêmes définitions |
| taxe_amenagement_taux | 24 | 24 | CODE SEUL — préserver | identiques |
| taxe_amenagement_secteur | 10465 | 10465 | CODE SEUL — préserver | identiques |
| territoire_fiscal_commune | 24 | 24 | CODE SEUL — préserver | identiques |
| fiche_cache | 0 | 236 | RECALCUL EN PROD | identiques |
| comparateur_raw_cache | 0 | 28 | RECALCUL EN PROD | identiques |
| commune_contexte_cache | 0 | 24 | RECALCUL EN PROD | identiques |
| mvt_tile_cache | 2103 | 1230 | RECALCUL EN PROD | identiques |
| data_sources | 129 | 130 | RECALCUL EN PROD | ordre différent, mêmes définitions |
| alertes | 9061 | 8590 | CLIENT — migration ciblée à autoriser | identiques |
| event_log | 2359 | 10054 | CLIENT | identiques |
| comptes | 88 | 30 | CLIENT | identiques |
| projets | 10 | 74 | CLIENT | identiques |
| projet_parcelles | 1013 | 8559 | CLIENT | identiques |
| copilote_conversations | 557 | 12 | CLIENT | identiques |
| copilote_messages | 1410 | 30 | CLIENT | identiques |
| etude_revisions | 22 | 3 | CLIENT | identiques |
| pipeline_entries | 231 | 63 | CLIENT | identiques |
| watched_parcels | 15 | 12 | CLIENT | identiques |
| watch_zones | 3 | 3 | CLIENT | identiques |
| notif_prefs | 3 | 5 | CLIENT | identiques |
| sessions_auth | 3 | 100 | CLIENT | identiques |
| p_score_v2_runs | 5 | 7 | CODE SEUL — préserver | identiques |
| parcel_p_score_v2 | 1299687 | 1299687 | CODE SEUL — préserver | ordre différent, mêmes définitions |
| score_labuse | 866458 | 1299687 | CODE SEUL — préserver | identiques |
| etablissement_parcelle | 128596 | 133160 | RECALCUL EN PROD | identiques |
| rnic_coproprietes | 2220 | 2358 | RECALCUL EN PROD | identiques |
| parcel_amenites | 431663 | 434582 | RECALCUL EN PROD | identiques |
| dfi_filiation | 409623 | 414304 | RECALCUL EN PROD | identiques |
| trafic_rn | 692 | 1429 | RECALCUL EN PROD | identiques |
| spatial_layers_sub | 1548768 | 1555853 | COPIE DEPUIS LE MAC — conditionnelle | identiques |
| parcel_couche_intersection | 1607877 | 1607904 | COPIE DEPUIS LE MAC — conditionnelle | identiques |


### Migrations et particularités

- `sitadel_permits` — MIGRATION d'unicité requise. Prod possède `uq_sitadel_permit(permit_id)` et aucun index unique numéro+type. `ensure_indexes` supprime l'ancien index, déduplique et crée `(permit_id,type)`. Sauvegarder et mesurer les doublons avant cette mutation. L'index demandé `ix_sitadel_permits_date` existe déjà avec définition btree sur `date`.
- `sitadel_permits` — aucun trigger utilisateur présent. Le DROP du trigger m10 est donc actuellement un no-op. Le trigger de voisinage est également absent, alors que le runbook supposait sa conservation. Réparer via le constructeur versionné après revue.
- `pc_caducs` — trois colonnes nouvelles, `base_legale`, `date_autorisation`, `echeance`. Recalcul source Sitadel avec le nouveau moteur et sa protection contre remplacement par une shadow vide. Ne jamais utiliser `allow_empty=True` pour contourner un échec.
- `via_permits_geo` — colonnes `acte_id`, `type` manquantes en prod, à préparer et reconstruire avec `ensure_via_permits_geo`.
- `plu_reglement_extrait` — huit colonnes manquantes en prod, listées ci-dessus. Corpus Mac de 3 378 extraits contre 3 539 en prod. Réingestion dépend des PDF exacts et de la concordance des dépôts GPU. Ne pas mélanger copie du corpus et réingestion sans choisir une procédure unique validée.
- `dvf_prix_sortie_neuf` — la colonne `millesime_dvf` existe en prod et manque au Mac. Une copie de schéma local ferait régresser la production.
- `pm_proprietaires_millesimes` — prod contient 2019 à 2025, dont 82 701 lignes pour 2025. Aucune ligne 2026 constatée. La base Mac commune ne représente donc pas automatiquement la source de bascule 2026 validée du worktree Scan. Identifier et vérifier les données 2026 avant copie.
- `veille_plu` est une configuration YAML livrée avec le code. `plu_veille_etat` est un état de suivi propre à la prod à conserver.
- Fiscalité DELTA écrit `/var/lib/labuse-taxe/exonerations.json`, hors des trois tables fiscales existantes. Le service actif doit rester cohérent avec le code livré.
- `etude_revisions` est CLIENT. Les révisions anciennes restent stockées. Le code filtre la version moteur et recalcule si nécessaire.

## Crons

Gelés dans `/etc/cron.d/labuse` — `purge-runs`, `radar-cloche`, `digest`, `calcul-nuit`. Préserver exactement ce gel après génération du crontab.

Actifs — sonde-sources, fraicheur-nuit, plu-veille-nuit, agents-sources, filtres-sources, coherence-robinets, ingest-bodacc, ingest-sitadel, ingest-inpi-rne, ingest-dpe, ingest-sirene, sync-gpu, ingest-dvf, backup-postgres, pg-maintenance, healthcheck, sante-endpoints, copilote-purge, abuse-scan, purge-sessions, essai-fin-proche, verite-permanente, radar-cycle, radar-cycle-dvf, radar-cycle-mensuel, evaluer-suivis, detect-events, mail-queue-consommer, fiche-commune-cache, coherence-banc, estimer-banc-precision, verite-sources, signal-instantane, injection-nuit, restore-test, resume-matin, john-veille.

La sauvegarde quotidienne est planifiée à 13 h 30. Plusieurs tâches automatiques tournent entre 1 h et 5 h. Les fenêtres interdites s'appliquent à toutes les écritures de la mission. Ne pas démarrer une étape qui risque de dépasser dans une fenêtre interdite. Les crontabs d'autres utilisateurs et autres mécanismes de planification restent à inventorier avant d'affirmer l'absence de concurrence.

## Plan ordonné soumis à accord écrit

Les commandes ci-dessous sont des propositions, non exécutées. Chaque étape exige un accord distinct, une vérification immédiate et un arrêt sur erreur. Les durées sont des estimations hors téléchargement et charge concurrente. Aucun secret ne doit être passé littéralement en argument ou consigné dans la sortie.

### 1. Préparation et sauvegarde vérifiée — bloquée

Autoriser d'abord le diagnostic de la limite des sauvegardes, la préparation d'un support disposant de la place pour un dump récent et une restauration isolée, et l'adaptation locale du script de déploiement. Aucun nettoyage automatique de sauvegardes n'est proposé. `~/labuse-backups` reste hors périmètre.

Commande de sauvegarde directe proposée après dimensionnement et accord, depuis le Mac. Elle évite les exclusions implicites du script de sauvegarde historique et refuse d'écraser un fichier existant.

```sh
ssh labuse-vps 'sudo -u postgres bash -c '\''set -e; set -C; umask 077; pg_dump -Fc -d labuse > /var/backups/labuse/DEPLOY-1127-avant.dump'\'''
ssh labuse-vps 'sudo pg_restore --list /var/backups/labuse/DEPLOY-1127-avant.dump >/dev/null && sudo sha256sum /var/backups/labuse/DEPLOY-1127-avant.dump'
```

Bloquant à résoudre avant exécution — droits du répertoire pour postgres, volume réellement disponible, destination de restauration indépendante. La commande définitive de restauration ne peut pas être fixée sans cette destination. Estimation 20–60 min pour le dump, restauration à mesurer. Catalogue et SHA seuls ne suffisent pas à déclarer la sauvegarde vérifiée. Contrôler aussi présence et comptes des tables clients et des tables de classement dans la restauration. Retour arrière de cette phase limité aux fichiers nouvellement créés, sur accord.

### 2. Validation Mac et push — après accord

```sh
cd ~/Desktop/labuse-main
PYTHONPATH=src .venv/bin/python -m pytest -m reel -q -p no:cacheprovider
LABUSE_COHERENCE_HOOK=block git push github main
```

Le nom du remote GitHub doit être confirmé avant cette commande. Les tests `reel` doivent être exécutés sur une copie appropriée après audit de leurs écritures, car certains tests modifient la base dans une transaction et certains déclenchent des appels externes. Ne pas pointer indistinctement la base commune. Le hook pre-push lance secrets, tsc, vitest, tests unitaires et cohérence. Aucun contournement. Prévoir 30–120 min, dépendant des tests. Vérifier SHA distant exact et résultats complets. Un push ne modifie pas la prod et ne réclame pas de rollback prod.

### 3. Livraison et activation du code — bloquée par les adaptations listées

```sh
cd ~/Desktop/labuse-main
bash deploy/scripts/deploy_app.sh labuse-vps
```

15–30 min estimées. Cette commande est réservée à la version du script mise en conformité et approuvée. Faire un filet app/venv/frontend/configuration avant son lancement, avec emplacement et droits validés et hors rotation du script. Exclusions des deux fichiers served contrôlées avant envoi et SHA des fichiers comparés après. Vérifier /readyz plusieurs fois, marqueur SHA, quatre jobs gelés et valeur promotion=0. Le retour arrière doit restaurer le filet code/venv et unités/crons puis redémarrer le service. Les commandes exactes de ce rollback restent à préparer avec les chemins des filets après audit du mécanisme de rotation. Aucun rollback global de base ne doit effacer les nouveaux actes clients intervenus depuis le dump.

### 4. Migrations et recalculs Permis — après accord ciblé

Préparer les colonnes rétrocompatibles avant l'activation si le nouveau code les exige au démarrage. Pour la migration m10 déjà satisfaite, seule la vérification suffit. L'index de date est déjà présent, donc création inutile à l'état observé.

```sh
ssh labuse-vps 'sudo -u postgres psql -X -v ON_ERROR_STOP=1 -d labuse -f /opt/labuse/app/deploy/migrations/2026-11-25-drop-trg-m10-permit-delais-sync.sql'
```

Durée inférieure à une minute, vérifier absence de ce seul trigger. Retour arrière documenté dans le fichier SQL, sans le jouer automatiquement puisque le trigger était déjà absent avant mission.

Pour les Python applicatifs proposés ci-dessous, exécuter dans une session distante autorisée et préparer l'environnement exactement ainsi. Ne jamais afficher l'environnement chargé.

```sh
cd /opt/labuse/app
set -a; . /etc/labuse/labuse.env; set +a
export PYTHONDONTWRITEBYTECODE=1
```

Le shell doit tourner sous l'utilisateur applicatif avec droit de lecture de l'environnement. La commande d'ingestion suivante écrit Sitadel, la journalisation d'ingestion et les métadonnées de source. Le géocodage peut appeler des services externes.

```sh
/opt/labuse/venv/bin/python -c 'from labuse.ingestion.permits_sdes import run; print(run(refresh=False))'
/opt/labuse/venv/bin/python - <<'PY'
from labuse.db import session_scope
from labuse.faisabilite.viabilisation_build import ensure_via_permits_geo
from labuse.ingestion.pc_caducs import build_pc_caducs
with session_scope() as s:
    print(ensure_via_permits_geo(s, resync=True))
with session_scope() as s:
    print(build_pc_caducs(s))
PY
```

Estimation 15–60 min SDES, 1–10 min dérivés. Contrôler unicité `(permit_id,type)`, conservation des PC/DP homonymes, source non vide, `pc_caducs` non vide, cohérence avec un recompte indépendant et témoins DP0016/AM0036. Ne pas imposer le compte Mac de 4 459 à une source prod différente. Sauvegardes ciblées avant chaque étape, restauration des seules tables de source/dérivées et index affectés en cas d'échec, sans tables clients. La liste complète des écritures de la synchronisation voisinage doit encore être revue avant autorisation.

### 5. Alertes existantes — autorisation CLIENT distincte obligatoire

Le SQL FIX-12 est identifié mais son exécution reste bloquée par la jointure numéro seul et par le besoin de conservation des annotations FIX-13. Préparer une migration déterministe par numéro+type, avec sauvegarde des lignes cibles et mise à jour des seuls `label` et `payload` des alertes `permis_in_zone`. Conserver IDs, destinataires et états de lecture. Aucun appel aux émetteurs de notifications. Contrôler aucune modification d'`event_log`, de `mail_queue` et des autres alertes. Retour arrière par ID depuis la sauvegarde prod de ces colonnes. Durée indicative 1–5 min. La commande SQL versionnée actuelle ne doit pas être lancée aveuglément après le réimport.

### 6. Communes et flux quotidiens — calculs prod uniquement

Après chargement de l'environnement comme ci-dessus, recalcul direct des médianes sur les données DVF de production.

```sh
/opt/labuse/venv/bin/python - <<'PY'
from labuse.db import session_scope
from labuse.ingestion.dvf_marche import compute_medianes_secteur
with session_scope() as s:
    print(compute_medianes_secteur(s))
PY
```

5–20 min estimées. Vérifier qualification des actes entiers, périmètre des bornes, médianes et millésime, fiche Trois-Bassins et Bilan. Sauvegarde ciblée `dvf_secteur_medianes` puis restauration de cette seule table en cas d'écart. Config `veille_plu.yaml` livrée avec le code.

BODACC, DPE, SIRENE et DVF ne seront jamais recopiés depuis le Mac. Ne lancer leurs jobs globaux qu'après revue des effets annexes, car les wrappers peuvent alimenter dérivés, notifications et candidats. Le code modifié ne justifie pas à lui seul une réingestion générale de toutes ces sources. Commandes et périmètres de recalcul supplémentaires restent à établir avant approbation de ce lot.

### 7. Fonds PLU/cadastre/risques/propriétaires — copie sélective bloquée

Comparer contenu, millésime et emprise des sources avant de retenir une copie. Les totaux différents de `spatial_layers` ne permettent pas de décider un remplacement. Il faut copier dans des tables de staging isolées, avec colonnes explicites, contrôles de clés, SRID, validité géométrique, couverture et empreintes, puis bascule transactionnelle de chaque source. Aucun `pg_restore --clean` global. Aucune copie de `data_sources` en bloc. Les commandes COPY exactes dépendent de cette liste de sources et de colonnes encore à arrêter.

PLU offre une alternative de réingestion depuis les PDF préalablement validés et livrés, après préparation du schéma. Commande versionnée identifiée, après chargement de l'environnement.

```sh
LABUSE_PLU_PDF_DIR=/opt/labuse/app/data/plu_reglements PYTHONPATH=src /opt/labuse/venv/bin/python scripts/reingest_plu_outil_plu_fix_1.py --data-only
```

10–30 min estimées. Vérifier chaque commune et pièce active, pages et livret, notamment Saint-Joseph U3ar. Le script commet par commune, donc prévoir restauration de `plu_reglement_extrait` et des PDF ciblés si une étape échoue. Copier le corpus validé du Mac ou le réingérer en prod doit être arbitré explicitement, sans faire les deux par défaut. Les PDF sont exclus du déploiement standard et demandent un transfert approuvé séparé.

### 8. Bascule Scan 2026 — après accord spécifique

Le runbook décrit six tables persistantes et des commits intermédiaires. L'archive 2026 doit être vérifiée avant le flip. La procédure inclut BODACC en prod et reconstruira les blocs. Les anciennes valeurs restent récupérables par la sauvegarde numérotée du script.

```sh
/opt/labuse/venv/bin/python scripts/bascule_2026_labuse.py --db "$LABUSE_DATABASE_URL" --empreinte
/opt/labuse/venv/bin/python scripts/bascule_2026_labuse.py --db "$LABUSE_DATABASE_URL" --dry-run
```

La commande de bascule est `--go --confirme <identité retournée>`. La commande de rollback est `--rollback --sauvegarde <N> --confirme <identité retournée>`. Ces valeurs seront fixées dans le rapport de la phase approuvée, jamais inventées. Éviter une URL contenant un secret visible dans la liste des processus en préparant une authentification approuvée. Durée 10–20 min annoncée par le runbook, à majorer pour BODACC.

Écritures précises à autoriser — `parcelle_pm_droit`, `pm_proprietaires_millesimes`, `parcelle_personne_morale`, `bodacc_depots`, `parcel_blocs`, `parcel_bloc_membres`, plus tables de sauvegarde `_bascule_bak__*` et staging. `data_sources.last_sync_at` est temporairement écrit puis restauré dans la même transaction par le script, empreinte à vérifier. Blocage des lecteurs possible pendant les ALTER et le calcul des blocs. Vérifier propriétaires 2026, q_v20 inchangé et expliquer que le classement reste calculé sur la photo 2025.

### 9. Caches, préchauffage, fumées

Après les données, purge transactionnelle des seuls caches de réponses, puis redémarrage nécessaire pour les caches mémoire à confirmer selon les lecteurs. La purge fiche intégrée au déploiement peut devoir être répétée après mutation des sources.

```sql
BEGIN;
DELETE FROM fiche_cache;
DELETE FROM comparateur_raw_cache;
DELETE FROM commune_contexte_cache;
COMMIT;
```

`mvt_tile_cache` seulement si les sources rendues ont changé et que la clé de cache ne les invalide pas. Ne pas reconstruire le classement ou changer le run MVT. Durée purge < 1 min, préchauffage 5–20 min estimées.

```sh
set -a; . /etc/labuse/labuse.env; set +a
/opt/labuse/venv/bin/labuse jobs run fiche-commune-cache
```

Vérifier readyz, 24 contextes communaux et absence d'erreurs dans les réponses. Les caches se régénèrent, leur retour arrière consiste à restaurer les sources/code puis invalider et réchauffer à nouveau.

Fumées navigateur après accord — fiches 97415000DP0016 et 97411000AB0006, commune Les Trois-Bassins, PLU Saint-Joseph U3ar, Permis accueil et caducs aux Avirons, Scan Saint-Pierre, Assemblage CP1639 + CP1640, Bilan PDF, Étude d'un terrain de Saint-Leu à identifier, Taxe d'aménagement, Copilote une question. Ces actions peuvent écrire caches, révisions, documents, conversations, quotas et journalisation du compte de test. Faire approuver ce compte et ces écritures sans remplacer aucune donnée cliente.

Rapport final `reports/DEPLOY-1127.md`, commit et push seulement après validation finale et accord correspondant. Durée fumées 30–60 min. Sur échec, arrêt immédiat de la phase, sortie brute et rollback spécifique approuvé. Aucun appel à `deploy.sh`, aucun `--no-verify`, aucune opération sur `ops/deploy-groupe-3`.

## Autorisations à demander

L'accord d'écriture initial recommandé porte uniquement sur la préparation locale du script et la résolution du stockage de sauvegarde. Les lectures complémentaires restent couvertes par l'autorisation de Phase 0. Les opérations de production ci-dessous restent séparées.

| Cible | Écriture proposée | Condition |
|---|---|---|
| Fichiers sauvegarde et base isolée | Dump récent et restauration de contrôle | Espace et destination validés |
| Code, venv, frontend, unités et crons | Déploiement par script corrigé, restart | Filet vérifié, gels préservés |
| sitadel_permits | Index unique et upserts multi-type | Sauvegarde et duplicats contrôlés |
| ingestion_runs, data_sources | Traçabilité du réimport, seules lignes source concernées | Aucun remplacement depuis Mac |
| via_permits_geo | Schéma et reconstruction, trigger | Liste d'effets secondaires revue |
| pc_caducs, fraicheur_etat | Reconstruction et version de règle | Source complète, shadow non vide |
| alertes | Labels/payload ciblés, sauvegarde dédiée | Accord CLIENT distinct, jointure corrigée |
| dvf_secteur_medianes | Recalcul et staging | Données DVF prod |
| plu_reglement_extrait | Colonnes et corpus validé | Choix copie ou réingestion, PDF vérifiés |
| spatial_layers, spatial_layers_sub | Copie sélective éventuelle | Périmètre source non encore fixé |
| parcels, parcel_zone_plu, parcel_zone_plu_version, parcel_couche_intersection | Copie/recalcul éventuel | Diff géométrique et dépendances non encore clos |
| parcelle_pm_droit | Droits 2025/2026 | Bascule Scan approuvée |
| pm_proprietaires_millesimes | Archive des propriétaires | Bascule Scan approuvée |
| parcelle_personne_morale | Principal 2026 et colonnes droits | Bascule Scan approuvée |
| bodacc_depots | Actualisation API en prod | Bascule Scan approuvée |
| parcel_blocs, parcel_bloc_membres | Reconstruction | Verrous et fenêtre acceptés |
| fiche_cache, comparateur_raw_cache, commune_contexte_cache | Invalidation puis préchauffage | Sources validées |
| mvt_tile_cache | Invalidation conditionnelle | Besoin démontré, q_v20 conservé |
| /var/lib/labuse-taxe/exonerations.json | Actualisation fiscale | Service contrôlé |
| etude_revisions, documents_generes, copilote_conversations, copilote_messages, usage_compteurs, usage_events | Écritures normales des fumées | Compte de test approuvé |
| Autres tables CLIENT, classement et pointeurs servis | Aucune écriture de migration/copie demandée | Invariants absolus |

Cette phase s'arrête avec un plan partiellement bloqué. Les commandes définitives de copies, de restauration de contrôle et de rollback code doivent encore être rendues concrètes avant toute autorisation de mise en ligne. Aucune autorisation globale de production n'est sollicitée sur une procédure incomplète.

## Branches et gestes de production

| Fusion | Sujet | Geste |
|---|---|---|
| 621b76be4 | Merge main into fix/etude-audit-1 preserving revision version and savepoint | Code Étude, version des révisions conservée dans savepoint, fumées terrain et PDF. Révisions clients préservées. |
| 27c9cc134 | Merge main into fix/outil-scan-1, preserve permit fixes and PM 2026 | Bascule 2026 des six tables documentées, préservation des corrections Permis et du classement q_v20. |
| b9f272d29 | Merge branch 'astra/travail-main-27-11' | Intégration transversale à auditer commit par commit avant autorisation de copies supplémentaires. |
| a90ad32a1 | Merge branch 'fix/outil-plu-1' | DDL extraits PLU, corpus et PDF validés, configurations PLU, purge caches. Aucun recalcul du classement. |
| b1980cd1f | Merge branch 'fix/outil-assemblage-1' | Code et configurations capacité/PLU, lecture des révisions protégée, fumée assemblage et Bilan. Aucun remplacement des projets. |
| e3886a3b8 | Merge branch 'fix/outil-taxe-amenagement' | Code, unités labuse-exonerations déjà présentes, état fiscal JSON, contrôle timer et plafonds fiscaux. |
| c89c05129 | Merge branch 'fix/outil-etude-de-zone' | Code et configuration, validation des calculs de zone et cache associé. |
| b288a4f8c | Merge branch 'main' into fix/outil-assemblage-1 | Code et configurations capacité/PLU, lecture des révisions protégée, fumée assemblage et Bilan. Aucun remplacement des projets. |
| df54acd28 | Merge branch 'main' into fix/outil-assemblage-1 | Code et configurations capacité/PLU, lecture des révisions protégée, fumée assemblage et Bilan. Aucun remplacement des projets. |
| 7d1f6dcee | Merge branch 'main' into fix/outil-plu-1 | DDL extraits PLU, corpus et PDF validés, configurations PLU, purge caches. Aucun recalcul du classement. |
| 680289f6b | Merge branch 'main' into fix/outil-permis-1 | Unicité numéro+type, réimport SDES en prod, voisinage, rebuild pc_caducs, migration ciblée alertes, purge caches. |
| 19868d134 | Merge branch 'main' into fix/outil-permis-1 | Unicité numéro+type, réimport SDES en prod, voisinage, rebuild pc_caducs, migration ciblée alertes, purge caches. |
| bd9be683d | Merge branch 'fix/outil-permis-1' | Unicité numéro+type, réimport SDES en prod, voisinage, rebuild pc_caducs, migration ciblée alertes, purge caches. |
| faef20fb2 | Merge branch 'main' into fix/outil-assemblage-1 | Code et configurations capacité/PLU, lecture des révisions protégée, fumée assemblage et Bilan. Aucun remplacement des projets. |
| 97da9366a | Merge branch 'main' into fix/outil-plu-1 | DDL extraits PLU, corpus et PDF validés, configurations PLU, purge caches. Aucun recalcul du classement. |
| 68e981107 | Merge branch 'fix/outil-permis-1' | Unicité numéro+type, réimport SDES en prod, voisinage, rebuild pc_caducs, migration ciblée alertes, purge caches. |
| 297d4a702 | Merge branch 'fix/outil-assemblage-1' | Code et configurations capacité/PLU, lecture des révisions protégée, fumée assemblage et Bilan. Aucun remplacement des projets. |
| ee439b3b7 | Merge branch 'fix/outil-communes-1' | Recalcul dvf_secteur_medianes sur DVF prod, livraison veille_plu.yaml, comparateur et cache commune à renouveler. |
| 18013d2b4 | Merge branch 'fix/outil-plu-1' | DDL extraits PLU, corpus et PDF validés, configurations PLU, purge caches. Aucun recalcul du classement. |
| 349d3b6a0 | Merge branch 'fix/outil-communes-1' | Recalcul dvf_secteur_medianes sur DVF prod, livraison veille_plu.yaml, comparateur et cache commune à renouveler. |
| e9021e4ee | Merge branch 'fix/outil-permis-1' | Unicité numéro+type, réimport SDES en prod, voisinage, rebuild pc_caducs, migration ciblée alertes, purge caches. |
| c1ffa14d8 | Merge branch 'fix/outil-communes-1' | Recalcul dvf_secteur_medianes sur DVF prod, livraison veille_plu.yaml, comparateur et cache commune à renouveler. |
| 00a153b27 | Merge branch 'fix/outil-assemblage-1' | Code et configurations capacité/PLU, lecture des révisions protégée, fumée assemblage et Bilan. Aucun remplacement des projets. |
| 64ed0ba63 | Merge branch 'main' into fix/outil-communes-1 | Recalcul dvf_secteur_medianes sur DVF prod, livraison veille_plu.yaml, comparateur et cache commune à renouveler. |
| 74d7b4609 | Merge remote-tracking branch 'origin/main' into fix/outil-permis-1 | Unicité numéro+type, réimport SDES en prod, voisinage, rebuild pc_caducs, migration ciblée alertes, purge caches. |
| a160fd94b | Merge remote-tracking branch 'origin/main' into fix/outil-communes-1 | Recalcul dvf_secteur_medianes sur DVF prod, livraison veille_plu.yaml, comparateur et cache commune à renouveler. |
| 44d848e96 | Merge branch 'fix/outil-permis-1' | Unicité numéro+type, réimport SDES en prod, voisinage, rebuild pc_caducs, migration ciblée alertes, purge caches. |
| 41114a190 | Merge branch 'fix/outil-communes-1' | Recalcul dvf_secteur_medianes sur DVF prod, livraison veille_plu.yaml, comparateur et cache commune à renouveler. |
| d851ac93a | Merge remote-tracking branch 'origin/main' into fix/outil-assemblage-1 | Code et configurations capacité/PLU, lecture des révisions protégée, fumée assemblage et Bilan. Aucun remplacement des projets. |
| 4fef16d55 | Merge remote-tracking branch 'origin/main' into fix/outil-plu-1 | DDL extraits PLU, corpus et PDF validés, configurations PLU, purge caches. Aucun recalcul du classement. |
| f29caa7f7 | Merge remote-tracking branch 'origin/main' into fix/outil-permis-1 | Unicité numéro+type, réimport SDES en prod, voisinage, rebuild pc_caducs, migration ciblée alertes, purge caches. |
| 86e338924 | Merge remote-tracking branch 'origin/fix/outil-communes-1' | Recalcul dvf_secteur_medianes sur DVF prod, livraison veille_plu.yaml, comparateur et cache commune à renouveler. |
| 2a2f47062 | Merge remote-tracking branch 'origin/fix/test-r2-charge' | Harnais de charge, aucun lancement en prod dans cette mission. |
| 71d2d008c | Merge branch 'fix/outil-permis-1' | Unicité numéro+type, réimport SDES en prod, voisinage, rebuild pc_caducs, migration ciblée alertes, purge caches. |
| f97db55c0 | Merge remote-tracking branch 'origin/fix/outil-communes-1' | Recalcul dvf_secteur_medianes sur DVF prod, livraison veille_plu.yaml, comparateur et cache commune à renouveler. |
| 275bbed4f | Merge remote-tracking branch 'origin/main' into fix/outil-plu-1 | DDL extraits PLU, corpus et PDF validés, configurations PLU, purge caches. Aucun recalcul du classement. |
| 39b0e5bf7 | Merge branch 'fix/outil-plu-1' | DDL extraits PLU, corpus et PDF validés, configurations PLU, purge caches. Aucun recalcul du classement. |
| aa5e96bbc | Merge branch 'fix/outil-communes-1' | Recalcul dvf_secteur_medianes sur DVF prod, livraison veille_plu.yaml, comparateur et cache commune à renouveler. |
| 1218389ae | Merge remote-tracking branch 'origin/main' into fix/outil-assemblage-1 | Code et configurations capacité/PLU, lecture des révisions protégée, fumée assemblage et Bilan. Aucun remplacement des projets. |
| 3268a174c | Merge remote-tracking branch 'origin/fix/outil-permis-1' | Unicité numéro+type, réimport SDES en prod, voisinage, rebuild pc_caducs, migration ciblée alertes, purge caches. |
| 3928c968d | Merge remote-tracking branch 'origin/main' into fix/outil-scan-1 | Bascule 2026 des six tables documentées, préservation des corrections Permis et du classement q_v20. |
| 9ed88aa4d | Merge remote-tracking branch 'origin/main' into fix/outil-scan-1 | Bascule 2026 des six tables documentées, préservation des corrections Permis et du classement q_v20. |
| a21b1548e | Merge remote-tracking branch 'origin/main' into fix/outil-communes-1 | Recalcul dvf_secteur_medianes sur DVF prod, livraison veille_plu.yaml, comparateur et cache commune à renouveler. |
| a3b6dc04d | Merge remote-tracking branch 'origin/main' into fix/outil-plu-1 | DDL extraits PLU, corpus et PDF validés, configurations PLU, purge caches. Aucun recalcul du classement. |
| 3d7ad83bd | Merge remote-tracking branch 'origin/main' into fix/outil-permis-1 | Unicité numéro+type, réimport SDES en prod, voisinage, rebuild pc_caducs, migration ciblée alertes, purge caches. |
| c06b114d3 | Merge remote-tracking branch 'origin/main' into fix/outil-plu-1 | DDL extraits PLU, corpus et PDF validés, configurations PLU, purge caches. Aucun recalcul du classement. |
| 2bd4c8c2a | Merge remote-tracking branch 'origin/main' into fix/outil-plu-1 | DDL extraits PLU, corpus et PDF validés, configurations PLU, purge caches. Aucun recalcul du classement. |
| fecd6ac5e | Merge remote-tracking branch 'origin/main' into fix/outil-communes-1 | Recalcul dvf_secteur_medianes sur DVF prod, livraison veille_plu.yaml, comparateur et cache commune à renouveler. |
| dd7dc36c9 | Merge remote-tracking branch 'origin/main' into fix/outil-scan-1 | Bascule 2026 des six tables documentées, préservation des corrections Permis et du classement q_v20. |
| c099824ef | Merge remote-tracking branch 'origin/main' into fix/outil-permis-1 | Unicité numéro+type, réimport SDES en prod, voisinage, rebuild pc_caducs, migration ciblée alertes, purge caches. |
| 25b47fbde | Merge remote-tracking branch 'origin/main' into fix/outil-plu-1 | DDL extraits PLU, corpus et PDF validés, configurations PLU, purge caches. Aucun recalcul du classement. |
