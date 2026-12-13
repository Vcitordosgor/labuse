"""M34 (dette #14) — POINT DE TRADUCTION UNIQUE tier servi → verdict de fiche.

Le verdict affiché par TOUTE surface non-v2 (fiche legacy, exports md/html,
comparateur, assistant IA, shortlist, Kanban, /parcels sans source) est une TRADUCTION du
tier servi (`parcel_p_score_v2`, run `Q_A_RUN_LABEL`) — jamais un re-calcul. Le rail cascade
legacy (`parcel_evaluations.status`, logique pré-M28) ne pilote plus aucun verdict : ses
signaux non-francs (accès, pente, surface, bâti partiel) restent des points de VIGILANCE
informatifs, ils ne contredisent plus le classement (constat M34-P0 : 3 251 déclassements
silencieux + 2 263 divergences montantes).

Ce module LIT :
- `parcel_p_score_v2.tier/rang` (run servi) — la seule vérité de classement ;
- `parcel_filtre_bati.decision/ratio_pct/motif` — badge « bâtie + division possible »
  (étage 3 divisible = servable, M28) et motif des bâties saturées ;
- `served_run_exceptions.motif` — motif du registre quand la parcelle y figure.

Il n'écrit RIEN. Libellés alignés sur le front (`frontend/src/lib/status.ts`,
TIER_V2_META / TIER_DECLASSE_META) — une seule échelle à l'écran comme au papier.
"""
from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.orm import Session

from . import runs

#: tiers actifs (servables). Anciens runs (codes par rang) : brulante/chaude/reserve/a_creuser.
#: PALIERS-1 — runs à politique v2 : Priorité/À suivre/Sans signal (tout sauf Écartée ; une
#: déclassée GARDE son palier, elle reste servable — le motif dit « pas de projet »). Un run
#: ne porte qu'UN vocabulaire, l'autre liste ne matche aucune ligne (inoffensive).
TIERS_SERVABLES = ("brulante", "chaude", "reserve_fonciere", "a_creuser",
                   "priorite", "a_suivre", "sans_signal")

# M135 — les libellés client des tiers viennent du MAPPING CANONIQUE UNIQUE (tiers_client).
# M137 — TIER_LABELS = le CHIP COURT (« Priorité », « À suivre »…), le mot SERVI PARTOUT : chips,
# bande de résumé, cartes, fiche, PDF, exports, assistant. Un seul vocabulaire à l'écran, celui
# des chips — le client relie toujours le même palier au même mot. Le libellé LONG (« À contacter
# en priorité ») ne vit QUE dans l'explication du « i » des paliers (front), accolé à son chip.
from .scoring.tiers_client import TIERS_CLIENT  # noqa: E402  # GB-012 : tier_court/tier_long retirés (imports morts)
TIER_LABELS = {k: v[0] for k, v in TIERS_CLIENT.items()}

# M129-C P3 (réconciliation) : le badge M28 lisait `parcel_filtre_bati` et prétendait juger la
# DIVISIBILITÉ — c'était un 2e juge (l'audit division_or l'a nommé). Il se RENOMME : il dit un
# FAIT bâti (emprise marginale), le SEUL juge de divisibilité servi est division_or_candidates
# (industrialisé M129-C), lu par la fiche (ligne « Division ») et la facette « Divisible ».
BADGE_DIVISION = "bâtie — emprise marginale"

#: couleur des déclassements — « terre éteinte », MIROIR de DECLASSE_COLOR (frontend/status.ts),
#: hors palette thermique (jamais « chaude »). Une seule valeur écran / papier / carte M-Q.
DECLASSE_COLOR = "#8C7468"
DECLASSE_RGB = (140, 116, 104)


# M89 — le PÉRIMÈTRE du dénominateur + le motif copro, écrits UNE fois (un critère = un endroit).
# rang_total exclut les copropriétés (hors univers de classement) : le chiffre servi doit le DIRE, jamais
# un dénominateur nu. Mesuré M89 : les 3 424 sans rang = exactement les 3 424 copropriétés (corrélation
# 100 %). Raison EXACTE (arbitrage Vic) : ce n'est pas le morcellement qui exclut, c'est l'absence
# d'assiette foncière mobilisable. Banquier ET fiche portent le même libellé corrigé.
_COPRO_RAISON = "pas d'assiette foncière mobilisable"
RANG_PERIMETRE = f"copropriétés hors univers de classement — {_COPRO_RAISON}"
#: motif servi sur la FICHE d'une copropriété, à la place du rang omis (jamais un vide).
COPRO_MOTIF = f"Copropriété — hors univers de classement ({_COPRO_RAISON})"


#: RECETTE-2 (S6) — mémo du dénominateur par run. CAUSE mesurée de la lenteur des fiches :
#: ce `count(*)` sur `parcel_p_score_v2` (4,3 M lignes, 428 239 classées pour q_v14) coûtait
#: ~2,1 s À CHAQUE fiche (dominant les ~2,8 s totales, cf. profil). Or le dénominateur est
#: IMMUABLE pour un run donné (la table d'un run est figée une fois calculée) : on le mémoïse
#: par run_id — clé run = jamais de valeur périmée entre runs (même motif que les caches
#: immuables RETOURS-10 `_DISTRIB_CACHE`/`_ECART_CACHE`). Premier appel du process : 1 count ;
#: tous les suivants (toutes parcelles, tous comptes) : instantané.
_RANG_TOTAL_CACHE: dict[str, int] = {}


def rang_total(db: Session, run: str | None = None) -> int | None:
    """Dénominateur du rang servi : nombre de parcelles CLASSÉES (hors copropriétés) du run.
    Un rang ne dit rien sans lui (« rang 57 643 / 428 239 »). Lecture seule, niveau run.
    Mémoïsé par run (immuable) — cf. `_RANG_TOTAL_CACHE`."""
    if run is None:
        run = runs.current()
    if run in _RANG_TOTAL_CACHE:
        return _RANG_TOTAL_CACHE[run]
    val = db.execute(text(
        "SELECT count(*) FROM parcel_p_score_v2 WHERE run_id = :r AND rang IS NOT NULL"),
        {"r": run}).scalar()
    if val is not None:
        _RANG_TOTAL_CACHE[run] = val
    return val

#: hors run servi (parcelle absente de la table) — on le DIT, jamais un repli legacy muet.
NON_EVALUEE = {
    "statut": "non_evaluee", "label": "Non évaluée au run servi", "tier": None,
    "rang": None, "servable": False, "declasse": False,
    "badge_division": False, "badge_division_libelle": None,
    "motif": None, "exception_registre": False, "run": None,
    "avertissement": None,
}

#: repli quand une exception du registre n'a pas (encore) de motif client — on dit le fait
#: sans exposer la machinerie interne (M35 Lot B : le motif brut ne sort JAMAIS).
MOTIF_CLIENT_FALLBACK = ("Classement ajusté après vérification manuelle — détail disponible "
                         "sur demande.")


def _sql(db: Session) -> str:
    """SELECT de traduction — les caches optionnels (`parcel_filtre_bati`, registre
    `served_run_exceptions`) sont joints SEULEMENT s'ils existent (base de test, install
    neuve) : leur absence dégrade en badge/motif absents, jamais en 500.

    M35 Lot B : le registre porte DEUX motifs — `motif` (interne, traçabilité, jamais servi)
    et `motif_client` (formulation produit). Seul `motif_client` sort d'ici ; une exception
    sans motif client reçoit MOTIF_CLIENT_FALLBACK, jamais le motif brut."""
    has_fb = bool(db.execute(text(
        "SELECT to_regclass('parcel_filtre_bati') IS NOT NULL")).scalar())
    has_ex = bool(db.execute(text(
        "SELECT to_regclass('served_run_exceptions') IS NOT NULL")).scalar())
    has_ex_client = has_ex and bool(db.execute(text(
        "SELECT EXISTS (SELECT 1 FROM information_schema.columns "
        "WHERE table_name = 'served_run_exceptions' AND column_name = 'motif_client')")).scalar())
    fb_cols = ("fb.decision AS fb_decision, fb.ratio_pct AS fb_ratio, fb.motif AS fb_motif"
               if has_fb else
               "NULL AS fb_decision, NULL::float AS fb_ratio, NULL AS fb_motif")
    fb_join = "LEFT JOIN parcel_filtre_bati fb ON fb.idu = s.parcelle_id" if has_fb else ""
    if has_ex:
        ex_col = ("ex.motif_client AS ex_motif_client, (ex.idu IS NOT NULL) AS ex_present"
                  if has_ex_client else
                  "NULL AS ex_motif_client, (ex.idu IS NOT NULL) AS ex_present")
        ex_join = ("LEFT JOIN served_run_exceptions ex ON ex.run_id = s.run_id "
                   "AND ex.idu = s.parcelle_id")
    else:
        ex_col = "NULL AS ex_motif_client, false AS ex_present"
        ex_join = ""
    # ZONE-1 pt2 : zone DOMINANTE de l'écran jointe pour la garde de lecture du résiduel.
    has_zp = bool(db.execute(text(
        "SELECT to_regclass('parcel_zone_plu') IS NOT NULL")).scalar())
    zp_cols = ("zp.zone_fam AS zone_fam, zp.zone_lib AS zone_lib" if has_zp else
               "NULL AS zone_fam, NULL AS zone_lib")
    zp_join = "LEFT JOIN parcel_zone_plu zp ON zp.idu = s.parcelle_id" if has_zp else ""
    # CLASSEMENT-USAGE-1 (défaut 3) — une parcelle SERVABLE mais non constructible / en zone fermée
    # doit porter un AVERTISSEMENT clair (fin des pièges silencieux du NU4-D §2.2 : `verdict_servi`
    # ne lisait ni la constructibilité ni le statut AU). On joint les mêmes caches que le gate
    # `potentiel_batir` (constructibilité, statut AU, cause résiduelle) — une seule règle.
    has_pc = bool(db.execute(text(
        "SELECT to_regclass('parcel_constructibilite') IS NOT NULL")).scalar())
    has_au = bool(db.execute(text(
        "SELECT to_regclass('parcel_au_statut') IS NOT NULL")).scalar())
    pc_cols = "pc.label AS constr_label" if has_pc else "NULL AS constr_label"
    pc_join = "LEFT JOIN parcel_constructibilite pc ON pc.parcel_id = prc.id" if has_pc else ""
    au_cols = "au.classe AS au_classe" if has_au else "NULL AS au_classe"
    au_join = "LEFT JOIN parcel_au_statut au ON au.parcel_id = prc.id" if has_au else ""
    return (f"SELECT s.parcelle_id AS idu, prc.id AS pid, s.tier, s.rang, rsd.sdp_residuelle_m2, rc.cause AS resid_cause, "
            f"{zp_cols}, {pc_cols}, {au_cols}, {fb_cols}, {ex_col} "
            f"FROM parcel_p_score_v2 s {fb_join} {ex_join} {zp_join} "
            "LEFT JOIN parcels prc ON prc.idu = s.parcelle_id "
            "LEFT JOIN parcel_residuel rsd ON rsd.parcel_id = prc.id AND rsd.cause IS NULL "
            "LEFT JOIN parcel_residuel rc ON rc.parcel_id = prc.id "
            f"{pc_join} {au_join} "
            f"WHERE s.run_id = :run AND s.parcelle_id = ANY(:idus)")


def _label_bati(tier: str, row) -> str | None:
    """M129-D P1 — le bâti a DEUX états, jamais un slug : « on peut encore construire »
    (SDP résiduelle > 0) / « construite au maximum ». Repli générique si la SDP n'est pas
    dans la row (SELECT appelant non enrichi)."""
    if tier != "declasse_bati_sature":
        return None
    try:
        sdp = row["sdp_residuelle_m2"]
    except (KeyError, TypeError):
        return None
    if sdp is None:
        return None
    # FAISABILITE-clip (Vic 24/09/2026) — garde de lecture « dominante A/N → 0 » RETIRÉE : l'assiette
    # clippée du run servi porte déjà la portion U/AU (parcel_residuel lu tel quel), l'ancien
    # tout-ou-rien la contredisait.
    return ("Bâtie — on peut encore construire" if float(sdp) > 0
            else "Bâtie — construite au maximum")


#: MOTIF-INCONSTRUCTIBLE-1 — avertissement de la cause `terrain_exigu` sans raison nommée ;
#: remplacé par la zone rouge du PPR quand la cascade servie la dit dominante (verdict_servi_batch).
AVERT_EXIGU = "Terrain trop exigu pour un projet — rien à bâtir."


def _avertissement_non_constructible(constr_label, au_classe, resid_cause,
                                     zone_lib) -> str | None:
    """CLASSEMENT-USAGE-1 (défaut 3) — l'avertissement client d'une parcelle servable mais sans
    droit à bâtir, MÊME règle que `faisabilite.potentiel_batir` (verdict-driven, jamais le préfixe
    de zone nu). None si rien ne ferme. Importe les constantes à l'appel (pas de cycle au module)."""
    from .faisabilite.au_differe import AU_CLASSES_DIFFEREES
    from .faisabilite.constructibilite import (
        DECLASSE_ZONE_FERMEE, DECLASSE_NON_CONSTRUCTIBLE)
    z = f" ({zone_lib})" if zone_lib else ""
    if constr_label == DECLASSE_ZONE_FERMEE:
        return f"Zone fermée à l'urbanisation{z} — rien à bâtir en l'état."
    if constr_label == DECLASSE_NON_CONSTRUCTIBLE:
        return "Parcelle non constructible (surface ou reculs insuffisants) — rien à bâtir."
    if au_classe in AU_CLASSES_DIFFEREES:
        return f"Zone AU non ouverte à l'urbanisation{z} — rien à bâtir tant qu'elle n'est pas ouverte."
    if resid_cause is not None:
        from .faisabilite.engine import cause_certaine, cause_libelle
        if not cause_certaine(resid_cause) and not str(resid_cause).startswith("assiette_a_verifier"):
            return cause_libelle(resid_cause) or "Analyse incomplète — capacité à vérifier."
        if str(resid_cause).startswith("zone_non_constructible"):
            return f"Zone non constructible{z} — rien à bâtir."
        if str(resid_cause).startswith("terrain_exigu"):
            return AVERT_EXIGU
        if str(resid_cause).startswith("habitat_interdit"):
            return f"Habitat interdit dans cette zone{z} — rien à bâtir."
        if str(resid_cause).startswith("assiette_a_verifier"):
            # EXIGU-FIX-1 — ignorance : « à vérifier », JAMAIS « rien à bâtir ».
            return f"Assiette constructible à vérifier{z} — potentiel à confirmer (géométrie)."
        return f"Pas de potentiel constructible résiduel{z} — rien à bâtir."
    return None


def _traduire(idu: str, row, run: str) -> dict:
    """Ligne SQL → verdict. Pur (testable sans DB via un mapping-like)."""
    tier = row["tier"]
    servable = tier in TIERS_SERVABLES
    # PALIERS-1 — le déclassement est un MOTIF (plus un palier) : il se lit des CACHES
    # (parcel_filtre_bati), pas du code de tier. Anciens runs : le code declasse_* reste ;
    # runs v2 : la parcelle est Sans signal/Priorité mais toujours « bâtie saturée » au cache.
    bati_sature = row["fb_decision"] == "saturee"
    declasse = bool((tier and tier.startswith("declasse_")) or bati_sature)
    # Badge M28 : bâtie marginale/ancienne DIVISIBLE servie (étage 3 du filtre bâti).
    badge = bool(servable and row["fb_decision"] == "divisible")
    badge_lib = None
    if badge:
        ratio = row["fb_ratio"]
        # M35 Lot C : chaque pourcentage dit CE qu'il mesure — ici bâti au sol / surface de
        # LA PARCELLE (source max BD TOPO/CoSIA), à ne pas confondre avec le taux d'emprise
        # constructible du résiduel.
        badge_lib = (f"{BADGE_DIVISION} (bâti au sol ~{round(ratio)} % de la parcelle)"
                     if ratio is not None else BADGE_DIVISION)
    # Motif : registre d'abord (exception motivée — motif CLIENT uniquement, repli neutre si
    # absent, jamais le motif interne), sinon motif du filtre bâti pour les déclassées bâti
    # saturé, sinon aucun — jamais un motif inventé.
    ex_present = bool(row["ex_present"])
    motif = None
    if ex_present:
        motif = row["ex_motif_client"] or MOTIF_CLIENT_FALLBACK
    elif tier == "declasse_bati_sature" or bati_sature:
        motif = row["fb_motif"]
    # CLASSEMENT-USAGE-1 (défaut 3) — AVERTISSEMENT sur une parcelle SERVABLE mais non
    # constructible / en zone fermée (AU non ouverte). On lit les MÊMES caches que le gate
    # `potentiel_batir` (constructibilité A/B, statut AU différé, cause résiduelle). Une parcelle
    # « À suivre » inconstructible n'arrive plus propre à l'écran : elle porte son motif, et elle
    # est traitée en déclassée (le palier de probabilité ne bouge pas — c'est un motif, pas un tier).
    avertissement = _avertissement_non_constructible(
        row["constr_label"], row["au_classe"], row["resid_cause"], row["zone_lib"])
    if servable and avertissement:
        declasse = True
        if motif is None:
            motif = avertissement
    return {
        # M135 — le label du tier suit l'ÉCHELLE D'ACTION (tiers_client) ; l'état du bâti
        # (« construite au maximum » / « on peut encore construire ») n'est plus dans le tier,
        # il vit sur le badge d'état du bien (M131). Le motif fin reste en `motif`, consultable.
        "statut": tier, "label": TIER_LABELS.get(tier, tier), "tier": tier,
        "rang": row["rang"], "servable": servable, "declasse": declasse,
        "badge_division": badge, "badge_division_libelle": badge_lib,
        "motif": motif, "exception_registre": ex_present,
        "avertissement": avertissement if servable else None,
        "run": run,
    }


def verdict_servi_batch(db: Session, idus: list[str], run: str | None = None) -> dict[str, dict]:
    """{idu → verdict} en UNE requête. IDU absent du run → NON_EVALUEE (présent dans le retour)."""
    if run is None:
        run = runs.current()
    out: dict[str, dict] = {i: dict(NON_EVALUEE) for i in idus}
    if not idus:
        return out
    exigus: dict[int, str] = {}
    for r in db.execute(text(_sql(db)), {"run": run, "idus": list(idus)}).mappings().all():
        out[r["idu"]] = _traduire(r["idu"], r, run)
        if r.get("pid") is not None and out[r["idu"]].get("avertissement") == AVERT_EXIGU:
            exigus[int(r["pid"])] = r["idu"]
    # MOTIF-INCONSTRUCTIBLE-1 — même lecture que `potentiel_batir` (un seul verdict, partout) : la
    # part rouge du PPR SERVIE par la cascade nomme la vraie raison quand elle est dominante.
    if exigus:
        from .faisabilite.potentiel_batir import (
            SEUIL_ROUGE_DOMINANT_PCT, motif_ppr_rouge, pct_ppr_rouge_servi)
        for pid, pct in pct_ppr_rouge_servi(db, list(exigus)).items():
            if pct >= SEUIL_ROUGE_DOMINANT_PCT:
                v = out[exigus[pid]]
                avert = motif_ppr_rouge(pct) + " — rien à bâtir."
                if v.get("motif") == AVERT_EXIGU:
                    v["motif"] = avert
                v["avertissement"] = avert
    return out


def verdict_servi(db: Session, idu: str, run: str | None = None) -> dict:
    """Verdict traduit d'UNE parcelle (fiche). Toujours un dict — jamais None, jamais legacy."""
    return verdict_servi_batch(db, [idu], run)[idu]


def sql_exists_servable(alias_parcels: str = "p", param_run: str = "vs_run") -> str:
    """Fragment WHERE pour les SÉLECTIONS (shortlist, voisinage, enrichment) : la parcelle est
    servie dans un tier actif du run. À utiliser avec params[param_run] = Q_A_RUN_LABEL.
    Un seul point de vérité pour « actionnable » — plus jamais e.status legacy."""
    tiers = ", ".join(f"'{t}'" for t in TIERS_SERVABLES)
    return (f"EXISTS (SELECT 1 FROM parcel_p_score_v2 vs WHERE vs.parcelle_id = {alias_parcels}.idu "
            f"AND vs.run_id = :{param_run} AND vs.tier IN ({tiers}))")
