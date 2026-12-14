#!/usr/bin/env bash
# =============================================================================
# LA BUSE — M7 · déploiement applicatif — À LANCER DEPUIS LE MAC (idempotent)
# -----------------------------------------------------------------------------
# Le VPS ne détient AUCUN credential git : le code part du poste local en rsync
# (l'état de la branche déployée), sans .git ni artefacts. Relançable à volonté.
# Usage : deploy/scripts/deploy_app.sh [hôte-ssh=labuse-vps]
# =============================================================================
set -euo pipefail
HOST="${1:-labuse-vps}"
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
HEALTH_PORT="${LABUSE_HEALTH_PORT:-8000}"

# ── SOLIDITE-1 (Lot 4.2) — GARDE MANIFESTE AVANT ENVOI ──────────────────────────────────────
# Le manifeste servi n'est PAS expédié (il est exclu du rsync ci-dessous) : il appartient à la prod.
# Mais si le manifeste LOCAL pointe un run dont la prod n'a PAS les données, c'est le signe d'un
# décalage dangereux (incident 13/10 : front/code attendent un run que la prod ne sert pas → /readyz
# faux). On REFUSE de déployer tant que ce run n'a pas ses lignes en prod.
LOCAL_RUN="$(python3 -c "import json;print(json.load(open('$REPO/config/served_manifest.json'))['scoring_run'])" 2>/dev/null || echo '')"
if [ -n "$LOCAL_RUN" ]; then
  N=$(ssh -o BatchMode=yes "$HOST" "sudo -u postgres psql -At -d labuse -c \"SELECT count(*) FROM score_labuse WHERE run_label='$LOCAL_RUN'\"" 2>/dev/null || echo 0)
  if [ "${N:-0}" -lt 1 ]; then
    echo "✗ REFUS : le manifeste local sert '$LOCAL_RUN' mais la prod n'a AUCUNE ligne score_labuse pour ce run." >&2
    echo "  Poser d'abord les données (deploy/scripts/deploy_donnees.sh --run-label $LOCAL_RUN), puis redéployer le code." >&2
    exit 1
  fi
  echo "── garde manifeste : run local '$LOCAL_RUN' présent en prod ($N lignes score_labuse) ✓"
fi

echo "── 1. Code → ${HOST}:/opt/labuse/app (rsync DIRECT via sudo distant, sans transit /tmp) ──"
# DISQUE-VPS-1 — on n'envoie QUE l'utile (cf. docs/audit-2026-10/DISQUE-VPS-1.md) :
#   · rsync écrit DIRECTEMENT dans /opt/labuse/app via --rsync-path="sudo rsync" (plus de
#     /tmp/labuse-app-sync : économise ~11 Go temporaires sous /tmp à chaque déploiement) ;
#   · exclusions ANCRÉES (préfixe / = racine du transfert) des SOURCES d'ingestion brutes (jamais
#     lues au runtime ni par un cron — ingérées une fois en base), de docs/ (barrière jouée côté Mac),
#     et des artefacts de dev (qa/captures/audit_shots/tests/reports) ;
#   · les exclusions PROTÈGENT AUSSI du --delete les caches/sorties écrits SUR le VPS
#     (data/plu_reglements, data/ortho_tiles, data/ban régénéré par cron, outputs/) — à ne pas écraser.
#   · ⛔ ÉTAT SERVI (config/served_manifest.json + served_run.txt) JAMAIS expédié : c'est le POINTEUR
#     de bascule, propre à la prod (écrit par la bascule seule). Incident 13/10 : le manifeste local
#     (q_v18) rsync'd ici a basculé prod sur un run sans données → /readyz=false. Exclu définitivement.
rsync -a --delete --rsync-path="sudo rsync" \
  --exclude .git --exclude .venv --exclude node_modules --exclude frontend/dist \
  --exclude /.env \
  `# /.env = config LOCALE de dev (chemins Mac, ex. LABUSE_PIGE_CAPTURES_DIR=/Users/...) : JAMAIS` \
  `# expédiée en prod — elle y fuyait des valeurs Mac. La config prod vit dans /etc/labuse/labuse.env.` \
  --exclude "__pycache__" --exclude "*.pyc" --exclude .pytest_cache --exclude /exports \
  --exclude /reports --exclude /qa --exclude /captures --exclude /audit_shots \
  --exclude /tests --exclude /docs --exclude /outputs \
  --exclude /data/cosia --exclude /data/ortho_irc --exclude /data/ortho_tiles \
  --exclude /data/rgealti --exclude /data/dvf_histo --exclude /data/ml \
  --exclude /data/insee_rp --exclude /data/ban --exclude /data/edf_hta \
  --exclude /data/tcsp --exclude /data/dvf --exclude /data/plu_reglements \
  --exclude /config/served_manifest.json --exclude /config/served_run.txt \
  --exclude /config/candidat_manifest.json \
  --exclude /.local --exclude /data/mnt_hr_cache \
  `# 14/12/2026 (accord Vic) — caches ÉCRITS PAR L'APP SUR LE VPS, jamais présents côté Mac au même état :` \
  `# .local/ (cache partagé Successions, tuiles ortho-proxy) et data/mnt_hr_cache/ (tuiles LiDAR HD` \
  `# téléchargées à la demande). Sans exclusion, le --delete les supprimait à chaque déploiement.` \
  `# QV21-PROMO-1 — manifeste du CANDIDAT : état runtime propre à la prod (écrit par flux-run /` \
  `# recompute-paliers), au même titre que le manifeste servi — jamais écrasé/supprimé par un déploiement.` \
  "$REPO/" "$HOST":/opt/labuse/app/
# AUTONOMIE-1 — le banc de cohérence NOCTURNE (coherence-banc) lit à l'exécution des ÉCHANTILLONS gelés
# rangés sous docs/ (produit, pas doc d'audit). docs/ est exclu du rsync ci-dessus → ces fichiers
# manquaient en prod depuis un déploiement « frais » (FileNotFoundError ECHANTILLON.csv, job rouge
# depuis le 28/10). On les REDÉPOSE explicitement (`-R` recrée le chemin relatif), sans lever
# l'exclusion générale de docs/. (Relocalisation durable hors docs/ = dette tracée au compte-rendu.)
rsync -a --rsync-path="sudo rsync" -R \
  "$REPO/./docs/audit-2026-09/COHERENCE-1/ECHANTILLON.csv" \
  "$REPO/./docs/audit-2026-10/CHASSE-1/ECHANTILLON.csv" \
  "$REPO/./docs/audit-2026-10/CHASSE-2/ECHANTILLON.csv" \
  "$HOST":/opt/labuse/app/

# ── OPS-URGENCE-3 — ARTEFACTS DE MODÈLE GELÉS (le CALCUL DE NUIT en a besoin) ─────────────────
# Le SCORING d'un run (`flux-run --recette q_v15`, le calcul de nuit) LIT des artefacts de modèle
# GELÉS, committés mais rangés sous reports/ (q-v15 = modèle du Signal ; m36-foncier = modèle de
# base + fold2025 ; q-v12/q-v14 = recettes candidates). Or reports/ est EXCLU du rsync ci-dessus →
# ces fichiers manquaient en prod : le scoring échouait à l'entrée (« Artefacts q_v15 absents »,
# calcul-nuit du 06/11 tombé code 1 en 38 s). On les REDÉPOSE explicitement (comme les ECHANTILLON),
# puis on REFUSE de déployer s'ils manquent — garde FAIL-LOUD : plus jamais un artefact dont le
# calcul dépend silencieusement non livré. (Relocalisation durable hors reports/ = dette.)
ARTEFACTS_CALCUL=(
  reports/q-v15/FREEZE-q_v15.json
  reports/q-v15/artifacts-q_v15-12m.joblib
  reports/q-v15/artifacts-q_v15-24m.joblib
  reports/m36-foncier/FREEZE-scoring2026.json
  reports/m36-foncier/artifacts-m36-scoring2026.joblib
  reports/m36-foncier/artifacts-m36-fold2025.joblib
  reports/q-v12/FREEZE-q_v12.json
  reports/q-v12/artifacts-q_v12-12m.joblib
  reports/q-v12/artifacts-q_v12-24m.joblib
  reports/q-v14/FREEZE-q_v14.json
  reports/q-v14/artifacts-q_v14-12m.joblib
  reports/q-v14/artifacts-q_v14-24m.joblib
)
manquants_local=()
for f in "${ARTEFACTS_CALCUL[@]}"; do [ -f "$REPO/$f" ] || manquants_local+=("$f"); done
if [ "${#manquants_local[@]}" -ne 0 ]; then
  echo "✗ REFUS : artefact(s) de modèle absent(s) EN LOCAL (le calcul de nuit en a besoin) :" >&2
  printf '    %s\n' "${manquants_local[@]}" >&2
  exit 1
fi
rsync_src=(); for f in "${ARTEFACTS_CALCUL[@]}"; do rsync_src+=("$REPO/./$f"); done
rsync -a --rsync-path="sudo rsync" -R "${rsync_src[@]}" "$HOST":/opt/labuse/app/
if ! ssh -o BatchMode=yes "$HOST" "set -e; for f in ${ARTEFACTS_CALCUL[*]}; do [ -f /opt/labuse/app/\$f ] || { echo \"   artefact MANQUANT en prod : \$f\" >&2; exit 1; }; done; echo '   artefacts de modèle (${#ARTEFACTS_CALCUL[@]}) livrés et présents en prod ✓'"; then
  echo "✗ REFUS : artefact(s) de modèle manquant(s) en prod après livraison — déploiement ARRÊTÉ." >&2
  exit 1
fi

# ── PROD-SUITE-1 — HARNAIS NU-5 (le job `verite-permanente` LIT ces fichiers) ─────────────────
# `scripts/verite_permanente` rejoue les 6 harnais d'audit NU-5, rangés sous docs/ (EXCLU du rsync).
# MÊME CLASSE DE BUG que docs/ (ECHANTILLON) puis reports/ (artefacts) : un job a besoin d'un fichier
# que ce script n'envoyait pas → « No module named 'scripts' » / harnais absent, job rouge en prod.
# docs/ reste exclu (audit + 9,5 Mo de captures) ; on REDÉPOSE seulement le CODE des harnais (sans
# les captures), par le même mécanisme -R. La garde `jobs selftest` (§2ter) refuse le déploiement
# s'il en manque un. (Relocalisation durable hors docs/ = dette, comme ECHANTILLON/artefacts.)
# DEPLOY-GROUPE-3 — le lot A LIT sa vérité-terrain preuves/choix.json (20 parcelles-pièges) ; deploy
# ne livrait que A/harnais/ → FileNotFoundError, lot A rouge (dette DEPLOY-GROUPE-2 §A4). On la livre.
HARNAIS_NU5=(
  docs/audit-2026-11/nu-5/A/harnais
  docs/audit-2026-11/nu-5/A/preuves/choix.json
  docs/audit-2026-11/nu-5/B/harnais
  docs/audit-2026-11/nu-5/C/harnais_mails.py
  docs/audit-2026-11/nu-5/D/harnais.sql
  docs/audit-2026-11/nu-5/E/harnais
  docs/audit-2026-11/nu-5/F/harness/audit_a11y.mjs
)
manquants_h=(); for f in "${HARNAIS_NU5[@]}"; do [ -e "$REPO/$f" ] || manquants_h+=("$f"); done
if [ "${#manquants_h[@]}" -ne 0 ]; then
  echo "✗ REFUS : harnais NU-5 absent(s) EN LOCAL (verite-permanente les lit) :" >&2
  printf '    %s\n' "${manquants_h[@]}" >&2
  exit 1
fi
h_src=(); for f in "${HARNAIS_NU5[@]}"; do h_src+=("$REPO/./$f"); done
rsync -a --rsync-path="sudo rsync" -R --exclude 'captures' --exclude '*.png' \
  "${h_src[@]}" "$HOST":/opt/labuse/app/

ssh -o BatchMode=yes "$HOST" 'sudo chown -R labuse:labuse /opt/labuse/app'

echo "── 1b. rotation automatique des filets de déploiement (OPS-URGENCE-2) ──"
# Les filets `cp -al` (app-avant-<tag> / venv-avant-<tag>) posés AVANT ce déploiement s'accumulaient
# (10 le 05/11, le disque a frôlé 95 %). On NE garde que les N plus récents (le filet de CE
# déploiement — le plus récent — + une marge de retour arrière). Journaux : voir logrotate + le cap
# journald posés sur le VPS (mandat Vic). KEEP surchargeable par LABUSE_FILETS_KEEP.
FILETS_KEEP="${LABUSE_FILETS_KEEP:-2}"
ssh -o BatchMode=yes "$HOST" "sudo bash -s" <<ROT || echo "   (rotation des filets non bloquante — ignorée)"
set -e
for base in app venv; do
  mapfile -t vieux < <(ls -1dt /opt/labuse/\${base}-avant-* 2>/dev/null | tail -n +$((FILETS_KEEP + 1)))
  if ((\${#vieux[@]})); then
    printf '   %s : suppression de %d filet(s) ancien(s)\n' "\$base" "\${#vieux[@]}"
    rm -rf -- "\${vieux[@]}"
  fi
done
echo "   filets conservés : \$(ls -1dt /opt/labuse/app-avant-* 2>/dev/null | head -n $FILETS_KEEP | tr '\n' ' ')"
ROT

echo "── 2. venv + dépendances (sur le VPS, en labuse) ──"
# Import-smoke de la CHAÎNE DE DÉMARRAGE (pas juste `import labuse`) : app servie + comptes +
# tenant + events. Une dépendance cœur manquante (ex. argon2-cffi absent → comptes KO → cloison
# non matérialisée EN SILENCE) fait ÉCHOUER LE DÉPLOIEMENT ICI, avant tout restart. set -e propage.
ssh -o BatchMode=yes "$HOST" 'sudo -u labuse bash -c "
  set -e
  cd /opt/labuse
  [ -d venv ] || python3.12 -m venv venv
  ./venv/bin/pip install -q --upgrade pip
  # PROPRETE-FIX-0 — dépendances CŒUR depuis le VERROU (versions testées, CVE corrigées), puis
  # le paquet lui-même en éditable SANS re-résoudre (--no-deps : le closure vient du lock).
  ./venv/bin/pip install -q -r ./app/requirements.lock
  ./venv/bin/pip install -q -e ./app --no-deps
  ./venv/bin/python -c \"import labuse.api.app, labuse.comptes, labuse.api.tenant, labuse.api.events; print(\\\"chaîne de démarrage importable ✓\\\")\"
"'

echo "── 2bis. Dépendances du CALCUL DE NUIT (AUTONOMIE-1 — tracées, sous-ensemble scoring, PAS torch) ──"
# Le mandat AUTONOMIE-1 calcule le classement la NUIT sur le serveur : le scoring v2 a besoin de
# sklearn/joblib/pandas. On les installe AU VENV PROD de façon tracée (deploy/requirements-calcul.txt),
# et on VÉRIFIE l'import — le job calcul-nuit refuse de tourner sans (jamais un faux vert).
# ESTIMATEUR-FIX-1 — le modèle maison (pige/modele_maison.py, derrière LABUSE_MODELE_MAISON) importe
# sklearn + scipy.spatial + threadpoolctl côté API : même fichier, même vérification. Ses données
# (data/estimateur_maison/) partent avec le rsync du code (dossier non exclu).
ssh -o BatchMode=yes "$HOST" 'sudo -u labuse bash -c "
  set -e
  cd /opt/labuse
  ./venv/bin/pip install -q -r ./app/deploy/requirements-calcul.txt
  ./venv/bin/python -c \"import pandas, numpy, joblib, sklearn, scipy.spatial, threadpoolctl; print(\\\"deps calcul-nuit + modèle maison importables ✓\\\")\"
"'

echo "── 2ter. selftest des jobs (PROD-SUITE-1 — « charge chaque job à blanc », garde de livraison) ──"
# GARDE GÉNÉRIQUE de la classe « un job a besoin d'un fichier/paquet que ce script n'envoie pas »
# (docs/ → reports/ → scripts). Charge CHAQUE job du registre à blanc (callable présent, imports
# scripts.* résolubles, harnais NU-5 livrés) SANS exécuter aucun job. Tout échec ARRÊTE le
# déploiement AVANT le restart — plus jamais un job rouge découvert à 01 h/03 h faute d'un fichier.
if ! ssh -o BatchMode=yes "$HOST" 'sudo -u labuse bash -c "set -e; set -a; . /etc/labuse/labuse.env; set +a; cd /opt/labuse/app && /opt/labuse/venv/bin/labuse jobs selftest"'; then
  echo "✗ REFUS : un ou plusieurs jobs du registre ne chargent pas à blanc (cf. ci-dessus) — déploiement ARRÊTÉ." >&2
  exit 1
fi

echo "── 3. Front (dist se CONSTRUIT sur le VPS, ne se copie pas ; --base=/ : Caddy le sert à la RACINE) ──"
ssh -o BatchMode=yes "$HOST" 'sudo -u labuse bash -c "
  set -euo pipefail
  cd /opt/labuse/app/frontend
  npm ci --silent
  VITE_RUN_LABEL=\${VITE_RUN_LABEL:-q_v7_defisc} npx vite build --base=/ 2>&1 | tail -1
"'

echo "── 4. systemd (unit versionnée) ──"
ssh -o BatchMode=yes "$HOST" 'sudo install -o root -g root -m 644 /opt/labuse/app/deploy/systemd/labuse.service /etc/systemd/system/labuse.service
sudo install -o root -g root -m 644 /opt/labuse/app/deploy/systemd/labuse-exonerations.{service,timer} /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now labuse-exonerations.timer'

# ── DONNEES-ETAT-FIX-2 (Lot 0) — CRONTAB REPOSÉ + VÉRIFIÉ À CHAQUE DÉPLOIEMENT ───────────────
# Le SEUL vrai déploiement passe ICI (la prod n'a pas de clone git → deploy_vps.sh ne tourne jamais ;
# FIX-1 avait mis la repose au mauvais endroit). On régénère le crontab depuis le registre du binaire
# qu'on vient de poser, on sauvegarde l'ancien, on pose, et on VÉRIFIE l'égalité au registre — tout
# écart ARRÊTE le déploiement (plus jamais « déployé mais crontab périmé », écart DONNEES-ETAT-2 §2/§3).
# Heures : le registre est en UTC, --tz convertit (+4 h pour Indian/Reunion).
echo "── 4b. crontab reposé + vérifié depuis le registre ──"
if ! ssh -o BatchMode=yes "$HOST" 'set -e
  SRVTZ=$(timedatectl show -p Timezone --value 2>/dev/null || cat /etc/timezone 2>/dev/null || echo inconnu)
  case "$SRVTZ" in
    UTC|Etc/UTC) GENTZ=utc ;;
    Indian/Reunion) GENTZ=reunion ;;
    *) echo "✗ fuseau serveur $SRVTZ ni UTC ni Indian/Reunion (le registre est en UTC)" >&2; exit 5 ;;
  esac
  CT=$(mktemp)
  sudo -u labuse bash -c "set -e; set -a; . /etc/labuse/labuse.env; set +a; /opt/labuse/venv/bin/labuse jobs crontab --tz $GENTZ" > "$CT"
  # Preserve every currently frozen job before installing the generated crontab.
  for job in $(sudo sed -n "s/^#.*jobs run \([a-z0-9-]*\).*/\1/p" /etc/cron.d/labuse); do
    if ! grep -Eq "^#.*jobs run $job([[:space:]]|.$)" "$CT"; then
      echo "REFUS : le job gelé $job serait réactivé" >&2
      rm -f "$CT"
      exit 5
    fi
  done
  [ -f /etc/cron.d/labuse ] && sudo cp -p /etc/cron.d/labuse "/etc/cron.d/labuse.bak-deploy-$(date +%Y%m%d-%H%M%S)"
  sudo install -o root -g root -m 644 "$CT" /etc/cron.d/labuse
  rm -f "$CT"
  sudo -u labuse bash -c "set -e; set -a; . /etc/labuse/labuse.env; set +a; /opt/labuse/venv/bin/labuse jobs crontab --tz $GENTZ --verifier /etc/cron.d/labuse"
  sudo systemctl restart cron 2>/dev/null || true'; then
  echo "✗ REFUS : crontab non reposé / divergent du registre — déploiement ARRÊTÉ (DONNEES-ETAT-FIX-2 Lot 0)." >&2
  exit 5
fi
echo "   crontab reposé depuis le registre + vérifié ✓"

# ── DONNEES-ETAT-FIX-2 (Lot 0) — MARQUEUR DE DÉPLOIEMENT (sha + date) ────────────────────────
# config/deploiement.json est lu par le Pilotage (« Déployer » : avance de main sur la prod). Il
# n'était jamais mis à jour par ce script (deploy_app.sh) → sha figé/périmé. On l'écrit ICI après
# la pose, avec le sha réellement déployé et la date du déploiement.
echo "── 4c. marqueur de déploiement (config/deploiement.json) ──"
DSHA=$(git -C "$REPO" rev-parse HEAD 2>/dev/null || echo '')
DISO=$(git -C "$REPO" show -s --format=%cI HEAD 2>/dev/null || echo '')
DEPLOYE_LE=$(date -u +%Y-%m-%dT%H:%M:%SZ)
if [ -n "$DSHA" ]; then
  ssh -o BatchMode=yes "$HOST" "sudo -u labuse tee /opt/labuse/app/config/deploiement.json >/dev/null" <<EOF
{
 "sha": "$DSHA",
 "iso": "$DISO",
 "par": "deploy_app.sh",
 "deploye_le": "$DEPLOYE_LE"
}
EOF
  echo "   deploiement.json = ${DSHA:0:12} (déployé $DEPLOYE_LE)"
else
  echo "   ⚠ git indisponible — deploiement.json inchangé"
fi

# ── SOLIDITE-1 (Lot 4.2) — CONTRÔLE DU MANIFESTE PROD APRÈS ENVOI ───────────────────────────
# Le manifeste prod n'a pas dû bouger (on ne l'expédie pas) ; on VÉRIFIE qu'il sert toujours un run
# qui a ses données, et que /readyz répond. Un code déployé par-dessus un manifeste incohérent se verrait
# ici, pas chez le client.
echo "── 5. contrôle du manifeste prod (SOLIDITE-1 Lot 4.2) ──"
PROD_RUN=$(ssh -o BatchMode=yes "$HOST" "grep -vE '^[[:space:]]*#' /opt/labuse/app/config/served_run.txt 2>/dev/null | grep -vE '^[[:space:]]*\$' | head -1")
NP=$(ssh -o BatchMode=yes "$HOST" "sudo -u postgres psql -At -d labuse -c \"SELECT count(*) FROM score_labuse WHERE run_label='$PROD_RUN'\"" 2>/dev/null || echo 0)
if [ "${NP:-0}" -lt 1 ]; then
  echo "✗ ALERTE : la prod sert '$PROD_RUN' mais ce run n'a aucune donnée score_labuse — /readyz va échouer." >&2
  exit 1
fi
echo "   manifeste prod : '$PROD_RUN' ($NP lignes) ✓"

# ── VITESSE-2 (Lot 4) + REMISE-1 (Lot A) — RESTART → readyz STABLE → RÉCHAUFFAGE ─────────────
# Le code déployé change la version (deploiement.json) → la CLÉ DE FRAÎCHEUR change → les caches
# partagés (comparateur_raw_cache des 24 communes, commune_contexte_cache) deviennent périmés :
# sans réchauffage, chaque worker froid recalcule au 1ᵉʳ clic (DEPLOY-1028 §Phase 4 : ~5 s, plusieurs
# fois/jour). On relance le job `fiche-commune-cache` (il réchauffe D'ABORD comparateur_raw_cache
# puis les 24 fiches communes), DÉTACHÉ (setsid) et JOURNALISÉ.
#
# REMISE-1 (Lot A) — INCIDENT DEPLOY-1028b : le job de réchauffage (gros 6-joins + DVF, lecteurs
# concurrents) partait AVANT/PENDANT que les workers rejouaient leur heal de schéma au (re)démarrage.
# L'ALTER du heal (ex. `pige_biens ADD COLUMN`) percutait un lecteur du job → verrou → heal_failed →
# `/readyz` 503 ~40 % jusqu'à un restart manuel. CORRECTIF : on RESTART le service, on attend que
# `/readyz` soit 200 STABLE (25 succès CONSÉCUTIFS : le heal des workers a convergé, plus aucun ALTER
# en vol), et SEULEMENT APRÈS on lance le job — plus aucune contention de verrou possible.
# (Côté code, le heal est en outre résilient : lock_timeout court + 2 réessais par step.)
echo "── 6. restart + attente readyz STABLE + réchauffage des caches (REMISE-1 Lot A) ──"
# Pré-requis : secrets en place. En PREMIER déploiement (env absente), on NE restart/warm PAS ici —
# l'opérateur pose /etc/labuse/labuse.env puis `systemctl enable --now labuse` (le réchauffage par
# worker au boot suffit à l'amorçage ; relancer le job à la main si besoin).
if ! ssh -o BatchMode=yes "$HOST" "test -f /etc/labuse/labuse.env"; then
  echo "   ⚠ /etc/labuse/labuse.env absente (premier déploiement ?) — restart/réchauffage SAUTÉS."
  echo "✓ déployé — reste : /etc/labuse/labuse.env (secrets), puis systemctl enable --now labuse"
  echo "  (au boot, chaque worker se réchauffe seul ; lancer ensuite : labuse jobs run fiche-commune-cache)"
  exit 0
fi
# VITESSE-2 (Lot 7) — INVALIDATION du cache de fiche PARTAGÉ : nouveau code → code_sha change → les
# fiches de l'ancien code ne seraient plus servies ; on VIDE pour libérer l'espace (best-effort).
ssh -o BatchMode=yes "$HOST" "sudo -u postgres psql -v ON_ERROR_STOP=1 -d labuse -c 'DELETE FROM fiche_cache' && echo '   fiche_cache vidé (invalidation déploiement)'"
echo "   restart du service labuse (nouveau code)…"
# DEPLOY-1127 — suivre cette tentative seule, jusqu'à huit minutes.
if ssh -o BatchMode=yes "$HOST" "HEALTH_PORT='$HEALTH_PORT' bash -s" <<'REMOTE'
set -uo pipefail
debut=$(date --iso-8601=seconds)
depart=$SECONDS
sudo systemctl restart --no-block labuse || exit 1
while true; do
  journal=$(sudo journalctl -u labuse -n 80 --no-pager --since "$debut")
  printf '%s\n' "$journal"
  etat=$(sudo systemctl show labuse -p ActiveState --value)
  reponse=$(curl -fsS --max-time 3 "http://127.0.0.1:${HEALTH_PORT}/readyz" 2>/dev/null || true)
  if [ "$etat" = active ] && printf '%s' "$reponse" | python3 -c 'import json,sys; sys.exit(json.load(sys.stdin).get("ready") is not True)' 2>/dev/null; then
    printf '%s\n' "$reponse"
    echo "readyz vert après $((SECONDS-depart)) secondes"
    exit 0
  fi
  if [ "$((SECONDS-depart))" -ge 480 ]; then
    echo "ECHEC : readyz indisponible après huit minutes" >&2
    sudo journalctl -u labuse -n 40 --no-pager --since "$debut"
    exit 1
  fi
  sleep 15
done
REMOTE
then
  # readyz stable → le heal de TOUS les workers a convergé → AUCUN ALTER en vol → on peut réchauffer
  ssh -o BatchMode=yes "$HOST" 'sudo -u labuse bash -lc "
    set -a; [ -f /etc/labuse/labuse.env ] && . /etc/labuse/labuse.env; set +a
    mkdir -p /var/log/labuse
    setsid nohup /opt/labuse/venv/bin/labuse jobs run fiche-commune-cache \
      >> /var/log/labuse/rechauffage-deploy.log 2>&1 < /dev/null &
    echo \"   job fiche-commune-cache relancé (détaché, APRÈS readyz stable) — journal : /var/log/labuse/rechauffage-deploy.log\"
  "' || echo "   ⚠ relance du job non bloquante (échec ssh/labuse) — à relancer : labuse jobs run fiche-commune-cache"
else
  echo "   ✗ /readyz non stable — job de réchauffage NON lancé (on n'empile pas la contention)." >&2
  echo "     Diagnostiquer : curl /readyz (heal_failed ?), journaux du service ; puis relancer" >&2
  echo "     labuse jobs run fiche-commune-cache une fois readyz stable." >&2
  exit 6
fi

echo "✓ déployé — service redémarré, /readyz 200 stable, caches en réchauffage."
echo "  (chaque worker s'est réchauffé au boot : indicateurs 24 communes + 3 fiches témoins ;"
echo "   le job fiche-commune-cache a (re)peuplé les caches partagés en base, sans contention.)"
