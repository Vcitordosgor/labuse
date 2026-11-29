"""RETOUCHES-1129 (O1, décision Vic) — AUCUN nom de tour interne (FIX-…, LOT …, RETOURS-…, ASTRA…) ne
s'affiche au client. Verrou STRUCTUREL (sans base) sur les trois canaux de texte servi :

1. le FRONT : texte JSX et chaînes rendues (extraits par le compilateur TypeScript, hors commentaires) ;
2. la CONFIGURATION lue et servie telle quelle : notes de procédure PLU (`config/veille_plu.yaml`,
   champ `source`, servi par Pièges et risques et la veille PLU), mentions du Gabarit
   (`condition_texte`) et justifications de liste blanche renvoyées par /outils/gabarit ;
3. les CHAÎNES Python de l'API (hors commentaires, docstrings et SQL commenté), sauf les modules
   EXEMPTÉS ci-dessous, chacun avec sa raison (administration, consigne au modèle, ingestion).

La sonde des réponses RÉELLES de l'API (avec la base) est `scripts/retouches_1129_sonde_api.py`.
"""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest
import yaml

import sys
RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "scripts"))
from retouches_1129_noms_internes import MOTIF, balayer  # noqa: E402

# Modules Python EXEMPTÉS : leurs chaînes ne sont jamais montrées à un client.
EXEMPTES = {
    "src/labuse/registre/": "registre des chiffres — lu par l'admin (Circuit / traçage), jamais par un client",
    "src/labuse/regles/": "fiches de règles du registre — admin (traçage)",
    "src/labuse/jobs.py": "descriptions des tâches planifiées — page Admin › Cron",
    "src/labuse/sentinelle.py": "sonde de fraîcheur des sources — page Admin › Circuit",
    "src/labuse/sonde_circuit.py": "contrôles du circuit — page Admin › Circuit",
    "src/labuse/filtres/sources.py": "seuils des filtres par source — page Admin › Circuit",
    "src/labuse/deps_servies.py": "inventaire des dépendances (outil interne)",
    "src/labuse/john/": "John Taylor, l'assistant de l'administrateur",
    "src/labuse/ingestion/": "aides de ligne de commande et notes d'ingestion (jamais servies au client)",
    "src/labuse/api/onboarding.py": "commentaires dans le JavaScript des pages serveur (non affichés)",
    "src/labuse/pige/marche.py": "commentaire SQL d'une requête (non renvoyé)",
    "declarations/couches/famille_": "fiches de conception des couches (champ « pourquoi »), non lues par l'API",
    "declarations/couches/couches_sans_toggle.yaml": "fiche de conception des couches, non lue par l'API",
}


def _exempte(ligne: str) -> bool:
    return any(ligne.startswith(p) for p in EXEMPTES)


@pytest.mark.skipif(shutil.which("node") is None, reason="node absent : extraction des textes du front impossible")
def test_aucun_nom_de_tour_dans_les_textes_servis():
    restes = [l for l in balayer()
              if not _exempte(l)
              and not l.startswith(("config/cascade_rules.yaml", "config/plu_exceptions_effet.json"))
              and not l.startswith("config/plu_destinations/")   # vérifié champ par champ ci-dessous
              and "admin/circuit/style.ts" not in l]            # commentaire CSS dans une chaîne de style
    assert not restes, "noms de tours internes encore servis :\n" + "\n".join(restes[:40])


def test_notes_de_procedure_plu_sans_nom_de_tour():
    reg = yaml.safe_load((RACINE / "config" / "veille_plu.yaml").read_text(encoding="utf-8"))
    entrees = reg.get("communes") if isinstance(reg, dict) and "communes" in reg else reg
    textes = []

    def collecte(o):
        if isinstance(o, dict):
            for v in o.values():
                collecte(v)
        elif isinstance(o, list):
            for v in o:
                collecte(v)
        elif isinstance(o, str):
            textes.append(o)
    collecte(entrees)
    fautifs = [t[:120] for t in textes if MOTIF.search(t)]
    assert not fautifs, f"veille_plu.yaml : {fautifs}"


def test_mentions_du_gabarit_sans_nom_de_tour():
    fautifs = []
    for f in sorted((RACINE / "config" / "plu_destinations").glob("*.yaml")):
        def parcourt(o, chemin=""):
            if isinstance(o, dict):
                for k, v in o.items():
                    if k in ("condition_texte", "justification", "citation", "mention") and isinstance(v, str) and MOTIF.search(v):
                        fautifs.append(f"{f.name}{chemin}/{k}: {v[:100]}")
                    parcourt(v, f"{chemin}/{k}")
            elif isinstance(o, list):
                for i, v in enumerate(o):
                    parcourt(v, f"{chemin}[{i}]")
        parcourt(yaml.safe_load(f.read_text(encoding="utf-8")))
    assert not fautifs, "\n".join(fautifs)
