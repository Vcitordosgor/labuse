#!/bin/bash
# Contrôles après recalcul (lecture seule) : témoins puis suite de cohérence complète.
cd /Users/openclaw/Desktop/labuse-sources-fix4
D=docs/audit-2026-12/SOURCES-FIX-4/recalcul-0912
export PYTHONPATH=src LABUSE_DATABASE_URL=postgresql+psycopg://openclaw@localhost:5432/labuse PGOPTIONS="-c statement_timeout=30min"
PY=/Users/openclaw/Desktop/labuse/.venv/bin/python
log(){ echo "$(date '+%F %T') $*" | tee -a $D/journal.txt; }
log "=== CONTRÔLES 1 : témoins"
$PY scripts/sources_fix4_temoins.py --instantane $D/temoins-apres-recalcul.json 2>&1 | tail -3 | tee -a $D/journal.txt
$PY scripts/sources_fix4_temoins.py --comparer docs/audit-2026-12/SOURCES-FIX-4/vic-0712/temoins-apres-chargements.json $D/temoins-apres-recalcul.json > $D/temoins-diff-recalcul.txt 2>&1
log "témoins : comparaison rc=$? , $(wc -l < $D/temoins-diff-recalcul.txt) lignes d'écart (réf. 07/12 22:21)"
log "=== CONTRÔLES 2 : suite de cohérence complète"
bash scripts/ci/coherence_run.sh > $D/coherence-recalcul.log 2>&1
log "cohérence rc=$? : $(grep -E 'passed|failed' $D/coherence-recalcul.log | tail -1)"
log "FIN CONTRÔLES 1-2"
