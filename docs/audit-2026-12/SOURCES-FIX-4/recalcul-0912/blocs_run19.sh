#!/bin/bash
# Accord Vic 10/12 : blocs recalculés sur le résiduel du run 19 (candidat), APRÈS le classement.
# Le classement (scoring/, p_v2, flux-run, score-labuse) ne lit ni parcel_blocs ni parcel_bloc_membres.
# LABUSE_RESIDUEL_RUN_SEQ ne pose qu'un réglage de session : residuel_runs.is_served et le manifeste ne bougent pas.
set -uo pipefail
cd /Users/openclaw/Desktop/labuse-sources-fix4
D=docs/audit-2026-12/SOURCES-FIX-4/recalcul-0912
export PYTHONPATH=src LABUSE_DATABASE_URL=postgresql+psycopg://openclaw@localhost:5432/labuse PGOPTIONS="-c statement_timeout=3h"
log(){ echo "$(date '+%F %T') $*" | tee -a $D/journal.txt; }
SUITE=$(cat $D/pid.txt)
while kill -0 $SUITE 2>/dev/null; do sleep 60; done
grep -q '^FINI' $D/etat.txt || { log "BLOCS run 19 NON lancés : le recalcul ne s'est pas terminé ($(cat $D/etat.txt))"; exit 1; }
hooks(){ ps aux | grep -E "pre-push|husky|pytest|vitest" | grep -v grep | grep -v recalcul | wc -l | tr -d ' '; }
while :; do if [ "$(hooks)" = 0 ]; then sleep 60; [ "$(hooks)" = 0 ] && break; fi; sleep 120; done
L=$(df -k / | tail -1 | awk '{printf "%.2f", $4/1048576}'); log "[disque] avant blocs run 19 : $L Gio libres"
awk "BEGIN{exit !($L < 4)}" && { log "PAUSE blocs : moins de 4 Gio"; exit 3; }
TS=$(date +%Y%m%d_%H%M%S)
for t in parcel_blocs parcel_bloc_membres; do
  psql -X -q -v ON_ERROR_STOP=1 -d labuse -c "SET statement_timeout='1h'; CREATE TABLE ${t}_bak_blocs18__$TS AS TABLE $t;" && log "  sauvegarde ${t}_bak_blocs18__$TS"
done
cp config/served_manifest.json $D/manifeste_avant_blocs.json
SERVI=$(psql -X -At -d labuse -c "select run_seq from residuel_runs where is_served")
log "=== blocs sur résiduel run 19 (LABUSE_RESIDUEL_RUN_SEQ=19)"
LABUSE_RESIDUEL_RUN_SEQ=19 nice -n 10 /Users/openclaw/Desktop/labuse/.venv/bin/python -m labuse.cli blocs-build 2>&1 | tail -8 | tee -a $D/journal.txt
RC=${PIPESTATUS[0]}
cmp -s config/served_manifest.json $D/manifeste_avant_blocs.json && log "manifeste servi inchangé" || log "ALERTE manifeste servi modifié"
[ "$(psql -X -At -d labuse -c "select run_seq from residuel_runs where is_served")" = "$SERVI" ] && log "résiduel servi inchangé ($SERVI)" || log "ALERTE résiduel servi modifié"
[ $RC = 0 ] && { log "FIN blocs run 19"; echo "FINI blocs" > $D/etat_blocs.txt; } || { log "ERREUR blocs run 19 (rc $RC)"; echo "ERREUR blocs" > $D/etat_blocs.txt; }
