"""COCORICO-1 (pt 10) — export Excel (.xlsx) d'une LISTE de parcelles.

Trois listes de l'app partagent ce classeur : la « Liste brute », l'« Analyse LABUSE »
et les « Retenues » d'un projet. Les VALEURS sont celles déjà servies à l'écran
(aucun recalcul côté export) : chaque route passe les lignes telles que sa requête
de liste les a produites. Une colonne non servie par une liste reste VIDE — on ne
recalcule rien (en particulier aucun calcul géométrique lourd).

Colonnes communes : IDU · Adresse · Commune · Surface cadastrale (m²) · Zone PLU ·
Bâti ou nu · SDP restante (m²) · Pièges et risques · Propriétaire (personne morale).
La liste analysée ajoute : Score LABUSE · Signal.
"""

from __future__ import annotations

import io
import re
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from ..tz import today_reunion   # ORF-17 — jour au fuseau Réunion (jamais date.today() du process)

# type MIME d'un classeur .xlsx (mêmes octets que le Bilan).
MEDIA_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def nom_fichier(nom: str | None) -> str:
    """Nom du fichier téléchargé : « LABUSE - <nom de la liste ou du projet> - JJ-MM-AAAA.xlsx ».
    Date du jour (côté serveur). On nettoie les caractères interdits de nom de fichier et on borne à
    du latin-1 (un en-tête HTTP Content-Disposition n'est pas encodable hors latin-1)."""
    base = re.sub(r'[\\/:*?"<>|\r\n\t]+', " ", (nom or "Liste")).strip() or "Liste"
    base = base.encode("latin-1", "ignore").decode("latin-1")[:120].strip() or "Liste"
    return f"LABUSE - {base} - {today_reunion():%d-%m-%Y}.xlsx"

# Entête vert LABUSE (même esprit que le classeur Bilan).
_ENTETE_FILL = PatternFill("solid", fgColor="E6F4EA")
_ENTETE_FONT = Font(bold=True, color="0B5D33")

# COCORICO-1 (reprise, pt 1) — la colonne « Pièges et risques » est RETIRÉE : elle n'est pas servie au
# niveau liste (son calcul serait géométrique lourd) et un fichier client ne doit pas porter de colonne
# vide.
_COLONNES_BASE = [
    "IDU", "Adresse", "Commune", "Surface cadastrale (m²)", "Zone PLU",
    "Bâti ou nu", "SDP restante (m²)",
    "Propriétaire (personne morale)",
]
_COLONNES_ANALYSE = ["Score LABUSE", "Signal"]

# largeurs lisibles (sans défilement horizontal inutile), par colonne.
_LARGEURS = [18, 34, 16, 14, 12, 10, 14, 30, 12, 10]


def _etat_label(etat: str | None) -> str:
    """M131 P3 — état du bien servi (nu | bati_encore | bati_max | bati) → libellé client."""
    return {"nu": "Nu", "bati_encore": "Bâti", "bati_max": "Bâti", "bati": "Bâti"}.get(etat or "", "")


def _signal_label(niveau: str | None) -> str:
    return {"fort": "Fort", "moyen": "Moyen", "faible": "Faible"}.get(niveau or "", "")


def _score_label(bande: str | None) -> str:
    """Score LABUSE = la bande servie (A–D qualité, NC incomplète, 0 sans potentiel)."""
    if not bande:
        return ""
    return "Sans potentiel" if bande == "0" else ("Incomplète" if bande == "NC" else str(bande))


def classeur_liste_bytes(titre: str, lignes: list[dict[str, Any]], *, analyse: bool) -> bytes:
    """Construit le classeur. `lignes` = dicts aux clés canoniques (valeurs déjà servies) :
    idu, adresse, commune, surface_cadastrale_m2, zone_plu, etat_bien, sdp_restante_m2,
    proprietaire_pm, et pour l'analyse : bande, signal_niveau. Une valeur absente (None)
    laisse la cellule vide — jamais une valeur inventée."""
    colonnes = _COLONNES_BASE + (_COLONNES_ANALYSE if analyse else [])
    wb = Workbook()
    ws = wb.active
    ws.title = (titre or "Liste")[:31]            # Excel limite l'onglet à 31 caractères
    ws.append(colonnes)
    for i, _ in enumerate(colonnes, start=1):
        cell = ws.cell(row=1, column=i)
        cell.fill = _ENTETE_FILL
        cell.font = _ENTETE_FONT
        cell.alignment = Alignment(vertical="center")
        ws.column_dimensions[get_column_letter(i)].width = _LARGEURS[i - 1] if i - 1 < len(_LARGEURS) else 14
    ws.freeze_panes = "A2"                          # l'entête reste visible au défilement

    for r in lignes:
        row = [
            r.get("idu"),
            r.get("adresse"),
            r.get("commune"),
            r.get("surface_cadastrale_m2"),
            r.get("zone_plu"),
            _etat_label(r.get("etat_bien")),
            r.get("sdp_restante_m2"),
            r.get("proprietaire_pm"),
        ]
        if analyse:
            row += [_score_label(r.get("bande")), _signal_label(r.get("signal_niveau"))]
        ws.append(row)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
