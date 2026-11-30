"""CIRCUIT-2 lot 1.6 — moteur `commune_compteurs` : les compteurs et parts de la MAILLE COMMUNE,
extraits des endpoints (comparateur, fiche commune, modules, app). Un robinet ne calcule pas :
il appelle ici. Chaque fonction porte l'id (ou les ids) du registre qu'elle produit.

Les données de ce moteur dont le producteur est DÉJÀ une fonction nommée dédiée restent chez
leur producteur (délégation, une seule vérité — pas de copie ici) : `zan_reste_ha`
(api/rarete.py:compute_rarete) et `n_procedures_plu` (veille_plu.communes_en_procedure).
"""
from __future__ import annotations

from sqlalchemy import text

# ── comparateur des 24 communes (extraction de api/comparateur.py) ──────────────────────────────

# Indicateur → (libellé, direction, poids par défaut, source, nature).
# direction +1 = plus haut « mieux pour investir » ; -1 = plus bas mieux (on inverse à la normalisation).
# NB communes-tableau : `prix_ancien` est une COLONNE d'affichage (pas un axe composite) — hors INDICATEURS.
# OUTIL-PERMIS-FIX-8 (LOT 3) — l'axe VÉLOCITÉ (délai dépôt→autorisation) est RETIRÉ DU COMPOSITE. Le
# délai n'a jamais été mesuré (dépôt connu à l'ANNÉE, AN_DEPOT → 1er janvier ⇒ gonflé +4 mois méd.) :
# FIX-5 l'avait retiré de l'AFFICHAGE mais LAISSÉ peser 0,15 au classement — le contre-audit ASTRA-4
# (point 3) le refuse. L'axe sort donc du score ; les CINQ poids restants sont renormalisés (somme
# ramenée à 1, cf. api/comparateur._compute). La table `m10_permit_delais` ne nourrit plus aucun calcul
# ni écran (décommissionnée — cf. compte-rendu FIX-8).
INDICATEURS = {
    "stock":     ("Stock d'opportunités (brûlantes + chaudes)", +1, 0.30, "run servi", "Sourcé"),
    "permis":    ("Dynamisme permis (SITADEL, 5 ans)", +1, 0.15, "SITADEL", "Sourcé"),
    "deficit_sru": ("Déficit SRU (objectif − taux LLS, points)", +1, 0.15, "DHUP", "Sourcé"),
    "pression_zan": ("Pression ZAN (ENAF consommé 2021-2024, ha)", -1, 0.10, "Cerema", "Sourcé"),
    "prix_neuf": ("Prix de sortie neuf VEFA (DVF, €/m²)", +1, 0.15, "DVF", "Sourcé"),
}

# RETOUCHES-1129 (D n° 19, décision Vic du 30/11/2026) — « Permis (5 ans) » SANS les permis ANNULÉS,
# reconnus par LA règle de l'outil Permis (`permis_classe.annule_sql`, jumelle de `est_annule`) : pas de
# nouvelle règle ici. `etat` NULL = non annulé (COALESCE). Mesuré avant : 985 annulés sur 16 073, 4 rangs
# composites sur 24 bougent (RETOUCHES-1129-FAMILLE-D.md).
from ...permis_classe import annule_sql as _annule_sql

_SQL_INDICATEURS = f"""
WITH base AS (SELECT DISTINCT left(idu, 5) AS insee, commune FROM parcels),
stock AS (
  SELECT left(s.parcelle_id, 5) AS insee,
         count(*) FILTER (WHERE s.tier IN ('brulante', 'chaude', 'priorite', 'a_suivre')) AS n
  FROM parcel_p_score_v2 s WHERE s.run_id = :run GROUP BY 1),
-- OUTIL-PERMIS-FIX-8 (LOT 3) — la CTE `velo` (médiane de délai sur m10_permit_delais) est SUPPRIMÉE :
-- l'axe vélocité sort du composite et m10 ne nourrit plus aucun calcul (table décommissionnée).
permis AS (
  SELECT commune, count(*) AS n FROM sitadel_permits
  WHERE date >= (CURRENT_DATE - INTERVAL '5 years')
    AND NOT COALESCE(({_annule_sql()}), false) GROUP BY 1),
-- CORRECTION-6.C (C1) — une commune EXEMPTÉE n'a pas d'obligation SRU : son « déficit » n'est pas compté
-- (neutre dans le composite, dit « exemptée »), jamais un critère favorable (Cilaos : 22,1 pts).
sru AS (SELECT insee, CASE WHEN statut = 'exemptee' THEN NULL ELSE greatest(objectif_pct - taux_lls, 0) END
               AS deficit, statut FROM commune_contexte_sru),
zan AS (SELECT insee, conso_2021_2024_m2 / 10000.0 AS ha FROM commune_conso_enaf)
-- €/m² ANCIEN : SOURCE UNIQUE `prix_ancien_communes` (moteurs), mappée en Python (cf. _compute) —
-- plus de CTE recopiée : le tableau Communes et le PDF baromètre lisent la MÊME fonction (§1b).
-- RETOURS-11F M1 : le NEUF (prix_neuf) ne vient PLUS de `dvf_prix_sortie_neuf` (précalcul divergent —
-- mesuré Saint-Paul 97415 : précalc 4 730 vs live 5 003) mais du MÊME moteur live `neuf_vefa_commune`
-- que la fiche et la carte, calculé en Python dans `raw_rows` (fiche = table = carte, à l'euro près).
SELECT b.insee, b.commune,
       stock.n AS stock, permis.n AS permis,
       sru.deficit AS deficit_sru, sru.statut AS sru_statut,
       zan.ha AS pression_zan
FROM base b
LEFT JOIN stock ON stock.insee = b.insee
LEFT JOIN permis ON permis.commune = b.commune
LEFT JOIN sru ON sru.insee = b.insee
LEFT JOIN zan ON zan.insee = b.insee
ORDER BY b.commune;
"""


def indicateurs_communes(db, run: str | None) -> list[dict]:
    """permis_5a_n (+ socle stock/SRU/ZAN du comparateur) — les indicateurs bruts par commune, en UNE
    requête (extraction du `_SQL` d'api/comparateur.py). OUTIL-PERMIS-FIX-8 (LOT 3) : plus de vélocité
    (axe délai retiré du composite ; m10 décommissionnée)."""
    return [dict(r) for r in db.execute(text(_SQL_INDICATEURS), {"run": run}).mappings().all()]


def composite_communes(rows: list[dict], poids: dict) -> list[dict]:
    """comparateur_composite — normalise chaque indicateur min-max [0-100] selon sa direction ;
    composite = moyenne pondérée des axes PRÉSENTS (renormalisation des poids présents pour ne pas
    pénaliser une donnée manquante). Extraction de `_normalize` (api/comparateur.py)."""
    keys = list(INDICATEURS)
    bornes = {}
    for k in keys:
        vals = [r[k] for r in rows if r.get(k) is not None]
        bornes[k] = (min(vals), max(vals)) if vals else (None, None)
    for r in rows:
        norm, wsum, wtot = {}, 0.0, 0.0
        for k in keys:
            direction = INDICATEURS[k][1]
            lo, hi = bornes[k]
            v = r.get(k)
            if v is None or lo is None or hi == lo:
                norm[k] = None if v is None else 50.0   # borne dégénérée → neutre
            else:
                frac = (v - lo) / (hi - lo)
                norm[k] = round((frac if direction > 0 else 1 - frac) * 100, 1)
            w = poids.get(k, 0.0)
            wtot += w
            if norm[k] is not None:
                wsum += w * norm[k]
                # cumul du poids réellement appliqué (axes présents)
        present_w = sum(poids.get(k, 0.0) for k in keys if norm[k] is not None)
        r["normalise"] = norm
        r["score_composite"] = round(wsum / present_w, 1) if present_w > 0 else None
    rows.sort(key=lambda r: (r["score_composite"] is not None, r["score_composite"] or 0), reverse=True)
    for i, r in enumerate(rows, 1):
        r["rang"] = i
    return rows


# ── le foncier de la commune (extraction de api/app.py:_foncier_commune) ────────────────────────

def compte_parcelles_commune(db, commune: str) -> int:
    """n_parcelles_commune — count du parc VIVANT par commune.

    CHASSE-DONNEES-FIX-1 (Lot 2) — exclut les parcelles disparues du cadastre
    (`cadastre_disparue_le`), comme l'accueil, la carte et le run servi : la fiche commune comptait
    38 557 à Saint-Denis (262 disparues incluses) quand tout le reste du produit sert 38 295.
    Garde de colonne (filtre_vivant_sql) : résilient aux schémas de test sans la colonne."""
    from ...cadastre_disparue import filtre_vivant_sql
    vivant = filtre_vivant_sql(db, "parcels")
    return int(db.execute(text(
        f"SELECT count(*) FROM parcels WHERE commune = :c{vivant}"),  # noqa: S608 — fragment interne
        {"c": commune}).scalar() or 0)


def mutations_12m(db, commune: str) -> int:
    """mutations_12m_n — count dvf_mutations sur les 12 derniers mois DE DONNÉES de la commune
    (pas calendaire : DVF est publié avec retard, une fenêtre calendaire serait trompeuse)."""
    return int(db.execute(text(
        "SELECT count(*) FROM dvf_mutations WHERE commune = :c AND date_mutation > "
        "(SELECT max(date_mutation) FROM dvf_mutations WHERE commune = :c) - interval '12 months'"),
        {"c": commune}).scalar() or 0)


# ── risques & population (extraction de api/fiche_commune.py) ───────────────────────────────────

def pct_parcelles_couche(db, commune: str, kind: str, total_parcelles: int,
                         subtype: str | None = None) -> float | None:
    """ppr_pct (et mouvement_terrain_pct) — part des parcelles de la commune intersectant la
    couche `kind` de spatial_layers, sur le total FOURNI (calculé une fois par l'appelant).

    `subtype` (optionnel) restreint au sous-type de la couche : SOURCES-FIX-2 lot A — la part
    « mouvement de terrain » de la commune lit désormais l'ALÉA RÉGLEMENTAIRE (kind='georisque_alea'
    subtype='mouvement_terrain', DEAL PPR/aléas — source 30), la MÊME donnée que la couche carte
    `alea_mvt`, la fiche §Pièges & risques et l'Étude de zone. (Auparavant : kind='mvt', inventaire
    d'événements BDMvt Géorisques source 36 — une notion distincte, non réglementaire.)"""
    if not total_parcelles:
        return None
    # OUTIL-COMMUNES-FIX-2 #3 — NUMÉRATEUR ET DÉNOMINATEUR SUR LES MÊMES PARCELLES. Le total fourni est
    # le parc VIVANT (disparues exclues) ; le numérateur comptait LUI toutes les parcelles (disparues
    # incluses) → des taux > 100 % (mesuré : 15/24 communes pour le mouvement de terrain ; Cilaos 100,1 %,
    # Saint-Philippe 100,2 %). On applique le MÊME filtre vivant au numérateur. Saint-Denis PPR : 27 763 /
    # 38 295 = 72,5 % (et plus 72,7 %).
    from ...cadastre_disparue import filtre_vivant_sql
    vivant = filtre_vivant_sql(db, "p")
    clause = "sl.kind = :k" + (" AND sl.subtype = :st" if subtype else "")
    if kind == "georisque_alea":
        clause += " AND (sl.attrs->>'niveau') IS DISTINCT FROM 'negligeable'"
    params = {"k": kind, "c": commune}
    if subtype:
        params["st"] = subtype
    n = db.execute(text(
        "SELECT count(DISTINCT p.idu) FROM parcels p JOIN spatial_layers sl ON " + clause +
        " AND ST_Intersects(p.geom_2975, sl.geom_2975) WHERE p.commune = :c" + vivant),
        params).scalar() or 0
    return round(100.0 * n / total_parcelles, 1)


def vacance_pct(logements: int | None, vacants: int | None) -> float | None:
    """vacance_pct — 100 × vacants / logements (INSEE RP) ; None si le dénominateur manque."""
    return round(100.0 * vacants / logements, 1) if (logements and vacants is not None) else None


# ── contexte commune (extraction de api/app.py:_compute_commune_contexte) ───────────────────────

def qpv_commune(db, commune: str) -> list[dict]:
    """qpv_n — les QPV intersectant la commune (spatial_layers kind=qpv), nom + code."""
    return [dict(r) for r in db.execute(text(
        "SELECT name AS nom, attrs->>'code_qp' AS code FROM spatial_layers"
        " WHERE kind = 'qpv' AND commune = :c ORDER BY name"), {"c": commune}).mappings().all()]


def autres_loges_pct(locataires_pct: float, proprietaires_pct: float) -> float:
    """autres_loges_pct — 100 − locataires − propriétaires (INSEE RP), arrondi 0,1, plancher 0
    (CIRCUIT-1 lot 2.4 : calculé au SERVEUR, plus jamais au front)."""
    return max(0.0, round((100.0 - float(locataires_pct) - float(proprietaires_pct)) * 10) / 10)


# ── couverture des sources (extraction de api/app.py:sources_couverture) ────────────────────────

def couverture_sources(db) -> dict:
    """couverture_commune_pct — les chiffres de COUVERTURE qui parlent au client, LUS des données
    réelles (parcelles, communes couvertes/total, DVF, Radar, date du run servi). Chaque valeur est
    gardée : une table absente (base partielle) rend `null`, jamais un 500 ni un chiffre inventé."""
    def _scal(sql: str):
        try:
            return db.execute(text(sql)).scalar()
        except Exception as exc:  # noqa: BLE001 — base partielle : la tuile dira « — », jamais un crash
            # ORF-19 (FIX-ORFEVRE-1) — un chiffre déclaré qui devient muet se DIT (jamais sans trace).
            import logging
            logging.getLogger("labuse.registre.moteurs").warning(
                "couverture_sources : chiffre muet (%s) sur « %s » — rollback + null (ORF-19)",
                exc, sql[:80])
            db.rollback()
            return None
    parcelles = _scal("SELECT count(*) FROM parcels")
    # RETOURS-14 P6 — parcelles EXPLORABLES au filtre : le compteur du panneau Filtre (/filtre) masque
    # les micro-parcelles « sliver » < MIN_DISPLAY_SURFACE_M2 (2 m²) ; d'où l'écart (légitime) entre le
    # bouton « Voir les N parcelles » (430 813) et « parcelles couvertes » (431 663 = total ingéré). On
    # sert AUSSI ce sous-total pour que la page Sources réconcilie les deux nombres. Import local (comme
    # projets.py) pour éviter l'import circulaire avec api.app.
    try:
        from ...api.app import MIN_DISPLAY_SURFACE_M2 as _minsurf
    except Exception:  # noqa: BLE001 — hors contexte API : repli sur le seuil connu (2 m²)
        _minsurf = 2.0
    parcelles_filtrables = _scal(
        f"SELECT count(*) FROM parcels WHERE surface_m2 IS NULL OR surface_m2 >= {float(_minsurf)}")
    communes = _scal("SELECT count(DISTINCT commune) FROM parcels")
    dvf = _scal("SELECT count(*) FROM dvf_mutations")
    radar = _scal("SELECT count(*) FROM pige_biens")
    analyse_label, analyse_date = None, None
    try:
        from ... import runs as _runs
        analyse_label = _runs.current()
        if analyse_label:
            d = db.execute(text("SELECT computed_at FROM p_score_v2_runs WHERE run_id = :r"),
                           {"r": analyse_label}).scalar()
            analyse_date = d.isoformat() if d else None
    except Exception as exc:  # noqa: BLE001
        # ORF-19 — la date d'analyse muette se DIT (avant : pass silencieux, aucun moyen de le voir).
        import logging
        logging.getLogger("labuse.registre.moteurs").warning(
            "couverture_sources : date du run servi muette (%s) — champ null (ORF-19)", exc)
    return {
        "parcelles": int(parcelles) if parcelles is not None else None,
        "parcelles_filtrables": int(parcelles_filtrables) if parcelles_filtrables is not None else None,
        "communes": int(communes) if communes is not None else None,
        "communes_total": 24,   # les 24 communes de La Réunion (constante du référentiel radar)
        "dvf_transactions": int(dvf) if dvf is not None else None,
        "radar_annonces": int(radar) if radar is not None else None,
        "analyse_label": analyse_label, "analyse_date": analyse_date,
    }


# ── corpus PLU (extraction de api/modules.py:plu_annuaire_communes) ─────────────────────────────

def etat_corpus_plu(db, millesimes: dict | None = None) -> dict:
    """n_extraits_plu · n_communes_rnu — état du corpus PLU par commune : SERVABLE (n extraits),
    RNU, révision non réconciliée, ou non ingéré ; compteurs calculés (jamais dérivés par
    soustraction). Réponse HONNÊTE (pas de trou masqué). Bloc entier extrait de l'endpoint —
    les invariants (somme des quatre statuts = n_communes) restent verrouillés par test."""
    from ...ingestion.plu_ingest import corpus_status
    from ... import veille_plu as V   # RETOURS-12 O4 — source UNIQUE des procédures (radar Sudocuh + registre)
    if millesimes is None:
        from ...api.modules import _plu_millesimes
        millesimes = _plu_millesimes()
    ing = corpus_status(db)
    # OUTIL-PLU-FIX-1 (LOT 3) — couverture d'indexation par commune (plu_couverture) : part des pages de
    # texte atteinte par un extrait + pages en image (non indexables). Affichée à l'écran.
    cov: dict[str, dict] = {}
    try:
        from sqlalchemy import text as _t
        if db.execute(_t("SELECT to_regclass('plu_couverture')")).scalar():
            cov = {r["insee"]: dict(r) for r in db.execute(_t(
                "SELECT insee, pages_total, pages_texte, pages_image, pages_indexees, pct_indexe, "
                "pct_article, pct_chapitre, peu_structure FROM plu_couverture")).mappings()}
    except Exception:  # noqa: BLE001
        cov = {}
    _TYPE_PROC = {"revision_plu": "révision générale", "elaboration_plu": "élaboration", "modification_plu": "modification"}
    out = []
    for insee, c in sorted(millesimes.items()):
        e = ing.get(insee)
        if e:
            cv = cov.get(insee, {})
            out.append({"insee": insee, "commune": c["commune"], "statut": "servable",
                        "idurba": e["idurba"], "millesime": e["millesime"], "extraits": e["extraits"],
                        "doutes": e["doutes"], "pagination_ambigue": e["pagination_ambigue"],
                        # M137-P — le « PLU intégral » = le pack officiel GPU (.zip) à télécharger ;
                        # aucun PDF n'est stocké en base. document = nom du règlement PDF dans le pack.
                        "source_url": e.get("source_url"), "document": e.get("documents"),
                        # LOT 2 — pdf_url = règlement écrit direct (.pdf) ; LOT 3 — couverture.
                        "pdf_url": e.get("pdf_url"),
                        "pct_indexe": cv.get("pct_indexe"), "pages_image": cv.get("pages_image"),
                        "pages_texte": cv.get("pages_texte"), "pages_total": cv.get("pages_total"),
                        # OUTIL-PLU-FIX-4 (critère 3) — part indexée à l'article vs au chapitre + drapeau.
                        "pct_article": cv.get("pct_article"), "pct_chapitre": cv.get("pct_chapitre"),
                        "peu_structure": cv.get("peu_structure")})
        elif c["statut"] == "rnu":
            out.append({"insee": insee, "commune": c["commune"], "statut": "rnu", "extraits": 0,
                        "message": "RNU (règlement national d'urbanisme) — pas de règlement communal."})
        elif c["statut"] == "opposabilite_en_attente":
            out.append({"insee": insee, "commune": c["commune"], "statut": "revision", "extraits": 0,
                        "idurba": c.get("idurba"),
                        "message": "Révision en cours — règlement non servi par le GPU, vérifier en "
                                   "mairie. Complétion automatique à l'approbation (veille trimestrielle "
                                   "M41). On ne sert pas un règlement non réconcilié (garde idurba+sha)."})
        else:
            out.append({"insee": insee, "commune": c["commune"], "statut": "non_ingere",
                        "idurba": c.get("idurba"), "extraits": 0,
                        "message": "Règlement non ingéré pour cette commune."})
    # OUTILS-1 A5 — le décompte par statut est CALCULÉ ici (source unique = statut réel de l'annuaire),
    # jamais dérivé par soustraction ni figé au front : le RNU (ABSENCE de PLU) n'est pas une procédure et
    # ne doit jamais être compté « en révision ». Si une commune passe en révision demain, le bandeau suit
    # seul. `n_revision` = procédure de révision non réconciliée ; `n_rnu` = RNU ; `n_non_ingere` = corpus
    # manquant. Somme des quatre = n_communes (invariant vérifié par test).
    # RETOURS-12 O4 — RÉCONCILIATION : le compteur « en révision » de l'annuaire et le registre des
    # procédures lisaient DEUX sources différentes (statut d'opposabilité GPU vs radar Sudocuh) → l'annuaire
    # disait « 2 en révision » et ratait Les Trois-Bassins (révision prescrite le 02/06/2022, servie par le
    # radar). Désormais les DEUX lisent `veille_plu` (source unique). On attache à chaque commune sa
    # procédure ACTIVE (le fait), distincte de la disponibilité du règlement (statut GPU, conservé).
    for c in out:
        e_vp = V.entry(c["insee"])
        if e_vp and V.procedure_active(e_vp) and e_vp["procedure"] in _TYPE_PROC:
            c["procedure_active"] = _TYPE_PROC[e_vp["procedure"]]
            c["procedure_date"] = e_vp.get("date_acte")
        else:
            c["procedure_active"] = None
    servables = sum(1 for c in out if c["statut"] == "servable")
    # `n_revision`/`n_rnu` restent la disponibilité du RÈGLEMENT (statut GPU) — inchangés (invariant test).
    n_revision = sum(1 for c in out if c["statut"] == "revision")
    n_rnu = sum(1 for c in out if c["statut"] == "rnu")
    n_non_ingere = sum(1 for c in out if c["statut"] == "non_ingere")
    # `procedures` = la LISTE réconciliée des procédures PLU en cours (radar Sudocuh), par état — la MÊME
    # source que l'outil « Vérif procédure » et la fiche. C'est ce que le bandeau doit afficher.
    procedures = {}
    for c in out:
        if c["procedure_active"]:
            procedures[c["procedure_active"]] = procedures.get(c["procedure_active"], 0) + 1
    n_procedures = sum(1 for c in out if c["procedure_active"])
    return {"n_communes": len(out), "servables": servables,
            "n_revision": n_revision, "n_rnu": n_rnu, "n_non_ingere": n_non_ingere,
            # RETOURS-12 O4 — compteur RÉCONCILIÉ des procédures (source unique veille_plu).
            "n_procedures": n_procedures, "procedures_par_etat": procedures,
            "communes": out}


# ── permis & point mort (extraction de api/modules.py) ──────────────────────────────────────────

def compte_permis_commune(db, commune: str | None, months: int, nature: str | None, dmax) -> dict:
    """permis_12m_n — count sitadel_permits de la commune sur la fenêtre (ancrée sur la FIN DES
    DONNÉES `dmax`, fournie par l'appelant), + le sous-compte géocodé. Rend {"n", "geo"}."""
    return db.execute(text(
        """SELECT count(*) AS n, count(*) FILTER (WHERE geom IS NOT NULL) AS geo
           FROM sitadel_permits
           WHERE (CAST(:c AS text) IS NULL OR commune = :c)
             AND (CAST(:nat AS text) IS NULL OR type = :nat)
             AND date >= :dmax - (:m || ' months')::interval"""),
        {"c": commune, "m": months, "nat": nature, "dmax": dmax}).mappings().first()


def permis_point_mort(db, commune: str | None, months: int, dmax) -> int:
    """point_mort_n — DORMANT au sens OUTIL-PERMIS-FIX-1 (LOT 2), définition UNIQUE : permis de
    construire AUTORISÉ (code ≠ 4 annulé, ≠ 5 commencé, ≠ 6 achevé), sans DAACT, de plus de `months`
    mois (ancré sur `dmax` = fin des données, PLUS sur `now()`), ET aucune parcelle bâtie (emprise de
    bâti MESURÉE ≥ seuil dans `parcel_bati_emprise` = parcelle × empreintes BD TOPO). Le dormant exige
    une parcelle MESURABLE (présente dans la table) : on ne qualifie jamais « nu » un terrain non mesuré.
    Avant : jointure `dryrun_*` au run servi (« absence d'exclusion forte » ≠ absence de bâti) +
    horloge `now()` qui faisait dériver le total — constats du relecteur (28/30 dormants bâtis)."""
    from ... import permis_classe
    if not permis_classe.bati_table_existe(db):   # sans la couche mesurée : aucun dormant (jamais un 500)
        return 0
    # OUTIL-PERMIS-FIX-3 (Point 2) — l'affinage ne peut que RESTREINDRE les 854 : seuil d'âge clampé à
    # ≥ 36 mois (un « Affiner → 24 m+ » ne doit jamais AJOUTER de dormants).
    m_dormant = max(int(months), permis_classe.DORMANT_MOIS)
    pred = permis_classe._dormant_sql("s.", ":dmax").replace(
        f"interval '{permis_classe.DORMANT_MOIS} months'", "(:m || ' months')::interval")
    return int(db.execute(text(
        f"SELECT count(*) FROM sitadel_permits s"
        f" WHERE (CAST(:c AS text) IS NULL OR s.commune = :c) AND {pred}"),
        {"c": commune, "m": m_dormant, "dmax": dmax}).scalar() or 0)


# ── piscines (extraction de api/modules.py:prospection_piscines) ────────────────────────────────

def compte_piscines(db, commune: str | None, bati: str, piscine_surf_min: int,
                    inclure_incertaines: bool) -> dict:
    """n_piscines — agrégats de la source UNIQUE fusionnée `piscines` (PISCINES-2 : FLAIR ∪ CoSIA
    dédoublonnées, statut servie/a_confirmer/ecartee selon la précision mesurée) : total + par
    commune (décroissant). Par défaut seul le statut `servie` compte ; `inclure_incertaines` ajoute
    `a_confirmer` (jamais `ecartee`). Corrections « pas une piscine » exclues. `bati` conservé pour
    compat (filtre emprise bâtie via idu) ; l'outil pisciniste ne l'utilise plus."""
    statuts = "('servie','a_confirmer')" if inclure_incertaines else "('servie')"
    join_bati = "LEFT JOIN p_model_bati b ON b.idu = pi.idu" if bati in ("oui", "non") else ""
    bati_cond = " AND coalesce(b.emprise_bati_m2, 0) > 0" if bati == "oui" \
        else " AND coalesce(b.emprise_bati_m2, 0) = 0" if bati == "non" else ""
    surf_cond = " AND pi.surface_m2 >= :psmin" if piscine_surf_min else ""
    corr_cond = " AND NOT EXISTS (SELECT 1 FROM piscine_corrections pc WHERE pc.idu = pi.idu)"
    # ORF-14 (FIX-ORFEVRE-1) — hors parcelle (idu NULL) exclu : le total du bandeau compte EXACTEMENT
    # ce que la carte/la liste servent (une « servie » introuvable depuis une parcelle n'est pas servie).
    where = (f"WHERE pi.statut IN {statuts} AND pi.idu IS NOT NULL" + bati_cond + surf_cond + corr_cond
             + (" AND pi.commune = :c" if commune else ""))
    params = {"c": commune, "psmin": piscine_surf_min}
    total = int(db.execute(text(
        f"SELECT count(*) FROM piscines pi {join_bati} {where}"), params).scalar() or 0)
    # RECETTE-1 H13.1 — par commune, les DEUX bandes TOUJOURS (confirmées = `servie`, à confirmer =
    # `a_confirmer`), indépendamment de la bascule : l'écran liste les 24 communes avec « N confirmées ·
    # N à confirmer » (plus de compteur unique ambigu ni de « +11 706 » hors contexte). Filtres bati/surf/
    # corrections/commune conservés ; `ecartee` jamais compté. `n` reste le total gouverné par la bascule.
    where_bandes = ("WHERE pi.statut IN ('servie','a_confirmer') AND pi.idu IS NOT NULL"  # ORF-14
                    + bati_cond + surf_cond + corr_cond
                    + (" AND pi.commune = :c" if commune else ""))
    communes = db.execute(text(f"""
        SELECT pi.commune AS commune,
               count(*) FILTER (WHERE pi.statut = 'servie')::int AS confirmees,
               count(*) FILTER (WHERE pi.statut = 'a_confirmer')::int AS a_confirmer,
               count(*) FILTER (WHERE pi.statut IN {statuts})::int AS n
        FROM piscines pi {join_bati} {where_bandes} AND pi.commune IS NOT NULL
        GROUP BY pi.commune ORDER BY confirmees DESC, a_confirmer DESC"""), params).mappings().all()
    return {"total": total, "communes": [dict(c) for c in communes]}


def zan_ocsge_commune(db, commune: str | None = None) -> dict[str, dict]:
    """REPARATIONS-1 lot 5 — LA PRESSION ZAN, SOURCE OFFICIELLE : par commune, l'artificialisation
    2017→2022 du produit DIFFÉRENTIEL OCS GE de l'IGN (flags artif du portail de
    l'artificialisation) + la part artificialisée 2022, agrégées sur l'ASSIETTE CADASTRALE
    (parcel_ocsge × parcels.commune — les emprises hors parcelle, voirie notamment, ne sont pas
    comptées : dit à l'écran). Rend {commune: {artif_ha, renat_ha, part_artif_pct}}."""
    from sqlalchemy import text as _t
    if not db.execute(_t("SELECT to_regclass('parcel_ocsge')")).scalar():
        return {}
    rows = db.execute(_t(
        "SELECT p.commune, "
        "       sum(o.evol_artif_m2) / 10000.0 AS artif_ha, "
        "       sum(o.evol_renat_m2) / 10000.0 AS renat_ha, "
        "       100.0 * sum(o.artif_m2) / NULLIF(sum(ST_Area(p.geom_2975)), 0) AS part_pct "
        "FROM parcel_ocsge o JOIN parcels p ON p.idu = o.idu "
        "WHERE (CAST(:c AS text) IS NULL OR p.commune = :c) "
        "GROUP BY p.commune"), {"c": commune}).mappings().all()
    return {r["commune"]: {
        "artif_ha": round(float(r["artif_ha"] or 0), 1),
        "renat_ha": round(float(r["renat_ha"] or 0), 1),
        "part_artif_pct": round(float(r["part_pct"] or 0), 1),
        "source": "OCS GE (IGN) — diff artificialisation 2017→2022 (officiel), assiette cadastrale",
    } for r in rows}
