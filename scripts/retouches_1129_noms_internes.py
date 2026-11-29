"""RETOUCHES-1129 (O1) — balayage des NOMS DE TOURS INTERNES (FIX-…, LOT …, RETOURS-…, ASTRA…) qui
pourraient s'afficher au client : dans le front (texte JSX et chaînes, hors commentaires) et dans les
textes servis par l'API (chaînes Python hors commentaires et docstrings), plus les fichiers de
configuration lus par l'API (YAML/JSON de config/ et declarations/).

Lecture seule. Usage : ~/Desktop/labuse/.venv/bin/python scripts/retouches_1129_noms_internes.py
Sortie : une ligne par occurrence « fichier:ligne: extrait », et un total. Code retour 1 s'il en reste.
"""
from __future__ import annotations

import ast
import json
import re
import subprocess
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]

# Étiquettes de tours internes (jamais un mot du métier). « LOT » seul est trop commun en français
# (« lot GPU », « lotissement ») : on ne le prend que suivi d'un chiffre ou d'une lettre majuscule isolée
# et précédé d'un nom de tour, ou sous la forme « LOT 2 : » / « (LOT 3) ».
MOTIF = re.compile(
    r"(?<![A-Za-z0-9_/.-])("
    r"(?:[A-Z][A-Z0-9]+-)*FIX-\d+"            # OUTIL-PLU-FIX-13, FIX-13, SCAN-FIX-2
    r"|RETOURS-\d+|RECETTE(?:-[A-Z]+)?-\d+|MINI-CORRECTIONS-\d+|CHASSE-[A-Z]+(?:-FIX)?-\d+"
    r"|ASTRA-\d+|[A-Z]+-ASTRA(?:-\d+)?|CORRECTIFS-\d+|RETOUCHES-\d+|PROMO-\d+|ADMIN-\d+"
    r"|\bLOT\s+\d+\b|\(LOT\s+[A-Z0-9]+\)"
    r")"
)

def _sans_commentaire_yaml(ligne: str) -> str:
    """Retire un commentaire YAML de fin de ligne (` # …` hors guillemets) : jamais servi."""
    simple = double = False
    for i, c in enumerate(ligne):
        if c == "'" and not double:
            simple = not simple
        elif c == '"' and not simple:
            double = not double
        elif c == "#" and not simple and not double and (i == 0 or ligne[i - 1] in " \t"):
            return ligne[:i]
    return ligne


def _sans_commentaires_sql(s: str) -> str:
    """Les requêtes SQL portent des commentaires (`-- …`, `/* … */`) jamais renvoyés au client."""
    s = re.sub(r"/\*.*?\*/", " ", s, flags=re.S)
    return re.sub(r"--[^\n]*", " ", s)


def _chaines_python(src: str) -> list[tuple[int, str]]:
    """Chaînes littérales d'un module Python, SANS les docstrings (non servies)."""
    try:
        arbre = ast.parse(src)
    except SyntaxError:
        return []
    docs: set[int] = set()
    for noeud in ast.walk(arbre):
        if isinstance(noeud, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            corps = getattr(noeud, "body", [])
            if corps and isinstance(corps[0], ast.Expr) and isinstance(getattr(corps[0], "value", None), ast.Constant) \
                    and isinstance(corps[0].value.value, str):
                docs.add(id(corps[0].value))
    res = []
    for noeud in ast.walk(arbre):
        if isinstance(noeud, ast.Constant) and isinstance(noeud.value, str) and id(noeud) not in docs:
            res.append((noeud.lineno, noeud.value))
    return res


def balayer() -> list[str]:
    trouves: list[str] = []
    # Front : texte JSX + chaînes littérales extraits par le compilateur TypeScript (hors commentaires).
    brut = subprocess.run(["node", "qa/retouches-1129/textes_front.mjs"], cwd=RACINE / "frontend",
                          capture_output=True, text=True, check=True).stdout
    for e in json.loads(brut):
        for m in MOTIF.finditer(e["t"]):
            trouves.append(f"frontend/{e['f']}:{e['l']}: {m.group(0)} · {' '.join(e['t'].split())[:140]}")
    for f in sorted((RACINE / "src" / "labuse").rglob("*.py")):
        if "/tests/" in str(f) or f.name.startswith("test_"):
            continue
        for no, s in _chaines_python(f.read_text(encoding="utf-8")):
            s = _sans_commentaires_sql(s)
            for m in MOTIF.finditer(s):
                trouves.append(f"{f.relative_to(RACINE)}:{no}: {m.group(0)} · {s.strip()[:140]!r}")
    for base in ("config", "declarations"):
        for f in sorted((RACINE / base).rglob("*")):
            if f.suffix not in {".yaml", ".yml", ".json"}:
                continue
            for no, ligne in enumerate(f.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                if ligne.lstrip().startswith("#"):
                    continue
                ligne = _sans_commentaire_yaml(ligne)
                for m in MOTIF.finditer(ligne):
                    trouves.append(f"{f.relative_to(RACINE)}:{no}: {m.group(0)} · {ligne.strip()[:140]}")
    return trouves


if __name__ == "__main__":
    t = balayer()
    for ligne in t:
        print(ligne)
    print(f"TOTAL {len(t)}")
    sys.exit(1 if t else 0)
