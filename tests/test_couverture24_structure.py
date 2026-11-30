"""COUVERTURE-24 lot 1 — test STRUCTUREL : aucune phrase d'absence ne peut être servie sans passer
par le registre de couverture (`labuse.couverture`).

Quatre portes de sortie d'une absence, toutes rattachées au registre :
  1. les lignes de la cascade (chaque couche → une famille du registre, ou une exemption motivée) ;
  2. les données déclarées avec une phrase d'absence (`declarations/**`) ;
  3. les familles de l'outil Pièges et risques ;
  4. les filtres d'exclusion de la carte / du Copilote (`flags_exclus`).
Et le point de service de la fiche applique le registre (`filtrer_lignes`). Sans base.
"""
from __future__ import annotations

import importlib
import inspect
import pkgutil
import re
from pathlib import Path

_ABSENCE = re.compile(r"\b(aucun|aucune|hors|rien à signaler|sans objet|vérifié|n'est dans|pas de)\b", re.I)


def _couches_cascade() -> set[str]:
    import labuse.cascade.layers as L
    for m in pkgutil.iter_modules(L.__path__):
        importlib.import_module(f"labuse.cascade.layers.{m.name}")
    from labuse.cascade.base import REGISTRY
    return set(REGISTRY)


def test_chaque_couche_cascade_est_rattachee_au_registre():
    from labuse import couverture as cv
    manquantes = {c for c in _couches_cascade()
                  if c not in cv.LIGNE_FAMILLE and c not in cv.LIGNE_EXEMPTEE}
    assert not manquantes, f"couches sans rattachement au registre de couverture : {sorted(manquantes)}"
    for c, fam in cv.LIGNE_FAMILLE.items():
        for f in (fam if isinstance(fam, tuple) else (fam,)):
            assert f in cv.FAMILLES, (c, f)
    for c, raison in cv.LIGNE_EXEMPTEE.items():
        assert isinstance(raison, str) and len(raison) > 15, (c, raison)


def _absences_declarees() -> dict[str, str]:
    import yaml
    out: dict[str, str] = {}
    for p in sorted(Path("declarations").rglob("*.yaml")):
        if "_exemples" in p.parts:
            continue
        for doc in yaml.safe_load_all(p.read_text(encoding="utf-8")):
            if not isinstance(doc, dict):
                continue
            for d in doc.get("donnees") or []:
                if isinstance(d, dict) and d.get("absence") and _ABSENCE.search(str(d["absence"])):
                    out[d["quoi"]] = str(d["absence"])
    return out


def test_seul_le_dossier_sert_les_absences_declarees():
    """La phrase d'absence déclarée (`absence:`) n'est servie QUE par le Dossier (exports/miroir), pour
    les données qui ont un extracteur — c'est là que le registre l'intercepte. Aucun autre lecteur."""
    lecteurs = set()
    for p in Path("src/labuse").rglob("*.py"):
        t = p.read_text(encoding="utf-8")
        if re.search(r"\.absence\b", t):
            lecteurs.add(str(p))
    assert lecteurs <= {"src/labuse/exports/miroir.py", "src/labuse/registre/absences.py",
                        "src/labuse/registre/declarations.py"}, lecteurs


def test_chaque_absence_declaree_passe_par_le_registre():
    from labuse import couverture as cv
    from labuse.exports.robinet_fiche import EXTRACTEURS
    manquantes = {q: ph for q, ph in _absences_declarees().items()
                  if q in EXTRACTEURS and q not in cv.DONNEE_FAMILLE and q not in cv.DONNEE_EXEMPTEE}
    assert not manquantes, ("phrases d'absence déclarées sans rattachement au registre : "
                            + "; ".join(f"{q} « {ph} »" for q, ph in sorted(manquantes.items())))


def test_familles_pieges_et_risques_rattachees():
    from labuse import couverture as cv
    from labuse.api import servitudes as sv
    manquantes = {fam for fam in sv._CONTROLES.values() if fam not in cv.CONTROLE_FAMILLE}
    assert not manquantes, sorted(manquantes)


def test_flags_exclusion_rattaches():
    from labuse import couverture as cv
    for flag in ("risques", "prescription_plu", "abf", "icpe", "sol_pollue"):
        assert flag in cv.FLAG_FAMILLE, flag


def test_points_de_service_appliquent_le_registre():
    """La fiche (lignes + dispositifs), Pièges et risques, le Dossier et le filtre lisent le registre."""
    from labuse.api import app, servitudes
    from labuse.exports import miroir
    src_app = inspect.getsource(app)
    assert "couverture.filtrer_lignes(" in src_app
    assert "couverture.etat_prescriptions(" in src_app
    assert "couverture.couvre(" in src_app                      # DPU « hors » gardé
    assert "communes_non_couvertes_pour_flags(" in src_app      # filtre d'exclusion
    assert "couverture." in inspect.getsource(servitudes.couverture_familles)
    assert "couverture." in inspect.getsource(miroir)
    # plus de liste « île entière » écrite à la main pour Pièges et risques
    assert not hasattr(servitudes, "COUCHES_ILE_ENTIERE")


def test_phrase_unique():
    from labuse import couverture as cv
    assert cv.PHRASE_NON_VERIFIE == "non vérifié pour cette commune — à confirmer en mairie"
