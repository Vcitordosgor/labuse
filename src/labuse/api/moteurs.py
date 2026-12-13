"""MOTEURS (Vague 4) — M15 simulateur PLU · M16 assemblage · M17 ZAN · M18 baromètre.

Doctrine inchangée : rien n'est persisté dans le scoring, tout est étiqueté (estimation /
à instruire / indicatif). Les simulations sont des recalculs À BLANC en mémoire.
"""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

router = APIRouter(prefix="/moteurs", tags=["moteurs"])
from ..parcelle_existe import detail_inconnue as _detail_parcelle_inconnue  # CORRECTION-4
from .. import runs


def _pmp(db, alias: str) -> str:
    """CORRECTION-1 — fragment « `alias` est PROPRIÉTAIRE » (famille P/X/U/N/B/V), point unique
    `proprietaire_servi` : un gérant/syndic/emphytéote n'est jamais présenté comme propriétaire."""
    from ..proprietaire_servi import sql_pm_proprietaire
    return sql_pm_proprietaire(db, alias)


def get_db():
    from .app import get_db as _g
    yield from _g()


def _v2run(db: Session) -> str | None:
    """Run scoring v2 servi (M5.1 lot 3.1) — import différé (cycle app ↔ moteurs)."""
    from .app import _score_v2_run_id
    return _score_v2_run_id(db)


def _moteurs_cap(name: str, defaut: int) -> int:
    """M137-O — plafonds des moteurs EN CONFIG (config/moteurs.yaml), plus jamais en dur.
    Repli sur le défaut historique si la config est absente (base de test nue)."""
    try:
        from ..config import load_yaml_config
        return int(load_yaml_config("moteurs").get(name, defaut))
    except Exception:  # noqa: BLE001
        return defaut


def rayons_etude_zone() -> list[float]:
    """CHASSE-DONNEES-FIX-1 (E-77) — rayons (km) acceptés par l'Étude de zone, lus de la config
    (source UNIQUE back ↔ front). Repli sur l'historique si la config est absente."""
    try:
        from ..config import load_yaml_config
        v = load_yaml_config("moteurs").get("rayons_etude_zone")
        return [float(x) for x in v] if v else [0.5, 1, 2, 5]
    except Exception:  # noqa: BLE001
        return [0.5, 1, 2, 5]


@router.get("/config")
def moteurs_config() -> dict:
    """CHASSE-DONNEES-FIX-1 (suite 2, E-77/E-78) — seuils d'écran SERVIS (source unique config/
    moteurs.yaml) : plafond d'assemblage écran, plafond API, rayons d'Étude de zone. Le front ne
    code plus ces bornes en dur (ASM_MAX=8, RAYON_MIN/MAX/PAS, listes divergentes)."""
    return {
        "assemblage_max_ecran": _moteurs_cap("assemblage_max_ecran", 8),
        "assemblage_max_parcelles": _moteurs_cap("assemblage_max_parcelles", 30),
        "rayons_etude_zone": rayons_etude_zone(),
    }


# ───────────────────────── M15 — SIMULATEUR PLU ─────────────────────────
# « Et si cette zone AU passait en U ? » — recalcul À BLANC, JAMAIS persisté.
# Méthode (documentée, honnête) : ESTIMATION PAR ANALOGIE — la SDP estimée des parcelles AU
# = surface × ratio médian (SDP résiduelle / surface) observé sur les parcelles U de la commune
# qui ont un résiduel calculé. Périmètre V1 : une commune, un zonage à la fois.

@router.get("/simulplu/zones")
def simulplu_zones(commune: str | None = None, db: Session = Depends(get_db)) -> list[dict]:
    rows = db.execute(text("""
        SELECT sl.subtype AS zone, count(*) AS n_ilots
        FROM spatial_layers sl WHERE sl.kind = 'plu_gpu_zone' AND (CAST(:c AS text) IS NULL OR sl.commune = :c)
          AND upper(sl.subtype) LIKE 'AU%'
        GROUP BY sl.subtype ORDER BY n_ilots DESC"""), {"c": commune}).mappings().all()
    return [dict(r) for r in rows]


@router.get("/simulplu")
def simulplu(zone: str, commune: str | None = None, offset: int = Query(0, ge=0),   # FIX-C5
             db: Session = Depends(get_db)) -> dict:
    # PERF : le zonage par parcelle est DÉJÀ résolu dans les lignes de cascade du run (detail
    # « Zone PLU « X » … ») → zéro jointure spatiale (l'ancienne version : 2 min 33 s ; celle-ci < 2 s).
    ratio = db.execute(text("""
        SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY r.sdp_residuelle_m2 / NULLIF(p.surface_m2, 0))
        FROM dryrun_cascade_results cr
        JOIN parcels p ON p.id = cr.parcel_id AND (CAST(:c AS text) IS NULL OR p.commune = :c)
        JOIN parcel_residuel r ON r.parcel_id = p.id AND r.sdp_residuelle_m2 > 0
        WHERE cr.run_label = :run AND cr.layer_name = 'zonage_plu_gpu'
          AND cr.detail LIKE 'Zone PLU « U%'"""),
        {"c": commune, "run": runs.cascade()}).scalar()
    # CHASSE-DONNEES-FIX-1 (Lot 4, E-83) — percentile_cont renvoie NULL quand AUCUNE parcelle U
    # comparable n'existe (RNU, ou 0 parcelle U dans la cascade) : l'analogie est NON CALCULABLE,
    # jamais un ratio 0.0 présenté comme mesuré (qui rendait « SDP estimée 0 m² » sur tout le listing).
    ratio_connu = ratio is not None
    ratio_f = float(ratio) if ratio_connu else 0.0
    # M137-O — le plafond de liste sort du DUR (config/moteurs.yaml) ; on sert AUSSI le total réel pour
    # que l'écran DISE « les N premières sur M » (un plafond muet ment — leçon M120-B).
    # PLU Lot A (pagination SOCLE) : `offset` pagine la liste (cap par page) → « Voir N de plus » jusqu'à
    # épuisement. Les TOTAUX (n_total, SDP estimée, bascules) sont calculés sur TOUT le zonage (agrégat
    # dédié) → ils restent STABLES quelle que soit la page servie (un total par page dériverait à chaque
    # « voir plus »).
    cap = _moteurs_cap("simulplu_max", 400)
    agg = db.execute(text("""
        SELECT count(*) AS n_total,
               count(*) FILTER (WHERE round(p.surface_m2) * :ratio >= 300
                                  AND s2.tier IN ('ecartee', 'a_creuser')) AS bascules,
               coalesce(round(sum(round(p.surface_m2) * :ratio)), 0) AS sdp_totale
        FROM dryrun_cascade_results cr
        JOIN parcels p ON p.id = cr.parcel_id AND (CAST(:c AS text) IS NULL OR p.commune = :c)
        LEFT JOIN parcel_p_score_v2 s2 ON s2.parcelle_id = p.idu AND s2.run_id = :v2run
        WHERE cr.run_label = :run AND cr.layer_name = 'zonage_plu_gpu'
          AND cr.detail ILIKE ('%« ' || :z || ' »%') AND p.surface_m2 >= 300"""),
        {"c": commune, "z": zone, "run": runs.cascade(), "v2run": _v2run(db), "ratio": ratio_f}).mappings().one()
    n_total = int(agg["n_total"])
    rows = db.execute(text("""
        SELECT p.idu, round(p.surface_m2) AS surface_m2, s2.tier AS statut_actuel,
               s2.tier AS tier_v2, s2.rang AS rang_v2,
               (d.status IN ('exclue', 'faux_positif_probable')) AS etage0,
               ST_AsGeoJSON(ST_Transform(p.geom_2975, 4326)) AS g
        FROM dryrun_cascade_results cr
        JOIN parcels p ON p.id = cr.parcel_id AND (CAST(:c AS text) IS NULL OR p.commune = :c)
        JOIN dryrun_parcel_evaluations d ON d.parcel_id = p.id AND d.run_label = :run
        LEFT JOIN parcel_p_score_v2 s2 ON s2.parcelle_id = p.idu AND s2.run_id = :v2run
        -- M99 (périmètre point 4) : ILIKE — le seul comparateur de zone servi sensible à la casse ;
        -- la graphie GPU brute est retrouvée quelle que soit sa casse.
        WHERE cr.run_label = :run AND cr.layer_name = 'zonage_plu_gpu'
          AND cr.detail ILIKE ('%« ' || :z || ' »%') AND p.surface_m2 >= 300
        ORDER BY p.surface_m2 DESC LIMIT :cap OFFSET :off"""),
        {"c": commune, "z": zone, "run": runs.cascade(), "v2run": _v2run(db), "cap": cap, "off": max(0, offset)}).mappings().all()
    items = []
    for r in rows:
        # E-83 : sans corpus d'analogie, pas de SDP estimée (None), jamais un « 0 m² » trompeur.
        sdp_est = round(float(r["surface_m2"] or 0) * ratio_f) if ratio_connu else None
        # bandes du socle v2 : ≥300 m² = un signal positif s'ouvre (bascule potentielle)
        bascule = bool(ratio_connu and sdp_est is not None and sdp_est >= 300
                       and r["statut_actuel"] in ("ecartee", "a_creuser"))
        items.append({"idu": r["idu"], "surface_m2": r["surface_m2"], "statut_actuel": r["statut_actuel"],
                      "tier_v2": r["tier_v2"], "rang_v2": r["rang_v2"], "etage0": bool(r["etage0"]),
                      "sdp_estimee_m2": sdp_est, "bascule_potentielle": bascule,
                      "geom": json.loads(r["g"])})
    servis = max(0, offset) + len(items)
    return {
        "zone": zone, "commune": commune or "Toute l'île",
        "calculable": ratio_connu,
        "ratio_analogie": round(ratio_f, 3) if ratio_connu else None,
        "methode": (("SIMULATION À BLANC (rien n'est persisté) — SDP estimée par ANALOGIE : "
                     f"surface × ratio médian SDP/surface des parcelles U de {commune or 'toute l’île'} "
                     f"({round(ratio_f, 3)}). Le vrai recalcul = règlement U appliqué au moteur "
                     "de faisabilité (prochain cycle).") if ratio_connu else
                    ("SIMULATION NON CALCULABLE : aucune parcelle U avec résiduel comparable à "
                     f"{commune or 'toute l’île'} — pas d'analogie possible, aucune SDP estimée.")),
        "n_parcelles": len(items), "n_total": n_total, "cap": cap, "offset": max(0, offset),
        "tronquee": n_total > servis,
        # TOTAUX (tout le zonage, stables) — None si l'analogie n'est pas calculable (jamais 0 mesuré).
        "bascules_potentielles": int(agg["bascules"]) if ratio_connu else 0,
        "sdp_totale_estimee_m2": int(agg["sdp_totale"]) if ratio_connu else None,
        "items": items,
    }


@router.get("/simulplu/procedures")
def simulplu_procedures(db: Session = Depends(get_db)) -> dict:
    """M137-Q — communes RÉELLEMENT en procédure PLU (radar Sudocuh via `veille_plu`, point de
    calcul UNIQUE). Sert le nom de commune CANONIQUE (tel qu'en base) afin que « Simuler → »
    préremplisse EXACTEMENT le périmètre : le registre dit « Trois-Bassins », la base « Les
    Trois-Bassins ». Aucun calcul — on LIT le radar et on joint le nom base par INSEE."""
    from .. import veille_plu as V
    items = V.communes_en_procedure()
    # nom canonique base par INSEE (table 24 lignes) — `to_regclass` évite de lever si la table
    # de contexte n'est pas matérialisée (base de test nue) : on retombe alors sur le nom registre.
    canon: dict[str, str] = {}
    if db.execute(text("SELECT to_regclass('public.commune_conso_enaf')")).scalar():
        canon = {r[0]: r[1] for r in
                 db.execute(text("SELECT insee, commune FROM commune_conso_enaf")).all()}
    for it in items:
        it["commune_radar"] = it["commune"]
        it["commune"] = canon.get(it["insee"]) or it["commune"]   # nom base = préremplissage exact
    return {"communes": items,
            "source": "Radar procédures PLU — SuDocUH (squelette) + registre curaté LABUSE"}


# ───────────────────────── M16 — ASSEMBLAGE MULTI-PARCELLES ─────────────────────────

class AssemblageIn(BaseModel):
    idus: list[str]


def _m2s(v) -> str:
    return f"{round(float(v)):,}".replace(",", "\u202f") + " m²"


def _phrase_gain(sdp_union, seules: list) -> str | None:
    """EXPORTS-FIX-4 (E4) — ce que RÉUNIR les parcelles change, dit en clair."""
    seules = [round(float(x)) for x in seules if isinstance(x, (int, float))]
    if not isinstance(sdp_union, (int, float)) or not seules:
        return None
    somme = sum(seules)
    gain = round(sdp_union) - somme
    base = (f"la seule parcelle constructible ({_m2s(somme)})" if len(seules) == 1
            else "les parcelles seules (" + " + ".join(_m2s(v) for v in seules) + ")")
    if gain <= 0:
        return (f"Réunir ces parcelles ne fait rien gagner : {_m2s(sdp_union)} ensemble, autant que {base} — "
                "les reculs entre elles ne libèrent pas de surface constructible.")
    return f"Réunir ces parcelles fait gagner {_m2s(gain)} de plancher par rapport à {base}."


def _phrase_programme(mixite: dict | None, sdp_gabarit) -> str | None:
    """EXPORTS-FIX-4 (E3) — pourquoi le programme chiffré (règle de mixité) est sous le plancher du gabarit."""
    import re as _re
    m = _re.search(r"programme (?:chiffré ~)?(\d+) m²", " ".join(str((mixite or {}).get(k) or "")
                                                            for k in ("critere", "detail")))
    if not m or not isinstance(sdp_gabarit, (int, float)):
        return None
    prog = int(m.group(1))
    if prog >= round(sdp_gabarit):
        return None
    return (f"Le programme chiffré ({_m2s(prog)}) est le plancher du programme que le bilan vend réellement "
            f"(surface vendable ÷ rendement de 80 %) ; il est inférieur au plancher du gabarit "
            f"({_m2s(sdp_gabarit)}), qui est un maximum réglementaire, pas un programme. C'est lui qui "
            "décide de la règle de mixité.")


@router.post("/assemblage")
def assemblage(body: AssemblageIn, db: Session = Depends(get_db)) -> dict:
    from types import SimpleNamespace

    from ..assemblage import aggregate_assiette, verdicts_contiguite
    from ..faisabilite.marche_commune import prix_terrain_nu_zone
    cap = _moteurs_cap("assemblage_max_parcelles", 30)   # M137-O : plafond EN CONFIG, plus jamais en dur
    demandes = [i.strip().upper() for i in body.idus if i.strip()]
    idus = demandes[:cap]
    tronquee = len(demandes) > cap                        # on le DIRA, jamais une coupe muette
    if len(idus) < 2:
        raise HTTPException(422, "Sélectionnez au moins 2 parcelles")
    # tier SERVI (parcel_p_score_v2) + étage 0 (dry-run servi) + propriétaire moral — plus de vestige
    # de matrice (opportunity_score retiré) ni de champ `statut` doublon (= tier_v2).
    rows = db.execute(text("""
        -- OUT-ASSEMB-013/001 (CONTENANCE-1) — surface de TERRAIN = contenance cadastrale (acte) si
        -- présente, sinon dessin : homogène avec la fiche / le prefill taxe (jamais la surface de dessin seule).
        SELECT p.id, p.idu, round(COALESCE(p.contenance_m2, p.surface_m2)) AS surface_m2, p.commune,
               s2.tier AS tier_v2, s2.rang AS rang_v2,
               (d.status IN ('exclue', 'faux_positif_probable')) AS etage0,
               pm.denomination, pm.siren, pm.groupe_label
        FROM parcels p
        LEFT JOIN dryrun_parcel_evaluations d ON d.parcel_id = p.id AND d.run_label = :run
        LEFT JOIN parcel_p_score_v2 s2 ON s2.parcelle_id = p.idu AND s2.run_id = :v2run
        LEFT JOIN parcelle_personne_morale pm ON pm.idu = p.idu AND """ + _pmp(db, "pm") + """
        WHERE p.idu = ANY(:idus)"""), {"idus": idus, "run": runs.cascade(), "v2run": _v2run(db)}).mappings().all()
    # OUTIL-ASSEMBLAGE-FIX-2 (LOT 4, pt 6) — identifiants DEMANDÉS mais INTROUVABLES en base : nommés
    # explicitement (comme /compare), jamais écartés en silence. Le calcul porte sur les parcelles
    # trouvées ; l'écran dira que la/les introuvable(s) a/ont été écartée(s) du périmètre.
    _trouves = {r["idu"] for r in rows}
    introuvables = [i for i in idus if i not in _trouves]
    # OUTIL-ASSEMBLAGE-FIX-3 (LOT 4) — même quand TOUT (ou tout sauf une) est introuvable, le 404 NOMME
    # les identifiants fautifs au lieu d'un « 0 trouvée(s) sur N » muet : la promesse « introuvable nommé »
    # est tenue dans TOUS les cas, pas seulement quand ≥ 2 parcelles restent valides. Le détail est un
    # objet structuré (introuvables + trouvées + compteurs) que le front liste tel quel.
    if len(rows) < 2:
        _manque = ", ".join(introuvables) if introuvables else "aucun"
        raise HTTPException(404, {
            "message": (f"{len(rows)} parcelle(s) trouvée(s) sur {len(idus)} — "
                        f"il faut au moins 2 parcelles valides. Introuvable(s) : {_manque}."),
            "introuvables": introuvables,
            "trouvees": sorted(_trouves),
            "n_demandes": len(idus),
            "n_trouvees": len(rows),
        })
    # OUTIL-ASSEMBLAGE-FIX-1 (LOT 1) — contiguïté en TROIS verdicts (assemblage.py `classer_lien`) :
    # bord cadastral commun MESURÉ (seule vraie mitoyenneté), contact par un point, petit vide cadastral.
    # Deux graphes : `adj_bord` (vrais bords seuls) → « d'un seul tenant » strict ; `adj_all` (tout lien
    # ≤ ADJ_BUFFER_M) → assiette RELIÉE (gate du chiffrage). Une assiette reliée par un point ou un vide
    # est chiffrée mais n'est PAS annoncée « contiguë »/« d'un seul tenant » (le calcul fusionne les
    # polygones réels SANS combler le vide — audit ASTRA bloquant 1).
    ids = [r["id"] for r in rows]
    idu_of = {r["id"]: r["idu"] for r in rows}
    vc = verdicts_contiguite(db, ids)
    relie = vc["relie"]                          # assiette d'un bloc (gate du chiffrage) ; sinon isolées
    # CORRECTION-6.E (E3) — parcelles NON reliées : AUCUN chiffre (ni capacité, ni surface, ni €). L'API
    # chiffrait CK0451 (Saint-Joseph) + BD0329 (Sainte-Suzanne) à 2,8 M€ ; on nomme les isolées.
    if not relie and len(ids) > 1:
        _lies = {ln["a"] for ln in vc["liens"]} | {ln["b"] for ln in vc["liens"]}
        iso = [idu_of[i] for i in ids if i not in _lies] or [idu_of[i] for i in vc["isolees_ids"]]
        raise HTTPException(422, {"code": "parcelles_non_reliees",
                                  "message": "Parcelles non reliées : un assemblage exige des parcelles "
                                             "contiguës (bord commun, point ou petit vide cadastral).",
                                  "isolees": iso})
    tenant_unique = vc["tenant_unique"]          # d'un seul tenant : vrais bords partout
    contigu = vc["contigu"]                      # « contiguës » = STRICTEMENT les vrais bords partagés
    lien_faible = vc["lien_faible"]              # reliée mais par ≥1 point/vide → chiffrage à réserver
    seen_all = {i for i in ids if i not in vc["isolees_ids"]}
    # liens LISIBLES (idu + verdict + mesure), pour que l'écran dise chaque contact par son nom.
    liens_affiches = [{"a": idu_of[ln["a"]], "b": idu_of[ln["b"]], "type": ln["type"],
                       "longueur_bord_m": ln["longueur_bord_m"], "vide_m": ln["vide_m"]} for ln in vc["liens"]]
    # avertissement de tenant quand l'assiette n'est pas d'un seul tenant (reliée par point/bord court/vide).
    # OUTIL-ASSEMBLAGE-FIX-6 (LOT 5) — un bord cadastral plus court que le seuil est décrit AVEC sa longueur
    # et signalé « à vérifier », jamais comme « un point » / « aucun bord commun ».
    _faibles = [ln for ln in liens_affiches if ln["type"] in ("point", "bord_court", "vide")]
    tenant_avertissement = None
    if lien_faible and _faibles:
        _desc = []
        for ln in _faibles:
            pa, pb = ln["a"][8:], ln["b"][8:]
            if ln["type"] == "point":
                _desc.append(f"{pa}–{pb} : contact par un point (aucun bord commun)")
            elif ln["type"] == "bord_court":
                _desc.append(f"{pa}–{pb} : bord commun très court de {ln['longueur_bord_m']:.2f} m "
                             "(sous le seuil d'un seul tenant) — à vérifier")
            else:
                _desc.append(f"{pa}–{pb} : petit vide cadastral de {ln['vide_m']:.2f} m")
        tenant_avertissement = (
            "Assiette NON d'un seul tenant — " + " ; ".join(_desc)
            + ". Le chiffrage fusionne les polygones réels sans combler ce vide : traiter comme des "
            "parcelles reliées, pas comme une opération d'un seul tenant.")
    # PRIVACY (B) : personne morale = dénomination + SIREN (public) ; particulier = JAMAIS nommé.
    def _proprio(r: dict) -> dict:
        if r["denomination"]:
            return {"type": "personne_morale", "denomination": r["denomination"],
                    "siren": r["siren"], "groupe": r["groupe_label"]}
        return {"type": "particulier"}   # aucune identité — non communiqué
    proprios = [_proprio(r) for r in rows]
    # EXPORTS-FIX-4 (F9/E9) — AFFICHAGE seulement (aucun calcul de l'assemblage ne lit ces champs) : la
    # colonne « Bâti conservé » montre la SDP SERVIE par la fiche (run servi, comme le Dossier et le
    # Comparatif) et l'état du bâti de la lecture unique ; une parcelle nue dit « sans objet ».
    from ..faits_parcelle import etat_bati as _etat_bati
    from .. import bati as _bati_mod
    from .app import _potentiel_transformation_block as _ptb
    _aff: dict[str, dict] = {}
    for r in rows:
        try:
            _lb = _bati_mod.le_bien_block(db, r["idu"])
            _pt = _ptb(db, r["idu"], r["commune"]) or {}
            _aff[r["idu"]] = {"bati_etat": _etat_bati({"le_bien": _lb}),
                              "sdp_residuelle_fiche_m2": (round(float(_pt["sdp_residuelle_m2"]))
                                                          if _pt.get("sdp_residuelle_m2") is not None else None)}
        except Exception:  # noqa: BLE001 — lecture d'affichage, jamais bloquante
            db.rollback()
            _aff[r["idu"]] = {"bati_etat": "indetermine", "sdp_residuelle_fiche_m2": None}
    n_particuliers = sum(1 for pr in proprios if pr["type"] == "particulier")
    tous_pm = n_particuliers == 0
    owners_pm = sorted({pr["denomination"] for pr in proprios if pr["type"] == "personne_morale"})
    # #1 — LE BILAN RÉEL : capacité + bilan CUMULÉS par agrégation des fiche_payload (source unique
    # aggregate_assiette, partagée avec /assemblage/study). Plus jamais la somme frustre des résiduels.
    parcels_lite = [SimpleNamespace(id=r["id"], surface_m2=r["surface_m2"], idu=r["idu"], commune=r["commune"])
                    for r in rows]
    agg = aggregate_assiette(db, parcels_lite)
    # CHASSE-FIX-1 (B-2 / CH-B-M2) — SDP-UNIQUE : la grandeur par DÉFAUT est la SDP BÂTI CONSERVÉ
    # (résiduelle), comme la fiche ; la SDP terrain libéré (table rase, brute) est servie À CÔTÉ, sous
    # ce nom, jamais seule. Avant : l'Assemblage additionnait la SDP brute (913+481→1 480 « +62 % »),
    # contredisant les fiches « bâti conservé » (749+31) des mêmes parcelles sans dire la démolition.
    sdp_libere = agg["sdp_terrain_libere_m2"]          # brute (table rase) — terrain libéré
    sdp = agg["sdp_bati_conserve_m2"]                   # DÉFAUT : bâti conservé (comme la fiche)
    sdp_par = agg["sdp_par_parcelle"]                   # brute par parcelle (= terrain libéré par parcelle)
    sdp_res_par = agg["sdp_residuelle_par_parcelle"]    # conservé par parcelle (= fiche)
    sdp_max_seule = max(sdp_par.values()) if sdp_par else 0          # meilleure seule, BRUTE
    _res_connus = [v for v in sdp_res_par.values() if v is not None]
    # meilleure seule CONSERVÉE (base du gain par défaut) : si aucune résiduelle connue (base de test
    # sans faisabilité), on retombe sur la brute pour ne pas diviser par zéro.
    sdp_max_seule_conserve = max(_res_connus) if _res_connus else sdp_max_seule
    # CONNEXIONS-2 Lot 9.3 (KO-15) — ratio de gain calculé ET arrondi ICI (backend), à la précision
    # servie (2 déc.). Le gain par DÉFAUT compare le conservé de l'union au MEILLEUR conservé seul (plus
    # jamais la brute de l'union vs la brute d'une parcelle) : honnête vis-à-vis des fiches.
    gain_ratio = round(sdp / sdp_max_seule_conserve, 2) if sdp_max_seule_conserve else None
    gain_pct = round((sdp / sdp_max_seule_conserve - 1) * 100) if sdp_max_seule_conserve else None
    # gain « terrain libéré » (brute vs brute), pour l'affichage secondaire de la table rase.
    gain_pct_libere = round((sdp_libere / sdp_max_seule - 1) * 100) if sdp_max_seule else None
    # #2 — VALORISATION : prix du terrain nu de la zone (référentiel UNIQUE prix_terrain_nu_zone),
    # sur la zone dominante de l'assiette. None si hors U/AU ou pas de vente terrain.
    from collections import Counter
    zc = Counter((c, z) for c, z in agg["zones"] if c and z)
    terrain_zone = None
    zone_marche = None            # OUTIL-ASSEMBLAGE-FIX-1 (LOT 4, pt 5) — la zone d'où vient le repère
    # OUTIL-ASSEMBLAGE-FIX-6 (LOT 8) — le PÉRIMÈTRE RÉEL de la médiane du terrain nu est la FAMILLE de zone
    # (`prix_terrain_nu_zone` agrège toute la famille U ou AU de la commune, toutes sous-zones confondues).
    # L'écran nomme donc « zones AU de {commune} », pas la sous-zone AU3c (audit finding 8 : 401 €/m² sur
    # 188 ventes = médiane de la famille AU de Saint-Paul, pas de l'unique AU3c).
    terrain_zone_famille = terrain_zone_commune = None
    zones_mixtes = len({z for _, z in zc}) > 1
    if zc:
        (commune_dom, zone_dom), _ = zc.most_common(1)[0]
        zone_marche = zone_dom
        terrain_zone = prix_terrain_nu_zone(db, commune_dom, zone_dom)
        if terrain_zone:
            terrain_zone_famille = "AU" if str(zone_dom).upper().startswith("AU") else str(zone_dom)[:1].upper()
            terrain_zone_commune = commune_dom
    # EXPORTS-FIX-4 (F6) — le REPÈRE « terrain nu » affiché (il n'entre pas dans la charge foncière) est
    # LE prix du terrain nu des documents : médiane de la SECTION cadastrale de la 1re parcelle (même
    # fonction que le Dossier §8 et le Comparatif), plus une médiane de famille de zone de la commune.
    from ..faits_parcelle import prix_terrain_nu_section as _ptn
    terrain_secteur = None
    try:
        terrain_secteur = _ptn(db, rows[0]["idu"]) if rows else None
    except Exception:  # noqa: BLE001 — repère d'affichage, jamais bloquant
        db.rollback()
    if terrain_secteur and terrain_secteur.get("prix_m2") is not None:
        terrain_zone = {"eur_m2": terrain_secteur["prix_m2"], "n": terrain_secteur.get("n"),
                        "fiabilite": None}
        terrain_zone_famille = terrain_zone_commune = None
        zone_marche = None
    elif terrain_secteur is not None:
        terrain_zone = None
    # OUTIL-ASSEMBLAGE-FIX-1 (LOT 4, pt 4) — existant PARTIEL : au moins une parcelle sans bâti mesuré
    # (son existant est inconnu, pas zéro) → le total d'existant est PARTIEL et aucun « ajout » précis
    # ne doit en être déduit. On le DIT ; distinct d'un existant mesuré à zéro.
    _exist_par = agg.get("sdp_existante_par_parcelle") or {}
    existant_partiel = any(v is None for v in _exist_par.values())
    existant_mesurees = sum(1 for v in _exist_par.values() if v is not None)
    # COCORICO-2 (lot F) — « Si conservé » = SOMME DES RÉSIDUELS PAR PARCELLE (une seule méthode, côté
    # serveur), EXACTEMENT la colonne « Conservé » du tableau : pour chaque parcelle, la résiduelle de la
    # fiche (potentiel de transformation) si connue, sinon la résiduelle agrégée ; un terrain nu (« sans
    # objet ») et une résiduelle inconnue ne comptent pas. Remplace l'ancienne soustraction d'union
    # (terrain libéré − existant total) qui donnait +380 au lieu de +308 pour CN0479+CN0480+CN0397.
    def _conserve_affiche(r):
        a = _aff.get(r["idu"], {})
        if a.get("bati_etat") == "nu":
            return 0
        f = a.get("sdp_residuelle_fiche_m2")
        return f if f is not None else sdp_res_par.get(r["id"])
    _conserve_vals = [v for r in rows if (v := _conserve_affiche(r)) is not None]
    sdp_conserve_total = round(sum(_conserve_vals)) if _conserve_vals else None
    # #3 — le SCORE reste calculé mais DORMANT (jamais servi à l'écran : doctrine M120, pas de
    # « qualité N/100 »). Conservé pour un tri éventuel ; l'écran montre les FAITS qu'il agrégeait.
    # « sans potentiel » = aucune capacité MÊME terrain libéré (brute ≤ 0) ou tout étage 0 — sinon on
    # rend le bloc (une assiette bâtie à 100 % garde une capacité « terrain libéré » à montrer, dite).
    sans_potentiel = sdp_libere <= 0 or all(bool(r["etage0"]) for r in rows)
    score_dormant = 0 if sans_potentiel else round(min(100, (45 if contigu else 10)
                  + 20 * min(1, 2 / max(1, len(owners_pm) + n_particuliers))
                  + (10 if tous_pm else 0) + 25 * min(1, sdp_libere / 3000)))
    return {
        "n": len(rows), "contigu": contigu,
        # OUTIL-ASSEMBLAGE-FIX-1 (LOT 1) — verdicts de contiguïté distincts :
        # `contigu`/`tenant_unique` = vrais bords partout ; `relie` = assiette d'un bloc (gate du
        # chiffrage, inclut point/vide) ; `lien_faible` = reliée mais par ≥1 contact ponctuel/petit vide.
        "relie": relie, "tenant_unique": tenant_unique, "lien_faible": lien_faible,
        "liens": liens_affiches, "tenant_avertissement": tenant_avertissement,
        # RECETTE-1 (H5, Vic) — les parcelles ISOLÉES (hors du bloc relié de la 1ʳᵉ parcelle, > tolérance
        # cadastrale) : l'étape 2 les nomme quand « pas d'assemblage possible » (elles ne se touchent pas).
        "isolees": [r["idu"] for r in rows if r["id"] not in seen_all],
        "lecture_capacite": agg.get("lecture_capacite"), "bilan_conditionnel": agg.get("bilan_conditionnel"),
        "surface_totale_m2": agg["surface_cumulee_m2"],
        # NU-G-007 — part de l'assiette EN ZONE CONSTRUCTIBLE + % hors zone (alignés sur l'Étude du même
        # assemblage) : la SDP combinée est bornée à cette part, le % hors zone est DIT à l'écran.
        "surface_constructible_m2": agg.get("surface_constructible_m2"),
        "pct_hors_zone": agg.get("pct_hors_zone"),
        # OUTIL-ASSEMBLAGE-FIX-1 (LOT 2) — capacité calculée ZONE PAR ZONE : décomposition (chaque
        # portion avec ses règles d'emprise/hauteur/recul) + contraintes retranchées visibles (m²).
        "zones_detail": agg.get("zones_detail"),
        "retranchements": agg.get("retranchements"),
        # OUTIL-ASSEMBLAGE-FIX-2 (LOT 4, pt 6) — introuvables nommés + nombre DEMANDÉ (l'écran ne dit
        # plus « N parcelles » quand il en manque) ; (LOT 1) obligation de mixité portée par l'union.
        "introuvables": introuvables, "n_demandes": len(idus),
        "mixite": agg.get("mixite"),
        "tronquee": tronquee, "cap": cap,
        # #1 — capacité cumulée RÉELLE (fiche_payload agrégé). SDP-UNIQUE (CHASSE-FIX-1 B-2) :
        # `sdp_combinee_m2` = SDP BÂTI CONSERVÉ (défaut, comme la fiche) ; `sdp_terrain_libere_m2` =
        # SDP table rase (brute, démolition supposée), servie À CÔTÉ sous ce nom, jamais seule.
        "sdp_combinee_m2": sdp,                                  # = bâti conservé (défaut)
        "sdp_bati_conserve_m2": sdp,
        # COCORICO-2 (lot F) — « Si conservé » affiché = somme des résiduels par parcelle (= colonne « Conservé »).
        "sdp_conserve_total_m2": sdp_conserve_total,
        "sdp_terrain_libere_m2": sdp_libere,
        "sdp_existante_totale_m2": agg["sdp_existante_totale_m2"],
        "sdp_conserve_estimation": agg["conserve_estimation"],
        # LOT 4 (pt 4) — existant PARTIEL (≥1 parcelle sans bâti mesuré) : le total est partiel, aucun
        # ajout précis n'en est déduit ; distinct d'un existant mesuré à zéro.
        "existant_partiel": existant_partiel,
        "existant_mesurees": existant_mesurees,
        "sdp_max_seule_m2": sdp_max_seule,                       # meilleure seule BRUTE
        "sdp_max_seule_conserve_m2": sdp_max_seule_conserve,     # meilleure seule CONSERVÉE
        "gain_ratio": gain_ratio, "gain_pct": gain_pct,          # gain par défaut = base conservée
        "gain_pct_libere": gain_pct_libere,                      # gain de la table rase (brute)
        # LOGEMENTS-SOURCE-UNIQUE — la fourchette de logements combinée (ancien calcul de capacité)
        # n'est plus servie : l'écran Assemblage renvoie déjà vers l'Étude de faisabilité (aucun
        # lecteur front depuis IMPLANTATION-4) — le nombre de logements n'a qu'une seule source.
        "n_chiffrables": agg["n_chiffrables"],
        "ca": agg["ca"], "charge_fonciere": agg["charge_fonciere"],
        "prix_sortie_eur_m2": agg.get("prix_sortie_eur_m2"),   # RETOURS-25 (pt 1) — ligne « Prix de sortie » du Bilan

        "note_sdp": "Capacité et bilan calculés sur l'UNION des géométries (ASSEMBLAGE-2) : une seule "
                    "assiette (reculs INTERNES supprimés à la fusion), un seul moteur de capacité, une "
                    "seule VRD sur l'emprise réellement aménagée de l'ensemble. La SDP « bâti conservé » "
                    "garde les constructions existantes (comme les fiches) ; la SDP « terrain libéré » "
                    "suppose la DÉMOLITION du bâti existant. Accords, propriétaires et faisabilité "
                    "restent à vérifier.",
        # #2 — valorisation (référentiel unique prix terrain nu de zone)
        # LOT 4 (pt 5) — on NOMME la zone du repère et sa règle de choix (zone la plus représentée en
        # nombre de parcelles ; départage au 1ᵉʳ groupe) : ce repère n'entre PAS dans la charge foncière.
        "terrain_zone_eur_m2": (terrain_zone or {}).get("eur_m2"),
        "terrain_zone_fiabilite": (terrain_zone or {}).get("fiabilite"),
        "terrain_zone_n": (terrain_zone or {}).get("n"), "zones_mixtes": zones_mixtes,
        "terrain_zone_zone": zone_marche,
        # OUTIL-ASSEMBLAGE-FIX-6 (LOT 8) — famille + commune = le périmètre RÉEL de la médiane (toute la
        # famille U/AU de la commune), nommé « zones {famille} de {commune} » à l'écran.
        "terrain_zone_famille": terrain_zone_famille, "terrain_zone_commune": terrain_zone_commune,
        # EXPORTS-FIX-4 (E3/E4) — phrases d'explication, UNE source pour l'écran et le PDF.
        "phrase_gain": _phrase_gain(sdp_libere, [sdp_par.get(r["id"]) for r in rows
                                                 if not agg["capacite_absente_par_parcelle"].get(r["id"])]),
        "phrase_programme": _phrase_programme(agg.get("mixite"), sdp_libere),
        # EXPORTS-FIX-4 (F6) — périmètre du repère quand il vient de la section cadastrale de tête.
        "terrain_secteur_idu": (rows[0]["idu"] if rows and terrain_secteur and terrain_secteur.get("prix_m2") is not None else None),
        # B — approche propriétaire (privacy) — LOT 4 (pt 6) : on compte les PERSONNES MORALES identifiées
        # et on QUALIFIE les parcelles restantes (« sans personne morale identifiée »), sans inventer un
        # nombre de particuliers distincts (plusieurs parcelles peuvent appartenir au même propriétaire).
        "proprietaires_pm": owners_pm,
        "n_personnes_morales": len(owners_pm),
        "n_parcelles_sans_pm": n_particuliers,     # = nb de parcelles sans PM identifiée (jamais « N particuliers »)
        "n_particuliers": n_particuliers,          # (compat ascendante — ne plus présenter comme des particuliers distincts)
        "tous_personnes_morales": tous_pm,
        # C — indivision : NON détectable en base (aucune structure de propriété physique en open data)
        "indivision_detectable": False,
        "score_assemblage": score_dormant, "sans_potentiel": sans_potentiel,
        # items : `sdp_m2` = brute (terrain libéré) par parcelle ; `sdp_residuelle_m2` = bâti conservé
        # par parcelle (= fiche), `sdp_existante_m2` = bâti déjà debout. None si faisabilité absente.
        # OUTIL-ASSEMBLAGE-FIX-6 (LOT 7) — capacité ABSENTE (fiche sans fourchette) → `sdp_m2 = None` +
        # `capacite_absente` : l'écran écrit « non calculée », pas « reconstruction 0 m² » (un 0 muet).
        "items": [{"idu": r["idu"], "surface_m2": r["surface_m2"],
                   "sdp_m2": (None if agg["capacite_absente_par_parcelle"].get(r["id"])
                              else sdp_par.get(r["id"], 0)),
                   "capacite_absente": bool(agg["capacite_absente_par_parcelle"].get(r["id"])),
                   "sdp_residuelle_m2": sdp_res_par.get(r["id"]),
                   "sdp_existante_m2": agg["sdp_existante_par_parcelle"].get(r["id"]),
                   **_aff.get(r["idu"], {}),
                   "tier_v2": r["tier_v2"], "rang_v2": r["rang_v2"], "etage0": bool(r["etage0"]),
                   "proprio": pr}
                  for r, pr in zip(rows, proprios)],
    }


# OUTILS-MUSCLER-1 Lot B (B2) — les VOISINES CONTIGUËS d'une parcelle, servies à l'utilisateur
# (le moteur ST_DWithin/union-find suivait la sélection ; il la propose désormais). Premier anneau
# seulement : contact cadastral ADJ_BUFFER_M (0,5 m) sur `parcels` — le domaine public NON CADASTRÉ
# (voirie…) est absent de la table et coupe l'anneau par construction (une route > 0,5 m sépare).
# « Même propriétaire » = ÉGALITÉ DE SIREN (fichiers PM DGFiP), jamais un match par nom (doctrine
# Scan patrimoine) ; deux particuliers ne sont JAMAIS déclarés « même propriétaire » (aucune
# identité de personne physique en base — dit plutôt qu'inventé).

@router.get("/assemblage/voisines")
def assemblage_voisines(idu: str, db: Session = Depends(get_db)) -> dict:
    """Voisines contiguës (1ᵉʳ anneau) de la parcelle `idu` : surface/zonage Sourcés, SDP
    résiduelle Estimée (même grandeur que la fiche — p_model_ext_dataset à l'année de scoring),
    propriétaire sous la règle privacy de l'assemblage. Tri : même propriétaire d'abord."""
    from ..assemblage import ADJ_BUFFER_M
    from .app import _check_idu
    idu = _check_idu(idu)
    ref = db.execute(text("SELECT p.id, pm.siren FROM parcels p "
                          "LEFT JOIN parcelle_personne_morale pm ON pm.idu = p.idu "
                          "WHERE p.idu = :i"), {"i": idu.strip().upper()}).mappings().first()
    if not ref:
        raise HTTPException(404, _detail_parcelle_inconnue())
    # `p_model_ext_dataset` (feature store, non-ORM) peut manquer sur une base neuve — même garde
    # que models.py : la SDP est alors servie inconnue, jamais un 500.
    has_ext = bool(db.execute(text("SELECT to_regclass('p_model_ext_dataset') IS NOT NULL")).scalar())
    annee = db.execute(text("SELECT max(annee) FROM p_model_ext_dataset")).scalar() if has_ext else None
    join_ext = "LEFT JOIN p_model_ext_dataset d ON d.idu = b.idu AND d.annee = :annee" if has_ext else ""
    sdp_expr = "round(d.sdp_residuelle_m2)::int" if has_ext else "NULL::int"
    ordre = ("meme_proprietaire DESC, d.sdp_residuelle_m2 DESC NULLS LAST, b.idu" if has_ext
             else "meme_proprietaire DESC, b.idu")
    rows = db.execute(text(f"""
        SELECT b.idu, round(b.surface_m2)::int AS surface_m2,
               coalesce(z.zone_lib, z.zone_fam) AS zone,
               {sdp_expr} AS sdp_residuelle_m2,
               pm.denomination, pm.siren,
               (pm.siren IS NOT NULL AND pm.siren = CAST(:siren AS text)) AS meme_proprietaire
        FROM parcels a
        JOIN parcels b ON b.id <> a.id AND ST_DWithin(a.geom_2975, b.geom_2975, :buf)
        LEFT JOIN parcel_zone_plu z ON z.idu = b.idu
        {join_ext}
        LEFT JOIN parcelle_personne_morale pm ON pm.idu = b.idu AND {_pmp(db, "pm")}
        WHERE a.id = :pid
        ORDER BY {ordre}"""),
        {"pid": ref["id"], "buf": ADJ_BUFFER_M, "annee": annee,
         "siren": ref["siren"]}).mappings().all()
    items = []
    for r in rows:
        d_ = dict(r)
        d_["meme_proprietaire"] = bool(r["meme_proprietaire"])
        # MÊME règle privacy que l'assemblage : PM = dénomination + SIREN ; particulier jamais nommé.
        d_["proprio"] = ({"type": "personne_morale", "denomination": r["denomination"],
                          "siren": r["siren"]} if r["denomination"] else {"type": "particulier"})
        d_.pop("denomination", None); d_.pop("siren", None)
        items.append(d_)
    return {"idu": idu.strip().upper(), "n": len(items),
            "n_meme_proprietaire": sum(1 for i in items if i["meme_proprietaire"]),
            "depart_pm": ref["siren"] is not None,   # départ = particulier → « même propriétaire » indécidable, dit à l'écran
            "items": items}


# ──────────── OUTILS-MUSCLER-2 — HISTOIRE DE LA PARCELLE (la frise des faits) ────────────
# DOCTRINE (mandat B2) : des FAITS datés, jamais un récit — aucune corrélation entre familles,
# aucun « la parcelle a été valorisée ». Chaque fait porte sa source et la MAILLE RÉELLE de sa
# date (jour / année / millésime) : une année seule s'affiche « 2024 », jamais « 01/01/2024 ».
# Familles (Lot A, les 4 retenues) : ventes DVF (jour), permis Sit@del (autorisation jour,
# dépôt 83 % année, DAACT jour), propriétaire PM (MILLÉSIME — écart constaté entre deux
# situations au 1ᵉʳ janvier, jamais une date), découpes DFI (jour). Privacy : PM nommée,
# particulier jamais nommé (les sources propriétaire sont PM-only par construction).

_HISTOIRE_SOURCES = {
    "vente": "DVF (DGFiP) — ventes actées",
    "permis": "Sit@del (SDES) — autorisations d'urbanisme",
    "proprietaire": "DGFiP — parcelles des personnes morales (millésimes annuels)",
    "decoupe": "DFI — documents de filiation informatisés (DGFiP)",
}
# Cap d'affichage des listes mère/fille d'une découpe (un remaniement peut lier 789 parcelles à
# une seule) — le TOTAL est toujours servi (n_parcelles), seule la liste est bornée, dit au front.
_HISTOIRE_CAP_FILIATION = 12


def _histoire_date(d, faits_annee_seule: bool = False) -> tuple[str | None, str, int | None]:
    """(date_servie, maille, annee) — convention Sit@del (FIX-4/A3) : un 01/01 est une année
    seule (la source ne publie que l'année) → « 2024 », maille 'annee'."""
    if d is None:
        return None, "jour", None
    if faits_annee_seule and (d.month, d.day) == (1, 1):
        return str(d.year), "annee", d.year
    return d.isoformat(), "jour", d.year


@router.get("/histoire/{idu}")
def histoire_parcelle(idu: str, db: Session = Depends(get_db)) -> dict:
    """Les faits DATÉS de la parcelle, toutes familles, du plus récent au plus ancien (B1).
    Parcelle sans fait : réponse vide explicite, jamais une erreur (B3). Aucune lecture
    run-scopée (aucun score servi ici) ; aucune écriture."""
    from .app import _check_idu
    idu = _check_idu(idu)
    idu = idu.strip().upper()
    if not db.execute(text("SELECT 1 FROM parcels WHERE idu = :i"), {"i": idu}).scalar():
        raise HTTPException(404, _detail_parcelle_inconnue())
    faits: list[dict] = []

    # E2 (REMONTER-TEMPS-2) — date de NAISSANCE DFI de la parcelle courante (1re fois qu'elle apparaît
    # comme fille d'une filiation). Une vente DVF datée AVANT cette naissance a été ré-attribuée à la
    # parcelle par `id_parcelle` alors qu'elle portait en réalité sur la parcelle MÈRE — on garde la
    # date vraie mais on le DIT (point « sur la parcelle mère »). None si la table/la ligne manque.
    naissance_dfi = None
    if bool(db.execute(text("SELECT to_regclass('dfi_filiation') IS NOT NULL")).scalar()):
        naissance_dfi = db.execute(text(
            "SELECT min(date_validation) FROM dfi_filiation WHERE idu_fille = :i"), {"i": idu}).scalar()

    # ── 1. VENTES — vivante (2021→) + archives (2014→2020, non-ORM, 0 recouvrement vérifié).
    # UNE ligne par MUTATION (idiome FIX-4/B3, scoreur.py) : DISTINCT ON (id_mutation) garde le
    # local principal (le plus bâti) — sinon une vente Maison+Dépendance s'afficherait deux fois.
    has_histo = bool(db.execute(text("SELECT to_regclass('dvf_mutations_histo') IS NOT NULL")).scalar())
    histo_union = ("UNION ALL SELECT id_mutation, date_mutation, valeur_fonciere, surface_reelle_bati, "
                   "surface_terrain, type_local, nature_mutation FROM dvf_mutations_histo "
                   "WHERE id_parcelle = :i" if has_histo else "")
    for r in db.execute(text(f"""
        SELECT DISTINCT ON (id_mutation) id_mutation, date_mutation, valeur_fonciere,
               surface_reelle_bati, surface_terrain, type_local, nature_mutation
        FROM (SELECT id_mutation, date_mutation, valeur_fonciere, surface_reelle_bati,
                     surface_terrain, type_local, nature_mutation
              FROM dvf_mutations_parcelle WHERE id_parcelle = :i {histo_union}) u
        ORDER BY id_mutation, surface_reelle_bati DESC NULLS LAST"""),
        {"i": idu}).mappings().all():
        date, maille, annee = _histoire_date(r["date_mutation"])
        # E2 — mutation antérieure à la naissance DFI de la parcelle = elle portait sur la mère.
        sur_mere = bool(naissance_dfi and r["date_mutation"] and r["date_mutation"] < naissance_dfi)
        faits.append({
            "famille": "vente", "date": date, "maille": maille, "annee": annee,
            "libelle": f"{r['nature_mutation'] or 'Mutation'}{' — ' + r['type_local'] if r['type_local'] else ''}",
            "sur_parcelle_mere": sur_mere,
            "chiffres": {
                # valeur de la MUTATION entière (elle peut couvrir plusieurs parcelles) — dit tel quel.
                "prix_eur": float(r["valeur_fonciere"]) if r["valeur_fonciere"] is not None else None,
                "surface_bati_m2": round(r["surface_reelle_bati"]) if r["surface_reelle_bati"] else None,
                "surface_terrain_m2": round(r["surface_terrain"]) if r["surface_terrain"] else None,
                "statut": "Sourcé",
            },
            "source": _HISTOIRE_SOURCES["vente"],
        })

    # ── 2. PERMIS — un fait PAR ÉVÉNEMENT DATÉ du permis (dépôt / autorisation / DAACT), chacun à
    # sa maille réelle. KELFONCIER-FIX-1 (Lot C) — l'état ANNULÉ (ETAT_DAU=4) est enfin DIT (avant,
    # l'événement d'autorisation d'un permis annulé s'affichait « autorisé » à l'identique). Source
    # unique : ingestion.permits.est_annule (jamais le code brut).
    from ..ingestion.permits import est_annule as _permis_annule
    from .. import permis_classe   # OUTIL-PERMIS-FIX-8 (LOT 1) — même validation du dépôt que la fiche
    # OUTIL-PERMIS-FIX-8 (LOT 1) — la frise datait l'événement « déposé » sur la date BRUTE (DR_DEPOT),
    # dont l'année peut contredire l'AN_DEPOT publié. `date_depot` passe par LA fonction unique : NULL
    # si écarté → l'événement « déposé » n'est alors PAS émis (rien à sa place), l'autorisation reste.
    for r in db.execute(text(f"""
        SELECT permit_id, type, date::date AS d_autorisation,
               ({permis_classe.depot_affichable_sql("")}) AS date_depot,
               raw->>'etat' AS etat,
               NULLIF(raw->>'daact', '')::date AS d_daact,
               NULLIF(raw->>'nb_lgt', '') AS nb_lgt, NULLIF(raw->>'surf_hab', '') AS surf_hab
        FROM sitadel_permits WHERE idu_codes ? :i ORDER BY date"""),
        {"i": idu}).mappings().all():
        chiffres = {
            "nb_logements": int(float(r["nb_lgt"])) if r["nb_lgt"] else None,
            "surf_hab_m2": round(float(r["surf_hab"])) if r["surf_hab"] else None,
            "statut": "Sourcé",
        }
        annule = _permis_annule({"etat": r["etat"]})
        commun = {"famille": "permis", "permit_id": r["permit_id"], "type_permis": r["type"],
                  "chiffres": chiffres, "source": _HISTOIRE_SOURCES["permis"]}
        if r["date_depot"]:
            date, maille, annee = _histoire_date(r["date_depot"], faits_annee_seule=True)
            faits.append({**commun, "date": date, "maille": maille, "annee": annee,
                          "libelle": f"Permis {r['type']} déposé"})
        if r["d_autorisation"]:
            date, maille, annee = _histoire_date(r["d_autorisation"])
            faits.append({**commun, "date": date, "maille": maille, "annee": annee,
                          "libelle": f"Permis {r['type']} {'annulé' if annule else 'autorisé'}"})
        if r["d_daact"]:
            date, maille, annee = _histoire_date(r["d_daact"])
            faits.append({**commun, "date": date, "maille": maille, "annee": annee,
                          "libelle": "Travaux achevés (DAACT)"})

    # ── 3. PROPRIÉTAIRE PM — le lecteur UNIQUE existant (proprietaire_historique.historique) :
    # un changement est un CONSTAT entre deux millésimes, maille = millésime (jamais une date).
    from ..proprietaire_historique import historique
    hist = historique(db, idu)
    for ch in (hist or {}).get("changements", []):
        # DONNEES-FIX-1 lot B — la classification (SIREN réels ↔ pseudo « U… »/absent) vit désormais
        # dans proprietaire_historique.changements_millesimes : UNE seule règle pour la fiche §Identité
        # ET cette frise. On lit le drapeau `non_identifiable` ; on n'affirme AUCUN changement quand la
        # source ne le permet pas — un tiret neutre « propriétaire PM non identifiable », jamais inventé.
        if ch.get("non_identifiable"):
            faits.append({
                "famille": "proprietaire", "date": None, "maille": "millesime",
                "annee": ch["a_millesime"],
                "de_millesime": ch["de_millesime"], "a_millesime": ch["a_millesime"],
                "libelle": "Propriétaire PM non identifiable (DGFiP)",
                "non_identifiable": True,
                "chiffres": {"statut": "Sourcé"},
                "source": _HISTOIRE_SOURCES["proprietaire"],
            })
            continue
        faits.append({
            "famille": "proprietaire", "date": None, "maille": "millesime",
            "annee": ch["a_millesime"],
            "de_millesime": ch["de_millesime"], "a_millesime": ch["a_millesime"],
            "libelle": "Changement de propriétaire (personne morale)",
            "avant": {"siren": ch["siren_avant"], "denomination": ch["denomination_avant"]},
            "apres": {"siren": ch["siren_apres"], "denomination": ch["denomination_apres"]},
            "chiffres": {"statut": "Sourcé"},
            "source": _HISTOIRE_SOURCES["proprietaire"],
        })

    # ── 4. DÉCOUPES — dfi_filiation (non-ORM, premier service de la table). Regroupées par
    # (date, nature, sens) : un remaniement lie des centaines de parcelles → UNE ligne par acte,
    # liste bornée (cap dit), total toujours servi.
    if bool(db.execute(text("SELECT to_regclass('dfi_filiation') IS NOT NULL")).scalar()):
        for r in db.execute(text("""
            SELECT date_validation, nature, (idu_fille = :i) AS en_fille,
                   count(*) AS n,
                   (array_agg(DISTINCT CASE WHEN idu_fille = :i THEN idu_mere ELSE idu_fille END))[1:%d] AS autres
            FROM dfi_filiation WHERE idu_fille = :i OR idu_mere = :i
            GROUP BY date_validation, nature, (idu_fille = :i)
            ORDER BY date_validation""" % _HISTOIRE_CAP_FILIATION),
            {"i": idu}).mappings().all():
            date, maille, annee = _histoire_date(r["date_validation"])
            nature = r["nature"] or "document de filiation"
            faits.append({
                "famille": "decoupe", "date": date, "maille": maille, "annee": annee,
                "libelle": (f"Parcelle issue d'un {nature}" if r["en_fille"]
                            else f"{nature.capitalize()} — parcelle d'origine"),
                "parcelles_liees": list(r["autres"] or []),
                "n_parcelles_liees": int(r["n"]),
                "chiffres": {"statut": "Sourcé"},
                "source": _HISTOIRE_SOURCES["decoupe"],
            })

    # tri : plus récent d'abord (année de la maille ; à année égale, le jour connu passe après
    # l'année seule pour rester stable — l'écran empile de toute façon les faits d'une même année).
    faits.sort(key=lambda f: (f["annee"] or 0, f["date"] or ""), reverse=True)

    # ── C6 — millésimes des sources servies (lus des données, même honnêteté que l'app).
    maj_dvf = db.execute(text("SELECT max(date_mutation) FROM dvf_mutations_parcelle")).scalar()
    maj_sit = db.execute(text("SELECT max(date::date) FROM sitadel_permits")).scalar()
    # E1 (REMONTER-TEMPS-2) — le millésime PM COURANT servi (Scan patrimoine, dashboard) vit dans
    # `parcelle_personne_morale` (snapshot annuel, ici 2025), PAS dans la table timeline
    # `pm_proprietaires_millesimes` (qui s'arrête à 2024). On lit le vrai snapshot en base, jamais une
    # constante, et on affiche la borne haute réelle (max des deux tables).
    mil_time = db.execute(text("SELECT max(millesime) FROM pm_proprietaires_millesimes")).scalar()
    mil_cur = db.execute(text(
        "SELECT max(millesime) FROM parcelle_personne_morale WHERE millesime ~ '^[0-9]{4}$'")).scalar()
    mil_ff = max((int(m) for m in (mil_time, mil_cur) if m and str(m).isdigit()), default=None)
    maj_dfi = (db.execute(text("SELECT max(date_validation) FROM dfi_filiation")).scalar()
               if bool(db.execute(text("SELECT to_regclass('dfi_filiation') IS NOT NULL")).scalar()) else None)
    return {
        "idu": idu, "n": len(faits), "faits": faits,
        "cap_filiation": _HISTOIRE_CAP_FILIATION,
        "sources": [
            {"cle": "dvf", "nom": "DVF (DGFiP)", "maj": maj_dvf.isoformat() if maj_dvf else None},
            {"cle": "sitadel", "nom": "Sit@del (SDES)", "maj": maj_sit.isoformat() if maj_sit else None},
            {"cle": "ff", "nom": "Fichiers fonciers PM (DGFiP)",
             "maj": f"millésimes 2019→{mil_ff}" if mil_ff else None},
            {"cle": "dfi", "nom": "DFI (DGFiP)", "maj": maj_dfi.isoformat() if maj_dfi else None},
        ],
    }


@router.get("/parcellaire-epoque/{idu}")
def parcellaire_epoque(idu: str, db: Session = Depends(get_db)) -> dict:
    """REMONTER-TEMPS-2 Lot B — le contour de la/les parcelle(s) MÈRE d'origine de la parcelle
    courante, quand elle est CAPTÉE dans `cadastre_historique` (RETOURS-14 : cette table ne stocke que
    les parcelles d'origine DISPARUES du cadastre actuel — les mères de divisions). Sert à faire voir,
    sous l'ortho ancienne, l'ancienne découpe avant que la parcelle courante n'existe. `features` vide
    quand la mère n'est pas captée (le front dit alors « pas de parcellaire d'époque pour cette
    parcelle » — jamais un contour inventé)."""
    from .app import _check_idu
    idu = _check_idu(idu)
    idu = idu.strip().upper()
    if not db.execute(text("SELECT 1 FROM parcels WHERE idu = :i"), {"i": idu}).scalar():
        raise HTTPException(404, _detail_parcelle_inconnue())
    features: list[dict] = []
    millesimes: set[str] = set()
    a_cad = bool(db.execute(text("SELECT to_regclass('cadastre_historique') IS NOT NULL")).scalar())
    a_dfi = bool(db.execute(text("SELECT to_regclass('dfi_filiation') IS NOT NULL")).scalar())
    if a_cad and a_dfi:
        for r in db.execute(text("""
            SELECT DISTINCT ch.idu AS idu_mere, ch.millesime, ST_AsGeoJSON(ch.geom) AS gj
            FROM cadastre_historique ch
            JOIN dfi_filiation f ON f.idu_mere = ch.idu
            WHERE f.idu_fille = :i AND ch.geom IS NOT NULL"""), {"i": idu}).mappings().all():
            features.append({"type": "Feature",
                             "properties": {"idu_mere": r["idu_mere"], "millesime": r["millesime"]},
                             "geometry": json.loads(r["gj"])})
            if r["millesime"]:
                millesimes.add(r["millesime"])
    mils = sorted(millesimes)
    return {"idu": idu, "type": "FeatureCollection", "features": features,
            "millesimes": mils, "millesime": mils[-1] if mils else None,
            "source": "Cadastre d'époque (Etalab/PCI) — parcelle d'origine (DGFiP)"}


# ───────────────────────── M17 — SIMULATEUR ZAN ─────────────────────────

# Point 41 — RÈGLE D'OR : distinction Sourcé (observé) / Estimé (dérivé) stricte, caveat systématique.
_ZAN_CAVEAT = ("Estimation — cadre ZAN en réforme (loi TRACE : échéance 2031 possiblement reportée à "
               "2034). Le Schéma d'Aménagement Régional (SAR) de La Réunion n'a pas finalisé la territorialisation → règle par défaut de "
               "-50 % appliquée. À confirmer auprès des documents d'urbanisme.")
_ENAF_SOURCE = "Portail national de l'artificialisation · Cerema · Fichiers fonciers (CONSOENAF 2009-2024)"


def _zan_indicateur(db: Session, commune: str | None = None) -> list[dict]:
    """Indicateur ZAN par commune : consommé OBSERVÉ (Sourcé) + budget/reste DÉRIVÉS -50 % (Estimé).
    Aucune fabrication : uniquement les communes présentes dans commune_conso_enaf."""
    rows = db.execute(text(
        "SELECT commune, conso_2011_2021_m2 AS c1121, conso_2021_2024_m2 AS c2124, "
        "hab_2011_2021_m2 AS h1121, "
        "CAST(to_jsonb(e)->>'conso_2024_2025_m2' AS double precision) AS conso_2024_2025_m2, "
        "CAST(to_jsonb(e)->>'hab_2024_2025_m2' AS double precision) AS hab_2024_2025_m2, "
        "CAST(to_jsonb(e)->>'conso_2021_2025_m2' AS double precision) AS conso_2021_2025_m2, "
        "CAST(to_jsonb(e)->>'hab_2021_2025_m2' AS double precision) AS hab_2021_2025_m2, "
        "millesime, source_nom, source_url FROM commune_conso_enaf e "
        "WHERE (CAST(:c AS text) IS NULL OR commune = :c) ORDER BY conso_2011_2021_m2 DESC NULLS LAST"),
        {"c": commune}).mappings().all()
    out = []
    for r in rows:
        c1121, c2124 = float(r["c1121"] or 0), float(r["c2124"] or 0)
        budget = c1121 / 2.0                       # règle -50 % (Estimé)
        reste = budget - c2124                     # peut être négatif (commune ayant « dépassé »)
        # audit-zan — le budget en POURCENTAGE (plus parlant que les ha bruts) : part du budget déjà
        # consommée sur 2021-24, et part restante. HÉRITE du même caveat que le reste (ESTIMÉ, -50 %) ;
        # « % restant » se lit encore plus vite comme un droit ferme → le caveat le suit à l'écran.
        pct_consomme = round(100 * c2124 / budget) if budget > 0 else None
        # SOURCES-3b lot 6 (1) — LA TRAJECTOIRE ZAN (rythme annualisé) dérivée du CONSOENAF, à côté
        # du bloc OCS GE : le rythme de référence (2011-2021, 10 ans), le rythme récent (2021-2024,
        # 3 ans) et le rythme-cible (budget -50 % lissé sur 2021-2031, 10 ans). Le verdict compare le
        # rythme RÉCENT à la CIBLE — « au rythme actuel, la commune tient (ou dépasse) l'enveloppe
        # 2031 ». Estimé (même caveat -50 % que le budget), jamais un droit ferme.
        rythme_ref = c1121 / 10.0
        rythme_recent = c2124 / 3.0
        rythme_cible = budget / 10.0                # budget -50 % lissé sur 10 ans (2021-2031)
        traj = None
        if rythme_cible > 0:
            traj = "sous la cible" if rythme_recent <= rythme_cible else "au-dessus de la cible"
        out.append({
            "commune": r["commune"],
            "consommation_observee": {
                "conso_2024_2025_m2": r["conso_2024_2025_m2"], "hab_2024_2025_m2": r["hab_2024_2025_m2"],
                "conso_2021_2025_m2": r["conso_2021_2025_m2"], "hab_2021_2025_m2": r["hab_2021_2025_m2"],
                "source_url": r["source_url"],
            },
            "conso_2011_2021_ha": round(c1121 / 10000, 1),          # Sourcé
            # COHERENCE-FIX-1 (lot D) — habitat NULL (non ventilé dans la source) → None (« — »),
            # jamais « 0 % » : un zéro affirmerait « aucune conso pour l'habitat », ce qui est faux.
            "part_habitat_pct": (round(100 * float(r["h1121"]) / c1121)
                                 if (c1121 and r["h1121"] is not None) else None),
            "conso_2021_2024_ha": round(c2124 / 10000, 1),          # Sourcé
            "budget_2021_2031_ha": round(budget / 10000, 1),        # Estimé (-50 %)
            "reste_theorique_ha": round(reste / 10000, 1),          # Estimé (± )
            "pct_consomme": pct_consomme,                            # Estimé (% du budget estimé)
            "pct_restant": (100 - pct_consomme) if pct_consomme is not None else None,  # ± (négatif = dépassé)
            "depasse": reste < 0,
            # trajectoire annualisée (SOURCES-3b lot 6) : rythmes ha/an + verdict récent vs cible.
            "rythme_2011_2021_ha_an": round(rythme_ref / 10000, 2),    # Sourcé (rythme de référence)
            "rythme_2021_2024_ha_an": round(rythme_recent / 10000, 2), # Sourcé (rythme récent)
            "rythme_cible_ha_an": round(rythme_cible / 10000, 2),      # Estimé (-50 %)
            "trajectoire": traj,                                        # « sous »/« au-dessus » de la cible
            "millesime": r["millesime"], "source": r["source_nom"],
        })
    # REPARATIONS-1 lot 5 — la pression ZAN a sa SOURCE OFFICIELLE : le diff OCS GE IGN
    # 2017→2022 (flags artif du portail de l'artificialisation), par commune, à côté du
    # dérivé Cerema — jamais fusionnés (deux sources, deux lignes).
    try:
        from ..registre.moteurs.commune import zan_ocsge_commune
        ocsge = zan_ocsge_commune(db, commune)
        for o in out:
            o["ocsge"] = ocsge.get(o["commune"])
    except Exception:  # noqa: BLE001 — l'OCS GE absent ne casse jamais l'indicateur ENAF
        pass
    return out


@router.get("/zan/parcelle/{idu}")
def zan_parcelle(idu: str, db: Session = Depends(get_db)) -> dict:
    """Signal ZAN PAR PARCELLE — robuste, indépendant des quotas mouvants, entièrement SOURCÉ
    (OCS-GE + Cartofriches + zonage + SRU). Déterministe, pas d'IA. `aligne` = va dans le sens du
    ZAN (densification/friche/zone U) ; `contrainte` = consomme de l'ENAF en extension (AU)."""
    p = db.execute(text("SELECT id, commune FROM parcels WHERE idu = :i"), {"i": idu}).mappings().first()
    if not p:
        raise HTTPException(404, _detail_parcelle_inconnue())
    ocs = db.execute(text(
        "SELECT sl.subtype, sum(ST_Area(ST_Intersection(sl.geom_2975, pp.geom_2975))) AS cov "
        "FROM spatial_layers sl JOIN parcels pp ON pp.id = :pid "
        "WHERE sl.kind = 'ocs_ge' AND ST_Intersects(sl.geom_2975, pp.geom_2975) "
        "GROUP BY sl.subtype ORDER BY cov DESC LIMIT 1"), {"pid": p["id"]}).scalar()
    friche = db.execute(text(
        "SELECT EXISTS (SELECT 1 FROM spatial_layers sl JOIN parcels pp ON pp.id = :pid "
        "WHERE sl.kind = 'friche' AND ST_Intersects(sl.geom_2975, pp.geom_2975))"),
        {"pid": p["id"]}).scalar()
    zone_fam = db.execute(text("SELECT zone_fam FROM parcel_zone_plu WHERE idu = :i"),
                          {"i": idu}).scalar()
    sru = db.execute(text("SELECT statut FROM commune_contexte_sru WHERE commune = :c"),
                     {"c": p["commune"]}).scalar()
    # audit-zan #2 — OCS-GE natif (974) n'est PAS exposé en WFS : la couche `ocs_ge` est un PROXY
    # BD CARTO V5 (occupation du sol IGN), lu par le scoring. Un signal ZAN bâti dessus DOIT le dire —
    # même honnêteté que la ligne cascade de la fiche (« occupation du sol BD CARTO V5 »).
    _OCS_SRC = "occupation du sol BD CARTO V5, proxy OCS-GE"
    raisons: list[str] = []
    if ocs == "artificialise":
        raisons.append(f"Sol déjà artificialisé ({_OCS_SRC}) — densification, le sens du ZAN")
    if friche:
        raisons.append("Friche recensée (Cartofriches) — mobilisation bonifiée par la loi TRACE")
    if zone_fam == "U":
        raisons.append("Zone U (renouvellement urbain, zonage PLU)")
    aligne = ocs == "artificialise" or bool(friche) or zone_fam == "U"
    contrainte = ocs in ("naturel", "agricole") and zone_fam == "AU"
    if contrainte:
        raisons.append(f"Sol {ocs} ({_OCS_SRC}) en zone AU — extension qui consomme de l'ENAF")
    signal = "aligne" if aligne else "contrainte" if contrainte else "neutre"
    exemption_sru = None
    if sru == "carencee":
        exemption_sru = ("Commune carencée SRU — le logement social est exempté du décompte ZAN "
                         "jusqu'en 2036 (loi TRACE) : atout majeur pour un projet social.")
    ind = _zan_indicateur(db, p["commune"])
    return {"idu": idu, "commune": p["commune"], "signal": signal,
            "ocs_ge": ocs, "friche": bool(friche), "zone_fam": zone_fam,
            "raisons": raisons, "exemption_sru": exemption_sru,
            "indicateur": ind[0] if ind else None, "caveat": _ZAN_CAVEAT}


@router.get("/zan")
def zan(db: Session = Depends(get_db)) -> dict:
    communes = db.execute(text("""
        SELECT sl.commune, count(*) FILTER (WHERE sl.subtype = 'artificialise') AS ilots_artif,
               round(sum(ST_Area(sl.geom_2975)) FILTER (WHERE sl.subtype = 'artificialise') / 10000) AS ha_artif,
               round(sum(ST_Area(sl.geom_2975)) / 10000) AS ha_couverts
        FROM spatial_layers sl WHERE sl.kind = 'ocs_ge' AND sl.commune IS NOT NULL
        GROUP BY sl.commune ORDER BY ha_artif DESC NULLS LAST"""), ).mappings().all()
    # parcelles « ZAN-compatibles » : artificialisées NON bâties, promues (bonus ocs_ge > 0 au run)
    rows = db.execute(text("""
        SELECT p.idu, round(p.surface_m2) AS surface_m2, s2.tier AS statut, d.opportunity_score,
               s2.tier AS tier_v2, s2.rang AS rang_v2,
               (d.status IN ('exclue', 'faux_positif_probable')) AS etage0,
               ST_AsGeoJSON(ST_Transform(p.geom_2975, 4326)) AS g
        FROM dryrun_cascade_results cr
        JOIN parcels p ON p.id = cr.parcel_id
        JOIN dryrun_parcel_evaluations d ON d.parcel_id = p.id AND d.run_label = :run
        LEFT JOIN parcel_p_score_v2 s2 ON s2.parcelle_id = p.idu AND s2.run_id = :v2run
        WHERE cr.run_label = :run AND cr.layer_name = 'ocs_ge' AND cr.weight_applied > 0
          AND s2.tier IN ('brulante', 'chaude', 'reserve_fonciere', 'a_creuser', 'priorite', 'a_suivre', 'sans_signal')
        ORDER BY d.opportunity_score DESC LIMIT 400"""), {"run": runs.cascade(), "v2run": _v2run(db)}).mappings().all()
    return {
        "bandeau": ("Signal parcelle robuste (OCS-GE + friches + zonage) + consommation ENAF OBSERVÉE "
                    "par commune. Le budget/reste ZAN est une ESTIMATION (règle -50 %) — pas un droit "
                    "à construire ferme. Construire sur de l'artificialisé = zéro dette ZAN."),
        "caveat": _ZAN_CAVEAT, "source_conso": _ENAF_SOURCE,
        "indicateurs": _zan_indicateur(db),   # consommé Sourcé + budget/reste Estimé, par commune
        "communes": [dict(r) for r in communes],
        "zan_compatibles": [{**{k: r[k] for k in ("idu", "surface_m2", "statut", "opportunity_score")},
                             "tier_v2": r["tier_v2"], "rang_v2": r["rang_v2"], "etage0": bool(r["etage0"]),
                             "geom": json.loads(r["g"])} for r in rows],
    }


# ───────────────────────── M18 — BAROMÈTRE FONCIER ─────────────────────────

#: Critère P1-03 (M6 Phase 2a) : une mutation n'entre dans le Baromètre — médianes ET
#: volumes affichés — que si elle est une VENTE au sens strict. Voir `_barometre_data`.
#: P2-48 — ÉCART ASSUMÉ avec le bilan (`faisabilite.bilan._trim_aberrants`) : là, le €/m² est
#: planché à 1000 (échantillon de comparables robuste). Ici, plancher €/m² lâche à 100 (garde-fou
#: anti-ratio-aberrant) + filtre absolu `valeur_fonciere > 1000` : on OBSERVE tout le marché, on
#: n'en sélectionne pas un sous-échantillon fiable. Les deux planchers sont voulus, pas à aligner.
_BAROMETRE_RETENUE = """nature_mutation = 'Vente'
                 AND valeur_fonciere > 1000
                 AND valeur_fonciere / NULLIF(surface_reelle_bati, 0) BETWEEN 100 AND 12000"""


def prix_ancien_communes(db: Session, min_ventes: int = 100) -> dict[str, dict]:
    """SOURCE UNIQUE du « €/m² ancien » PAR COMMUNE (médiane DVF des ventes strictes `_BAROMETRE_RETENUE`,
    ≥ `min_ventes`). LUE par le tableau Communes (comparateur) ET le Rapport PDF (baromètre) → un seul
    chiffre par commune dans tout le produit, plus une formule recopiée. À NE PAS confondre avec le
    `sector_price` parcellaire de la fiche (marche_service, EXPORTS-1) : celui-là est un AUTRE métrique —
    des comparables au RAYON d'une parcelle (valorisation), pas un baromètre commune-entière.
    None (< min_ventes) → « — » à l'écran, jamais un zéro inventé."""
    rows = db.execute(text(f"""
        SELECT commune, count(*) AS n,
               round(percentile_cont(0.5) WITHIN GROUP (
                 ORDER BY valeur_fonciere / NULLIF(surface_reelle_bati, 0)))::int AS median
        FROM dvf_mutations WHERE {_BAROMETRE_RETENUE}
        GROUP BY commune HAVING count(*) >= :mv"""), {"mv": min_ventes}).mappings().all()
    return {r["commune"]: {"median": r["median"], "n": int(r["n"])} for r in rows}


def _marque_partiel(serie: list[dict], vol_key: str = "mutations") -> None:
    """§1a VÉRACITÉ — un trimestre partiel (délai de publication DVF) ne doit PAS s'afficher comme
    une barre courte muette (baisse artificielle en fin de série). Règle : le trimestre le PLUS
    RÉCENT (serie[0], la liste est DESC) est marqué `partiel` si son volume < 60 % de la MÉDIANE des
    4 trimestres précédents. Le front le grise et dit « données partielles (délai DVF) »."""
    if len(serie) < 2:
        return
    for r in serie:
        r["partiel"] = False
    precedents = sorted(int(x[vol_key] or 0) for x in serie[1:5])
    if precedents:
        n = len(precedents)
        med = precedents[n // 2] if n % 2 else (precedents[n // 2 - 1] + precedents[n // 2]) / 2
        if med > 0 and int(serie[0][vol_key] or 0) < 0.6 * med:
            serie[0]["partiel"] = True


def _trimestre_fin(lbl: str):
    """Dernier jour du trimestre d'un label « YYYY"T"Q » (ex. 2026T3 → 2026-09-30). None si illisible."""
    import datetime as _dt
    try:
        y, q = lbl.split("T")
        y, q = int(y), int(q)
        em = q * 3
        nxt = _dt.date(y + (1 if em == 12 else 0), 1 if em == 12 else em + 1, 1)
        return nxt - _dt.timedelta(days=1)
    except Exception:  # noqa: BLE001
        return None


def _marque_partiel_couverture(serie: list[dict], maj_date) -> None:
    """OUTIL-COMMUNES-FIX-1 (à corriger 5) — un trimestre est PARTIEL par COUVERTURE quand la source ne
    couvre pas tout le trimestre (Sitadel s'arrête en août → 2026T3 incomplet), même si le VOLUME ne
    chute pas sous le seuil du heuristique `_marque_partiel`. Le relecteur l'a mesuré : le drapeau
    permis était faux pour l'île et Saint-Denis (volume stable) alors que le T3 ne porte que 2 mois. On
    marque le trimestre de tête (liste DESC) partiel si sa fin est postérieure à la dernière donnée. SÉRIE
    PAR SÉRIE : chaque source porte SA borne (Sitadel ≠ DVF)."""
    if not serie or maj_date is None:
        return
    fin = _trimestre_fin(serie[0].get("trimestre") or "")
    md = getattr(maj_date, "date", lambda: maj_date)() if hasattr(maj_date, "date") else maj_date
    if fin is not None and md is not None and md < fin:
        serie[0]["partiel"] = True


def _tendance_pct(serie: list[dict], med_key: str) -> int | None:
    """Tendance en % : dernier trimestre COMPLET vs le MÊME trimestre un an avant (glissement annuel,
    neutralise la saisonnalité). None si l'un manque. On saute un dernier trimestre partiel."""
    pts = [r for r in serie if not r.get("partiel")]   # DESC ; on ignore le partiel en tête
    if len(pts) < 5:
        return None
    dernier, an_avant = pts[0], pts[4]                 # 4 trimestres = 1 an
    a, b = dernier.get(med_key), an_avant.get(med_key)
    return round(100 * (a - b) / b) if (a and b) else None


def _barometre_data(db: Session, insee: str | None = None) -> dict:
    """Baromètre foncier M18 — séries DVF et Sitadel (JSON + PDF marketing).

    RETOURS-11F M13 (O15) — `insee` optionnel : île entière (défaut) OU une commune. Les tables
    DVF/Sitadel portent le NOM de commune (dvf_mutations, sitadel_permits) ou l'INSEE
    (dvf_mutations_parcelle) → on résout le nom une fois et on filtre les trois séries de façon
    cohérente ; le neuf de la commune vient du moteur unique M1 (`neuf_vefa_commune`).

    Critère outliers (P1-03, audit M6 §1.1b BLOC B) — appliqué aux MÉDIANES ET AUX
    VOLUMES (`_BAROMETRE_RETENUE`) ; avant P1-03 les volumes n'avaient AUCUN filtre :

    - ``nature_mutation = 'Vente'`` : écarte la VEFA (du neuf — comparable à part, pas
      la même série de prix que l'ancien : médiane VEFA ~4 700-5 300 €/m² contre ~2 800
      servis), les adjudications, échanges, expropriations et « vente terrain à bâtir »
      (hors-objet d'une médiane €/m² bâti) ;
    - ``valeur_fonciere > 1000`` € : prix symboliques — donations déguisées, apports,
      régularisations (211 mutations ≤ 1 € au grain source, 31 ≤ 1 000 € dans la table).
      Seuil 1 000 € retenu car (a) déjà la convention du module marché (`dvf_marche.py`,
      « ventes à 1 € symbolique écartées ») et (b) creux net de la distribution : 18
      mutations ≤ 100 €, 13 entre 100 et 1 000 €, puis reprise (77 entre 1 et 5 k€) —
      aucun bien bâti réel ne se vend sous 1 000 € ;
    - ``€/m² ∈ [100, 12 000]`` : garde-fou historique contre les ratios aberrants
      (surfaces mal agrégées résiduelles). La cause principale — lignes d'un même local
      répétées par nature de culture et SOMMÉES (1 440 surfaces ×2,6) — est corrigée à
      la racine dans `_geo_dvf_aggregate` (layers_ingest.py) + re-fabrication SQL
      `reports/m6-audit/sql/p1_03_dvf_surfaces_fix.sql` (rollback fourni).

    Transparence : chaque trimestre porte `ecartees` (mutations hors critère) et le
    payload global `ecartees` ventile la fenêtre entière — « médiane sur N ventes,
    M écartées (VEFA, prix symboliques…) ».
    """
    # RETOURS-11F M13 — résolution du nom de commune (tables DVF/Sitadel portent le nom) une seule fois.
    nom = None
    if insee:
        nom = db.execute(text("SELECT commune FROM parcels WHERE left(idu, 5) = :i LIMIT 1"),
                         {"i": insee}).scalar()
        # COMMUNE-124 (garde-fou RETOUCHES-1 lot B) — un `insee` fourni qui ne résout AUCUNE commune
        # (code POSTAL passé à la place de l'INSEE cadastral, ou code hors des 24 communes) rendrait le
        # filtre `commune = :nom` INERTE → les séries ancien/permis/écartées deviendraient ÎLE ENTIÈRE,
        # servies en silence (CP 97440 → 2 738 €/m² île au lieu de 1 600 pour Saint-André réel). On
        # refuse explicitement plutôt que de mentir : le front affiche « commune inconnue ».
        if nom is None:
            raise HTTPException(
                400, f"Commune inconnue : « {insee} » n'est pas l'INSEE cadastral d'une des 24 communes "
                     "de La Réunion (un code postal n'est pas un code INSEE).")
    par = {"nom": nom, "insee": insee}
    # RECETTE-1 (H3, Vic) — AXE DE TRIMESTRES COMMUN aux trois séries. Cause des faux trous : chaque série
    # prenait SES 8 trimestres les plus récents indépendamment (LIMIT 8), et DVF embarquait un trimestre
    # 2026 quasi vide (ex. 2026T3 = 1 ligne, 0 retenue) qui (a) mangeait un créneau et chassait 2024T1 de
    # l'ancien (pourtant 957 ventes), (b) gonflait q_max → la fenêtre permis sautait à 2026 et vidait les
    # permis 2024T1-T3 (pourtant servis par Sitadel). CORRECTIF : `axis_min` = le 8ᵉ trimestre le plus
    # récent AYANT une vraie donnée ancien (HAVING retenue > 0) ; les trois séries partent de cet axe et
    # chacune va jusqu'à SON horizon réel (ancien/terrain : DVF publié ~T-2 ; permis : Sitadel en avance).
    # Un trimestre vide dans une série = VRAI trou (DVF non publié) — dit par la ligne, jamais inventé.
    axis_min = db.execute(text(f"""
        WITH q AS (
          SELECT date_trunc('quarter', date_mutation) AS qt
          FROM dvf_mutations
          WHERE date_mutation IS NOT NULL
            AND date_trunc('quarter', date_mutation) < date_trunc('quarter', CURRENT_DATE)
            AND (CAST(:nom AS text) IS NULL OR commune = :nom)
          GROUP BY 1 HAVING count(*) FILTER (WHERE {_BAROMETRE_RETENUE}) > 0
          ORDER BY 1 DESC LIMIT 8)
        SELECT min(qt) FROM q"""), par).scalar()
    if axis_min is None:   # commune sans aucune vente ancien retenue : repli sur 3 ans (séries honnêtes/vides)
        axis_min = db.execute(text(
            "SELECT date_trunc('quarter', CURRENT_DATE - INTERVAL '3 years')")).scalar()
    par["axis_min"] = axis_min
    dvf = db.execute(text(f"""
        SELECT to_char(date_trunc('quarter', date_mutation), 'YYYY"T"Q') AS trimestre,
               count(*) FILTER (WHERE {_BAROMETRE_RETENUE}) AS mutations,
               (count(*) - count(*) FILTER (WHERE {_BAROMETRE_RETENUE}))::int AS ecartees,
               round(percentile_cont(0.5) WITHIN GROUP (
                 ORDER BY valeur_fonciere / NULLIF(surface_reelle_bati, 0))
                 FILTER (WHERE {_BAROMETRE_RETENUE}))::int AS median_eur_m2_bati
        FROM dvf_mutations WHERE date_mutation IS NOT NULL
          AND date_trunc('quarter', date_mutation) < date_trunc('quarter', CURRENT_DATE)
          AND date_trunc('quarter', date_mutation) >= :axis_min
          AND (CAST(:nom AS text) IS NULL OR commune = :nom)
        -- RECETTE-1 (H3) — HAVING retenue > 0 : un trimestre sans VRAIE vente ancien (ex. 2026T3 =
        -- 1 ligne, 0 retenue) ne crée plus de ligne fantôme ni ne chasse un trimestre réel de la fenêtre.
        GROUP BY 1 HAVING count(*) FILTER (WHERE {_BAROMETRE_RETENUE}) > 0
        ORDER BY 1 DESC LIMIT 16"""), par).mappings().all()
    # RECETTE-1 (H3, Vic) — remplace RETOURS-15 B3. La série permis part du MÊME `axis_min` que l'ancien
    # (axe commun) et va jusqu'à SON horizon réel (Sitadel en avance sur DVF). Elle REMPLIT donc 2024T1-T3
    # (Sitadel les a) ET montre les trimestres 2026 récents ; les cellules ancien/terrain vides sur 2026
    # sont un VRAI trou (DVF non publié), dit par la ligne — jamais un permis caché derrière un axe DVF.
    permis = db.execute(text("""
        SELECT to_char(date_trunc('quarter', date), 'YYYY"T"Q') AS trimestre, count(*) AS permis
        FROM sitadel_permits
        WHERE date_trunc('quarter', date) < date_trunc('quarter', CURRENT_DATE)
          AND date_trunc('quarter', date) >= :axis_min
          AND (CAST(:nom AS text) IS NULL OR commune = :nom)
        GROUP BY 1 ORDER BY 1 DESC LIMIT 16"""), par).mappings().all()
    # §2 — SÉRIE TERRAIN NU par trimestre (dvf_mutations_parcelle, ventes terrain, €/m² dédupliqué
    # par mutation comme ligne2_terrain_zone : val / terrain TOTAL de la mutation, jamais val÷un-bout).
    # Échantillon robuste (~600-770 ventes/trim) — contrairement à la VEFA (neuf), trop rare pour une série.
    #
    # OUTIL-COMMUNES-FIX-1 puis FIX-3 B-1/B-2 — QUALIFICATION UNIQUE (`ACTE_TERRAIN_NU_CTE`, bâti=0 sur
    # l'acte entier TOUTES communes) ; `scope` restreint à la commune (code_commune) et à la fenêtre
    # trimestrielle, puis JOINT la qualification unique. Plus de qualification inline par code_commune qui
    # ratait le bâti d'une autre commune de l'acte (B-2).
    from ..marche_dvf_commune import ACTE_TERRAIN_NU_CTE
    # FIX-4 LOT 4 — `scope` MATÉRIALISÉ. Pour une commune (insee non nul), le planner estimait `scope` à
    # 1 ligne et choisissait une boucle imbriquée qui RE-SCANNAIT `dvf_mutations_parcelle` pour chaque
    # acte de `acte_nu` (27 321 passes, 54 M buffers) → Cilaos ~200 s → HTTP 500 sous le statement_timeout
    # de l'API. `MATERIALIZED` force l'évaluation unique de `scope` (≈179 lignes) puis une jointure propre :
    # 200 s → 0,2 s, identique pour les 24 communes. L'île (insee NULL) passait déjà en hash join (0,5 s).
    terrain = db.execute(text(f"""
        WITH {ACTE_TERRAIN_NU_CTE},
        scope AS MATERIALIZED (SELECT DISTINCT m.id_mutation FROM dvf_mutations_parcelle m
                  WHERE m.nature_mutation IN ('Vente','Vente terrain à bâtir') AND m.date_mutation IS NOT NULL
                    AND date_trunc('quarter', m.date_mutation) < date_trunc('quarter', CURRENT_DATE)
                    AND date_trunc('quarter', m.date_mutation) >= :axis_min
                    AND (CAST(:insee AS text) IS NULL OR m.code_commune = :insee))
        SELECT to_char(date_trunc('quarter', a.d1), 'YYYY"T"Q') AS trimestre, count(*) AS mutations,
               round(percentile_cont(0.5) WITHIN GROUP (ORDER BY a.val / NULLIF(a.terr_tot, 0)))::int AS median_eur_m2_terrain
        FROM acte_nu a JOIN scope USING (id_mutation)
        WHERE a.terr_tot > 0 AND a.val > 1000 AND a.val / NULLIF(a.terr_tot, 0) BETWEEN 5 AND 5000
        GROUP BY 1 ORDER BY 1 DESC LIMIT 16"""), par).mappings().all()
    # §2 — NEUF : PAS de série (VEFA DVF trop rare : 0-4 ventes/trim récents → une courbe sur 2 points
    # mentirait). On sert la RÉFÉRENCE actuelle. Île : dvf_prix_sortie_neuf. Commune : le moteur UNIQUE
    # M1 (`neuf_vefa_commune`, même chiffre que la fiche/la table Communes/la carte).
    from ..marche_service import neuf_vefa_seuil
    _seuil_neuf = neuf_vefa_seuil()
    if insee:
        from ..ingestion.dvf_marche import neuf_vefa_commune
        _nv = neuf_vefa_commune(db, insee)
        _n_neuf = _nv.get("n") or 0
        # OUTILS-FIX-5 L5 — MÊME seuil que le comparateur (comparateur.py:55) et la fiche/la carte
        # (`neuf_vefa_seuil`) : sous le seuil, aucun prix neuf servi (l'Évolution montrait ~1 304 €/m²
        # sur 6 ventes quand le tableau Communes et la fiche disaient « — »). Un seul comportement.
        _suffisant = _nv.get("mediane_prix_m2_bati") is not None and _n_neuf >= _seuil_neuf
        neuf_ref = {"prix_m2_neuf": (_nv["mediane_prix_m2_bati"] if _suffisant else None),
                    "n": _n_neuf, "suffisant": _suffisant, "seuil": _seuil_neuf}
    else:
        _row = db.execute(text(
            "SELECT prix_m2_neuf, n FROM dvf_prix_sortie_neuf WHERE niveau = 'ile' LIMIT 1")).mappings().first()
        # Île entière : agrégat précalculé robuste (bien au-dessus du seuil) — servi tel quel.
        neuf_ref = ({"prix_m2_neuf": _row["prix_m2_neuf"], "n": _row["n"],
                     "suffisant": True, "seuil": _seuil_neuf} if _row else None)
    # M137-Z — le plafond du classement prix sort du DUR (config/moteurs.yaml). §1b — le « prix par
    # commune » du PDF lit la SOURCE UNIQUE `prix_ancien_communes` (la même que le tableau Communes) :
    # un seul chiffre par commune dans tout le produit, plus une 2ᵉ requête qui pourrait dériver.
    cap = _moteurs_cap("barometre_top_communes", 8)
    pa = prix_ancien_communes(db)                       # {commune: {median, n}} — ≥ 100 ventes
    top_ordonne = sorted(pa.items(), key=lambda kv: (kv[1]["median"] is not None, kv[1]["median"]), reverse=True)
    top_communes = [{"commune": c, "mutations": v["n"], "median_eur_m2": v["median"]} for c, v in top_ordonne[:cap]]
    n_communes = len(pa)
    ecartees = db.execute(text(f"""
        SELECT (count(*) - count(*) FILTER (WHERE {_BAROMETRE_RETENUE}))::int AS total,
               count(*) FILTER (WHERE nature_mutation = 'Vente en l''état futur d''achèvement')::int AS vefa,
               count(*) FILTER (WHERE nature_mutation NOT IN
                 ('Vente', 'Vente en l''état futur d''achèvement'))::int AS autres_natures,
               count(*) FILTER (WHERE nature_mutation = 'Vente'
                 AND (valeur_fonciere IS NULL OR valeur_fonciere <= 1000))::int AS prix_symboliques,
               count(*) FILTER (WHERE nature_mutation = 'Vente' AND valeur_fonciere > 1000
                 AND (surface_reelle_bati IS NULL OR surface_reelle_bati <= 0
                      OR valeur_fonciere / NULLIF(surface_reelle_bati, 0)
                         NOT BETWEEN 100 AND 12000))::int AS ratio_hors_bande
        FROM dvf_mutations WHERE (CAST(:nom AS text) IS NULL OR commune = :nom)"""),
        par).mappings().one()
    # listes MUTABLES (RowMapping = lecture seule) pour poser `partiel` + calculer la tendance YoY.
    dvf_l = [dict(r) for r in dvf]
    terrain_l = [dict(r) for r in terrain]
    permis_l = [dict(r) for r in permis]
    # OUTIL-COMMUNES-FIX-2 #5 — « PARTIEL » = TRIMESTRE INCOMPLET (couverture), PAS « faible volume ».
    # CHAQUE série porte SA PROPRE marque, lue de la borne de SA source (Sitadel ≠ DVF ventes ≠ DVF
    # parcelles) : un trimestre est partiel si sa fin dépasse la dernière donnée de la source. On retire
    # le heuristique de volume (`_marque_partiel`) qui grisait de bons trimestres à faible volume et dont
    # le drapeau « ancien » était lu pour toute la ligne au front.
    _maj_sit = db.execute(text("SELECT max(date::date) FROM sitadel_permits")).scalar()
    _maj_dvf = db.execute(text("SELECT max(date_mutation) FROM dvf_mutations")).scalar()
    _maj_dvfp = db.execute(text("SELECT max(date_mutation) FROM dvf_mutations_parcelle")).scalar()
    _marque_partiel_couverture(dvf_l, _maj_dvf)
    _marque_partiel_couverture(terrain_l, _maj_dvfp)
    _marque_partiel_couverture(permis_l, _maj_sit)
    return {"perimetre": (f"{nom} (DVF communal, Sitadel)" if nom
                          else "Toute l'île (24 communes DVF, flux Sitadel régional)"),
            "commune": nom, "insee": insee,   # RETOURS-11F M13 — écho du filtre pour le sélecteur front
            "criteres": ("Ventes strictes uniquement (P1-03) : nature 'Vente', prix > 1 000 €, "
                         "€/m² bâti dans [100, 12 000] — médianes ET volumes. Écartées : VEFA (neuf), "
                         "adjudications/échanges/expropriations, prix symboliques, ratios aberrants."),
            # §2 — TROIS séries (ancien bâti, terrain nu) + neuf en RÉFÉRENCE (VEFA trop rare pour une série).
            "dvf_trimestres": dvf_l, "terrain_trimestres": terrain_l, "permis_trimestres": permis_l,
            "tendance_ancien_pct": _tendance_pct(dvf_l, "median_eur_m2_bati"),
            "tendance_terrain_pct": _tendance_pct(terrain_l, "median_eur_m2_terrain"),
            "tendance_permis_pct": _tendance_pct(permis_l, "permis"),
            "neuf_reference": (dict(neuf_ref) if neuf_ref else None),   # prix (None sous le seuil), n, suffisant, seuil
            "top_communes_prix": [{k: r[k] for k in ("commune", "mutations", "median_eur_m2")} for r in top_communes],
            # M137-Z — le plafond DIT, jamais muet : « les N premières sur M » (les M ont la donnée).
            "top_communes_cap": cap, "top_communes_total": n_communes,
            "top_communes_tronquee": n_communes > len(top_communes),
            "ecartees": dict(ecartees)}


@router.get("/barometre")
def barometre(insee: str | None = Query(None, min_length=5, max_length=5),
              db: Session = Depends(get_db)) -> dict:
    """RETOURS-11F M13 (O15) — `insee` optionnel : île entière (défaut) ou une commune (sélecteur)."""
    return _barometre_data(db, insee=insee)


@router.get("/marche/{commune}")
def marche_commune(commune: str, db: Session = Depends(get_db)) -> dict:
    """M-U — bloc « Marché » par commune (9 lignes Sourcées, chacune avec sa date amont). Point de
    calcul unique lu par l'outil, la fiche et market_signal. Auth standard + rail rate-limité /moteurs."""
    from ..faisabilite.marche_commune import build_marche_commune
    return build_marche_commune(db, commune)


# M141 Partie 1 — l'export PDF du baromètre est RETIRÉ (décision Vic : le baromètre n'a pas
# vocation à sortir en PDF). La route `GET /barometre.pdf` et son générateur fpdf (self-contained :
# imports fpdf/pdf_premium locaux, helpers internes) sont supprimés en entier — aucun code mort.
# L'onglet « Évolution » du hub Communes reste inchangé à l'écran (données via `GET /barometre`).
