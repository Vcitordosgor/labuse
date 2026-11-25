#!/usr/bin/env bash
# OUTIL-COMMUNES-FIX-9 LOT B — relance SÛRE de l'app locale (API :8000 + front :5173).
#
# Corrige la cause du recontrôle ASTRA-6 (LOT A) : un `labuse api` long-running (reload=False) qui
# survit à une mise à jour du code → sert du code périmé, et des caches de réponses qui lui survivent.
# Ce script :
#   1. ARRÊTE l'API et le front, puis ATTEND que les ports soient réellement libres (SIGTERM → SIGKILL) ;
#   2. PURGE les caches de RÉPONSES de la base `labuse` (autorisé par Vic — CES caches et eux seuls,
#      listés ci-dessous) pour qu'aucune réponse calculée par l'ancien code ne survive ;
#   3. DÉMARRE l'API depuis le dépôt (REPO), puis VÉRIFIE, en échouant BRUYAMMENT sinon :
#        · /readyz == 200 (schéma sain, run servi présent) ;
#        · la révision du code RÉELLEMENT CHARGÉE par l'API (/readyz.code_rev, figée à l'import)
#          == le commit courant du dépôt (git HEAD) — plus de process survivant à une MAJ ;
#        · le run servi (/readyz.served_run.run) est annoncé (warn si ce n'est pas celui attendu).
#   4. (best-effort) REDÉMARRE le front.
#
# Caches de réponses VIDÉS (base `labuse`, uniquement ceux-là) :
#   · fiche_cache             — fiche parcelle (payload JSON servi)
#   · comparateur_raw_cache   — indicateurs bruts des 24 communes (Comparer + fiche commune)
#   · commune_contexte_cache  — contexte commune (bandeau/fiche commune)
#   · ia_cache                — réponses de l'assistant (dérivées de la fiche)
# N'est PAS touché : aucune table de DONNÉES (dvf_secteur_medianes, bilan_params, scores, zonage…).
#
# Usage :  scripts/relancer_local.sh
# Surcharge éventuelle :  LABUSE_REPO=/chemin  LABUSE_VENV=/chemin/.venv/bin  scripts/relancer_local.sh
set -u

REPO="${LABUSE_REPO:-$HOME/Desktop/labuse-main}"
VENV_BIN="${LABUSE_VENV:-$HOME/Desktop/labuse/.venv/bin}"
API_HOST="127.0.0.1"; API_PORT="8000"; FRONT_PORT="5173"
PY="$VENV_BIN/python"
LOG_DIR="${TMPDIR:-/tmp}"; API_LOG="$LOG_DIR/labuse-api.log"; FRONT_LOG="$LOG_DIR/labuse-front.log"

rouge() { printf '\033[31m✗ %s\033[0m\n' "$*" >&2; }
vert()  { printf '\033[32m✓ %s\033[0m\n' "$*"; }
info()  { printf '→ %s\n' "$*"; }
mourir() { rouge "$*"; echo "   (l'app N'EST PAS dans un état sûr — ne pas la montrer)"; exit 1; }

[ -d "$REPO/src/labuse" ] || mourir "dépôt introuvable : $REPO/src/labuse (définir LABUSE_REPO)"
[ -x "$PY" ] || mourir "python du venv introuvable : $PY (définir LABUSE_VENV)"

# ── 1. ARRÊT + ATTENTE que le port soit LIBRE (le cœur du correctif vs « lsof | xargs kill ») ────────
arreter_port() {
  local port="$1" label="$2" pids
  pids="$(lsof -tiTCP:"$port" -sTCP:LISTEN 2>/dev/null || true)"
  if [ -n "$pids" ]; then
    info "arrêt $label (:$port) — PID(s) $pids (SIGTERM)…"
    # shellcheck disable=SC2086
    kill $pids 2>/dev/null || true
  fi
  # ATTENDRE la libération effective du port (jusqu'à 20 s), puis SIGKILL en dernier recours.
  for _ in $(seq 1 40); do
    lsof -tiTCP:"$port" -sTCP:LISTEN >/dev/null 2>&1 || { [ -n "$pids" ] && vert "$label arrêté, :$port libre"; return 0; }
    sleep 0.5
  done
  pids="$(lsof -tiTCP:"$port" -sTCP:LISTEN 2>/dev/null || true)"
  if [ -n "$pids" ]; then
    rouge "$label (:$port) ne s'arrête pas — SIGKILL $pids"
    # shellcheck disable=SC2086
    kill -9 $pids 2>/dev/null || true
    for _ in $(seq 1 20); do
      lsof -tiTCP:"$port" -sTCP:LISTEN >/dev/null 2>&1 || { vert ":$port libre après SIGKILL"; return 0; }
      sleep 0.5
    done
    mourir "$label : :$port TOUJOURS occupé — refus de démarrer par-dessus (risque Errno 48)"
  fi
  return 0
}
arreter_port "$FRONT_PORT" "front"
arreter_port "$API_PORT" "API"

# ── 2. PURGE des caches de RÉPONSES (base `labuse`, autorisée) ───────────────────────────────────────
info "purge des caches de réponses (fiche_cache, comparateur_raw_cache, commune_contexte_cache, ia_cache)…"
( cd "$REPO" && PYTHONPATH=src "$PY" - <<'PYEOF'
from sqlalchemy import text
from labuse.db import engine
CACHES = ["fiche_cache", "comparateur_raw_cache", "commune_contexte_cache", "ia_cache"]
with engine().begin() as c:
    for t in CACHES:
        if c.execute(text("SELECT to_regclass(:t)"), {"t": t}).scalar():
            n = c.execute(text(f"DELETE FROM {t}")).rowcount
            print(f"   · {t}: {n} ligne(s) supprimée(s)")
        else:
            print(f"   · {t}: absente (rien à purger)")
PYEOF
) || mourir "purge des caches impossible (base injoignable ?) — corriger avant de servir"

# ── 3. DÉMARRAGE de l'API depuis le dépôt ────────────────────────────────────────────────────────────
HEAD="$(git -C "$REPO" rev-parse HEAD)"
info "démarrage de l'API depuis $REPO (git HEAD ${HEAD:0:12}) — journal : $API_LOG"
# </dev/null : les serveurs détachés ne partagent AUCUN fd avec ce script (sinon « relancer | tail »
# resterait ouvert tant que le serveur vit). disown : hors du suivi de job du shell.
( cd "$REPO" && PYTHONPATH=src nohup "$VENV_BIN/labuse" api --host "$API_HOST" --port "$API_PORT" </dev/null >"$API_LOG" 2>&1 & )

# Attendre que /readyz RÉPONDE (quel que soit le code), max 90 s.
READY_JSON=""; CODE=""
for _ in $(seq 1 180); do
  CODE="$(curl -s -o "$LOG_DIR/readyz.json" -w '%{http_code}' "http://$API_HOST:$API_PORT/readyz" 2>/dev/null || true)"
  [ -n "$CODE" ] && [ "$CODE" != "000" ] && { READY_JSON="$(cat "$LOG_DIR/readyz.json")"; break; }
  sleep 0.5
done
[ -n "$READY_JSON" ] || mourir "l'API ne répond pas sur /readyz après 90 s — voir $API_LOG"

# ── 3a. /readyz == 200 ────────────────────────────────────────────────────────────────────────────────
if [ "$CODE" != "200" ]; then
  echo "$READY_JSON" | "$PY" -m json.tool 2>/dev/null | head -40 || echo "$READY_JSON"
  mourir "/readyz = $CODE (≠ 200) — l'API est démarrée mais PAS saine (voir le JSON ci-dessus)"
fi
vert "/readyz = 200"

# ── 3b. révision CHARGÉE == git HEAD du dépôt ─────────────────────────────────────────────────────────
SERVED_REV="$(echo "$READY_JSON" | "$PY" -c 'import sys,json; print((json.load(sys.stdin).get("code_rev") or "").split(":")[-1])')"
RUN="$(echo "$READY_JSON" | "$PY" -c 'import sys,json; d=json.load(sys.stdin).get("served_run") or {}; print(d.get("run") or "")')"
[ -n "$SERVED_REV" ] || mourir "/readyz ne renvoie pas code_rev — l'API ne sait pas dire sa révision"
case "$HEAD" in
  "$SERVED_REV"*) vert "révision servie = $SERVED_REV == git HEAD ${HEAD:0:12} (le code de main EST servi)" ;;
  *) mourir "révision servie ($SERVED_REV) ≠ git HEAD (${HEAD:0:12}) — l'API sert un AUTRE code que le dépôt" ;;
esac

# ── 3c. run servi (warn, pas un échec : c'est une donnée, pas du code) ────────────────────────────────
EXPECTED_RUN="${LABUSE_EXPECTED_RUN:-}"
if [ -n "$RUN" ]; then
  if [ -n "$EXPECTED_RUN" ] && [ "$RUN" != "$EXPECTED_RUN" ]; then
    rouge "run servi = $RUN (attendu $EXPECTED_RUN) — vérifier la bascule de run"
  else
    vert "run servi = $RUN"
  fi
else
  rouge "run servi non annoncé par /readyz (served_run absent)"
fi

# ── 4. FRONT (best-effort) ────────────────────────────────────────────────────────────────────────────
if [ -d "$REPO/frontend" ]; then
  info "démarrage du front (vite :$FRONT_PORT) — journal : $FRONT_LOG"
  ( cd "$REPO/frontend" && nohup npm run dev </dev/null >"$FRONT_LOG" 2>&1 & )
  for _ in $(seq 1 60); do
    lsof -tiTCP:"$FRONT_PORT" -sTCP:LISTEN >/dev/null 2>&1 && { vert "front en écoute sur :$FRONT_PORT"; break; }
    sleep 0.5
  done
  lsof -tiTCP:"$FRONT_PORT" -sTCP:LISTEN >/dev/null 2>&1 || rouge "front pas encore en écoute (voir $FRONT_LOG) — l'API, elle, est saine"
fi

vert "RELANCE OK — API saine, code de ${HEAD:0:12} servi, caches de réponses purgés."
