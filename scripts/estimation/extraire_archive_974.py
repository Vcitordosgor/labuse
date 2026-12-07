"""Extrait le département 974 de dvf.csv dans le ZIP national publié en janvier 2026."""

import csv
import gzip
import io
import sys
import zipfile
from contextlib import ExitStack
from pathlib import Path

dossier = Path(sys.argv[1])
with ExitStack() as fichiers:
    archive = fichiers.enter_context(zipfile.ZipFile(dossier / "france.zip"))
    flux = fichiers.enter_context(archive.open("dvf.csv"))
    lecteur = csv.DictReader(io.TextIOWrapper(flux, encoding="utf-8", newline=""))
    sorties = {}
    for ligne in lecteur:
        if ligne["code_departement"] != "974":
            continue
        annee = ligne["date_mutation"][:4]
        if annee not in sorties:
            fichier = fichiers.enter_context(gzip.open(dossier / f"{annee}.csv.gz", "wt", newline=""))
            sorties[annee] = csv.DictWriter(fichier, fieldnames=lecteur.fieldnames)
            sorties[annee].writeheader()
        sorties[annee].writerow(ligne)
