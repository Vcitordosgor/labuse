"""Carte d’aléa (PAC) : négligeable sans signal, provenance citée ; compteur d’aléas distincts.

FUSION-GITHUB-1129 — le test GitHub `test_pm1_sans_zonage` (PM1 sortie du calcul PPR) est ÉCARTÉ :
le Mac garde les assiettes PM1 traitées en rouge par prudence (NU-D-001), changement de calcul
renvoyé à un mandat séparé avec mesure avant/après."""
from types import SimpleNamespace

from labuse.cascade.layers.phase1 import RisquesLayer
from labuse.enums import CascadeVerdict, Severity
from labuse.pige.api import distinct_hazards


def _risques(ppr=None, alea=None):
    couches = {"ppr": ppr or [], "georisque_alea": alea or []}
    contexte = SimpleNamespace(kind_present=lambda kind: True,
                               intersections=lambda pid, kind: couches[kind])
    parcelle = SimpleNamespace(id=1, commune="Saint-Denis", surface_m2=100)
    return RisquesLayer().evaluate(parcelle, contexte,
                                    {"spatial_kind_ppr": "ppr", "spatial_kind_alea": "georisque_alea"})


def test_alea_pac():
    cas = [("negligeable", "negligeable", CascadeVerdict.PASS, None),
           ("fort", "tres_fort", CascadeVerdict.SOFT_FLAG, Severity.FORT)]
    for niveau, classe, resultat, severite in cas:
        alea = SimpleNamespace(subtype="inondation", coverage=1, attrs={
            "document": "PAC", "date_pac": "2026-11-26", "niveau": niveau, "classe": classe})
        verdict, = _risques(alea=[alea])
        assert (verdict.result, verdict.severity) == (resultat, severite)
        assert "PAC" in verdict.detail and "2026-11-26" in verdict.detail


def test_seul_alea_expose_entre_dans_le_compteur():
    nul = {"nature":"Aléa inondation", "niveau":"negligeable"}
    mouvement = {"nature":"Aléa mouvement de terrain", "niveau":"tres_eleve"}
    assert distinct_hazards([nul]) == []
    assert distinct_hazards([nul,mouvement]) == ["Mouvement de terrain"]
