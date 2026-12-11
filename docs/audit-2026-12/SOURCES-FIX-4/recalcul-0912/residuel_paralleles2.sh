#!/bin/bash
# Étape 4 en parallèle : 5 workers sur le MÊME run 19 (--into-run, jamais le servi), même code (HEAD inchangé).
cd /Users/openclaw/Desktop/labuse-sources-fix4
D=docs/audit-2026-12/SOURCES-FIX-4/recalcul-0912
export PYTHONPATH=src LABUSE_DATABASE_URL=postgresql+psycopg://openclaw@localhost:5432/labuse PGOPTIONS="-c statement_timeout=3h"
hooks(){ ps aux | grep -E "pre-push|husky|pytest|vitest" | grep -v grep | wc -l | tr -d ' '; }
while :; do if [ "$(hooks)" = 0 ]; then sleep 60; [ "$(hooks)" = 0 ] && break; fi; sleep 120; done
echo "$(date '+%F %T') relance 5 workers résiduel décalés de 120 s (DDL concurrente) (HEAD $(git rev-parse --short HEAD))" >> $D/journal.txt
for i in 0 1 2 3 4; do
  nohup nice -n 10 /Users/openclaw/Desktop/labuse/.venv/bin/python -m labuse.cli compute-residuel \
    --parcelles-fichier $D/residuel-part2-$i.txt --into-run 19 > $D/residuel-worker2-$i.log 2>&1 &
  sleep 120
done
wait
