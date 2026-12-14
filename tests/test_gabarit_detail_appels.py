"""Appels internes de ``api.gabarit.gabarit_detail`` : la session passe PAR NOM (``db=db``).

``gabarit_detail`` est un endpoint FastAPI : ``(idu, force=False, db=Depends(get_db))``. COCORICO-4
y a inséré ``force`` en 2e position ; les appels internes ``gabarit_detail(idu, db)`` envoyaient alors
la session dans ``force`` et ``db`` restait l'objet ``Depends`` → 500 « 'Depends' object has no
attribute 'execute' » sur la vue 3D du Gabarit (prod 14/12/2026, retour arrière), le plan
d'implantation et le Dossier. Ces tests n'ont besoin d'aucune base.
"""
from __future__ import annotations

import ast
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[1]


def _appels_gabarit_detail():
    for dossier in ("src", "tests", "scripts"):
        for f in sorted((RACINE / dossier).rglob("*.py")):
            try:
                arbre = ast.parse(f.read_text(encoding="utf-8"))
            except (SyntaxError, UnicodeDecodeError):
                continue
            for n in ast.walk(arbre):
                if isinstance(n, ast.Call):
                    nom = getattr(n.func, "id", None) or getattr(n.func, "attr", None)
                    if nom == "gabarit_detail":
                        yield f.relative_to(RACINE), n


def test_appels_gabarit_detail_passent_db_par_nom():
    appels = list(_appels_gabarit_detail())
    assert appels, "aucun appel de gabarit_detail trouvé — le test ne vérifie plus rien"
    fautifs = [f"{f}:{n.lineno}" for f, n in appels
               if len(n.args) > 1 and not any(k.arg == "db" for k in n.keywords)]
    assert not fautifs, ("gabarit_detail appelé avec la session en position (elle tombe dans "
                         f"`force`) : {fautifs} — écrire gabarit_detail(idu, db=db)")


class _Base:
    """Fausse session : enregistre qu'on l'a bien reçue, puis arrête le calcul."""

    class Arret(Exception):
        pass

    def execute(self, *a, **k):
        raise self.Arret

    def __getattr__(self, nom):
        raise self.Arret


def test_scene_transmet_la_session_a_gabarit_detail():
    # Avant le correctif : AttributeError 'Depends' object has no attribute 'execute'.
    from labuse.gabarit import scene
    with pytest.raises(_Base.Arret):
        scene._build_scene(_Base(), "97411000BZ1065")


def test_plan_implantation_transmet_la_session():
    from labuse.api.gabarit import plan_implantation
    with pytest.raises(_Base.Arret):
        plan_implantation("97411000BZ1065", db=_Base())
