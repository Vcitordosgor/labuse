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

# SUITE (09/12 soir) : étape 4 terminée en parallèle (5 workers --into-run 19, fichiers residuel-part-*.txt).
TS=$(cat $D/ts.txt)          # même suffixe de sauvegarde que le premier passage
SEQ=19
log "SUITE recalcul — attente des workers résiduel"
while pgrep -f "residuel_paralleles2.sh" >/dev/null || pgrep -f "compute-residuel --parcelles-fichier" >/dev/null; do sleep 60; done
N=$(psql -X -At -d labuse -c "select count(*) from parcel_residuel_runs where run_seq=19")
MANQ=$(psql -X -At -d labuse -c "select count(*) from parcels p where p.cadastre_disparue_le is null and not exists (select 1 from parcel_residuel_runs r where r.run_seq=19 and r.parcel_id=p.id)")
log "résiduel run 19 : $N lignes, $MANQ parcelle(s) en vigueur manquante(s)"
[ "$MANQ" = "0" ] || { log "ARRÊT : résiduel incomplet ($MANQ manquantes)"; echo "ARRET residuel incomplet" > $ETAT; exit 4; }
grep -h "erreur(s)" $D/residuel-worker2-*.log | tee -a $D/journal.txt
echo "$SEQ" > $D/residuel_seq.txt
cat config/served_manifest.json > $D/manifeste_avant_suite.json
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
cmp config/served_manifest.json $D/manifeste_avant_suite.json && log "manifeste servi inchangé"
psql -X -At -d labuse -c "select 'résiduel servi', run_seq from residuel_runs where is_served" | tee -a $D/journal.txt
disque "fin"
log "FIN recalcul"; echo "FINI" > $ETAT
