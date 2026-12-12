"""M73 §1 — accès UNIQUE aux lignes de cascade SERVIES (dryrun) pour les générateurs de documents.

Doctrine (arbitrage Vic) : « le dryrun servi fait foi ». Les 4 documents — premium, dossier,
banquier, fiche écran — lisent la MÊME cascade servie (`dryrun_cascade_results`, run
épinglé), dédupliquée (M46) et arbitrée/libellée (`risques_arbitrage`). Aucun générateur ne lit
plus `cascade_results` (rail legacy, mort) ni `spatial_layers` pour un aléa/PPR/zonage : ce serait
un second point de calcul, cause racine des contradictions du RAPPORT_M73.

`served_cascade_lines` renvoie les lignes brutes (colonnes DB) arbitrées ; chaque générateur les
met en forme. `served_group` regroupe par onglet (regles/risques/marche/proprio) pour les rapports.
"""
from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.orm import Session

from .. import runs
from .risques_arbitrage import arbitrer_risques

# CONNEXIONS-2 Lot 1 (KO-1) : le run servi par défaut est le POINT DE VÉRITÉ UNIQUE versionné
# (config/served_run.txt via Q_A_RUN_LABEL, aujourd'hui q_v11_m137). L'ancien `_DEFAULT_RUN =
# "q_v8_calibre"` (3 runs en arrière) servait des cascades périmées aux exports experts — supprimé.
# score_v_constants n'importe que la stdlib : aucun cycle.


def _pmp(db, alias: str) -> str:
    """CORRECTION-1 — fragment « `alias` est PROPRIÉTAIRE » (famille P/X/U/N/B/V), point unique
    `proprietaire_servi` : un gérant/syndic/emphytéote n'est jamais présenté comme propriétaire."""
    from ..proprietaire_servi import sql_pm_proprietaire
    return sql_pm_proprietaire(db, alias)


def served_cascade_lines(db: Session, idu: str, run: str | None = None) -> list[dict]:
    """Lignes de cascade servies pour la parcelle : dédupliquées + arbitrées + libellées.

    Colonnes : layer_name, result, severity, weight_applied, detail, source, source_table,
    source_id, evenement. Liste vide si la parcelle n'est pas dans le run servi.

    COHÉRENCE-RUN-1 (C1) : le run par défaut est le run de CASCADE servi (`runs.cascade()`), pas le
    scoring — identiques sauf pour un run qui réutilise l'étage 0 d'un autre (q_v14 → q_v13_sources1).
    Sans ça, la fiche et les 4 documents servaient une cascade VIDE sous un tel run (constat lot A).
    """
    run = run or runs.cascade()
    rows = db.execute(text(
        """SELECT cr.layer_name, cr.result, cr.severity, cr.weight_applied, cr.detail,
                  ds.name AS source, cr.source_table, cr.source_id, cr.evenement
           FROM dryrun_cascade_results cr
           LEFT JOIN data_sources ds ON ds.id = cr.data_source_id
           JOIN parcels p ON p.id = cr.parcel_id
           WHERE cr.run_label = :run AND p.idu = :idu
           ORDER BY abs(COALESCE(cr.weight_applied, 0)) DESC, cr.layer_name"""),
        {"run": run, "idu": idu}).mappings().all()
    seen: set = set()
    out: list[dict] = []
    for r in rows:
        k = (r["layer_name"], r["result"], r["detail"])
        if k in seen:
            continue
        seen.add(k)
        out.append(dict(r))
    out = arbitrer_risques(out)
    # Actualiser les faits avant la garde réglementaire finale ; le run archivé reste intact.
    out = _gardes_lot5(db, idu, out)
    # ZONE-1 pt2 — garde DE LECTURE : la ligne `residuel_socle` stockée au run a pu être
    # calculée sous l'ancienne zone du centroïde ; si la zone DOMINANTE (celle de l'écran)
    # est A/N, la SDP servie vaut 0 par règle, cause affichée. Le dryrun n'est pas réécrit.
    if any(l["layer_name"] == "residuel_socle" for l in out):
        from ..faisabilite.zone_servie import ligne_residuel_gardee, zone_fam_ecran
        fam, zlib = zone_fam_ecran(db, idu)
        if fam in ("A", "N"):
            out = [ligne_residuel_gardee(l, fam, zlib) if l["layer_name"] == "residuel_socle"
                   else l for l in out]
    return out


def _gardes_lot5(db: Session, idu: str, lignes: list[dict]) -> list[dict]:
    """EXPORTS-1 lot 5 (5.2/5.3/5.4) — gardes de lecture des lignes servies.

    - `acces` (5.2) : la couche cascade testait l'INTERSECTION STRICTE avec l'axe BD TOPO —
      une polyligne au milieu de la chaussée ne touche quasi jamais un polygone parcellaire
      (audit A6 : « pas d'accès » sur une parcelle en façade de la Chaussée Royale). LE test
      servi est celui de la viabilisation (voie à ≤ 10 / ≤ 75 m) ; sans donnée de
      viabilisation, la ligne est OMISE (jamais servie telle quelle).
    - `icpe` (5.3, arbitrage Q9) : l'alerte ne vaut que pour une installation CLASSÉE —
      un recensement Géorisques « Non ICPE » (cessation/antériorité) n'alerte plus ; le
      tableau détaillé, lui, garde tout avec le régime.
    - `proprietaire` (5.4) : « non renseigné » stocké au run alors que le fichier PM (la
      même assiette que la carte propriétaire) porte une dénomination → ligne rebranchée."""
    out = []
    for l in lignes:
        nom = l["layer_name"]
        if nom == "residuel_socle":
            # Le résiduel publié peut changer sans réécrire la cascade archivée.
            # Écran et documents relisent le même run que le bloc Potentiel.
            from types import SimpleNamespace
            from ..cascade.layers.etage0_ext import ResiduelSocleLayer, SOCLE_TIERS
            from .export_commun import nettoyer_libelle_client
            r = db.execute(text(
                "SELECT p.id, r.sdp_residuelle_m2, r.computed_at FROM parcels p "
                "LEFT JOIN parcel_residuel r ON r.parcel_id=p.id WHERE p.idu=:i"
            ), {"i": idu}).mappings().first()
            if r is not None:
                sdp = r["sdp_residuelle_m2"]
                verdict = ResiduelSocleLayer().evaluate(
                    SimpleNamespace(id=r["id"]),
                    SimpleNamespace(residuel_sdp=lambda _: sdp), {})
                poids = next((p for seuil, p, _ in SOCLE_TIERS
                              if sdp is not None and sdp >= seuil), 0)
                l = {**l, "detail": nettoyer_libelle_client(nom, verdict.detail),
                     "result": verdict.result.value,
                     "severity": verdict.severity.value if verdict.severity else None,
                     "source_table": "parcel_residuel", "source_id": str(r["id"])}
                for cle in ("weight", "weight_applied"):
                    if cle in l:
                        l[cle] = poids
                if r["computed_at"] is not None:
                    l["date"] = r["computed_at"].date().isoformat()
        elif nom == "acces":
            v = db.execute(text(
                "SELECT voie10, voie75 FROM parcel_viabilisation "
                "WHERE idu = :i"), {"i": idu}).mappings().first() if db.execute(text(
                "SELECT to_regclass('parcel_viabilisation') IS NOT NULL")).scalar() else None
            if v is None:
                continue     # pas de faisceau viabilisation → la ligne intersection-stricte est omise
            l = dict(l)
            # FICHE-ORFEVRERIE-1 (reprise, pt 19) — libellés en clair : plus de jargon « faisceau
            # viabilisation » ni de détail de méthode interne (« test au contact strict de l'axe BD TOPO »).
            if v["voie10"]:
                l.update(result="PASS", severity="INFO", weight_applied=0.0,
                         detail="Accès voirie : une voie publique passe à moins de 10 m de la parcelle.")
            elif v["voie75"]:
                l.update(result="SOFT_FLAG", severity="INFO", weight_applied=0.0,
                         detail="Accès voirie : voie publique à moins de 75 m mais pas au droit de la "
                                "parcelle — accès à vérifier sur site.")
            else:
                l.update(result="SOFT_FLAG", severity="INFO",
                         detail="Accès voirie : aucune voie publique détectée à moins de 75 m — "
                                "enclavement possible, à vérifier.")
        elif nom == "friche":
            # L'inventaire peut évoluer après le run : ne plus afficher son ancien
            # « aucune friche ». Le score historique n'est pas réécrit.
            from .fiche_blocs3 import cartofriches
            current = cartofriches(db, idu)
            l = dict(l)
            if current["friches"]:
                sites = current["friches"]
                filiation = any(f.get("rattachement") == "filiation_confirmee" for f in sites)
                indicative = all(f.get("rattachement") in ("point_indicatif", "filiation_confirmee") for f in sites)
                l.update(result="SOFT_FLAG" if indicative else "POSITIVE", severity="INFO",
                         detail=("Filiation cadastrale confirmée ; emprise actuelle de la friche non délimitée — " if filiation else "Localisation indicative d'une friche, rattachement à confirmer — "
                                 if indicative else "Friche recensée — ") + " ; ".join(
                             f"{f['nom']} ({f['statut'] or 'statut non renseigné'})" for f in sites),
                         source="Cartofriches (Cerema)", source_table="spatial_layers")
                # Une nouvelle information ne fabrique pas un bonus dans le run archivé.
                if l.get("weight_applied") is None:
                    l["weight_applied"] = 0.0
                refs = db.execute(text(
                    "SELECT id FROM spatial_layers WHERE kind='friche' "
                    "AND attrs->>'site_id'=:s ORDER BY id DESC LIMIT 1"),
                    {"s": sites[0]["site_id"]}).scalar()
                l["source_id"] = str(refs) if refs is not None else None
            elif l.get("result") == "POSITIVE":
                l.update(result="PASS", severity="INFO", weight_applied=0.0,
                         detail="Aucune friche recensée dans l'inventaire actuel.",
                         source_id=None)
        elif nom == "amenites":
            # Les distances sont recalculées à chaque import OSM ; le texte du
            # run, lui, reste figé. Lire les mesures courantes pour l'écran ET les
            # documents, sans modifier le score historique du run servi.
            am = db.execute(text(
                "SELECT a.* FROM parcel_amenites a JOIN parcels p ON p.id=a.parcel_id "
                "WHERE p.idu=:i"), {"i": idu}).mappings().first() if db.execute(text(
                "SELECT to_regclass('parcel_amenites') IS NOT NULL")).scalar() else None
            l = dict(l)
            if am is None:
                l['detail'] = "Distances OpenStreetMap aux équipements non disponibles."
            else:
                def metres(col):
                    return f"{int(am[col])}m" if am[col] is not None else "—"
                l.update(detail=("Commerces et services à proximité : "
                                 f"école {metres('dist_ecole_m')}, commerce {metres('dist_commerce_m')}, "
                                 f"santé {metres('dist_sante_m')}, bus {metres('dist_tcsp_m')}."),
                         source_table="parcel_amenites", source_id=str(am['parcel_id']))
                if am.get('computed_at') is not None:
                    l['date'] = am['computed_at'].date().isoformat()
        elif nom == "icpe":
            # RECETTE-1 (C5, décision Vic 04/10) — la fiche et la CARTE lisent le MÊME rattachement
            # (ST_Contains, TOUS régimes, régime affiché). Deux notions : « sur la parcelle » (point
            # Géorisques dans la parcelle = parcelle d'implantation, comme la couche tuyau_icpe) et
            # « à proximité ≤ 500 m » (elle aussi tous régimes — l'exclusion « Non ICPE » Q9 est levée).
            # Le verdict/poids restent ceux du run servi (run-safe) ; seul le DÉTAIL change.
            sur = db.execute(text(
                """WITH p AS (SELECT geom_2975 FROM parcels WHERE idu = :i)
                   SELECT count(*) AS n,
                          left(string_agg(DISTINCT sl.name, ' · '), 180) AS noms,
                          string_agg(DISTINCT COALESCE(sl.subtype, 'régime inconnu'), ' · ') AS regimes
                   FROM spatial_layers sl, p
                   WHERE sl.kind = 'icpe' AND ST_Contains(p.geom_2975, sl.geom_2975)"""),
                {"i": idu}).mappings().first()
            proche = db.execute(text(
                """WITH p AS (SELECT geom_2975 FROM parcels WHERE idu = :i)
                   SELECT sl.name, sl.subtype,
                          round(ST_Distance(sl.geom_2975, p.geom_2975))::int AS dist_m
                   FROM spatial_layers sl, p
                   WHERE sl.kind = 'icpe'
                     AND ST_DWithin(sl.geom_2975, p.geom_2975, 500)
                     AND NOT ST_Contains(p.geom_2975, sl.geom_2975)
                   ORDER BY dist_m LIMIT 1"""), {"i": idu}).mappings().first()
            l = dict(l)
            if sur and sur["n"]:
                l.update(detail=f"Installation(s) recensée(s) Géorisques SUR la parcelle : "
                                f"{sur['noms']} (régime {sur['regimes']}).")
            elif proche:
                l.update(detail=f"Installation (ICPE) à proximité — {proche['name']}, "
                                f"régime {proche['subtype']}, {proche['dist_m']} m.")
            elif l["result"] not in ("PASS",):
                l.update(result="PASS", severity="INFO", weight_applied=0.0,
                         detail="Aucune installation recensée (Géorisques) à moins de 500 m.")
        elif nom == "proprietaire" and "non renseigné" in (l.get("detail") or ""):
            pm = db.execute(text(
                "SELECT denomination FROM parcelle_personne_morale pm WHERE idu = :i AND "
                + _pmp(db, "pm") + " LIMIT 1"),
                {"i": idu}).scalar() if db.execute(text(
                "SELECT to_regclass('parcelle_personne_morale') IS NOT NULL")).scalar() else None
            if pm:
                l = dict(l)
                l.update(result="PASS", severity="INFO",
                         detail=f"Propriétaire personne morale : {pm} (fichier DGFiP — même "
                                "assiette que la carte propriétaire).")
        out.append(l)
    return out


#: rattachement couche → onglet. SOURCE UNIQUE (app.py importe ces deux-là — plus de duplication).
# RETOURS-11F4 (F0 « un fait, une section ») :
#  - `acces` quitte « marche » → pseudo-onglet « reseaux » : le VERDICT d'accès vit uniquement dans
#    la section « Réseaux et accès » (qui lit `acces` via f.lines), plus dans Marché (doublon F0).
#    Aucune section ne rend `ongletLines('reseaux')` → ces lignes ne réapparaissent nulle part ailleurs.
#  - `friche` + `ocs_ge` (occupation du sol / artificialisation ZAN) quittent « marche » → « regles » :
#    rapatriées dans Urbanisme (cible F4 : occupation/ZAN/friche). Marché ne porte plus que du PRIX.
#  - `sup` (assiettes de SUP — PM1/AC1/I4/EL7…) rejoint « risques » (défaut « regles » sinon) :
#    les servitudes d'utilité publique sont rapatriées d'Urbanisme vers « Risques et protections » (F6).
_ONGLET = {
    "regles": {"zonage_plu_gpu", "prescription_plu", "foncier_public", "emprise_lineaire",
               "residuel_socle", "safer", "sar", "surface", "parc_national", "foret_publique",
               "friche", "ocs_ge"},
    "risques": {"risques", "sol_pollue", "cavite", "icpe", "mvt", "pente", "ravine",
                "trait_de_cote", "abf", "ens", "eau", "bruit_route", "cinquante_pas", "sup",
                # FICHE-COUCHES-2 lot 1 : couches manquantes rattachées à l'onglet Risques.
                "znieff", "tri_zone", "bruit_carte", "endiguement",
                # FICHE-COUCHES-2 lot 2 : bassin versant = contexte hydrographique (Risques).
                "bassin_versant",
                # FICHE-COUCHES-4 lot 2 : cimetière = servitude de voisinage (Risques).
                "cimetiere"},
    "marche": {"dvf", "sitadel", "amenites", "potentiel_foncier_region",
               # FICHE-COUCHES-2 lot 2 : zone d'activité = destination économique (Marché).
               "zone_activite",
               # FICHE-COUCHES-4 lot 2 : contexte marché du logement neuf (VEFA).
               "vefa_neuf"},
    "reseaux": {"acces"},
    "proprio": {"proprietaire", "age_dirigeant", "bodacc", "assemblage"},
}
_LAYER_ONGLET = {layer: onglet for onglet, layers in _ONGLET.items() for layer in layers}


def served_group(lines: list[dict], onglet: str) -> list[dict]:
    """Sous-ensemble des lignes servies d'un onglet, contraintes d'abord (HARD/SOFT), PASS ensuite."""
    grp = [l for l in lines if _LAYER_ONGLET.get(l["layer_name"], "regles") == onglet]
    ordre = {"HARD_EXCLUDE": 0, "SOFT_FLAG": 1, "UNKNOWN": 2, "PASS": 3, "POSITIVE": 3}
    return sorted(grp, key=lambda l: ordre.get(l["result"], 4))
