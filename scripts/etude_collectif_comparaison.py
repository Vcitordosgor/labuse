#!/usr/bin/env python3
"""Compare les compositions collectives à entrées constantes, sans écrire en base.

Usage : PYTHONPATH=src python scripts/etude_collectif_comparaison.py cas.json sortie/
Le manifeste est une liste de {nom, requete}. Les programmes restent hors dépôt.
Les résultats sont des capacités du moteur, pas des validations réglementaires.
"""

from __future__ import annotations

import argparse
import json
from copy import deepcopy
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

from etude_banc import _lecture_seule, etudier, resumer

from labuse.implantation import moteur


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("sortie", type=Path)
    args = parser.parse_args()
    _lecture_seule()
    cas = json.loads(args.manifest.read_text())
    args.sortie.mkdir(parents=True, exist_ok=True)
    bilan = []
    for i, cas_ in enumerate(cas):
        ligne = {"nom": cas_["nom"], "requete": cas_["requete"]}
        for mode in ("avant", "apres"):
            debut = perf_counter()
            # Le générateur ajouté est neutralisé pour retrouver les candidats
            # historiques ; toute la chaîne de contrôle et de classement est identique.
            if mode == "avant":
                with patch.object(moteur, "_optimiser_collectif", return_value=([], [])):
                    payload = etudier(deepcopy(cas_["requete"]))
            else:
                payload = etudier(deepcopy(cas_["requete"]))
            resultat = resumer(payload, "programme")
            resultat["duree_s"] = round(perf_counter() - debut, 2)
            ligne[mode] = resultat
            (args.sortie / f"{i:02d}-{mode}.json").write_text(json.dumps(payload, ensure_ascii=False))
            print(cas_["nom"], mode, json.dumps(resultat, ensure_ascii=False), flush=True)
        bilan.append(ligne)
        (args.sortie / "comparaison.json").write_text(json.dumps(bilan, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
