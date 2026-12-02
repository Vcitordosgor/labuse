"""Connecteur base Mérimée — Monuments Historiques [✓ live 01/12/2026, data.gouv API tabulaire].

Jeu officiel du ministère de la Culture (export POP merimee.csv) lu sur data.gouv.fr, filtre
`Region = "La Réunion"` → 206 MH pour le 974 au 01/12/2026. Géométrie `coordonnees_au_format_WGS84`
(texte « lat,lon »).

Usage : générer les abords ABF (tampon ~500 m autour de chaque MH). ⚠ le tampon SUR-COUVRE vs le
régime réel (périmètre délimité PDA, ou 500 m AVEC covisibilité) → flag qualité « à instruire ».
"""
from __future__ import annotations

from collections.abc import Iterator

from .base import Connector

#: COUVERTURE-24 (01/12/2026) — l'ancien point d'accès Opendatasoft (data.culture.gouv.fr/api/explore/…)
#: est MORT (301 → culture.data.gouv.fr, une application sans API). Source rebranchée : le jeu OFFICIEL du
#: ministère de la Culture sur data.gouv.fr (« Immeubles protégés au titre des Monuments Historiques »,
#: dataset 5af120e5b595087cfabcde81, ressource merimee.csv = export POP), lu par l'API TABULAIRE de
#: data.gouv (filtre Region = La Réunion, 206 notices au 01/12/2026) — pas de téléchargement des 100 Mo.
DATASET_ID = "5af120e5b595087cfabcde81"
RESOURCE_ID = "3a52af4a-f9da-4dcc-8110-b07774dfb3bc"
BASE = f"https://tabular-api.data.gouv.fr/api/resources/{RESOURCE_ID}/data/"
DOC_URL = f"https://www.data.gouv.fr/fr/datasets/{DATASET_ID}/"
REGION = "La Réunion"
PAGE = 50
#: colonnes POP (casse d'origine) → clés historiques du chargeur (minuscules, ex-ODS)
COLONNES = {"Reference": "reference", "Denomination_de_l_edifice": "denomination_de_l_edifice",
            "Titre_editorial_de_la_notice": "titre_editorial_de_la_notice",
            "Nature_de_la_protection": "nature_de_la_protection",
            "Typologie_de_la_protection": "typologie_de_la_protection",
            "Date_et_typologie_de_la_protection": "date_et_typologie_de_la_protection",
            "Commune_forme_editoriale": "commune_forme_editoriale",
            "COG_Insee_lors_de_la_protection": "cog_insee_lors_de_la_protection",
            "coordonnees_au_format_WGS84": "coordonnees_au_format_wgs84",
            "Date_de_la_derniere_mise_a_jour": "date_de_la_derniere_mise_a_jour"}


class MerimeeConnector(Connector):
    name = "ABF / Monuments historiques"
    test_url = BASE
    test_params = {"Region__exact": REGION, "page_size": 1}

    def fetch_reunion(self) -> Iterator[dict]:
        """Itère les MH du 974 (pagination de l'API tabulaire par `links.next`). Chaque ligne est rendue
        avec les clés historiques du chargeur (minuscules)."""
        url: str | None = BASE
        params: dict | None = {"Region__exact": REGION, "page_size": PAGE, "columns": ",".join(COLONNES)}
        pages = 0
        while url and pages < 200:
            with self._client() as c:
                r = c.get(url, params=params)
                r.raise_for_status()
                d = r.json()
            for rec in d.get("data") or []:
                yield {COLONNES.get(k, k): v for k, v in rec.items()}
            url, params, pages = (d.get("links") or {}).get("next"), None, pages + 1

    @staticmethod
    def coords(rec: dict) -> tuple[float, float] | None:
        """(lon, lat) depuis `coordonnees_au_format_wgs84`. None si absent/hors Réunion (on n'attache
        que par la géométrie, cf. amendement Vic : pas de clé cog_insee d'époque)."""
        gp = rec.get("coordonnees_au_format_wgs84")
        lat = lon = None
        if isinstance(gp, str) and "," in gp:          # export POP : « lat,lon » en texte
            gp = [x.strip() for x in gp.split(",", 1)]
        if isinstance(gp, dict):
            lat, lon = gp.get("lat"), gp.get("lon")
        elif isinstance(gp, (list, tuple)) and len(gp) == 2:
            lat, lon = gp
        try:
            lat, lon = float(lat), float(lon)
        except (TypeError, ValueError):
            return None
        if not (-21.6 <= lat <= -20.8 and 55.2 <= lon <= 55.9):
            return None
        return lon, lat
