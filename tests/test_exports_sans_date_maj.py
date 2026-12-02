"""EXPORTS-DA-FIX-1 point 1 (02/12) — le client ne voit aucune date de mise à jour des données.

Retirées : « données à jour au », « état au », « mis(e) à jour », « millésime », « màj », « parution »,
« publié le », « situation au », « géographie au », « édition courante »… Gardées : les dates qui sont
le fait lui-même (approbation d'un PLU/PPR, vente, permis, survol LiDAR, arrêté, décret).
"""
from __future__ import annotations

from pathlib import Path

import pytest

from labuse.exports import rendu

SRC = Path(__file__).resolve().parents[1] / "src" / "labuse"

RETIRES = [
    ("géo-DVF Etalab — millésime 2026-S1 + DGFiP 2014–2020", "géo-DVF Etalab — DGFiP 2014–2020"),
    ("DGFiP — millésime 2026 (situation au 1ᵉʳ janvier 2026) ; historique de détention depuis 2019",
     "DGFiP — historique de détention depuis 2019"),
    ("<td>— millésime 2025 (géographie au 01/01/2025)</td>", "<td></td>"),
    ("<td>— millésime 2021</td>", "<td></td>"),
    ("— INPN, mise à jour 29/08/2025", "— INPN"),
    ("— Sudocuh — état au 31/12/2024 (Licence Ouverte 2.0)", "— Sudocuh (Licence Ouverte 2.0)"),
    ("— 7 jeux PAN, màj 29/12/2025 → 10/10/2026", "— 7 jeux PAN"),
    ("— situation 19/06/2026 — 409 623 liens 974 (1989→2025)", "— 409 623 liens 974 (1989→2025)"),
    ("— RP2022 — parution 16/10/2025 (géographie 01/01/2024)", "— RP2022"),
    ("2 049 habitants (RP2023, parution 16/10/2025, géographie 01/01/2025).", "2 049 habitants (RP2023)."),
    ("fichier détail Logements, publié le 16/10/2025 (INSEE)", "fichier détail Logements (INSEE)"),
    ("— GPU — idurba par commune ; SIG 4/24 au 11/07/2026", "— GPU — idurba par commune ; SIG 4/24"),
    ("<td>— génération 2024</td>", "<td></td>"),
    ("IGN / Géoplateforme — BD TOPO® V3 (IGN) — édition courante", "IGN / Géoplateforme — BD TOPO® V3 (IGN)"),
    ("PCI Parcellaire Express (DGFiP), édition courante", "PCI Parcellaire Express (DGFiP)"),
    ("PVGIS v5.3 · modèle SARAH3 (relevé au run du builder solaire)", "PVGIS v5.3 · modèle SARAH3"),
    ("<td>SDES (Dido) — 2026-11</td>", "<td>SDES (Dido)</td>"),
    ("<td>DINUM / IGN — 2026</td>", "<td>DINUM / IGN</td>"),
    ("— 2026_T1 — 330 051 immeubles 974", "— 330 051 immeubles 974"),
    ("— OCS GE 2.0 D974 — 2017 + 2022 ; diff artif 16/09/2025", "— OCS GE 2.0 D974 — 2017 + 2022"),
    ("— GASPAR azi+tri par commune (07/09/2026)", "— GASPAR azi+tri par commune"),
    ("Art. UA 2.4, p. 18 · millésime 17/09/2025 « Le pourcentage", "Art. UA 2.4, p. 18 « Le pourcentage"),
    ("zone UA · millésime 17/09/2025. Chaque règle", "zone UA. Chaque règle"),
    ("PLU millésime en vigueur · LiDAR HD IGN", "PLU en vigueur · LiDAR HD IGN"),
    ('<span class="tag">données à jour au 30/11/2026</span>', ""),
]

GARDES = [
    "— PPR/PPRL approuvés 2011–2026 (arrêtés, DEAL Réunion)",
    "— Survol 11/08–11/10/2023",
    "— CoSIA 2025 (PVA juil.-août 2025, 20 cm)",
    "— Décret n° 2026-421 du 29 mai 2026 (LF 2026, art. 18)",
    "— ZSAR 1978 · FRR 01/07/2024 · réf. ZRR 2017 (Région)",
    "PLU approuvé le 17/09/2025",
    "vendu le 12/03/2024",
    "permis accordé le 04/01/2024",
    "— REI 2025 (impositions primitives) — 24/24 communes",
]


@pytest.mark.parametrize("avant,apres", RETIRES)
def test_mention_de_mise_a_jour_retiree(avant, apres):
    assert rendu.sans_date_maj(avant) == apres


@pytest.mark.parametrize("texte", GARDES)
def test_date_qui_est_le_fait_gardee(texte):
    assert rendu.sans_date_maj(texte) == texte


def test_page_html_applique_le_filtre():
    html = rendu.page_html("<h1>t</h1>", rendu.Cartouche("x", "y", "pied"),
                           "<p>Sudocuh — état au 31/12/2024</p>")
    assert "état au" not in html


def test_en_tete_commun_sans_date():
    assert "à jour" not in rendu.entete_marque("Gabarit")


def test_couverture_dossier_et_pre_dossier_sans_date_des_donnees():
    assert "données à jour au" not in (SRC / "exports/miroir.py").read_text()
    assert "données à jour au" not in (SRC / "api/pre_dossier.py").read_text()
    assert "donnees_a_jour_au" not in (SRC / "exports/rendu.py").read_text()
