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
