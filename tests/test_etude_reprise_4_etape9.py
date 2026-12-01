"""ETUDE-REPRISE-4, étape 9 — écarts du collectif mesurés par superposition (Saint-André AX 255-256, BV 220,
HB 208, AW 8). Règles générales, sans base. Rouges d'abord.

Mesure (chiffres d'architectes hors dépôt) : le logement clos des architectes ≈ sa surface intérieure
(HB 208 : « SP unitaire » T2 47,15 m² pour 57,71 m² habitables VARANGUE COMPRISE ; AW 8 : T2 5,34 × 11,1 m
= 47,2 m² pour « 45 m² » + varangue de 9 m² hors du volume), alors que LABUSE dessinait un module clos de
habitable-varangue-comprise ÷ 0,80 (T2 56 → 70 m²)."""
from __future__ import annotations

import re
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml
from shapely.geometry import LineString, box

RACINE = Path(__file__).resolve().parents[1]


def test_varangue_hors_du_plancher_clos():
    """La varangue fait partie de l'habitable saisi (décision F4) mais n'est ni du plancher clos ni soumise au
    coefficient murs/cloisons : module = (surface − varangue) ÷ coef + varangue."""
    from labuse.implantation.conventions import charger
    conv = charger()
    m = conv.modules["T2"]
    assert m.varangue_m2 == pytest.approx(9.0)
    attendu = (56.0 - 9.0) / conv.coef_plancher_habitable + 9.0
    assert conv.empreinte_module_m2("T2") == pytest.approx(attendu)
    assert conv.largeur_module("T2") == pytest.approx(attendu / conv.profondeur_logement_m())
    assert conv.plancher_clos_m2("T2") == pytest.approx((56.0 - 9.0) / conv.coef_plancher_habitable)


def test_varangues_saisies_surchargent():
    from labuse.implantation.conventions import avec_surcharges, charger
    conv = avec_surcharges(charger(), surfaces={"T2": 60}, varangues={"T2": 12})
    assert conv.modules["T2"].varangue_m2 == 12.0
    assert conv.empreinte_module_m2("T2") == pytest.approx(48.0 / conv.coef_plancher_habitable + 12.0)
    # bornée à la surface du logement
    assert avec_surcharges(charger(), varangues={"T1": 99}).modules["T1"].varangue_m2 == 30.0


def test_coef_module_meme_valeur_que_le_bilan():
    """Un fait = une valeur : le Bilan compte le plancher à habitable × 1,15 (murs, gaines ET circulations) ;
    le module de l'Étude (sans les circulations, dessinées à part) ne peut pas être plus lourd."""
    from labuse.implantation.conventions import charger
    ile = yaml.safe_load((RACINE / "config" / "hypotheses_ile.yaml").read_text(encoding="utf-8"))
    coef_bilan = None

    def _cherche(d):
        nonlocal coef_bilan
        if isinstance(d, dict):
            for k, v in d.items():
                if k == "coef_plancher_habitable" and isinstance(v, (int, float)):
                    coef_bilan = float(v)
                else:
                    _cherche(v)
    _cherche(ile)
    assert coef_bilan == pytest.approx(1.15)
    assert charger().coef_plancher_habitable == pytest.approx(1 / coef_bilan, abs=1e-12)   # REPRISE-5 : exact, lu au Bilan


def test_varangues_par_defaut_identiques_au_front():
    """L'écran affiche « dont N m² de varangue · intérieur indicatif » : le moteur utilise les MÊMES valeurs."""
    from labuse.implantation.conventions import charger
    src = (RACINE / "frontend" / "src" / "components" / "outils" / "EtudeV6.tsx").read_text(encoding="utf-8")
    front = {t: (float(a), float(v)) for t, a, v in
             re.findall(r"(T\d): \{ area: (\d+(?:\.\d+)?), varangue: (\d+(?:\.\d+)?) \}", src)}
    conv = charger()
    assert front and all((conv.modules[t].surface_m2, conv.modules[t].varangue_m2) == av for t, av in front.items())


def _scene():
    from labuse.implantation.geometrie import Frame, scene_depuis
    t = SimpleNamespace(assiette=box(0, 0, 60, 40), zone_implantation=box(4, 4, 56, 36), zone_morceaux=(),
                        voie_edges=[LineString([(0, 0), (60, 0)])], ppr_rouge=None)
    return scene_depuis(t, Frame(ox=0.0, oy=0.0, angle_deg=0.0))


def test_shab_egale_programme_et_sdp_sans_varangue():
    from labuse.implantation.capacite import calculer
    from labuse.implantation.conventions import charger
    from labuse.implantation.moteur import _construire
    from labuse.implantation.regles import charger as charger_regles
    conv = charger()
    sc = _scene()
    _construire("barre", sc, conv, niveaux=2, fraction=1.0)
    cap = calculer(sc, conv, charger_regles("97414", "UC"))
    shab_attendue = sum(conv.modules[t].surface_m2 * n for t, n in cap.par_type.items())
    assert cap.shab_estimee_m2 == pytest.approx(shab_attendue, abs=1.0)
    var = sum(conv.modules[t].varangue_m2 * n for t, n in cap.par_type.items())
    mods = sum(o.geom_local.area for o in sc.of("module"))
    noy = sum(o.geom_local.area for o in sc.of("noyau"))
    assert cap.sdp_m2 == pytest.approx(mods - var + noy, abs=1.0)


def test_saint_paul_foyers_et_residences_cite():
    """U1 12.2 (p. 31) : « Foyers et résidences (… pour étudiants …) 1 place de stationnement par tranche de 3
    logements » — lu pour les résidences étudiantes et seniors ; arrondi à l'entier inférieur (p. 32)."""
    from labuse.implantation.regles import charger
    b = charger("97415", "U1f").stationnement
    assert b.has_destination("etudiant") and b.has_destination("senior")
    mods = [SimpleNamespace(pieces=1, surface_m2=23.0)] * 67
    ex = b.exiger(mods, destination="etudiant")
    assert ex.places_residents == 22
    assert "tranche de 3 logements" in ex.formule
    assert "Foyers et résidences" in b.citation
    # zone de même type, autre livret
    assert charger("97415", "U3c").stationnement.has_destination("etudiant")


def test_phrase_potentiel_dit_quand_on_peut_faire_plus():
    from labuse.implantation.service import phrase_potentiel
    # programme qui tient, maximum supérieur
    p = phrase_potentiel(29, 29, 32, {"T2": 25, "T3": 7})
    assert p.startswith("Votre programme tient (29 logements)") and "jusqu'à 32 logements" in p
    # programme qui ne tient pas, mais le terrain porte plus que ce qui tient (Saint-André : 31 / 48, max 33)
    p = phrase_potentiel(48, 31, 33, {"T2": 9, "T3": 13, "T4": 11})
    assert p.startswith("31 des 48 logements demandés tiennent") and "jusqu'à 33" in p and "T4 11" in p
    # rien à annoncer
    assert phrase_potentiel(29, 29, 29) is None and phrase_potentiel(48, 33, 33) is None
    assert phrase_potentiel(None, None, 30) is None


def test_stationnement_plafonne_on_retire_le_type_en_surplus():
    """Le stationnement dessiné ne sert pas tous les logements : on retire au dernier niveau, en commençant par le
    type le plus en surplus par rapport à la répartition demandée (la composition du programme est préservée)."""
    from collections import Counter
    from labuse.implantation.capacite import _places_imposees
    from labuse.implantation.conventions import charger
    from labuse.implantation.moteur import _construire, retirer_pour_stationnement
    from labuse.implantation.regles import charger as charger_regles
    conv = charger()
    regles = charger_regles("97415", "U1f")          # 2 places par logement libre (art. 12.2)
    sc = _scene()
    rep = ["T2", "T2", "T3"]
    _construire("barre", sc, conv, niveaux=2, fraction=1.0, repartition=rep)
    imp, _d, _e = _places_imposees(sc, conv, regles, "collectif")
    n0 = len(sc.of("module"))
    retires = retirer_pour_stationnement(sc, conv, regles, "collectif", imp - 3, rep)
    assert retires >= 1 and len(sc.of("module")) == n0 - retires
    assert _places_imposees(sc, conv, regles, "collectif")[0] <= imp - 3
    cpt = Counter(o.type_logement for o in sc.of("module"))
    assert abs(cpt["T2"] / sum(cpt.values()) - 2 / 3) <= 1 / sum(cpt.values()) + 1e-9
    assert retirer_pour_stationnement(sc, conv, regles, "collectif", 0, rep) == 0   # rien de chiffré → rien


def test_jamais_de_retrait_au_rez_de_chaussee():
    """Un bâtiment d'un seul niveau : retirer un logement laisserait un trou dans le plan de sol sous l'emprise
    dessinée → rien n'est retiré (le plan échoue sur le stationnement, comme avant)."""
    from labuse.implantation.capacite import _places_imposees
    from labuse.implantation.conventions import charger
    from labuse.implantation.moteur import _construire, retirer_pour_stationnement
    from labuse.implantation.regles import charger as charger_regles
    conv = charger()
    regles = charger_regles("97415", "U1f")
    sc = _scene()
    _construire("barre", sc, conv, niveaux=1, fraction=1.0, repartition=["T2"])
    imp, _d, _e = _places_imposees(sc, conv, regles, "collectif")
    assert retirer_pour_stationnement(sc, conv, regles, "collectif", imp - 2, ["T2"]) == 0
