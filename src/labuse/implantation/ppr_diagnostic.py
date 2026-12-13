"""Traçabilité PPR par zone et par objet, sans assimilation couleur/autorisation.

Les surfaces sont mesurées en EPSG:2975. Une lecture documentaire n'est jamais
une étude hydraulique/géotechnique et ne lève pas les contrôles du moteur.
"""
from __future__ import annotations

from shapely import wkt
from shapely.ops import unary_union
from sqlalchemy import text

from labuse.ppr import classer

SAINT_PAUL = "https://mairie-saintpaul.re/wp-content/uploads/2021/03/Reglement_-PPRmulti_St_Paul_Vapprobation.pdf"
SAINT_ANDRE = "https://data.geopf.fr/annexes/gpu/documents/130014368_SUP_974_PM1/7a84ac44a3ceca9f3db736d50ca4e824/PM1_PPR_i_mvt_SAINT_ANDRE_20260416_act.pdf"


def lire_zones(session, assiette):
    rows = session.execute(text("""
        SELECT id, subtype, attrs,
               ST_AsText(ST_Intersection(geom_2975, ST_GeomFromText(:g,2975))) AS geom
        FROM spatial_layers WHERE kind='ppr'
          AND ST_Intersects(geom_2975, ST_GeomFromText(:g,2975))
        ORDER BY id
    """), {"g": assiette.wkt}).mappings()
    zones = []
    for r in rows:
        if not r["geom"]:
            continue
        geom = wkt.loads(r["geom"])
        if not geom.is_empty and geom.area > 0:
            zones.append({"id": r["id"], "subtype": r["subtype"], "attrs": r["attrs"] or {}, "geom": geom})
    return zones


def prescription(attrs):
    """Règles documentées, strictement rattachées à commune/plan/date/code."""
    key = (attrs.get("code_insee"), attrs.get("document"), attrs.get("approbation"))
    code = attrs.get("code_degre", "")
    if key == ("97411", "PPR", "2012-10-17") and code in ("B3", "rB3"):
        return {"etat": "prescriptions identifiées",
                "source_url": "https://www.georisques.gouv.fr/donnee-risques/PPR/Fiche-ppr/pprn/974DEAL20070002/document/ba6ce6a0-d05b-4cfc-8b6b-24d280b205d5#page=64",
                "a_obtenir": ["Qualifier l'aléa inondation ; caler les planchers au-dessus de la cote de référence lorsque requis.",
                              "Parking souterrain admissible sous conditions : étude préalable des infiltrations/inondations, protection des accès, pompage et attestation (§9.2).",
                              "Attestation de non-aggravation des risques pour la desserte."],
                "reserve_levee": False}
    if key == ("97404", "PPR", "2016-01-26") and code.lower() == "b2u":
        return {"etat": "prescriptions identifiées",
                "source_url": "https://www.georisques.gouv.fr/donnee-risques/PPR/Fiche-ppr/pprn/974DEAL20150014/document/bdc67b4c-e809-4b00-a73f-24eb893edb41#page=39",
                "a_obtenir": ["Qualifier l'aléa inondation : stationnement souterrain collectif interdit s'il est présent (§7.1).",
                              "Sans aléa inondation : étude préalable de stabilité et attestation pour le sous-sol (§7.2, p.42 PDF)."],
                "reserve_levee": False}
    if key == ("97409", "PPR", "2026-04-16") and code == "R1":
        return {"etat": "prescriptions identifiées", "source_url": SAINT_ANDRE + "#page=127",
                "a_obtenir": ["R1, § 5.2, p. 26. Confronter la couche au zonage approuvé et qualifier l’accès projeté.",
                              "Desserte collective de parcelles : étude technique préalable, non-aggravation des risques et respect des droits des tiers.",
                              "Accès nécessaire ou désenclavement : étude technique préalable, droits des tiers et absence de solution techniquement et économiquement viable en zone de moindre aléa.",
                              "Les conditions générales du § 5.2 s’appliquent dans les deux cas."],
                "reserve_levee": False}
    if key == ("97409", "PPR", "2026-04-16") and code == "B3":
        return {"etat": "source incohérente", "source_url": SAINT_ANDRE + "#page=115",
                "a_obtenir": ["Confronter la couche au zonage réglementaire approuvé : le texte p.115 annonce aucune zone B3, mais comporte un chapitre B3 p.159."],
                "reserve_levee": False}
    if key == ("97415", "PPR", "2016-10-26") and code.lower() == "b2u":
        return {"etat": "prescriptions identifiées", "source_url": SAINT_PAUL + "#page=54",
                "a_obtenir": ["Identifier l'aléa inondation et la cote de référence sur le projet.",
                              "Étude technique préalable et attestation de prise en compte pour les constructions concernées.",
                              "Démonstration de non-aggravation des risques pour la desserte collective.",
                              "Sous-sol : admissibilité à vérifier selon l'aléa inondation et la stabilité géotechnique (p.57)."],
                "reserve_levee": False}
    if key == ("97415", "PPR", "2016-10-26") and code == "R1":
        return {"etat": "prescriptions identifiées", "source_url": SAINT_PAUL + "#page=23",
                "a_obtenir": ["Maintenir le bâti hors zone rouge ; qualifier séparément les aménagements de desserte au titre du §5.2.",
                              "Étude technique de l'accès et démonstration de non-aggravation avant de conclure à son admission."],
                "reserve_levee": False}
    if key == ("97413", "PPR", "2015-11-23") and code in ("R1", "R2"):
        return {"etat": "prescriptions identifiées",
                "source_url": "https://www.georisques.gouv.fr/donnee-risques/PPR/Fiche-ppr/pprn/974DEAL20140001/document/fbcb3242-ead6-469b-872d-3f8d1fc75132#page=" + ("21" if code == "R1" else "27"),
                "a_obtenir": ["Constructions nouvelles exclues de la zone rouge ; qualifier les exceptions propres aux aménagements.",
                              "Pour la desserte collective : étude technique préalable et démonstration de non-aggravation des risques."],
                "reserve_levee": False}
    references = {
        ("97411", "PPR", "2012-10-17", "R1"): ("https://www.georisques.gouv.fr/donnee-risques/PPR/Fiche-ppr/pprn/974DEAL20070002/document/ba6ce6a0-d05b-4cfc-8b6b-24d280b205d5#page=23", "§4.1–4.3 : interdictions et exceptions de la zone R1"),
        ("97411", "PPR", "2012-10-17", "B2"): ("https://www.georisques.gouv.fr/donnee-risques/PPR/Fiche-ppr/pprn/974DEAL20070002/document/ba6ce6a0-d05b-4cfc-8b6b-24d280b205d5#page=53", "§8.1–8.3 : prescriptions de la zone B2"),
        ("97404", "PPR", "2016-01-26", "R1"): ("https://www.georisques.gouv.fr/donnee-risques/PPR/Fiche-ppr/pprn/974DEAL20150014/document/bdc67b4c-e809-4b00-a73f-24eb893edb41#page=23", "§5 : interdictions et exceptions de la zone R1"),
        ("97413", "PPRL", "2019-12-18", "B"): ("https://www.georisques.gouv.fr/donnee-risques/PPR/Fiche-ppr/pprn/974DEAL20150018/document/572c1b26-9c2a-4c5e-b62d-b6bed4e80a07#page=31", "§6 : prescriptions littorales, cote de référence et sous-sols à vérifier"),
    }
    ref = references.get((*key, code))
    if ref:
        return {"etat": "article localisé, application à instruire", "source_url": ref[0],
                "a_obtenir": [ref[1], "Justificatifs techniques et altimétriques propres au projet manquants."],
                "reserve_levee": False}
    return {"etat": "règlement à instruire", "source_url": None,
            "a_obtenir": ["Vérifier le règlement correspondant au code, à la commune et à la date de cette couche ; fournir les justificatifs propres au projet."],
            "reserve_levee": False}


def diagnostic(scene, zones):
    if not zones:
        return []
    groupes = {"lots": ("lot",), "batiment": ("batiment_emprise",), "sous_sol": ("sous_sol_emprise",),
               "stationnement": ("place", "place_ss"),
               "desserte": ("acces", "allee", "allee_ss", "rampe")}
    objets = {}
    for nom, kinds in groupes.items():
        geoms = [o.geom_world for o in scene.objets
                 if o.kind in kinds and o.geom_world is not None and not o.geom_world.is_empty]
        objets[nom] = unary_union(geoms)
    result = []
    for z in zones:
        attrs, geom = z["attrs"], z["geom"]
        if geom.is_empty or geom.area <= 0:
            continue
        # Le découpage parcellaire peut laisser des lignes de contact isolées.
        # Seule la composante surfacique intervient dans les m² du diagnostic.
        if geom.geom_type == "GeometryCollection":
            geom = geom.buffer(0)
        mesures = {nom: round(g.intersection(geom).area, 4) if not g.is_empty else 0.0
                   for nom, g in objets.items()}
        result.append({"couche_id": z["id"], "code": attrs.get("code_degre"),
                       "commune_insee": attrs.get("code_insee"), "plan": attrs.get("document"),
                       "approbation": attrs.get("approbation"),
                       "couleur": classer(z["subtype"], attrs.get("code_degre")),
                       "surface_zone_m2": round(geom.area, 4), "intersections_m2": mesures,
                       "objets_presents": {nom: not g.is_empty for nom, g in objets.items()},
                       **prescription(attrs)})
    return result


def diagnostic_lotissement(terrain, lots, voirie):
    from types import SimpleNamespace

    objets = [SimpleNamespace(kind="lot", geom_world=g) for g in lots]
    if voirie is not None:
        objets.append(SimpleNamespace(kind="acces", geom_world=voirie))
    return diagnostic(SimpleNamespace(objets=objets), getattr(terrain, "ppr_zones", []))
