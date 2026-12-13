"""COUVERTURE-24 — le nombre de sources n'est plus jamais écrit en dur (décision Vic, 01/12/2026).

Règle unique (`sources_catalog.sources_comptees` / `compter_sources`) : une source compte si elle a ses
propres données (ou un flux réellement affiché) ET si au moins un écran, un export ou le Copilote la lit.
Servi par UNE fonction à l'accueil public, au panneau gauche, au texte de chargement de l'analyse, à la page
Sources et au badge admin.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[1]
#: textes servis au client où un nombre de sources a déjà été écrit en dur
TEXTES_CLIENT = ("frontend/src/lib/strings.ts", "frontend/src/components/panel/FiltreLabuse.tsx",
                 "frontend/src/components/panel/LeftPanel.tsx", "frontend/src/components/sources/SourcesPage.tsx",
                 "frontend/src/radar-card-harness.tsx", "src/labuse/api/accueil.py", "src/labuse/jobs.py")
NOMBRE_EN_DUR = re.compile(r"\b\d{2,3} sources\b|\bles \d{2,3}\b(?= :| ;)|sources des \d{2,3}\b|donnée des \d{2,3}\b")


def test_aucun_nombre_de_sources_en_dur():
    fautes = []
    for rel in TEXTES_CLIENT:
        for i, ligne in enumerate((RACINE / rel).read_text(encoding="utf-8").splitlines(), 1):
            if NOMBRE_EN_DUR.search(ligne):
                fautes.append(f"{rel}:{i}: {ligne.strip()[:100]}")
    assert not fautes, fautes


def test_une_seule_fonction_partout():
    accueil = (RACINE / "src/labuse/api/accueil.py").read_text(encoding="utf-8")
    assert accueil.count("compter_sources(db)") == 2, "accueil (chiffres + fraîcheur) doit lire compter_sources"
    assert "WHERE {_srccat.WHERE_AFFICHEES}" not in accueil
    app = (RACINE / "src/labuse/api/app.py").read_text(encoding="utf-8")
    assert "_srccat.sources_comptees(db)" in app and '"comptee":' in app
    assert "compter_sources(c)" in (RACINE / "src/labuse/api/dashboard.py").read_text(encoding="utf-8")
    page = (RACINE / "frontend/src/components/sources/SourcesPage.tsx").read_text(encoding="utf-8")
    assert "s.comptee !== false" in page
    filtre = (RACINE / "frontend/src/components/panel/FiltreLabuse.tsx").read_text(encoding="utf-8")
    assert "totalIleQ.data?.sources" in filtre


def test_lecteurs_directs_existent():
    from labuse.registre.tables import RESERVOIR_TABLES
    for slug, rt in RESERVOIR_TABLES.items():
        if rt.lecteur:
            fichier, cle = rt.lecteur.split("#", 1)
            assert cle in (RACINE / fichier).read_text(encoding="utf-8"), (slug, rt.lecteur)


def test_regle_pure():
    from labuse.registre.tables import RESERVOIR_TABLES
    natures = {rt.nature for rt in RESERVOIR_TABLES.values()}
    assert natures <= {"propre", "logique", "hub", "flux", "code", "sans_donnee"}, natures
    for slug in ("gpu_prescriptions_er", "gpu_prescriptions_ebc", "georisques_sis", "georisques_casias"):
        assert RESERVOIR_TABLES[slug].nature == "logique"
    assert RESERVOIR_TABLES["georisques_api"].nature == "hub"


@pytest.mark.local
@pytest.mark.reel
def test_le_compte_sur_la_base():
    from sqlalchemy import create_engine
    from labuse import sources_catalog as S
    url = os.environ.get("LABUSE_APP_DATABASE_URL")
    if not url:
        pytest.skip("LABUSE_APP_DATABASE_URL absent")
    with create_engine(url).connect() as c:
        lignes = S.sources_comptees(c)
        n = S.compter_sources(c)
    assert n == sum(1 for x in lignes if x["comptee"])
    # Les identifiants locaux dépendent de l'ordre du semis. Vérifier les sources elles-mêmes.
    exclus = {"georisques_api", "spanc_epci", "gpu_prescriptions_er", "gpu_prescriptions_ebc",
              "georisques_sis", "georisques_casias"}
    for ligne in lignes:
        if ligne["slug"] in exclus:
            assert not ligne["comptee"], ligne
        if ligne["slug"] == "cadastre_epoque":
            assert ligne["comptee"], ligne
