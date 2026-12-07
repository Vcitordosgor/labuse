#!/usr/bin/env bash
# =============================================================================
# LA BUSE — sauvegarde PostgreSQL (pg_dump quotidien + rotation locale courte)
# -----------------------------------------------------------------------------
# - Dump format custom compressé (pg_dump -Fc), nommage daté.
# - Écrit HORS du dossier applicatif (/var/backups/labuse par défaut).
# - Rotation : ne garde que les N plus récents (défaut 2) + garde-disque structurel (DISQUE-VPS-1)
#   + garde anti-rétrécissement (OPS-NUIT-1 : un dump 30 % plus petit n'évince jamais un bon).
# - Recommandation : pousser ensuite vers OVH Object Storage (voir fin de script).
# - AUCUNE suppression autre que la rotation des dumps datés de CE script.
#
# Usage :   deploy/scripts/backup_postgres.sh
# Cron   :   0 3 * * *  (3h du matin) — voir docs/DEPLOYMENT_OVH_VPS.md §11
# Auth DB :  via ~/.pgpass (chmod 600) ou PGPASSWORD/LABUSE_DB_*.
# =============================================================================
set -euo pipefail

BACKUP_DIR="${LABUSE_BACKUP_DIR:-/var/backups/labuse}"   # JAMAIS dans /opt/labuse/app
# DISQUE-VPS-1 — un dump « lean » pèse ~4,4 Go : défaut 7 → 4 (7×4,4 = 30 Go saturaient le disque).
# DONNEES-ETAT-FIX-1 (Lot E) — défaut 4 → 2 quotidiens : le dump réel pèse ~7 Go (pas 4,4) et le disque
# a atteint 94 % le 27/10 (écart 1). L'historique vit AILLEURS (le Mac rapatrie chaque matin + disque
# externe) ; le VPS ne garde qu'une courte fenêtre de reprise. Le job backup-postgres force déjà KEEP=2
# (BACKUP_ROTATION_N). LABUSE_BACKUP_KEEP (env) l'emporte toujours ; un garde-disque (ci-dessous) borne quoi qu'il arrive.
KEEP="${LABUSE_BACKUP_KEEP:-2}"                          # nb de dumps quotidiens conservés (Lot E : 2)
DB="${LABUSE_DB_NAME:-labuse}"
DB_USER="${LABUSE_DB_USER:-labuse}"
DB_HOST="${LABUSE_DB_HOST:-localhost}"
DB_PORT="${LABUSE_DB_PORT:-5432}"

command -v pg_dump >/dev/null || { echo "✗ pg_dump introuvable (postgresql-client-18)"; exit 2; }

mkdir -p "$BACKUP_DIR"
TS="$(date +%Y%m%d-%H%M%S)"
OUT="$BACKUP_DIR/labuse-${DB}-${TS}.dump"

# VP-002 (mandat VPS 27/08) — dump LEAN : la DATA des tables reconstructibles (dryrun/
# entraînement, ~16 Go, jamais saisies par l'utilisateur) est EXCLUE — schéma conservé,
# données rebâties par ingestion/scoring. Liste = _BACKUP_RECONSTRUCTIBLES de src/labuse/cli.py
# (GB-054) : à faire évoluer ENSEMBLE. Sans ça, 7 dumps quotidiens FULL saturent le disque.
EXCLUDES=""
for t in dryrun_cascade_results cascade_results p_model_dataset p_model_dataset_v2 \
         p_model_dataset_v2bis p_model_ext_dataset p_model_candidates score_snapshot_parcelles; do
    EXCLUDES="$EXCLUDES --exclude-table-data=$t"
done

# Schémas de RELIQUAT (snapshots de maintenance, ex. sauvegarde_20261006 posé par schema-parité-1) :
# le rôle de dump (labuse) n'a pas les droits dessus → pg_dump casse sur « permission denied for schema »
# (incident 07→12/10 : plus aucun dump produit). On les EXCLUT du dump — on NE les supprime PAS.
# Motif quoté (le `*` ne doit PAS être globé par le shell) ; passé en argument explicite à pg_dump.
# SAUVEGARDE-1207 — les schémas de MAINTENANCE posés par les mandats (labuse_bati_20261126,
# labuse_cache17_avant, maj_deal_risques_2611, maj_ban_liens_20261126…) sont des instantanés de travail,
# souvent propriété de postgres et illisibles par le rôle de dump : depuis le 22/11 ils (avec les tables
# *_bak_1127* de public) faisaient échouer le LOCK de pg_dump → AUCUN dump du 22/11 au 07/12. L'application
# ne vit QUE dans `public` : on exclut ces schémas en bloc (on NE les supprime PAS). Tableau : un argument
# pg_dump par motif.
EXCLUDE_SCHEMAS=('--exclude-schema=sauvegarde_*' '--exclude-schema=labuse_*' '--exclude-schema=maj_*')

# FIX-NU3-3 (K-SAV-01/05) — FILET PAR TABLE. Le 30/10→01/11, plus AUCUN dump pendant 3 jours : pg_dump
# pose un SEUL `LOCK TABLE` sur TOUTES les tables au démarrage et butait sur `pige_restauration_radarfix3`
# (propriétaire postgres, labuse sans SELECT) → « permission denied » → dump entier avorté. L'exclusion
# de schéma ci-dessus ne couvre PAS une table du schéma `public`. Ici, on DÉTECTE à l'avance toute table
# `public` que le rôle de dump ne peut pas lire et on l'EXCLUT nominativement : une table illisible ne
# fait plus tomber tout le dump — les ~301 autres (dont toute table NOUVELLE lisible, K-SAV-05) passent.
# Les exclusions sont RAPPORTÉES bruyamment (stderr + marqueur JSON) : il faut un GRANT SELECT (geste
# prod, DEPLOY-FINAL) pour les réintégrer — le dump ne fait plus silence dessus.
PSQL_BIN="${LABUSE_PSQL_BIN:-psql}"
EXCLUDE_TABLES=""
TABLES_EXCLUES=""
MARQUEUR_EXCLUES="$BACKUP_DIR/.dump-tables-exclues.json"
if command -v "$PSQL_BIN" >/dev/null 2>&1; then
    # Relations `public` NON lisibles par le rôle de dump (current_user) : candidates à casser le LOCK.
    # SAUVEGARDE-1207 — trois défauts corrigés :
    #  (1) l'ancienne requête `has_table_privilege(format('public.%I', tablename))` était évaluée AVANT le
    #      filtre schemaname='public' (ordre libre du planificateur) sur des tables d'AUTRES schémas →
    #      « relation public.bati_initial does not exist » → requête en erreur ;
    #  (2) cette erreur était MASQUÉE (2>/dev/null) : liste vide, aucune exclusion, pg_dump échouait ensuite
    #      sur plu_layer_archive / *_bak_1127* (propriétaire postgres) ;
    #  (3) les SÉQUENCES illisibles (plu_layer_archive_id_seq) cassaient aussi le dump.
    # Désormais : pg_class par OID, limité à `public` (jointure, pas de résolution par nom), test de droit
    # protégé par CASE (jamais évalué hors périmètre), tables ET séquences ; un échec de la requête
    # ARRÊTE le script en le disant (plus de liste vide silencieuse).
    FILET_SQL="SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
                WHERE n.nspname = 'public' AND c.relkind IN ('r','p','m','f','S')
                  AND (CASE WHEN c.relkind = 'S' THEN NOT has_sequence_privilege(current_user, c.oid, 'SELECT')
                            ELSE NOT has_table_privilege(current_user, c.oid, 'SELECT') END)
                ORDER BY c.relname"
    FILET_ERR="$(mktemp)"
    if ! FILET_OUT="$("$PSQL_BIN" -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB" -At -v ON_ERROR_STOP=1 \
            -c "$FILET_SQL" 2>"$FILET_ERR")"; then
        echo "✗ FILET PAR TABLE : la requête de contrôle des droits a ÉCHOUÉ — dump NON lancé :" >&2
        cat "$FILET_ERR" >&2
        rm -f -- "$FILET_ERR"
        exit 1
    fi
    rm -f -- "$FILET_ERR"
    while IFS= read -r t; do
        [ -z "$t" ] && continue
        EXCLUDE_TABLES="$EXCLUDE_TABLES --exclude-table=public.$t"
        TABLES_EXCLUES="$TABLES_EXCLUES $t"
    done <<< "$FILET_OUT"
    if [ -n "$TABLES_EXCLUES" ]; then
        echo "⚠ FILET PAR TABLE : table(s) public illisible(s) par le rôle de dump → exclue(s) pour ne" >&2
        echo "  pas faire échouer tout le dump :$TABLES_EXCLUES" >&2
        echo "  (restaurer l'exhaustivité = GRANT SELECT … TO $DB_USER ; geste prod DEPLOY-FINAL.)" >&2
        printf '{"quand":"%s","db":"%s","role":"%s","tables_exclues":[%s]}\n' \
            "$(date -u +%FT%TZ)" "$DB" "$DB_USER" \
            "$(echo "$TABLES_EXCLUES" | tr -s ' ' '\n' | sed '/^$/d' | sed 's/.*/"&"/' | paste -sd, -)" \
            > "$MARQUEUR_EXCLUES" 2>/dev/null || true
    else
        # aucune table illisible : effacer un éventuel marqueur périmé (le trou est refermé).
        rm -f -- "$MARQUEUR_EXCLUES" 2>/dev/null || true
    fi
else
    echo "⚠ psql introuvable : filet par table inactif (le dump échouera bruyamment si une table" >&2
    echo "  public est illisible — c'est le comportement sûr, pas de dump corrompu silencieux)." >&2
fi

# DISQUE-VPS-1 — GARDE-DISQUE avant dump : « tient dans le disque, garde toujours au moins le plus
# récent ». Si l'espace libre < 1,3 × le plus gros dump existant, on supprime les dumps quotidiens
# LES PLUS ANCIENS (jamais le plus récent) jusqu'à avoir la place. Structurel, indépendant de KEEP.
ensure_space() {
    local newest need_kb free_kb oldest
    mapfile -t EXIST < <(ls -1t "$BACKUP_DIR"/labuse-"${DB}"-*.dump 2>/dev/null)
    newest="${EXIST[0]:-}"
    [ -z "$newest" ] && return 0                         # aucun dump : rien à élaguer
    need_kb=$(( $(du -k "$newest" | cut -f1) * 13 / 10 ))
    while :; do
        free_kb=$(df -Pk "$BACKUP_DIR" | awk 'NR==2{print $4}')
        (( free_kb >= need_kb )) && break
        mapfile -t EXIST < <(ls -1t "$BACKUP_DIR"/labuse-"${DB}"-*.dump 2>/dev/null)
        (( ${#EXIST[@]} <= 1 )) && break                 # ne JAMAIS supprimer le dernier restant
        oldest="${EXIST[-1]}"
        echo "  garde-disque : espace serré (libre $((free_kb/1024)) Mo < besoin $((need_kb/1024)) Mo) → suppression $oldest"
        rm -f -- "$oldest"
    done
}
ensure_space

echo "▶ [$(date '+%F %T')] pg_dump $DB (lean) → $OUT"
# J+2 (incident 22/07 : un échec d'auth laissait un dump de 0 octet, silencieux jusqu'au pull) :
# le fichier raté est SUPPRIMÉ et le script échoue BRUYAMMENT ; un dump vide/illisible ne survit pas.
# shellcheck disable=SC2086 — $EXCLUDES / $EXCLUDE_TABLES sont des listes d'options construites ci-dessus.
# OPS-URGENCE-2 (mandat Vic) — RÉSILIENCE AU VERROU. Les 30/10→02/11, 4 nuits de backup ÉCHEC :
# pg_dump pose un LOCK TABLE ACCESS SHARE sur TOUTES les tables au démarrage ; pendant la fenêtre
# déploiement/heal, un ACCESS EXCLUSIVE concurrent (ALTER/build/bascule, ex. surface_d_events /
# spatial_layers_sub / tuyau_subdivise) le bloquait → le timeout externe du job tuait le dump →
# nuit perdue. La collision est TRANSITOIRE (le dump rejoué à la main le 02/11 à 16h33 passait).
# Désormais : (1) --lock-wait-timeout borne l'attente du verrou → échec PROPRE et rapide plutôt
# qu'un blocage jusqu'au couperet ; (2) on RÉESSAIE avec backoff → une collision passagère ne perd
# plus la sauvegarde de la nuit.
LOCK_WAIT="${LABUSE_BACKUP_LOCK_WAIT:-120s}"
RETRIES="${LABUSE_BACKUP_RETRIES:-3}"
BACKOFF_S="${LABUSE_BACKUP_BACKOFF_S:-180}"
dump_once() {
    # shellcheck disable=SC2086 — $EXCLUDES / $EXCLUDE_TABLES sont des listes d'options construites ci-dessus.
    pg_dump -Fc --no-owner --lock-wait-timeout="$LOCK_WAIT" "${EXCLUDE_SCHEMAS[@]}" $EXCLUDES $EXCLUDE_TABLES \
        -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB" -f "$OUT"
}
attempt=1
until dump_once; do
    rm -f -- "$OUT"
    if [ "$attempt" -ge "$RETRIES" ]; then
        echo "✗ pg_dump A ÉCHOUÉ après $RETRIES tentative(s) — dump supprimé, rien de corrompu ne reste" >&2
        exit 1
    fi
    echo "⚠ pg_dump tentative $attempt/$RETRIES échouée (verrou/collision probable) — nouvelle tentative dans ${BACKOFF_S}s" >&2
    attempt=$((attempt + 1))
    sleep "$BACKOFF_S"
done
if [ ! -s "$OUT" ] || ! pg_restore --list "$OUT" >/dev/null 2>&1; then
    rm -f -- "$OUT"
    echo "✗ dump vide ou illisible (pg_restore --list) — supprimé, échec bruyant" >&2
    exit 1
fi
SIZE="$(du -h "$OUT" | cut -f1)"
echo "✓ Sauvegarde OK ($SIZE)"

# OPS-NUIT-1 (mandat Vic) — GARDE ANTI-RÉTRÉCISSEMENT : « un dump plus petit de 30 % que le précédent
# n'en remplace JAMAIS un bon ». Les gardes ci-dessus (non vide + pg_restore --list) laissent passer un
# dump « petit mais valide » (filet par table qui exclut trop, base tronquée, coupure en plein COPY
# récoltée partielle) : il réussissait les contrôles, PUIS la rotation ci-dessous évinçait un bon dump.
# Ici, AVANT toute rotation, on compare le neuf au dernier BON dump existant (hors celui qu'on vient
# d'écrire, hors préfixes GARDE-/hebdo- qui ne sont pas dans le glob de rotation). S'il fait moins de
# SEUIL_PCT % : la rotation est ANNULÉE (les bons dumps restent), le suspect est mis de côté sous
# SUSPECT- (hors du glob → il ne peut pas se faire passer pour la dernière bonne sauvegarde) et le
# script échoue BRUYAMMENT → le job backup-postgres pose un incident (mail résumé du matin).
SEUIL_PCT="${LABUSE_BACKUP_MIN_PCT:-70}"
REF="$(ls -1t "$BACKUP_DIR"/labuse-"${DB}"-*.dump 2>/dev/null | grep -vxF "$OUT" | head -1)"
if [ -n "$REF" ]; then
    NEW_KB=$(du -k "$OUT" | cut -f1)
    REF_KB=$(du -k "$REF" | cut -f1)
    if [ "$REF_KB" -gt 0 ] && [ "$(( NEW_KB * 100 / REF_KB ))" -lt "$SEUIL_PCT" ]; then
        SUSPECT="$BACKUP_DIR/SUSPECT-$(basename "$OUT")"
        mv -f -- "$OUT" "$SUSPECT"
        echo "✗ GARDE ANTI-RÉTRÉCISSEMENT : le dump neuf ($((NEW_KB/1024)) Mo) fait moins de ${SEUIL_PCT} % du" >&2
        echo "  dernier bon ($((REF_KB/1024)) Mo, $(basename "$REF")) — ROTATION ANNULÉE, les bons dumps sont" >&2
        echo "  CONSERVÉS. Suspect mis de côté : $(basename "$SUSPECT") (à examiner, PAS servi comme sauvegarde)." >&2
        exit 1
    fi
fi

# --- Rotation : supprime les dumps de CE script au-delà des KEEP plus récents ---
mapfile -t OLD < <(ls -1t "$BACKUP_DIR"/labuse-"${DB}"-*.dump 2>/dev/null | tail -n +"$((KEEP + 1))")
if ((${#OLD[@]})); then
    printf '  rotation : suppression de %d ancien(s) dump(s)\n' "${#OLD[@]}"
    rm -f -- "${OLD[@]}"
fi
echo "  $(ls -1 "$BACKUP_DIR"/labuse-"${DB}"-*.dump 2>/dev/null | wc -l) dump(s) conservé(s) dans $BACKUP_DIR"

# --- Rétention HEBDO (mandat VPS V6 ; DONNEES-ETAT-FIX-1 Lot E : 4 → 1 exemplaire) ---
# Hardlink (zéro octet copié) sous un préfixe hors du glob de la rotation quotidienne. On ne garde que
# LE dernier dump du dimanche : l'historique long vit sur le Mac + le disque externe, pas sur le VPS.
# Restauration : mêmes gestes que pour un dump quotidien.
if [ "$(date +%u)" = "7" ]; then
    HEBDO="$BACKUP_DIR/hebdo-labuse-${DB}-${TS}.dump"
    ln "$OUT" "$HEBDO" && echo "  hebdo : $HEBDO retenu (1 exemplaire)"
    mapfile -t OLDH < <(ls -1t "$BACKUP_DIR"/hebdo-labuse-"${DB}"-*.dump 2>/dev/null | tail -n +2)
    ((${#OLDH[@]})) && rm -f -- "${OLDH[@]}"
fi

# --- RADAR (pige) — captures PRIVÉES incluses au backup (mandat RADAR V0 §2) ---
# Documents de travail internes (JAMAIS servis par le web) mais à sauvegarder : la métadonnée est
# dans le dump DB, les fichiers sont archivés ici (tar, guardé par l'existence du répertoire), même
# rotation que les dumps quotidiens (KEEP).
PIGE_CAPTURES_DIR="${LABUSE_PIGE_CAPTURES_DIR:-/srv/labuse/pige/captures}"
if [ -d "$PIGE_CAPTURES_DIR" ]; then
    PIGE_OUT="$BACKUP_DIR/labuse-pige-captures-${TS}.tar.gz"
    if tar -czf "$PIGE_OUT" -C "$(dirname "$PIGE_CAPTURES_DIR")" "$(basename "$PIGE_CAPTURES_DIR")"; then
        echo "✓ captures Radar archivées → $PIGE_OUT ($(du -h "$PIGE_OUT" | cut -f1))"
        mapfile -t OLDP < <(ls -1t "$BACKUP_DIR"/labuse-pige-captures-*.tar.gz 2>/dev/null | tail -n +"$((KEEP + 1))")
        ((${#OLDP[@]})) && rm -f -- "${OLDP[@]}"
    else
        echo "✗ archivage captures Radar a échoué (non bloquant pour le dump DB)" >&2
    fi
fi

# --- Offload Object Storage (À ACTIVER quand le bucket OVH est prêt) ---
# Décommenter après avoir configuré rclone (remote "ovh") ou s3cmd :
#   rclone copy "$OUT" ovh:labuse-backups/ && echo "  ↑ copié vers OVH Object Storage"
# Conserver une rétention plus longue côté Object Storage que la rotation locale.

echo "✓ Restauration : labuse restore-db --file $OUT   (ou pg_restore --clean --no-owner -d $DB $OUT)"
