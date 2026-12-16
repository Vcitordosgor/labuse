"""RESTES-1216 — décision Vic 16/12/2026 : à Saint-Philippe, un « Écoulement naturel » ne compte comme
ravine que s'il porte un nom. Un rechargement de la couche ne doit pas réintroduire les tronçons sans
nom (gardés en sauvegarde `spatial_layers_bak_sph_sans_nom`)."""
from __future__ import annotations

from labuse.ingestion import layers_ingest as L


class _WfsFactice:
    def __init__(self, *a, **k):
        pass

    def fetch_layer(self, *a, **k):
        def f(nature, topo):
            return {"geometry": {"type": "LineString", "coordinates": [[55.7, -21.3], [55.71, -21.31]]},
                    "properties": {"nature": nature, "cpx_toponyme_de_cours_d_eau": topo}}
        return {"features": [
            f("Ecoulement naturel", "Ravine Ango"),     # nommé → gardé
            f("Ecoulement naturel", None),              # sans nom → écarté
            f("Écoulement naturel", "  "),              # nom vide → écarté
            f("Ravine", None),                          # nature « Ravine » : gardée même sans nom
            f("Canal", "Canal X"),                      # hors natures → écarté
        ]}


def test_ecoulement_sans_nom_n_est_pas_une_ravine(monkeypatch):
    inseres = []
    monkeypatch.setattr(L, "WfsConnector", _WfsFactice)
    monkeypatch.setattr(L, "_insert_layer", lambda session, kind, cat, nom, geom, sid, commune, run, attrs:
                        inseres.append((attrs["nature"], attrs["toponyme"])))
    n = L.ingest_ravines(None, (0, 0, 1, 1), "Saint-Philippe", None, {})
    assert n == 2
    assert inseres == [("Ecoulement naturel", "Ravine Ango"), ("Ravine", None)]


def test_regle_declaree():
    assert "Ecoulement naturel" in L.NATURES_RAVINE_NOM_OBLIGATOIRE
    assert "Ravine" not in L.NATURES_RAVINE_NOM_OBLIGATOIRE
