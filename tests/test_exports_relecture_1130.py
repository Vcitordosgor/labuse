"""Relecture des exports du 30/11/2026 — quatre défauts, corrigés par des règles générales (rouges d'abord).

1. Une valeur réglementaire en mètres (3,50 m) n'est jamais arrondie à l'entier (« 4 m ») ni dans le tableau des
   règles ni dans les contrôles.
2. Pas de « bâtiment en gradins » quand le relief sous le bâti est inférieur à une hauteur d'étage : un gradin
   est un décrochement d'un étage ; un dépassement de quelques centimètres se dit tel quel.
3. Surface habitable et surface de plancher : l'hypothèse imprimée « 0,8 » porte sur le module de logement ; le
   rapport mesuré habitable / plancher (circulations et noyaux compris) est imprimé à côté.
4. Un refus « hors périmètre » dit SON motif (ex. terrain trop exigu), jamais « absence de règle de
   constructibilité » quand une règle existe.
"""
from __future__ import annotations

import html as _h
import re
from pathlib import Path
from types import SimpleNamespace

SRC = Path(__file__).parents[1] / "src" / "labuse"


# ---------------------------------------------------------------- 1. mètres jamais arrondis à l'entier
def test_tableau_des_regles_garde_les_decimales_en_metres():
    from labuse.exports.etude_faisabilite import _p3_regles
    payload = {"regles": {"zone": "Ub", "lignes": [
        {"nom": "recul sur limites séparatives", "valeur": 3.5, "unite": "m", "article": "Ub 7.2", "page_pdf": 28,
         "validee": True, "citation": "au minimum de 3,50 mètres"},
        {"nom": "emprise au sol (CES)", "valeur": 1234.0, "unite": "m²", "validee": True}]},
        "entrees": {}, "stationnement_regimes": None, "terrain": {}}
    html = _h.unescape(_p3_regles(payload, {"stationnement": {}, "controles": []}))
    assert "3,5 m" in html and "4 m" not in html.replace("1\xa0234 m", "")


def test_aucun_libelle_en_metres_arrondi_a_l_entier():
    """Structurel : dans les contrôles et le service de l'Étude, aucune valeur suivie de « m » (mètres, pas
    m²) n'est formatée `:.0f`."""
    motif = re.compile(r":\.0f\} m(?![²2])")
    for f in ("implantation/controles.py", "implantation/service.py"):
        lignes = [l for l in (SRC / f).read_text().splitlines() if motif.search(l)]
        assert not lignes, (f, lignes[:3])


# ---------------------------------------------------------------- 2. gradins
def test_pas_de_gradins_sous_une_hauteur_d_etage():
    from labuse.implantation.controles import libelle_relief_egout
    from labuse.implantation.conventions import charger
    conv = charger()
    m, gradins = libelle_relief_egout(conv, niveaux=2, relief_m=0.5, plafond_m=6.0)
    assert gradins == 0 and "gradins" not in m.lower() and "pas de gradin" in m
    assert "0,1 m" in m
    m2, g2 = libelle_relief_egout(conv, niveaux=3, relief_m=6.0, plafond_m=9.0)
    assert g2 >= 2 and "gradins" in m2


# ---------------------------------------------------------------- 3. habitable / plancher
def test_pdf_dit_le_rapport_habitable_plancher_mesure():
    from labuse.exports.etude_faisabilite import _p8_hypotheses
    payload = {"hypotheses": {"surfaces": {}, "place_m": [], "coef_plancher_habitable": 0.8, "hauteur_etage_m": 2.8},
               "entrees": {}, "moteur": {"etiquette": "Estimé"}, "regles": {"zone": "Ub"}}
    retenu = {"stationnement": {"mode": "aerien"}, "resume": {"sdp_m2": 180.0},
              "programme": {"shab_estimee_m2": 112.0, "ratio_shab_sdp": 0.622}}
    html = _h.unescape(_p8_hypotheses(payload, retenu, "EF-1"))
    assert "module de logement" in html
    assert "0,62" in html and "112" in html and "180" in html


# ---------------------------------------------------------------- 4. motif de refus
def test_refus_dit_son_motif_et_pas_l_absence_de_regle():
    from labuse.exports.etude_faisabilite import note_hors_perimetre
    n = note_hors_perimetre("non_constructible", "Terrain trop exigu pour un projet")
    assert "trop exigu" in n and "règle de constructibilité" not in n
    assert "règle de constructibilité" in note_hors_perimetre("rnu", "Commune au RNU")
