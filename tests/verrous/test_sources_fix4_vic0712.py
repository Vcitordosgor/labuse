"""SOURCES-FIX-4 — verrous des décisions de Vic du 07/12/2026 (analyse pure, sans base).

1. DPF appliqué PAR LA GÉOMÉTRIE (une ravine frontière s'applique aux deux rives) ; 50 pas géométriques =
   alerte d'information au texte imposé, JAMAIS soustraite de la capacité (fiche et assemblage).
2. INEC option B : la garde de couverture compte les couches littorales contre le contour réel, kind entier.
3. Carte de bruit de type A Lden : chargée, mais ce n'est pas un dépassement (seul le type C alerte).
6. Saint-André F-06 : chargeur versionné, fichier figé de 103 lignes, ligne catalogue de la Ville.
7. RPG : campagne épinglée, plafond par commune jamais atteint en silence.
"""
from __future__ import annotations

import inspect
import re

import pytest

pytestmark = pytest.mark.verrous


def _sql_textes():
    from sqlalchemy.sql.elements import TextClause

    import labuse.assemblage as asm
    from labuse.faisabilite import db as fdb
    for mod in (fdb, asm):
        for nom, v in vars(mod).items():
            if isinstance(v, TextClause):
                yield f"{mod.__name__}.{nom}", v.text
            elif isinstance(v, str) and "spatial_layers" in v:
                yield f"{mod.__name__}.{nom}", v


def test_50_pas_jamais_soustraits():
    fautifs = [n for n, t in _sql_textes() if "cinquante_pas" in t]
    assert fautifs == [], f"les 50 pas réapparaissent dans une soustraction de capacité : {fautifs}"


def test_dpf_lu_par_la_geometrie_sans_filtre_commune():
    filtre = re.compile(r"(\w+)\.kind = 'dpf' AND \1\.commune\b")
    fautifs = [n for n, t in _sql_textes() if filtre.search(t)]
    assert fautifs == [], f"le DPF est de nouveau filtré par commune (rive opposée perdue) : {fautifs}"
    assert any("kind = 'dpf'" in t for _, t in _sql_textes()), "le DPF n'est plus soustrait du tout"


def test_texte_50_pas_impose_et_servi():
    from labuse.api import served_cascade
    from labuse.cascade.layers.etage1 import TEXTE_50PAS
    assert TEXTE_50PAS == ("Dans la zone des 50 pas géométriques — statut foncier à vérifier "
                           "auprès de l'État")
    assert "TEXTE_50PAS" in inspect.getsource(served_cascade.served_cascade_lines)


def test_libelles_ne_disent_plus_50_pas_soustraits():
    from labuse.faisabilite import db, engine, scenarios
    for mod in (db, engine, scenarios):
        src = inspect.getsource(mod)
        for m in re.finditer(r'"[^"\n]*(?:soustrait|retirés|couvrant la parcelle)[^"\n]*"', src):
            assert "50 pas" not in m.group(0), (mod.__name__, m.group(0))


def test_dpf_rattache_par_la_geometrie_a_l_ingestion():
    from labuse.ingestion import deal_carmen
    src = inspect.getsource(deal_carmen.ingest_deal_carmen)
    assert "rattacher_dpf(session)" in src
    assert "labuse_commune_geo" in inspect.getsource(deal_carmen.rattacher_dpf)


def test_garde_couverture_littorale():
    from labuse import couverture
    assert {"trait_de_cote", "cinquante_pas"} <= couverture.KINDS_LITTORAUX
    assert "-100" not in couverture._POLY_REEL and "-100" in couverture._POLY

    class Cur:
        def __init__(self):
            self.sql = []

        def execute(self, sql, params=None):
            self.sql.append(sql)

        def fetchone(self):
            return (True,)

        def fetchall(self):
            return []

    c = Cur()
    couverture._communes_kind_raw(c, "trait_de_cote", "stable")
    assert couverture._POLY_REEL in c.sql[-1] and "subtype" not in c.sql[-1]
    c = Cur()
    couverture._communes_kind_raw(c, "ppr", "INTERDICTION")
    assert couverture._POLY in c.sql[-1] and "subtype IS NOT DISTINCT" in c.sql[-1]


def test_bruit_type_a_n_est_pas_un_depassement():
    from labuse.cascade.layers.fiche_couches2 import BruitCarteLayer
    import importlib
    fs = importlib.import_module("labuse.filtres.sources")
    from labuse.ingestion import bruit_cartes
    assert bruit_cartes.SUBTYPE_TYPE_A not in bruit_cartes.SUBTYPES_DEPASSEMENT
    assert set(bruit_cartes.TYPE_A_CLASSES) == {"55", "60", "65", "70", "75"}
    assert "N_BRUIT_ZBR_INFRA_R_A_LD_S_974" in inspect.getsource(bruit_cartes._contours)
    assert "SUBTYPE_TYPE_A" in inspect.getsource(BruitCarteLayer.evaluate)
    assert bruit_cartes.SUBTYPE_TYPE_A in inspect.getsource(fs)


def test_saint_andre_fichier_fige_et_catalogue():
    from labuse.circuit_etats import NOM_VERS_SLUG
    from labuse.ingestion import saint_andre_pieces as sa
    from labuse.ingestion import seed_sources
    lignes = sa.lignes()
    assert len(lignes) == 103
    assert sum(d["kind"] == "plu_lineaire_commercial" for d in lignes) == 15
    assert sum(d["kind"] == "plu_repere_er" for d in lignes) == 88
    assert {d["attrs"]["source"] for d in lignes} == {"Ville de Saint-André"}
    noms = {r["name"] for r in seed_sources.SOURCES}
    assert sa.SOURCE_NAME in noms and sa.SOURCE_NAME in NOM_VERS_SLUG


def test_rpg_campagne_epinglee_et_plafond_bruyant():
    from labuse.ingestion import layers_ingest as li
    assert li.RPG_TYPENAME == f"LANDUSE.AGRICULTURE{li.RPG_CAMPAGNE}:parcelles_graphiques"
    assert "RPG.LATEST" not in inspect.getsource(li.ingest_rpg_agricole)
    assert "RPG_MAX_PAR_COMMUNE" in inspect.getsource(li.ingest_rpg_agricole)


def test_plu_detection_seule_aucun_rechargement_automatique():
    """5. sync-gpu : détection seule + alerte à Vic ; aucun job ne recharge le stock des zones."""
    from labuse import jobs, jobs_impl
    src = inspect.getsource(jobs_impl)
    assert "appliquer_plu(" not in src and "archiver_couches_plu(" not in src
    assert "ops_alertes.signaler" in inspect.getsource(jobs_impl.plu_veille_nuit)
    assert "appliqué en entier" not in inspect.getsource(jobs)
