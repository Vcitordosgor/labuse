#!/bin/bash
# RECALCUL 09/12 (accord Vic) — Mac uniquement, branche fix/sources-fix-4. Le run servi ne change pas.
# Ordre CORRIGÉ par rapport à PLAN-RECALCUL.md §2 (dépendances lues dans le code) :
#   build_static lit parcel_v_score + parcel_residuel ; filtre_bati lit parcel_residuel + parcel_zone_plu.
# Les scripts bascule_m28.py / bascule_bati_revele.py (cités par erreur au plan) ne sont PAS lancés :
# ce sont des bascules de scoring historiques. On appelle les constructeurs (build_parcel_*).
set -euo pipefail
cd /Users/openclaw/Desktop/labuse-sources-fix4
D=docs/audit-2026-12/SOURCES-FIX-4/recalcul-0912
export PYTHONPATH=src
export LABUSE_DATABASE_URL=postgresql+psycopg://openclaw@localhost:5432/labuse
export PGOPTIONS="-c statement_timeout=3h"      # plafond sur toute requête (db.make_engine le reprend)
PY="nice -n 10 /Users/openclaw/Desktop/labuse/.venv/bin/python"
LAB="$PY -m labuse.cli"
TS=$(date +%Y%m%d_%H%M%S)
ETAT=$D/etat.txt

log(){ echo "$(date '+%F %T') $*" | tee -a $D/journal.txt; }
libre(){ df -k / | tail -1 | awk '{printf "%.2f", $4/1048576}'; }
disque(){  # $1 = étape ; pause (arrêt) sous 4 Gio
  local l; l=$(libre); log "[disque] $1 : $l Gio libres"
  if awk "BEGIN{exit !($l < 4)}"; then log "PAUSE : moins de 4 Gio libres ($l) — arrêt"; echo "PAUSE disque $1" > $ETAT; exit 3; fi
}
hooks(){ ps aux | grep -E "pre-push|husky|pytest|vitest" | grep -v grep | grep -v recalcul | wc -l | tr -d ' '; }
sans_hook(){  # deux contrôles à une minute d'écart, sans hook
  while :; do
    if [ "$(hooks)" = 0 ]; then sleep 60; [ "$(hooks)" = 0 ] && return 0; fi
    log "hook en cours — attente"; sleep 120
  done
}
bak(){  # sauvegarde avant remplacement sur place
  for t in "$@"; do
    if psql -X -At -d labuse -c "select to_regclass('public.$t')" | grep -q .; then
      psql -X -q -v ON_ERROR_STOP=1 -d labuse -c "SET statement_timeout='1h'; CREATE TABLE ${t}_bak_recalc__$TS AS TABLE $t;"
      log "  sauvegarde ${t}_bak_recalc__$TS"
    fi
  done
}
etape(){ echo "EN COURS $1" > $ETAT; disque "avant $1"; sans_hook; log "=== $1"; }

log "DÉBUT recalcul (TS $TS) — HEAD $(git rev-parse --short HEAD)"
psql -X -At -d labuse -c "select 'résiduel servi', run_seq from residuel_runs where is_served" | tee -a $D/journal.txt
cat config/served_manifest.json > $D/manifeste_avant.json

etape "1 parcel_zone_plu"
bak parcel_zone_plu parcel_zone_plu_version
$PY - <<'EOF' 2>&1 | tee -a $D/journal.txt
from labuse.db import session_scope
from labuse.api.tiles import build_parcel_zone_plu
with session_scope() as s:
    print("parcel_zone_plu :", build_parcel_zone_plu(s)); s.commit()
EOF

etape "2 viabilisation"
bak parcel_viabilisation
$LAB viabilisation 2>&1 | tail -20 | tee -a $D/journal.txt

etape "3 PAU, AU, V-score, bâti révélé"
bak commune_pau parcel_pau parcel_au_statut parcel_v_score parcel_bati_revele
$LAB rnu-pau 2>&1 | tail -8 | tee -a $D/journal.txt
$LAB compute-au-ouverture 2>&1 | tail -8 | tee -a $D/journal.txt
$LAB score-v-compute 2>&1 | tail -8 | tee -a $D/journal.txt
$PY - <<'EOF' 2>&1 | tee -a $D/journal.txt
from labuse.db import session_scope
from labuse.faisabilite.bati_revele import build_parcel_bati_revele
with session_scope() as s:
    print("bati_revele :", build_parcel_bati_revele(s)); s.commit()
EOF

etape "4 résiduel (nouveau run, NON servi)"
$LAB compute-residuel --ile --new-run "recalc_0912" 2>&1 | tail -15 | tee -a $D/journal.txt
SEQ=$(psql -X -At -d labuse -c "select max(run_seq) from residuel_runs where label='recalc_0912'")
[ -n "$SEQ" ] || { log "résiduel : run introuvable"; exit 4; }
log "résiduel nouveau run_seq=$SEQ"; echo "$SEQ" > $D/residuel_seq.txt

etape "5 filtre bâti + p_model (résiduel servi)"
bak parcel_filtre_bati p_model_frame p_model_mut_all p_model_mut_l2 p_model_permits p_model_bati p_model_static p_model_dataset
$PY - <<'EOF' 2>&1 | tee -a $D/journal.txt
from labuse.db import session_scope
from labuse.faisabilite.filtre_bati import build_parcel_filtre_bati
from labuse.scoring.p_model import sql as p_sql
with session_scope() as s:
    print("filtre_bati :", build_parcel_filtre_bati(s)); s.commit()
with session_scope() as s:
    p_sql.build_all(s); s.commit(); print("p_model build_all ok")
EOF

etape "6 blocs, renouvellement"
bak parcel_blocs parcel_bloc_membres parcel_renouvellement
$LAB blocs-build 2>&1 | tail -8 | tee -a $D/journal.txt
$LAB renouv 2>&1 | tail -8 | tee -a $D/journal.txt

etape "7 classement en dernier : q_v22_recalc (NON servi), résiduel run $SEQ"
bak p_model_ext_dataset p_model_ext_dvf p_model_ext_mut_all p_model_ext_mut_l2 p_model_ext_copro
LABUSE_RESIDUEL_RUN_SEQ=$SEQ $LAB flux-run --label q_v22_recalc --recette q_v15 2>&1 | tee -a $D/flux-run.log | tail -30 | tee -a $D/journal.txt
disque "après flux-run"
LABUSE_RESIDUEL_RUN_SEQ=$SEQ $LAB score-labuse --run q_v22_recalc 2>&1 | tail -20 | tee -a $D/journal.txt

etape "8 tuiles (label servi q_v20) + caches"
bak mvt_parcels
$LAB build-mvt --label q_v20 2>&1 | tail -8 | tee -a $D/journal.txt
psql -X -v ON_ERROR_STOP=1 -d labuse -c "SET statement_timeout='10min'; DELETE FROM mvt_tile_cache; DELETE FROM fiche_cache; DELETE FROM commune_contexte_cache;" 2>&1 | tee -a $D/journal.txt

# le run servi n'a pas bougé
cmp config/served_manifest.json $D/manifeste_avant.json && log "manifeste servi inchangé"
psql -X -At -d labuse -c "select 'résiduel servi', run_seq from residuel_runs where is_served" | tee -a $D/journal.txt
disque "fin"
log "FIN recalcul"; echo "FINI" > $ETAT
