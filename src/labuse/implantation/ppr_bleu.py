"""Prescriptions localisées sur les seules parties de plan touchées, en EPSG 2975."""
from math import floor

from shapely import wkt
from shapely.ops import unary_union
from sqlalchemy import text

DENIS = "https://www.georisques.gouv.fr/donnee-risques/PPR/Fiche-ppr/pprn/974DEAL20070002/document/ba6ce6a0-d05b-4cfc-8b6b-24d280b205d5"
PREF = "https://www.reunion.gouv.fr/contenu/telechargement/"
SOURCES = {
    ("97411", "2012-10-17", "B2"): (DENIS, "§ 8.1 et 8.2, p. 53-56", 53),
    ("97411", "2012-10-17", "RB2"): (DENIS, "§ 8.1 et 8.2, p. 53-56", 53),
    ("97411", "2012-10-17", "B2U"): (DENIS, "§ 7.1 et 7.2, p. 45-48", 45),
    ("97411", "2012-10-17", "B3"): (DENIS, "§ 9.1 et 9.2, p. 61-64", 61),
    ("97411", "2012-10-17", "RB3"): (DENIS, "§ 9.1 et 9.2, p. 61-64", 61),
    ("97404", "2016-01-26", "B2U"): (
        "https://www.georisques.gouv.fr/donnee-risques/PPR/Fiche-ppr/pprn/974DEAL20150014/document/bdc67b4c-e809-4b00-a73f-24eb893edb41",
        "§ 7.1 et 7.2, p. 38-42", 38),
    ("97405", "2017-12-29", "B2U"): (PREF + "36684/273763/file/reglement_%20PPR_Petite_Ile_appro_201711.pdf",
                                      "§ 7.1 et 7.2, p. 37-41", 37),
    ("97424", "2023-08-10", "B2U"): (PREF + "39326/293467/file/reglement_vfinal_cilaos_approbation.pdf",
                                      "§ 8.1 et 8.2, p. 50-55", 50),
    ("97409", "2026-04-16", "B3"): (PREF + "52129/394339/file/202604_Reglement_PPRN_StAndre_approbation.pdf",
                                     "§ 9.1 et 9.2, p. 58-60", 58),
}


def cle(attrs):
    if attrs.get("document") == "PPR":
        return attrs.get("code_insee"), attrs.get("approbation"), (attrs.get("code_degre") or "").upper()


def joindre(session, assiette, zones):
    utiles = [z for z in zones if cle(z["attrs"]) in SOURCES]
    if not utiles:
        return
    lignes = session.execute(text("""
        SELECT attrs->>'code_insee' AS commune, attrs->>'degre' AS degre,
               ST_AsText(ST_Intersection(geom_2975, ST_GeomFromText(:g,2975))) AS g
          FROM spatial_layers WHERE kind='georisque_alea' AND subtype='inondation'
           AND ST_Intersects(geom_2975, ST_GeomFromText(:g,2975))
    """), {"g": assiette.wkt}).mappings()
    risques = [(r["commune"], r["degre"], wkt.loads(r["g"])) for r in lignes if r["g"]]
    for z in utiles:
        z.update(appliquer(z["attrs"], z["geom"], risques))


def appliquer(attrs, zone, risques):
    k = cle(attrs)
    commune, _, code = k
    url, article, page = SOURCES[k]
    ss, planchers, notes = [], [], []
    if code in ("B2", "RB2") or commune == "97409":
        ss.append(zone)
        planchers.append((zone, .5 if commune == "97409" else 1.))
        notes.append("Sous-sol collectif exclu sur cette zone." + (
            " Vérifier le zonage approuvé. Exception NPNRU non présumée." if commune == "97409" else
            " Établissement sensible interdit."))
    elif code == "RB3":
        planchers.append((zone, .5))
    else:
        for com, degre, geom in risques:
            if com != commune:
                continue
            touche = zone.intersection(geom)
            if touche.area <= 1e-8:
                continue
            if code == "B2U":
                if commune == "97411":
                    if degre == "MOYEN":
                        ss.append(touche)
                    # §7.2 soumet l’habitation à étude, sans imposer la cote à tout logement.
                else:
                    ss.append(touche)
                    if degre == "MOYEN" or (degre == "FAIBLE" and commune != "97424"):
                        planchers.append((touche, 1. if degre == "MOYEN" else .5))
            elif code == "B3":
                planchers.append((touche, .5))
            notes.append(f"Aléa inondation {str(degre).lower()} sur {touche.area:.2f} m².")
        if not notes:
            notes.append("Aucun recoupement surfacique avec la couche inondation. Absence d’aléa non certifiée.")
    if code == "B2U":
        notes.append("Étude technique et attestation requises. Sous-sol collectif interdit " +
                     ("en aléa moyen" if commune == "97411" else "en aléa inondation") +
                     ", sous conditions ailleurs. Justifier les remblais.")
    for h in sorted({h for _, h in planchers}):
        notes.append(f"Faute de cote centennale connue, plancher au-dessus du terrain naturel + {h:.2f} m sur la partie concernée.")
    interdit = unary_union(ss)
    if interdit.is_empty:
        statut = "Sous-sol sous conditions"
    elif zone.difference(interdit).area <= 1e-8:
        statut = "Sous-sol interdit dans cette zone"
    else:
        statut = f"Sous-sol interdit sur {interdit.area:.2f} m², sous conditions ailleurs"
    notes.insert(0, statut + ".")
    return dict(interdit_ss=interdit, planchers=planchers,
                lecture_bleue=dict(sous_sol=statut, article=article, url=f"{url}#page={page}", pieces=notes,
                                   ss_exclu_m2=round(interdit.area, 2)))


def plancher_minimal(terrain, objets, ref, fond):
    """Minimum strict au cm supérieur sur les cellules touchées par le bâtiment en zone prescrite."""
    seuil = None
    for z in getattr(terrain, "ppr_zones", ()):
        for zone, h in z.get("planchers", ()):
            for o in objets:
                if o.ref != ref:
                    continue
                partie = o.geom_world.intersection(zone)
                if partie.area <= 1e-8:
                    continue
                zs = fond.sous_emprise(partie)
                if not zs or None in zs:
                    return float("inf")
                cote = (floor((max(zs)+h)*100 + 1e-7)+1)/100
                seuil = max(cote, seuil) if seuil is not None else cote
    return seuil
