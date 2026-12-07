# DEPLOY-1207 — origin/main en prod (07/12/2026)

Mandat : envoyer le CODE de origin/main en prod avant la démo de Vic (10h), prod stable à 8h30.
Aucune donnée envoyée, aucune requête sur la base du Mac, aucun test local.

**Code déployé : `eb1ad7a9d`** (merge de `origin/feat/estimateur-miroir-974`), à la place de `849fad137` (05/12).
`/readyz` → `code_rev=deploy:eb1ad7a9df14`.

## Phase 0 — état des lieux

- `~/Desktop/labuse-main` : `main...origin/main`, `git pull --ff-only` = déjà à jour, HEAD `eb1ad7a9d`.
  Aucune modification suivie ; non suivis seulement (`.claude/launch.json`, `reports/DEPLOY-1203a.md`, `reports/estimateur-fix-1/`).
- VPS : `/readyz` ready=true (1,57 s), code_rev `849fad137e28` ; disque 85 G / 96 G (**89 %**, 12 G libres).
- Dernier dump : `/var/backups/labuse/labuse-labuse-20261122-092713.dump` (6,6 Go, + copie hebdo).
  ⚠ **Présent mais daté du 22/11** alors que `backup-postgres` est planifié chaque jour à 13:30 :
  la sauvegarde quotidienne ne produit plus de dump depuis 15 jours. Hors périmètre de ce mandat, à traiter.

## Phase 1 — filet + ménage

- `sudo cp -a /opt/labuse/app /opt/labuse/app-avant-1207` (52 s) → copie PLEINE de 7,9 Go :
  disque monté à **97 % (3,5 G libres)**, Postgres (`/var/lib/postgresql/18/main`) sur le même disque.
  **Écart assumé** : copie remplacée par un instantané en liens durs `cp -al` (convention de
  `deploy_app.sh`, rsync réécrit par fichier temporaire + renommage, donc le filet n'est pas modifié).
  `diff -rq src` app ↔ filet : identiques. Disque revenu à 89 %.
- `/opt/labuse/app-avant-faisa-849fad137` supprimé.
- `.pyc` orphelins de `src/labuse/pige/__pycache__` supprimés (5) : `explication_prix`, `miroir`,
  `modele_maison`, `rattachement`, `rattachement_html`.
- Instantané `cp -al` du venv (`venv-avant-1207`) ajouté par précaution ; **supprimé par la rotation
  des filets de deploy_app.sh** (cp -al garde l'ancienne date du dossier → classé comme vieux). Le filet
  demandé (`app-avant-1207`) est intact. Filets restants : `app-avant-1207`, `app-avant-1203a`,
  `venv-avant-1203a`, `venv-avant-faisa-849fad137`.

## Phase 2 — déploiement

`deploy/scripts/deploy_app.sh labuse-vps` (jamais deploy.sh) : **1 min 58**, exit 0.
- garde manifeste : run `q_v20` présent en prod (433 229 lignes) ;
- artefacts de modèle livrés, harnais NU-5 livrés ; chaîne de démarrage importable ; deps calcul-nuit +
  modèle maison importables ; `jobs selftest` : 42/42 ;
- front reconstruit sur le VPS (`dist/index.html` 07/12 06:58) ;
- `fiche_cache` vidé (161 lignes, invalidation prévue par le script) ;
- restart → **readyz vert après 32 s**, puis 6 sondes consécutives 200 en 0,29–0,57 s ;
- réchauffage `fiche-commune-cache` relancé détaché après readyz stable.
- Non touchés : `config/served_manifest.json`, `config/served_run.txt`, `/etc/labuse/labuse.env`
  (`LABUSE_MODELE_MAISON` absent : 0 occurrence).

## Phase 3 — crontab + index

- **Crontab** : `deploy_app.sh` (§4b) régénère `/etc/cron.d/labuse` depuis le registre et vérifie
  l'égalité. Diff contre la sauvegarde `labuse.bak-deploy-20261207-065820` : **une seule ligne change**,
  `ingest-sitadel` `30 4 10 * *` (le 10, 04:30) → `30 5 * * 1` (**lundi 05:30 Réunion**). Tout le reste
  identique, jobs gelés (purge-runs, radar-cloche, digest, calcul-nuit) toujours gelés.
- **Index** : `CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_sitadel_permits_date ON sitadel_permits (date)`
  (CLI, `set -a; . /etc/labuse/labuse.env; set +a`) → `NOTICE: already exists, skipping` ;
  `indisvalid = t`, définition `btree (date)`. No-op.

## Phase 4 — fumées en prod

| Fumée | Résultat | Temps |
|---|---|---|
| `/readyz` public | 200, ready=true, `eb1ad7a9df14` | 1,34 s |
| `/healthz`, `/`, `/flash`, `/api/offres` | 200 / 302 (porte de connexion) / 200 / 200 | 0,53–0,71 s |
| `/parcels/{idu}` sans session | 401 (attendu) | 0,59 s |
| Couches de préemption 97404000AM0392 (`contraintes_parcelle`, code déployé) | `safer_preemption` + `zad` présents, 13 contraintes | 0,42 s |
| Millésime Sitadel (`data_sources`) | **2026-11** | — |
| `labuse demo-healthcheck` | ✅ PRÊT POUR LA DÉMO (14/14) | — |
| `labuse doctor` | ❌ « Parcelles de démo conformes » (5/8) ; cache démo 2/8 | 171 s |

**doctor rouge — préexistant, pas de retour arrière.** Le contrôle compare le tier servi (`q_v20`,
`parcel_p_score_v2`) au tier attendu des 8 parcelles de démo Saint-Paul : lecture de données pure,
`demo.py`/`state.py`/`runs.py` inchangés entre 849fad137 et eb1ad7a9d. Rejoué avec l'**ancien code**
(`PYTHONPATH=/opt/labuse/app-avant-1207/src`, lecture seule) : **mêmes 5/8 non conformes**
(BK0023, HP0390, BN1351, DH0145 → `sans_signal` ; BP0571 → `a_suivre`). Un retour arrière ne le
corrigerait pas. « Cache démo 2/8 » = `parcel_enrichment` (données), idem.

La clé `fraicheur_etat` `sitadel:millesime_sdes` est vide : normal, `ingest-sitadel` n'a pas encore
tourné avec le nouveau code (créneau du lundi 05:30 passé avant le déploiement de 06:58) ; il passera
lundi 14/12.

### Fumées connectées

**Fait par Vic, à la main, dans son navigateur connecté — tout vert** : connexion, fiche Saint-Denis,
carte et filtres, PLU, Permis, « Estimer un bien » (maison et terrain), PDF Dossier.
(Non exécutées par l'agent : session de prod requise, l'agent ne saisit pas de mot de passe ;
temps non mesurés par l'agent.)

## Verdict

Code en ligne, readyz stable, crontab/index/millésime/préemption conformes, fumées connectées vertes
(fait par Vic), aucun retour arrière. **Prod prête pour les démos.** Points ouverts hors mandat : sauvegarde quotidienne sans dump depuis le 22/11 ;
5/8 parcelles de démo Saint-Paul non conformes au tier servi (préexistant).

## Retour arrière (si besoin)

```bash
sudo systemctl stop labuse
sudo rm -rf /opt/labuse/app && sudo mv /opt/labuse/app-avant-1207 /opt/labuse/app
sudo systemctl start labuse && curl -fsS http://127.0.0.1:8000/readyz
```
(venv : pas de filet propre à 1207, voir Phase 1 ; dépendances installées depuis `requirements.lock`.)

## Déploiement fiche (07/12, 08:18–08:20 Réunion)

Second déploiement, même méthode. **Code : `8b2646797`** (merge `fix/fiche-visuel-1`, fiche visuelle,
affichage seul — diff 22 fichiers, tous front), à la place de `eb1ad7a9d`.

- main = origin/main = `8b2646797`, dernier commit = « Merge fix/fiche-visuel-1 : fiche visuelle ».
- Filet en liens durs : `sudo cp -al /opt/labuse/app /opt/labuse/app-avant-fiche-1207`. Disque 89 %.
  La rotation (2 filets) a gardé `app-avant-fiche-1207` + `app-avant-1207`, supprimé `app-avant-1203a`.
- `deploy/scripts/deploy_app.sh labuse-vps` : **1 min 29**, exit 0 ; jobs selftest 42/42 ; front
  reconstruit (`dist/index.html` 08:19) ; crontab identique au registre (aucun diff avec la sauvegarde) ;
  `fiche_cache` vidé ; readyz vert **32 s** après le restart ; réchauffage relancé.
  Non touchés : `served_manifest.json`, `served_run.txt`, `labuse.env` (run servi `q_v20`).

| Fumée | Résultat | Temps |
|---|---|---|
| `/readyz` public | 200, ready=true, `code_rev=deploy:8b2646797a13` | 1,31 s |
| `/healthz` public | 200 `{"status":"ok"}` | 0,56 s |
| `labuse demo-healthcheck` | ✅ PRÊT POUR LA DÉMO | 8 s |
| Préemption 97404000AM0392 | `safer_preemption` + `zad`, 13 contraintes | 0,30 s |

Toutes vertes → **aucun retour arrière**. Retour arrière possible :
`sudo systemctl stop labuse && sudo rm -rf /opt/labuse/app && sudo mv /opt/labuse/app-avant-fiche-1207 /opt/labuse/app && sudo systemctl start labuse`.

## Déploiement retouches (07/12, 08:44–08:45 Réunion)

Troisième déploiement, même méthode. **Code : `a84845cec`** (merge « retouches fiche » = `9e20bd1b9`, et
contient le correctif 422 `/parcels/at` `16ea00152` via le merge `dcd51f294`), à la place de `8b2646797`.

- main = origin/main = `a84845cec`, dernier commit = « Merge fix/fiche-visuel-1 : retouches fiche ».
- Filet en liens durs : `sudo cp -al /opt/labuse/app /opt/labuse/app-avant-retouches-1207`.
- **`app-avant-1207` gardé** : la rotation automatique ne garde que 2 filets et aurait supprimé
  `app-avant-1207` (le plus ancien). Déploiement lancé avec `LABUSE_FILETS_KEEP=3` (variable prévue par
  le script) → filets conservés : `app-avant-retouches-1207`, `app-avant-fiche-1207`, `app-avant-1207`.
- `LABUSE_FILETS_KEEP=3 deploy/scripts/deploy_app.sh labuse-vps` : **1 min 27**, exit 0 ; selftest 42/42 ;
  crontab identique ; `fiche_cache` vidé ; readyz vert **31 s** après le restart.
  Non touchés : `served_manifest.json`, `served_run.txt`, `labuse.env` (run servi `q_v20`).

| Fumée | Résultat | Temps |
|---|---|---|
| `/readyz` public | 200, `code_rev=deploy:a84845cec883` | 1,08 s |
| `/healthz` public | 200 | 0,56 s |
| `labuse demo-healthcheck` | ✅ PRÊT POUR LA DÉMO | 12 s |
| Préemption 97404000AM0392 | `safer_preemption` + `zad`, 13 contraintes | 0,45 s |
| `/parcels/at` Saint-Denis (55.4481, −20.8789) | **200** `97411000AH0171`, distance 0 m | 0,06 s |
| `/parcels/at` Saint-Denis (55.4510, −20.8930) | **200** `97411000DK0344` | 0,01 s |
| Garde IDU mal formé `/parcels/9741100` | 422 `reference_mal_formee` (toujours active) | — |

`/parcels/at` sans session répond 401 (public et local) — plus 422. Le 200 est mesuré **côté serveur**,
dans un processus Python à part (pas le service) : application complète + base prod, authentification
désactivée dans ce seul processus (`auth.enabled = lambda: False`), sans mot de passe ni jeton. La garde
corrigée est un middleware exécuté APRÈS l'authentification : ce montage l'exerce réellement.

Toutes vertes → **aucun retour arrière**.

## Diagnostic outil PLU — « Erreur interne » (lecture seule, rien corrigé)

**Symptôme** : outil PLU, La Possession (97408), recherche « stationnement » → « Erreur interne. »
(`GET /modules/plu-annuaire/search` → 500).

**Trace exacte (journal du service, 07/12 08:16:12, même trace à chaque 500)** :
```
psycopg.errors.UndefinedObject: text search configuration "fr_unaccent" does not exist
[SQL: SELECT count(*) FROM plu_reglement_extrait WHERE tsv @@ websearch_to_tsquery('fr_unaccent', %(q)s)
      AND article_ref IS DISTINCT FROM %(explication)s AND insee = %(insee)s ...]
```
(levée dans `count_reglement` → `plu_ingest._where…`, `src/labuse/ingestion/plu_ingest.py:1718`).

**Reproduction** (même montage côté serveur que ci-dessus, base prod en lecture) :

| Code | La Possession « stationnement » | Saint-Denis « hauteur » |
|---|---|---|
| actuel `a84845cec` | 500 (0,29 s) | 500 (0,04 s) |
| `app-avant-1207` (`849fad137`) | 500 (0,28 s) | 500 (0,03 s) |

**L'erreur existait déjà avec le code d'app-avant-1207** — ce n'est pas une régression des déploiements
du jour. Journaux : 15 réponses 500 sur cette route depuis le 01/12 (1ʳᵉ le 03/12 08:19, `cloture` à
Saint-André 97401), communes 97401/97402/97407/97408…, **aucune recherche PLU en 200 sur la période**.

**Cause** : la recherche (depuis OUTIL-PLU-FIX-1 `978b3bee7`, 22/11) interroge la configuration plein texte
`fr_unaccent`. Cette configuration est un objet de BASE créé par `ensure_fts_config()`, appelée seulement
par l'ingestion des règlements (`ensure_ddl` → `ingest_reglement`). En prod, l'ingestion n'a jamais tourné :
la table `plu_reglement_extrait` (3 378 lignes, `tsv` déjà calculé) y a été copiée depuis le Mac, sans la
configuration. Base prod : extension `unaccent` 1.1 présente, configs `french`, `simple`… mais **pas
`fr_unaccent`**.

**Piste de correction (non appliquée, à décider)** : créer la configuration en prod (le contenu exact de
`ensure_fts_config` : `CREATE TEXT SEARCH CONFIGURATION fr_unaccent (COPY = french)` + `ALTER MAPPING …
WITH unaccent, french_stem`) — écriture de schéma, aucune donnée touchée ; et/ou l'appeler au démarrage
(heal de schéma) pour que toute base servie l'ait.

## Correction PLU — configuration `fr_unaccent` créée en prod (07/12, sur accord)

Sur accord explicite (« Oui, crée-la »), création de la configuration **à l'identique de
`ensure_fts_config()`** (`src/labuse/ingestion/plu_ingest.py:1212`), en une transaction, rôle `labuse`
(CLI avec `set -a; . /etc/labuse/labuse.env; set +a`), `lock_timeout 5s` :
```sql
CREATE TEXT SEARCH CONFIGURATION fr_unaccent ( COPY = french );
ALTER TEXT SEARCH CONFIGURATION fr_unaccent ALTER MAPPING FOR asciiword, asciihword, hword_asciipart,
  word, hword, hword_part, numword, numhword, hword_numpart WITH unaccent, french_stem;
```
- Extension `unaccent` : **déjà présente** (1.1) → le `CREATE EXTENSION IF NOT EXISTS unaccent` du code
  aurait été un no-op ; non rejoué.
- Propriétaire : `labuse`. Aucune donnée touchée (la colonne `tsv` copiée du Mac a été calculée avec
  cette même définition). Pas de redémarrage du service.
- Contrôle : `to_tsvector('fr_unaccent','CLÔTURE clôture cloture stationnement')` → `'clotur':1,2,3 'station':4`.

**Rejeu** (même montage côté serveur que le diagnostic, code `a84845cec`, base prod) :

| Recherche | Avant | Après |
|---|---|---|
| La Possession (97408) « stationnement » | 500 | **200** en 0,41 s — 19 résultats (UA 12 p.20, UB 12 p.34, AUBM 12 p.78…) |
| Saint-Denis (97411) « hauteur » | 500 | **200** en 0,33 s — 25 servis / 60 au total (Uj.10 p.62, Ud.10 p.44…) |

Les deux répondent 200 avec des résultats → configuration **conservée** (pas de suppression).
Reste à décider : appeler `ensure_fts_config` au démarrage (heal de schéma) pour qu'une base servie
sans ingestion ne retombe pas dans ce cas.

## Déploiement PDF (07/12, 12:44–12:46 Réunion)

Quatrième déploiement, même méthode. **Code : `411801802`** (merge `fix/pdf-retouches-1` = `95a772d76` :
retouches d'affichage, oiseau de chargement, bouton « Vue 3D du terrain réel », garde sur le relief 3D),
à la place de `a84845cec`.

- main = origin/main = `411801802`, dernier commit = « Merge fix/pdf-retouches-1 : retouches et bugs du
  PDF (lots A et B) ».
- **Fichier de relief (vérifié AVANT déploiement, lecture seule)** : `/opt/labuse/app/data/mnt5m/reunion.tif`
  **existe en prod** — 229 102 663 octets, daté du 26/11 19:25 (identique au fichier du Mac : même taille,
  même date). Le service le résout : `get_settings().mnt5m_file` = ce chemin, `exists() = True` ; aucune
  surcharge `MNT5M` dans `labuse.env`. `data/mnt5m` n'est pas exclu du rsync et le fichier est présent en
  local → intact après déploiement (vérifié).
- Filet en liens durs : `sudo cp -al /opt/labuse/app /opt/labuse/app-avant-pdf-1207`.
- `LABUSE_FILETS_KEEP=4 deploy/scripts/deploy_app.sh labuse-vps` : **1 min 29**, exit 0 ; selftest 42/42 ;
  front reconstruit ; crontab identique ; `fiche_cache` vidé ; readyz vert **31 s** après le restart.
  Filets conservés : `app-avant-pdf-1207`, `app-avant-retouches-1207`, `app-avant-fiche-1207`,
  `app-avant-1207`. Non touchés : `served_manifest.json`, `served_run.txt`, `labuse.env` (run `q_v20`).

| Fumée | Résultat | Temps |
|---|---|---|
| `/readyz` public | 200, `code_rev=deploy:411801802308` | 1,12 s |
| `/healthz` public | 200 | 0,57 s |
| `labuse demo-healthcheck` | ✅ PRÊT POUR LA DÉMO | 9 s |
| Préemption 97404000AM0392 | `safer_preemption` + `zad`, 13 contraintes | 0,23 s |
| Recherche PLU Saint-Denis « hauteur » | **200**, 25 servis / 60 au total | 0,42 s |

(Recherche PLU mesurée côté serveur, processus à part, authentification désactivée dans ce seul
processus — même montage que plus haut.) Toutes vertes → **aucun retour arrière**.

## Déploiement Successions (07/12, 19:48–19:50 Réunion)

Cinquième déploiement, même méthode. **Code : `37d66973c`** (merge `fix/pdf-retouches-1` : « Successions à
venir (chauffe mémoire) et garde relief » — contient `f2ff7096a` n° 30 chauffe mémoire et `6d32ec8e8` n° 24
revérification), à la place de `411801802`.

- main = origin/main = `37d66973c`, dernier commit = ce merge.
- Filet en liens durs : `sudo cp -al /opt/labuse/app /opt/labuse/app-avant-successions-1207`.
- `LABUSE_FILETS_KEEP=5 deploy/scripts/deploy_app.sh labuse-vps` : **1 min 29** (19:48:26 → 19:49:55),
  exit 0 ; selftest 42/42 ; crontab identique ; `fiche_cache` vidé ; readyz vert **31 s** après le restart.
  5 filets conservés (dont `app-avant-1207`). Non touchés : `served_manifest.json`, `served_run.txt`,
  `labuse.env` (run `q_v20`).

| Fumée | Résultat | Temps |
|---|---|---|
| `/readyz` public | 200, `code_rev=deploy:37d66973c70b` | 1,29 s |
| `/healthz` public | 200 | 0,59 s |
| `labuse demo-healthcheck` | ✅ PRÊT POUR LA DÉMO | 7 s |
| Recherche PLU Saint-Denis « hauteur » | 200, 25 servis / 60 | 0,60 s |
| Journal « Successions chaud en … s » | **présent sur les 5 workers** : 108,7 / 109,4 / 111,4 / 112,3 / 112,5 s (19:52:44–47) | — |
| Successions à venir, page 1 île (`/modules/successions?limit=200`) | 200, 200 lignes / 5 470 | **0,16 s puis 0,10 s** |

Successions page 1 : mesurée côté serveur dans un processus à part (même code, base prod, auth désactivée
dans ce seul processus) — la chauffe mémoire n'existe que dans la RAM des workers, on la rejoue donc :
chauffe seule **45,8 s**, puis 3 appels page 1 en 0,16 / 0,10 / 0,10 s (< 2 s).

**Mémoire et charge pendant la chauffe** (relevé toutes les 5 s, avant → pendant → après) :

| | Avant (19:48) | Pic chauffe (19:51–19:52) | Après (19:54) |
|---|---|---|---|
| Mémoire service (MemoryMax 6 Go) | 2 030 Mo | 1 115 Mo (workers neufs) | 1 118 Mo |
| Mémoire disponible serveur | 5,7 Go | ≥ 4,3 Go | 5,3 Go |
| Swap | 55 Mo | 55 Mo | 55 Mo |
| Charge (1 min, 6 vCPU) | 0,00 | **≈ 17** (19:51:42 → 19:52:42) | 3,1 ; CPU 99–100 % inactif |

Aucune réponse 5xx pendant ni après la chauffe, aucun OOM, readyz 0,74 s juste après. Jugé **non bloquant**
(pas de retour arrière) : la mémoire reste large ; la charge est un pic de ≈ 2 min au démarrage.

**À surveiller** : les 5 workers calculent le MÊME classement île en parallèle (≈ 110 s chacun contre 46 s
seul, `_potentiel_par_paquets` est lui-même parallèle) → charge ≈ 17 sur 6 vCPU à chaque redémarrage. La
clé porte `current_date` : la veille de fond (toutes les 600 s par worker) refera ce calcul **chaque nuit
entre 00:00 et ≈ 00:10**, les 5 workers dans la même fenêtre. Piste (non appliquée) : un seul worker
calcule (verrou), les autres attendent / lisent un cache partagé.

## Sauvegarde de la prod (07/12, 19:55–20:45 Réunion)

Lecture seule sur les données de la base : aucune ligne modifiée, aucun objet supprimé en base.

### Cause de la panne (aucun dump du 22/11 09:30 au 07/12)

Le cron lançait bien `backup-postgres` chaque jour à 13:30, mais le job échouait en 0 s
(`pg_dump: error: query failed: ERROR: permission denied for table plu_layer_archive`, puis
`LOCK TABLE … IN ACCESS SHARE MODE` dans le journal tronqué). Dernier dump réussi : 22/11 05:27.
1. La requête du « filet par table » de `backup_postgres.sh`
   (`has_table_privilege(format('public.%I', tablename))`) était évaluée par le planificateur sur des
   tables d'AUTRES schémas avant le filtre `schemaname='public'` → `relation "public.bati_initial" does
   not exist` → requête en erreur, erreur masquée par `2>/dev/null` → AUCUNE table exclue.
2. pg_dump tentait alors de verrouiller les 133 relations propriété de `postgres` que le rôle `labuse` ne
   lit pas (`plu_layer_archive`, 61 `*_bak_1127*`, schémas de maintenance `labuse_*_20261126`, `maj_*`).

### Espace avant dump et suppressions (sur accord)

Dernier dump 22/11 : 6,57 Go ; libre 10,6 Go (90 %) → un dump ne tenait pas avec 10 Go de marge → arrêt.
Sur accord : **supprimé** `labuse-labuse-20261121-133003.dump` (6,56 Go) → 16,9 Go libres. Après le
nouveau dump, **supprimé** le nom `hebdo-labuse-labuse-20261122-092713.dump` (lien dur du 22/11 : ne
libère rien aujourd'hui, mais sans lui la rotation de demain n'aurait rien libéré avant le dimanche 13/12).
L'archive captures Radar du 21/11 (16 Mo) n'a pas été touchée.

### Nouveau dump

**`/var/backups/labuse/labuse-labuse-20261207-202041.dump` — 6 985 342 279 octets (6,99 Go), 20:20:41 →
20:41:25.** Méthode du script (`pg_dump -Fc --no-owner --lock-wait-timeout=120s`, `--exclude-schema=sauvegarde_*`,
mêmes données reconstructibles exclues, même nommage) + exclusions des relations illisibles par `labuse` :
- 3 schémas entiers (pas d'USAGE) : `labuse_bati_20261126`, `maj_ban_liens_20261126`, `maj_deal_res19_comparaison` ;
- 96 relations : 61 `public.*_bak_1127*`, `public.plu_layer_archive` + `public.plu_layer_archive_id_seq`,
  33 tables de `maj_deal_risques_2611` (26), `labuse_maj_20261126` (4), `maj_residuel_sources_2611` (2),
  `labuse_amenites_20261126` (1).

Vérification : `pg_restore --list` OK (2 082 lignes) ; 380 TABLE DATA (22/11 : 308 — l'écart = schémas
de maintenance lisibles inclus) ; parcels, utilisateurs, comptes, plu_reglement_extrait, sitadel_permits,
score_labuse, spatial_layers, pige_biens présents. Seule absente vs 22/11 : `via_permits_geo`, devenue une
VUE (pas de données à sauvegarder). Taille +6 % vs 22/11 : cohérente.

Dumps restants : 22/11 (6,57 Go, désormais le second) + 07/12 (6,99 Go). **Disque : 10 Go libres (90 %).**

### Réparation de la sauvegarde quotidienne

- `deploy/scripts/backup_postgres.sh` (commit `1a325922f`) : requête du filet par OID limitée à `public`,
  droit testé sous `CASE` (jamais évalué hors périmètre), tables ET séquences ; un échec de la requête
  arrête le script en le disant ; schémas de maintenance `labuse_*` et `maj_*` exclus en bloc (comme
  `sauvegarde_*`). Validé en prod en lecture seule : filet = 63 relations public, `pg_dump -s` verrouille
  toutes les tables sans erreur. Installé dans `/opt/labuse/app/deploy/scripts/` (ancienne version :
  `/opt/labuse/backup_postgres.sh.avant-sauvegarde-1207`) — pas de redémarrage nécessaire.
- Rétention : le job gardait déjà 2 dumps (constante `BACKUP_ROTATION_N = 2` du code) ; `labuse.env`
  aligné (`LABUSE_BACKUP_KEEP` 7 → 2, `BACKUP_ROTATION_N` 4 → 2 — ce dernier n'était lu par rien) ;
  copie `labuse.env.bak-sauvegarde-1207`, droits `root:labuse 640` inchangés.
- Attendu demain 08/12 13:30 : garde-disque OK (besoin 1,3 × 6,99 = 9,1 Go < 10 Go libres, rien supprimé
  avant), dump ≈ 7 Go (libre ≈ 3 Go pendant quelques minutes), puis rotation à 2 → suppression du 22/11 →
  ≈ 9,6 Go libres. **À vérifier demain après 13:30.**

### Place prise dans Postgres (mesure, rien supprimé)

| Schéma de maintenance | Tables | Taille |
|---|---|---|
| labuse_bati_20261126 | 23 | 1 991 Mo |
| maj_deal_risques_2611 | 31 | 1 361 Mo |
| labuse_cache17_avant | 6 | 733 Mo |
| maj_ban_20261126 | 2 | 425 Mo |
| labuse_irc_final_20261126 | 6 | 220 Mo |
| labuse_irc_w0_20261126 / _w1_ | 2 + 2 | 85 + 82 Mo |
| labuse_cache19_prive | 7 | 65 Mo |
| maj_ban_liens_20261126 | 8 | 56 Mo |
| labuse_amenites_20261126 | 3 | 44 Mo |
| labuse_maj_20261126 | 39 | 32 Mo |
| maj_deal_res19_comparaison | 7 | 13 Mo |
| maj_residuel_sources_2611 | 3 | 0,5 Mo |
| **Total schémas de maintenance** | **141** | **≈ 5,0 Go** |
| `public.*_bak_1127*` | 61 | 97 Mo |
| `public.plu_layer_archive` | 1 | 15 Mo |

Base `labuse` entière : 47 Go.

**Autre constat** : le rapatriement vers le Mac (`pull_backups.sh`) refuse de télécharger (moins de 15 Go
libres sur le Mac) ; dernière copie sur disque externe le 28/10. La seule copie récente est sur le VPS.

## Déploiement verrou Successions (07/12, 21:21–21:25 Réunion)

Septième déploiement, même méthode. **Code : `a11b3e51a`** (merge `fix/pdf-retouches-1` : « Successions, un
seul worker calcule + délai front », contient `f7d187326`), à la place de `37d66973c`.

- main = origin/main = `a11b3e51a`, dernier commit = ce merge.
- Filet en liens durs : `sudo cp -al /opt/labuse/app /opt/labuse/app-avant-verrou-1207` (21:21:15).
- `LABUSE_FILETS_KEEP=6 deploy/scripts/deploy_app.sh labuse-vps` : exit 0 ; selftest 42/42 ; crontab
  reposée et vérifiée ; `fiche_cache` vidé ; restart 21:22:34, readyz vert **31 s** après. KEEP=6 : aucun
  filet supprimé (`app-avant-1207` est le plus ancien par date, toute rotation plus courte l'aurait
  emporté). 6 filets : `app-avant-1207`, `-fiche-`, `-retouches-`, `-pdf-`, `-successions-`, `-verrou-1207`.
  Non touchés : `served_manifest.json`, `served_run.txt`, `labuse.env`.

| Fumée | Résultat | Temps |
|---|---|---|
| `/readyz` public | 200, `code_rev=deploy:a11b3e51adf8` | 0,72 s |
| `/healthz` public | 200 | 0,09 s |
| `labuse demo-healthcheck` | ✅ PRÊT POUR LA DÉMO | 6 s |
| Recherche PLU Saint-Denis « hauteur » | 200, 25 servis / 60 | 0,45 s |
| Journal Successions | **1 worker « calculé par ce worker », 4 « relu du calcul partagé »** (21:24:34) | chaud en **42,9 s** sur les 5 |
| Successions page 1 île (`/modules/successions?limit=200`) | 200, 200 lignes / 5 470 | **0,98 s puis 0,07 / 0,07 s** |

Successions page 1 : mesurée dans un processus à part sur le serveur (même code, base prod, auth désactivée
dans ce seul processus), SANS chauffe préalable : il a relu le fichier partagé (`calculs_executes = 0`, aucun
calcul), d'où 0,98 s au premier appel au lieu de ≈ 45 s.

**Chauffe et charge** (relevé toutes les 5 s) :

| | Avant (37d66973c, 19:52) | Maintenant (a11b3e51a) |
|---|---|---|
| Calculs du classement au démarrage | 5 en parallèle | **1** (+ 4 relectures) |
| Successions chaud en | 108,7 – 112,5 s | **42,9 – 43,3 s** |
| Charge max (1 min, 6 vCPU) | ≈ 17 | **5,56** (21:23:58, pendant la chauffe des fiches) puis 2,5 |
| Mémoire service (MemoryMax 6 Go) | 1 115 Mo | ≤ 940 Mo |

Aucune réponse 5xx ni erreur au journal depuis le restart, swap 61 Mo inchangé. Pas de retour arrière.

**Dossier partagé `/opt/labuse/app/.local/cache/partage/`** : créé par le service au démarrage
(`labuse:labuse`, 755), inscriptible par `labuse` (vérifié), contient le verrou et le résultat (1,1 Mo).
**Il ne survit PAS au déploiement suivant** : `.local/` n'est pas exclu du rsync `--delete` et le Mac n'a pas
de `.local/cache` → un rsync à blanc liste `*deleting .local/cache/partage/…`. **Il se recrée seul** : le code
fait `mkdir(parents=True)` au premier calcul, en `labuse` (`.local/` reste à `labuse` après le `chown -R`
du déploiement). Conséquence : après chaque déploiement, un worker recalcule une fois (≈ 43 s) — ce qui
arrive de toute façon au redémarrage, la clé portant l'empreinte des données. Si le dépôt doit garder le
résultat d'un déploiement à l'autre : ajouter `--exclude /.local/cache` au rsync (non fait).

En passant : le rsync à blanc montre aussi que `.claude/settings.local.json` (réglages locaux de Claude
Code) part en prod à chaque déploiement — sans effet sur l'application, non corrigé.
