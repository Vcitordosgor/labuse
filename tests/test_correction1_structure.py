"""CORRECTION-1 — test STRUCTUREL : aucun écran, PDF, courrier ou outil du Copilote ne lit le NOM du
titulaire DGFiP (`parcelle_personne_morale.denomination`) sans passer par la règle UNIQUE du propriétaire
servi (`labuse.proprietaire_servi` : `sql_pm_proprietaire`, `proprietaire_parcelle`, ou les relais
`_pmp` / `_sql_pmp` / `_pm_proprio` / `_PPM` qui l'appellent).

Méthode : pour chaque mention de `parcelle_personne_morale` dans `src/labuse/api`, `exports`, `courrier*`
et `copilote*`, si `denomination` apparaît dans la fenêtre de ±600 caractères, un relais de la règle doit
y apparaître aussi. Les exceptions sont NOMMÉES une par une, avec leur raison, et COMPTÉES : une lecture
nouvelle non gardée fait échouer le test (pure lecture du code, aucune base)."""
from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1] / "src" / "labuse"
GARDES = ("sql_pm_proprietaire", "_pm_proprio", "proprietaire_servi", "_sql_pm_proprietaire",
          "_pmp(", "_sql_pmp(", "_PPM")

# fichier → (nombre de lectures non gardées admises, raison)
EXEMPTES: dict[str, tuple[int, str]] = {
    "api/modules.py": (4, "Scan patrimoine : recherche par nom/SIREN et repli « Possession » quand "
                          "parcelle_pm_droit est absente (la ventilation par droit fait foi dès qu'elle "
                          "existe) ; nom d'un SIREN (pas une affirmation de propriété)."),
    "api/promo.py": (1, "nom d'un promoteur à partir de son SIREN (pas une affirmation de propriété)."),
    "api/recherche.py": (1, "suggestion par SIREN : compte RECENSÉ, comme le Scan (tous droits)."),
    "api/veille_promoteurs.py": (1, "nom d'un promoteur à partir de son SIREN."),
}


def _lectures_non_gardees() -> Counter:
    fichiers = [p for p in RACINE.rglob("*.py")
                if re.match(r"(api/|exports/|courrier|copilote)", str(p.relative_to(RACINE)))]
    n: Counter = Counter()
    for f in fichiers:
        s = f.read_text(encoding="utf-8")
        for m in re.finditer(r"parcelle_personne_morale", s):
            w = s[max(0, m.start() - 600):m.end() + 600]
            if "denomination" in w and not any(g in w for g in GARDES):
                n[str(f.relative_to(RACINE))] += 1
    return n


def test_aucune_lecture_du_titulaire_hors_regle_unique():
    trouve = _lectures_non_gardees()
    hors = {f: c for f, c in trouve.items() if c > EXEMPTES.get(f, (0, ""))[0]}
    assert not hors, (
        "lecture(s) du nom du titulaire DGFiP sans la règle unique du propriétaire servi "
        f"(proprietaire_servi) : {hors}. Brancher sql_pm_proprietaire / proprietaire_parcelle, "
        "ou nommer l'exception dans EXEMPTES avec sa raison.")


def test_exemptions_toujours_justifiees():
    """Une exemption qui n'a plus d'objet doit être retirée (sinon elle masquerait une régression)."""
    trouve = _lectures_non_gardees()
    inutiles = {f for f in EXEMPTES if trouve.get(f, 0) == 0}
    assert not inutiles, f"exemptions sans objet à retirer : {inutiles}"


def test_fragment_proprietaire_jamais_dans_une_chaine_ordinaire():
    """Un appel `{_pmp(...)}` / `{_sql_pmp(...)}` écrit dans une chaîne NON f-string part tel quel en SQL
    (erreur de syntaxe — la shortlist l'a montré le 29/11/2026). Analyse syntaxique du code servi."""
    import ast
    mauvais = []
    for f in RACINE.rglob("*.py"):
        arbre = ast.parse(f.read_text(encoding="utf-8"))
        dans_f = {id(v) for n in ast.walk(arbre) if isinstance(n, ast.JoinedStr)
                  for v in n.values if isinstance(v, ast.Constant)}
        for n in ast.walk(arbre):
            if (isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in dans_f
                    and any(k in n.value for k in ("{_pmp(", "{_sql_pmp(", "{_pm_proprio(",
                                                   "{sql_pm_proprietaire("))):
                mauvais.append(f"{f.relative_to(RACINE)}:{n.lineno}")
    assert not mauvais, f"fragment propriétaire dans une chaîne non f-string : {mauvais}"
