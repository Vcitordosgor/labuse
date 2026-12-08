cd ~/Desktop/labuse-sources-fix4
export PYTHONPATH=src LABUSE_DATABASE_URL=postgresql+psycopg://openclaw@localhost:5432/labuse
D=docs/audit-2026-12/SOURCES-FIX-4/vic-0812
mkdir -p $D
chk(){ ps aux | grep -E "pre-push|coherence_run|git-hooks" | grep -v grep; }
for etape in essai application; do
  while :; do a=$(chk); sleep 60; b=$(chk); [ -z "$a$b" ] && break; echo "$(date +%T) hook en cours — j'attends"; done
  echo "$(date +%T) aucun hook (2 contrôles) — $etape"
  if [ $etape = essai ]; then
    ~/Desktop/labuse/.venv/bin/python scripts/sources_fix4_restaure_2018.py --essai --sortie $D/restaure-2018-essai.json || exit 1
  else
    ~/Desktop/labuse/.venv/bin/python scripts/sources_fix4_restaure_2018.py --sortie $D/restaure-2018.json || exit 1
  fi
done
echo "$(date +%T) fin"
