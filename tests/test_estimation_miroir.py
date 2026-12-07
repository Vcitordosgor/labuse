from datetime import date
from types import SimpleNamespace

import numpy as np
from shapely.geometry import LineString, box
from shapely.ops import unary_union

from labuse.pige.miroir import comparer, ordonner, passage_possible, prix_terrain, profil_relief


def test_prix_ne_participe_pas_au_classement_et_inconnus_visibles():
    sujet = {"surface": 440, "pente": 9, "zone": "Um"}
    au = date(2026, 1, 1)
    modele = dict(surface=431, jour=date(2025, 6, 1), distance=10, pente=9, zone="Um")
    ventes = [dict(modele, prix=40000, mid="a"), dict(modele, prix=300000, mid="b")]
    classement = ordonner(sujet, ventes, "terrain", au)
    assert classement[0]["score"] == classement[1]["score"]
    assert sum(x["poids"] for x in classement[0]["criteres"]) == 100
    assert classement[0]["documente"] < 100
    assert next(c for c in classement[0]["criteres"] if c["cle"] == "versant")["points"] is None
    assert prix_terrain(sujet, ventes, au)[0] is None
    autre = comparer(sujet, dict(modele, zone="N"), "terrain", au)
    assert autre["score"] == round(classement[0]["score"] - 9, 2)


def test_replats_egaux_en_bord_de_rue_et_en_fond():
    # Deux reliefs synthétiques inversés, à taille, pente et surface plate identiques.
    geom = box(0, 0, 20, 40)
    voie = LineString([(0, 42), (20, 42)])
    grille = np.repeat(np.maximum(np.arange(44) - 21, 0)[:, None], 24, axis=1).astype(float)

    def mesure(a):
        return profil_relief(geom, voie, SimpleNamespace(a=a, ox=-2, oy=42, pas=1))

    a, b = mesure(grille), mesure(grille[::-1])
    assert a["replat"] == b["replat"]
    assert a["recul_replat"] == 0 and b["recul_replat"] >= 15


def test_passage_etroit_rompu_malgre_la_meme_destination():
    replat = box(0, 30, 20, 50)

    def accessible(largeur):
        parcelle = unary_union([replat, box(10 - largeur / 2, 0, 10 + largeur / 2, 30)])
        rue = LineString([(10 - largeur / 2, 0), (10 + largeur / 2, 0)])
        return passage_possible(parcelle, rue, replat, 3)

    assert accessible(6)
    assert not accessible(2)
