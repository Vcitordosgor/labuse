"""Volumes géométriques verticaux entre le terrain naturel et les planchers proposés."""
import numpy as np
import shapely
from shapely.affinity import affine_transform
from shapely.ops import transform, unary_union


def _sous_plancher(grille, emprise, altitude):
    if grille.projection is not None:
        emprise = transform(grille.projection.transform, emprise)
    inverse = ~grille.transform
    pixels = affine_transform(emprise, [inverse.a, inverse.b, inverse.d, inverse.e, inverse.c, inverse.f])
    lignes, colonnes = grille.valeurs.shape
    if pixels.is_empty or not shapely.box(0, 0, colonnes, lignes).covers(pixels):
        return None
    x0, y0, x1, y1 = pixels.bounds
    # Une ligne à la fois pour borner la mémoire même sur une grande plateforme.
    col = np.arange(int(np.floor(x0)), int(np.ceil(x1)))
    taille_cellule = abs(grille.transform.determinant)
    deblaie = comble = surface = 0.
    for ligne in range(int(np.floor(y0)), int(np.ceil(y1))):
        cellules = shapely.box(col, ligne, col + 1, ligne + 1)
        aires = shapely.area(shapely.intersection(cellules, pixels)) * taille_cellule
        utilisees = aires > 0
        z = grille.valeurs[ligne, col[utilisees]].astype(float)
        if not np.all(np.isfinite(z)):
            return None
        aires = aires[utilisees]
        deblaie += float(aires @ np.maximum(z - altitude, 0))
        comble += float(aires @ np.maximum(altitude - z, 0))
        surface += float(np.sum(aires))
    return (surface, deblaie, comble) if surface > 0 else None


def volumes(grille, dalles, plateformes):
    """Hypothèse d'un terre-plein au niveau du plancher fini, sans ouvrage ni coût."""
    if grille is None:
        return None
    mesures = []
    emprises = []
    for ref, plateforme in plateformes.items():
        emprise = unary_union([o.geom_world for o in dalles if o.ref == ref and o.niveau == 0])
        if emprise.is_empty or any(emprise.intersection(autre).area > 1e-6 for autre in emprises):
            return None
        mesure = _sous_plancher(grille, emprise, plateforme["rdc_m"])
        if mesure is None:
            return None
        emprises.append(emprise)
        mesures.append(mesure)
    if not mesures:
        return None
    aire, deblaie, comble = np.sum(mesures, axis=0)
    return dict(emprise_m2=round(float(aire), 1), au_dessus_m3=round(float(deblaie), 1),
                au_dessous_m3=round(float(comble), 1), maille_m=grille.pas)
